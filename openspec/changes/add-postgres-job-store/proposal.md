# Proposal

## Why

The web studio keeps each job in a `job.json` file inside its run workspace and rebuilds history by scanning `assets/temp/` on every request. That works for a handful of runs, but listing, filtering and searching get slower as runs accumulate, there are no queries across jobs, and a database is the base needed for later features (multi-user, search, statistics). Moving job records into PostgreSQL, run locally in Docker, gives a real, queryable store without changing how videos are made.

## What Changes

- Add PostgreSQL as the job store for the FastAPI backend (`fast_api/app/`), replacing `job.json` files as the source of truth for jobs.
- Add `docker-compose.yml` at the repository root with a single `db` service (PostgreSQL) and a named volume. FastAPI, Next.js, FFmpeg and Whisper keep running natively on Windows.
- Store in the database: job ID, topic, title, options, status, per-step progress, attempts, error and failed step, output file name, timestamps, source (UI or CLI), and clip source records.
- Media and logs stay on disk: clips, audio, subtitles, `job.log` in `assets/temp/<run>/`, and finished videos in `output/`.
- Database schema is versioned and applied automatically when the backend starts.
- Existing `job.json` files and CLI-only runs are imported into the database (idempotent, re-runnable). Old `job.json` files are left in place, untouched.
- Runs started from the CLI keep working without the database; the backend picks them up into the database when it next lists or opens runs.
- `.\run.ps1` (web mode) starts the database container, waits until it is ready, then starts the backend and frontend. `.\run.ps1 cli` does not need the database.
- `/api/health` reports database connectivity.
- **BREAKING (backend only)**: the web backend no longer starts without a reachable database; it fails with a clear message instead of falling back to files.

Assumptions (adjust before apply if wrong):
- Scope is jobs and history only: no users, login or permissions.
- PostgreSQL 17 image; published on host port `55432` (not 5432) to avoid clashing with a local Postgres such as Laragon's.
- Database credentials live in the root `.env` (shared by Docker Compose and the backend); defaults are for local development only.
- No data migration back from the database to `job.json` files.
- Depends on `add-web-ui` (and therefore `build-faceless-video-pipeline`); archive order: `build-faceless-video-pipeline` → `add-web-ui` → this change.

## Capabilities

### New Capabilities
- `job-database`: The local PostgreSQL database for job records: running it in Docker, connection configuration, schema versioning, readiness checks, and behaviour when it is unavailable.

### Modified Capabilities
- `video-jobs`: job records are persisted in the database instead of `job.json`; restart recovery reads from the database; CLI runs are imported into the database; existing `job.json` files are imported; clip sources are stored with the job.
- `web-api`: `/api/health` reports database status; job and sources endpoints read from the database.

## Impact

- New: `docker-compose.yml`, `fast_api/app/db.py` (engine, models, repository), `fast_api/app/migrations/` (Alembic), import command.
- Changed: `fast_api/app/jobs.py` (`JobStore` backed by the database, same interface for the runner and API), `fast_api/app/main.py` (startup checks, health), `fast_api/app/runner.py` (store clip sources on completion), `run.ps1`, `.env.example`, README.
- New Python dependencies (`fast_api/requirements-web.txt`): `sqlalchemy`, `psycopg[binary]`, `alembic`.
- New system requirement for the web studio: Docker Desktop running. The CLI does not need Docker.
- Tests: unit tests keep running offline (SQLite in-memory through the same models); a Postgres integration test runs against the Docker database when enabled.
