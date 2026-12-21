"""Runs the market value models against a real ClickHouse."""

import pytest

from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.transform import build_transfermarkt_staging

BORN = "2000-01-02"


@pytest.fixture
def profiles(database):
    clickhouse.execute(
        "CREATE TABLE stg_players (player_id UInt64, player_name String, "
        "first_name String, last_name String, birth_date Nullable(Date32)) "
        "ENGINE = MergeTree ORDER BY player_id"
    )


def our_player(player_id, first, last, short="", born=BORN):
    clickhouse.execute(
        "INSERT INTO stg_players VALUES ({id:UInt64}, {short:String}, "
        "{first:String}, {last:String}, {born:Nullable(Date32)})",
        {"id": player_id, "short": short, "first": first, "last": last, "born": born},
    )


def their_player(player_id, name, born=BORN, snapshot="2026-11-28"):
    clickhouse.execute(
        "INSERT INTO raw_transfermarkt_players VALUES ({snapshot:Date}, "
        "{id:UInt64}, now(), {name:String}, {born:String}, 'Belgium')",
        {
            "snapshot": snapshot,
            "id": player_id,
            "name": name,
            "born": f"{born} 00:00:00",
        },
    )


def valuation(player_id, date, value, snapshot="2026-11-28"):
    clickhouse.execute(
        "INSERT INTO raw_transfermarkt_player_valuations VALUES ({snapshot:Date}, "
        "{id:UInt64}, {date:String}, now(), {value:String}, 'Club')",
        {"snapshot": snapshot, "id": player_id, "date": date, "value": value},
    )


def query(sql):
    return clickhouse.execute(sql).splitlines()


def matches():
    return query(
        "SELECT player_id, transfermarkt_player_id, match_rule, players_sharing_match "
        "FROM stg_transfermarkt_matches ORDER BY player_id"
    )


def test_the_strongest_rule_with_one_candidate_wins(profiles):
    our_player(1, "Jérémy", "Doe")
    their_player(11, "Jeremy Doe")
    their_player(12, "Peter Doe")
    our_player(2, "João Pedro", "Silva Costa", born="2001-01-01")
    their_player(21, "Pedro Costa", born="2001-01-01")
    their_player(22, "Rui Costa", born="2001-01-01")
    our_player(3, "Benjamin", "Chilwell", born="2002-01-01")
    their_player(31, "Ben Chilwell", born="2002-01-01")
    valuation(11, "2024-06-01", "100000")

    build_transfermarkt_staging()

    assert matches() == [
        "1\t11\tfull_name\t1",
        "2\t21\tname_within_name\t1",
        "3\t31\tsurname\t1",
    ]


def test_no_match_without_one_candidate_of_the_birth_date(profiles):
    our_player(1, "John", "Smith")
    their_player(11, "Adam Smith")
    their_player(12, "Paul Smith")
    our_player(2, "Marc", "Jones", born="2001-01-01")
    their_player(21, "Marc Jones", born="2001-01-02")
    our_player(3, "Tom", "Brown", born=None)
    their_player(31, "Tom Brown")
    valuation(11, "2024-06-01", "100000")

    build_transfermarkt_staging()

    assert matches() == []


def test_players_on_one_match_are_counted(profiles):
    our_player(1, "Stef", "Nijland")
    our_player(2, "Stef", "Nijland")
    their_player(11, "Stef Nijland")
    valuation(11, "2024-06-01", "100000")

    build_transfermarkt_staging()

    assert matches() == ["1\t11\tfull_name\t2", "2\t11\tfull_name\t2"]


def test_a_surname_match_yields_to_a_stronger_one(profiles):
    our_player(1, "Matija", "Sarkic")
    our_player(2, "Oliver", "Sarkic")
    their_player(11, "Matija Sarkic")
    valuation(11, "2024-06-01", "100000")

    build_transfermarkt_staging()

    assert matches() == ["1\t11\tfull_name\t1"]


def test_a_name_suffix_is_not_a_shared_surname(profiles):
    our_player(1, "Daniel", "Araujo Junior", short="Daniel Júnior")
    their_player(11, "Junior Olaitan")
    our_player(2, "Carlos", "Pereira Neto", born="2001-01-01")
    their_player(21, "Rui Neto", born="2001-01-01")
    valuation(11, "2024-06-01", "100000")

    build_transfermarkt_staging()

    assert matches() == []


def test_a_rejected_pair_is_not_matched(profiles):
    our_player(49934, "Wanderson", "Souza Carneiro")
    their_player(257139, "Leandro Souza")
    valuation(257139, "2024-06-01", "100000")

    build_transfermarkt_staging()

    assert matches() == []


def test_a_reviewed_pair_is_matched(profiles):
    our_player(64182, "Denilson", "Pereira Junior")
    their_player(271498, "Deni Júnior")
    valuation(271498, "2024-06-01", "100000")

    build_transfermarkt_staging()

    assert matches() == ["64182\t271498\treviewed\t1"]


def test_staging_holds_the_latest_snapshot(profiles):
    their_player(11, "Old Name", snapshot="2026-09-01")
    their_player(12, "Gone Player", snapshot="2026-09-01")
    their_player(11, "New Name")
    valuation(11, "2024-06-01", "100000", snapshot="2026-09-01")
    valuation(11, "2024-06-01", "150000")
    valuation(11, "2024-12-01", "")

    build_transfermarkt_staging()

    assert query("SELECT player_name FROM stg_transfermarkt_players") == ["New Name"]
    assert query(
        "SELECT valuation_date, market_value_eur FROM stg_transfermarkt_valuations"
    ) == ["2024-06-01\t150000"]


@pytest.mark.parametrize("valued", ["2026-09-01", None])
def test_tables_of_different_snapshots_fail_the_build(profiles, valued):
    their_player(11, "Old Name", snapshot="2026-09-01")
    their_player(11, "New Name")
    if valued:
        valuation(11, "2024-06-01", "100000", snapshot=valued)

    with pytest.raises(RuntimeError, match="dbt build failed"):
        build_transfermarkt_staging()

    # Once the other file of the snapshot is loaded, the build passes.
    valuation(11, "2024-06-01", "100000")
    build_transfermarkt_staging()
