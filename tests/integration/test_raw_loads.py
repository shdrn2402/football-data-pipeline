"""The path from the ingestion step through S3 into the raw tables.

The real services write the objects and the real SQL reads them, so a change of the
envelope, of a key or of a JSON path in one of them fails here. Only the source is
replaced, and AWS S3 by a local server.
"""

import csv
import gzip
import json
import os
import time
import uuid
from datetime import datetime

import boto3
import pytest

from football_pipeline.core.config import read_config
from football_pipeline.services import (
    ingestion,
    match_details,
    sidelined,
    transfermarkt,
)
from football_pipeline.storage.s3 import pack_json, unpack_json
from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.transform import build_player_staging

SNAPSHOT = "2026-11-01"
LEAGUE, SEASON = 88, 2023


@pytest.fixture
def config(database, monkeypatch):
    """The real config with an empty bucket on the local S3 server."""
    # The tests and ClickHouse may run in different networks.
    server = os.environ.get("S3_TEST_URL", "http://127.0.0.1:5000")
    server_for_clickhouse = os.environ.get("S3_TEST_CLICKHOUSE_URL", "http://s3:5000")
    # A name of its own, so the cleanup never empties a bucket of someone else.
    name = f"landing-test-{uuid.uuid4().hex}"
    # Without these boto3 would use the real account of the developer.
    monkeypatch.setenv("AWS_ENDPOINT_URL_S3", server)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", name)
    monkeypatch.setattr(
        clickhouse,
        "build_s3_url",
        lambda key: f"{server_for_clickhouse}/{name}/{key}",
    )

    bucket = boto3.resource("s3").Bucket(name)
    bucket.create()
    settings = read_config()
    settings["api"]["limits"]["delay_seconds"] = 0
    yield {**settings, "api_football_key": "test", "aws_s3_landing_bucket": name}
    bucket.objects.all().delete()
    bucket.delete()


def answer(monkeypatch, service, items):
    """Makes the API answer a service with these items."""
    monkeypatch.setattr(
        service,
        "fetch_data",
        lambda **_: {"results": len(items), "response": items},
    )


def ingest(monkeypatch, config, endpoint, items, team_id=None):
    answer(monkeypatch, ingestion, items)
    ingestion.run_ingestion_pipeline(
        endpoint, SNAPSHOT, config, league_id=LEAGUE, season=SEASON, team_id=team_id
    )


def rows(columns, table):
    result = clickhouse.execute(
        f"SELECT {columns} FROM {table} FINAL ORDER BY ALL FORMAT JSONCompactEachRow"
    )
    return [json.loads(line) for line in result.splitlines()]


def stored(config, name):
    """The objects whose key contains the name, in the order of their keys."""
    bucket = boto3.resource("s3").Bucket(config["aws_s3_landing_bucket"])
    return [item for item in bucket.objects.all() if f"/{name}/" in item.key]


def ingested_at(item):
    """The time written into an object, in milliseconds like the raw tables."""
    text = unpack_json(item.get()["Body"].read())["_metadata"]["ingested_at"]
    return int(datetime.fromisoformat(text).timestamp() * 1000)


def modified_at(item):
    return int(item.last_modified.timestamp())


def loaded_times(table, column="toUnixTimestamp64Milli(ingested_at)"):
    return [int(value) for [value] in rows(f"DISTINCT {column}", table)]


def wait_for_the_next_second():
    """S3 keeps modification times in seconds, so a load must start in a later one."""
    time.sleep(1.1)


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
    [item] = stored(config, "fixtures")
    assert loaded_times("raw_fixtures") == [ingested_at(item)]


def match_rows():
    loaded = rows(
        "league_id, season, toUInt32(fixture_id), payload", "raw_match_details"
    )
    return [[*row[:3], json.loads(row[3])] for row in loaded]


def test_match_details_are_loaded_once_until_they_change(config, monkeypatch):
    ingest(monkeypatch, config, "fixtures", [fixture(1), fixture(2)])
    details = [
        {**fixture(item), "events": [], "lineups": [], "statistics": [], "players": []}
        for item in (1, 2)
    ]
    answer(monkeypatch, match_details, details)
    match_details.run_match_details_pipeline(config, SNAPSHOT, LEAGUE, SEASON)

    wait_for_the_next_second()

    # Two objects are read by one brace list.
    clickhouse.load_match_details()

    assert match_rows() == [
        [LEAGUE, SEASON, item["fixture"]["id"], item] for item in details
    ]
    objects = stored(config, "match_details")
    assert loaded_times("raw_match_details") == sorted(map(ingested_at, objects))
    assert loaded_times(
        "raw_match_details", "toUnixTimestamp(source_modified_at)"
    ) == sorted(set(map(modified_at, objects)))
    assert clickhouse.find_changed_match_objects() == []

    # An uncompressed object left from before the compression is not a match object.
    boto3.client("s3").put_object(
        Bucket=config["aws_s3_landing_bucket"],
        Key=objects[0].key.removesuffix(".gz"),
        Body=b"{}",
    )
    assert clickhouse.find_changed_match_objects() == []

    details[1]["events"] = [{"type": "Goal"}]
    answer(monkeypatch, match_details, [details[1]])
    match_details.run_match_details_pipeline(config, SNAPSHOT, fixture_id=2)
    assert clickhouse.find_changed_match_objects() == [2]

    clickhouse.load_match_details()

    assert [row[3] for row in match_rows()] == details


