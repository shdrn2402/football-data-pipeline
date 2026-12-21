from datetime import UTC, datetime, timedelta, timezone

import pytest
from click.testing import CliRunner

from football_pipeline import cli, transfermarkt_cli
from football_pipeline.core import snapshot_date
from football_pipeline.warehouse import cli as warehouse_cli

LEAGUE = ["--league-id", "88", "--season", "2023"]


def set_clock(monkeypatch, now):
    """Sets the time of the module, given in UTC."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            # Without a time zone it answers as a local clock ahead of UTC would.
            moment = datetime.fromisoformat(now).replace(tzinfo=UTC)
            return moment.astimezone(tz or timezone(timedelta(hours=14)))

    monkeypatch.setattr(snapshot_date, "datetime", Clock)


@pytest.fixture
def run(monkeypatch):
    """Runs a command with its service replaced, returns the result and the dates."""
    set_clock(monkeypatch, "2026-12-21T12:00")
    dates = []
    for module in (cli, transfermarkt_cli, warehouse_cli):
        monkeypatch.setattr(module, "setup_logger", lambda: None)
    for module in (transfermarkt_cli, warehouse_cli):
        monkeypatch.setattr(module, "load_env", lambda: None)
    monkeypatch.setenv("AWS_S3_LANDING_BUCKET_NAME", "bucket")
    monkeypatch.setattr(
        cli, "load_config", lambda: {"api": {"endpoints": {"fixtures": {}}}}
    )
    monkeypatch.setattr(
        cli,
        "run_ingestion_pipeline",
        lambda **kwargs: dates.append(kwargs["snapshot_date"]),
    )
    monkeypatch.setattr(
        transfermarkt_cli,
        "run_transfermarkt_pipeline",
        lambda config, bucket, date: dates.append(date),
    )
    for name in ("load_fixtures", "build_staging"):
        monkeypatch.setattr(
            warehouse_cli, name, lambda league, season, date: dates.append(date)
        )
    monkeypatch.setattr(
        warehouse_cli,
        "load_player_snapshot",
        lambda dataset, league, season, date, team: dates.append(date),
    )
    monkeypatch.setattr(warehouse_cli, "load_transfermarkt", dates.append)

    def invoke(command, arguments):
        return CliRunner().invoke(command, arguments), dates

    return invoke


COMMANDS = [
    pytest.param(cli.cli, [], id="ingestion"),
    pytest.param(transfermarkt_cli.cli, [], id="transfermarkt"),
    pytest.param(warehouse_cli.cli, ["load-fixtures", *LEAGUE], id="load-fixtures"),
    pytest.param(warehouse_cli.cli, ["build-staging", *LEAGUE], id="build-staging"),
    pytest.param(
        warehouse_cli.cli,
        ["load-player-snapshot", "--dataset", "players", *LEAGUE],
        id="load-player-snapshot",
    ),
    pytest.param(warehouse_cli.cli, ["load-transfermarkt"], id="load-transfermarkt"),
]


@pytest.mark.parametrize(("command", "arguments"), COMMANDS)
def test_every_command_normalizes_the_date(run, command, arguments):
    result, dates = run(command, [*arguments, "--snapshot-date", "2026-12-1"])

    assert result.exit_code == 0, result.output
    assert dates == ["2026-12-01"]


@pytest.mark.parametrize("value", ["yesterday", "2026-13-01", "20261201", "2026-12-22"])
@pytest.mark.parametrize(("command", "arguments"), COMMANDS)
def test_every_command_rejects_an_invalid_or_future_date(
    run, command, arguments, value
):
    result, dates = run(command, [*arguments, "--snapshot-date", value])

    assert result.exit_code == 2
    assert "--snapshot-date" in result.output
    assert dates == []


def test_today_is_accepted(run):
    result, dates = run(cli.cli, ["--snapshot-date", "2026-12-21"])

    assert result.exit_code == 0, result.output
    assert dates == ["2026-12-21"]


def test_the_date_from_the_environment_is_normalized(run, monkeypatch):
    monkeypatch.setenv("INGEST_SNAPSHOT_DATE", "2026-12-1")

    result, dates = run(cli.cli, [])

    assert result.exit_code == 0, result.output
    assert dates == ["2026-12-01"]


@pytest.mark.parametrize("value", ["yesterday", "2026-12-22"])
def test_an_invalid_date_from_the_environment_is_rejected(run, monkeypatch, value):
    monkeypatch.setenv("INGEST_SNAPSHOT_DATE", value)

    result, dates = run(cli.cli, [])

    assert result.exit_code == 2
    assert dates == []


@pytest.mark.parametrize("command", [cli.cli, transfermarkt_cli.cli])
def test_the_default_is_the_utc_date_when_the_command_runs(run, monkeypatch, command):
    set_clock(monkeypatch, "2026-12-21T23:59")
    run(command, [])
    set_clock(monkeypatch, "2026-12-22T00:01")
    result, dates = run(command, [])

    assert result.exit_code == 0, result.output
    assert dates == ["2026-12-21", "2026-12-22"]


def test_every_snapshot_date_option_uses_the_type():
    commands = [cli.cli, transfermarkt_cli.cli, *warehouse_cli.cli.commands.values()]
    options = [
        parameter
        for command in commands
        for parameter in command.params
        if parameter.name == "snapshot_date"
    ]

    assert len(options) == len(COMMANDS)
    assert all(isinstance(o.type, snapshot_date.SnapshotDate) for o in options)
