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
- Keep local development possible without a new infrastructure service, using an explicit loopback-only synthetic quick-login that cannot be enabled in production.

**Non-Goals:**

- Teams, invitations, multiple active workspaces, roles beyond owner, multiple identity providers, and provider-specific account recovery or MFA configuration.
- Private object storage, durable workers, quotas, billing, or production observability.
- Reworking the in-memory worker or local media layout.
- Per-user provider keys or provider-account linking.
- Protecting the CLI itself; it remains a local operator tool.

## Decisions

### 1. Managed, vendor-neutral OIDC identity

Use one operator-configured OIDC provider with authorization-code flow and PKCE (S256). The provider hosts credential entry, signup, MFA and account recovery; the application never accepts or stores user passwords. Configure the provider through issuer URL, client ID, client secret, registered callback URL, and allowed web origins. Use Authlib as the OIDC client and token-validation library, subject to dependency compatibility verification.

The login-start route creates a short-lived server-side transaction containing a hash of the random state, nonce, PKCE verifier, a safe relative return path, and expiry. It sets an HttpOnly, SameSite=Lax transaction cookie and redirects to the discovered authorization endpoint. The callback requires the matching cookie and state, consumes the transaction once, exchanges the code, and validates the ID token signature using discovered JWKS plus exact issuer, audience, expiry, and nonce. Reject missing or unverified identity claims required by the provider contract. Never accept identity fields supplied by the browser.

Identify a user by the unique `(issuer, subject)` pair, never by email alone. Email and display name are optional profile attributes; do not automatically link an existing account by matching email. On the first valid login, create the user, personal workspace, and owner membership in one transaction. Discard provider tokens after validating claims; do not persist access or refresh tokens because this product only needs sign-in.

Why: the user selected managed identity while leaving the vendor undecided. Standard OIDC supports that choice without baking a vendor SDK or vendor-specific user ID into the tenant boundary. The deployment operator can select a conforming provider later.

Considered alternatives: application-owned email/password (contradicts the selected managed-identity direction and creates credential-recovery obligations), and vendor-specific SDK integration (locks the login boundary to a provider before hosting is selected).

### 1a. Synthetic quick-login is development-only

Provide a `DevQuickLoginSeeder` that idempotently creates a fixed set of synthetic OIDC-shaped identities (`issuer=urn:video-maker:dev`), each with its own personal workspace: `demo` (`subject=quick-login`, the default), `bangla` and `tenant-b` (for checking tenant isolation by hand). A guarded `GET /api/auth/dev/accounts` lists them (key, display name, email, workspace name, description) without seeding anything, and `POST /api/auth/dev/quick-login` accepts an optional `{"account": "<key>"}`. The client can only choose a predefined key; the seeder must not create a password or accept client-provided identity fields, and an unknown key returns `404` with nothing seeded. The developer quick-login endpoint is disabled by default and requires all of: `APP_ENV` is `development` or `test`, `AUTH_DEV_QUICKLOGIN_ENABLED=true`, and `WEB_HOST` resolves to a loopback address. If the quick-login flag is enabled with production mode or a non-loopback bind address, startup fails closed. The endpoint creates the same opaque application session and CSRF cookies as successful OIDC login and grants access only through the normal authenticated API dependencies.

The signed-out landing page shows the quick-login action and the seed-account list only when the matching public build flag is enabled; the backend remains authoritative. Local setup opts in explicitly, and production builds force the public flag off. Tests use an isolated database and synthetic identity.

Why: the user requested a fast local/test path while keeping managed OIDC as the eventual hosted identity flow. A seeded synthetic identity avoids real credentials and provider calls, while the strict environment and bind checks prevent turning a convenience route into a production auth bypass.

Considered alternatives: seeding a real account from email alone (unsafe identity linking), exposing a permanent quick-login route (production bypass), and requiring an OIDC provider for every local test (unnecessary external dependency).

### 2. Workspace ownership from the start

Model `users`, `workspaces`, and `workspace_members` even though every account initially has one personal workspace. `workspace_members` has a composite key `(workspace_id, user_id)` and a role; this change creates only `owner` rows. Jobs belong to `workspaces`, never directly to a user.

Why: a user-to-job foreign key would make later team workspaces a data migration and would blur the tenant boundary. A workspace ID is the stable isolation key for jobs, logs, media, and future review routes. The extra join is small and indexed.

The session stores the active workspace ID. Requests do not accept an active-workspace header or body field in this change. When team switching is added, it must validate membership before changing the session's active workspace.

### 3. Opaque database sessions, not JWTs

After a successful OIDC callback, generate a 32-byte URL-safe application session token, send it in an `HttpOnly` cookie, and store only its SHA-256 hash in a `sessions` row. Sessions carry the user, active workspace, CSRF-token hash, creation time, expiry, revocation time, and last-seen time. A new successful login creates a fresh session; logout and expiry revoke application access.

