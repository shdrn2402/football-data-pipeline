# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository. It is the single source of project facts for every agent; roles, secrets and handover rules shared by all agents are in AGENTS.md:

@AGENTS.md

## Commands

Python 3.13, managed with `uv`. CI (`.github/workflows/ci.yaml`) runs exactly these on PRs to `main`, each job only for the paths it depends on: `lint-and-unit` for anything but `*.md` and `docs/`, `integration` and `dag-parse` for the paths listed in the job `changes`. When a test starts to read a new path, add it there. `ci-ok` sums up the results and is the only job to make a required check:

```bash
uv sync --frozen --dev
uv run ruff check src/ tests/ orchestration/
uv run ruff format --check src/ tests/ orchestration/
uv run pytest tests/
RUN_INTEGRATION_TESTS=1 uv run pytest tests/integration   # dbt models and S3 loads; needs a ClickHouse, a test S3 server and CLICKHOUSE_* variables
```

A separate CI job, `dag-parse`, loads `orchestration/airflow/dags/` with `DagBag` in the `apache/airflow:3.3.2-python3.13` image and fails on an import error or if `football_dimensions` or `football_facts` is missing, then runs `tests/airflow/check_failure_isolation.py` and `tests/airflow/check_connections.py`. The image tag is set both there and in the compose file: change both when upgrading Airflow.

Single test: `uv run pytest tests/unit/test_warehouse.py::test_load_fixtures_fails_on_empty_snapshot`

Console scripts (defined in `pyproject.toml`):

```bash
uv run football-pipeline --endpoint fixtures --league-id 88 --season 2023 --snapshot-date 2026-11-08   # API -> S3
uv run football-warehouse load-fixtures --league-id 88 --season 2023 --snapshot-date 2026-11-08        # S3 -> ClickHouse raw
uv run football-warehouse build-staging --league-id 88 --season 2023 --snapshot-date 2026-11-08      # raw -> stg (dbt)
```

Orchestration stack:

```bash
docker build -t football-pipeline:latest .   # required: DAGs run this image, rebuild after code changes (DAG tasks mount configs/ from the host over the copy in the image)
docker compose --env-file .env -f orchestration/airflow/compose.yaml up -d
```

## Architecture

ELT pipeline: API-Sports (API-Football v3) → S3 landing zone (raw JSON) → ClickHouse (raw → staging → scouting mart). Infra in `terraform/` (S3 bucket, IAM) with remote state from `terraform-backend/`.

**Ingestion (`football-pipeline`)** — `cli.py` → `services/ingestion.py` → `extractors/football_api.py` (pagination, rate-limit sleep) → `domain/schemas.py` → `storage/s3.py`.
- Endpoints are data-driven by `configs/config.yaml`: each entry has `path`, `allowed_params` (whitelist of query params actually sent) and `s3_template` (S3 key layout, `raw/<source>/<endpoint>/...`; raw mirrors the source and is not split into facts and dimensions). The CLI takes the endpoint names from the config, so adding an endpoint means adding a config entry. `allowed_params` may only list parameters that `ingestion.py` can build (covered by a test).
- `match_details` has its own service (`services/match_details.py`): it takes finished matches from the `fixtures` snapshot of `--snapshot-date`, skips matches already in S3 (needs `s3:ListBucket`), and writes one object per match regardless of `batch_size` (1 sends `id`, more sends `ids`).
- `sidelined` has its own service too (`services/sidelined.py`): it takes player IDs from the latest `players_statistics` snapshot up to its date, requests them in batches and writes one snapshot only if every batch succeeds. `_metadata.params.players` lists the requested IDs, as the API omits players without absences.
- `date=snapshot_date` is sent to the API only where it matches snapshot semantics (`teams_statistics`). The CLI has no default league or season.
- Filters (`league`, `season`, `team`, `player`, `fixture`) missing from `s3_template` are added to the S3 key (`add_filter_partitions`), so a filtered run never overwrites a full snapshot. A missing template value fails before the API call.
- `request_page` retries network errors, 429, 5xx and `errors.rateLimit` with backoff, but not when the daily quota is exhausted. Limits are in `api.limits`; `API_DELAY_SECONDS` overrides the request pause (Airflow variable `api_delay_seconds`).
- An empty API response fails the run before the upload, unless the endpoint sets `allow_empty: true`.
- `ingestion.py` builds a superset of args, then filters by `allowed_params`. E.g. `fixtures` does not allow `date`, so it always fetches the whole season.
- Every S3 object is a `DataEnvelope`: `{"_metadata": {ingested_at, source, endpoint, params, snapshot_date}, "payload": <raw API response>}`, written to `<s3_template>/data.json`. Objects written before the rename in #62 hold the snapshot date under an older metadata key; nothing reads it.
- `date=` in S3 paths is the **snapshot date** (date of the extraction run; `_metadata.ingested_at` is the actual time), not the match date; all snapshots are kept. Every `--snapshot-date` option uses the type `SnapshotDate` (`core/snapshot_date.py`): keys are compared as text, so it normalizes the date, and it rejects a future one.

