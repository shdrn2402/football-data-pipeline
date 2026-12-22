import gzip

import pytest

from football_pipeline.storage.s3 import build_s3_key, pack_json, unpack_json


@pytest.mark.parametrize(
    ("template_string", "kwargs", "expected_key"),
    [
        # No snapshot date
        (
            "raw/api_football/leagues/league_id={id}",
            {"id": 39, "season": 2024, "snapshot_date": "2026-10-02", "team": None},
            "raw/api_football/leagues/league_id=39/data.json.gz",
        ),
        (
            "raw/api_football/teams/league_id={league}/season={season}",
            {"league": 39, "season": 2024, "snapshot_date": "2026-10-02"},
            "raw/api_football/teams/league_id=39/season=2024/data.json.gz",
        ),
        # Snapshots by date
        (
            "raw/api_football/players_squads/team_id={team}/date={snapshot_date}",
            {"team": 33, "league": 39, "season": 2024, "snapshot_date": "2026-10-02"},
            "raw/api_football/players_squads/team_id=33/date=2026-10-02/data.json.gz",
        ),
        (
            "raw/api_football/transfers/team_id={team}/date={snapshot_date}",
            {"team": 33, "snapshot_date": "2026-10-02", "league": 39, "season": 2024},
            "raw/api_football/transfers/team_id=33/date=2026-10-02/data.json.gz",
        ),
        (
            "raw/api_football/standings/league_id={league}/season={season}/date={snapshot_date}",
            {"league": 39, "season": 2024, "snapshot_date": "2026-10-02"},
            "raw/api_football/standings/league_id=39/season=2024/date=2026-10-02/data.json.gz",
        ),
        # One object per match
        (
            "raw/api_football/fixtures_statistics/fixture_id={fixture}",
            {"fixture": 1035001, "snapshot_date": "2026-10-02", "league": 39},
            "raw/api_football/fixtures_statistics/fixture_id=1035001/data.json.gz",
        ),
        (
            "raw/api_football/fixtures/league_id={league}/season={season}/date={snapshot_date}",
            {
                "league": 39,
                "season": 2024,
                "snapshot_date": "2026-10-02",
                "team": 33,  # Extra parameter not in template must be ignored
            },
            "raw/api_football/fixtures/league_id=39/season=2024/date=2026-10-02/data.json.gz",
        ),
    ],
)
def test_build_s3_key_deterministic(template_string, kwargs, expected_key):
    assert build_s3_key(template_string, **kwargs) == expected_key


def test_build_s3_key_missing_placeholder():
    with pytest.raises(KeyError):
        build_s3_key("raw/api_football/fixtures_statistics/fixture_id={fixture}")


def test_packed_json_is_compact_repeatable_and_lossless():
    data = {"_metadata": {"source": "x"}, "payload": {"name": "Čech", "rating": 7.10}}

    body = pack_json(data)

    assert gzip.decompress(body).decode() == (
        '{"_metadata":{"source":"x"},"payload":{"name":"Čech","rating":7.1}}'
    )
    assert pack_json(data) == body
    assert unpack_json(body) == data
