import numpy as np
import pytest

from football_pipeline.analysis import value_model


def test_each_season_is_predicted_from_all_seasons_before_it():
    # Out of order: the split must not depend on how the rows are sorted.
    seasons = np.array([2023, 2021, 2024, 2022, 2021])

    splits = value_model.time_splits(seasons)

    assert [
        (season, sorted(seasons[train].tolist()), seasons[test].tolist())
        for season, train, test in splits
    ] == [
        (2022, [2021, 2021], [2022]),
        (2023, [2021, 2021, 2022], [2023]),
        (2024, [2021, 2021, 2022, 2023], [2024]),
    ]


@pytest.mark.parametrize("missing", [2021, 2022, 2024])
def test_a_missing_season_fails(missing):
    seasons = np.array([s for s in (2021, 2022, 2023, 2024) if s != missing])

    with pytest.raises(ValueError, match="No training or test rows"):
        value_model.time_splits(seasons)


def synthetic(rows_per_season=60):
    """Random players with every column of the training set and a zero target."""
    random = np.random.default_rng(0)
    rows = 4 * rows_per_season
    data = {
        name: random.normal(size=rows)
        for name in (*value_model.REGRESSIONS["model"], "efficiency_index")
    }
    data["season"] = np.repeat([2021, 2022, 2023, 2024], rows_per_season)
    data["primary_position"] = random.choice(["D", "F", "M"], size=rows)
    data["primary_league_id"] = random.choice([88, 94, 144], size=rows)
    data["log_value_change"] = np.zeros(rows)
    return data


def shifts(data):
    """What position and league add to the target."""
    forward = data["primary_position"] == "F"
    portugal = data["primary_league_id"] == 94
    return 0.5 * forward - 0.3 * portugal


def test_the_model_recovers_a_target_made_of_its_features():
    data = synthetic()
    data["log_value_change"] = (
        1 - 0.2 * data["log_start_value"] + 0.7 * data["tackles_per_90"] + shifts(data)
    )

    results = value_model.predict(data)

    tested = data["season"] > 2021
    target = data["log_value_change"][tested]
    np.testing.assert_allclose(results["model"][tested], target)
    # The baselines do not see the statistics.
    assert not np.allclose(results["value_age"][tested], target)
    assert not np.allclose(results["index"][tested], target)


def test_the_baselines_know_position_and_league():
    data = synthetic()
    data["log_value_change"] = 1 - 0.2 * data["age_at_season_start"] + shifts(data)

    results = value_model.predict(data)

    tested = data["season"] > 2021
    target = data["log_value_change"][tested]
    for name in ("value_age", "index"):
        np.testing.assert_allclose(results[name][tested], target)


def test_only_the_tested_seasons_get_a_prediction():
    data = synthetic()

    results = value_model.predict(data)

    for values in results.values():
        assert np.isnan(values[data["season"] == 2021]).all()
        assert not np.isnan(values[data["season"] > 2021]).any()
    assert (results["unchanged"][data["season"] > 2021] == 0).all()


def test_a_prediction_ignores_the_targets_of_its_own_and_later_seasons():
    data = synthetic()
    data["log_value_change"] = data["tackles_per_90"].copy()
    before = value_model.predict(data)

    data["log_value_change"][data["season"] >= 2022] += 100
    after = value_model.predict(data)

    first_test = data["season"] == 2022
    for name in before:
        np.testing.assert_array_equal(after[name][first_test], before[name][first_test])


def test_a_league_absent_from_training_fails():
    data = synthetic()
    data["primary_league_id"][data["season"] == 2022] = 40

    with pytest.raises(ValueError, match="primary_league_id"):
        value_model.predict(data)


def test_a_scope_of_one_league_works():
    data = synthetic()
    data["primary_league_id"][:] = 40
    data["log_value_change"] = data["avg_rating"].copy()

    results = value_model.predict(data)

    tested = data["season"] > 2021
    np.testing.assert_allclose(
        results["model"][tested], data["log_value_change"][tested]
    )


def evaluated(model_errors, baseline_errors, players=None):
    """An evaluation of predictions with the given errors on the test seasons."""
    seasons = np.array([2021, 2022, 2023, 2024])
    # The first row is only trained on, so it has no prediction.
    data = {
        "season": seasons,
        "player_id": np.arange(4) if players is None else np.array(players),
        "log_value_change": np.zeros(4),
    }
    errors = {
        "model": model_errors,
        "value_age": baseline_errors,
        "index": baseline_errors,
        "unchanged": baseline_errors,
    }
    predictions = {name: np.array([np.nan, *values]) for name, values in errors.items()}
    return value_model.evaluate(data, predictions, resamples=200)


