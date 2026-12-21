import sys
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from football_pipeline import cli
from football_pipeline.core.config import DEFAULT_CONFIG_PATH
from football_pipeline.warehouse.cli import cli as warehouse_cli

sys.path.append(
    str(Path(__file__).resolve().parents[2] / "orchestration" / "airflow" / "dags")
)

from football_commands import build_dimension_commands, build_fact_commands

CONFIG = yaml.safe_load(DEFAULT_CONFIG_PATH.read_text())
TRACKED = CONFIG["tracked"]


def build(builder, **arguments):
    defaults = {"run_date": "2026-11-28", "season": 2026, "league_ids": []}
    return builder(TRACKED, **{**defaults, **arguments})


def facts(**arguments):
    return build(build_fact_commands, **arguments)


def dimensions(**arguments):
    return build(build_dimension_commands, **arguments)


@pytest.mark.parametrize(
    "run, stage", [(facts, "extract_fixtures"), (dimensions, "extract_players")]
)
def test_every_tracked_league_is_loaded_by_default(run, stage):
    extract = run()[stage]

    assert [command.split("--league-id ")[1].split()[0] for command in extract] == [
        "40",
        "88",
        "94",
        "144",
    ]
    assert all("--season 2026 --snapshot-date 2026-11-28" in c for c in extract)


def test_ongoing_season_is_one_of_the_tracked_seasons():
    assert TRACKED["ongoing_season"] in TRACKED["seasons"]


def test_profiles_are_loaded_only_by_the_dimensions_run():
    assert not [name for name in facts() if "players" in name]
    assert dimensions()["build_players_staging"][0].endswith("--profiles-only")


def test_the_facts_run_ends_with_the_mart_and_skips_absence_periods():
    result = facts()

    assert not [name for name in result if "sidelined" in name]
    assert result["build_mart"] == ["/app/.venv/bin/football-warehouse build-mart"]


def test_as_of_date_limits_only_the_match_details():
    result = facts(as_of_date="2026-09-01", league_ids=[88])

    assert result["extract_match_details"][0].endswith("--as-of-date 2026-09-01")
    assert "--as-of-date" not in result["extract_fixtures"][0]


def test_the_quarantine_is_checked_unless_matches_are_left_out_on_purpose():
    assert facts(league_ids=[88, 94])["check_quarantine"] == [
        (
            "/app/.venv/bin/football-warehouse check-quarantine "
            "--season 2026 --league-id 88 --league-id 94"
        )
    ]
    assert facts(as_of_date="2026-09-01")["check_quarantine"] == []


@pytest.mark.parametrize(
    "run, load_stage", [(facts, "load_fixtures"), (dimensions, "load_players")]
)
def test_a_replay_loads_a_stored_snapshot_without_the_api(run, load_stage):
    result = run(replay=True, snapshot_date="2026-11-01")

    assert all(commands == [] for name, commands in result.items() if "extract" in name)
    assert "--snapshot-date 2026-11-01" in result[load_stage][0]


@pytest.mark.parametrize("run", [facts, dimensions])
@pytest.mark.parametrize(
    "arguments",
    [
        {"league_ids": [39]},
        {"replay": True},
        {"snapshot_date": "yesterday"},
    ],
)
def test_invalid_parameters_are_rejected(run, arguments):
    with pytest.raises(ValueError):
        run(**arguments)


def test_an_invalid_as_of_date_is_rejected():
    with pytest.raises(ValueError):
        facts(as_of_date="2026-09-01; rm")


def test_every_command_is_accepted_by_its_cli(monkeypatch):
    monkeypatch.setattr(cli, "setup_logger", lambda: None)
    monkeypatch.setattr(cli, "load_config", lambda *paths: CONFIG)
    for name in (
        "run_ingestion_pipeline",
        "run_match_details_pipeline",
    ):
        monkeypatch.setattr(cli, name, lambda **kwargs: None)
    results = [facts(as_of_date="2026-09-01"), dimensions()]

    for task_commands in (c for result in results for c in result.values()):
        for command in task_commands:
            program, *arguments = command.split()
            if program.endswith("football-pipeline"):
                outcome = CliRunner().invoke(cli.cli, arguments)
            else:
                # --help after the options parses them without running anything.
                name, *options = arguments
                command_object = warehouse_cli.commands[name]
                command_object.make_context(name, list(options))
                continue
            assert outcome.exit_code == 0, (command, outcome.output)
