import numpy as np
import pytest

from football_pipeline.analysis import backtest
from football_pipeline.analysis.backtest import PlayerSeason


def player(
    player_id,
    percentile=0.0,
    start=100.0,
    after=100.0,
    season=2021,
    league=88,
    age=22,
    rating=7.0,
    minutes=900,
):
    return PlayerSeason(
        player_id,
        season,
        league,
        "F",
        age,
        percentile,
        rating,
        minutes,
        start,
        after,
    )


def whole(sample, ranking="index"):
    return backtest.difference(sample, ranking, np.ones(len(sample.players)))


def test_percentiles_rank_as_the_mart_does():
    assert backtest.percentiles([3, 1, 2, 2, None]) == [100, 0, 100 / 3, 100 / 3, None]
    assert backtest.percentiles([5]) == [50]


def test_equal_values_share_a_third_of_their_league_season():
    players = [player(i, start=v) for i, v in enumerate([1, 1, 1, 1, 5, 9])]
    players.append(player(7, start=100, league=94))
    players.append(player(8, start=None))

    assert backtest.value_thirds(players) == [0, 0, 0, 0, 2, 2, 0, None]


def test_only_players_of_one_stratum_are_compared():
    # Four young players: the top one grew, one of three others did too.
    young = [
        player(1, percentile=100, after=200),
        player(2, after=200),
        player(3, after=50),
        player(4),
    ]
    # An older top player alone in the stratum is left out.
    old = [player(5, percentile=100, after=50, age=30)]

    value, counted = whole(backtest.build_sample(young + old))

    assert value == pytest.approx(1 - 1 / 3)
    assert counted.tolist() == [True, True, True, True, False]


def test_strata_are_weighted_by_their_top_players():
    first = [
        player(1, percentile=90, after=200),
        player(2, percentile=80, after=200),
        player(3, percentile=79.99),
    ]
    second = [player(4, percentile=100, age=30), player(5, after=200, age=30)]

    value, _ = whole(backtest.build_sample(first + second))

    assert value == pytest.approx((2 * 1 + 1 * -1) / 3)


def test_a_missing_value_leaves_the_player_out_but_keeps_the_ranking():
    players = [
        player(1, percentile=100, after=None, rating=9.0),
        player(2, start=None, rating=6.0),
        player(3, after=200, rating=8.0),
        player(4, rating=7.0),
    ]

    sample = backtest.build_sample(players)

    assert [p.player_id for p in sample.players] == [3, 4]
    # Ranked among all four, so the third player is below the top by rating.
    assert sample.top["rating"].tolist() == [False, False]


def test_the_bootstrap_repeats_and_resamples_whole_players():
    players = []
    for season in (2021, 2022):
        players += [
            player(1, percentile=100, after=200, season=season),
            player(2, season=season),
            player(3, percentile=100, season=season),
            player(4, after=200, season=season),
        ]
    sample = backtest.build_sample(players)

    first = backtest.bootstrap(sample, 200)["index"]

    assert np.array_equal(
        first, backtest.bootstrap(sample, 200)["index"], equal_nan=True
    )
    # Both seasons of a player are drawn together, so they always agree.
    in_season = (sample.season == 2021).astype(float)
    assert backtest.difference(sample, "index", in_season)[0] == whole(sample)[0]


@pytest.mark.parametrize(
    ("pooled", "low", "seasons", "success"),
    [
        (0.10, 0.01, [0.1, 0.1, 0.1, -0.1], True),
        (0.099, 0.01, [0.1, 0.1, 0.1, 0.1], False),
        (0.2, 0.0, [0.1, 0.1, 0.1, 0.1], False),
        (0.2, 0.1, [0.5, 0.5, 0.0, -0.1], False),
    ],
)
def test_success_needs_all_three_conditions(pooled, low, seasons, success):
    assert all(backtest.verdict(pooled, low, seasons).values()) is success


def test_rank_correlation_shares_tied_ranks():
    assert backtest.rank_correlation([1, 2, 3], [10, 20, 1000]) == pytest.approx(1)
    assert backtest.rank_correlation([1, 1, 2], [3, 3, 1]) == pytest.approx(-1)


def test_the_report_covers_every_scope(monkeypatch):
    rows = []
    for season in (2021, 2022, 2023, 2024):
        rows += [
            f"1\t{season}\t88\tF\t22\t100\t8\t900\t100\t200",
            f"2\t{season}\t88\tF\t22\t0\t\\N\t800\t100\t50",
            f"3\t{season}\t88\tF\t\\N\t50\t7\t700\t100\t\\N",
        ]
    monkeypatch.setattr(backtest, "execute", lambda sql: "\n".join(rows))

    report = backtest.run_backtest(resamples=50)

    assert "**Success: yes**" in report
    assert report.count("## ") == 4
    assert report.count("No player seasons.") == 3
