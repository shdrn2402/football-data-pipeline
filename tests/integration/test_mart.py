"""Calculation rules of the scouting mart, against a real ClickHouse."""

import json
from datetime import date

from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.transform import (
    build_mart,
    build_player_staging,
    build_staging,
)

SNAPSHOT = "2026-11-01"
HOME, AWAY = 33, 50


def player(
    player_id,
    minutes=90,
    position="F",
    number=0,
    goals=0,
    interceptions=1,
    cards=0,
    accuracy="20",
    dribbles=(2, 1),
):
    return {
        "player": {"id": player_id, "name": f"Player {player_id}"},
        "statistics": [
            {
                "games": {
                    "minutes": minutes,
                    "position": position,
                    "rating": "7.0",
                    "number": number,
                },
                "goals": {"total": goals, "assists": 0, "saves": 0, "conceded": 1},
                "shots": {"total": 2, "on": 1},
                "passes": {"total": 30, "key": 1, "accuracy": accuracy},
                "tackles": {"total": 1, "blocks": 1, "interceptions": interceptions},
                "duels": {"total": 4, "won": 2},
                "dribbles": {"attempts": dribbles[0], "success": dribbles[1]},
                "cards": {"yellow": cards, "red": 0},
            }
        ],
    }


def insert_match(fixture_id, players, season=2023, day=1, bench=(), status="FT"):
    """One match of the home club: its fixture, statistics and lineup."""
    match_at = f"{season}-09-{day:02d}T19:00:00+00:00"
    fixture = {"id": fixture_id, "date": match_at, "status": {"short": status}}
    teams = {"home": {"id": HOME, "name": "Home"}, "away": {"id": AWAY, "name": "A"}}
    goals = {"home": 2, "away": 1}
    lineup = [
        {"player": {"id": i, "number": 90 + i, "name": f"Player {i}"}} for i in bench
    ]
    details = {
        "fixture": fixture,
        "teams": teams,
        "goals": goals,
        "players": [{"team": teams["home"], "players": players}],
        "lineups": [{"team": teams["home"], "startXI": [], "substitutes": lineup}],
    }
    key = {"season": season, "id": fixture_id}
    clickhouse.execute(
        "INSERT INTO raw_match_details VALUES (88, {season:UInt16}, {id:UInt64}, "
        "toDateTime64(1, 3, 'UTC'), 1, {payload:String})",
        {**key, "payload": json.dumps(details)},
    )
    clickhouse.execute(
        "INSERT INTO raw_fixtures VALUES (88, {season:UInt16}, {day:Date}, "
        "{id:UInt64}, toDateTime64({day:Date}, 3, 'UTC'), {payload:String})",
        {
            **key,
            "day": SNAPSHOT,
            "payload": json.dumps(
                {"fixture": fixture, "teams": teams, "goals": goals, "league": {}}
            ),
        },
    )


def insert_profile(player_id, born, name=""):
    payload = {"player": {"id": player_id, "name": name, "birth": {"date": born}}}
    clickhouse.execute(
        "INSERT INTO raw_players VALUES (88, 2023, {day:Date}, {id:UInt64}, "
        "toDateTime64({day:Date}, 3, 'UTC'), {payload:String}, 0, 0)",
        {"day": SNAPSHOT, "id": player_id, "payload": json.dumps(payload)},
    )


def insert_injury(fixture_id, player_id, reason):
    payload = {
        "player": {"type": "Missing Fixture", "reason": reason},
        "team": {"id": HOME},
        "fixture": {"date": "2023-09-01T19:00:00+00:00"},
    }
    clickhouse.execute(
        "INSERT INTO raw_injuries VALUES (88, 2023, {day:Date}, {fixture:UInt64}, "
        "{id:UInt64}, toDateTime64({day:Date}, 3, 'UTC'), {payload:String}, 0, 0)",
        {
            "day": SNAPSHOT,
            "fixture": fixture_id,
            "id": player_id,
            "payload": json.dumps(payload),
        },
    )


def build(*seasons):
    for season in seasons or (2023,):
        build_staging(88, season, SNAPSHOT)
    build_player_staging()
    build_mart()


def mart(columns, where="1"):
    return clickhouse.execute(
        f"SELECT {columns} FROM dm_scouting_efficiency WHERE {where} "
        "ORDER BY season, player_id"
    ).splitlines()


def test_a_season_is_one_row_with_totals_and_rates_per_90(database):
    insert_profile(1, f"{date(2002, 9, 2)}")
    insert_match(1, [player(1, minutes=300, goals=2)])
    insert_match(2, [player(1, minutes=150, goals=1)], day=8)
    insert_match(3, [player(1, minutes=0)], day=15)

    build()

    assert mart(
        "player_id, age_at_season_start, matches_played, total_minutes_played, "
        "is_eligible, goals, goals_per_90, pass_accuracy_pct, is_season_complete"
    ) == ["1\t20\t2\t450\t1\t3\t0.6\t66.67\t1"]


def test_a_player_below_the_threshold_has_no_index(database):
    insert_match(1, [player(1, minutes=449, goals=3), player(2, minutes=450)])

    build()

    assert mart(
        "is_eligible, is_impact_sub, isNull(efficiency_index), "
        "isNull(position_percentile)"
    ) == ["0\t1\t1\t1", "1\t0\t0\t0"]