**Market values** — `football-transfermarkt` (`services/transfermarkt.py`) copies the files of the paused transfermarkt-datasets unchanged to `raw/transfermarkt/` (`transfermarkt` in the config), only if all of them download and pass their check; the uploads themselves are separate calls. It is a static dataset, loaded once by hand, no DAG, so its loader has no protection against a half-finished load except the dbt test `stg_transfermarkt_share_snapshot`, which fails the build if the two tables hold different snapshot dates. `load-transfermarkt` and `build-transfermarkt-staging` build `stg_transfermarkt_*` from the latest snapshot; `stg_transfermarkt_matches` links players by birth date and name; add a row to the seeds `transfermarkt_match_rejections` or `transfermarkt_match_overrides` only for a pair the user has reviewed. Loads need `use_hive_partitioning = 0`, or the `date=` of the key replaces the file column `date`. Never commit the files; never load their current or highest values.

**Backtest** — `football-warehouse backtest` (`analysis/backtest.py`) prints the report of `docs/backtest.md` from the mart. Its rules are fixed in the spec: do not change them, or the index weights, because of a result.

**Market value model** — `football-warehouse value-model` (`analysis/value_model.py`) trains linear regressions with `numpy` on `dm_value_training` and prints the report. Its rules are fixed in the spec: do not change them because of a result.

**Dashboard** — optional Metabase (`--profile dashboard` in the compose file, ports bound to 127.0.0.1) reads `dm_scouting_efficiency` as the read-only user made by `football-warehouse create-dashboard-user`. Its questions are the SQL files in `dashboards/scouting/` (Metabase variables `{{name}}`, tested in `tests/integration/test_dashboard_queries.py`); the young-prospect list leaves out players without a market value on purpose.

