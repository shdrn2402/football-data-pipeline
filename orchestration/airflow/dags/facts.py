from __future__ import annotations

from datetime import UTC, datetime

from airflow.sdk import DAG, Param
from football_commands import build_fact_commands
from football_dag import DEFAULT_ARGS, chain_stages, common_params

with DAG(
    dag_id="football_facts",
    description="Loads matches and injuries of one season, only what is missing or recent, and rebuilds the mart.",
    # Created paused. Unpause while the API plan is active.
    schedule="0 6 * * *",
    start_date=datetime(2026, 11, 1, tzinfo=UTC),
    catchup=False,
    # Runs share the API limit and the warehouse tables.
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["football", "fact", "incremental"],
    params={
        **common_params(),
        "as_of_date": Param(
            default=None,
            type=["null", "string"],
            description="YYYY-MM-DD: ignore matches played after this date",
        ),
    },
) as dag:
    # Extraction order matters: details need fixtures.
    chain_stages(
        build_fact_commands,
        [
            "extract_fixtures",
            "extract_match_details",
            "extract_injuries",
            "load_fixtures",
            "build_fixtures_staging",
            "load_match_details",
            "load_injuries",
            "build_player_staging",
            "build_mart",
            "check_quarantine",
        ],
        # Data tests of the staging guard the mart.
        gated=("build_mart",),
    )
