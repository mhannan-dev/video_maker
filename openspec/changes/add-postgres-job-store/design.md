# Design

## Context

See proposal.md — Why. Requirements are in `specs/`. Current state (from `add-web-ui`, reorganised under `fast_api/`):
- `fast_api/app/jobs.py` holds a `Job` dataclass and `JobStore` with a small interface used everywhere else: `create(topic, options)`, `get(id)`, `save(job)`, `list()`, `recover()`, `workspace(id)`, `root`, and an `RLock` (`store.lock`) that the runner holds around read-modify-write sequences.
- `JobStore` keeps an in-memory dict loaded from `assets/temp/*/job.json` and synthesises CLI runs via `_discover()`.
- `runner.py` and `main.py` only use that interface, so swapping the persistence underneath is contained to `jobs.py` plus startup wiring.
- The FastAPI app runs as a single uvicorn process with one worker thread.
- Docker 29 / Compose v5 are installed on the dev machine; Docker Desktop must be running for the database. Laragon is installed and may own port 5432.

## Goals / Non-Goals

**Goals:**
- Same `JobStore` interface, so `runner.py` and the API routes barely change.
- Unit tests stay offline and fast (no Docker needed).
- CLI stays database-free.

**Non-Goals:**
- Users/auth, multi-process or multi-host backends, connection pooling tuning.
- Storing media, logs or `script.json` in the database.
- Dockerising FastAPI, Next.js, FFmpeg or Whisper.
- Writing back to `job.json` (no dual-write).

## Decisions

### PostgreSQL 17 in Docker Compose, DB only
`docker-compose.yml` at the repo root:
```yaml
services:
  db:
    image: postgres:17-alpine
    environment: { POSTGRES_USER: ${POSTGRES_USER:-video_maker}, POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-video_maker}, POSTGRES_DB: ${POSTGRES_DB:-video_maker} }
    ports: ["127.0.0.1:${DB_PORT:-55432}:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck: { test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"], interval: 2s, timeout: 3s, retries: 30 }
    restart: unless-stopped
volumes: { pgdata: {} }
```
Compose reads the root `.env` automatically for `${…}` substitution, so one `.env` serves both Compose and the backend. Bound to `127.0.0.1` only; host port `55432` avoids a local Postgres on 5432. *Alternatives:* SQLite — simpler and enough for one user, but the user asked for Postgres in Docker and it is the better base for later multi-user work; full-stack Compose — rejected by the user (heavy image, slower Whisper, harder FFmpeg/GPU).

### SQLAlchemy 2 (Core + ORM) with psycopg 3, Alembic migrations
- `fast_api/app/db.py`: `make_engine(url)`, `Base`, models, and `session_scope()`.
- Models use portable types (`String`, `Text`, `Integer`, `Boolean`, `DateTime(timezone=True)`, and `JSON().with_variant(JSONB, "postgresql")`), so the same models run on SQLite in unit tests and on Postgres for real.
- Alembic in `fast_api/app/migrations/`; at startup `alembic upgrade head` runs programmatically. If the database revision is unknown to the code (newer), startup fails (spec: refuse newer schema).
*Alternatives:* raw psycopg + hand-written SQL migrations — fewer deps but more code; SQLModel — extra layer, little gain.

### Schema
- `jobs`: `id` (PK, workspace dir name), `topic`, `title`, `options` (JSON), `status` (indexed), `steps` (JSON), `attempts` (JSON list), `error`, `failed_step`, `output_file`, `source` (`ui`|`cli`), `resumable`, `queue_generation`, `created_at` (indexed, desc listing), `updated_at`.
- `job_sources`: `id` PK, `job_id` FK → `jobs.id` ON DELETE CASCADE, `scene`, `provider`, `video_id`, `page_url`, `author`, `keyword`; unique (`job_id`, `scene`).
Steps and attempts stay JSON: they are always read and written with the job, never queried individually, and this keeps the `Job` dataclass mapping one-to-one.

### `JobStore` keeps its interface; persistence moves to the database
- `JobStore(project_root, engine)`: `create/get/save/list/recover/workspace/lock/root` unchanged in signature and return types (`Job` dataclass copies). `save()` upserts the row in its own transaction; the in-memory dict is dropped — the database is the single source of truth, which removes cache-staleness bugs.
- `store.lock` remains: the runner's read-modify-write sequences run in one process, so the lock still serialises them; the DB transaction makes each write atomic.
- Secret scrubbing (`scrub()`) is still applied before every write and in `Job.public()`, as today.
- `workspace(id)` validation (regex + must be a direct child of `assets/temp/`) is unchanged; a job row whose workspace folder was deleted is still listed but its media endpoints return 404.

