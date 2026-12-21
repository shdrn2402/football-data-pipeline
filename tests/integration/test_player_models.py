"""Runs the player staging models against a real ClickHouse."""

import json

import pytest

from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.transform import build_player_staging


def player(player_id, minutes=90, substitute=False, number=0, name="", **statistics):
    games = {
        "minutes": minutes,
        "substitute": substitute,
        "rating": "7.5",
        "number": number,
    }
    return {
        "player": {"id": player_id, "name": name or f"Player {player_id}"},
        "statistics": [{"games": games, "cards": {"yellow": 0}, **statistics}],
    }


def listed(player_id, number, name):
    return {"player": {"id": player_id, "number": number, "name": name}}


def insert_match(
    version, players, fixture_id=1, team_id=33, starters=(), lineup=None, bench=()
):
    """Inserts one version of a match; a higher version is a later download."""
    payload = {
        "fixture": {
            "id": fixture_id,
            "date": "2023-08-11T19:00:00+00:00",
            "status": {"short": "FT"},
        },
        "teams": {"home": {"id": team_id}, "away": {"id": 50}},
        "goals": {"home": 2, "away": 1},
        "players": [{"team": {"id": team_id, "name": "Home"}, "players": players}],
        "lineups": [
            {
                "team": {"id": team_id},
                "startXI": lineup or [{"player": {"id": i}} for i in starters],
                "substitutes": list(bench),
            }
        ],
    }
    clickhouse.execute(
        "INSERT INTO raw_match_details VALUES (88, 2023, {id:UInt64}, "
        "toDateTime64({version:UInt32}, 3, 'UTC'), {version:UInt32}, "
        "{payload:String})",
        {"id": fixture_id, "version": version, "payload": json.dumps(payload)},
    )


def query(sql):
    return clickhouse.execute(sql).splitlines()


def staged_players():
    return query("SELECT player_id FROM stg_player_matches ORDER BY player_id")


def test_a_reloaded_match_is_replaced_as_a_whole(database):
    passes = {"passes": {"total": 10, "accuracy": "8"}}
    insert_match(1, [player(1, **passes), player(2, **passes)])
    insert_match(1, [player(7, **passes)], fixture_id=2)
    build_player_staging()
    build_player_staging()
    assert staged_players() == ["1", "2", "7"]

    insert_match(2, [player(1, **passes), player(3, **passes)])
    build_player_staging()

    assert staged_players() == ["1", "3", "7"]


def test_statistics_keep_missing_data_apart_from_zero(database):
    insert_match(
        1,
        [
            player(1, passes={"total": 44, "accuracy": "31"}, goals={"total": 1}),
            player(2, passes={"total": None, "accuracy": None}),
            player(3, minutes=None, substitute=True),
        ],
        starters=(1, 2),
    )
    # A match without any pass count has no player statistics.
    insert_match(1, [player(4)], fixture_id=2)

    build_player_staging()

    rows = query(
        "SELECT player_id, minutes_played, is_starter, rating, goals, "
        "passes_total, passes_accurate FROM stg_player_matches ORDER BY player_id"
    )
    assert rows == [
        "1\t90\t1\t7.5\t1\t44\t31",
        "2\t90\t1\t7.5\t0\t0\t0",
        "3\t0\t0\t7.5\t\\N\t\\N\t\\N",
        "4\t90\t\\N\t7.5\t\\N\t\\N\t\\N",
    ]


def test_a_broken_match_fails_without_changing_staging(database):
    insert_match(1, [player(1)])
    build_player_staging()
    insert_match(2, [player(2)], team_id=0)

    with pytest.raises(RuntimeError):
        build_player_staging()

    assert staged_players() == ["1"]


def insert_sidelined(day, player_id, periods):
    clickhouse.execute(
        "INSERT INTO raw_sidelined VALUES (88, 2023, {day:Date}, {id:UInt64}, "
        "toDateTime64({day:Date}, 3, 'UTC'), {periods:String}, 0)",
        {"day": day, "id": player_id, "periods": json.dumps(periods)},
    )


