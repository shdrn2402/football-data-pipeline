"""Setup of the Airflow stack, run by the airflow-init service of compose.yaml.

No Airflow imports, so it is unit tested. Prints names only, never a value.

Usage: python airflow_setup.py check-secrets | import-connections
"""

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

# Values anyone can read in this repository: the placeholders of env.example and
# the fallbacks that compose.yaml had before.
KNOWN_VALUES = {
    "FERNET_KEY": {"your_fernet_key_here"},
    "AIRFLOW__API_AUTH__JWT_SECRET": {
        "your_generated_jwt_secret_here",
        "airflow_jwt_secret",
    },
    "_AIRFLOW_WWW_USER_PASSWORD": {"your_airflow_password", "airflow"},
}


def insecure_secrets(environment: Mapping[str, str]) -> list[str]:
    """Names the secrets that are empty or hold a value known from the repository."""
    return [
        name
        for name, known in KNOWN_VALUES.items()
        if environment.get(name, "").strip() in known | {""}
    ]


def build_connections(environment: Mapping[str, str]) -> dict[str, dict]:
    """Builds the connections of the DAGs in the format of `airflow connections import`."""
    return {
        "aws_s3_conn": {
            "conn_type": "aws",
            "login": environment["AWS_ACCESS_KEY_ID"],
            "password": environment["AWS_SECRET_ACCESS_KEY"],
            "extra": json.dumps({"region_name": environment["AWS_DEFAULT_REGION"]}),
        },
        "api_football_conn": {
            "conn_type": "generic",
            "password": environment["API_FOOTBALL_KEY"],
        },
        "clickhouse_conn": {
            "conn_type": "generic",
            "host": "clickhouse",
            "port": 8123,
            "login": environment["CLICKHOUSE_USER"],
            "password": environment["CLICKHOUSE_PASSWORD"],
            "schema": environment["CLICKHOUSE_DB"],
        },
        # Without a webhook the password is empty and no alert is sent.
        "slack_webhook_conn": {
            "conn_type": "slackwebhook",
            "password": environment.get("SLACK_WEBHOOK_URL", ""),
        },
    }


def import_connections(environment: Mapping[str, str]) -> None:
    """Writes the connections to the Airflow database, replacing the stored ones."""
    # The directory is readable by its owner only and is deleted afterwards.
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "connections.json"
        path.write_text(json.dumps(build_connections(environment)))
        subprocess.run(
            ["airflow", "connections", "import", "--overwrite", str(path)], check=True
        )


def main(command: str) -> None:
    if command == "check-secrets":
        if names := insecure_secrets(os.environ):
            sys.exit(
                "Set your own values in .env, these are empty or publicly known: "
                + ", ".join(names)
            )
    elif command == "import-connections":
        import_connections(os.environ)
    else:
        sys.exit(f"Unknown command: {command}")


if __name__ == "__main__":
    main(sys.argv[1])
