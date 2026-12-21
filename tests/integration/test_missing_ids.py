"""Records without an ID: a few are quarantined, many fail the build."""

import json

import pytest

from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.transform import build_player_staging

# Raw tables as they were before missing_id_hash.
OLD_RAW_PLAYERS = """
CREATE TABLE raw_players
(
    league_id UInt32,
    season UInt16,
    snapshot_date Date,
    player_id UInt64,
    ingested_at DateTime64(3, 'UTC'),
    payload String
)
ENGINE = ReplacingMergeTree(ingested_at)
PARTITION BY (league_id, season)
ORDER BY (league_id, season, snapshot_date, player_id)
"""


def insert(table, good, broken, day="2026-11-01", league_id=88, team_id=0):
    """Adds a snapshot with this many records with and without a player ID."""
    records = [
        {
            "league_id": league_id,
            "season": 2023,
            "snapshot_date": day,
            "player_id": number if number <= good else 0,
            "ingested_at": f"{day} 00:00:00.000",
            "payload": json.dumps({"fixture": {"date": f"{day}T18:00:00+00:00"}}),
            "missing_id_hash": 0 if number <= good else number,
            "snapshot_team_id": team_id,
            **({"fixture_id": league_id} if table == "raw_injuries" else {}),
        }
        for number in range(1, good + broken + 1)
    ]
    lines = "\n".join(map(json.dumps, records))
    clickhouse.execute(f"INSERT INTO {table} FORMAT JSONEachRow\n{lines}")


def count(table):
    return int(clickhouse.execute(f"SELECT count() FROM {table}"))


@pytest.mark.parametrize(
    ("table", "staging"),
    [("raw_players", "stg_players"), ("raw_injuries", "stg_injuries")],
)
def test_a_few_records_without_an_id_are_quarantined(database, table, staging):
    # 5 of 100 is the threshold itself, which is still allowed.
    insert(table, good=95, broken=5)

    build_player_staging()

    assert count(staging) == 95
    assert count("quarantined_records") == 5

    # The next snapshot has them right.
    insert(table, good=100, broken=0, day="2026-11-02")
    build_player_staging()

    assert count("quarantined_records") == 0


@pytest.mark.parametrize(
    ("table", "staging"),
    [("raw_players", "stg_players"), ("raw_injuries", "stg_injuries")],
)
def test_many_records_without_an_id_fail_without_changing_staging(
    database, table, staging
):
    insert(table, good=10, broken=0)
    build_player_staging()

    # A large healthy league does not hide the broken one.
    insert(table, good=94, broken=6, day="2026-11-02")
    insert(table, good=1000, broken=0, day="2026-11-02", league_id=40)
    with pytest.raises(RuntimeError):
        build_player_staging()

    assert count(staging) == 10

    # A repaired snapshot unblocks the build.
    insert(table, good=100, broken=0, day="2026-11-03")
    build_player_staging()


@pytest.mark.parametrize("table", ["raw_players", "raw_injuries"])
def test_a_team_snapshot_does_not_hide_broken_records_of_its_league(database, table):
    insert(table, good=90, broken=10)
    insert(table, good=10, broken=0, day="2026-11-02", team_id=194)

    with pytest.raises(RuntimeError):
        build_player_staging()


@pytest.mark.parametrize("day", ["2026-11-01", "2026-11-02"])
@pytest.mark.parametrize("table", ["raw_players", "raw_injuries"])
def test_broken_records_of_a_team_do_not_count_towards_its_league(database, table, day):
    insert(table, good=20, broken=1)
    insert(table, good=0, broken=10, day=day, team_id=194)

    build_player_staging()

    assert count("quarantined_records") == 1


def test_one_broken_record_of_a_small_snapshot_does_not_fail(database):
    insert("raw_injuries", good=3, broken=1)

    build_player_staging()

    assert count("stg_injuries") == 3
    assert count("quarantined_records") == 1