def test_a_match_without_a_league_never_blocks_its_corrected_version(
    config, monkeypatch
):
    def download(league):
        details = {**fixture(1), "league": league, "players": []}
        sections = {"events": [], "lineups": [], "statistics": []}
        answer(monkeypatch, match_details, [{**details, **sections}])
        match_details.run_match_details_pipeline(config, SNAPSHOT, fixture_id=1)

    def keys():
        return rows("league_id, season, toUInt32(fixture_id)", "raw_match_details")

    # An object written before the ingestion step rejected such a match.
    with monkeypatch.context() as patch:
        patch.setattr(match_details, "find_missing_ids", lambda item: [])
        download({"id": None, "season": SEASON})
    clickhouse.load_match_details()
    assert keys() == [[0, SEASON, 1]]
    # Still broken: loaded again, so the dbt test keeps reporting it.
    clickhouse.load_match_details()
    assert keys() == [[0, SEASON, 1]]

    download({"id": LEAGUE, "season": SEASON})
    clickhouse.load_match_details()
    assert keys() == [[LEAGUE, SEASON, 1]]

    # A broken answer leaves the good object and its row as they are.
    before = stored(config, "match_details")[0].get()["Body"].read()
    with pytest.raises(ValueError, match="league id"):
        download({"id": 0, "season": SEASON})
    assert stored(config, "match_details")[0].get()["Body"].read() == before
    clickhouse.load_match_details()
    assert keys() == [[LEAGUE, SEASON, 1]]


def test_a_correction_that_empties_a_match_reaches_staging(config, monkeypatch):
    entry = {"player": {"id": 7}, "statistics": [{"games": {"minutes": 90}}]}
    full = {
        **fixture(1),
        "events": [],
        "lineups": [{"team": {"id": 33}, "startXI": [{"player": {"id": 7}}]}],
        "statistics": [{"team": {"id": 33}, "statistics": []}],
        "players": [{"team": {"id": 33}, "players": [entry]}],
    }
    tables = ("stg_player_matches", "stg_match_listings", "stg_team_matches")

    def refresh(item):
        answer(monkeypatch, match_details, [item])
        match_details.run_match_details_pipeline(config, SNAPSHOT, fixture_id=1)
        clickhouse.load_match_details()
        build_player_staging()
        counts = [clickhouse.execute(f"SELECT count() FROM {name}") for name in tables]
        return [int(count) for count in counts]

    assert refresh(full) == [1, 2, 1]
    wait_for_the_next_second()
    assert refresh({**full, "lineups": [], "statistics": [], "players": []}) == [0] * 3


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
    [item] = stored(config, "players_statistics")
    assert loaded_times("raw_players") == [ingested_at(item)]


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
    [item] = stored(config, "injuries")
    assert loaded_times("raw_injuries") == [ingested_at(item)]


@pytest.mark.parametrize(
    ("dataset", "endpoint", "good", "broken"),
    [
        (
            "players",
            "players_statistics",
            {"player": {"id": 7}},
            [{"player": {"id": None}}, {"player": {"id": None}}, {"player": {}}],
        ),
        (
            "injuries",
            "injuries",
            {"player": {"id": 7}, "fixture": {"id": 1}},
            [
                {"player": {"id": 0, "name": "A"}, "fixture": {"id": 1}},
                {"player": {"id": 0, "name": "A"}, "fixture": {"id": 1}},
                {"player": {"id": 7}, "fixture": {}},
            ],
        ),
    ],
)
def test_records_without_an_id_do_not_collapse(
    config, monkeypatch, dataset, endpoint, good, broken
):
    ingest(monkeypatch, config, endpoint, [good, *broken])

    clickhouse.load_player_snapshot(dataset, LEAGUE, SEASON, SNAPSHOT)

    loaded = rows("missing_id_hash != 0, payload", f"raw_{dataset}")
    assert [json.loads(payload) for missing, payload in loaded if not missing] == [good]
    listed = [json.loads(payload) for missing, payload in loaded if missing]
    assert sorted(listed, key=json.dumps) == sorted(broken, key=json.dumps)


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
    [item] = stored(config, "sidelined")
    assert loaded_times("raw_sidelined") == [ingested_at(item)]