def insert_injury(day, player_id, snapshot_team_id=0):
    payload = {
        "player": {"type": "Missing Fixture", "reason": "Knee Injury"},
        "team": {"id": 33},
        "fixture": {"date": "2023-08-11T19:00:00+00:00"},
    }
    clickhouse.execute(
        "INSERT INTO raw_injuries VALUES (88, 2023, {day:Date}, 1, {id:UInt64}, "
        "toDateTime64({day:Date}, 3, 'UTC'), {payload:String}, 0, {team:UInt32})",
        {
            "day": day,
            "id": player_id,
            "payload": json.dumps(payload),
            "team": snapshot_team_id,
        },
    )


def test_absences_follow_the_latest_answer(database):
    old = {"type": "Knock", "start": "2023-09-01", "end": "2023-09-05"}
    new = {"type": "Illness", "start": "1999-10-01", "end": None}
    insert_sidelined("2026-11-01", 1, [old])
    insert_sidelined("2026-11-01", 2, [])
    insert_sidelined("2026-11-02", 1, [new])
    insert_injury("2026-11-01", 1)
    insert_injury("2026-11-01", 2)
    insert_injury("2026-11-02", 1)

    build_player_staging()

    assert query("SELECT player_id FROM stg_sidelined_players ORDER BY 1") == ["1", "2"]
    assert query(
        "SELECT player_id, type, start_date, end_date FROM stg_sidelined_periods"
    ) == ["1\tIllness\t1999-10-01\t\\N"]
    # The injury row withdrawn by the later snapshot is gone.
    assert query("SELECT player_id FROM stg_injuries") == ["1"]


@pytest.mark.parametrize("day", ["2026-11-01", "2026-11-02"])
def test_a_team_snapshot_does_not_replace_the_injuries_of_its_league(database, day):
    insert_injury("2026-11-01", 1)
    insert_injury("2026-11-01", 2)
    insert_injury(day, 3, snapshot_team_id=33)

    build_player_staging()

    assert query("SELECT player_id FROM stg_injuries ORDER BY 1") == ["1", "2"]


def test_profiles_of_a_team_snapshot_are_used(database):
    clickhouse.execute(
        "INSERT INTO raw_players VALUES "
        "(88, 2023, '2026-11-01', 1, now(), '{}', 0, 0), "
        "(88, 2023, '2026-11-01', 2, now(), '{}', 0, 33)"
    )

    build_player_staging(profiles_only=True)

    assert query("SELECT player_id FROM stg_players ORDER BY 1") == ["1", "2"]


def test_the_latest_profile_wins(database):
    for day, nationality in (("2026-11-01", "Spain"), ("2026-11-02", "Ghana")):
        payload = {
            "player": {
                "id": 1,
                "birth": {"date": "1965-05-13"},
                "nationality": nationality,
            }
        }
        clickhouse.execute(
            "INSERT INTO raw_players VALUES (88, 2023, {day:Date}, 1, "
            "toDateTime64({day:Date}, 3, 'UTC'), {payload:String}, 0, 0)",
            {"day": day, "payload": json.dumps(payload)},
        )

    build_player_staging()

    assert query("SELECT player_id, birth_date, nationality FROM stg_players") == [
        "1\t1965-05-13\tGhana"
    ]


def test_a_shared_player_id_keeps_the_entry_that_played(database):
    passes = {"passes": {"total": 5, "accuracy": "4"}}
    insert_match(
        1, [player(1, minutes=None, substitute=True), player(1, minutes=27, **passes)]
    )

    build_player_staging()

    assert query("SELECT player_id, minutes_played FROM stg_player_matches") == [
        "1\t27"
    ]


