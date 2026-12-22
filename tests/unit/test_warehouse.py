from datetime import UTC, datetime

import pytest
import yaml
from click.testing import CliRunner

from football_pipeline.core.config import DEFAULT_CONFIG_PATH, read_config
from football_pipeline.services import ingestion
from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.cli import cli as warehouse_cli


@pytest.mark.parametrize(
    "template",
    [
        None,  # the template of the real config
        "another/layout/{league}/{season}/date={snapshot_date}",
        # Ingestion appends a filter the template lacks, so the URL must too.
        "raw/api_football/fixtures/league_id={league}/date={snapshot_date}",
    ],
)
def test_build_fixtures_s3_url_matches_ingestion_key(monkeypatch, tmp_path, template):
    config = read_config(DEFAULT_CONFIG_PATH)
    if template:
        config["api"]["endpoints"]["fixtures"]["s3_template"] = template
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config))
    monkeypatch.setenv("PIPELINE_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "test-bucket")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    uploaded = []
    monkeypatch.setattr(ingestion, "fetch_data", lambda **kwargs: {"response": [{}]})
    monkeypatch.setattr(
        ingestion, "upload_to_s3", lambda data, bucket, key: uploaded.append(key)
    )
    config.update(api_football_key="test-key", aws_s3_landing_bucket="test-bucket")

    ingestion.run_ingestion_pipeline(
        "fixtures", "2026-11-07", config, league_id=39, season=2023
    )
    url = clickhouse.build_fixtures_s3_url(39, 2023, "2026-11-07")

    assert url == f"https://test-bucket.s3.eu-central-1.amazonaws.com/{uploaded[0]}"


def test_read_statements_splits_create_tables():
    statements = clickhouse.read_statements("create_tables.sql")

    assert len(statements) == 10
    assert all(
        "CREATE TABLE IF NOT EXISTS" in s or "ADD COLUMN IF NOT EXISTS" in s
        for s in statements
    )


def test_load_fixtures_fails_on_empty_snapshot(monkeypatch):
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(clickhouse, "run_sql_file", lambda *args, **kwargs: None)
    monkeypatch.setattr(clickhouse, "load_raw_snapshot", lambda *args: None)
    monkeypatch.setattr(clickhouse, "execute", lambda *args, **kwargs: "0")

    with pytest.raises(ValueError, match="No fixtures found"):
        clickhouse.load_fixtures(39, 2023, "2026-11-07")


def test_load_raw_snapshot_sends_escaped_keys_outside_params(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key-id")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "se'cret")
    captured = {}

    def fake_execute(statement, params=None):
        captured.update(statement=statement, params=params)
        return ""

    monkeypatch.setattr(clickhouse, "execute", fake_execute)

    clickhouse.load_raw_snapshot({"s3_url": "https://example/data.json.gz"})

    assert "'key-id', 'se\\'cret'" in captured["statement"]
    assert captured["params"] == {"s3_url": "https://example/data.json.gz"}


@pytest.mark.parametrize(
    ("zero_id_rows", "expected"),
    [
        ("2", ["create_tables.sql", "delete", "load raw"]),
        ("0", ["create_tables.sql", "load raw"]),
    ],
)
def test_load_fixtures_deletes_unreplaceable_rows_only_when_present(
    monkeypatch, zero_id_rows, expected
):
    steps = []

    def fake_execute(statement, params=None):
        if statement.startswith("DELETE"):
            steps.append("delete")
        if "fixture_id = 0" in statement:
            return zero_id_rows
        return "380"

    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(clickhouse, "execute", fake_execute)
    monkeypatch.setattr(
        clickhouse, "run_sql_file", lambda name, params=None: steps.append(name)
    )
    monkeypatch.setattr(
        clickhouse, "load_raw_snapshot", lambda params: steps.append("load raw")
    )

    clickhouse.load_fixtures(39, 2023, "2026-11-07")

    assert steps == expected


def test_only_new_or_changed_match_objects_are_loaded(monkeypatch):
    def modified(second):
        return datetime.fromtimestamp(second, UTC)

    prefix = "raw/api_football/match_details/fixture_id="
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(
        clickhouse,
        "list_s3_objects",
        lambda bucket, key_prefix: {
            f"{prefix}1/data.json.gz": modified(100),
            f"{prefix}2/data.json.gz": modified(250),
            f"{prefix}3/data.json.gz": modified(100),
        },
    )
    monkeypatch.setattr(clickhouse, "execute", lambda *args: "1\t100\n2\t200")

    assert clickhouse.find_changed_match_objects() == [2, 3]


@pytest.mark.parametrize(
    ("changed", "selectors"),
    [([], []), ([5], ["5"]), ([5, 6, 7], ["{5,6}", "7"])],
)
def test_match_objects_are_loaded_in_batches(monkeypatch, changed, selectors):
    urls = []
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(clickhouse, "MATCHES_PER_INSERT", 2)
    monkeypatch.setattr(clickhouse, "run_sql_file", lambda *args: None)
    monkeypatch.setattr(clickhouse, "delete_if_present", lambda *args: None)
    monkeypatch.setattr(clickhouse, "find_changed_match_objects", lambda: changed)
    monkeypatch.setattr(
        clickhouse, "load_raw_snapshot", lambda params, sql: urls.append(params)
    )

    clickhouse.load_match_details()

    assert [url["s3_url"].partition("fixture_id=")[2] for url in urls] == [
        f"{selector}/data.json.gz" for selector in selectors
    ]


def test_match_rows_without_ids_are_removed_before_looking_for_changes(monkeypatch):
    steps = []
    monkeypatch.setattr(clickhouse, "run_sql_file", lambda *args: None)
    monkeypatch.setattr(
        clickhouse, "delete_if_present", lambda *args: steps.append(args)
    )
    monkeypatch.setattr(
        clickhouse, "find_changed_match_objects", lambda: steps.append("find") or []
    )

    clickhouse.load_match_details()

    assert steps == [("raw_match_details", "league_id = 0 OR season = 0", {}), "find"]


@pytest.mark.parametrize(("matching", "deletes"), [("3", True), ("0", False)])
def test_delete_runs_only_when_rows_match(monkeypatch, matching, deletes):
    statements = []

    def fake_execute(statement, params=None):
        statements.append(statement)
        return matching

    monkeypatch.setattr(clickhouse, "execute", fake_execute)

    clickhouse.delete_if_present("raw_players", "snapshot_date = '2026-11-27'", {})

    assert statements[0] == (
        "SELECT count() FROM raw_players WHERE snapshot_date = '2026-11-27'"
    )
    assert any(s.startswith("DELETE") for s in statements) == deletes


@pytest.mark.parametrize(
    ("dataset", "team_id", "loaded", "scope", "fails"),
    [
        ("players", None, "5", 0, False),
        ("players", 194, "5", 194, False),
        ("sidelined", None, "0", 0, True),
        ("injuries", None, "0", 0, False),
    ],
)
def test_load_player_snapshot(monkeypatch, dataset, team_id, loaded, scope, fails):
    statements = []

    def fake_execute(statement, params=None):
        statements.append(statement)
        return loaded

    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(clickhouse, "execute", fake_execute)
    monkeypatch.setattr(clickhouse, "run_sql_file", lambda *args: None)
    monkeypatch.setattr(
        clickhouse,
        "read_json_from_s3",
        lambda *args: {"_metadata": {"ingested_at": "2026-11-27T06:00:00+00:00"}},
    )
    steps = []
    monkeypatch.setattr(
        clickhouse, "load_raw_snapshot", lambda *args: steps.append("insert")
    )
    monkeypatch.setattr(
        clickhouse,
        "delete_if_present",
        lambda table, condition, params: steps.append(
            (
                table,
                "snapshot_team_id" in condition,
                "ingested_at <" in condition,
                params["team_id"],
            )
        ),
    )
    arguments = (dataset, 88, 2023, "2026-11-27", team_id)

    if fails:
        with pytest.raises(ValueError, match="No rows found"):
            clickhouse.load_player_snapshot(*arguments)
        assert steps == ["insert"]
    else:
        clickhouse.load_player_snapshot(*arguments)
        assert steps == ["insert", (f"raw_{dataset}", True, True, scope)]


def test_team_zero_cannot_replace_the_league_snapshot():
    arguments = "--dataset injuries --league-id 88 --season 2023 --team-id 0"

    result = CliRunner().invoke(
        warehouse_cli,
        ["load-player-snapshot", *arguments.split(), "--snapshot-date", "2026-11-27"],
    )

    assert result.exit_code == 2
    assert "--team-id" in result.output
