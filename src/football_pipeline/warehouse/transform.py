import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from football_pipeline.warehouse.clickhouse import run_sql_file

logger = logging.getLogger(__name__)

DBT_DIR = Path(__file__).parent / "dbt"
# dbt writes its artifacts here, not into the source tree.
WORK_DIR = Path(tempfile.gettempdir()) / "dbt"
# Starts the list of warnings in the log line that the DAGs read.
WARNINGS_MARKER = "dbt tests warned:"
# "+" adds the sources of a model, so their tests run first.
PLAYER_MODELS = (
    "+stg_player_matches_resolved",
    "+stg_team_matches",
    "+stg_players",
    "+stg_sidelined_periods",
    "+stg_injuries",
    "quarantined_records",
)


# Matching reads stg_players, which must be built already.
TRANSFERMARKT_MODELS = (
    "stg_transfermarkt_players",
    "stg_transfermarkt_valuations",
    "transfermarkt_match_overrides",
    "transfermarkt_match_rejections",
    "stg_transfermarkt_matches",
)


def run_dbt(arguments: list[str]) -> bool:
    """Runs one dbt command and tells whether it succeeded.

    dbt runs as a separate process and is never imported here: on import it loads
    .env from the working directory, overriding the file chosen by load_env, and
    replaces the logging setup. The working directory therefore holds no .env.
    """
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "dbt.cli.main", *arguments]
    return subprocess.run(command, cwd=WORK_DIR, check=False).returncode == 0


def read_warnings() -> dict[str, int]:
    """Returns the data tests that warned in the last dbt run, with their row counts.

    An unreadable file gives no warnings, as the build itself has succeeded.
    """
    path = Path(os.environ["DBT_TARGET_PATH"]) / "run_results.json"
    try:
        return {
            result["unique_id"].split(".")[2]: result["failures"]
            for result in json.loads(path.read_text())["results"]
            if result["status"] == "warn"
        }
    except (OSError, ValueError, LookupError, TypeError):
        logger.exception("Cannot read the warnings of dbt from %s.", path)
        return {}


def build_models(
    selection: tuple[str, ...],
    variables: dict | None = None,
    indirect_selection: str | None = None,
) -> None:
    """Builds the selected dbt models and runs their tests.

    Tests that only warn are logged last: the DAGs read them from the last line of
    a container, see football_alerts.py.

    Raises:
        RuntimeError: If a model or a data test fails.
        KeyError: If a required environment variable is missing.
    """
    os.environ.setdefault("DBT_TARGET_PATH", str(WORK_DIR / "target"))
    os.environ.setdefault("DBT_LOG_PATH", str(WORK_DIR / "logs"))

    arguments = [
        "build",
        "--project-dir",
        str(DBT_DIR),
        "--profiles-dir",
        str(DBT_DIR),
        "--select",
        *selection,
    ]
    if indirect_selection:
        arguments += ["--indirect-selection", indirect_selection]
    if variables:
        arguments += ["--vars", json.dumps(variables)]
    if not run_dbt(arguments):
        raise RuntimeError("dbt build failed. See the failed model or test above.")
    logger.info("Staging is built and its tests passed.")
    if warnings := read_warnings():
        counts = ", ".join(f"{name}={rows}" for name, rows in warnings.items())
        logger.warning("%s %s", WARNINGS_MARKER, counts)


def build_staging(league_id: int, season: int, snapshot_date: str) -> None:
    """Builds fixtures staging from one raw snapshot."""
    build_models(
        ("+stg_fixtures",),
        {"league_id": league_id, "season": season, "snapshot_date": snapshot_date},
    )


def build_player_staging(profiles_only: bool = False) -> None:
    """Builds player staging from everything loaded into the raw player tables.

    Args:
        profiles_only (bool): Builds just the player profiles, without the tests
            that compare them with other models, which may not exist yet. The list
            of quarantined records is rebuilt too, but only profiles can fail.
    """
    run_sql_file("create_tables.sql")
    if profiles_only:
        build_models(
            ("+stg_players", "quarantined_records"), indirect_selection="cautious"
        )
    else:
        build_models(PLAYER_MODELS)


def build_transfermarkt_staging() -> None:
    """Builds market value staging and the player matches."""
    run_sql_file("create_tables.sql")
    build_models(TRANSFERMARKT_MODELS, indirect_selection="cautious")


def check_quarantine(
    season: int | None = None, league_ids: tuple[int, ...] = ()
) -> None:
    """Rebuilds the list of finished matches without details and tests their age.

    The list always covers everything loaded, the arguments limit only the tests.

    Args:
        season (int | None): Season to test, all of them if not given.
        league_ids (tuple[int, ...]): Leagues to test, all of them if empty.

    Raises:
        RuntimeError: If a match has been missing for too long.
    """
    run_sql_file("create_tables.sql")
    build_models(
        ("quarantine_acknowledged", "quarantined_matches"),
        {"quarantine_season": season, "quarantine_league_ids": list(league_ids)},
    )


def build_mart() -> None:
    """Rebuilds the scouting mart from staging, which must be built already.

    Market value staging is rebuilt with it, so players who got a profile since
    are matched. Without a loaded dataset it is empty and the values are NULL.
    The training set of the market value model is rebuilt from the new mart.
    """
    run_sql_file("create_tables.sql")
    build_models(
        (
            "position_weights",
            *TRANSFERMARKT_MODELS,
            "dm_scouting_efficiency",
            "dm_value_training",
        ),
        indirect_selection="cautious",
    )
