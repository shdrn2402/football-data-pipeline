"""Copies the transfermarkt-datasets files into the landing bucket unchanged."""

import csv
import gzip
import logging
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from football_pipeline.extractors.files import download_file
from football_pipeline.storage.s3 import upload_file_to_s3

logger = logging.getLogger(__name__)


def check_file(path: Path, columns: list[str]) -> None:
    """Reads a whole gzipped CSV file.

    Raises:
        ValueError: If a column is missing or the file has no rows.
        OSError: If the file is not complete gzip data (EOFError if cut short).
    """
    with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, [])
        if missing := [column for column in columns if column not in header]:
            raise ValueError(f"{path.name} has no columns: {', '.join(missing)}.")
        rows = sum(1 for _ in reader)
    if rows == 0:
        raise ValueError(f"{path.name} has no rows.")
    logger.info(f"{path.name} holds {rows} rows.")


def run_transfermarkt_pipeline(config: dict, bucket: str, snapshot_date: str) -> None:
    """Downloads the dataset files and uploads them as one snapshot.

    Nothing is uploaded unless every file downloads and passes its check.
    """
    source = config["transfermarkt"]
    timeout = (
        config["api"]["limits"]["timeout_connect"],
        config["api"]["limits"]["timeout_read"],
    )
    with tempfile.TemporaryDirectory() as folder:
        downloaded = []
        for dataset, columns in source["datasets"].items():
            file_name = f"{dataset}.csv.gz"
            url = f"{source['base_url']}/{file_name}"
            path = Path(folder) / file_name
            headers = download_file(url, path, timeout)
            check_file(path, columns)
            metadata = {
                "source-url": url,
                "source-last-modified": headers.get("Last-Modified", ""),
                "ingested-at": datetime.now(UTC).isoformat(),
            }
            s3_key = source["s3_template"].format(
                dataset=dataset, snapshot_date=snapshot_date
            )
            downloaded.append((path, s3_key, metadata))

        for path, s3_key, metadata in downloaded:
            upload_file_to_s3(path, bucket, s3_key, metadata)
            logger.info(f"Uploaded s3://{bucket}/{s3_key}.")
