"""Builds the container commands of the football DAGs. No Airflow imports."""

from collections.abc import Callable
from datetime import date

INGEST = "/app/.venv/bin/football-pipeline"
WAREHOUSE = "/app/.venv/bin/football-warehouse"


def check_leagues(tracked: dict, league_ids: list[int]) -> list[int]:
    """Returns the leagues to load, all tracked ones if none are named.

    Raises:
        ValueError: If a league is not tracked.
    """
    tracked_ids = [league["id"] for league in tracked["leagues"]]
    leagues = league_ids or tracked_ids
    if unknown := sorted(set(leagues) - set(tracked_ids)):
        raise ValueError(f"Leagues are not tracked: {unknown}.")
    return leagues


def check_snapshot_date(run_date: str, snapshot_date: str | None, replay: bool) -> str:
    """Returns the snapshot date of a run.

    Raises:
        ValueError: If the date is invalid, or a replay names no snapshot date.
    """
    if replay and not snapshot_date:
        raise ValueError("A replay needs the snapshot date to load.")
    # Parsing also keeps arbitrary text out of the commands.
    return date.fromisoformat(snapshot_date or run_date).isoformat()


def league_commands(leagues: list[int], season: int) -> Callable[[str], list[str]]:
    """Returns a function that repeats a command template for every league."""

    def per_league(template: str) -> list[str]:
        return [
            template.format(target=f"--league-id {int(league)} --season {int(season)}")
            for league in leagues
        ]

    return per_league


def build_dimension_commands(
    tracked: dict,
    run_date: str,
    season: int,
    league_ids: list[int],
    snapshot_date: str | None = None,
    replay: bool = False,
) -> dict[str, list[str]]:
    """Returns the commands of one dimensions run (player profiles), a list per task.

    An empty list skips the task.

    Args:
        tracked (dict): The "tracked" section of the pipeline config.
        run_date (str): Date of the run, the default snapshot date.
        season (int): Season start year.
        league_ids (list[int]): Tracked leagues to load, all of them if empty.
        snapshot_date (str | None): Overrides the run date.
        replay (bool): Loads stored snapshots without calling the API.

    Raises:
        ValueError: If a league is not tracked, a date is invalid, or a replay
            names no snapshot date.
    """
    per_league = league_commands(check_leagues(tracked, league_ids), season)
    snapshot = check_snapshot_date(run_date, snapshot_date, replay)
    extract = per_league(
        f"{INGEST} --endpoint players_statistics {{target}} --snapshot-date {snapshot}"
    )
    return {
        "extract_players": [] if replay else extract,
        "load_players": per_league(
            f"{WAREHOUSE} load-player-snapshot --dataset players {{target}} "
            f"--snapshot-date {snapshot}"
        ),
        "build_players_staging": [f"{WAREHOUSE} build-player-staging --profiles-only"],
    }


def build_fact_commands(
    tracked: dict,
    run_date: str,
    season: int,
    league_ids: list[int],
    snapshot_date: str | None = None,
    as_of_date: str | None = None,
    replay: bool = False,
) -> dict[str, list[str]]:
    """Returns the commands of one facts run, a list per task.

    An empty list skips the task. Arguments are those of the dimensions run, plus:

    Args:
        as_of_date (str | None): Ignores matches played after this date.

    Raises:
        ValueError: If a league is not tracked, a date is invalid, or a replay
            names no snapshot date.
    """
    leagues = check_leagues(tracked, league_ids)
    per_league = league_commands(leagues, season)
    snapshot = check_snapshot_date(run_date, snapshot_date, replay)
    tested = " ".join(f"--league-id {int(league)}" for league in leagues)
    as_of = (
        f" --as-of-date {date.fromisoformat(as_of_date).isoformat()}"
        if as_of_date
        else ""
    )

    def extract(endpoint: str, options: str = "") -> list[str]:
        if replay:
            return []
        return per_league(
            f"{INGEST} --endpoint {endpoint} {{target}} "
            f"--snapshot-date {snapshot}{options}"
        )

    commands = {
        "extract_fixtures": extract("fixtures"),
        "extract_match_details": extract("match_details", as_of),
        "extract_injuries": extract("injuries"),
        "load_fixtures": per_league(
            f"{WAREHOUSE} load-fixtures {{target}} --snapshot-date {snapshot}"
        ),
        "build_fixtures_staging": per_league(
            f"{WAREHOUSE} build-staging {{target}} --snapshot-date {snapshot}"
        ),
        "load_match_details": [f"{WAREHOUSE} load-match-details"],
        "load_injuries": per_league(
            f"{WAREHOUSE} load-player-snapshot --dataset injuries {{target}} "
            f"--snapshot-date {snapshot}"
        ),
        "build_player_staging": [f"{WAREHOUSE} build-player-staging"],
        "build_mart": [f"{WAREHOUSE} build-mart"],
        # With an as-of date later matches are left out on purpose.
        "check_quarantine": []
        if as_of_date
        else [f"{WAREHOUSE} check-quarantine --season {int(season)} {tested}"],
    }
    return commands
