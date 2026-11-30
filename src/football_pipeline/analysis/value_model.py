"""Market value model: does a player's season predict the change of their value?

The rules are fixed in docs/scouting_mart_spec.md ("Market value model"): do not
change them because of a result.
"""

from dataclasses import dataclass

import numpy as np

from football_pipeline.analysis.backtest import (
    CHAMPIONSHIP,
    LEAGUES,
    TOP_PERCENTILE,
    percentiles,
    share,
)
from football_pipeline.warehouse.clickhouse import execute

# Lower bounds of the price groups of the report, in euros.
PRICE_GROUPS = {
    "below 200k": 0,
    "200k to 500k": 200_000,
    "500k to 1.5m": 500_000,
    "from 1.5m": 1_500_000,
}
INTEGERS = ("player_id", "season", "primary_league_id")
COLUMNS = (
    *INTEGERS,
    "primary_position",
    "start_value_eur",
    "log_start_value",
    "age_at_season_start",
    "total_minutes_played",
    "goal_involvement_per_90",
    "key_passes_per_90",
    "tackles_per_90",
    "interceptions_per_90",
    "avg_rating",
    "shots_on_per_90",
    "dribbles_success_per_90",
    "blocks_per_90",
    "duels_won_per_90",
    "pass_accuracy_pct",
    "efficiency_index",
    "log_value_change",
)
# Success criteria of the specification.
MIN_GAIN = 0.03
RESAMPLES = 10_000
SEED = 20261130
# Each season is predicted from the seasons before it.
TEST_SEASONS = (2022, 2023, 2024)
TARGET = "log_value_change"
# Enter every regression as indicator variables.
CATEGORIES = ("primary_position", "primary_league_id")
VALUE_AGE = ("log_start_value", "age_at_season_start")
# The numeric inputs of every regression, listed one by one: the table holds the
# target too, which must never become an input.
REGRESSIONS = {
    "model": (
        *VALUE_AGE,
        "total_minutes_played",
        "goal_involvement_per_90",
        "key_passes_per_90",
        "tackles_per_90",
        "interceptions_per_90",
        "avg_rating",
        "shots_on_per_90",
        "dribbles_success_per_90",
        "blocks_per_90",
        "duels_won_per_90",
        "pass_accuracy_pct",
    ),
    "value_age": VALUE_AGE,
    "index": (*VALUE_AGE, "efficiency_index"),
}


def time_splits(seasons: np.ndarray) -> list[tuple[int, np.ndarray, np.ndarray]]:
    """Splits player seasons by time, with a training window that grows.

    The target of a season is a value a year after its features, so the latest
    season it is known for, when a season is predicted, is the one before.

    Args:
        seasons (np.ndarray): The season of every row of one scope of leagues.

    Returns:
        list: For every test season, it and the masks of the training and the
            test rows.

    Raises:
        ValueError: If a split has no training or no test rows, so a missing
            season fails instead of giving fewer tests than the rules require.
    """
    splits = []
    for test_season in TEST_SEASONS:
        train = seasons < test_season
        test = seasons == test_season
        if not train.any() or not test.any():
            raise ValueError(f"No training or test rows for season {test_season}.")
        splits.append((test_season, train, test))
    return splits


def design_matrix(
    data: dict[str, np.ndarray], numeric: tuple[str, ...], train: np.ndarray
) -> np.ndarray:
    """The inputs of one regression for every row: a constant, numbers, indicators.

    The first category of the training rows is the reference and has no column of
    its own.

    Raises:
        ValueError: If a row has a category the training rows lack, which would
            otherwise be predicted as the reference.
    """
    columns = [np.ones(len(train))]
    columns += [data[name].astype(float) for name in numeric]
    for name in CATEGORIES:
        known = np.unique(data[name][train])
        unseen = np.setdiff1d(data[name], known)
        if len(unseen):
            raise ValueError(f"No training rows with {name} {unseen.tolist()}.")
        columns += [(data[name] == value).astype(float) for value in known[1:]]
    return np.column_stack(columns)


