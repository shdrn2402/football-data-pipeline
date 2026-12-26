# ⚽ Football Data Pipeline (ELT)

[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![Package Manager: uv](https://img.shields.io/badge/package--manager-uv-brightgreen)](https://docs.astral.sh/uv/)
[![IaC: Terraform](https://img.shields.io/badge/IaC-Terraform-purple)](https://www.terraform.io/)
[![Cloud: AWS S3](https://img.shields.io/badge/Cloud-AWS%20S3-orange)](https://aws.amazon.com/s3/)
[![Warehouse: ClickHouse](https://img.shields.io/badge/Warehouse-ClickHouse-yellow)](https://clickhouse.com/)
[![Transform: dbt](https://img.shields.io/badge/Transform-dbt-FF694B)](https://www.getdbt.com/)
[![Orchestrator: Airflow](https://img.shields.io/badge/Orchestrator-Airflow-blueviolet)](https://airflow.apache.org/)

An end-to-end ELT pipeline for football scouting. It collects match and player
statistics for four European leagues (EFL Championship, Eredivisie,
Liga Portugal, Belgian Pro League) from API-Football, together with Transfermarkt
market values, and stores the raw responses in an S3 landing zone. ClickHouse and
dbt turn them into a scouting mart that ranks players by an efficiency index and
compares it with their market value, to find players who may be undervalued.
Apache Airflow runs the daily and weekly loads; a backtest and a market value
model check how well the index works.

> 🤖 **Built with AI assistance.** The codebase was written with [Claude Code](https://claude.com/claude-code). I set the goals, took part in the architecture decisions, and reviewed and merged the changes.

## 🏗 System Architecture

```mermaid
flowchart TD
    subgraph Infrastructure ["Infrastructure as Code (Terraform)"]
        TF[Terraform] -.->|Provisions & Manages| S3[(AWS S3 landing zone)]
        TF -.->|Scoped Policies| IAM[AWS IAM Data Loader]
    end

    subgraph Sources ["Sources"]
        API[API-Football REST API]
        TM[transfermarkt-datasets]
    end

    subgraph Orchestration ["Orchestration (Apache Airflow)"]
        Airflow[DAGs: weekly dimensions, daily facts]
    end

    API -->|Paginated requests, rate limits| IngestApp[Containerized Python CLI]
    TM -.->|Copied by hand| IngestApp
    IngestApp -->|Raw responses and files| S3

    subgraph Warehouse ["Data Warehouse (ClickHouse + dbt)"]
        Raw[(raw)] -->|dbt models and tests| Staging[(staging)]
        Staging -->|dbt| Mart[(scouting mart)]
    end

    S3 -->|s3 table function| Raw
    Airflow -->|Runs extraction| IngestApp
    Airflow -->|Loads and builds| Warehouse

    Mart --> BI[Metabase dashboard]
    Mart --> Analysis[Backtest and market value model]
```

---

## ⚙️ Key Technical Features

* **Infrastructure as Code (IaC):** AWS S3 landing bucket and scoped IAM ingestion policies managed via **Terraform** (AWS provider ~> 6.0) with native S3 state locking. The state is kept in an S3 bucket shared by all my projects, each under its own key. The landing bucket is versioned, and Terraform cannot destroy it while it holds objects.
* **Budget Control:** A monthly **AWS Budgets** cost budget covers the whole AWS account, not only this project. It sends an email when actual costs exceed 80% of the limit or forecasted costs exceed 100%. It is managed with Terraform in a separate account-level project, not in this repository.
* **Resilient Ingestion Engine (`src/`):** Parameterized CLI built with `click` and `requests`. Features automated pagination, rate-limit sleep windows, dynamic S3 folder partitioning from per-endpoint templates (e.g. `league_id / season / date`), and structured logging.
* **Orchestration Layer:** **Apache Airflow 3.3.2** in a Docker Compose stack with a PostgreSQL 18 metadata database; every task runs the project image.
* **Local Data Warehouse:** **ClickHouse 26.8 LTS** included in the stack, with persistent volumes and a health check. The Airflow DAGs `football_dimensions` and `football_facts` load players, matches and injuries of the tracked leagues into raw tables, and build staging and the scouting mart with **dbt**.
* **Secure & Fast Containerization:** Lightweight Docker images leveraging Astral `uv` for sub-second dependency resolution, running under an unprivileged user (`ingest_user`) for container security.

---

## 📂 Repository Structure

```text
football-data-pipeline/
├── .github/workflows/        # CI: lint, format, unit and integration tests, DAG checks
├── configs/                  # Tracked leagues and API endpoint definitions
├── dashboards/scouting/      # Metabase questions as SQL files
├── docs/                     # Mart specification, assessment, reports, screenshots
├── orchestration/
│   └── airflow/              # Compose stack (Airflow, ClickHouse, Metabase) and DAGs
├── src/
│   └── football_pipeline/
│       ├── cli.py            # Ingestion CLI (API -> S3)
│       ├── transfermarkt_cli.py  # Market value files -> S3
│       ├── analysis/         # Backtest and market value model
│       ├── core/             # Configuration and logging
│       ├── domain/           # Domain schemas
│       ├── extractors/       # API-Football client, file downloads
│       ├── services/         # Ingestion services
│       ├── storage/          # S3 uploads
│       └── warehouse/        # ClickHouse loading CLI, SQL and the dbt project
├── terraform/                # IaC definitions (S3, IAM)
├── tests/
│   ├── airflow/              # Failure isolation and connections, run in the Airflow image
│   ├── integration/          # S3 loads, dbt models and dashboard queries on a real ClickHouse
│   └── unit/                 # No external services
├── AGENTS.md                 # Rules shared by all AI agents
├── CLAUDE.md                 # Project guide for Claude Code
├── CONTRIBUTING.md           # Workflow and conventions
├── Dockerfile                # Container build (Python 3.13 + uv, non-root user)
├── env.example               # Template of .env
├── pyproject.toml            # Packaging metadata and console scripts
└── uv.lock                   # Locked dependency tree
```

## 🛠 Tech Stack

| Domain | Tools / Technologies |
| :--- | :--- |
| **Language** | Python 3.13 |
| **Dependency Management** | Astral `uv`, `hatchling` |
| **CLI Framework** | `click` |
| **Cloud Storage** | AWS S3 |
| **Infrastructure as Code** | Terraform (AWS Provider ~> 6.0) |
| **Orchestration** | Apache Airflow 3.3.2, PostgreSQL 18 |
| **Data Warehouse** | ClickHouse 26.8 LTS |
| **Transformations** | dbt Core 1.12 with `dbt-clickhouse` |
| **Containerization** | Docker, Docker Compose |
| **Analysis** | `numpy` (linear regression of the market value model) |
| **Dashboard** | Metabase 0.64 (optional) |

---

## 🚀 Setup & Quickstart

### 1. Provision Infrastructure with Terraform
Terraform creates the S3 landing bucket and the IAM user that writes to it. Its state is stored in a separate S3 bucket, which must exist before `terraform init`: this repository does not create it.

**State bucket.** The `backend "s3"` block in `terraform/main.tf` points to my shared bucket. To deploy your own copy, create a bucket in your AWS account (or take one you already have) and put its name into `bucket`. Several projects can share it as long as each has its own `key`:
```bash
aws s3api create-bucket --bucket <state-bucket> --region eu-central-1 --create-bucket-configuration LocationConstraint=eu-central-1
aws s3api put-bucket-versioning --bucket <state-bucket> --versioning-configuration Status=Enabled
```

**Landing bucket and IAM user:**
```bash
cd terraform
terraform init
terraform plan -var="environment=dev"
terraform apply -var="environment=dev"
```

#### Restoring an overwritten object
The landing bucket keeps replaced and deleted versions for 90 days (`noncurrent_version_retention_days`). Restoring needs credentials that may read versions, which the data loader user does not have:
```bash
aws s3api list-object-versions --bucket <bucket> --prefix <key>
aws s3api copy-object --bucket <bucket> --key <key> --copy-source "<bucket>/<key>?versionId=<version-id>"
```

### 2. Configure Environment Variables
Copy the template to `.env` in the project root and fill in your credentials. Airflow and local runs read the same file:
```bash
cp env.example .env
```

```.env
# Ingestion API Configuration
API_FOOTBALL_KEY=your_football_api_key
# Optional pause between API requests in seconds (default: config.yaml)
API_DELAY_SECONDS=0.5

# AWS Configuration & Credentials
AWS_ACCESS_KEY_ID=your_aws_access_key_id
AWS_SECRET_ACCESS_KEY=your_aws_secret_access_key
AWS_DEFAULT_REGION=eu-central-1
AWS_S3_LANDING_BUCKET_NAME=football-data-pipeline-landing-zone-dev

# Airflow Credentials & Security
AIRFLOW_POSTGRES_USER=airflow
AIRFLOW_POSTGRES_PASSWORD=airflow
AIRFLOW_POSTGRES_DB=airflow
_AIRFLOW_WWW_USER_USERNAME=your_airflow_username
_AIRFLOW_WWW_USER_PASSWORD=your_airflow_password
# Host user ID (id -u) and docker group ID (getent group docker | cut -d: -f3)
AIRFLOW_UID=your_local_user_UID
AIRFLOW_DOCKER_GID=your_docker_group_gid
# Absolute host path of configs/, mounted into the task containers
FOOTBALL_CONFIG_HOST_DIR=/absolute/path/to/football-data-pipeline/configs
FERNET_KEY=your_fernet_key_here
AIRFLOW__API_AUTH__JWT_SECRET=your_generated_jwt_secret_here
AIRFLOW__API_AUTH__JWT_ISSUER=football-data-pipeline

# ClickHouse Credentials (host and port are used by local runs)
CLICKHOUSE_HOST=localhost
CLICKHOUSE_PORT=8123
CLICKHOUSE_USER=clickhouse
CLICKHOUSE_PASSWORD=your_clickhouse_db_password
CLICKHOUSE_DB=clickhouse_db_name
# Read-only user of the dashboard (create-dashboard-user)
CLICKHOUSE_DASHBOARD_USER=dashboard
CLICKHOUSE_DASHBOARD_PASSWORD=your_dashboard_password

# Optional: Slack alerts on failed tasks
SLACK_WEBHOOK_URL=your_slack_webhook_url
```

### 3. Build the Ingestion Image
The manual Docker run and the Airflow DAGs use this image:
```bash
docker build -t football-pipeline:latest .
```

### 4. Launch Orchestrator
Launch Airflow:
```bash
docker compose --env-file .env -f orchestration/airflow/compose.yaml up -d
```

Airflow does not start while `FERNET_KEY`, `AIRFLOW__API_AUTH__JWT_SECRET` or `_AIRFLOW_WWW_USER_PASSWORD` is empty or keeps its value from `env.example`: Compose names an empty variable at once, and `docker logs airflow-airflow-init-1` names one that still has the template value. The command that generates each key is in `env.example`.

On every start `airflow-init` writes the connections from `.env` to the Airflow database, encrypted with `FERNET_KEY`, so change them in `.env`, not in the UI. The UI password in `.env` applies only when the user is created; change it later with `airflow users reset-password` in the scheduler container. Put a value with `$`, `#` or quotes in single quotes. Only the scheduler mounts the Docker socket, which gives root access to the host. An Airflow service gets only the variables listed for it in `compose.yaml`, not the whole `.env`.

Variables exported in your shell take precedence over `.env` here, so unset your own `AWS_*` variables before launching, or Airflow receives them instead of the data loader keys.

Tasks read `configs/` from the host through `FOOTBALL_CONFIG_HOST_DIR`, so a config change applies to the next run; rebuild the image only after code changes.

| Service | Address |
| :--- | :--- |
| Airflow Web UI | `http://localhost:8080` |
| ClickHouse health check | `http://localhost:8123/ping` |
| ClickHouse SQL UI | `http://localhost:8123/play` |
| ClickHouse native TCP | `localhost:9000` |
| Metabase (optional, [dashboard](#-scouting-dashboard)) | `http://localhost:3000` |

The published ports are bound to `127.0.0.1`, so they are open to this machine only.

### 5. Run the CLIs Manually
Both CLIs load `.env` from the project root, or the file named by `PIPELINE_ENV_PATH`. Variables already set in the environment take precedence.
```bash
uv run football-pipeline --endpoint leagues --league-id 88
uv run football-pipeline --endpoint fixtures --league-id 88 --season 2023 --snapshot-date 2026-11-08

# Requires the ClickHouse service of a running stack (step 4)
uv run football-warehouse load-fixtures --league-id 88 --season 2023 --snapshot-date 2026-11-08
uv run football-warehouse build-staging --league-id 88 --season 2023 --snapshot-date 2026-11-08
```

Match details (events, lineups, team and player statistics) are downloaded for the finished matches of a fixtures snapshot, so extract the snapshot first:
```bash
uv run football-pipeline --endpoint match_details --league-id 88 --season 2023 --snapshot-date 2026-11-08 --max-fixtures 3
```
Each match is stored as `raw/api_football/match_details/fixture_id=<id>/data.json.gz`. Stored matches are skipped, so repeated runs continue the season. `--fixture-id` downloads one match again. `batch_size` in `configs/config.yaml` switches between one match per request and up to 20.

Player profiles (date of birth, nationality) come with `players_statistics`. `sidelined` then downloads the injury and suspension periods of those players, 20 per request. To try it on one team first:
```bash
uv run football-pipeline --endpoint players_statistics --league-id 88 --season 2023 --team-id 194
uv run football-pipeline --endpoint sidelined --league-id 88 --season 2023 --team-id 194
```
`sidelined` reads the latest players snapshot up to its `--snapshot-date` (default: today).

The DAGs do not load absence periods, as no mart field uses them since the [availability assessment](docs/availability_assessment.md). To refresh them by hand, for example to repeat the assessment, run the command above for a league season and then:
```bash
uv run football-warehouse load-player-snapshot --dataset sidelined --league-id 88 --season 2023 --snapshot-date <date>
uv run football-warehouse build-player-staging
```

Or run the ingestion inside the Docker container:
```bash
docker run --rm --env-file .env football-pipeline:latest football-pipeline --endpoint leagues --league-id 88
```

### 6. Run the DAGs
Both DAGs load one season of the leagues listed under `tracked` in `configs/config.yaml`.

| DAG | Loads | Schedule |
| :--- | :--- | :--- |
| `football_dimensions` | player profiles, which change rarely | Mondays 05:00 UTC |
| `football_facts` | fixtures, match details and injuries; rebuilds the scouting mart | daily 06:00 UTC |

The split follows how often the data changes: profiles cost requests on every run but gain little from a daily refresh. Player ages and nationalities come from the profiles, so **run `football_dimensions` first** for a new setup or season. A newcomer may lack a profile until the next dimensions run; a data test warns about it.

For matches, one algorithm serves finished and ongoing seasons: it downloads what is missing, plus the matches of the last `refresh_days` days, as the source corrects details late.

Both DAGs are created paused. Unpausing one schedules it for `ongoing_season`; keep them paused when the API plan is not active. A run needs an active API plan.

| Parameter | Meaning |
| :--- | :--- |
| `season` | Season start year |
| `league_ids` | Tracked leagues to load |
| `snapshot_date` | Snapshot to write or replay, the run date if empty; a replay requires it |
| `replay` | Load stored snapshots without calling the API |
| `as_of_date` | `football_facts` only: ignore matches played after this date, to show incremental loading on a finished season. It cannot show rescheduling: the API returns the final state |

Each stage is a task group mapped over the leagues. API stages share a one-slot pool, as they share one rate limit; warehouse stages share another, so dbt builds never overlap, even between the two DAGs:

* `football_dimensions`: `extract_players` → `load_players` → `build_players_staging`
* `football_facts`: `extract_fixtures` → `extract_match_details` → `extract_injuries` → `load_fixtures` → `build_fixtures_staging` → `load_match_details` → `load_injuries` → `build_player_staging` → `build_mart` → `check_quarantine`

**Failures.** A stage runs even if the one before it failed, so one league cannot stop the others: they are loaded and the mart is rebuilt. The failed league keeps what did load, so its fixtures can be newer than its statistics. Only `build_mart` needs its predecessor, as the data tests of the staging guard it; those tests cover all leagues together, so bad data of one league still stops the mart. The run still ends as failed: the last task, `watcher`, fails if any other did. A failed download makes the later stages of the same league fail too, so expect several alerts for one cause. The mart shows which league lags behind (`league_updated_on`, `league_last_match_on`).

**Quarantine.** The API sometimes omits a finished match. The download logs it and goes on, and the next run asks for it again. `check_quarantine` lists every finished match without details in `quarantined_matches`: a new one is a warning in the task log and in Slack, one missing for 3 days (`quarantine_days` in `dbt_project.yml`) fails the task and sends the alert. If the source confirms it has no details, add the match to the seed `quarantine_acknowledged` with the reason. The days count from the download that first showed the match as finished. A run tests only its own season and leagues, and skips the stage with `as_of_date`, which leaves matches out on purpose.

**Matches without IDs or statistics.** Match details that arrive without a league, a season or a team ID are not stored: the other matches are loaded and the mart is rebuilt, but the download task fails and sends the alert. A good version stored before stays. If a corrected match no longer has player statistics, its old rows leave staging and the mart, as the warehouse follows the source. Finished matches of the last 7 days (`recent_match_days` in `dbt_project.yml`) without player statistics are a warning in the task log and in Slack; `--fixture-id` downloads such a match again.

**Records without an ID.** Players and injuries that arrive without an ID cannot be tracked and never reach staging. Up to 5% of a league snapshot (`max_missing_id_percent` in `dbt_project.yml`) they are a warning in the task log and in Slack and are listed with their JSON in `quarantined_records`, which covers the latest full snapshot of each league season; snapshots of one team are not checked. Above that the response format has probably changed: the staging build fails, the mart keeps the previous data and the alert is sent. A single record never fails the build, as in a small snapshot it alone would exceed any percentage.

**Replay.** Fixture lists, players and injuries are stored per snapshot date, so the changes of a season can be replayed from S3 without calling the API: load the dates in order into an empty database, as staging keeps the latest ingested version. Match details are one object per match holding the latest download; older versions are restorable from S3 versioning for 90 days.

**Alerts.** A task that fails after its retries sends a message to Slack with the DAG, the task, the run time, the command and a link to the log; retries send nothing. A build that succeeds with a data warning sends one too, for the quarantine, for records without an ID, for recent matches without player statistics and for player IDs whose rules disagree with the pinned one; it repeats with every run until the cause is gone. Other warnings of the data tests stay in the log. It is optional:

1. Create a Slack app at <https://api.slack.com/apps>, activate **Incoming Webhooks** and add a webhook for a channel.
2. Put its address in `.env` as `SLACK_WEBHOOK_URL`. It lets anyone write to the channel, so never commit it.
3. Recreate the Airflow containers with the command of step 4.

Without an address no alert is attempted. An alert is sent once and not repeated if Slack is unreachable, and nothing is sent while Airflow itself is down, so silence does not prove that runs succeed. The log link points to `localhost`.

To test it, trigger `football_dimensions` with `replay` and a `snapshot_date` that has no snapshot, such as `2000-01-01`, for one league: `load_players` fails without calling the API. The message of such a test on 2026-12-01:

![Slack alert about a failed task](docs/screenshots/slack_alert.png)

The pause between requests is `0.5` seconds by default (the plan allows 300 requests per minute); `API_DELAY_SECONDS` in `.env` overrides it.

Check the result in the ClickHouse SQL UI. It connects to the `default` database, so qualify tables with your `CLICKHOUSE_DB` (`football` here):
```sql
SELECT league_id, season, uniqExact(fixture_id) AS matches, uniqExact(player_id) AS players
FROM football.stg_player_matches
GROUP BY league_id, season
ORDER BY season, league_id;
```

### Runs and loaded data
Captured on 2026-12-23 unless a caption gives another date; times in Airflow are shown as UTC+2.

Seasons 2015 to 2026 were loaded one run per season on 2026-11-28. These runs used the earlier single DAG, `football_incremental_elt`, before it was split into the two DAGs above. `repeat_2023` loaded a season a second time and wrote no match objects.

![Successful runs of the bulk load](docs/screenshots/airflow_bulk_runs.png)

All DAG runs of the last 24 hours succeeded. The skipped tasks are the extract stages of `replay` runs, which call no API, and `watcher`, which runs only if a task failed:

![Airflow overview with successful runs](docs/screenshots/airflow_overview.png)

Both DAGs enabled, with their schedules and next runs. The red bar is the Slack alert test of 2026-12-01 described above, which fails on purpose:

![Dimension and fact DAGs](docs/screenshots/airflow_dags.png)

A scheduled run of `football_facts` on 2026-12-23: every stage is a task group, the stages run one after another, and all succeeded on the first try. `watcher` is linked to every stage and fails the run if any task failed, so in a successful run it is skipped:

![Scheduled run of the facts DAG](docs/screenshots/airflow_facts_run.png)

Incremental loading in the live season: the log of `extract_match_details` for EFL Championship in the scheduled run of 2026-12-23. All 264 finished matches were already stored and none was recent enough to be downloaded again for late corrections, so the run requested no match details from the API:

![Log of an incremental download of match details](docs/screenshots/airflow_match_details_log.png)

Replay from S3, checked on 2026-11-30: the stored snapshots of 2026-11-27 to 2026-11-30 and the match details were loaded into an empty database without calling the API. Season 2026 matched the working database in all four leagues:

![Replayed and working databases side by side](docs/screenshots/clickhouse_replay.png)

Player match rows by season and league (40 EFL Championship, 88 Eredivisie, 94 Liga Portugal, 144 Belgian Pro League, which has player statistics from 2020). Not every low count is the same gap: in the Belgian Pro League in 2020 the source has no player statistics for 244 of 332 finished matches, while in Eredivisie 2019 74 matches were cancelled:

![Loaded player matches by season and league](docs/screenshots/clickhouse_coverage.png)

---

## 🗄 ClickHouse Data Model

**Layers.** Raw keeps the API responses as they came, in S3 as gzipped JSON under `raw/<source>/<endpoint>/...` and in `raw_*` tables. Staging parses, types and deduplicates them, one table per entity; this is where facts such as `stg_player_matches` and dimensions such as `stg_players` appear. The scouting mart is one wide table per player and season. Raw is organized by source, as one response can hold both facts and dimensions: player profiles come with `players_statistics`.

Each S3 path contains `date=<snapshot date>`, the date of the extraction run rather than the day a match was played. It is normally the day the data was extracted; a catch-up run or a manual `--snapshot-date` can differ, and `_metadata.ingested_at` keeps the actual time. The CLIs write it as `YYYY-MM-DD` and reject a date later than today (UTC). Every snapshot of a season stays in S3, and ClickHouse resolves them to one row per match.

| Table | ENGINE | PARTITION BY | ORDER BY |
| :--- | :--- | :--- | :--- |
| `raw_fixtures` | `ReplacingMergeTree(ingested_at)` | `(league_id, season)` | `(league_id, season, snapshot_date, fixture_id)` |
| `stg_fixtures` | `ReplacingMergeTree(ingested_at)` | `(league_id, season)` | `(league_id, season, fixture_id)` |

**ENGINE.** Raw and staging use `ReplacingMergeTree` because loads repeat: rows with the same `ORDER BY` key are collapsed and the latest `ingested_at` wins, so a corrected score replaces the old one.

**ORDER BY.** In ClickHouse this is also the deduplication key, so it defines what one row means. In `raw_fixtures` that is a match in a given snapshot, which keeps history. In `stg_fixtures` it is a match, which keeps only the current state. Queries always filter by league and season, so those columns come first.

**PARTITION BY.** `ReplacingMergeTree` only deduplicates within a partition, so the partition key must not change for a given match. That rules out partitioning by match date: a rescheduled match would move to another partition and stay duplicated. League and season never change for a match, and keep the partition count low.

**Re-runs and duplicates.** Replacement happens during background merges, so duplicates can physically exist for a while. Read `raw_fixtures` and `stg_fixtures` with `FINAL`, as the pipeline does:

```sql
SELECT count() AS physical_rows, uniqExact(fixture_id) AS matches FROM football.stg_fixtures;  -- rows may exceed matches
SELECT count() FROM football.stg_fixtures FINAL;  -- always one row per match
```

After the bulk load and repeated runs, `stg_fixtures` physically held 17,860 rows, while `FINAL` returned one row for each of the 16,390 matches:

![Deduplicated fixtures after repeated loads](docs/screenshots/clickhouse_dedup.png)

**Transformations.** `raw_fixtures` is created and loaded by Python. Staging is built and owned by dbt (`src/football_pipeline/warehouse/dbt`): `stg_fixtures` is an incremental model that appends one snapshot per run. It ignores `--full-refresh`, as rebuilding it from one snapshot would drop all other seasons.

**Data quality checks.** The load fails if the snapshot is empty. `dbt build` runs two tests: the first checks the raw snapshot for zero fixture or team IDs (the response format changed) and, on failure, skips the model, so such rows never reach staging; the second checks that every fixture of the snapshot reached staging. CI runs the models and both outcomes against a real ClickHouse. It also runs the ingestion services and every raw load against a local S3 server ([moto](https://docs.getmoto.org)), so a change of the stored format that the load SQL does not follow fails there.

### Player staging

Player data goes through the same raw and staging layers. Python loads S3 objects into raw tables, dbt builds and tests staging:
```bash
uv run football-warehouse load-match-details    # new and changed matches only
uv run football-warehouse load-player-snapshot --dataset players   --league-id 88 --season 2023 --snapshot-date 2026-11-08
uv run football-warehouse load-player-snapshot --dataset sidelined --league-id 88 --season 2023 --snapshot-date 2026-11-08
uv run football-warehouse load-player-snapshot --dataset injuries  --league-id 88 --season 2023 --snapshot-date 2026-11-08
uv run football-warehouse build-player-staging
uv run football-warehouse check-quarantine      # all finished matches without details
```
Add `--team-id` for a snapshot of one team. It is stored beside the league snapshot of the same date (`snapshot_team_id` in the raw tables, 0 for a whole league) and never replaces it: profiles and absence periods are taken from both, `stg_injuries` only from league snapshots. The DAGs run these steps, except for `sidelined`; `football_dimensions` uses `build-player-staging --profiles-only`.

| Staging table | One row per | Rebuilt |
| :--- | :--- | :--- |
| `stg_player_matches` | player and match, under the ID of the statistics | changed matches only, each replaced as a whole (`delete_insert`) |
| `stg_match_listings` | player listed in the lineups or the statistics of a match | changed matches only (`delete_insert`) |
| `stg_player_id_candidates` | match where one footballer has two IDs, with the ID today's data suggests | fully |
| `player_id_pins` | pair of IDs, with the ID chosen first | never: new pairs are added |
| `stg_player_id_corrections` | match where one footballer has two IDs, with the ID that is kept | fully |
| `stg_player_matches_resolved` | player and match, split IDs resolved | view |
| `stg_team_matches` | team and match: team statistics, with expected goals from 2023 | changed matches only (`delete_insert`) |
| `stg_players` | player (latest profile) | fully |
| `stg_sidelined_players` | player whose absences were requested | fully |
| `stg_sidelined_periods` | absence period | fully |
| `stg_injuries` | player and match, latest full snapshot of a league season | fully |
| `quarantined_matches` | finished match without details, with the days it has been missing | fully, by `check-quarantine` |

`player_id_pins` holds decisions, not derived data: without it new matches or profiles could move past seasons to the other ID of a player. Do not drop it, a rebuild would choose again. If the rules would now choose another ID, `player_id_pins_agree_with_the_rules` warns and the pinned one stays; a reviewed row in the seed `player_id_overrides` goes before the pin and ends the warning.

A reloaded match replaces all its rows, because `ReplacingMergeTree` alone would keep a player removed by a correction. The API sends `null` instead of zero for a player who played, so counting statistics become `0` for players with minutes in a match that has statistics, and stay `NULL` otherwise.

### Market values
Market values come from the open [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets), built from Transfermarkt data and used here for a non-commercial study. The files stay in the private bucket and are not part of this repository. Its updates are paused (data to 2026-07-06), so it is a static snapshot loaded once by hand, and no DAG loads it:
```bash
uv run football-transfermarkt --snapshot-date <date>               # dataset files -> S3, unchanged
uv run football-warehouse load-transfermarkt --snapshot-date <date>  # S3 -> raw
uv run football-warehouse build-transfermarkt-staging              # staging and player matches
```
`stg_players` must be built first. `build-mart` rebuilds these models too, and leaves the values `NULL` until a snapshot is loaded. If players and valuations hold different snapshot dates, as after a load that failed halfway, both builds fail: run `load-transfermarkt` again. `stg_transfermarkt_matches` links the players of both sources by date of birth and name and keeps the rule that matched them ([specification](docs/scouting_mart_spec.md#market-value-source)).

---

## 🎯 Scouting Mart

`dm_scouting_efficiency` holds one row per player and season: playing time, rates per 90 minutes, discipline, squad presence, market values at the end of the season and a year later, and an efficiency index that ranks a player against those of the same league, season and position ([specification](docs/scouting_mart_spec.md)). `football_facts` rebuilds it at the end of every run; by hand, build it after the staging models:
```bash
uv run football-warehouse build-mart
```

**Backtest, 2021 to 2024.** Players in the top fifth of the index grew in market value more often than comparable players: by 6.6 percentage points (95% interval 2.1 to 11.3). That is **below the 10 points set beforehand**, and the index was not shown to beat a ranking by API rating alone. Method, full results and limits: [docs/backtest.md](docs/backtest.md).
```bash
uv run football-warehouse backtest   # needs the mart with market values
```

> **The index weights are subjective.** They are an expert choice made before any test against outcomes, not derived from data. Learning them from team expected goals ([#83](https://github.com/shdrn2402/football-data-pipeline/issues/83)) was dropped before any training, as [the data cannot answer that question](docs/scouting_mart_spec.md#why-the-weights-are-not-learned-from-data).

**Market value model (experiment), 2022 to 2024.** A linear regression tested whether playing statistics predict the change of market value better than price, age, position and league. Its error was only **1.24% lower** (95% interval 0.28% to 2.17%), **short of the 3% threshold**. The feature set was revised after an earlier evaluation on the same seasons, so even this small gain may be optimistic. It does not show that the statistics are useful for scouting. Method, full results and limits: [docs/value_model.md](docs/value_model.md).
```bash
uv run football-warehouse value-model   # needs the mart with market values
```

---

## 📊 Scouting Dashboard

An optional [Metabase](https://www.metabase.com/) dashboard reads `dm_scouting_efficiency` and answers three questions: who are the best players of a position, which young players are worth watching, and how complete the data is. It is a view of the mart, not a model: the index weights stay subjective (see above). Questions are plain SQL files in [`dashboards/scouting/`](dashboards/scouting), covered by integration tests, so they survive a rebuilt Metabase.

| Question | Shows | Variables |
| :--- | :--- | :--- |
| `top_players.sql` | 100 best players by position percentile | season, league, position, max age |
| `young_prospects.sql` | at most 22 years old, top fifth of league and position, valued up to 1 million euros | season, league, position |
| `coverage.sql` | players with 450+ minutes and how many have a market value | none |

The young-prospect list is strict: a player **without a market value is left out**, so it is shorter than the list of all young players in the top fifth. Seasons 2021 to 2025 are offered. The dashboard shows no logos, photos or club names.

![Scouting dashboard for season 2025](docs/screenshots/metabase_dashboard.png)

The filters change both player tables; Max age applies to the top players only, and the coverage chart has no filters.
![Scouting dashboard with the filters Eredivisie, Forward and age 21](docs/screenshots/metabase_filters.png)

**Setup.** Metabase connects as a read-only ClickHouse user that sees only the mart, so a mistake in a question cannot change data.
```bash
# 1. Set CLICKHOUSE_DASHBOARD_USER and CLICKHOUSE_DASHBOARD_PASSWORD in .env, then create the user
uv run football-warehouse create-dashboard-user
# 2. Start Metabase next to the stack (profile "dashboard")
docker compose --env-file .env --profile dashboard -f orchestration/airflow/compose.yaml up -d
```
3. Open `http://localhost:3000` and create the admin account.
4. Add a ClickHouse database: host `clickhouse`, port `8123`, the dashboard user and your database name.
5. Create a native SQL question from each file. Set the variables in the side panel:
   - `season`: Text, dropdown list with a custom list (one value per line: 2025, 2024, 2023, 2022, 2021), a value is required, default `2025`.
   - `league`: Text, dropdown list with a custom list (EFL Championship, Eredivisie, Liga Portugal, Belgian Pro League), optional.
   - `position`: Text, dropdown list with a custom list (Goalkeeper, Defender, Midfielder, Forward), optional.
   - `max_age` (Top players only): Number, optional.
6. Put the questions on a dashboard and add the filters. Season, League and Position are of type Text or Category, operator Is, a dropdown list with the same custom list, **a single value** (several values break the SQL); Season has default 2025 and is required. Max age is of type Number, operator Equal to. Connect each filter to the variable of the same name on Top players and Young prospects; Max age only to Top players; Data coverage has no filters.

Metabase keeps its questions in the `metabase_data` volume.

---

## 🔍 Source Data Limitations

API-Football is a live source with gaps. The numbers were counted on all loaded matches of 2015 to 2026 on 2026-12-04; the first three rows come from the [availability assessment](docs/availability_assessment.md) of 2026-11-28. The findings shape the scouting mart; full evidence is in the [specification](docs/scouting_mart_spec.md#source-quality-findings).

| Finding | Decision |
|---|---|
| No source records injuries completely and equally: `/sidelined` covered 8% to 63% of the injury absences of `/injuries` by league, and `/injuries` has almost no rows for Liga Portugal and the Belgian Pro League | Injury availability is left out of the mart and its index |
| Absence from the matchday squad catches 92% to 99% of known injury absences, but only 12% to 33% of such absences are confirmed injuries | Kept as an informational count, `matches_out_of_squad`, outside the index |
| `/sidelined` covered only 18% of the suspensions of `/injuries` in Eredivisie and 11% in EFL Championship | Suspended matches come from `/injuries` only and stay `NULL` where it has no data. Cards per 90 minutes measure discipline everywhere |
| The `substitute` flag marks every player of a team as a starter in about half the team matches of 2015-2019 and of 2026 | Starters are taken from the lineups, which held 11 in all 30,000 team matches |
| The lineups and the statistics of a match can name one footballer by two IDs: 996 team matches had other than 11 starters. Rarely, two players share one ID (16 matches) | The two IDs are linked inside the match ([rule](docs/scouting_mart_spec.md#4-rules)), which leaves 98 team matches; the original ID is kept. Of a shared ID, the entry with minutes is kept |
| Whole league seasons lack a metric, which a missing-means-zero rule turns into zeros: tackles and blocks in 2015-2017, pass accuracy in 2015-2019 | A metric not recorded in a league season is `NULL`, and its weight goes to the other metrics. All index metrics exist from 2021 |
| `passes.accuracy` holds the number of accurate passes, not a percentage | The percentage is computed from it and `passes.total` |
| The `age` field of a player is the current age, even for a past season | Age is computed from the date of birth |

---

## 📌 Project Roadmap

- [x] Cloud infrastructure as code with Terraform (S3, IAM, S3 remote state with locking)
- [x] Ingestion CLI engine with rate-limiting, pagination, and S3 partitioning
- [x] Secure Docker container build with Astral uv and non-root user execution
- [x] Orchestration deployment via Docker Compose (Apache Airflow 3)
- [x] Scheduled ingestion in Airflow: weekly player profiles, daily incremental matches and absences
- [x] Local ClickHouse deployment via Docker Compose
- [x] Batch loading from S3 into ClickHouse (fixtures, Airflow)
- [x] Fixtures staging built with dbt, with data tests
- [x] Player match staging and scouting mart with dbt
- [x] Market values and a backtest of the efficiency index
- [x] Market value model
- [x] Interactive analytical dashboard on Metabase
