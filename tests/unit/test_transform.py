import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from football_pipeline.warehouse import transform


@pytest.mark.parametrize("succeeded", [True, False])
def test_build_staging_passes_the_snapshot_and_fails_with_dbt(monkeypatch, succeeded):
    calls = []
    monkeypatch.setenv("DBT_TARGET_PATH", "unused")
    monkeypatch.setenv("DBT_LOG_PATH", "unused")
    monkeypatch.setattr(
        transform, "run_dbt", lambda arguments: calls.append(arguments) or succeeded
    )

    monkeypatch.setattr(transform, "read_warnings", dict)

    if succeeded:
        transform.build_staging(88, 2023, "2026-11-27")
    else:
        with pytest.raises(RuntimeError, match="dbt build failed"):
            transform.build_staging(88, 2023, "2026-11-27")

    (arguments,) = calls
    assert arguments[0] == "build"
    assert json.loads(arguments[arguments.index("--vars") + 1]) == {
        "league_id": 88,
        "season": 2023,
        "snapshot_date": "2026-11-27",
    }


def test_warnings_are_the_last_line_of_the_log(monkeypatch, tmp_path, caplog):
    results = [
        {"unique_id": "model.football.stg_players", "status": "success"},
        {"unique_id": "test.football.is_unique", "status": "pass", "failures": 0},
        {"unique_id": "test.football.one_warns", "status": "warn", "failures": 3},
        {"unique_id": "test.football.two_warns", "status": "warn", "failures": 1},
    ]
    (tmp_path / "run_results.json").write_text(json.dumps({"results": results}))
    monkeypatch.setenv("DBT_TARGET_PATH", str(tmp_path))
    monkeypatch.setenv("DBT_LOG_PATH", str(tmp_path))
    monkeypatch.setattr(transform, "run_dbt", lambda arguments: True)

    with caplog.at_level("INFO"):
        transform.build_models(("stg_players",))

    assert caplog.messages[-1] == "dbt tests warned: one_warns=3, two_warns=1"


@pytest.mark.parametrize("content", [None, "not json", "{}"])
def test_unreadable_results_do_not_fail_a_finished_build(
    monkeypatch, tmp_path, caplog, content
):
    if content is not None:
        (tmp_path / "run_results.json").write_text(content)
    monkeypatch.setenv("DBT_TARGET_PATH", str(tmp_path))

    assert transform.read_warnings() == {}
    assert "Cannot read the warnings" in caplog.text


def test_dbt_runs_outside_a_directory_with_an_env_file(monkeypatch, tmp_path):
    calls = {}

    def fake_run(command, cwd, check):
        calls.update(command=command, cwd=cwd)
        return subprocess.CompletedProcess(command, returncode=0)

    monkeypatch.setattr(transform, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(transform.subprocess, "run", fake_run)

    assert transform.run_dbt(["build"])

    assert calls["command"][-3:] == ["-m", "dbt.cli.main", "build"]
    assert calls["cwd"] == tmp_path / "work"
    assert not (calls["cwd"] / ".env").exists()


def test_importing_the_warehouse_cli_does_not_load_a_local_env_file(tmp_path):
    (tmp_path / ".env").write_text("PROBE_VARIABLE=leaked\n")
    environment = {
        **os.environ,
        "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src"),
    }
    environment.pop("PROBE_VARIABLE", None)
    code = (
        "import os, football_pipeline.warehouse.cli; "
        "print(os.environ.get('PROBE_VARIABLE'))"
    )

    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == "None"