@pytest.mark.parametrize("dataset", ["players", "injuries", "sidelined"])
def test_league_and_team_snapshots_replace_only_themselves(
    config, monkeypatch, dataset
):
    def load(player_ids, team_id=None):
        items = [{"player": {"id": item}, "fixture": {"id": 1}} for item in player_ids]
        endpoint = "injuries" if dataset == "injuries" else "players_statistics"
        ingest(monkeypatch, config, endpoint, items, team_id)
        if dataset == "sidelined":
            answer(monkeypatch, sidelined, [{"id": player_ids[0], "sidelined": []}])
            sidelined.run_sidelined_pipeline(config, SNAPSHOT, LEAGUE, SEASON, team_id)
        clickhouse.load_player_snapshot(dataset, LEAGUE, SEASON, SNAPSHOT, team_id)

    def loaded():
        return rows("snapshot_team_id, toUInt32(player_id)", f"raw_{dataset}")

    load([7, 8])
    load([7, 9], team_id=194)
    assert loaded() == [[0, 7], [0, 8], [194, 7], [194, 9]]

    # A player who left the answer disappears from that snapshot only.
    load([7], team_id=194)
    assert loaded() == [[0, 7], [0, 8], [194, 7]]
    load([8])
    assert loaded() == [[0, 8], [194, 7]]


def test_a_failed_load_keeps_the_stored_snapshot(config, monkeypatch):
    players = [{"player": {"id": 7}}, {"player": {"id": 8}}]
    ingest(monkeypatch, config, "players_statistics", players)
    clickhouse.load_player_snapshot("players", LEAGUE, SEASON, SNAPSHOT)
    before = rows("*", "raw_players")
    ingest(monkeypatch, config, "players_statistics", players[:1])

    def fail(*_):
        raise RuntimeError("S3 is unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(clickhouse, "load_raw_snapshot", fail)
        with pytest.raises(RuntimeError, match="S3 is unavailable"):
            clickhouse.load_player_snapshot("players", LEAGUE, SEASON, SNAPSHOT)
    assert rows("*", "raw_players") == before

    # A failure after the insert leaves the old rows beside the new ones.
    with monkeypatch.context() as patch:
        patch.setattr(clickhouse, "delete_if_present", fail)
        with pytest.raises(RuntimeError, match="S3 is unavailable"):
            clickhouse.load_player_snapshot("players", LEAGUE, SEASON, SNAPSHOT)
    assert rows("toUInt32(player_id)", "raw_players") == [[7], [8]]

    clickhouse.load_player_snapshot("players", LEAGUE, SEASON, SNAPSHOT)
    assert rows("toUInt32(player_id)", "raw_players") == [[7]]


def test_an_emptied_injuries_snapshot_removes_the_stored_rows(config, monkeypatch):
    item = {"player": {"id": 7}, "fixture": {"id": 1}}
    ingest(monkeypatch, config, "injuries", [item])
    clickhouse.load_player_snapshot("injuries", LEAGUE, SEASON, SNAPSHOT)
    assert len(rows("*", "raw_injuries")) == 1

    ingest(monkeypatch, config, "injuries", [])
    clickhouse.load_player_snapshot("injuries", LEAGUE, SEASON, SNAPSHOT)

    assert rows("*", "raw_injuries") == []


def test_a_players_snapshot_without_rows_does_not_replace_the_stored_one(
    config, monkeypatch
):
    ingest(monkeypatch, config, "players_statistics", [{"player": {"id": 7}}])
    clickhouse.load_player_snapshot("players", LEAGUE, SEASON, SNAPSHOT)
    [item] = stored(config, "players_statistics")
    envelope = unpack_json(item.get()["Body"].read())
    envelope["_metadata"]["ingested_at"] = "2099-01-01T00:00:00+00:00"
    envelope["payload"]["response"] = []
    item.put(Body=pack_json(envelope))

    with pytest.raises(ValueError, match="No rows found"):
        clickhouse.load_player_snapshot("players", LEAGUE, SEASON, SNAPSHOT)

    assert rows("toUInt32(player_id)", "raw_players") == [[7]]


@pytest.mark.parametrize("dataset", ["players", "injuries"])
def test_loading_the_same_object_again_changes_nothing(config, monkeypatch, dataset):
    endpoint = "injuries" if dataset == "injuries" else "players_statistics"
    items = [
        {"player": {"id": 7}, "fixture": {"id": 1}},
        {"player": {"id": None}, "fixture": {"id": 1}},
    ]
    ingest(monkeypatch, config, endpoint, items)
    clickhouse.load_player_snapshot(dataset, LEAGUE, SEASON, SNAPSHOT)
    before = rows("*", f"raw_{dataset}")

    clickhouse.load_player_snapshot(dataset, LEAGUE, SEASON, SNAPSHOT)

    assert len(before) == 2
    assert rows("*", f"raw_{dataset}") == before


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
    transfermarkt.run_transfermarkt_pipeline(
        config, config["aws_s3_landing_bucket"], SNAPSHOT
    )

    wait_for_the_next_second()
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
    for name in files:
        [item] = stored(config, name)
        assert loaded_times(
            f"raw_transfermarkt_{name}", "toUnixTimestamp(ingested_at)"
        ) == [modified_at(item)]
