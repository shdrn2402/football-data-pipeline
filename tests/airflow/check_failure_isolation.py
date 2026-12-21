"""Runs the facts DAG in the Airflow image with containers that fail on purpose.

Not a pytest module: it needs Airflow, which is not a dependency of the project.
CI runs it in the job dag-parse, see .github/workflows/ci.yaml.
"""

from collections import defaultdict

from airflow.dag_processing.dagbag import DagBag
from airflow.providers.docker.operators.docker import DockerOperator


def run_facts(failing: str, conf: dict | None = None) -> tuple[str, dict[str, list]]:
    """Runs the DAG; a container fails if its command contains the given text.

    Returns the state of the run and the task states, a sorted list per task.
    """

    def execute(self, context):
        if failing in self.command:
            raise RuntimeError(f"Failed on purpose: {self.command}")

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
