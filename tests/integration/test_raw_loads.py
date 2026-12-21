"""The path from the ingestion step through S3 into the raw tables.

The real services write the objects and the real SQL reads them, so a change of the
envelope, of a key or of a JSON path in one of them fails here. Only the source is
replaced, and AWS S3 by a local server.
"""

import csv
import gzip
import json
import os
from datetime import UTC, datetime, timedelta

import boto3
import pytest

from football_pipeline.core.config import read_config
from football_pipeline.services import (
    ingestion,
    match_details,
    sidelined,
    transfermarkt,
)
from football_pipeline.warehouse import clickhouse

BUCKET = "landing-test"
SNAPSHOT = "2026-11-01"
LEAGUE, SEASON = 88, 2023


@pytest.fixture
def config(database, monkeypatch):
    """The real config with an empty bucket on the local S3 server."""
    # The tests and ClickHouse may run in different networks.
    server = os.environ.get("S3_TEST_URL", "http://127.0.0.1:5000")
    server_for_clickhouse = os.environ.get("S3_TEST_CLICKHOUSE_URL", "http://s3:5000")
    # Without these boto3 would use the real account of the developer.
    monkeypatch.setenv("AWS_ENDPOINT_URL_S3", server)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", BUCKET)
    monkeypatch.setattr(
        clickhouse,
        "build_s3_url",
        lambda key: f"{server_for_clickhouse}/{BUCKET}/{key}",
    )

    bucket = boto3.resource("s3").Bucket(BUCKET)
    bucket.create()
    settings = read_config()
    settings["api"]["limits"]["delay_seconds"] = 0
    yield {**settings, "api_football_key": "test", "aws_s3_landing_bucket": BUCKET}
    bucket.objects.all().delete()
    bucket.delete()


def answer(monkeypatch, service, items):
    """Makes the API answer a service with these items."""
    monkeypatch.setattr(
        service,
        "fetch_data",
        lambda **_: {"results": len(items), "response": items},
    )


def ingest(monkeypatch, config, endpoint, items):
    answer(monkeypatch, ingestion, items)
    ingestion.run_ingestion_pipeline(
        endpoint, SNAPSHOT, config, league_id=LEAGUE, season=SEASON
    )


def rows(columns, table):
    result = clickhouse.execute(
        f"SELECT {columns} FROM {table} FINAL ORDER BY ALL FORMAT JSONCompactEachRow"
    )
    return [json.loads(line) for line in result.splitlines()]


def assert_recent(table, column="ingested_at"):
    """The time comes from the object, a wrong path would give 1970 or an error."""
    [[oldest]] = rows(f"toUnixTimestamp(min({column}))", table)
    age = datetime.now(UTC) - datetime.fromtimestamp(int(oldest), UTC)
    assert abs(age) < timedelta(minutes=5)


def fixture(fixture_id):
    return {
        "fixture": {
            "id": fixture_id,
            "date": "2023-09-01T18:00:00+00:00",
            "status": {"short": "FT"},
        },
        "league": {"id": LEAGUE, "season": SEASON},
        "teams": {"home": {"id": 33}, "away": {"id": 50}},
    }


def test_fixtures_are_loaded_with_their_ids(config, monkeypatch):
    items = [fixture(1), fixture(2)]
    ingest(monkeypatch, config, "fixtures", items)

    clickhouse.load_fixtures(LEAGUE, SEASON, SNAPSHOT)

    loaded = rows(
        "league_id, season, snapshot_date, toUInt32(fixture_id), payload",
        "raw_fixtures",
    )
    assert [row[:4] for row in loaded] == [
        [LEAGUE, SEASON, SNAPSHOT, 1],
        [LEAGUE, SEASON, SNAPSHOT, 2],
    ]
    assert [json.loads(row[4]) for row in loaded] == items
    assert_recent("raw_fixtures")


def test_match_details_are_loaded_once_until_they_change(config, monkeypatch):
    ingest(monkeypatch, config, "fixtures", [fixture(1), fixture(2)])
    details = [
        {**fixture(item), "events": [], "lineups": [], "statistics": [], "players": []}
        for item in (1, 2)
    ]
    answer(monkeypatch, match_details, details)
    match_details.run_match_details_pipeline(config, SNAPSHOT, LEAGUE, SEASON)

    # Two objects are read by one brace list.
    clickhouse.load_match_details()

    loaded = rows(
        "league_id, season, toUInt32(fixture_id), payload", "raw_match_details"
    )
    assert [row[:3] for row in loaded] == [[LEAGUE, SEASON, 1], [LEAGUE, SEASON, 2]]
    assert [json.loads(row[3]) for row in loaded] == details
    assert_recent("raw_match_details")
    assert_recent("raw_match_details", "source_modified_at")
    # The time ClickHouse stored is the one the S3 listing shows.
    assert clickhouse.find_changed_match_objects() == []