Why: opaque sessions are revocable immediately, need no signing-key rotation, and fit the existing PostgreSQL deployment. JWTs would make logout and incident revocation harder without adding a denylist.

Cookie policy:

- Name `vm_session`; `HttpOnly`; `SameSite=Lax`; `Path=/`; no `Domain`.
- `Secure` is on by default. Local HTTP development must set an explicit insecure-cookie flag; startup refuses that flag when the bind address is non-loopback, so production cannot accidentally ship insecure cookies.
- Absolute expiry is 7 days. `last_seen_at` is updated at most once every 5 minutes per session (to avoid a write on every request), for diagnostics only, not as a sliding lifetime.
- The raw cookie value is never stored or logged.

### 4. Session-bound CSRF plus origin checks

For authenticated unsafe requests (`POST`, `PUT`, `PATCH`, `DELETE`), require `X-CSRF-Token` to equal a non-`HttpOnly` `vm_csrf` cookie and its hash to match the session's stored CSRF hash. OIDC login start and callback are protected by a short-lived, one-use state transaction, a SameSite=Lax transaction cookie, and configured-origin checks where the browser sends an Origin header. Unsafe API requests with a missing or mismatched origin are rejected with `403`.

Why: `SameSite=Lax` alone is a useful baseline but not a complete CSRF defense for a cookie-authenticated JSON API. The double-submit value is not an authentication credential, and binding it to the session prevents a token planted in a different session from working. The origin check also protects pre-session endpoints.

`GET`/`HEAD` remain safe. Any future state-changing `GET` would be a bug and must not be added.

### 5. Database-backed login-start throttling

The identity provider owns password-attempt throttling. The application rate-limits OIDC login starts by a hash of the client address (20 new flows per 15 minutes by default), stores only the hash and timestamp, and prunes old rows opportunistically. The callback accepts each OIDC transaction once and rejects expired or replayed state. The client address comes from the ASGI connection by default; proxy headers are trusted only through explicit configuration.

Why: application code cannot reliably observe provider-hosted password failures. A database-backed start limit works across API instances without adding Redis and avoids storing raw IP addresses. Provider-side controls remain responsible for credential guessing.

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

Add a `/login` page with a provider sign-in action and an auth hook that loads `/api/auth/me`. The studio shell shows the account identity, workspace name, and sign-out. Protected pages render a sign-in redirect or loading state while auth resolves. The API client gains an explicit `Unauthenticated` error for `401` and redirects to `/login` with a safe relative return path. It keeps `422` field errors and `409` action errors distinct; only genuine network failures remain `ApiUnreachable`.

Why: a Next.js middleware cookie-presence check cannot validate an opaque server session and would create a misleading guard. The backend remains the authority; the client handles the `401` without exposing protected content.

### 9. Data model and migration

New tables (portable IDs as UUID strings for SQLite/PostgreSQL compatibility):

- `users`: `id`, `issuer`, `subject`, optional `email` and `display_name`, `created_at`, `updated_at`; unique constraint on `(issuer, subject)`. Email is a profile attribute, not the identity key.
- `workspaces`: `id`, `name`, `created_at`.
- `workspace_members`: `workspace_id`, `user_id`, `role` (`owner` in this change), `created_at`; primary key on `(workspace_id, user_id)`; index on `user_id`.
- `sessions`: `id`, `user_id`, `workspace_id`, unique `token_hash`, `csrf_token_hash`, `created_at`, `expires_at`, `revoked_at`, `last_seen_at`.
- `oidc_transactions`: `id`, unique `state_hash`, `nonce`, short-lived `code_verifier`, `safe_return_to`, `created_at`, `expires_at`; transaction contents and callback parameters are never logged.
- `login_attempts`: `id`, `ip_hash`, `attempted_at`; index on `(ip_hash, attempted_at)`.

Jobs change:

- Add nullable `workspace_id` foreign key to `workspaces` with `ON DELETE RESTRICT`.
- Add indexes on `(workspace_id, created_at)` and `(workspace_id, status)`.
- Add no default, no backfill, and no data rewrite.

New migration `0002_add_auth_tenancy` depends on `0001_create_job_tables`. Applying it to an empty database creates auth tables; applying it to an existing database preserves all jobs and sources with `workspace_id = NULL`. Downgrade removes the new tables and the job column; job/source rows remain, but any ownership assignments are lost, so rollback after launch requires a backup.

### 10. Startup, configuration, and tests

