"""Backtest of the efficiency index against market value growth.

The rules are fixed in docs/scouting_mart_spec.md ("Backtest criteria"). They were
set before any value was compared with the index: do not change them after a result.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from football_pipeline.warehouse.clickhouse import execute

LEAGUES = {88: "Eredivisie", 94: "Liga Portugal", 144: "Belgian Pro League"}
CHAMPIONSHIP = {40: "EFL Championship"}
MAIN_SEASONS = (2021, 2022, 2023, 2024)
ADDITIONAL_SEASONS = (2015, 2016, 2017, 2018)
# The index first, then the alternatives it is compared with.
RANKINGS = ("index", "rating", "minutes")
TOP_PERCENTILE = 80
MIN_DIFFERENCE = 0.10
MIN_POSITIVE_SEASONS = 3
RESAMPLES = 10_000
SEED = 20261128


@dataclass
class PlayerSeason:
    player_id: int
    season: int
    league_id: int
    position: str
    age: int | None
    index_percentile: float
    rating: float | None
    minutes: int
    start_value: float | None
    next_value: float | None


def read_player_seasons() -> list[PlayerSeason]:
    """Reads every player season of the mart that has an index."""
    rows = execute(
        "SELECT player_id, season, primary_league_id, primary_position, "
        "age_at_season_start, position_percentile, avg_rating, total_minutes_played, "
        "market_value_eur, next_season_market_value_eur "
        "FROM dm_scouting_efficiency WHERE efficiency_index IS NOT NULL "
        "ORDER BY season, player_id"
    )

    def optional(text: str, kind: Callable):
        return None if text == "\\N" else kind(text)

    players = []
    for row in rows.splitlines():
        f = row.split("\t")
        players.append(
            PlayerSeason(
                int(f[0]),
                int(f[1]),
                int(f[2]),
                f[3],
                optional(f[4], int),
                float(f[5]),
                optional(f[6], float),
                int(f[7]),
                optional(f[8], float),
                optional(f[9], float),
            )
        )
    return players


def percentiles(values: list[float | None]) -> list[float | None]:
    """Share of the group ranked below, 0 to 100, as the mart ranks the index."""
    known = np.sort([v for v in values if v is not None])
    if len(known) == 1:
        return [None if v is None else 50.0 for v in values]
    return [
        None if v is None else 100 * np.searchsorted(known, v) / (len(known) - 1)
        for v in values
    ]


def top_flags(players: list[PlayerSeason]) -> dict[str, np.ndarray]:
    """Marks the top group of every ranking within league, season and position."""
    groups = defaultdict(list)
    for i, p in enumerate(players):
        groups[(p.league_id, p.season, p.position)].append(i)

    flags = {name: np.zeros(len(players), dtype=bool) for name in RANKINGS}
    for members in groups.values():
        ranked = {
            "index": [players[i].index_percentile for i in members],
            "rating": percentiles([players[i].rating for i in members]),
            "minutes": percentiles([players[i].minutes for i in members]),
        }
        for name, shares in ranked.items():
            for i, share in zip(members, shares, strict=True):
                flags[name][i] = share is not None and share >= TOP_PERCENTILE
    return flags


def value_thirds(players: list[PlayerSeason]) -> list[int | None]:
    """Third of the start value in a league season; equal values share a third."""
    groups = defaultdict(list)
    for p in players:
        if p.start_value is not None:
            groups[(p.league_id, p.season)].append(p.start_value)
    ordered = {key: np.sort(values) for key, values in groups.items()}

    thirds = []
    for p in players:
        if p.start_value is None:
            thirds.append(None)
            continue
        values = ordered[(p.league_id, p.season)]
        below = int(np.searchsorted(values, p.start_value))
        thirds.append(3 * below // len(values))
    return thirds


def age_group(age: int) -> str:
    return "U21" if age < 21 else "21-23" if age < 24 else "24+"


@dataclass
class Sample:
    """The players of one scope who can be compared, as arrays."""

    players: list[PlayerSeason]
    top: dict[str, np.ndarray]
    grew: np.ndarray
    stratum: np.ndarray
    person: np.ndarray
    season: np.ndarray


def build_sample(players: list[PlayerSeason]) -> Sample:
    """Keeps the players with both values and an age, and numbers their strata.

    The top groups and the thirds are set before anyone is left out.
    """
    flags = top_flags(players)
    thirds = value_thirds(players)
    kept = [
        i
        for i, p in enumerate(players)
        if p.start_value is not None and p.next_value is not None and p.age is not None
    ]
    chosen = [players[i] for i in kept]
    keys = [
        (p.league_id, p.season, p.position, age_group(p.age), thirds[i])
        for i, p in zip(kept, chosen, strict=True)
    ]
    numbers = {key: n for n, key in enumerate(sorted(set(keys)))}
    people = {pid: n for n, pid in enumerate(sorted({p.player_id for p in chosen}))}
    return Sample(
        players=chosen,
        top={name: flag[kept] for name, flag in flags.items()},
        grew=np.array([p.next_value > p.start_value for p in chosen], dtype=float),
        stratum=np.array([numbers[key] for key in keys], dtype=int),
        person=np.array([people[p.player_id] for p in chosen], dtype=int),
        season=np.array([p.season for p in chosen], dtype=int),
    )


def difference(
    sample: Sample, ranking: str, weights: np.ndarray
) -> tuple[float, np.ndarray]:
    """Share grown of the top group minus the rest, averaged over the strata.

    A stratum counts if it holds both groups, with its number of top players as
    the weight. Returns the difference and the rows of the counted strata.
    """
    top = sample.top[ranking]
    size = int(sample.stratum.max()) + 1 if len(sample.stratum) else 0

    def per_stratum(values: np.ndarray) -> np.ndarray:
        return np.bincount(sample.stratum, weights=values, minlength=size)

    top_n = per_stratum(weights * top)
    rest_n = per_stratum(weights * ~top)
    both = (top_n > 0) & (rest_n > 0)
    if not both.any():
        return float("nan"), np.zeros(len(top), dtype=bool)
    top_share = per_stratum(weights * top * sample.grew)[both] / top_n[both]
    rest_share = per_stratum(weights * ~top * sample.grew)[both] / rest_n[both]
    value = np.average(top_share - rest_share, weights=top_n[both])
    return float(value), both[sample.stratum]


def bootstrap(sample: Sample, resamples: int = RESAMPLES) -> dict[str, np.ndarray]:
    """Differences of every ranking over resamples of players with all seasons."""
    random = np.random.default_rng(SEED)
    people = int(sample.person.max()) + 1
    results = {name: np.empty(resamples) for name in RANKINGS}
    for n in range(resamples):
        drawn = np.bincount(random.integers(people, size=people), minlength=people)
        weights = drawn[sample.person].astype(float)
        for name in RANKINGS:
            results[name][n] = difference(sample, name, weights)[0]
    return results


def interval(values: np.ndarray) -> tuple[float, float]:
    low, high = np.nanpercentile(values, [2.5, 97.5])
    return float(low), float(high)


def verdict(pooled: float, low: float, by_season: list[float]) -> dict[str, bool]:
    return {
        "difference of at least 10 points": pooled >= MIN_DIFFERENCE,
        "interval above zero": low > 0,
        "positive in at least 3 seasons": sum(d > 0 for d in by_season)
        >= MIN_POSITIVE_SEASONS,
    }


def rank_correlation(first: list[float], second: list[float]) -> float:
    """Spearman correlation, with equal values sharing their mean rank."""

    def ranks(values: list[float]) -> np.ndarray:
        _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
        return (np.cumsum(counts) - (counts - 1) / 2)[inverse]

    return float(np.corrcoef(ranks(first), ranks(second))[0, 1])


def signed(value: float) -> str:
    return f"{100 * value:+.1f}"


def share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({100 * part / whole:.1f}%)" if whole else "none"


def report_scope(
    title: str, players: list[PlayerSeason], with_verdict: bool, resamples: int
) -> list[str]:
    """The report of one set of leagues and seasons, as Markdown lines."""
    lines = [f"## {title}", ""]
    if not players:
        return [*lines, "No player seasons.", ""]
    sample = build_sample(players)
    ones = np.ones(len(sample.players))
    results = bootstrap(sample, resamples)
    seasons = sorted({p.season for p in players})

    flags = top_flags(players)["index"]
    lines += ["| | Top group | Rest |", "|---|---|---|"]
    groups = [
        [p for p, top in zip(players, flags, strict=True) if top == wanted]
        for wanted in (True, False)
    ]
    for label, missing in (
        ("Player seasons with an index", None),
        ("Without a start value", lambda p: p.start_value is None),
        (
            "Without a next value, of those with a start value",
            lambda p: p.next_value is None,
        ),
        ("Without an age, of those with both values", lambda p: p.age is None),
    ):
        cells = []
        for group in groups:
            if missing is None:
                cells.append(str(len(group)))
                continue
            base = group
            if "of those with a start" in label:
                base = [p for p in group if p.start_value is not None]
            if "of those with both" in label:
                base = [
                    p
                    for p in group
                    if p.start_value is not None and p.next_value is not None
                ]
            cells.append(share(sum(map(missing, base)), len(base)))
        lines.append(f"| {label} | {' | '.join(cells)} |")
    lines.append("")

    lines += [
        (
            "| Top group by | Difference, points | 95% interval | Compared | "
            "Dropped with their stratum |"
        ),
        "|---|---|---|---|---|",
    ]
    pooled = {}
    for name in RANKINGS:
        pooled[name], counted = difference(sample, name, ones)
        low, high = interval(results[name])
        lines.append(
            f"| {name} | {signed(pooled[name])} | {signed(low)} to {signed(high)} | "
            f"{int(counted.sum())} | {int((~counted).sum())} |"
        )
    lines.append("")

    lines += [
        (
            "| Season | Index | Rating | Minutes | Grown: top, rest (index) | "
            "Rank correlation |"
        ),
        "|---|---|---|---|---|---|",
    ]
    by_season = []
    for season in seasons:
        in_season = (sample.season == season).astype(float)
        values = {n: difference(sample, n, in_season)[0] for n in RANKINGS}
        by_season.append(values["index"])
        _, counted = difference(sample, "index", in_season)
        rows = counted & (sample.season == season)
        top = rows & sample.top["index"]
        rest = rows & ~sample.top["index"]
        members = [p for p in sample.players if p.season == season and p.start_value]
        correlation = rank_correlation(
            [p.index_percentile for p in members],
            [p.next_value / p.start_value - 1 for p in members],
        )
        lines.append(
            f"| {season} | {signed(values['index'])} | {signed(values['rating'])} | "
            f"{signed(values['minutes'])} | {100 * sample.grew[top].mean():.1f}%, "
            f"{100 * sample.grew[rest].mean():.1f}% | {correlation:.3f} |"
        )
    lines.append("")

    medians = []
    for wanted in (True, False):
        growth = [
            p.next_value / p.start_value - 1
            for p, top in zip(sample.players, sample.top["index"], strict=True)
            if top == wanted and p.start_value
        ]
        medians.append(f"{100 * np.median(growth):+.1f}%")
    valued = [p for p in sample.players if p.start_value]
    correlation = rank_correlation(
        [p.index_percentile for p in valued],
        [p.next_value / p.start_value - 1 for p in valued],
    )
    lines += [
        (
            f"Median relative growth: top group {medians[0]}, rest {medians[1]}. "
            f"Rank correlation of the index percentile with relative growth: "
            f"{correlation:.3f}."
        ),
        "",
        "| Gap | Points | 95% interval |",
        "|---|---|---|",
    ]
    adds = []
    for name in RANKINGS[1:]:
        low, high = interval(results["index"] - results[name])
        gap = pooled["index"] - pooled[name]
        adds.append(gap > 0 and low > 0)
        lines.append(
            f"| index minus {name} | {signed(gap)} | {signed(low)} to {signed(high)} |"
        )
    lines.append("")

    if with_verdict:
        checks = verdict(pooled["index"], interval(results["index"])[0], by_season)
        lines += [f"- {name}: {'yes' if met else 'no'}" for name, met in checks.items()]
        lines += [
            f"- **Success: {'yes' if all(checks.values()) else 'no'}**",
            (
                f"- **The index adds something over both alternatives: "
                f"{'yes' if all(adds) else 'no'}**"
            ),
            "",
        ]
    return lines


def run_backtest(resamples: int = RESAMPLES) -> str:
    """Computes every scope of the backtest and returns the Markdown report."""
    players = read_player_seasons()
    scopes = (
        ("Main: three leagues, 2021 to 2024", LEAGUES, MAIN_SEASONS, True),
        (
            "Additional: three leagues, 2015 to 2018",
            LEAGUES,
            ADDITIONAL_SEASONS,
            False,
        ),
        ("EFL Championship, 2021 to 2024", CHAMPIONSHIP, MAIN_SEASONS, False),
        ("EFL Championship, 2015 to 2018", CHAMPIONSHIP, ADDITIONAL_SEASONS, False),
    )
    lines = []
    for title, leagues, seasons, with_verdict in scopes:
        scope = [p for p in players if p.league_id in leagues and p.season in seasons]
        lines += report_scope(title, scope, with_verdict, resamples)
    return "\n".join(lines)
