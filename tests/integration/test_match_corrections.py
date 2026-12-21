"""A match whose later version lost a section, or moved, against a real ClickHouse."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.transform import build_player_staging

TABLES = ("stg_player_matches", "stg_match_listings", "stg_team_matches")
PLAYED = {
    "player": {"id": 1, "name": "A"},
    "statistics": [{"games": {"minutes": 90}, "passes": {"total": 10}}],
}
FULL = {
    "players": [{"team": {"id": 33}, "players": [PLAYED]}],
    "lineups": [{"team": {"id": 33}, "startXI": [{"player": {"id": 1}}]}],
    "statistics": [{"team": {"id": 33}, "statistics": []}],
}
EMPTY = {"players": [], "lineups": [], "statistics": []}


def insert_match(version, sections, fixture_id=1, league_id=88, day="2023-08-11"):
    """Inserts one version of a match; a higher version is a later download."""
    payload = {
        "fixture": {
            "id": fixture_id,
            "date": f"{day}T19:00:00+00:00",
            "status": {"short": "FT"},
        },
        "teams": {"home": {"id": 33}, "away": {"id": 50}},
        "goals": {"home": 2, "away": 1},
        **sections,
    }
    clickhouse.execute(
        "INSERT INTO raw_match_details VALUES ({league:UInt32}, 2023, {id:UInt64}, "
        "toDateTime64({version:UInt32}, 3, 'UTC'), {version:UInt32}, "
        "{payload:String})",
        {
            "league": league_id,
            "id": fixture_id,
            "version": version,
            "payload": json.dumps(payload),
        },
    )


def query(sql):
    return clickhouse.execute(sql).splitlines()


def staged(table, columns="fixture_id, league_id"):
    return query(f"SELECT DISTINCT {columns} FROM {table} ORDER BY ALL")


def deletes_of_old_versions():
    """The DELETEs of the post-hook. dbt itself deletes by the new rows."""
    return query(
        "SELECT table FROM system.mutations WHERE database = currentDatabase() "
        "AND command LIKE '%raw_match_details%' ORDER BY table"
    )


def test_a_match_that_lost_every_section_leaves_staging(database):
    insert_match(1, FULL)
    insert_match(1, FULL, fixture_id=2)
    build_player_staging()
    build_player_staging()
    assert deletes_of_old_versions() == []

    insert_match(2, EMPTY)
    build_player_staging()

    assert {table: staged(table) for table in TABLES} == {
        table: ["2\t88"] for table in TABLES
    }
    assert deletes_of_old_versions() == sorted(TABLES)
    build_player_staging()
    assert len(deletes_of_old_versions()) == len(TABLES)

    # The source delivers the section again.
    insert_match(3, FULL)
    build_player_staging()
    for table in TABLES:
        assert staged(table) == ["1\t88", "2\t88"]


@pytest.mark.parametrize(
    ("lost", "source"), [("players", "lineup"), ("lineups", "statistics")]
)
def test_listings_keep_the_source_that_is_left(database, lost, source):
    insert_match(1, FULL)
    build_player_staging()
    insert_match(2, {**FULL, lost: []})

    build_player_staging()

    assert staged("stg_match_listings", "source") == [source]
    assert staged("stg_player_matches") == ([] if lost == "players" else ["1\t88"])
    assert staged("stg_team_matches") == ["1\t88"]


@pytest.mark.parametrize("sections", [FULL, EMPTY])
def test_a_match_that_moved_to_another_league_uses_its_latest_version(
    database, sections
):
    insert_match(1, FULL)
    build_player_staging()
    insert_match(2, sections, league_id=40)

    # Raw keeps both rows, so the older one must not come back in a later run.
    for _ in range(2):
        build_player_staging()
        for table in TABLES:
            assert staged(table) == (["1\t40"] if sections == FULL else [])


def test_an_old_version_without_a_team_id_does_not_block_a_moved_match(database):
    insert_match(1, {**FULL, "players": [{"team": {"id": 0}, "players": [PLAYED]}]})
    with pytest.raises(RuntimeError):
        build_player_staging()

    insert_match(2, FULL, league_id=40)
    build_player_staging()

    assert staged("stg_player_matches") == ["1\t40"]


def test_a_match_that_fell_out_of_staging_returns_with_the_next_build(database):
    # What an insert that fails right after the delete of dbt would leave.
    insert_match(1, FULL)
    build_player_staging()
    for table in TABLES:
        clickhouse.execute(f"DELETE FROM {table} WHERE fixture_id = 1")

    build_player_staging()

    for table in TABLES:
        assert staged(table) == ["1\t88"]


def test_a_failed_build_keeps_the_stored_rows(database):
    insert_match(1, FULL)
    insert_match(1, FULL, fixture_id=2)
    build_player_staging()
    insert_match(2, EMPTY)
    # Its date cannot be read, so no new rows arrive.
    insert_match(2, FULL, fixture_id=2, day="broken")

    with pytest.raises(RuntimeError):
        build_player_staging()

    assert staged("stg_player_matches") == ["1\t88", "2\t88"]


def test_a_match_missing_from_raw_fails_and_is_not_removed(database):
    insert_match(1, FULL)
    insert_match(1, FULL, fixture_id=2)
    build_player_staging()
    clickhouse.execute("DELETE FROM raw_match_details WHERE fixture_id = 1")

    with pytest.raises(RuntimeError):
        build_player_staging()

    assert staged("stg_player_matches") == ["1\t88", "2\t88"]


def test_only_recent_matches_without_player_statistics_are_reported(database, capfd):
    def day(ago):
        return (datetime.now(UTC).date() - timedelta(days=ago)).isoformat()

    def reported():
        lines = capfd.readouterr().out.splitlines()
        name = "recent_matches_have_player_statistics"
        return [line for line in lines if "WARN" in line and name in line]

    no_counts = {"player": {"id": 1}, "statistics": [{"games": {"minutes": 90}}]}
    insert_match(1, FULL, fixture_id=1, day=day(1))
    insert_match(1, EMPTY, fixture_id=2, day=day(8))
    build_player_staging()
    assert not reported()

    insert_match(1, EMPTY, fixture_id=3, day=day(7))
    listed = {**FULL, "players": [{"team": {"id": 33}, "players": [no_counts]}]}
    insert_match(1, listed, fixture_id=4, day=day(1))
    build_player_staging()

    [line, *_] = reported()
    assert "WARN 2" in line
