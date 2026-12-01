Implement the OpenSpec change `add-postgres-job-store` in this repository. It moves the web backend's job records from `job.json` files to PostgreSQL. Postgres runs in Docker (database only). The plan is written and reviewed. Build exactly what it describes.

## Read these first (source of truth)

1. `openspec/changes/add-postgres-job-store/proposal.md`: scope, assumptions, out of scope
2. `openspec/changes/add-postgres-job-store/specs/*/spec.md`: `job-database` (new), `video-jobs` (modified), `web-api` (health). Every `#### Scenario` is an acceptance test.
3. `openspec/changes/add-postgres-job-store/design.md`: compose file, SQLAlchemy/Alembic, schema, `JobStore` contract, import, startup order, health, launcher, testing
4. `openspec/changes/add-postgres-job-store/tasks.md`: the ordered checklist you will execute
5. Existing code you build on: `fast_api/app/jobs.py` (current file-based `JobStore`), `fast_api/app/runner.py`, `fast_api/app/main.py`, `fast_api/pipeline/config.py` (`register_secrets`, `redact`), `fast_api/pipeline/paths.py`, `fast_api/tests/api/`, `run.ps1`, `.env.example`, `README.md`

For background only: `openspec/changes/add-web-ui/` describes how the job system works today. Do not archive any change.

## Project layout and environment

- **Layout:**
  - All Python code is in `fast_api/`: `pipeline/`, the FastAPI app `app/` (run with `uvicorn app.main:app` from `fast_api/`), `tests/` and `main.py`.
  - The frontend is in `web/`.
  - `rust_api/` stays empty.
  - Run data stays at the repo root: `.env`, `assets/`, `output/`.
- **OS:** Windows 11, PowerShell. Python venv: `.venv\Scripts\python.exe` at the repo root. Node 24 and npm 11 are installed.
- **Tests:** run pytest from `fast_api/`: `cd fast_api; ..\.venv\Scripts\python.exe -m pytest`. The suite is green now (123 passed). Keep it green.
- **Launcher:** `run.ps1` at the repo root is the only launcher. `.\run.ps1` starts the web studio, `.\run.ps1 cli <args>` runs the CLI. There is no `run-web.ps1`.
- **Docker:** Docker 29 and Compose v5 are installed. Docker Desktop may not be running. If `docker info` fails, ask the user to start it. Don't try to start or install it yourself.
- **Ports:** Postgres uses host port `55432` (not 5432; Laragon may use 5432). Old dev servers may still hold ports 8000 and 3000. Don't kill processes; ask the user.
- **Secrets:** `.env` holds real API keys. Never print, log or commit them. Add database keys only to `.env.example`. Add them to `.env` only if the user asks, and never overwrite existing lines.

## How to work

- Work through `tasks.md` in order, group by group.
- Tick a task (`- [ ]` → `- [x]`) only after its stated verification passes. Write tests in the same group as the code.
- After each group, run the full `pytest` from `fast_api/`. Fix failures before moving on.
- Tasks 1.1, 5.1, 6.1 and 6.2 need Docker running. If it isn't, finish everything else, leave those tasks unticked, and say why.

## Key constraints

- **Keep the `JobStore` interface.** `create`, `get`, `save`, `list`, `recover`, `workspace`, `lock` and `root` keep the same signatures and keep returning `Job` dataclass copies. `runner.py` and the API routes should need only small changes. Drop the in-memory dict: the database is the only source of truth.
- **Portable models.** Use `JSON().with_variant(JSONB, "postgresql")` and timezone-aware `DateTime`, so the same models run on SQLite in unit tests and on Postgres for real. Put the dialect-specific upsert in one helper.
- **Offline unit tests.** The default `pytest` must not need Docker or network. Use an in-memory SQLite engine (`StaticPool`) through a shared fixture, passed as `create_app(..., engine=...)`. Postgres tests go in `tests/api/test_postgres_integration.py`, marked `@pytest.mark.integration`, and skip when the DB is unreachable.
- **Migrations.** Use Alembic in `fast_api/app/migrations/`, applied programmatically at startup. Refuse to start on an unknown (newer) revision.
- **Startup order:** wait for the DB (≤30 s), migrate, import `job.json` files, `recover()`, then start the worker. If the DB is unreachable, fail with a message that includes `docker compose up -d db` and no password.
- **Import.** Import is idempotent and never overwrites existing rows. Never modify or delete `job.json` files. Also expose it as `python -m app.db import-files`.
- **CLI runs.** The CLI (`fast_api/main.py`, `pipeline/`) must not need or touch the database. The backend inserts or refreshes `source='cli'` rows when it lists or gets runs.
- **Media stays on disk.** Clips, audio, `job.log` and videos stay in `assets/` and `output/`. Only job records and clip sources go in the database.
- **Secrets.** The DB password goes through `register_secrets()`. Render URLs with `hide_password=True`. Never put a password or API key in API responses, logs or errors, and add a test for it.
- **Keep validations.** Keep the job-ID regex and the "direct child of `assets/temp/`" path check on every `{id}` route.
- **`.env.example`.** The DB keys are not pipeline `Settings` fields. Update `test_env_example_matches_all_settings_fields` so it ignores them, without weakening the check for pipeline settings.
- **Launcher.** In `run.ps1`, only the web mode gets the Docker steps: check `docker info`, run `docker compose up -d db`, and wait for healthy (≤60 s). CLI mode must keep working with Docker stopped.
- **Dependencies.** Add only `sqlalchemy`, `psycopg[binary]` and `alembic`, in `fast_api/requirements-web.txt`. Explain any other dependency in your report.
- **OpenSpec files.** Don't edit anything under `openspec/` except the checkboxes in `openspec/changes/add-postgres-job-store/tasks.md`.

## When the plan is wrong or unclear

If a scenario can't be met as written, or the design conflicts with a spec or with the existing code, don't silently change behaviour. Implement the closest faithful version, leave the task unticked, and report the conflict with a suggested change.

## Final report

- Ticked and unticked tasks, with the reason for each unticked one
- The last lines of `pytest`, `pytest -m integration tests/api/test_postgres_integration.py` (if Docker was available), `npm test`, `npm run build` and `openspec validate add-postgres-job-store --strict`
- For task 6.2: the job counts before and after the switch, and confirmation that the `job.json` hashes are unchanged
- Any conflicts with the spec or design, and any added dependencies
- Exact next steps for the user: start Docker Desktop, copy the DB keys from `.env.example` into `.env`, `pip install -r fast_api/requirements-web.txt`, `.\run.ps1`