def predict(data: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Predicts the target of every test season by the model and the baselines.

    Args:
        data (dict): The columns of the training set for one scope of leagues.

    Returns:
        dict: A prediction per row for the unchanged value and every regression,
            NaN for the rows no split tests.
    """
    rows = len(data["season"])
    results = {name: np.full(rows, np.nan) for name in ("unchanged", *REGRESSIONS)}
    for _, train, test in time_splits(data["season"]):
        results["unchanged"][test] = 0.0
        # Later seasons are left out entirely, so they cannot affect the inputs.
        used = train | test
        part = {name: column[used] for name, column in data.items()}
        for name, numeric in REGRESSIONS.items():
            inputs = design_matrix(part, numeric, train[used])
            weights = np.linalg.lstsq(
                inputs[train[used]], part[TARGET][train[used]], rcond=None
            )[0]
            results[name][test] = inputs[test[used]] @ weights
    return results


def rmse(errors: np.ndarray, weights: np.ndarray | None = None) -> float:
    return float(np.sqrt(np.average(errors**2, weights=weights)))


def gain(
    model: np.ndarray, baseline: np.ndarray, weights: np.ndarray | None = None
) -> float:
    """Share by which the RMSE of the model errors is below that of the baseline."""
    return 1 - rmse(model, weights) / rmse(baseline, weights)


def bootstrap_gain(
    model: np.ndarray,
    baseline: np.ndarray,
    players: np.ndarray,
    resamples: int = RESAMPLES,
) -> np.ndarray:
    """Gains over resamples of players, each drawn with all of their rows.

    The errors stay as they are: no regression is fitted again.
    """
    random = np.random.default_rng(SEED)
    ids, person = np.unique(players, return_inverse=True)
    gains = np.empty(resamples)
    for n in range(resamples):
        drawn = np.bincount(
            random.integers(len(ids), size=len(ids)), minlength=len(ids)
        )
        gains[n] = gain(model, baseline, drawn[person])
    return gains


def verdict(
    errors: dict[str, float],
    pooled_gain: float,
    low: float,
    gain_by_season: dict[int, float],
) -> dict[str, bool]:
    """The four success criteria; the model succeeds only if all are met."""
    return {
        "gain of at least 3% over value and age": pooled_gain >= MIN_GAIN,
        "interval of the gain above zero": low > 0,
        "gain in each test season": all(g > 0 for g in gain_by_season.values()),
        "below the unchanged value and the index baseline": errors["model"]
        < min(errors["unchanged"], errors["index"]),
    }


@dataclass
class Evaluation:
    """The results of one scope of leagues over its test seasons."""

    rows: int
    rmse: dict[str, float]
    mae: dict[str, float]
    gain: float
    interval: tuple[float, float]
    gain_by_season: dict[int, float]
    checks: dict[str, bool]


def evaluate(
    data: dict[str, np.ndarray],
    predictions: dict[str, np.ndarray],
    resamples: int = RESAMPLES,
) -> Evaluation:
    """Compares the predictions with the target on the rows of the test seasons."""
    tested = np.isin(data["season"], TEST_SEASONS)
    seasons = data["season"][tested]
    errors = {
        name: values[tested] - data[TARGET][tested]
        for name, values in predictions.items()
    }
    pooled = {name: rmse(values) for name, values in errors.items()}
    model, baseline = errors["model"], errors["value_age"]
    pooled_gain = gain(model, baseline)
    low, high = np.percentile(
        bootstrap_gain(model, baseline, data["player_id"][tested], resamples),
        [2.5, 97.5],
    )
    by_season = {
        season: gain(model[seasons == season], baseline[seasons == season])
        for season in TEST_SEASONS
    }
    return Evaluation(
        rows=int(tested.sum()),
        rmse=pooled,
        mae={name: float(np.abs(values).mean()) for name, values in errors.items()},
        gain=pooled_gain,
        interval=(float(low), float(high)),
        gain_by_season=by_season,
        checks=verdict(pooled, pooled_gain, float(low), by_season),
    )


def read_training() -> dict[str, np.ndarray]:
    """Reads the training set as one array per column.

    Raises:
        ValueError: If the training set is empty.
    """
    rows = execute(
        f"SELECT {', '.join(COLUMNS)} FROM dm_value_training ORDER BY season, player_id"
    ).splitlines()
    if not rows:
        raise ValueError("dm_value_training is empty. Run build-mart first.")
    data = {}
    for name, values in zip(
        COLUMNS, zip(*(row.split("\t") for row in rows), strict=True), strict=True
    ):
        kind = int if name in INTEGERS else str if name == "primary_position" else float
        data[name] = np.array([kind(value) for value in values])
    return data


def read_missing_next_values() -> dict[tuple[int, int], tuple[int, int]]:
    """Counts the players the training set lacks only for having no next value.

    Returns:
        dict: For a league and season, those without a next value and all players
            who meet the other rules of the training set.
    """
    rows = execute(
        "SELECT primary_league_id, season, "
        "countIf(ifNull(next_season_market_value_eur, 0) <= 0), count() "
        "FROM dm_scouting_efficiency "
        "WHERE season BETWEEN 2021 AND 2024 AND is_eligible "
        "AND primary_position IN ('D', 'M', 'F') AND market_value_eur > 0 "
        "AND age_at_season_start IS NOT NULL AND key_passes_per_90 IS NOT NULL "
        "AND tackles_per_90 IS NOT NULL AND interceptions_per_90 IS NOT NULL "
        "AND avg_rating IS NOT NULL AND shots_on_per_90 IS NOT NULL "
        "AND dribbles_success_per_90 IS NOT NULL AND blocks_per_90 IS NOT NULL "
        "AND duels_won_per_90 IS NOT NULL AND pass_accuracy_pct IS NOT NULL "
        "AND efficiency_index IS NOT NULL "
        "GROUP BY primary_league_id, season"
    ).splitlines()
    counts = {}
    for row in rows:
        league, season, missing, players = map(int, row.split("\t"))
        counts[(league, season)] = (missing, players)
    return counts


def top_fifth_growth(
    data: dict[str, np.ndarray], predicted: np.ndarray
) -> tuple[tuple[int, int], tuple[int, int]]:
    """How many grew in the top fifth of predicted growth and among the rest.

    The top fifth is taken within each league season of the test seasons.

    Returns:
        tuple: For the top fifth and for the rest, those who grew and all of them.
    """
    tested = np.isin(data["season"], TEST_SEASONS)
    top = np.zeros(len(tested), dtype=bool)
    for league in np.unique(data["primary_league_id"][tested]):
        for season in TEST_SEASONS:
            members = np.flatnonzero(
                (data["primary_league_id"] == league) & (data["season"] == season)
            )
            if not len(members):
                continue
            ranks = percentiles(predicted[members].tolist())
            top[members] = [rank >= TOP_PERCENTILE for rank in ranks]
    grew = data[TARGET] > 0
    return tuple(
        (int(grew[group].sum()), int(group.sum()))
        for group in (tested & top, tested & ~top)
    )


def report_scope(
    title: str,
    data: dict[str, np.ndarray],
    missing: dict[tuple[int, int], tuple[int, int]],
    with_verdict: bool,
    resamples: int,
) -> list[str]:
    """The report of one set of leagues, as Markdown lines."""
    predictions = predict(data)
    result = evaluate(data, predictions, resamples)
    leagues = np.unique(data["primary_league_id"]).tolist()

    lines = [f"## {title}", ""]
    lines += ["| Season | Rows | Without a next value |", "|---|---|---|"]
    for season in np.unique(data["season"]).tolist():
        counts = [missing.get((league, season), (0, 0)) for league in leagues]
        gone, players = map(sum, zip(*counts, strict=True))
        rows = int((data["season"] == season).sum())
        lines.append(f"| {season} | {rows} | {share(gone, players)} |")
    lines += [
        "",
        f"Errors over the {result.rows} rows of the test seasons:",
        "",
        "| Prediction | RMSE | Mean absolute error |",
        "|---|---|---|",
    ]
    lines += [
        f"| {name} | {result.rmse[name]:.4f} | {result.mae[name]:.4f} |"
        for name in result.rmse
    ]
    low, high = result.interval
    lines += [
        "",
        (
            f"Gain of the model over value and age: {100 * result.gain:+.2f}%, "
            f"95% interval {100 * low:+.2f}% to {100 * high:+.2f}%."
        ),
        "",
        "| Test season | Gain |",
        "|---|---|",
    ]
    lines += [
        f"| {season} | {100 * value:+.2f}% |"
        for season, value in result.gain_by_season.items()
    ]
    lines += [
        "",
        "| Price group | Rows | RMSE model | RMSE value and age | Gain |",
        "|---|---|---|---|---|",
    ]
    tested = np.isin(data["season"], TEST_SEASONS)
    bounds = [*PRICE_GROUPS.values(), np.inf]
    for label, low, high in zip(PRICE_GROUPS, bounds, bounds[1:], strict=False):
        price = data["start_value_eur"]
        group = tested & (price >= low) & (price < high)
        if not group.any():
            lines.append(f"| {label} | 0 | | | |")
            continue
        model, baseline = (
            predictions[name][group] - data[TARGET][group]
            for name in ("model", "value_age")
        )
        lines.append(
            f"| {label} | {int(group.sum())} | {rmse(model):.4f} | "
            f"{rmse(baseline):.4f} | {100 * gain(model, baseline):+.2f}% |"
        )
    top, rest = top_fifth_growth(data, predictions["model"])
    lines += [
        "",
        f"Grew: top fifth of predicted growth {share(*top)}, the rest {share(*rest)}.",
        "",
    ]
    if with_verdict:
        lines += [
            f"- {name}: {'yes' if met else 'no'}" for name, met in result.checks.items()
        ]
        lines += [
            f"- **Success: {'yes' if all(result.checks.values()) else 'no'}**",
            "",
        ]
    return lines


def run_value_model(resamples: int = RESAMPLES) -> str:
    """Trains and evaluates both scopes and returns the Markdown report."""
    data = read_training()
    missing = read_missing_next_values()
    lines = []
    for title, leagues, with_verdict in (
        ("Main: three leagues", LEAGUES, True),
        ("EFL Championship, without a verdict", CHAMPIONSHIP, False),
    ):
        rows = np.isin(data["primary_league_id"], list(leagues))
        scope = {name: values[rows] for name, values in data.items()}
        lines += report_scope(title, scope, missing, with_verdict, resamples)
    return "\n".join(lines)