def test_players_are_loaded_with_their_ids(config, monkeypatch):
    items = [{"player": {"id": 7, "name": "A"}}, {"player": {"id": 8, "name": "B"}}]
    ingest(monkeypatch, config, "players_statistics", items)

    clickhouse.load_player_snapshot("players", LEAGUE, SEASON, SNAPSHOT)

    loaded = rows(
        "league_id, season, snapshot_date, toUInt32(player_id), payload", "raw_players"
    )
    assert [row[:4] for row in loaded] == [
        [LEAGUE, SEASON, SNAPSHOT, 7],
        [LEAGUE, SEASON, SNAPSHOT, 8],
    ]
    assert [json.loads(row[4]) for row in loaded] == items
    assert_recent("raw_players")


def test_injuries_are_loaded_with_their_ids(config, monkeypatch):
    item = {"player": {"id": 7, "reason": "Knee Injury"}, "fixture": {"id": 1}}
    ingest(monkeypatch, config, "injuries", [item])

    clickhouse.load_player_snapshot("injuries", LEAGUE, SEASON, SNAPSHOT)

    [loaded] = rows(
        "league_id, season, snapshot_date, toUInt32(fixture_id), "
        "toUInt32(player_id), payload",
        "raw_injuries",
    )
    assert loaded[:5] == [LEAGUE, SEASON, SNAPSHOT, 1, 7]
    assert json.loads(loaded[5]) == item
    assert_recent("raw_injuries")


def test_sidelined_keeps_requested_players_the_api_left_out(config, monkeypatch):
    players = [{"player": {"id": 7}}, {"player": {"id": 8}}]
    ingest(monkeypatch, config, "players_statistics", players)
    period = {"type": "Knee Injury", "start": "2023-08-01", "end": "2023-09-01"}
    answer(monkeypatch, sidelined, [{"id": 7, "sidelined": [period]}])
    sidelined.run_sidelined_pipeline(config, SNAPSHOT, LEAGUE, SEASON)

    clickhouse.load_player_snapshot("sidelined", LEAGUE, SEASON, SNAPSHOT)

    loaded = rows(
        "league_id, season, snapshot_date, toUInt32(player_id), periods",
        "raw_sidelined",
    )
    assert [row[:4] for row in loaded] == [
        [LEAGUE, SEASON, SNAPSHOT, 7],
        [LEAGUE, SEASON, SNAPSHOT, 8],
    ]
    assert [json.loads(row[4]) for row in loaded] == [[period], []]
    assert_recent("raw_sidelined")


def test_transfermarkt_keeps_the_dates_of_the_file(config, monkeypatch):
    # An extra column, as the real files have more than the warehouse reads.
    files = {
        "players": {
            "player_id": "7",
            "extra": "x",
            "name": "Émile, Jr.",
            "date_of_birth": "2000-01-01 00:00:00",
            "country_of_citizenship": "France",
        },
        "player_valuations": {
            "player_id": "7",
            "extra": "x",
            "date": "2024-06-01",
            "market_value_in_eur": "500000",
            "current_club_name": "Ajax",
        },
    }

    def download(url, path, timeout):
        content = files[path.name.partition(".")[0]]
        with gzip.open(path, "wt", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, content)
            writer.writeheader()
            writer.writerow(content)
        return {}

    monkeypatch.setattr(transfermarkt, "download_file", download)
    transfermarkt.run_transfermarkt_pipeline(config, BUCKET, SNAPSHOT)

    clickhouse.load_transfermarkt(SNAPSHOT)

    assert rows(
        "snapshot_date, toUInt32(player_id), name, date_of_birth, "
        "country_of_citizenship",
        "raw_transfermarkt_players",
    ) == [[SNAPSHOT, 7, "Émile, Jr.", "2000-01-01 00:00:00", "France"]]
    # The key holds date=2026-11-01, which must not replace the column of the file.
    assert rows(
        "snapshot_date, toUInt32(player_id), date, market_value_in_eur, "
        "current_club_name",
        "raw_transfermarkt_player_valuations",
    ) == [[SNAPSHOT, 7, "2024-06-01", "500000", "Ajax"]]
    assert_recent("raw_transfermarkt_players")
    assert_recent("raw_transfermarkt_player_valuations")