def test_starters_come_from_the_lineups_not_from_the_substitute_flag(database):
    insert_match(
        1,
        [player(1, substitute=True), player(2, minutes=10, substitute=False)],
        starters=(1,),
    )

    build_player_staging()

    assert query(
        "SELECT player_id, is_starter FROM stg_player_matches ORDER BY player_id"
    ) == ["1\t1", "2\t0"]


def test_profiles_can_be_built_before_any_match_is_loaded(database):
    build_player_staging(profiles_only=True)

    tables = query("SHOW TABLES")
    assert "stg_players" in tables
    assert "stg_player_matches" not in tables


def insert_profile(player_id, born="2000-01-01"):
    payload = {"player": {"id": player_id, "birth": {"date": born}}}
    clickhouse.execute(
        "INSERT INTO raw_players VALUES (88, 2023, '2026-11-01', {id:UInt64}, "
        "toDateTime64('2026-11-01', 3, 'UTC'), {payload:String}, 0, 0)",
        {"id": player_id, "payload": json.dumps(payload)},
    )


def insert_split_match(fixture_id=1, lineup_name="D. Ward", name="Danny Ward"):
    """A starter listed as 10 in the lineup and as 20 in the statistics."""
    insert_match(
        1,
        [player(20, number=1, name=name)],
        fixture_id=fixture_id,
        lineup=[listed(10, 1, lineup_name)],
    )


def resolved():
    return query(
        "SELECT source_player_id, player_id, is_starter, id_correction "
        "FROM stg_player_matches_resolved ORDER BY fixture_id, source_player_id"
    )


# The rule column is empty, and the trailing tab is stripped from the answer.
UNCHANGED = ["20\t20\t0"]


@pytest.mark.parametrize(
    ("profiles", "expected"),
    [
        # One profile: its ID stands for both.
        ({10: "2000-01-01"}, ["20\t10\t1\tone profile"]),
        ({20: "2000-01-01"}, ["20\t20\t1\tone profile"]),
        # Two profiles of one birth date: the ID with more matches stays.
        ({10: "2000-01-01", 20: "2000-01-01"}, ["20\t20\t1\tsame birth date"]),
        # Two different people, or nothing to tell by.
        ({10: "1986-10-24", 20: "1997-12-27"}, UNCHANGED),
        ({}, UNCHANGED),
    ],
)
def test_split_ids_are_resolved_by_the_profiles(database, profiles, expected):
    for player_id, born in profiles.items():
        insert_profile(player_id, born)
    insert_split_match()

    build_player_staging()

    assert resolved() == expected


@pytest.mark.parametrize(
    ("lineup_name", "name", "merged"),
    [
        ("M. Kovács", "Matyas Kovacs", True),
        ("J. O&apos;Brien", "John OBrien", True),
        ("A. Boukamir", "Mehdi Boukamir", True),
        ("K. Kessler", "Kaine Kesler-Hayden", False),
    ],
)
def test_split_ids_need_a_shared_surname(database, lineup_name, name, merged):
    insert_profile(10)
    insert_split_match(lineup_name=lineup_name, name=name)

    build_player_staging()

    assert (resolved() != UNCHANGED) is merged


def test_ids_listed_side_by_side_are_never_merged(database):
    insert_profile(10)
    insert_split_match()
    insert_match(
        1, [player(10, number=1), player(20, number=2)], fixture_id=2, starters=()
    )

    build_player_staging()

    assert query("SELECT count() FROM stg_player_id_corrections") == ["0"]


def test_an_ambiguous_shirt_number_resolves_nothing(database):
    insert_profile(10)
    insert_match(
        1,
        [player(20, number=1, name="Danny Ward")],
        lineup=[listed(10, 1, "D. Ward")],
        bench=[listed(11, 1, "T. Ward")],
    )

    build_player_staging()

    assert resolved() == UNCHANGED


def test_a_match_without_a_split_is_left_alone(database):
    insert_match(
        1, [player(20, number=1)], lineup=[listed(20, 1, "Player 20")], starters=()
    )

    build_player_staging()

    assert resolved() == ["20\t20\t1"]


