import click

from football_pipeline.analysis.backtest import run_backtest
from football_pipeline.analysis.value_model import run_value_model
from football_pipeline.core.config import load_env
from football_pipeline.core.logger import setup_logger
from football_pipeline.core.snapshot_date import SnapshotDate
from football_pipeline.warehouse.clickhouse import (
    SNAPSHOT_DATASETS,
    create_dashboard_user,
    load_fixtures,
    load_match_details,
    load_player_snapshot,
    load_transfermarkt,
)
from football_pipeline.warehouse.transform import (
    build_mart,
    build_player_staging,
    build_staging,
    build_transfermarkt_staging,
    check_quarantine,
)


@click.group()
def cli() -> None:
    """Loads raw data from S3 into ClickHouse and builds staging."""
    setup_logger()
    load_env()


@cli.command("load-fixtures")
@click.option("--league-id", required=True, type=int)
@click.option("--season", required=True, type=int)
@click.option(
    "--snapshot-date", required=True, type=SnapshotDate(), help="Snapshot date."
)
def load_fixtures_command(league_id: int, season: int, snapshot_date: str) -> None:
    """Loads one fixtures snapshot from S3 into the raw table."""
    load_fixtures(league_id, season, snapshot_date)


@cli.command("build-staging")
@click.option("--league-id", required=True, type=int)
@click.option("--season", required=True, type=int)
@click.option(
    "--snapshot-date", required=True, type=SnapshotDate(), help="Snapshot date."
)
def build_staging_command(league_id: int, season: int, snapshot_date: str) -> None:
    """Builds the dbt staging models from one raw snapshot and tests them."""
    build_staging(league_id, season, snapshot_date)


@cli.command("load-match-details")
def load_match_details_command() -> None:
    """Loads new and changed match details from S3 into the raw table."""
    load_match_details()


@cli.command("load-player-snapshot")
@click.option("--dataset", required=True, type=click.Choice(list(SNAPSHOT_DATASETS)))
@click.option("--league-id", required=True, type=int)
@click.option("--season", required=True, type=int)
@click.option(
    "--snapshot-date", required=True, type=SnapshotDate(), help="Snapshot date."
)
# Team 0 would stand for the whole league in the raw tables.
@click.option(
    "--team-id", type=click.IntRange(min=1), help="Loads the snapshot of one team."
)
def load_player_snapshot_command(
    dataset: str, league_id: int, season: int, snapshot_date: str, team_id: int | None
) -> None:
    """Loads one players, sidelined or injuries snapshot into its raw table."""
    load_player_snapshot(dataset, league_id, season, snapshot_date, team_id)


@cli.command("build-player-staging")
@click.option("--profiles-only", is_flag=True, help="Builds only the player profiles.")
def build_player_staging_command(profiles_only: bool) -> None:
    """Builds the dbt player staging models and tests them."""
    build_player_staging(profiles_only)


@cli.command("load-transfermarkt")
@click.option(
    "--snapshot-date", required=True, type=SnapshotDate(), help="Snapshot date."
)
def load_transfermarkt_command(snapshot_date: str) -> None:
    """Loads one transfermarkt-datasets snapshot into its raw tables."""
    load_transfermarkt(snapshot_date)


@cli.command("build-transfermarkt-staging")
def build_transfermarkt_staging_command() -> None:
    """Builds market value staging, matches the players and tests both."""
    build_transfermarkt_staging()


@cli.command("build-mart")
def build_mart_command() -> None:
    """Rebuilds the scouting mart and tests it."""
    build_mart()


@cli.command("check-quarantine")
@click.option("--season", type=int, help="Tests this season only.")
@click.option("--league-id", type=int, multiple=True, help="Tests this league only.")
def check_quarantine_command(season: int | None, league_id: tuple[int, ...]) -> None:
    """Lists finished matches without details, fails if one is missing too long."""
    check_quarantine(season, league_id)


@cli.command("create-dashboard-user")
def create_dashboard_user_command() -> None:
    """Creates the read-only ClickHouse user of the dashboard."""
    create_dashboard_user()


@cli.command("backtest")
def backtest_command() -> None:
    """Compares the efficiency index of the mart with market value growth."""
    click.echo(run_backtest())


@cli.command("value-model")
def value_model_command() -> None:
    """Trains the market value model and compares it with its baselines."""
    click.echo(run_value_model())


if __name__ == "__main__":
    cli()
