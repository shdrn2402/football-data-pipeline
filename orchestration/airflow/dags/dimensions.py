from __future__ import annotations

from datetime import UTC, datetime

from airflow.sdk import DAG
from football_commands import build_dimension_commands
from football_dag import DEFAULT_ARGS, chain_stages, common_params

with DAG(
    dag_id="football_dimensions",
    description="Loads the player profiles of the tracked leagues of one season.",
    # Mondays, before the daily facts run. Created paused.
    schedule="0 5 * * 1",
    # A later start keeps unpausing from running a past Monday under its date.
    start_date=datetime(2026, 11, 29, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["football", "dimension"],
    params=common_params(),
) as dag:
    chain_stages(
        build_dimension_commands,
        ["extract_players", "load_players", "build_players_staging"],
    )
