Implement the OpenSpec change `add-saas-auth-tenancy` in this repository. It adds email/password accounts, server-side sessions, CSRF protection, sign-in throttling, and a personal workspace for every account. Every job, log, source and video route becomes scoped to the signed-in user's workspace. The plan has been written and reviewed. Build exactly what it describes.

## Read these first (source of truth)

1. `openspec/changes/add-saas-auth-tenancy/proposal.md`: scope, assumptions, what is out of scope
2. `openspec/changes/add-saas-auth-tenancy/specs/user-auth/spec.md` and `specs/workspace-tenancy/spec.md`: every `#### Scenario` is an acceptance test
3. `openspec/changes/add-saas-auth-tenancy/design.md`: decisions 1–10 (session/cookie policy, CSRF, throttling, scoped store API, legacy jobs, data model, config)
4. `openspec/changes/add-saas-auth-tenancy/tasks.md`: the ordered checklist you will execute
5. Existing code you build on:
   - Backend: `fast_api/app/main.py` (`create_app`, lifespan, `job_or_404`, every route), `fast_api/app/jobs.py` (`JobStore`: `create`, `get`, `list`, `sources`, `workspace`, `import_files`, `recover`), `fast_api/app/runner.py` (worker, `queue_position`), `fast_api/app/db.py` (`make_engine`, `session_scope`, `upgrade_to_head`, `main`), `fast_api/app/migrations/versions/0001_create_job_tables.py`, `fast_api/app/schemas.py`
   - Backend tests: `fast_api/tests/api/conftest.py` (SQLite `database_engine` fixture), `fast_api/tests/api/test_api.py`, `test_jobs.py`, `test_db.py`, `test_postgres_integration.py`
   - Frontend: `web/lib/api.ts` (`api()`, `ApiUnreachable`, `FieldErrors`, `ActionError`, `videoUrl`), `web/components/shell.tsx`, `web/components/studio.tsx`, `web/app/**`, `web/tests/*`, `web/e2e/studio.spec.ts`, `web/playwright.config.ts`
   - `.env.example`, `README.md`, `run.ps1`

Do not archive any change.

## Project layout and environment

- **Layout:**
  - All Python code is in `fast_api/`. FastAPI runs from `fast_api/` with `uvicorn app.main:app`.
  - The Next.js app is in `web/` and proxies `/api` to the backend, so the browser sees a single origin.
  - Run data is at the repo root: `.env`, `assets/temp/` and `output/`.
- **OS:** Windows 11, PowerShell. Python venv: `.venv\Scripts\python.exe` at the repo root.
- **Backend tests:** `cd fast_api; ..\.venv\Scripts\python.exe -m pytest`. Keep the suite green. The default test settings exclude some real-service tests; don't change that.
- **Frontend checks:** in `web/`, run `npm test`, `npm run lint`, `npm run build` and `npx playwright test`.
- **Database:** PostgreSQL runs through `docker compose up -d db` on port 55432. Tests use in-memory SQLite through the same Alembic path. Every model and migration must work on both.
- **Launcher:** `.\run.ps1` starts the DB and the studio, `.\run.ps1 -fake` runs the offline demo, and `.\run.ps1 cli <args>` runs the CLI.
- **Secrets:** `.env` holds real API keys and DB credentials. Never print, log or commit them. Add new settings to `.env.example` only, and never edit `.env` unless the user asks.

## How to work

- Work through `tasks.md` group by group, in order. Tick a task (`- [ ]` → `- [x]`) only after its stated verification passes. Write tests in the same group as the code.
- After each group, run the full backend `pytest`. After group 7, run every frontend check. Fix failures before moving on.
- New dependencies: `argon2-cffi` and `email-validator` only, both in `fast_api/requirements-web.txt`. Add nothing else on either side; there is no auth library, no Redis and no NextAuth.

## Key constraints

- **Scoped store API, with explicit names.** Add `create(..., workspace_id)`, `list_for_workspace`, `get_for_workspace`, `workspace_for` and `sources_for_workspace`. Rename the unscoped methods used by the runner, recovery and import to `get_internal` / `workspace_internal` (or similar clearly internal names). Route code in `main.py` must never call an unscoped method. Add a test that checks this, for example by inspecting route source or patching the internal methods to raise during API tests.
- **404, never 403, across tenants.** A job owned by another workspace must look exactly like a missing job, on every route: detail, log, queue position, sources, cancel, resume, video, video with a `Range` header, and `?download=1`. Run the scoped lookup **before** any state change, path resolution or byte streaming. A cross-tenant request returns no bytes and changes nothing.
- **Sessions.**
  - Generate a 32-byte random token and store only its SHA-256 hash.
  - Cookie `vm_session`: `HttpOnly`, `SameSite=Lax`, `Path=/`, no `Domain`, `Secure` by default.
  - Absolute TTL of 7 days, no sliding expiry. Throttle `last_seen_at` writes to at most once every 5 minutes per session.
  - Login rotates the token. Logout revokes the session and clears both cookies.
- **CSRF.**
  - Authenticated `POST`/`PUT`/`PATCH`/`DELETE` requests need `X-CSRF-Token` to equal the non-`HttpOnly` `vm_csrf` cookie **and** to hash-match the session's CSRF hash. Compare in constant time (`hmac.compare_digest`).
  - Register and login have no session yet, so they check `Origin` against `WEB_ORIGINS` instead. Reject a missing or mismatched Origin with `403`.
  - `GET /api/auth/me` must **not** require a CSRF token, because it returns the token.
