# Design

## Context

See `proposal.md` for motivation and `specs/user-auth/spec.md` plus `specs/workspace-tenancy/spec.md` for behavior contracts.

The current backend is a single FastAPI process with a PostgreSQL-backed `JobStore`, one in-memory worker, local-disk media, and a Next.js client proxying `/api` to the backend. Job IDs are globally unique, but every route currently treats them as globally readable. `JobStore.list()` scans all CLI workspaces and returns every database row. The database has one migration (`0001_create_job_tables`) and tests use SQLite in-memory through the same Alembic path.

This change sits on top of `add-postgres-job-store`; the jobs table and source records already exist in the working tree but the change is not archived. The auth boundary must be introduced before private media or paid provider usage is exposed.

## Goals / Non-Goals

**Goals:**

- Add a revocable, server-side browser session that works across multiple API instances.
- Make workspace membership the only source of authorization for jobs and their subresources.
- Preserve every existing job and source row while leaving legacy/CLI jobs unowned.
- Keep the CLI and offline pipeline workflow independent of accounts and PostgreSQL.
- Make cross-tenant denial the default for current and future job subresources.
- Keep local development possible without an auth bypass or a new infrastructure service.

**Non-Goals:**

- Teams, invitations, multiple active workspaces, roles beyond owner, SSO, MFA, email verification, or password reset.
- Private object storage, durable workers, quotas, billing, or production observability.
- Reworking the in-memory worker or local media layout.
- Per-user provider keys or provider-account linking.
- Protecting the CLI itself; it remains a local operator tool.

## Decisions

### 1. Local email/password identity, not an external IdP

Use platform-owned accounts with normalized email and password. Passwords are hashed with Argon2id through `argon2-cffi`; a maximum length of 128 characters prevents hashing denial-of-service, and there is no silent truncation. Email validation uses Pydantic `EmailStr` backed by `email-validator`.

Why: the product has no identity vendor, billing, or email-delivery integration yet. A local account table keeps the first milestone self-contained and testable offline. A managed IdP would reduce auth code but add an external dependency, deployment configuration, and vendor data-handling decisions before they are needed.

Considered alternatives: magic links (needs reliable email delivery), managed IdP (vendor decision not approved), passkeys (additional browser/account-recovery complexity). These can replace the login surface later without changing the workspace ownership boundary.

### 2. Workspace ownership from the start

Model `users`, `workspaces`, and `workspace_members` even though every account initially has one personal workspace. `workspace_members` has a composite key `(workspace_id, user_id)` and a role; this change creates only `owner` rows. Jobs belong to `workspaces`, never directly to a user.

Why: a user-to-job foreign key would make later team workspaces a data migration and would blur the tenant boundary. A workspace ID is the stable isolation key for jobs, logs, media, and future review routes. The extra join is small and indexed.

The session stores the active workspace ID. Requests do not accept an active-workspace header or body field in this change. When team switching is added, it must validate membership before changing the session's active workspace.

### 3. Opaque database sessions, not JWTs

Generate a 32-byte URL-safe session token, send it in an `HttpOnly` cookie, and store only its SHA-256 hash in a `sessions` row. Sessions carry the user, active workspace, CSRF-token hash, creation time, expiry, revocation time, and last-seen time. Login rotates the token; logout and expiry revoke access.

Why: opaque sessions are revocable immediately, need no signing-key rotation, and fit the existing PostgreSQL deployment. JWTs would make logout and incident revocation harder without adding a denylist.

Cookie policy:

- Name `vm_session`; `HttpOnly`; `SameSite=Lax`; `Path=/`; no `Domain`.
- `Secure` is on by default. Local HTTP development must set an explicit insecure-cookie flag; startup refuses that flag when the bind address is non-loopback, so production cannot accidentally ship insecure cookies.
- Absolute expiry is 7 days. `last_seen_at` is updated at most once every 5 minutes per session (to avoid a write on every request), for diagnostics only, not as a sliding lifetime.
- The raw cookie value is never stored or logged.

### 4. Session-bound CSRF plus origin checks

For authenticated unsafe requests (`POST`, `PUT`, `PATCH`, `DELETE`), require `X-CSRF-Token` to equal a non-`HttpOnly` `vm_csrf` cookie and its hash to match the session's stored CSRF hash. Registration and login have no session yet, so they rely on `SameSite=Lax` plus an `Origin` check against configured web origins. Unsafe requests with a missing or mismatched origin are rejected with `403`.