**Warehouse (`football-warehouse`)** — `warehouse/clickhouse.py` talks to ClickHouse over the HTTP interface with plain `requests` (no driver).
- Staging is a dbt project in `warehouse/dbt/`; dbt owns the staging tables. `build-staging` builds `stg_fixtures` from one snapshot passed as dbt vars (incremental `append`, `full_refresh=false`). `build-player-staging` builds the player models from the whole raw tables.
- `warehouse/transform.py` runs dbt as a subprocess from a directory without `.env`. Never import `dbt` into the pipeline process: on import it loads `.env` from the working directory, overriding `PIPELINE_ENV_PATH`, and breaks logging.
- Player raw loads: `load-match-details` reads only S3 objects that are new or modified since loaded (`source_modified_at`), after it deletes raw rows with league or season 0 (`delete_if_present`), which a corrected match would never replace; `load-player-snapshot` replaces one snapshot: it inserts first, then deletes the rows older than the S3 object (`_metadata.ingested_at`), so a failed load never leaves the snapshot empty. Never delete before the insert; until the delete old and new rows coexist, so read with `FINAL` or `argMax`. Loading the same object again deletes nothing: after a change of a `load_raw_*.sql` that alters the sorting key of a row, delete the old rows by hand; `snapshot_team_id` keeps the snapshot of one team apart from that of its league (0). Read a raw table through the macro `in_latest_league_snapshot` where the latest snapshot stands for the whole league. The column is not named `team_id`, as ClickHouse would resolve that to the alias of the same name in `stg_injuries`. `stg_player_matches`, `stg_team_matches` and `stg_match_listings` are `delete_insert` by `fixture_id`, so a match is replaced as a whole. That replaces only matches with new rows, so the post-hook `delete_superseded_matches` removes the rows of a match whose latest version lost its section, after the insert and only if there are any. Read `raw_match_details` with `FINAL` and the macro `is_latest_match_version`: a match that moved to another league or season keeps its older row under the old key. In `stg_player_matches` counting statistics follow the `played_count` macro (null means 0 only with minutes and match statistics).
- One footballer can have one ID in the lineups and another in the statistics. `stg_player_id_corrections` (from `stg_match_listings`, profiles and the seed `player_id_overrides`) links them per match. `stg_player_id_candidates` applies the rules to today's data; `player_id_pins` keeps the ID first chosen for a pair, so past seasons never move to the other ID. The pins are state: append only, `full_refresh=false`, never drop them. Read `stg_player_matches_resolved` downstream, which keeps `source_player_id`. Add a seed row only for a pair the user has reviewed.
- `stg_team_matches` (built with player staging) holds team statistics per match; its missing values stay NULL, as their meaning was not checked. `expected_goals` exists from 2023.
- `build-mart` rebuilds `dm_scouting_efficiency` (all seasons, atomic swap) from built staging, with the market value models, and runs in `football_facts` before the quarantine check. `league_updated_on` and `league_last_match_on` show the freshness of the primary league. Market values are taken `ASOF` 30 June after the season and a year later; the next value and growth are targets and never feed the index. Index weights are the seed `position_weights`, thresholds are dbt vars; a metric not recorded in a league season is NULL (`int_recorded_metrics`). Do not use `join_use_nulls=1` around `stg_player_matches_resolved`. Nullable values go to Decimal through the `nullable_decimal` macro. `dm_value_training`, built from the mart in the same run, is the training set of the market value model: its rules are fixed in the spec, and it never holds the next value.
- Other SQL lives in `warehouse/sql/*.sql`, split on `;` (one statement per HTTP request). Parameters use ClickHouse `{name:Type}` syntax and are sent as `param_<name>`; `run_sql_file` passes only params a statement references.
- `create_tables.sql` is idempotent and runs before each load/build.
- AWS keys for the `s3()` table function are substituted into SQL as escaped literals (`__AWS_ACCESS_KEY_ID__` placeholders), deliberately not as query params, so they're masked in ClickHouse logs.
- `build_fixtures_s3_url` builds the object key from the `fixtures` `s3_template`, so the S3 layout is defined only in `configs/config.yaml`. The warehouse reads it with `read_config()`, which needs no secrets. A test compares the URL with the key ingestion writes.
- Quality checks: `load_fixtures` raises if the snapshot loaded 0 rows, and before loading deletes raw rows with `fixture_id = 0` of the snapshot, so a re-run is not blocked by them; it counts them first and runs the `DELETE` only if there are any (`delete_if_present`, also used by the snapshot loads below), as every `DELETE` is a mutation, even one that matches nothing. dbt tests in `warehouse/dbt/tests/` check for zero IDs on the raw source (a failure skips the model) and that staging covers the snapshot.
- Data model: `raw_fixtures` and `stg_fixtures` are `ReplacingMergeTree(ingested_at)` partitioned by `(league_id, season)` — always read them with `FINAL`. `ORDER BY` is the dedup key (raw: per snapshot; stg: per match). Don't partition by match date (rescheduled matches would duplicate across partitions). See README "ClickHouse Data Model" for rationale.

