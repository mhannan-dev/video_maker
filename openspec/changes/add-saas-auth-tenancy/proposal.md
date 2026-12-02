# Proposal

## Why

The web studio currently exposes every job, log, clip source and finished video to anyone who can reach the API, and all jobs belong to a single implicit local user. A hosted product needs accounts, a durable workspace boundary, and server-side authorization before media or provider spend can be exposed to multiple users.

## What Changes

- Add email/password accounts with Argon2id password hashing, normalized unique emails, and server-side sessions stored in PostgreSQL.
- Add `users`, `workspaces`, `workspace_members`, `sessions`, and login-throttle records. Every account gets one personal workspace; membership rows make later team workspaces possible without changing the ownership boundary.
- Add authenticated `/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, and `/api/auth/me` routes. Session cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` outside explicit local development; state-changing requests require a session-bound CSRF token.
- **BREAKING**: all job, source, media, options, status, cancel, resume and future clip-review routes require an authenticated workspace member. Unauthenticated requests return `401`; resources outside the member's workspace return `404`.
- Add `jobs.workspace_id` with a foreign key and workspace-scoped indexes. Job creation and all reads/actions use the session's active workspace; no client-supplied owner or workspace ID is trusted for authorization.
- Keep one personal workspace per account. An account is the only member and owner of that workspace in this change; invitations and roles are deferred.
- Treat existing and CLI-created jobs explicitly: they remain in the database/files with `workspace_id = NULL` and are not automatically assigned to anyone. Tenant APIs exclude them. An operator-only admin command can list and explicitly assign unowned jobs to a workspace.
- Keep the Python CLI fully usable without accounts, the web API or PostgreSQL. Local web development now requires registering or seeding a dev account; there is no auth bypass flag.
- Add login, registration and logout screens; gate the studio on `/api/auth/me`; show the signed-in account and workspace. Update client error handling so `401` redirects to sign-in instead of being reported as a backend outage.
- Add tenant-isolation tests: one workspace cannot read, list, cancel, resume, inspect logs/sources or download media from another, including by guessing valid job IDs.
- Harden auth-adjacent secret handling: passwords, session tokens, CSRF tokens and cookies are never logged or returned in API bodies beyond the intended CSRF token.

Assumptions (recommended defaults; confirm before apply if wrong):

- Identity is platform-owned email/password, not an external identity provider. Email verification, password reset, MFA and SSO are out of scope for this change.
- The initial product is single-user personal workspaces. Team invitations, multiple active workspaces and role administration are deferred.
- Provider API keys remain platform-owned in the server `.env`; per-user provider keys are deferred.
- Authentication, the web UI and the API share one origin through the existing Next.js `/api` proxy. CORS is not part of this change.
- Production is served over HTTPS; local development may explicitly allow a non-secure cookie.
- Existing local jobs are not arbitrarily assigned to the first account. Local operators may claim them explicitly after reviewing the job list.
- This change does not implement private object storage, a durable worker queue, quotas, billing or production operations. Those remain separate follow-up changes; this change alone does not make the product SaaS-ready.

## Capabilities

### New Capabilities

- `user-auth`: Account registration, password storage, session lifecycle, CSRF protection, login throttling, auth endpoints, and the browser sign-in/logout experience.
- `workspace-tenancy`: Personal workspace creation, membership, job ownership, workspace-scoped job/media authorization, legacy unowned jobs, and the operator assignment path.

### Modified Capabilities

- None under `openspec/specs/` because that directory is currently empty. The in-flight `web-api` and `video-jobs` changes predate authentication and must be reconciled with this boundary before either is archived.

## Impact

- Database: new auth/tenancy tables and indexes; `jobs.workspace_id` nullable foreign key, then tenant-scoped queries. Existing job and source rows are preserved without backfill.
- Backend: new auth models, migration, password/session/CSRF helpers, auth routes, FastAPI dependencies; `JobStore` and every job route become workspace-scoped; startup recovery and CLI import remain global operations.
- Frontend: new `/login` and `/register` routes, auth context or hook, logout control, API `401` handling, and removal of anonymous/local-only UI assumptions.
- Tests: password/session/CSRF unit tests, auth API tests, cross-tenant access tests for every job/media route, migration tests for unowned legacy jobs, and frontend auth-flow tests.
- Dependencies: `argon2-cffi` for password hashing and `email-validator` (with Pydantic `EmailStr`) for email validation. No new services.
- Documentation: setup now includes account creation, session/cookie settings, migration behaviour for existing jobs, and the explicit unowned-job assignment command.
- Compatibility: CLI and offline pipeline tests remain unchanged. Local web usage requires an account. Existing web jobs disappear from tenant views until explicitly assigned; media files are not deleted.
- Change ordering: depends on `add-postgres-job-store`. `add-clip-review`, when implemented, must use the same workspace authorization boundary for review, swap and approval routes.
