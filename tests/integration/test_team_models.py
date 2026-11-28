"""Runs the team match model against a real ClickHouse."""

import json

from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.transform import build_player_staging


def team(team_id, **statistics):
    return {
        "team": {"id": team_id, "name": f"Team {team_id}"},
        "statistics": [{"type": k, "value": v} for k, v in statistics.items()],
    }


def insert_match(version, home):
    payload = {
        "fixture": {"date": "2023-08-11T19:00:00+00:00", "status": {"short": "FT"}},
        "teams": {"home": {"id": 33}, "away": {"id": 50}},
        "goals": {"home": 2, "away": 1},
        "statistics": [home, team(50)],
    }
    clickhouse.execute(
        "INSERT INTO raw_match_details VALUES (88, 2023, 1, "
        "toDateTime64({version:UInt32}, 3, 'UTC'), {version:UInt32}, "
        "{payload:String})",
        {"version": version, "payload": json.dumps(payload)},
    )


def teams(columns):
    return clickhouse.execute(
        f"SELECT {columns} FROM stg_team_matches ORDER BY team_id"
    ).splitlines()


def test_statistics_are_typed_and_missing_ones_stay_null(database):
    statistics = {
        "expected_goals": "1.40",
        "goals_prevented": "-0.55",
        "Ball Possession": "34%",
        "Total Shots": 15,
        "Red Cards": None,
    }
    insert_match(1, team(33, **statistics))

    build_player_staging()

    assert teams(
        "team_id, opponent_id, is_home, team_goals, opponent_goals, expected_goals, "
        "goals_prevented, possession_pct, shots_total, red_cards, corners"
    ) == [
        "33\t50\t1\t2\t1\t1.4\t-0.55\t34\t15\t\\N\t\\N",
        "50\t33\t0\t1\t2\t\\N\t\\N\t\\N\t\\N\t\\N\t\\N",
    ]


def test_a_reloaded_match_replaces_its_teams(database):
    insert_match(1, team(33, expected_goals="1.00"))
    build_player_staging()
    insert_match(2, team(33, expected_goals="2.50"))

    build_player_staging()

    assert teams("team_id, expected_goals") == ["33\t2.5", "50\t\\N"]