def test_of_two_profiles_the_id_with_more_matches_stays(database):
    insert_profile(10)
    insert_profile(20)
    insert_split_match()
    for fixture_id in (2, 3):
        insert_match(1, [player(10, number=1)], fixture_id=fixture_id)

    build_player_staging()

    assert resolved()[0] == "20\t10\t1\tsame birth date"


def test_a_reviewed_pair_overrides_the_birth_dates(database):
    insert_profile(18737, "1986-10-24")
    insert_profile(82015, "1997-12-27")
    insert_match(
        1,
        [player(82015, number=1, name="John Ruddy")],
        lineup=[listed(18737, 1, "J. Ruddy")],
    )

    build_player_staging()

    assert resolved() == ["82015\t18737\t1\tmanual"]


def pins():
    return query("SELECT low_id, high_id, player_id, rule FROM player_id_pins")


def pin_warnings(output):
    return [
        line
        for line in output.splitlines()
        if "WARN" in line and "player_id_pins_agree_with_the_rules" in line
    ]


def test_new_matches_do_not_change_a_chosen_id(database, capfd):
    insert_profile(10)
    insert_profile(20)
    insert_split_match()
    build_player_staging()
    assert not pin_warnings(capfd.readouterr().out)
    # Now 10 has more matches than 20.
    for fixture_id in (2, 3):
        insert_match(1, [player(10, number=1)], fixture_id=fixture_id)

    build_player_staging()

    assert query("SELECT DISTINCT rule_player_id FROM stg_player_id_candidates") == [
        "10"
    ]
    assert resolved()[0] == "20\t20\t1\tsame birth date"
    assert pins() == ["10\t20\t20\tsame birth date"]
    assert pin_warnings(capfd.readouterr().out)


def test_a_second_profile_does_not_change_a_chosen_id(database):
    insert_profile(10)
    insert_split_match()
    build_player_staging()
    insert_profile(20)

    build_player_staging()

    assert resolved() == ["20\t10\t1\tsame birth date"]


def test_a_pin_does_not_link_two_different_people(database):
    insert_profile(10, "1986-10-24")
    insert_split_match()
    build_player_staging()
    insert_profile(20, "1997-12-27")

    build_player_staging()

    assert resolved() == UNCHANGED


def test_a_pin_covers_both_directions_of_a_pair(database):
    insert_profile(10)
    insert_split_match()
    build_player_staging()
    insert_profile(20)
    insert_match(
        1,
        [player(10, number=1, name="Danny Ward")],
        fixture_id=2,
        lineup=[listed(20, 1, "D. Ward")],
    )

    build_player_staging()

    assert resolved() == [
        "20\t10\t1\tsame birth date",
        "10\t10\t1\tsame birth date",
    ]
    assert len(pins()) == 1


def test_a_reviewed_pair_goes_before_its_pin(database, capfd):
    insert_profile(82015)
    insert_match(
        1,
        [player(82015, number=1, name="John Ruddy")],
        lineup=[listed(18737, 1, "J. Ruddy")],
    )
    build_player_staging()
    assert pins() == []
    clickhouse.execute(
        "INSERT INTO player_id_pins VALUES (18737, 82015, 82015, 'one profile', now())"
    )
    capfd.readouterr()

    build_player_staging()

    assert resolved() == ["82015\t18737\t1\tmanual"]
    assert not pin_warnings(capfd.readouterr().out)


def test_a_reviewed_pair_covers_both_directions(database):
    insert_profile(18737, "1986-10-24")
    insert_profile(82015, "1997-12-27")
    insert_match(
        1,
        [player(18737, number=1, name="John Ruddy")],
        lineup=[listed(82015, 1, "J. Ruddy")],
    )

    build_player_staging()

    assert resolved() == ["18737\t18737\t1\tmanual"]
