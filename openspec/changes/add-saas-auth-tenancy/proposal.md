# Proposal

## Why

The web studio currently exposes every job, log, clip source and finished video to anyone who can reach the API, and all jobs belong to a single implicit local user. A hosted product needs accounts, a durable workspace boundary, and server-side authorization before media or provider spend can be exposed to multiple users.

## What Changes

- Delegate sign-in and account creation to an operator-configured managed OpenID Connect (OIDC) provider using the authorization-code flow with PKCE; the application does not collect or store user passwords.
- Add `users`, `workspaces`, `workspace_members`, `sessions`, OIDC login-transaction, and login-throttle records. Every first-time identity gets one personal workspace; membership rows make later team workspaces possible without changing the ownership boundary.
- Add OIDC login-start and callback routes plus authenticated `/api/auth/logout` and `/api/auth/me` routes. Session cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` outside explicit local development; state-changing requests require a session-bound CSRF token.
- **BREAKING**: all job, source, media, options, status, cancel, resume and future clip-review routes require an authenticated workspace member. Unauthenticated requests return `401`; resources outside the member's workspace return `404`.
- Add `jobs.workspace_id` with a foreign key and workspace-scoped indexes. Job creation and all reads/actions use the session's active workspace; no client-supplied owner or workspace ID is trusted for authorization.
- Keep one personal workspace per account. An account is the only member and owner of that workspace in this change; invitations and roles are deferred.
- Treat existing and CLI-created jobs explicitly: they remain in the database/files with `workspace_id = NULL` and are not automatically assigned to anyone. Tenant APIs exclude them. An operator-only admin command can list and explicitly assign unowned jobs to a workspace.
- Keep the Python CLI fully usable without accounts, the web API or PostgreSQL. Local web development uses configured OIDC or an explicitly enabled, loopback-only synthetic quick-login; tests may use the same synthetic identity without network access.
- Add a sign-in screen that redirects to the configured identity provider and a sign-out control; gate the studio on `/api/auth/me`; show the signed-in account and workspace. Update client error handling so `401` redirects to sign-in instead of being reported as a backend outage.
- Add an opt-in developer quick-login backed by an idempotent synthetic-user seeder. It is available only in explicitly enabled development/test environments bound to loopback; it is unavailable in production and never seeds a real account or password.
- Add tenant-isolation tests: one workspace cannot read, list, cancel, resume, inspect logs/sources or download media from another, including by guessing valid job IDs.
- Harden auth-adjacent secret handling: provider client secrets, authorization codes, OIDC tokens, session tokens, CSRF tokens and cookies are never logged or returned in API bodies beyond the intended CSRF token.
- Keep DeepSeek, stock-footage, and TTS credentials platform-owned and configured by the application operator through server-side environment/secrets management; do not expose provider keys in user settings.
- Treat usage metering and server-side quotas as the next milestone before billing. Billing, object-storage migration, and hosted production operations are not part of this authentication change.

Assumptions (recommended defaults; confirm before apply if wrong):

- Identity is delegated to one managed OIDC provider, configured by the operator. The integration uses standard OIDC discovery and authorization-code + PKCE behavior and is not tied to a specific vendor. Provider-hosted signup, MFA and account recovery are the identity provider's responsibility.
- The synthetic quick-login is strictly a local/test convenience, disabled by default, and must fail closed if enabled outside development/test or on a non-loopback bind address.
- The initial product is single-user personal workspaces. Team invitations, multiple active workspaces and role administration are deferred.
- Provider API keys remain platform-owned in deployment secrets (and local `.env` for development); there is no super-admin key-management UI and per-user provider keys are deferred.
- Authentication, the web UI and the API share one origin through the existing Next.js `/api` proxy. CORS is not part of this change.
- Production is served over HTTPS; local development may explicitly allow a non-secure cookie.
- Existing local jobs are not arbitrarily assigned to the first account. Local operators may claim them explicitly after reviewing the job list.
- This change does not implement private object storage, a durable worker queue, usage metering, quotas, billing or production operations. Usage metering and quotas are the next planned change before billing; this change alone does not make the product SaaS-ready.
- For a later hosted-media change, recommend a configurable 30-day generated-media retention default, disclosed to users and adjustable by the operator; confirm the policy before enabling hosted storage.

## Capabilities

### New Capabilities

- `user-auth`: Managed OIDC sign-in and account provisioning, session lifecycle, CSRF protection, login throttling, auth endpoints, and the browser sign-in/logout experience.
- `workspace-tenancy`: Personal workspace creation, membership, job ownership, workspace-scoped job/media authorization, legacy unowned jobs, and the operator assignment path.

### Modified Capabilities

- None under `openspec/specs/` because that directory is currently empty. The in-flight `web-api` and `video-jobs` changes predate authentication and must be reconciled with this boundary before either is archived.

## Impact

- Database: new auth/tenancy tables and indexes; `jobs.workspace_id` nullable foreign key, then tenant-scoped queries. Existing job and source rows are preserved without backfill.
- Backend: new auth models, migration, OIDC transaction/session/CSRF helpers, OIDC callback and auth routes, FastAPI dependencies; `JobStore` and every job route become workspace-scoped; startup recovery and CLI import remain global operations.
- Frontend: a provider-redirect sign-in route, opt-in developer quick-login button, auth context or hook, logout control, API `401` handling, and removal of anonymous/local-only UI assumptions.
- Tests: mocked OIDC flow and token-validation tests, dev-seeder/quick-login safety tests, session/CSRF tests, auth API tests, cross-tenant access tests for every job/media route, migration tests for unowned legacy jobs, and frontend auth-flow tests.
- Dependencies: Authlib as the OIDC client/token-validation library, pinned after Python-version compatibility is verified. No new infrastructure service is required for local development.
- Documentation: setup now includes OIDC provider configuration, session/cookie settings, migration behaviour for existing jobs, and the explicit unowned-job assignment command.
- Compatibility: CLI and offline pipeline tests remain unchanged. Local web usage requires a configured OIDC provider. Existing web jobs disappear from tenant views until explicitly assigned; media files are not deleted.
- Change ordering: depends on `add-postgres-job-store`. `add-clip-review`, when implemented, must use the same workspace authorization boundary for review, swap and approval routes.
