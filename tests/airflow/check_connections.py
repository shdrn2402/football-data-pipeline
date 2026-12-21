"""Checks that the setup script stores connections Airflow reads back unchanged.

Runs in the Airflow image against a migrated, empty database, see the CI job
dag-parse. The passwords hold characters that break JSON or a URI.
"""

import os
import subprocess
import sys

from airflow.models import Connection
from airflow.utils.session import create_session

PASSWORD = 'q"b\\n\\s/@:#%41{{ x }}é'
ENVIRONMENT = {
    "AWS_ACCESS_KEY_ID": "key-id",
    "AWS_SECRET_ACCESS_KEY": PASSWORD,
    "AWS_DEFAULT_REGION": "eu-west-1",
    "API_FOOTBALL_KEY": PASSWORD,
    "CLICKHOUSE_USER": "user",
    "CLICKHOUSE_PASSWORD": PASSWORD,
    "CLICKHOUSE_DB": "db",
    "SLACK_WEBHOOK_URL": "",
}


def run_setup(**changes: str) -> str:
    result = subprocess.run(
        [
            sys.executable,
            "orchestration/airflow/setup/airflow_setup.py",
            "import-connections",
        ],
        env=os.environ | ENVIRONMENT | changes,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, "the setup script failed"
    return result.stdout + result.stderr


def stored() -> dict[str, Connection]:
    with create_session() as session:
        connections = session.query(Connection).all()
        session.expunge_all()
    return {connection.conn_id: connection for connection in connections}


output = run_setup(CLICKHOUSE_PASSWORD="old")
output += run_setup()
assert PASSWORD not in output, "a password was printed"

connections = stored()
assert set(connections) == {
    "aws_s3_conn",
    "api_football_conn",
    "clickhouse_conn",
    "slack_webhook_conn",
}
for name in ("aws_s3_conn", "api_football_conn", "clickhouse_conn"):
    assert connections[name].password == PASSWORD, name
    assert connections[name].is_encrypted, name
    assert PASSWORD not in connections[name]._password, name
assert not connections["slack_webhook_conn"].password
assert connections["aws_s3_conn"].login == "key-id"
assert connections["aws_s3_conn"].extra_dejson == {"region_name": "eu-west-1"}
clickhouse = connections["clickhouse_conn"]
assert (clickhouse.host, clickhouse.port, clickhouse.login, clickhouse.schema) == (
    "clickhouse",
    8123,
    "user",
    "db",
)
print("Connections stored, encrypted and read back unchanged")