- **Insecure-cookie guard.** `AUTH_ALLOW_INSECURE_COOKIE=1` is for local HTTP only. Refuse it at startup when `WEB_HOST` (already read in `main.py`) is not a loopback address. `run.ps1` web and fake modes must set the flag so local use keeps working. Add the flag to `.env.example` with a comment.
- **Throttling.** Keep it in the `login_attempts` table, keyed by SHA-256 of the normalized email and of the client address. Allow 5 failures per email+address and 20 per address within 15 minutes, then return `429`. A successful login clears that email+address key. Take the address from `request.client.host`, and never trust `X-Forwarded-For` unless explicitly configured.
- **Generic login failure.** An unknown email and a wrong password return the same `401` body. Still run an Argon2 verify against a dummy hash for unknown emails so response timing doesn't reveal which emails exist.
- **Passwords.** Accept 12–128 characters, no truncation, Argon2id via `argon2-cffi` `PasswordHasher`. Never log or return a password, a password hash, a session token, or the CSRF hash. Return the CSRF token only from login, register and `/api/auth/me`.
- **Provisioning is one transaction.** Create the user, the personal workspace and the owner membership together. A duplicate email (compared case-insensitively on the normalized email) or any failure leaves no row behind.
- **Migration `0002_add_auth_tenancy`.**
  - Purely additive: new tables, a nullable `jobs.workspace_id` FK with `ON DELETE RESTRICT`, and indexes on `(workspace_id, created_at)` and `(workspace_id, status)`.
  - No backfill and no default.
  - Use UUID strings for IDs so the same code works on SQLite and Postgres.
  - Use `batch_alter_table` where SQLite needs it.
  - Downgrade must run.
- **Legacy and CLI jobs stay unowned.**
  - `import_files`, `recover` and CLI discovery remain global. Jobs they create keep `workspace_id = NULL` and never appear in tenant listings.
  - Tenant `list_for_workspace` must not scan CLI workspaces on disk.
  - Add the operator command as a subcommand of `python -m app.db`, for example `unowned list` and `unowned assign --job <id> --workspace <id>`. It needs explicit IDs and never assigns anything automatically.
- **Public vs protected routes.** Public: `/api/health`, `/api/auth/register`, `/api/auth/login`. Everything else returns `401` without a valid session, including `/api/options`, `/api/status`, all `/api/jobs*` routes and `/api/auth/me`. There is no bypass flag, and tests get no bypass either: use authenticated fixture clients (task 4.3).
- **Frontend.**
  - Add an auth hook or context that loads `/api/auth/me`, plus `/login` and `/register` pages.
  - Render no job data before auth resolves.
  - `api()` sends `X-CSRF-Token` on unsafe methods and throws a new `Unauthenticated` error on `401`. That error redirects to `/login?next=<relative path>`. Accept only relative `next` values starting with a single `/`, so a value like `//evil.com` can't send users elsewhere.
  - Keep `FieldErrors` (422), `ActionError` (409) and `ApiUnreachable` (network only) distinct.
  - The shell shows the account email, the workspace name and a sign-out control. Replace the hard-coded "My workspace / Personal studio / LOCAL" chip with real data.
  - Videos load through `<video src>` and download links, so they rely on the session cookie being sent automatically. Make sure they still work.
- **Playwright.** The e2e run registers a fresh demo account (unique email per run) before exercising jobs. It runs against the fake pipeline, so it calls no real APIs.
- **OpenSpec files.**
  - Edit only the checkboxes in `openspec/changes/add-saas-auth-tenancy/tasks.md`.
  - Task 6.4 also allows the minimum dependency notes in `add-clip-review`, `add-web-ui` (`web-api`/`video-jobs` specs) and `add-postgres-job-store`. Change no other requirement text there; report what you'd change instead.

## Coordination with other changes

- `add-temp-retention` may be implemented at the same time, and it adds a thread to the lifespan in `fast_api/app/main.py`. Read `main.py` from disk before each edit and keep both hooks.
- `add-clip-review` is not implemented. Don't build any review routes. Make sure the auth dependency is easy to reuse on future `/api/jobs/{id}/...` routes, for example with a router-level dependency or a single `scoped_job` dependency.

## When the plan is wrong or unclear

If a scenario can't be met as written, or the design conflicts with the existing code, don't silently change behaviour. Implement the closest faithful version, leave the task unticked, and report the conflict with a suggested change.

## Final report

- Ticked and unticked tasks, with the reason for each unticked one
- The last lines of the full `pytest` run, `npm test`, `npm run lint`, `npm run build`, `npx playwright test`, and `openspec validate --all --strict`
- The route-by-route list showing what each route returns with no session, with another workspace's session, and with the owner's session
- The task 8.4 review checklist: unscoped store calls in routes, client-supplied owner IDs, secret or log leakage, and routes missing tenant tests
- Any conflicts with the spec or design
- What the user should do next:
  - add `WEB_ORIGINS` (and, for local HTTP only, `AUTH_ALLOW_INSECURE_COOKIE=1`) to `.env`
  - start the app with `.\run.ps1`
  - register the first account
  - optionally run `python -m app.db unowned list` / `assign` to claim existing jobs
