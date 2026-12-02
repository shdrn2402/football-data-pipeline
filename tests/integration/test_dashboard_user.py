"""The rights of the dashboard user, checked by a real ClickHouse."""

import pytest

from football_pipeline.warehouse import clickhouse

# Not the name of a real installation, as the test drops the user.
USER = "dashboard_integration_test"


@pytest.fixture
def dashboard(database, monkeypatch):
    for table in ("dm_scouting_efficiency", "other_table"):
        clickhouse.execute(
            f"CREATE TABLE {table} (x UInt8) ENGINE = MergeTree ORDER BY x"
        )
    monkeypatch.setenv("CLICKHOUSE_DASHBOARD_USER", USER)
    monkeypatch.setenv("CLICKHOUSE_DASHBOARD_PASSWORD", "integration-password")
    clickhouse.create_dashboard_user()
    # A second run must succeed too.
    clickhouse.create_dashboard_user()
    with monkeypatch.context() as as_dashboard:
        as_dashboard.setenv("CLICKHOUSE_USER", USER)
        as_dashboard.setenv("CLICKHOUSE_PASSWORD", "integration-password")
        yield
    clickhouse.execute(f"DROP USER {USER}")


def test_the_dashboard_user_reads_the_mart(dashboard):
    assert clickhouse.execute("SELECT count() FROM dm_scouting_efficiency") == "0"


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT count() FROM other_table",
        "INSERT INTO dm_scouting_efficiency VALUES (1)",
        "TRUNCATE TABLE dm_scouting_efficiency",
        "DROP TABLE dm_scouting_efficiency",
        "CREATE TABLE new_table (x UInt8) ENGINE = MergeTree ORDER BY x",
    ],
)
def test_the_dashboard_user_cannot_do_anything_else(dashboard, statement):
    with pytest.raises(RuntimeError, match="ACCESS_DENIED"):
        clickhouse.execute(statement)
