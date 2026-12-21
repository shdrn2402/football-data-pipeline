"""Parts shared by the football DAGs: settings, parameters and container tasks."""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import timedelta
from itertools import pairwise
from pathlib import Path

import yaml
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.providers.slack.notifications.slack_webhook import SlackWebhookNotifier
from airflow.sdk import Param, TaskGroup, get_current_context, task
from airflow.sdk.exceptions import AirflowException
from docker.types import Mount
from football_alerts import CONNECTION_ID, MESSAGE, alerts_enabled, warning_message

CONFIG_PATH = os.environ.get(
    "FOOTBALL_CONFIG_PATH", "/opt/football/configs/config.yaml"
)
TRACKED = yaml.safe_load(Path(CONFIG_PATH).read_text())["tracked"]
# The task containers read the same host config as the DAG, not the copy in the image.
CONFIG_MOUNT = Mount(
    target="/app/configs",
    source=os.environ["FOOTBALL_CONFIG_HOST_DIR"],
    type="bind",
    read_only=True,
)

AWS_ENV = {
    "AWS_ACCESS_KEY_ID": "{{ conn.aws_s3_conn.login }}",
    "AWS_SECRET_ACCESS_KEY": "{{ conn.aws_s3_conn.password }}",
    "AWS_DEFAULT_REGION": "{{ conn.aws_s3_conn.extra_dejson.get('region_name', 'eu-central-1') }}",
    "AWS_S3_LANDING_BUCKET_NAME": "{{ var.value.landing_bucket_name }}",
}
API_ENV = {
    **AWS_ENV,
    "API_FOOTBALL_KEY": "{{ conn.api_football_conn.password }}",
    "API_DELAY_SECONDS": "{{ var.value.get('api_delay_seconds', '') }}",
    "UV_NO_CACHE": "1",
}
WAREHOUSE_ENV = {
    **AWS_ENV,
    "CLICKHOUSE_HOST": "{{ conn.clickhouse_conn.host }}",
    "CLICKHOUSE_PORT": "{{ conn.clickhouse_conn.port }}",
    "CLICKHOUSE_USER": "{{ conn.clickhouse_conn.login }}",
    "CLICKHOUSE_PASSWORD": "{{ conn.clickhouse_conn.password }}",
    "CLICKHOUSE_DB": "{{ conn.clickhouse_conn.schema }}",
}

# Retries cover failures outside the request retries, such as S3 or the Docker
# daemon. The alert is sent only when a task has failed after them.
DEFAULT_ARGS = {
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "execution_timeout": timedelta(minutes=60),
    "on_failure_callback": [
        SlackWebhookNotifier(slack_webhook_conn_id=CONNECTION_ID, text=MESSAGE)
    ]
    if alerts_enabled(os.environ)
    else [],
}


def send_warnings(context: dict) -> None:
    """Sends the data warnings of a container task that succeeded, if it has any."""
    ti = context["ti"]
    output = ti.xcom_pull(task_ids=ti.task_id, map_indexes=ti.map_index)
    if text := warning_message(output):
        SlackWebhookNotifier(slack_webhook_conn_id=CONNECTION_ID, text=text)(context)


def common_params() -> dict:
    return {
        "season": Param(
            default=TRACKED["ongoing_season"],
            type="integer",
            enum=TRACKED["seasons"],
            description="Season start year",
        ),
        "league_ids": Param(
            default=[league["id"] for league in TRACKED["leagues"]],
            type="array",
            items={"type": "integer"},
            description="Tracked leagues to load",
        ),
        "snapshot_date": Param(
            default=None,
            type=["null", "string"],
            description="YYYY-MM-DD: snapshot to write or replay, the run date if empty",
        ),
        "replay": Param(
            default=False,
            type="boolean",
            description="Load stored snapshots without calling the API",
        ),
    }


def chain_stages(
    builder: Callable[..., dict], stages: list[str], gated: tuple[str, ...] = ()
) -> None:
    """Adds the stages to the current DAG, one after another.

    A stage is a task group that runs one container per command, one at a time
    within its pool. Extract stages call the API, the others use the warehouse.

    A stage runs even if the one before it failed, so a failure of one league does
    not stop the others. The run still ends as failed, see watcher below.

    Args:
        builder (Callable): Returns the commands of a run, a list per stage.
        stages (list[str]): Stage names in the order they run.
        gated (tuple[str, ...]): Stages that need the one before them to succeed.
    """

    @task
    def plan(stage: str) -> list[str]:
        context = get_current_context()
        return builder(
            TRACKED,
            run_date=context["dag_run"].run_after.strftime("%Y-%m-%d"),
            **context["params"],
        )[stage]

    def container_tasks(stage: str) -> TaskGroup:
        if stage.startswith("extract_"):
            pool, network, environment = "api_football", "bridge", API_ENV
        else:
            pool, network, environment = "warehouse", "football_airflow", WAREHOUSE_ENV
        with TaskGroup(group_id=stage) as group:
            DockerOperator.partial(
                task_id="run",
                pool=pool,
                trigger_rule="none_failed",
                image="football-pipeline:latest",
                api_version="auto",
                auto_remove="force",
                docker_url="unix://var/run/docker.sock",
                network_mode=network,
                environment=environment,
                mounts=[CONFIG_MOUNT],
                on_success_callback=[send_warnings]
                if alerts_enabled(os.environ)
                else [],
            ).expand(
                # A skipped stage never blocks the next one, whatever the rule.
                command=plan.override(
                    trigger_rule="none_failed" if stage in gated else "all_done"
                )(stage)
            )
        return group

    groups = [container_tasks(stage) for stage in stages]
    for upstream, downstream in pairwise(groups):
        upstream >> downstream

    # Airflow takes the state of a run from its last tasks, so a successful mart
    # would hide a failed league. The failed task has sent its own alert already.
    @task(trigger_rule="one_failed", retries=0, on_failure_callback=[])
    def watcher() -> None:
        raise AirflowException("A task of this run failed, see the tasks above.")

    groups >> watcher()
