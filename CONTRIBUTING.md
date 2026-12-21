# Contributing

This guide describes how changes are made in this repository. The same rules apply to people and to AI coding agents.

## Development Setup

The project uses Python 3.13 and [uv](https://docs.astral.sh/uv/). Install the dependencies, including the development tools:

```bash
uv sync --dev
```

Environment variables, infrastructure and the Airflow stack are described in the README section [Setup & Quickstart](README.md#-setup--quickstart).

## Checks Before a Pull Request

CI runs these checks on every pull request to `main`, except one that changes only Markdown files or `docs/`. The integration tests and the Airflow checks below run only if files they depend on changed (job `changes` in `.github/workflows/ci.yaml`); the job `ci-ok` fails if any job failed or was cancelled. Run the checks locally first:

```bash
uv run ruff check src/ tests/ orchestration/
uv run ruff format --check src/ tests/ orchestration/
uv run pytest tests/
```

The integration tests run the dbt models and the S3 loads against a real ClickHouse in a temporary database. They are skipped unless `RUN_INTEGRATION_TESTS=1` is set and need the `CLICKHOUSE_*` variables. A local server ([moto](https://docs.getmoto.org)) stands in for AWS S3; start it in the network of the ClickHouse container, here the one of the Airflow stack:

```bash
docker run -d --rm --name football-test-s3 --network football_airflow --network-alias s3 -p 127.0.0.1:5000:5000 motoserver/moto:5.1.22
RUN_INTEGRATION_TESTS=1 uv run pytest tests/integration
```

CI also loads the Airflow DAGs in the Airflow image of the compose file (job `dag-parse` in `.github/workflows/ci.yaml`) and fails if a DAG file does not import or a DAG is missing, then runs the facts DAG with containers that fail on purpose (`tests/airflow/check_failure_isolation.py`) and checks that connections keep special characters in passwords (`tests/airflow/check_connections.py`). To run it locally, copy the commands of its steps; they need only Docker. When you upgrade Airflow, change the image tag in both the compose file and this job.

## Workflow

1. Open an issue that describes the change.
2. Create a branch from the latest `main`.
3. Commit the change and open a pull request that closes the issue.
4. Merge it with **Merge pull request** into `main`, then delete the remote branch.

## Branch Names

A branch name is a category prefix, a slash and a short description in kebab-case:

* `feature/<short-description>`: new capabilities, flows or pipelines (e.g. `feature/airflow-ingestion-dag`, `feature/scouting-mart`).
* `fix/<short-description>`: bug fixes (e.g. `fix/rate-limit-retry`).
* `chore/<short-description>`: repository maintenance, CI/CD, dependency upgrades and documentation.

## Commit Messages

Commit messages are written in English and follow [Conventional Commits](https://www.conventionalcommits.org/): `<type>[optional scope]: <description>`.

Types:

* `feat`: a new feature (e.g. `feat: add matches data extraction from API-Football`).
* `fix`: a bug fix (e.g. `fix: resolve rate limit handling in requests`).
* `refactor`: a code change that neither fixes a bug nor adds a feature (e.g. `refactor: extract s3 upload logic to a separate function`).
* `test`: adding or changing tests.
* `docs`: documentation only (e.g. `docs: update setup instructions in README`).
* `style`: formatting and whitespace, no logic changes.
* `chore`: maintenance, project setup and dependency updates that do not change production logic.

The description:

* uses the imperative, present tense: "add", not "added" or "adds";
* starts with a lowercase letter;
* has no period at the end.

Do not add `[skip ci]`: CI runs no tests for documentation-only pull requests by itself, while the tag in the last commit would also skip the checks of the code changed in the same pull request.

## Issues

* Written in English.
* Title: `<Type>: <Description>`, both parts capitalized, e.g. `Feature: Implement Parent Orchestration Flow for Automated Data Ingestion`. Common types are `Feature`, `Fix` and `Chore`.
* Body: the context of the change, a task checklist (`- [ ]`) and acceptance criteria (`- [ ]`).

## Pull Requests

* Written in English.
* Title: `<Type>(<scope>): <Description>`, with the type and the description capitalized, e.g. `Feature(airflow): Implement data ingestion DAG`.
* Body: a short summary of the changes and a closing keyword for the issue, e.g. `Closes #42`.