Auth configuration comes from environment variables: `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`, `APP_ENV`, `AUTH_DEV_QUICKLOGIN_ENABLED` (default false), `AUTH_COOKIE_SECURE` (default true), `AUTH_ALLOW_INSECURE_COOKIE` (must be explicit for local HTTP), `AUTH_SESSION_TTL_SECONDS` (default 7 days), and `WEB_ORIGINS` (allowed browser origins). The backend refuses incomplete OIDC configuration for hosted sign-in and rejects an insecure cookie configuration when bound to a non-loopback host. It also refuses quick-login when the environment is not development/test or the bind address is not loopback. Provider client secrets are registered for log redaction. Tests use mocked discovery, token, and JWKS endpoints, so the default suite needs no provider account or network.

The test suite gets two layers:

- Auth unit/API tests against SQLite for OIDC state/nonce/PKCE, signature and claim validation, first-login provisioning, stable `(issuer, subject)` identity, dev-seeder idempotency and quick-login environment guards, session expiry/revocation, CSRF mismatches, origin rejection, and login-start throttling.
- Tenancy tests that create two users/workspaces and assert `404` with no side effects for every job, log, source, media range, download, cancel, and resume route. Existing API tests are updated to authenticate a fixture client, not to bypass auth.

The migration test applies `0001`, inserts jobs/sources, applies `0002`, and asserts preservation. A focused frontend test covers login redirect, successful sign-in, sign-out, and `401` handling.

## Risks / Trade-offs

- [A developer tests against an old unauthenticated API or forgets scoped store methods] → Make API tests require auth by default, keep unscoped methods clearly named, and add cross-tenant tests for every route.
- [Legacy local jobs disappear from the web UI after upgrade] → Keep files and rows intact, document the change, and provide the explicit operator assignment command; do not auto-claim.
- [Insecure cookies ship to production] → Secure by default; require an explicit insecure flag and reject it on non-loopback binds.
- [CSRF token leakage or origin misconfiguration breaks legitimate requests] → Use a non-credential double-submit cookie, session binding, configured origins, and tests for both rejection and success.
- [Login-start throttling blocks a shared network or is bypassed by a proxy] → Use a bounded window, do not trust forwarded IP headers unless explicitly configured, and document proxy requirements; provider-side controls handle credential attempts.
- [Database throttle rows grow without bound] → Prune aged rows opportunistically on auth requests and in startup maintenance.
- [Auth adds a DB round trip to every request] → Use a single indexed session lookup joined to user/workspace membership; keep the session token hash indexed.
- [Multiple API workers still share one in-memory render queue] → Explicitly out of scope; this change fixes authentication and tenant isolation, not worker durability or horizontal job processing.
- [OIDC provider is not selected or configured] → Keep the integration vendor-neutral, fail startup with a redacted actionable configuration error, and select/test the actual provider before public launch.
- [Developer quick-login is accidentally exposed] → Disable by default; require development/test mode and loopback binding; fail startup when enabled outside those constraints; test production and non-loopback rejection.
- [Provider session survives local sign-out] → Sign-out revokes the application session only; document that the provider may silently sign the user back in until its own session expires or the user signs out there.
- [Existing in-flight OpenSpec changes assume anonymous access] → Reconcile `web-api`, `video-jobs`, and `add-clip-review` before archiving; add the same workspace dependency to future review routes.

## Migration Plan

1. Configure an OIDC provider and register the exact callback URI. Deploy the additive schema migration first: create auth/tenancy tables, add nullable `jobs.workspace_id`, and add indexes. The previous backend can continue running because the new column is nullable and unused.
2. Deploy the backend with auth routes and workspace-scoped store methods. Existing unowned jobs and CLI discovery continue internally but are absent from tenant listings.
3. Deploy the frontend with provider sign-in/sign-out and `401` handling in the same release as the backend. There is no mixed-version window in which the new frontend talks to the old anonymous backend.
4. Sign in through the configured provider to provision the first operator account and personal workspace, then use the operator command to assign any legacy jobs that should belong to that workspace.
5. Verify: migration preservation, auth API tests, cross-tenant route tests, frontend auth flow, `pytest`, web tests/lint/build, and OpenSpec validation.

Rollback before tenant data exists is safe: stop the new frontend/backend, downgrade the migration if needed, and keep job/media files. After real accounts or ownership assignments exist, take a database backup before rollback; downgrading drops auth tables and ownership assignments but preserves jobs and media.

## Open Questions

- The managed OIDC vendor and its registered redirect URI are not selected yet; choose a standards-compliant provider before deployment. This does not change the OIDC contract or workspace model.
- The deployment target and trusted-proxy configuration are not selected yet. Rate-limit address handling must be configured when the hosting path is chosen.
- Usage metering and server-side quotas should be designed as the next change before billing. Hosted media storage and its retention policy are separate; recommend a configurable 30-day generated-media default for that follow-up, subject to product confirmation.
