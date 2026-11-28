import os
from datetime import UTC, datetime

import click

from football_pipeline.core.config import load_env, read_config
from football_pipeline.core.logger import setup_logger
from football_pipeline.services.transfermarkt import run_transfermarkt_pipeline


@click.command()
@click.option(
    "--snapshot-date",
    default=datetime.now(UTC).strftime("%Y-%m-%d"),
    type=str,
    help="Date of the extraction snapshot. Default is current UTC date.",
)
def cli(snapshot_date: str) -> None:
    """Copies the transfermarkt-datasets files into the landing bucket."""
    setup_logger()
    load_env()
    run_transfermarkt_pipeline(
        read_config(), os.environ["AWS_S3_LANDING_BUCKET_NAME"], snapshot_date
    )


if __name__ == "__main__":
    cli()
