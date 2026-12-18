# AGENTS.md

Rules shared by every AI agent working on this repository. Project facts (commands, architecture, data model, fixed rules) live only in [CLAUDE.md](CLAUDE.md), and the workflow and conventions in [CONTRIBUTING.md](CONTRIBUTING.md). Read both before any work: CLAUDE.md is written for Claude Code, but everything in it applies to every agent. Do not copy facts from it into this file or elsewhere; update CLAUDE.md instead.

## Roles

The user decides what is done and merges every pull request. Agents propose; nothing reaches GitHub without the user's yes.

- **Claude Code** (local, in this folder) implements: code, tests and docs, one issue per branch, commits and pull requests as CONTRIBUTING.md describes. It runs the checks from CLAUDE.md.
- **Codex** (local, in this folder) is an independent reviewer. By default it reads and reports and changes no files. It writes code only for a task the user gives it by name, then follows the same workflow as Claude Code, and never on a branch another agent is working on.
- **Project coordinator** (Claude in a claude.ai project) plans and reviews from outside. It reads the repository through GitHub, changes nothing on the user's computer, and drafts issues and review comments that are posted only after the user's yes.

## Secrets

Never read, print or copy these files, with any tool, including shell commands such as `cat`, `grep` or `env`:

- `.env` and `.env.*` (variable names come from `env.example`);
- `*.tfstate`, `*.tfstate.*`, `*tfvars` and `terraform/.terraform/`;
- `.claude/settings.local.json` and `airflow.cfg`.

Loading `.env` into a command (`--env-file .env`, `load_env()`) is fine as long as the output cannot show a value: no verbose or debug flags, no printed connection strings. Never write a secret value into code, tests, logs, commits, issues or pull requests.

## What to read

Tracked files are the source of truth: `git ls-files` lists them, and `git check-ignore -v <path>` explains why a file is not tracked. Parsing `.gitignore` by eye misses `.git/info/exclude` and global ignore files.

- Claude Code and Codex may read untracked local artifacts (`.venv/`, logs, caches) when debugging, but never commit them.
- The coordinator reads only tracked files.
- Notes passed between agents are kept outside the repository, or in a path excluded locally, never in a tracked file.

## Handing work over

- **Tasks** are GitHub issues in the format of CONTRIBUTING.md: context, a task checklist and acceptance criteria. An issue says what is wrong and what done looks like, not how to implement it.
- **Reviews** name the commit SHA they were made on, and give for each finding the file and line, a failure scenario and a severity. A review is kept outside the repository unless the user asks otherwise.
- **Fixed rules** in CLAUDE.md (backtest and model specs, index weights, seed rows only for pairs the user has reviewed) bind reviewers too: do not propose changing them because of a result.
- Commits and pull requests carry no AI co-author lines or "generated with" footers; AI use is disclosed in the README.
