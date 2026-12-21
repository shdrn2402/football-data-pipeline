import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from jinja2 import Environment, StrictUndefined

sys.path.append(
    str(Path(__file__).resolve().parents[2] / "orchestration" / "airflow" / "dags")
)

from football_alerts import (
    MESSAGE,
    REPORTED_WARNINGS,
    WARNINGS_MARKER,
    alerts_enabled,
    warning_message,
)

from football_pipeline.warehouse import transform

LOG_URL = "http://localhost:8080/dags/football_facts/log"


def render(map_index=-1, template=MESSAGE, **task):
    """The message for a failed task; an unknown name in the template fails."""
    ti = SimpleNamespace(
        dag_id="football_facts",
        task_id="extract_injuries.run",
        map_index=map_index,
        log_url=LOG_URL,
    )
    return (
        Environment(undefined=StrictUndefined)
        .from_string(template)
        .render(
            ti=ti,
            dag_run=SimpleNamespace(run_after=datetime(2026, 12, 1, 6, tzinfo=UTC)),
            task=SimpleNamespace(**task),
        )
    )


def test_the_message_names_the_failed_task_and_links_its_log():
    message = render(map_index=0, command="ingest --league-id 40 --season 2026")

    assert message.splitlines()[1:] == [
        "*DAG:* football_facts",
        "*Task:* extract_injuries.run [0]",
        "*Run:* 2026-12-01 06:00 UTC",
        "*Command:* `ingest --league-id 40 --season 2026`",
        f"<{LOG_URL}|Open the log>",
    ]


def test_a_task_without_a_command_or_copies_has_neither_line():
    message = render()

    assert "*Task:* extract_injuries.run\n" in message
    assert "Command" not in message


@pytest.mark.parametrize(
    ("environment", "enabled"),
    [
        ({}, False),
        ({"SLACK_WEBHOOK_URL": ""}, False),
        ({"SLACK_WEBHOOK_URL": "  "}, False),
        ({"SLACK_WEBHOOK_URL": "your_slack_webhook_url"}, False),
        ({"SLACK_WEBHOOK_URL": "https://hooks.slack.com/services/x"}, True),
    ],
)
def test_alerts_need_a_webhook(environment, enabled):
    assert alerts_enabled(environment) is enabled


def test_reported_warnings_are_named_in_the_message():
    template = warning_message(
        "2026-12-01 WARNING dbt tests warned: "
        "stg_player_matches_have_profiles=9, player_id_pins_agree_with_the_rules=2, "
        "quarantined_records_are_reported=1"
    )

    message = render(map_index=0, template=template)

    assert message.splitlines()[4:] == [
        "• 2 player ID pairs whose rules now choose another ID than the pinned one",
        "• 1 records without an ID in quarantine",
        f"<{LOG_URL}|Open the log>",
    ]


@pytest.mark.parametrize(
    "output",
    [
        None,
        "Staging is built and its tests passed.",
        "dbt tests warned: stg_player_matches_have_profiles=9",
        # Named in the log, but not as a warning.
        "quarantined_records_are_reported=1",
    ],
)
def test_other_output_sends_nothing(output):
    assert warning_message(output) is None


def test_the_alerts_match_the_pipeline():
    assert WARNINGS_MARKER == transform.WARNINGS_MARKER
    for name in REPORTED_WARNINGS:
        test = (transform.DBT_DIR / "tests" / f"{name}.sql").read_text()
        assert "severity='warn'" in test