def test_a_metric_the_source_did_not_record_is_null_not_zero(database):
    insert_match(1, [player(1, minutes=450, interceptions=0)], season=2022)
    insert_match(2, [player(1, minutes=450, interceptions=3)])

    build(2022, 2023)

    assert mart(
        "season, interceptions_per_90, isNull(efficiency_index), "
        "index_metrics_complete",
        "player_id = 1",
    ) == ["2022\t\\N\t0\t0", "2023\t0.6\t0\t1"]


def test_dribble_success_is_empty_without_attempts_and_never_above_100(database):
    insert_match(
        1,
        [
            player(1, dribbles=(0, 0)),
            # The source sends null instead of 0.
            player(2, dribbles=(None, None)),
            player(3, dribbles=(4, 1)),
            player(4, dribbles=(2, 3)),
        ],
    )

    build()

    assert mart("dribbles_success_pct") == ["\\N", "\\N", "25", "100"]


def test_the_index_ranks_peers_by_weighted_percentiles_and_cards(database):
    # Equal but for goals and cards: forwards weigh goals with 45 points.
    insert_match(
        1,
        [
            player(1, minutes=450, goals=3),
            player(2, minutes=450),
            player(3, minutes=450, cards=1),
        ],
    )

    build()

    scores = [float(v) for v in mart("efficiency_index")]
    assert scores[0] - scores[1] == 45
    # The highest card rate costs the full discipline penalty.
    assert scores[1] - scores[2] == 10
    assert mart("position_percentile") == ["100", "50", "0"]


def test_matches_out_of_squad_count_only_those_listing_the_player_nowhere(database):
    insert_match(1, [player(1, minutes=450)], bench=(1, 2))
    insert_match(2, [player(3)], day=8, bench=(3,))
    # On the bench without statistics, still part of the squad.
    insert_match(3, [player(1, minutes=450)], day=15, bench=(1, 3))

    build()

    assert mart("squad_matches, matches_out_of_squad", "player_id = 1") == ["3\t1"]
    assert mart("squad_matches", "player_id = 3") == ["2"]


def test_a_single_listing_gives_no_squad_window(database):
    insert_match(1, [player(1, minutes=450)], bench=(1,))

    build()

    assert mart("squad_matches, matches_out_of_squad") == ["\\N\t\\N"]


def test_suspensions_stay_unknown_without_injury_coverage(database):
    insert_match(1, [player(1, minutes=450), player(2, minutes=450)])
    insert_match(2, [player(2, minutes=450)], day=8)

    build()
    assert mart("suspension_matches_missed") == ["\\N", "\\N"]

    insert_injury(1, 9, "Knee Injury")
    insert_injury(2, 1, "Red Card")
    build()

    assert mart("suspension_matches_missed") == ["1", "0"]


def insert_market_player(player_id, born, valuations, snapshot="2026-11-28"):
    """The Transfermarkt record of a mart player, with valuations by date."""
    clickhouse.execute(
        "INSERT INTO raw_transfermarkt_players VALUES ({day:Date}, {id:UInt64}, "
        "now(), {name:String}, {born:String}, '')",
        {"day": snapshot, "id": player_id, "name": "John Smith", "born": born},
    )
    for day, value in valuations.items():
        clickhouse.execute(
            "INSERT INTO raw_transfermarkt_player_valuations VALUES "
            "({snapshot:Date}, {id:UInt64}, {day:String}, now(), {value:String}, '')",
            {"snapshot": snapshot, "id": player_id, "day": day, "value": str(value)},
        )


def market_values(valuations, **kwargs):
    insert_profile(1, "2002-09-02", name="John Smith")
    insert_match(1, [player(1, minutes=450)])
    insert_market_player(1, "2002-09-02", valuations, **kwargs)
    build()
    return mart(
        "market_value_eur, next_season_market_value_eur, value_delta_eur, "
        "price_growth_pct"
    )


def test_values_are_the_latest_ones_at_the_cut_offs(database):
    # 2023/24 ends on 2024-06-30; a later value would leak the future.
    values = market_values(
        {
            "2023-12-01": 100,
            "2024-06-30": 200,
            "2024-07-01": 900,
            "2025-06-01": 300,
            "2025-07-01": 800,
        }
    )

    assert values == ["200\t300\t100\t50"]


def test_an_old_value_is_not_used(database):
    # 366 days before the first cut-off.
    assert market_values({"2023-06-30": 100, "2025-06-01": 300}) == [
        "\\N\t300\t\\N\t\\N"
    ]


def test_the_next_value_must_be_newer_than_the_first_cut_off(database):
    assert market_values({"2024-06-30": 100}) == ["100\t\\N\t\\N\t\\N"]


def test_a_cut_off_after_the_dataset_has_no_value(database):
    values = market_values(
        {"2024-06-01": 100, "2025-06-01": 300}, snapshot="2025-06-15"
    )

    assert values == ["100\t\\N\t\\N\t\\N"]


def test_a_player_without_a_match_has_no_values(database):
    insert_match(1, [player(1, minutes=450)])

    build()

    assert mart("isNull(market_value_eur), isNull(price_growth_pct)") == ["1\t1"]


def test_the_mart_shows_how_fresh_the_primary_league_is(database):
    insert_match(1, [player(1, minutes=450)])
    insert_match(2, [player(1, minutes=90)], day=8)
    # Lists the player without any statistics.
    insert_match(3, [player(1, minutes=None)], day=15)
    # In the fixtures list only, its details are missing.
    insert_match(4, [player(1)], day=22)
    clickhouse.execute("DELETE FROM raw_match_details WHERE fixture_id = 4")

    build()

    assert mart("league_updated_on, league_last_match_on") == [
        f"{SNAPSHOT}\t2023-09-08"
    ]