Why: `SameSite=Lax` alone is a useful baseline but not a complete CSRF defense for a cookie-authenticated JSON API. The double-submit value is not an authentication credential, and binding it to the session prevents a token planted in a different session from working. The origin check also protects pre-session endpoints.

`GET`/`HEAD` remain safe. Any future state-changing `GET` would be a bug and must not be added.

### 5. Database-backed login throttling

Record failed sign-ins in a small `login_attempts` table keyed by hashed normalized email and hashed client address, with an attempt timestamp. Enforce a sliding window (5 failures per email+address and 20 failures per address in 15 minutes), return `429` when exceeded, and delete that key's failure rows after a successful sign-in. Old rows are pruned opportunistically. The client address comes from the ASGI connection by default; proxy headers are trusted only through explicit configuration.

Why: an in-process counter would not work with multiple API instances and would reset on restart. Redis would add infrastructure for one small feature. Hashing identifiers avoids storing raw emails/IPs in the throttle table.

### 6. One authorization dependency and scoped store methods

Resolve the session once in a FastAPI dependency and expose a `WorkspaceContext` containing the user, workspace, role, and session. Every protected route declares that dependency. The store gains explicit scoped operations:

- `create(..., workspace_id)`
- `list_for_workspace(workspace_id)`
- `get_for_workspace(job_id, workspace_id)`
- `workspace_for(job_id, workspace_id)`
- `sources_for_workspace(job_id, workspace_id)`

Internal runner/recovery operations keep explicitly named unscoped methods such as `get_internal(job_id)` and `workspace_internal(job_id)`; API code must not call them. Cross-workspace and nonexistent IDs both return `404`, and no state-changing action runs before the scoped lookup succeeds.

Why: overloading the existing `get(job_id)` with an optional workspace argument makes it easy to forget the scope. Explicit names make omissions visible in review and let tests assert that the API layer only uses scoped methods.

The runner remains a global process that executes jobs for all tenants. It does not need tenant authorization because it only operates on jobs already persisted and queued; authorization controls who can enqueue, inspect, cancel, or resume them.

### 7. Legacy jobs are unowned, not guessed

`jobs.workspace_id` is nullable. Existing rows and imported `job.json`/CLI-discovered jobs remain `NULL`, are retained, and are excluded from tenant queries. Startup import and recovery remain global. A new operator command lists unowned jobs and assigns explicitly named job IDs to an explicitly named workspace; it does not backfill by source, timestamp, or "first user".

Why: assigning historical local jobs to the first account would be a data-ownership guess. A nullable owner is honest, reversible, and preserves data. The CLI remains independent because it never reads the auth tables.

### 8. Frontend guards on the API boundary

Add `/login` and `/register` pages and an auth hook that loads `/api/auth/me`. The studio shell shows the account email, workspace name, and sign-out. Protected pages render a sign-in redirect or loading state while auth resolves. The API client gains an explicit `Unauthenticated` error for `401` and redirects to `/login` with a safe relative return path. It keeps `422` field errors and `409` action errors distinct; only genuine network failures remain `ApiUnreachable`.

Why: a Next.js middleware cookie-presence check cannot validate an opaque server session and would create a misleading guard. The backend remains the authority; the client handles the `401` without exposing protected content.

### 9. Data model and migration

New tables (portable IDs as UUID strings for SQLite/PostgreSQL compatibility):

- `users`: `id`, normalized `email` unique, `password_hash`, `created_at`, `updated_at`.
- `workspaces`: `id`, `name`, `created_at`.
- `workspace_members`: `workspace_id`, `user_id`, `role` (`owner` in this change), `created_at`; primary key on `(workspace_id, user_id)`; index on `user_id`.
- `sessions`: `id`, `user_id`, `workspace_id`, unique `token_hash`, `csrf_token_hash`, `created_at`, `expires_at`, `revoked_at`, `last_seen_at`.
- `login_attempts`: `id`, `email_hash`, `ip_hash`, `attempted_at`; index on `(email_hash, ip_hash, attempted_at)` and `(ip_hash, attempted_at)`.

Jobs change:

