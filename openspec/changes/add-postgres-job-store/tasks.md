# Tasks

## 1. Docker database and configuration

- [x] 1.1 Add `docker-compose.yml` at the repo root (`db` service: `postgres:17-alpine`, env from root `.env` with defaults, `127.0.0.1:${DB_PORT:-55432}:5432`, named volume `pgdata`, `pg_isready` healthcheck, `restart: unless-stopped`); verify `docker compose config` succeeds and `docker compose up -d db` reports healthy
- [x] 1.2 Add `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DB_PORT`, `DATABASE_URL` (commented) to `.env.example`, and keep `test_env_example_matches_all_settings_fields` passing by excluding the database keys from the pipeline `Settings` comparison; verify `cd fast_api; pytest tests/test_config.py` passes
- [x] 1.3 Add `sqlalchemy`, `psycopg[binary]`, `alembic` to `fast_api/requirements-web.txt` and install into `.venv`; verify `python -c "import sqlalchemy, psycopg, alembic"` succeeds

## 2. Models, engine and migrations

- [x] 2.1 Implement `fast_api/app/db.py`: URL resolution (`DATABASE_URL` or parts), password registered for redaction, `make_engine()`, `wait_for_database(engine, timeout=30)` raising the spec'd message, `Base` with `jobs` and `job_sources` models using portable JSON/JSONB types; tests on SQLite for model round-trip and on URL building/password hiding; verify tests pass
- [x] 2.2 Set up Alembic in `fast_api/app/migrations/` with an initial revision creating both tables and indexes, and a programmatic `upgrade_to_head(engine)` that refuses an unknown (newer) revision; tests: upgrade on empty SQLite creates tables, second upgrade is a no-op, unknown revision raises; verify tests pass

## 3. Database-backed JobStore (`video-jobs`)

- [x] 3.1 Rewrite `JobStore` in `fast_api/app/jobs.py` on the engine with the same interface (`create/get/save/list/recover/workspace/lock/root`), upsert on `save`, newest-first `list`, scrubbing before writes; add a shared SQLite test fixture and update existing `tests/api/*` to pass an engine and assert DB rows instead of `job.json`; verify `cd fast_api; pytest tests/api` passes
- [x] 3.2 Implement CLI-run handling: unknown workspaces upserted as `source='cli'` on `list()`/`get()`, refreshed from disk until resumed; tests for listing, refresh after the CLI finishes, and resume turning it into a managed job; verify tests pass
- [x] 3.3 Implement idempotent `job.json` import (startup + `python -m app.db import-files`), never overwriting existing rows and never touching files; tests for first import, repeat import, newer DB state kept, malformed/foreign-ID files skipped; verify tests pass
- [x] 3.4 Store clip sources: runner writes `job_sources` from `sources.json` on completion; CLI-run refresh does the same when `broll` is done; sources endpoint reads DB first, file fallback second; tests for both paths and for the deleted-file scenario; verify tests pass

## 4. App wiring and health (`web-api`, `job-database`)

- [x] 4.1 Wire `create_app(project_root, runner_cmd, engine=None)`: lifespan = wait → migrate → import → recover → start worker; on DB failure raise with the `docker compose up -d db` hint and no password; tests for startup order and the unreachable-DB message; verify tests pass
- [x] 4.2 Extend `/api/health` with database status (200 ok / 503 degraded) using a short-timeout `SELECT 1`; tests with a working engine and a disposed/broken engine, asserting no password in the body; verify tests pass

## 5. Launcher and docs

- [ ] 5.1 Update `run.ps1` web mode: `docker info` check with "Start Docker Desktop" message, `docker compose up -d db`, wait for healthy (≤60 s), then start servers; CLI mode untouched; verify `.\run.ps1` with Docker running starts the DB and studio, and `.\run.ps1 cli --help` works with Docker stopped
- [x] 5.2 Update README: Docker Desktop prerequisite for the studio, `.env` database keys, `docker compose up -d db` / `down` / `down -v` warning, import behaviour, port 55432, rollback note; verify the documented compose commands run as written

## 6. Integration verification

- [x] 6.1 Add `tests/api/test_postgres_integration.py` (`-m integration`, skipped unless the Compose DB is reachable): migrate empty DB, full job lifecycle with the fake runner, app restart → interrupted, `docker compose restart db` → data kept, `alembic check` shows no drift; verify `pytest -m integration tests/api/test_postgres_integration.py` passes with the DB running
- [ ] 6.2 Against the real repo data: start `.\run.ps1`, confirm all existing runs (UI and CLI) appear with the same statuses as before the switch and `job.json` files are unchanged (compare hashes before/after); record the counts
- [x] 6.3 Run full `pytest`, `npm test`, `npm run build` and `openspec validate add-postgres-job-store --strict`; verify all pass

## Workflow follow-up

- Archive in order: `build-faceless-video-pipeline` → `add-web-ui` → `add-postgres-job-store` (this change MODIFIES `video-jobs`, which only exists after `add-web-ui` is archived).