**Orchestration** — Airflow (`orchestration/airflow/dags/`) launches the `football-pipeline:latest` container via `DockerOperator` over the docker socket, which only `airflow-scheduler` mounts (LocalExecutor runs the tasks there): never add it to the shared anchor. No business logic lives in DAGs.
- `football_dimensions` (Mondays 05:00 UTC: player profiles) and `football_facts` (daily 06:00 UTC: fixtures, match details, injuries, then `build_mart` and `check_quarantine`), both Airflow only and created paused, load one season of the `tracked` leagues from `configs/config.yaml`, which compose mounts read-only at `/opt/football/configs`; task containers get the same host folder at `/app/configs` (`FOOTBALL_CONFIG_HOST_DIR`), so they never read the copy baked into the image. Dimensions run first for a new season, as ages come from the profiles. `sidelined` is not loaded by any DAG (no mart field uses it); its CLI, loader and models stay for manual checks. Each stage is a task group (`plan` → mapped `run`) built by `dags/football_dag.py`; commands are built in `dags/football_commands.py`, which has no Airflow imports and is unit tested. `extract_*` stages use pool `api_football`, others pool `warehouse` (created by `airflow-init`). Params: `season`, `league_ids`, `snapshot_date`, `replay`, and `as_of_date` for facts.
- `match_details` downloads matches not stored yet, then stored ones played within `refresh_days` (0 with `--as-of-date`). A match the API omits is only logged (it fails with `--fixture-id`); a match without a detail section, or whose league ID, season or a team ID in the players section is missing or 0, is not stored (a good object already in S3 stays) and fails the run after all batches.
- `check-quarantine` rebuilds `quarantined_matches` (finished matches without details): a warning, then an error after the dbt var `quarantine_days`. Add a row to the seed `quarantine_acknowledged` only for a match the user has reviewed. A match that has details but no player statistics is not in quarantine: `recent_matches_have_player_statistics` warns about it for `recent_match_days` (dbt var, 7) after the match. It is missing from the mart, or has only minutes there if the source lists its players without any count.
- Player and injury records without an ID get `missing_id_hash` in raw (0 for the others), so they do not collapse under one key and can be counted. `raw_players_have_ids` and `raw_injuries_have_ids` fail the build if more than `max_missing_id_percent` (dbt var, 5) of the latest snapshot of a league season lack one, never for a single record; fewer go to `quarantined_records` with a warning. The `ALTER` in `create_tables.sql` adds the column to older tables; a sorting key takes only columns added by the same `ALTER`, so keep all of them in one statement. New readers of these raw tables must filter such rows by the IDs, not by the hash: rows loaded before the column have 0 there. A `--team-id` snapshot is not checked and does not count towards the share of its league.
- A stage runs whatever happened to the one before it (`all_done`), so one league cannot block the others; stages named in `gated` (`build_mart`) need it to succeed. The task `watcher` fails the run if any task failed. `tests/airflow/check_failure_isolation.py` proves this in the Airflow image (CI job `dag-parse`).
- A task that fails after its retries sends a Slack message (`dags/football_alerts.py`, unit tested), only if `SLACK_WEBHOOK_URL` is an `https://` address. `build_models` logs the dbt tests that warned as the last line, which `DockerOperator` returns; the DAG sends those named in `REPORTED_WARNINGS`. Log nothing after that line.
- Warehouse tasks join the fixed Docker network `football_airflow` to reach the `clickhouse` service; API tasks use `bridge`.

**Configuration / env vars** — one root `.env` (template: `env.example`) serves Airflow and local `uv run`; the code reads `API_FOOTBALL_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_LANDING_BUCKET_NAME`, `CLICKHOUSE_HOST/PORT/USER/PASSWORD/DB`. On every `up`, `airflow-init` runs `orchestration/airflow/setup/airflow_setup.py` (no Airflow imports, unit tested): it stops the start if `FERNET_KEY`, the JWT secret or the UI password is empty or a value from this repository, then writes the connections `aws_s3_conn`, `api_football_conn`, `clickhouse_conn` (host fixed to the `clickhouse` service) and `slack_webhook_conn` to the Airflow database, encrypted, replacing edits made in the UI. Do not build connection JSON in compose: it cannot escape a password. The Airflow services have no `env_file`, so a new variable must be listed in compose for each service that reads it; only `scheduler` and `dag-processor` run DAG files. Compose sets the variables `landing_bucket_name`, `api_delay_seconds`. `PIPELINE_CONFIG_PATH` / `PIPELINE_ENV_PATH` override config/.env locations. Both CLIs load the env file through `load_env()` (`core/config.py`), which never overrides variables already set.

**Tests** — unit tests (`tests/unit/`) use no external services; `tests/integration/` runs the dbt models against a real ClickHouse in a temporary database and is skipped unless `RUN_INTEGRATION_TESTS=1` (CI sets it). `test_raw_loads.py` runs the real services and every `load_raw_*.sql` against a local S3 server (moto, `S3_TEST_URL`, and `S3_TEST_CLICKHOUSE_URL` as ClickHouse sees it): a new raw load needs a test there, as the other tests insert into the raw tables directly. It replaces `build_s3_url`, so the AWS address itself is covered only by unit tests. In unit tests network, S3 and ClickHouse calls are replaced with `monkeypatch.setattr` on module-level functions (e.g. `ingestion.fetch_data`, `clickhouse.execute`). Keep functions module-level so this pattern keeps working.

## Conventions

Commit, issue, PR and branch conventions (must follow):

@CONTRIBUTING.md
