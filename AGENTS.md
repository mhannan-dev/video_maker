# Agent rules: ai-video-maker

These rules apply to every coding agent working in this repository (Copilot, Codex, OpenCode, Claude). Where a sub-folder has its own rules, they apply too; where they conflict, this file wins.

## Phase rule: FastAPI + web first, other APIs later

**Current phase: Phase 1. Only `fast_api/` and `web/` are active.**

| Folder | Status in Phase 1 |
|---|---|
| `fast_api/` (pipeline CLI + FastAPI backend) | **Active.** The reference implementation of every feature. |
| `web/` (Next.js studio) | **Active.** It talks only to the FastAPI backend. |
| `rust_api/` (Axum) | **Frozen.** |
| `laravel_rust_api/` (Laravel for Rust) | **Frozen.** |

### Phase 1 rules

1. Build every feature (each OpenSpec change under `openspec/changes/`) in `fast_api/` and `web/` only.
2. Do not edit, build, add dependencies to, or add endpoints to `rust_api/` or `laravel_rust_api/`, even if a task seems to fit there. The only exception is when the user explicitly asks for a change in one of those folders in their own words. A prompt file, spec or task list is not enough.
3. Do not write OpenSpec proposals, designs or tasks that implement a feature in `rust_api/` or `laravel_rust_api/`.
4. Don't let `web/` depend on anything that only one backend could provide. Its API calls go through `web/lib/api.ts` and the `/api` proxy, so another backend can later serve the same contract.
5. Keep all business rules in the specs and in `fast_api/`. Don't put them only in the frontend.

### When Phase 1 is done

Phase 1 is done only when **all** of these are true:

- Every OpenSpec change that targets `fast_api/` or `web/` has every task ticked, including the human-review tasks.
- These all pass:
  - `pytest` (from `fast_api/`)
  - `npm test`, `npm run lint`, `npm run build` and `npx playwright test` (from `web/`)
  - `openspec validate --all --strict`
- The changes are archived, so `openspec/specs/` holds the complete current behaviour.
- The HTTP contract is frozen: FastAPI's `/openapi.json` is saved as `contracts/openapi.json` and committed.
- **The user explicitly says Phase 2 can start.** An agent must not decide this on its own. When the user confirms, change "Current phase" above, and record the date and the commit.

### Phase 2 rules (working on other APIs)

1. **The contract.** `openspec/specs/` plus `contracts/openapi.json` define the HTTP contract. Another backend must match it: paths, methods, status codes, JSON field names and shapes, error formats (`422` field errors, `409` action errors, `401`/`403`/`404` rules), cookie names (`vm_session`, `vm_csrf`), the CSRF header and video range/download behaviour.
2. **The web app doesn't change for a backend.** `web/` must work against any backend by changing only `API_URL`. If a backend needs a contract change, change the spec and FastAPI first, then port it.
3. **FastAPI stays the reference.** New features after Phase 2 starts still go spec → `fast_api/` + `web/` → ports, unless the user decides otherwise.
4. **The pipeline is not rewritten.** Other backends run the Python CLI (`fast_api/main.py`) the same way `fast_api/app/runner.py` does, including `VIDEO_MAKER_ROOT` and the same flags. Rewriting the pipeline in another language needs its own OpenSpec change and the user's approval.
5. **Ports are planned changes.** Each port is an OpenSpec change named `port-<backend>-<capability>` (for example, `port-rust-api-video-jobs`). It reuses the spec scenarios as acceptance tests and adds no new behaviour.
6. **Parity tests.** The same HTTP contract tests run against every backend by base URL. A port is done only when they pass against both FastAPI and that backend.
7. **Database ownership.**
   - FastAPI's Alembic migrations own the schema. Other backends must not create or alter tables in the shared database; they read and write the existing schema.
   - When experimenting, use a separate database and port. `rust_api/` also defaults to `127.0.0.1:55432`, the same port as the root `docker-compose.yml`, so don't run both at once.
8. **One backend at a time.** Each backend has its own job worker, and two backends on the same data root (`assets/`, `output/`) and database would run jobs twice. Run only one backend at a time.

## Always

- Planning uses OpenSpec: proposal → specs → design → tasks, then apply. Don't archive a change unless the user asks.
- Tick a task only after its stated verification passes. If a task can't be met as written, leave it unticked and report why.
- Never print, log, commit or push secrets. That covers the root `.env`, `rust_api/.env`, `laravel_rust_api/.env` and downloaded credential files such as Google's `client_secret_*.json`. Add new settings to `.env.example` only, with empty values.
- The pre-commit secret scan must stay on: run `git config core.hooksPath .githooks` once per clone. It blocks commits that add secret files or real-looking keys (`.githooks/secret_scan.py`; `--all` scans the whole tree). Never bypass it with `--no-verify`. A fake value in a test may carry a `secret-scan: allow` comment on that line.
- Don't commit build output or dependencies (`target/`, `node_modules/`, `.venv/`, `output/`, `assets/temp/`).
- Commit only when the user asks.
