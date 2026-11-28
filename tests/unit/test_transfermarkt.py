import gzip

import pytest

from football_pipeline.core.config import read_config
from football_pipeline.services import transfermarkt
from football_pipeline.warehouse import clickhouse


def config():
    return read_config()


def fake_download(contents):
    def download(url, path, timeout):
        path.write_bytes(contents[path.name])
        return {"Last-Modified": "Sat, 05 Sep 2026 09:12:22 GMT"}

    return download


def csv_file(columns, rows=1):
    lines = [",".join(columns), *[",".join("1" for _ in columns)] * rows]
    return gzip.compress("\n".join(lines).encode())


def good_files():
    datasets = config()["transfermarkt"]["datasets"]
    return {f"{name}.csv.gz": csv_file(columns) for name, columns in datasets.items()}


@pytest.fixture
def uploads(monkeypatch):
    uploaded = {}

    def upload(path, bucket, s3_key, metadata):
        uploaded[s3_key] = (path.read_bytes(), metadata)

    monkeypatch.setattr(transfermarkt, "upload_file_to_s3", upload)
    return uploaded


def test_files_are_uploaded_unchanged_with_their_source(monkeypatch, uploads):
    files = good_files()
    monkeypatch.setattr(transfermarkt, "download_file", fake_download(files))

    transfermarkt.run_transfermarkt_pipeline(config(), "bucket", "2026-11-28")

    key = "raw/transfermarkt/players/date=2026-11-28/players.csv.gz"
    content, metadata = uploads[key]
    assert content == files["players.csv.gz"]
    assert metadata["source-url"].endswith("/players.csv.gz")
    assert metadata["source-last-modified"] == "Sat, 05 Sep 2026 09:12:22 GMT"
    assert len(uploads) == 2


@pytest.mark.parametrize(
    ("broken", "error"),
    [
        (csv_file(["player_id", "date"]), ValueError),
        (
            csv_file(
                config()["transfermarkt"]["datasets"]["player_valuations"], rows=0
            ),
            ValueError,
        ),
        (
            csv_file(config()["transfermarkt"]["datasets"]["player_valuations"])[:-9],
            EOFError,
        ),
    ],
    ids=["missing column", "no rows", "cut short"],
)
def test_nothing_is_uploaded_if_one_file_is_broken(monkeypatch, uploads, broken, error):
    files = {**good_files(), "player_valuations.csv.gz": broken}
    monkeypatch.setattr(transfermarkt, "download_file", fake_download(files))

    with pytest.raises(error):
        transfermarkt.run_transfermarkt_pipeline(config(), "bucket", "2026-11-28")

    assert uploads == {}


def test_warehouse_reads_the_uploaded_keys(monkeypatch, uploads):
    monkeypatch.setattr(transfermarkt, "download_file", fake_download(good_files()))
    transfermarkt.run_transfermarkt_pipeline(config(), "bucket", "2026-11-28")
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "bucket")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    loaded = []

    def execute(statement, params=None):
        if "s3_url" in (params or {}):
            loaded.append(params["s3_url"].partition(".amazonaws.com/")[2])
        return "1"

    monkeypatch.setattr(clickhouse, "execute", execute)

    clickhouse.load_transfermarkt("2026-11-28")

    assert loaded == list(uploads)


def test_an_empty_load_fails(monkeypatch):
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "bucket")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setattr(clickhouse, "execute", lambda statement, params=None: "0")

    with pytest.raises(ValueError, match="No rows found"):
        clickhouse.load_transfermarkt("2026-11-28")


def test_loaded_columns_are_the_checked_ones():
    for dataset, columns in config()["transfermarkt"]["datasets"].items():
        statement = clickhouse.read_statements(f"load_raw_transfermarkt_{dataset}.sql")[
            0
        ]
        structure = ", ".join(f"{column} String" for column in columns)
        assert f"'{structure}'" in statement
        # The key holds date=, which must not replace the column of the file.
        assert "use_hive_partitioning = 0" in statement
