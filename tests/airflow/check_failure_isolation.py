"""Runs the facts DAG in the Airflow image with containers that fail on purpose.

Not a pytest module: it needs Airflow, which is not a dependency of the project.
CI runs it in the job dag-parse, see .github/workflows/ci.yaml.
"""

import os
from collections import defaultdict

# Read when the DAG files load. Nothing is sent: notify is replaced below.
os.environ["SLACK_WEBHOOK_URL"] = "https://slack.invalid/test"

from airflow.dag_processing.dagbag import DagBag
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.providers.slack.notifications.slack_webhook import SlackWebhookNotifier

messages = []
SlackWebhookNotifier.notify = lambda self, context: messages.append(self.text)


def run_facts(failing: str, conf: dict | None = None) -> tuple[str, dict[str, list]]:
    """Runs the DAG; a container fails if its command contains the given text.

    Returns the state of the run and the task states, a sorted list per task.
    """

    def execute(self, context):
        if failing in self.command:
            raise RuntimeError(f"Failed on purpose: {self.command}")
        # The last line of the container log.
        if "build-player-staging" in self.command:
            return "dbt tests warned: player_id_pins_agree_with_the_rules=2"
        return "done"

    messages.clear()
    DockerOperator.execute = execute
    # Connections and variables do not exist here.
    DockerOperator.template_fields = ("command",)
    dag = DagBag().dags["football_facts"]
    for task in dag.tasks:
        task.retries = 0
    run = dag.test(run_conf=conf)
    states = defaultdict(list)
    for instance in run.get_task_instances():
        states[instance.task_id].append(str(instance.state))
    return str(run.state), {name: sorted(found) for name, found in states.items()}


def check(actual, expected, what: str) -> None:
    if actual != expected:
        raise SystemExit(f"{what}: expected {expected}, got {actual}")
    print(f"ok: {what}")


ONE_FAILED = ["failed", "success", "success", "success"]

state, tasks = run_facts(failing="nothing fails")
check(state, "success", "a run without failures succeeds")
check(tasks["watcher"], ["skipped"], "the watcher stays silent")
check(
    [message.splitlines()[2:5:2] for message in messages],
    [
        [
            "*Task:* build_player_staging.run",
            "• 2 player ID pairs whose rules now choose another ID than the pinned one",
        ]
    ],
    "a warning is sent once and fails nothing",
)

state, tasks = run_facts(failing="--endpoint fixtures --league-id 88")
check(tasks["extract_fixtures.run"], ONE_FAILED, "one league fails to download")
check(tasks["load_fixtures.run"], ["success"] * 4, "the next stages still run")
check(tasks["build_mart.run"], ["success"], "the mart is rebuilt")
check(state, "failed", "the run is reported as failed")

state, tasks = run_facts(failing="build-player-staging")
check(tasks["build_mart.run"], ["upstream_failed"], "bad staging stops the mart")
check(tasks["check_quarantine.run"], ["success"], "the quarantine is still checked")
check(state, "failed", "the run is reported as failed")

state, tasks = run_facts(
    failing="nothing", conf={"replay": True, "snapshot_date": "2026-12-01"}
)
check(
    tasks["build_mart.run"], ["success"], "a replay skips the API and builds the mart"
)
check(state, "success", "a replay succeeds")
