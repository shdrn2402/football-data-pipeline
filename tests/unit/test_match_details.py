from pathlib import Path

import pytest
import yaml

from football_pipeline.services import match_details

CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "config.yaml"


def make_config(**settings):
    config = yaml.safe_load(CONFIG_PATH.read_text())
    config["api_football_key"] = "test-key"
    config["aws_s3_landing_bucket"] = "test-bucket"
    endpoint = config["api"]["endpoints"]["match_details"]
    endpoint.update({"batch_size": 1, "max_fixtures_per_run": 10, **settings})
    return config


def key_of(fixture_id):
    return f"raw/api_football/match_details/fixture_id={fixture_id}/data.json.gz"


def details(fixture_id, **sections):
    item = {name: [{}] for name in match_details.DETAIL_SECTIONS}
    return {
        **item,
        "fixture": {"id": fixture_id},
        "league": {"id": 88, "season": 2023},
        "players": [{"team": {"id": 33}, "players": []}],
        **sections,
    }


def fake_services(monkeypatch, fixtures=(), stored=(), respond=None):
    """Replaces S3 and the API. Fixtures are (id, status, date) tuples."""
    log = {"requests": [], "uploads": {}, "read": [], "waits": []}
    snapshot = {
        "payload": {
            "response": [
                {"fixture": {"id": i, "status": {"short": status}, "date": date}}
                for i, status, date in fixtures
            ]
        }
    }

    def fake_fetch_data(**kwargs):
        params = kwargs["query_params"]
        log["requests"].append(params)
        ids = [int(i) for i in str(params.get("id", params.get("ids"))).split("-")]
        items = respond(ids) if respond else [details(i) for i in ids]
        return {"get": "fixtures", "results": len(items), "response": items}

    def fake_read(bucket, key):
        log["read"].append(key)
        return snapshot

    monkeypatch.setattr(match_details, "fetch_data", fake_fetch_data)
    monkeypatch.setattr(match_details, "read_json_from_s3", fake_read)
    monkeypatch.setattr(
        match_details,
        "list_s3_keys",
        lambda bucket, prefix: {key_of(i) for i in stored},
    )
    monkeypatch.setattr(
        match_details,
        "upload_to_s3",
        lambda data, bucket, key: log["uploads"].update({key: data}),
    )
    monkeypatch.setattr(match_details.time, "sleep", log["waits"].append)
    return log


def run(config, **kwargs):
    arguments = {"league_id": 88, "season": 2023, **kwargs}
    match_details.run_match_details_pipeline(config, "2026-11-27", **arguments)


SEASON = [
    (3, "PEN", "2023-08-13"),
    (1, "FT", "2023-08-11"),
    (4, "PST", "2023-08-11"),
    (5, "NS", "2024-05-01"),
    (2, "AET", "2023-08-12"),
    (6, "FT", "2023-08-14"),
]


def test_only_finished_matches_that_are_not_stored_are_requested(monkeypatch):
    log = fake_services(monkeypatch, fixtures=SEASON, stored=[2])

    run(make_config())

    assert log["read"] == [
        "raw/api_football/fixtures/league_id=88/season=2023/date=2026-11-27/data.json.gz"
    ]
    assert log["requests"] == [{"id": 1}, {"id": 3}, {"id": 6}]
    assert list(log["uploads"]) == [key_of(1), key_of(3), key_of(6)]
    assert log["waits"] == [0.5, 0.5]


@pytest.mark.parametrize(
    ("max_fixtures", "expected"),
    [(None, [{"id": 1}, {"id": 2}]), (1, [{"id": 1}])],
)
def test_matches_per_run_are_limited(monkeypatch, max_fixtures, expected):
    log = fake_services(monkeypatch, fixtures=SEASON)

    run(make_config(max_fixtures_per_run=2), max_fixtures=max_fixtures)

    assert log["requests"] == expected


