import hashlib

import pytest

from football_pipeline.warehouse import clickhouse

PASSWORD = "s3cret'; DROP USER x"


@pytest.fixture
def statements(monkeypatch):
    monkeypatch.setenv("CLICKHOUSE_USER", "admin")
    monkeypatch.setenv("CLICKHOUSE_DB", "football")
    monkeypatch.setenv("CLICKHOUSE_DASHBOARD_USER", "dashboard")
    monkeypatch.setenv("CLICKHOUSE_DASHBOARD_PASSWORD", PASSWORD)
    sent = []
    monkeypatch.setattr(clickhouse, "execute", sent.append)
    return sent


def test_the_user_gets_only_select_on_the_mart(statements):
    clickhouse.create_dashboard_user()

    digest = hashlib.sha256(PASSWORD.encode()).hexdigest()
    assert statements == [
        f"CREATE USER OR REPLACE dashboard IDENTIFIED WITH sha256_hash BY '{digest}'",
        "GRANT SELECT ON football.dm_scouting_efficiency TO dashboard",
    ]


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("CLICKHOUSE_DASHBOARD_USER", "admin"),
        ("CLICKHOUSE_DASHBOARD_USER", "default"),
        ("CLICKHOUSE_DASHBOARD_USER", "x; DROP USER admin"),
        ("CLICKHOUSE_DASHBOARD_USER", ""),
        ("CLICKHOUSE_DB", "football.*"),
        ("CLICKHOUSE_DASHBOARD_PASSWORD", ""),
        ("CLICKHOUSE_DASHBOARD_PASSWORD", "your_dashboard_password"),
    ],
)
def test_an_unusable_setting_sends_nothing(statements, monkeypatch, variable, value):
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValueError):
        clickhouse.create_dashboard_user()

    assert statements == []
