"""The quarantine of finished matches without details, against a real ClickHouse."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from football_pipeline.warehouse import clickhouse
from football_pipeline.warehouse.transform import (
    DBT_DIR,
    build_staging,
    check_quarantine,
)


def days_ago(days):
    return (datetime.now(UTC).date() - timedelta(days=days)).isoformat()


def insert_snapshot(day, statuses):
    """One fixtures snapshot, statuses by fixture ID, built into staging."""
    for fixture_id, status in statuses.items():
        payload = {
            "fixture": {
                "id": fixture_id,
                "date": "2026-09-01T19:00:00+00:00",
                "status": {"short": status},
            },
            "teams": {"home": {"id": 1, "name": "H"}, "away": {"id": 2, "name": "A"}},
        }
        clickhouse.execute(
            "INSERT INTO raw_fixtures VALUES (88, 2026, {day:Date}, {id:UInt64}, "
            "toDateTime64({day:Date}, 3, 'UTC'), {payload:String})",
            {"day": day, "id": fixture_id, "payload": json.dumps(payload)},
        )
    build_staging(88, 2026, day)


def insert_details(fixture_id):
    clickhouse.execute(
        "INSERT INTO raw_match_details VALUES (88, 2026, {id:UInt64}, now64(3), 1, '{}')",
        {"id": fixture_id},
    )


def quarantined():
    return clickhouse.execute(
        "SELECT fixture_id, days_missing, is_acknowledged FROM quarantined_matches "
        "ORDER BY fixture_id"
    ).splitlines()


def test_a_recently_missing_match_is_listed_without_failing(database):
    insert_snapshot(days_ago(9), {1: "NS", 2: "NS", 3: "NS"})
    insert_snapshot(days_ago(2), {1: "FT", 2: "FT", 3: "PST"})
    insert_details(1)

    check_quarantine()

    # Counted from the first snapshot with the final result.
    assert quarantined() == ["2\t2\t0"]


def test_an_overdue_match_fails_until_its_details_arrive(database):
    insert_snapshot(days_ago(3), {1: "FT"})

    with pytest.raises(RuntimeError):
        check_quarantine()
    assert quarantined() == ["1\t3\t0"]

    insert_details(1)
    check_quarantine()
    assert quarantined() == []


def test_an_acknowledged_match_stays_listed_without_failing(database):
    seed = DBT_DIR / "seeds" / "quarantine_acknowledged.csv"
    original = seed.read_text()
    insert_snapshot(days_ago(30), {1: "FT"})
    try:
        seed.write_text('fixture_id,reason\n1,"never published"\n')
        check_quarantine()
    finally:
        seed.write_text(original)

    assert quarantined() == ["1\t30\t1"]


def test_a_run_is_not_failed_by_matches_of_another_season_or_league(database):
    # Left there by a run with an as-of date.
    insert_snapshot(days_ago(30), {1: "FT"})

    check_quarantine(season=2025)
    check_quarantine(season=2026, league_ids=(40,))
    assert quarantined() == ["1\t30\t0"]

    with pytest.raises(RuntimeError):
        check_quarantine(season=2026, league_ids=(40, 88))