### CLI runs and import
- **CLI runs:** `list()` scans `assets/temp/` for directories without a row and inserts a `source='cli'` row built by the existing `_discover()` logic; `get(id)` does the same for a single ID. CLI-sourced rows are refreshed from disk (status/steps/output) on read until the backend runs them (resume turns them into managed jobs), because the CLI may still be writing to them.
- **job.json import:** at startup, after migrations, every `job.json` whose ID has no row is inserted (`INSERT … ON CONFLICT DO NOTHING` semantics via SQLAlchemy). Existing rows are never overwritten, so re-runs are safe and newer database state wins. Also exposed as `python -m app.db import-files` for manual use. Files are never modified or deleted.
- Import and recovery order at startup: migrate → import → `recover()` (marks queued/running as interrupted) → start worker.

### Sources
On job completion (and when importing/refreshing a CLI run whose `broll` step is done), the runner reads `sources.json` and replaces that job's `job_sources` rows. `GET /api/jobs/{id}/sources` returns DB rows when present, else falls back to the file (covers jobs still running).

### Configuration and secrets
`DATABASE_URL` wins if set; otherwise `postgresql+psycopg://{POSTGRES_USER}:{POSTGRES_PASSWORD}@127.0.0.1:{DB_PORT}/{POSTGRES_DB}`. These five keys are added to `.env.example` but are **not** pipeline `Settings` fields (the CLI does not need them); the backend reads them in `app/db.py` via `dotenv_values` + `os.environ`. The password is registered with `pipeline.config.register_secrets()` so existing redaction covers logs and errors; connection errors are re-raised as `rendered URL with password hidden` (`engine.url.render_as_string(hide_password=True)`).

### Startup and health
FastAPI lifespan: build engine → retry `SELECT 1` up to 30 s → on failure raise `RuntimeError("Database not reachable at 127.0.0.1:55432/video_maker. Start it with: docker compose up -d db")` → migrate → import → recover → start worker. `/api/health` runs `SELECT 1` with a 2 s timeout → `200 {status: ok, database: ok}` or `503 {status: degraded, database: unavailable}`.

### Launcher
`run.ps1` web mode, before starting uvicorn: check `docker info` (else "Start Docker Desktop"), `docker compose up -d db`, then poll `docker compose ps --format json` health (or `docker inspect` health status) up to 60 s. CLI mode is unchanged. A `.\run.ps1 db` sub-command is not added (keep one entry point; `docker compose` commands are documented instead).

### Testing
- **Unit (offline, default `pytest`):** a fixture builds an SQLite in-memory engine (`StaticPool`) with `Base.metadata.create_all` and passes it to `create_app(project_root, runner_cmd, engine=...)`. All existing API/job tests run against it unchanged except where they assert on `job.json`; those switch to asserting database rows. New tests: import (idempotent, keeps newer DB state, files untouched), CLI-run upsert/refresh, sources persistence and fallback, health 200/503 (engine disposed), password not in errors.
- **Integration (`-m integration`, needs Docker):** start/attach to the Compose `db`, run Alembic upgrade from empty, run the job lifecycle with the fake runner, restart-the-app recovery, and data survives `docker compose restart db`.
- Migration test: `alembic upgrade head` then `alembic check` (no model/migration drift).

## Risks / Trade-offs

- [Docker Desktop not running → studio cannot start] → launcher checks first and prints the fix; CLI unaffected.
- [SQLite unit tests can hide Postgres-specific behaviour (JSONB, timezone, upsert syntax)] → portable types, dialect-specific upsert behind one helper, and a Postgres integration test covering the lifecycle and import.
- [Port conflict on 55432] → `DB_PORT` configurable in `.env`.
- [CLI writes to a workspace while the backend refreshes its row] → CLI rows are read-only from the backend's point of view until resumed; refresh only reads files.
- [Data loss if the Docker volume is removed (`docker compose down -v`)] → README warns; `job.json` files from before the switch remain as a fallback record; media stays on disk regardless.
- [Default credentials] → local-only binding on `127.0.0.1`; README says to change `POSTGRES_PASSWORD` before exposing anything.

## Migration Plan

1. Install new deps (`pip install -r fast_api/requirements-web.txt`), add DB keys to `.env` (copy from `.env.example`).
2. `.\run.ps1` starts the DB, applies migrations, imports all `job.json` files and CLI runs, then serves.
3. Verify history matches the previous list.
Rollback: check out the previous backend code; it still reads the untouched `job.json` files (jobs created after the switch exist only in the database and won't appear). The Docker volume can be kept or removed with `docker compose down -v`.

## Open Questions

- Whether to add a backup command (`pg_dump` via `docker compose exec`) — can be documented later without changing specs or tasks.