def test_only_broken_profiles_stop_the_profiles(database):
    insert("raw_players", good=10, broken=1)
    insert("raw_injuries", good=0, broken=10)

    build_player_staging(profiles_only=True)

    assert count("stg_players") == 10
    assert count("quarantined_records") == 11

    insert("raw_players", good=20, broken=10, day="2026-11-02")
    with pytest.raises(RuntimeError):
        build_player_staging(profiles_only=True)

    assert count("stg_players") == 10


def test_rows_without_a_hash_are_checked_too(database):
    """Rows loaded before the column, or by an older image after a rollback."""
    for fixture_id in (1, 2):
        clickhouse.execute(
            "INSERT INTO raw_injuries (league_id, season, snapshot_date, "
            "fixture_id, player_id, ingested_at, payload) "
            "VALUES (88, 2023, '2026-11-01', {id:UInt64}, 0, now(), '{}')",
            {"id": fixture_id},
        )

    with pytest.raises(RuntimeError):
        build_player_staging()


def test_an_injury_without_a_match_is_quarantined(database):
    clickhouse.execute(
        "INSERT INTO raw_injuries VALUES (88, 2023, '2026-11-01', 0, 7, now(), '{}', 5, 0)"
    )

    build_player_staging()

    assert count("stg_injuries") == 0
    assert count("quarantined_records") == 1


def test_an_existing_table_gets_the_column_and_keeps_its_rows(database):
    clickhouse.execute("DROP TABLE raw_players")
    clickhouse.execute(OLD_RAW_PLAYERS)
    clickhouse.execute(
        "INSERT INTO raw_players VALUES (88, 2023, '2026-11-01', 1, now(), '{}')"
    )

    # Every load runs the file, so it has to work repeatedly.
    clickhouse.run_sql_file("create_tables.sql")
    clickhouse.run_sql_file("create_tables.sql")
    insert("raw_players", good=1, broken=2)
    clickhouse.execute("OPTIMIZE TABLE raw_players FINAL")

    # The rows of player 1 collapse, the two broken ones do not.
    assert count("raw_players") == 3


def test_older_tables_get_the_scope_and_stay_league_snapshots(database):
    """Tables with missing_id_hash, but made before snapshot_team_id."""
    keys = {
        "raw_players": "player_id, missing_id_hash",
        "raw_sidelined": "player_id",
        "raw_injuries": "fixture_id, player_id, missing_id_hash",
    }
    for table, key in keys.items():
        clickhouse.execute(f"RENAME TABLE {table} TO new_{table}")
        clickhouse.execute(
            f"CREATE TABLE {table} ENGINE = ReplacingMergeTree(ingested_at) "
            "PARTITION BY (league_id, season) "
            f"ORDER BY (league_id, season, snapshot_date, {key}) "
            f"AS SELECT * EXCEPT snapshot_team_id FROM new_{table}"
        )
        clickhouse.execute(
            f"INSERT INTO {table} (league_id, season, snapshot_date, player_id, "
            "ingested_at) VALUES (88, 2023, '2026-11-01', 1, now())"
        )

    clickhouse.run_sql_file("create_tables.sql")
    clickhouse.run_sql_file("create_tables.sql")

    for table, key in keys.items():
        # The same player in a team snapshot of that date is a row of its own.
        clickhouse.execute(
            f"INSERT INTO {table} (league_id, season, snapshot_date, player_id, "
            "ingested_at, snapshot_team_id) "
            "VALUES (88, 2023, '2026-11-01', 1, now(), 194)"
        )
        assert (
            clickhouse.execute(f"SELECT snapshot_team_id FROM {table} FINAL ORDER BY 1")
            == "0\n194"
        )
        assert clickhouse.execute(
            "SELECT sorting_key FROM system.tables "
            f"WHERE database = currentDatabase() AND name = '{table}'"
        ) == (f"league_id, season, snapshot_date, {key}, snapshot_team_id")
