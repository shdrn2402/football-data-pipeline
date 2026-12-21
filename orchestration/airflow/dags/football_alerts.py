"""The alerts about failed tasks and data warnings. No Airflow imports, so unit tested."""

import re
from collections.abc import Mapping

# Written by setup/airflow_setup.py from SLACK_WEBHOOK_URL.
CONNECTION_ID = "slack_webhook_conn"
# A Jinja template, rendered with the context of the failed task. The command of
# a container task names the league and season.
MESSAGE = """\
:red_circle: Airflow task failed
*DAG:* {{ ti.dag_id }}
*Task:* {{ ti.task_id }}{% if ti.map_index >= 0 %} [{{ ti.map_index }}]{% endif %}
*Run:* {{ dag_run.run_after.strftime('%Y-%m-%d %H:%M UTC') }}
{% if task.command is defined %}*Command:* `{{ task.command }}`
{% endif %}<{{ ti.log_url }}|Open the log>"""


def alerts_enabled(environment: Mapping[str, str]) -> bool:
    """Tells whether a webhook is set; without one no alert must be attempted.

    The placeholder of env.example is not an address, so it counts as unset.
    """
    return environment.get("SLACK_WEBHOOK_URL", "").strip().startswith("https://")


# Written by build_models in warehouse/transform.py as the last line of the log.
WARNINGS_MARKER = "dbt tests warned:"
# The warnings worth a message. The other tests that warn describe known gaps of the
# source and would repeat every day.
REPORTED_WARNINGS = {
    "player_id_pins_agree_with_the_rules": "player ID pairs whose rules now choose another ID than the pinned one",
    "quarantined_matches_are_reported": "finished matches without details in quarantine",
    "quarantined_records_are_reported": "records without an ID in quarantine",
    "recent_matches_have_player_statistics": "recently finished matches without player statistics, missing from the mart",
}
WARNING_MESSAGE = """\
:warning: Data warnings, the task succeeded
*DAG:* {{{{ ti.dag_id }}}}
*Task:* {{{{ ti.task_id }}}}
*Run:* {{{{ dag_run.run_after.strftime('%Y-%m-%d %H:%M UTC') }}}}
{warnings}
<{{{{ ti.log_url }}}}|Open the log>"""


def warning_message(output: object) -> str | None:
    """Returns the message about the warnings in the output of a container task.

    Args:
        output (object): What the task returned: the end of the container log.

    Returns:
        str | None: A Jinja template like MESSAGE, or None if nothing is to be sent.
    """
    _, marker, listed = str(output).partition(WARNINGS_MARKER)
    if not marker:
        return None
    counts = dict(re.findall(r"(\w+)=(\d+)", listed))
    lines = [
        f"• {counts[name]} {text}"
        for name, text in REPORTED_WARNINGS.items()
        if name in counts
    ]
    return WARNING_MESSAGE.format(warnings="\n".join(lines)) if lines else None
