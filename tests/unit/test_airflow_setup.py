import json
import re
import sys
from pathlib import Path

import pytest
import yaml
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "orchestration" / "airflow" / "setup"))

import airflow_setup

SOCKET = "/var/run/docker.sock"
SECRETS = {
    "FERNET_KEY": "own-fernet",
    "AIRFLOW__API_AUTH__JWT_SECRET": "own-jwt",
    "_AIRFLOW_WWW_USER_PASSWORD": "own-password",
}


@pytest.fixture(scope="module")
def compose():
    path = ROOT / "orchestration" / "airflow" / "compose.yaml"
    return yaml.safe_load(path.read_text())


def test_only_the_scheduler_gets_the_docker_socket(compose):
    services = compose["services"]
    with_socket = {
        name
        for name, service in services.items()
        if any(SOCKET in str(volume) for volume in service.get("volumes", []))
    }
    assert with_socket == {"airflow-scheduler"}
    assert {name for name, s in services.items() if "group_add" in s} == with_socket


def test_compose_has_no_fallback_for_a_secret(compose):
    environment = compose["services"]["airflow-init"]["environment"]
    for name in (
        "AIRFLOW__CORE__FERNET_KEY",
        "AIRFLOW__API_AUTH__JWT_SECRET",
        "_AIRFLOW_WWW_USER_PASSWORD",
    ):
        assert ":?" in environment[name], name


def test_compose_passes_no_connection_in_the_environment(compose):
    for name, service in compose["services"].items():
        keys = service.get("environment", {})
        assert not [key for key in keys if key.startswith("AIRFLOW_CONN_")], name


def test_each_service_gets_only_the_variables_it_needs(compose):
    services = compose["services"]
    assert not [name for name, service in services.items() if "env_file" in service]
    common = {
        "AIRFLOW_POSTGRES_USER",
        "AIRFLOW_POSTGRES_PASSWORD",
        "AIRFLOW_POSTGRES_DB",
        "FERNET_KEY",
        "AIRFLOW__API_AUTH__JWT_SECRET",
        "AIRFLOW__API_AUTH__JWT_ISSUER",
        "AWS_S3_LANDING_BUCKET_NAME",
        "API_DELAY_SECONDS",
        "FOOTBALL_CONFIG_HOST_DIR",
    }
    # The services that run DAG files check the webhook to turn alerts on.
    expected = {
        "airflow-apiserver": common,
        "airflow-triggerer": common,
        "airflow-scheduler": common | {"SLACK_WEBHOOK_URL"},
        "airflow-dag-processor": common | {"SLACK_WEBHOOK_URL"},
    }
    for name, variables in expected.items():
        values = " ".join(map(str, services[name]["environment"].values()))
        assert set(re.findall(r"\$\{(\w+)", values)) == variables, name


def test_compose_lists_every_variable_the_setup_script_reads(compose):
    environment = compose["services"]["airflow-init"]["environment"]
    assert airflow_setup.insecure_secrets(environment) == []
    connections = airflow_setup.build_connections(environment)
    assert connections["slack_webhook_conn"]["password"]


def test_services_start_only_after_the_whole_setup_succeeded(compose):
    services = compose["services"]
    script = services["airflow-init"]["command"][1]
    assert "airflow_setup.py check-secrets || exit 1" in script
    assert "&& python /opt/football/setup/airflow_setup.py import-connections" in script
    assert script.index("check-secrets") < script.index("/entrypoint bash")
    for name in ("apiserver", "scheduler", "dag-processor", "triggerer"):
        condition = services[f"airflow-{name}"]["depends_on"]["airflow-init"]
        assert condition == {"condition": "service_completed_successfully"}, name


def test_own_secrets_are_accepted():
    assert airflow_setup.insecure_secrets(SECRETS) == []


def test_every_secret_of_the_template_is_rejected():
    template = dotenv_values(ROOT / "env.example")
    assert airflow_setup.insecure_secrets(template) == list(SECRETS)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("FERNET_KEY", ""),
        ("AIRFLOW__API_AUTH__JWT_SECRET", "airflow_jwt_secret"),
        ("_AIRFLOW_WWW_USER_PASSWORD", "airflow"),
    ],
)
def test_check_names_the_secret_but_not_its_value(monkeypatch, name, value):
    for key, secret in (SECRETS | {name: value}).items():
        monkeypatch.setenv(key, secret)
    with pytest.raises(SystemExit) as error:
        airflow_setup.main("check-secrets")
    listed = error.value.code.split(": ")[1]
    assert listed == name


def test_connections_are_imported_from_a_file_that_is_deleted(monkeypatch):
    password = 'a"b\\n{}%'
    environment = {
        "AWS_ACCESS_KEY_ID": "id",
        "AWS_SECRET_ACCESS_KEY": password,
        "AWS_DEFAULT_REGION": "eu-central-1",
        "API_FOOTBALL_KEY": password,
        "CLICKHOUSE_USER": "user",
        "CLICKHOUSE_PASSWORD": password,
        "CLICKHOUSE_DB": "db",
    }
    seen = {}

    def run(command, check):
        assert check
        assert command[:-1] == ["airflow", "connections", "import", "--overwrite"]
        seen["path"] = Path(command[-1])
        seen["connections"] = json.loads(seen["path"].read_text())

    monkeypatch.setattr(airflow_setup.subprocess, "run", run)
    airflow_setup.import_connections(environment)

    assert not seen["path"].exists()
    assert {name: c["password"] for name, c in seen["connections"].items()} == {
        "aws_s3_conn": password,
        "api_football_conn": password,
        "clickhouse_conn": password,
        "slack_webhook_conn": "",
    }