def test_errors_are_measured_on_the_test_seasons():
    result = evaluated([3, -4, 5], [6, -8, 10])

    assert result.rows == 3
    assert result.rmse["model"] == pytest.approx(np.sqrt(50 / 3))
    assert result.mae["model"] == pytest.approx(4)
    # Every error is half that of the baseline, whatever players are drawn.
    assert result.gain == pytest.approx(0.5)
    assert result.interval == pytest.approx((0.5, 0.5))
    assert result.gain_by_season == pytest.approx({2022: 0.5, 2023: 0.5, 2024: 0.5})
    assert all(result.checks.values())


def test_one_bad_season_fails_the_season_criterion():
    result = evaluated([1, 1, 3], [2, 2, 2])

    assert result.gain_by_season[2024] == pytest.approx(-0.5)
    assert not result.checks["gain in each test season"]


def test_the_bootstrap_draws_a_player_with_all_rows():
    # Over its two rows a player gains nothing; a single row gains or loses all.
    model = np.array([0.0, 1.0, 0.0, 1.0])
    baseline = np.array([1.0, 0.0, 1.0, 0.0])

    gains = value_model.bootstrap_gain(
        model, baseline, np.array([7, 7, 9, 9]), resamples=200
    )

    np.testing.assert_allclose(gains, 0)


def test_the_bootstrap_repeats_with_its_seed():
    random = np.random.default_rng(1)
    model, baseline = random.normal(size=(2, 30))
    players = np.arange(30)

    first = value_model.bootstrap_gain(model, baseline, players, resamples=50)
    second = value_model.bootstrap_gain(model, baseline, players, resamples=50)

    np.testing.assert_array_equal(first, second)
    assert first.std() > 0


def fake_clickhouse(monkeypatch, data):
    """Answers both queries of the report from synthetic columns."""
    rows = zip(*(data[name].tolist() for name in value_model.COLUMNS), strict=True)
    training = "".join("\t".join(map(str, row)) + "\n" for row in rows)

    def execute(statement):
        if "FROM dm_value_training" in statement:
            return training
        return "88\t2021\t5\t50\n"

    monkeypatch.setattr(value_model, "execute", execute)


def three_leagues_and_championship():
    scopes = [synthetic(), synthetic()]
    scopes[1]["primary_league_id"][:] = 40
    for n, data in enumerate(scopes):
        rows = len(data["season"])
        data["player_id"] = np.arange(rows) + n * rows
        data["start_value_eur"] = np.linspace(100_000, 3_000_000, rows)
        data["log_value_change"] = data["tackles_per_90"].copy()
    return {
        name: np.concatenate([data[name] for data in scopes])
        for name in value_model.COLUMNS
    }


def test_the_training_set_is_read_column_by_column(monkeypatch):
    data = three_leagues_and_championship()
    fake_clickhouse(monkeypatch, data)

    read = value_model.read_training()

    for name in value_model.COLUMNS:
        np.testing.assert_array_equal(read[name], data[name])


def test_an_empty_training_set_fails(monkeypatch):
    monkeypatch.setattr(value_model, "execute", lambda statement: "")

    with pytest.raises(ValueError, match="build-mart"):
        value_model.read_training()


def test_only_the_main_scope_gets_a_verdict(monkeypatch):
    fake_clickhouse(monkeypatch, three_leagues_and_championship())

    main, championship = value_model.run_value_model(resamples=50).split(
        "## EFL Championship"
    )

    assert "**Success: yes**" in main
    assert "| 2021 | 60 | 5 of 50 (10.0%) |" in main
    assert "Success" not in championship
    assert "Errors over the 180 rows" in championship


def test_the_top_fifth_is_taken_within_each_league_season():
    data = {
        "season": np.repeat([2022, 2023], 5),
        "primary_league_id": np.full(10, 88),
        # In each season only the player predicted highest grew.
        "log_value_change": np.array([0, 0, 0, 0, 1] * 2),
    }
    # The second season is predicted higher as a whole.
    predicted = np.array([1, 2, 3, 4, 5, 11, 12, 13, 14, 15])

    assert value_model.top_fifth_growth(data, predicted) == ((2, 2), (0, 8))


@pytest.mark.parametrize(
    ("changes", "failed"),
    [
        ({}, None),
        ({"pooled_gain": 0.0299}, "gain of at least 3% over value and age"),
        ({"low": 0.0}, "interval of the gain above zero"),
        ({"gain_by_season": {2022: 0.1, 2023: 0.0}}, "gain in each test season"),
        (
            {"errors": {"model": 1, "unchanged": 2, "index": 1}},
            "below the unchanged value and the index baseline",
        ),
        (
            {"errors": {"model": 1, "unchanged": 1, "index": 2}},
            "below the unchanged value and the index baseline",
        ),
    ],
)
def test_each_criterion_decides_on_its_own(changes, failed):
    passing = {
        "errors": {"model": 1, "unchanged": 2, "index": 2},
        "pooled_gain": 0.03,
        "low": 0.001,
        "gain_by_season": {2022: 0.1, 2023: 0.1},
    }

    checks = value_model.verdict(**(passing | changes))

    assert [name for name, met in checks.items() if not met] == (
        [failed] if failed else []
    )