def test_a_batch_is_stored_as_one_object_per_match(monkeypatch):
    log = fake_services(monkeypatch, fixtures=SEASON)

    run(make_config(batch_size=3))

    assert log["requests"] == [{"ids": "1-2-3"}, {"ids": "6"}]
    assert list(log["uploads"]) == [key_of(i) for i in (1, 2, 3, 6)]
    envelope = log["uploads"][key_of(2)]
    assert envelope["payload"]["results"] == 1
    assert envelope["payload"]["response"] == [details(2)]
    assert envelope["_metadata"]["params"] == {"ids": "1-2-3"}


def test_a_given_fixture_is_downloaded_even_if_stored(monkeypatch):
    log = fake_services(monkeypatch, stored=[2])

    run(make_config(), league_id=None, season=None, fixture_id=2)

    assert log["read"] == []
    assert list(log["uploads"]) == [key_of(2)]


def test_nothing_is_requested_when_every_match_is_stored(monkeypatch):
    log = fake_services(monkeypatch, fixtures=SEASON, stored=[1, 2, 3, 6])

    run(make_config())

    assert log["requests"] == []


def test_an_omitted_match_is_reported_and_does_not_stop_later_batches(
    monkeypatch, caplog
):
    log = fake_services(
        monkeypatch, fixtures=SEASON, respond=lambda ids: [details(ids[0])]
    )

    run(make_config(batch_size=3))

    assert list(log["uploads"]) == [key_of(1), key_of(6)]
    assert "no data for fixtures: [2, 3]" in caplog.text


def test_an_omitted_match_is_requested_again_by_the_next_run(monkeypatch):
    log = fake_services(monkeypatch, fixtures=SEASON, stored=[1, 3, 6])

    run(make_config(refresh_days=0))

    assert log["requests"] == [{"id": 2}]


def test_an_omitted_match_named_by_the_user_fails(monkeypatch):
    fake_services(monkeypatch, respond=lambda ids: [])

    with pytest.raises(ValueError, match=r"no data for fixtures: \[2\]"):
        run(make_config(), league_id=None, season=None, fixture_id=2)


def test_incomplete_matches_fail_once_after_every_batch_is_processed(monkeypatch):
    def respond(ids):
        items = [details(i) for i in ids]
        for item in items:
            if item["fixture"]["id"] in (1, 3):
                del item["players"]
        return items

    log = fake_services(monkeypatch, fixtures=SEASON, respond=respond)

    with pytest.raises(ValueError, match=r"Fixture 1 .*Fixture 3 "):
        run(make_config(batch_size=2))

    assert log["requests"] == [{"ids": "1-2"}, {"ids": "3-6"}]
    assert list(log["uploads"]) == [key_of(2), key_of(6)]


def test_a_response_without_a_detail_section_is_not_stored(monkeypatch):
    def respond(ids):
        item = details(ids[0])
        del item["players"]
        return [item]

    log = fake_services(monkeypatch, fixtures=SEASON, respond=respond)

    with pytest.raises(ValueError, match="players"):
        run(make_config())

    assert log["uploads"] == {}


@pytest.mark.parametrize(
    ("broken", "message"),
    [
        ({"league": {"id": 0, "season": 2023}}, "league id"),
        ({"league": {"id": None, "season": 2023}}, "league id"),
        ({"league": {"id": 88}}, "league season"),
        ({"league": {"id": 88, "season": 0}}, "league season"),
        ({"league": None}, "league id', 'league season"),
        ({"players": [{"team": {"id": 33}}, {"team": {"id": 0}}]}, "team id"),
        ({"players": [{"team": {"id": 33}}, {"team": None}]}, "team id"),
        ({"players": [{"team": {"id": 33}}, {}]}, "team id"),
        ({"players": [None]}, "team id"),
        ({"league": {"id": "0", "season": 2023}}, "league id"),
    ],
)
def test_a_match_without_an_id_is_rejected_and_the_others_are_stored(
    monkeypatch, broken, message
):
    def respond(ids):
        return [details(i, **(broken if i == 1 else {})) for i in ids]

    log = fake_services(monkeypatch, fixtures=SEASON, respond=respond)

    with pytest.raises(ValueError, match=rf"Fixture 1 .*{message}"):
        run(make_config(batch_size=2))

    assert log["requests"] == [{"ids": "1-2"}, {"ids": "3-6"}]
    # Nothing is written for the broken match, so an object stored before stays.
    assert list(log["uploads"]) == [key_of(i) for i in (2, 3, 6)]


