"""The alert about a failed task. No Airflow imports, so it is unit tested."""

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