- Add nullable `workspace_id` foreign key to `workspaces` with `ON DELETE RESTRICT`.
- Add indexes on `(workspace_id, created_at)` and `(workspace_id, status)`.
- Add no default, no backfill, and no data rewrite.

New migration `0002_add_auth_tenancy` depends on `0001_create_job_tables`. Applying it to an empty database creates auth tables; applying it to an existing database preserves all jobs and sources with `workspace_id = NULL`. Downgrade removes the new tables and the job column; job/source rows remain, but any ownership assignments are lost, so rollback after launch requires a backup.

### 10. Startup, configuration, and tests

Auth configuration comes from environment variables: `AUTH_COOKIE_SECURE` (default true), `AUTH_ALLOW_INSECURE_COOKIE` (must be explicit for local HTTP), `AUTH_SESSION_TTL_SECONDS` (default 7 days), and `WEB_ORIGINS` (allowed browser origins). The backend refuses an insecure cookie configuration when bound to a non-loopback host.

The test suite gets two layers:

- Auth unit/API tests against SQLite for registration, password verification, duplicate email, generic login failure, session expiry/revocation, CSRF mismatches, origin rejection, and throttling.
- Tenancy tests that create two users/workspaces and assert `404` with no side effects for every job, log, source, media range, download, cancel, and resume route. Existing API tests are updated to authenticate a fixture client, not to bypass auth.

The migration test applies `0001`, inserts jobs/sources, applies `0002`, and asserts preservation. A focused frontend test covers login redirect, successful sign-in, sign-out, and `401` handling.

## Risks / Trade-offs

- [A developer tests against an old unauthenticated API or forgets scoped store methods] → Make API tests require auth by default, keep unscoped methods clearly named, and add cross-tenant tests for every route.
- [Legacy local jobs disappear from the web UI after upgrade] → Keep files and rows intact, document the change, and provide the explicit operator assignment command; do not auto-claim.
- [Insecure cookies ship to production] → Secure by default; require an explicit insecure flag and reject it on non-loopback binds.
- [CSRF token leakage or origin misconfiguration breaks legitimate requests] → Use a non-credential double-submit cookie, session binding, configured origins, and tests for both rejection and success.
- [Login throttling locks out a valid user or is bypassed by a proxy] → Use a bounded window, clear on success, do not trust forwarded IP headers unless explicitly configured, and document proxy requirements.
- [Database throttle rows grow without bound] → Prune aged rows opportunistically on auth requests and in startup maintenance.
- [Auth adds a DB round trip to every request] → Use a single indexed session lookup joined to user/workspace membership; keep the session token hash indexed.
- [Multiple API workers still share one in-memory render queue] → Explicitly out of scope; this change fixes authentication and tenant isolation, not worker durability or horizontal job processing.
- [No password reset or email verification] → Document as a launch blocker for public self-service signup; the workspace boundary is still valid while those follow-up changes are designed.
- [Existing in-flight OpenSpec changes assume anonymous access] → Reconcile `web-api`, `video-jobs`, and `add-clip-review` before archiving; add the same workspace dependency to future review routes.

## Migration Plan

1. Deploy the additive schema migration first: create auth/tenancy tables, add nullable `jobs.workspace_id`, and add indexes. The previous backend can continue running because the new column is nullable and unused.
2. Deploy the backend with auth routes and workspace-scoped store methods. Existing unowned jobs and CLI discovery continue internally but are absent from tenant listings.
3. Deploy the frontend with login/register/sign-out and `401` handling in the same release as the backend. There is no mixed-version window in which the new frontend talks to the old anonymous backend.
4. Register the first operator account, then use the operator command to assign any legacy jobs that should belong to that workspace.
5. Verify: migration preservation, auth API tests, cross-tenant route tests, frontend auth flow, `pytest`, web tests/lint/build, and OpenSpec validation.

Rollback before tenant data exists is safe: stop the new frontend/backend, downgrade the migration if needed, and keep job/media files. After real accounts or ownership assignments exist, take a database backup before rollback; downgrading drops auth tables and ownership assignments but preserves jobs and media.

## Open Questions

- Email delivery for verification and password reset is intentionally deferred. Before public self-service launch, choose an email provider and add those flows as a separate change.
- The deployment target and trusted-proxy configuration are not selected yet. Rate-limit address handling must be configured when the hosting path is chosen.