def test_a_match_without_league_data_is_rejected(monkeypatch):
    item = details(2)
    del item["league"]
    log = fake_services(monkeypatch, respond=lambda ids: [item])

    with pytest.raises(ValueError, match="Fixture 2 .*league id"):
        run(make_config(), fixture_id=2)

    assert log["uploads"] == {}


@pytest.mark.parametrize("section", ["statistics", "players"])
def test_an_empty_detail_section_is_stored(monkeypatch, section):
    log = fake_services(
        monkeypatch, respond=lambda ids: [details(ids[0], **{section: []})]
    )

    run(make_config(), fixture_id=2)

    assert list(log["uploads"]) == [key_of(2)]


@pytest.mark.parametrize(
    ("settings", "arguments"),
    [
        ({"batch_size": 0}, {}),
        ({"batch_size": 21}, {}),
        ({}, {"max_fixtures": 0}),
        ({}, {"season": None}),
    ],
)
def test_invalid_input_fails_before_any_request(monkeypatch, settings, arguments):
    log = fake_services(monkeypatch, fixtures=SEASON)

    with pytest.raises(ValueError):
        run(make_config(**settings), **arguments)

    assert log["requests"] == []


def ids(log):
    return [request["id"] for request in log["requests"]]


def test_a_postponed_match_is_loaded_once_it_is_played(monkeypatch):
    log = fake_services(
        monkeypatch,
        fixtures=[(1, "FT", "2023-08-11"), (2, "PST", "2023-08-12")],
        stored=[1],
    )
    run(make_config(refresh_days=0))
    assert ids(log) == []

    # A later snapshot: the match got a new date and was played.
    log = fake_services(
        monkeypatch,
        fixtures=[(1, "FT", "2023-08-11"), (2, "FT", "2023-10-04")],
        stored=[1],
    )
    run(make_config(refresh_days=0))

    assert ids(log) == [2]


def test_a_moved_date_does_not_download_a_match_before_it_is_played(monkeypatch):
    log = fake_services(monkeypatch, fixtures=[(1, "NS", "2023-12-01")])

    run(make_config())

    assert ids(log) == []


@pytest.mark.parametrize(
    ("refresh_days", "expected"),
    [(None, [5, 2, 3]), (0, [5]), (1, [5, 3]), (30, [5, 1, 2, 3])],
)
def test_recent_matches_are_downloaded_again_after_new_ones(
    monkeypatch, refresh_days, expected
):
    log = fake_services(
        monkeypatch,
        fixtures=[
            (1, "FT", "2026-11-01"),
            (2, "FT", "2026-11-24"),
            (3, "FT", "2026-11-26"),
            (5, "FT", "2026-10-01"),
        ],
        stored=[1, 2, 3],
    )

    run(make_config(refresh_days=3), refresh_days=refresh_days)

    assert ids(log) == expected


def test_later_as_of_dates_download_only_the_new_matches(monkeypatch):
    log = fake_services(monkeypatch, fixtures=SEASON)
    run(make_config(), as_of_date="2023-08-12")
    assert ids(log) == [1, 2]

    log = fake_services(monkeypatch, fixtures=SEASON, stored=[1, 2])
    run(make_config(), as_of_date="2023-08-14")

    assert ids(log) == [3, 6]


def test_corrected_details_replace_the_stored_object(monkeypatch):
    fixtures = [(1, "FT", "2026-11-26")]
    log = fake_services(
        monkeypatch,
        fixtures=fixtures,
        stored=[1],
        respond=lambda requested: [details(1, events=[{"corrected": True}])],
    )

    run(make_config())

    envelope = log["uploads"][key_of(1)]
    assert envelope["payload"]["response"][0]["events"] == [{"corrected": True}]
