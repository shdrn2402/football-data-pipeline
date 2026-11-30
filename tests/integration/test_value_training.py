"""Selection and target of the market value training set, against a real ClickHouse."""

import math

from test_mart import build, insert_market_player, insert_match, insert_profile, player

from football_pipeline.analysis import value_model
from football_pipeline.warehouse import clickhouse


def valued_player(player_id, valuations):
    """A mart player matched to Transfermarkt; the birth date tells them apart."""
    born = f"2002-09-{player_id:02d}"
    insert_profile(player_id, born, name="John Smith")
    insert_market_player(player_id, born, valuations)


def is_log_of(value, number):
    # The log of ClickHouse is approximate from about the ninth digit.
    return math.isclose(value, math.log(number), rel_tol=1e-6)


def training(columns):
    return clickhouse.execute(
        f"SELECT {columns} FROM dm_value_training ORDER BY season, player_id"
    ).splitlines()


def test_only_eligible_field_players_with_both_values_are_selected(database):
    both = {"2024-06-01": 200, "2025-06-01": 300}
    for player_id in (1, 2, 3):
        valued_player(player_id, both)
    valued_player(4, {"2024-06-01": 200})
    insert_match(
        1,
        [
            player(1, minutes=450),
            player(2, minutes=450, position="G"),
            player(3, minutes=449),
            player(4, minutes=450),
        ],
    )

    build()

    assert training("player_id, season, start_value_eur") == ["1\t2023\t200"]


def test_the_target_is_the_log_of_the_value_change(database):
    valued_player(1, {"2024-06-01": 200, "2025-06-01": 100})
    insert_match(1, [player(1, minutes=450)])

    build()

    target, price = training("log_value_change, log_start_value")[0].split("\t")
    assert is_log_of(float(target), 0.5)
    assert is_log_of(float(price), 200)


def test_the_model_reads_the_training_set_and_counts_missing_values(database):
    valued_player(1, {"2024-06-01": 200, "2025-06-01": 300})
    valued_player(2, {"2024-06-01": 200})
    insert_match(1, [player(1, minutes=450), player(2, minutes=450)])

    build()

    data = value_model.read_training()
    assert data["player_id"].tolist() == [1]
    assert data["primary_position"].tolist() == ["F"]
    assert is_log_of(data["log_value_change"][0], 1.5)
    # One of the two players who meet the other rules has no next value.
    assert value_model.read_missing_next_values() == {(88, 2023): (1, 2)}


def test_the_next_value_is_not_in_the_training_set(database):
    insert_match(1, [player(1, minutes=450)])

    build()

    columns = clickhouse.execute(
        "SELECT name FROM system.columns WHERE database = currentDatabase() "
        "AND table = 'dm_value_training' ORDER BY position"
    ).splitlines()
    assert columns == [
        "player_id",
        "season",
        "primary_league_id",
        "primary_position",
        "start_value_eur",
        "log_start_value",
        "age_at_season_start",
        "total_minutes_played",
        "goal_involvement_per_90",
        "key_passes_per_90",
        "tackles_per_90",
        "interceptions_per_90",
        "avg_rating",
        "shots_on_per_90",
        "dribbles_success_per_90",
        "blocks_per_90",
        "duels_won_per_90",
        "pass_accuracy_pct",
        "efficiency_index",
        "log_value_change",
    ]
