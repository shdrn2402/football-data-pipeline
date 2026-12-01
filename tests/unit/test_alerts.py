import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from jinja2 import Environment, StrictUndefined

sys.path.append(
    str(Path(__file__).resolve().parents[2] / "orchestration" / "airflow" / "dags")
)

from football_alerts import MESSAGE, alerts_enabled

LOG_URL = "http://localhost:8080/dags/football_facts/log"


def render(map_index=-1, **task):
    """The message for a failed task; an unknown name in the template fails."""
    ti = SimpleNamespace(
        dag_id="football_facts",
        task_id="extract_injuries.run",
        map_index=map_index,
        log_url=LOG_URL,
    )
    return (
        Environment(undefined=StrictUndefined)
        .from_string(MESSAGE)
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
