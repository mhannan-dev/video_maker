# Tasks

## 1. OIDC dependency and auth configuration

- [x] 1.1 Add and pin a compatible Authlib version in `fast_api/requirements-web.txt`; verify installation succeeds and the project's Python runtime can import the OIDC client and JOSE validation modules. (2026-12-06: `authlib>=1.9,<2` in `fast_api/requirements-web.txt`; Authlib 1.9.11 installs and brings `joserfc` 1.8, which `app/oidc.py` uses for ID-token verification because `authlib.jose` is deprecated.)
- [ ] 1.2 Add OIDC issuer, client ID/secret, callback URI, `APP_ENV`, dev-quick-login enablement, cookie security, insecure-local allowance, session TTL, and allowed web origin settings; verify tests cover missing configuration and reject insecure cookies or quick-login on non-loopback/production.
- [ ] 1.3 Add the new settings to `.env.example` with safe empty OIDC credentials and quick-login disabled by default; verify documented local opt-in requires an explicit development setting and no production bypass.

## 2. Schema and migration

- [ ] 2.1 Add `users`, `workspaces`, `workspace_members`, `sessions`, `oidc_transactions`, and `login_attempts` models plus nullable `jobs.workspace_id` and indexes; identify users by unique `(issuer, subject)` and verify model tests assert tables, keys, uniqueness and indexes.
- [ ] 2.2 Add Alembic revision `0002_add_auth_tenancy` after `0001_create_job_tables`; verify upgrade and downgrade run on SQLite and the PostgreSQL integration path.
- [ ] 2.3 Add a migration-preservation test that inserts jobs and sources at `0001`, upgrades to `0002`, and verifies every row remains, sources stay attached, and every job has no workspace owner.

## 3. OIDC flow, session, CSRF, and account provisioning

- [x] 3.1 Implement OIDC discovery and authorization-code + PKCE login transactions with random state/nonce, safe return paths, one-use expiry, and callback-cookie binding; verify mocked-provider tests reject missing, expired, mismatched, and replayed transactions. (2026-12-06: `app/oidc.py` `start_login`/`consume_transaction`: hashed state, nonce, S256 PKCE, 10-minute one-use transaction bound to the HttpOnly `vm_oidc` cookie (path `/api/auth`); a failed check still uses the state up. `tests/api/test_oidc.py` covers missing cookie, other cookie, missing/unknown state, expiry and replay.)
- [x] 3.2 Validate callback token signature and issuer, audience, expiry, and nonce; provision accounts by `(issuer, subject)` without email-based linking and discard provider tokens; verify mocked token/JWKS tests cover invalid claims, same-email distinct identities, and no secret leakage. (2026-12-06: signature from discovered JWKS (one refetch on key rotation), exact issuer (Google's scheme-less form accepted), audience/azp, exp/iat with 60 s skew, nonce, subject; provider tokens dropped after validation; email stored only when verified, never used to link. Tests cover each bad claim, a foreign key, same email with two subjects, and no secret/code/token in server logs or responses; the uvicorn access log masks the callback query.)
- [ ] 3.3 Implement opaque application-session creation, hashing, expiry, last-seen tracking, and revocation; verify tests cover valid, expired, revoked, and renewed sessions and that raw tokens are never stored.
- [ ] 3.4 Implement session-bound CSRF generation and constant-time verification plus origin checks; verify tests cover missing, mismatched, cross-origin, and valid unsafe requests.
- [x] 3.5 Implement database-backed OIDC login-start throttling by hashed client address and age-based pruning; verify tests cover 20 starts per 15 minutes, `429`, and old-row cleanup. (2026-12-06: `start_login` counts hashed client addresses in `login_attempts`, returns 429 after 20 in 15 minutes and prunes older rows; `test_login_start_is_limited_to_20_per_15_minutes`.)
- [x] 3.6 Implement transactional first-login provisioning that creates the user, personal workspace, and owner membership together; verify a provisioning failure leaves no partial user/workspace/membership. (2026-12-06: `provision_account` creates user, workspace and owner membership in one transaction; `test_failed_provisioning_leaves_no_partial_rows` and the returning-identity test (1 user, 1 workspace, 1 membership after two sign-ins).)
- [x] 3.7 Add an idempotent `DevQuickLoginSeeder` for the synthetic local identity and a gated quick-login endpoint that creates a normal session; verify repeated seeding creates no duplicates and disabled/production/non-loopback configurations cannot log in.

## 4. Authentication API and request guard

- [x] 4.1 Add OIDC login-start/callback, `/api/auth/logout`, and `/api/auth/me`; verify API tests cover redirect and callback behavior, session and CSRF cookies, safe return paths, payloads without secrets, and unauthenticated `me`. (2026-12-06: `GET /api/auth/config`, `GET /api/auth/oidc/login`, `GET /api/auth/google/callback` (path fixed; `OIDC_REDIRECT_URI` must end with it). Success: 303 to the safe return path with session and CSRF cookies; failure: 303 to `/?signin=failed|cancelled|unavailable`, no session. `tests/api/test_oidc.py` 37 passed; logout and `me` stay covered by `tests/api/test_auth.py`.)
- [ ] 4.2 Add FastAPI dependencies for the current user, active workspace, membership, CSRF, and safe return paths; verify tests reject missing/invalid sessions with `401` and missing/invalid CSRF with `403`.
- [ ] 4.3 Add shared authenticated API test fixtures that create two accounts/workspaces and return session and CSRF-aware clients; verify the existing API suite passes with auth enabled and no test bypass.
- [ ] 4.4 Protect `/api/options`, `/api/status`, all job routes, and future job subresources while leaving `/api/health`, OIDC login-start/callback, and the guarded dev quick-login public; verify endpoint tests assert `401` without a session and expected responses with one.

## 5. Workspace-owned job store and worker compatibility

- [ ] 5.1 Add workspace ownership to the job model and implement explicitly scoped `create`, `list_for_workspace`, `get_for_workspace`, `workspace_for`, and `sources_for_workspace` operations; verify store tests prove one workspace cannot see or mutate another's jobs.
- [ ] 5.2 Rename internal unscoped store access for runner, recovery, and import, and update the worker to use it; verify runner tests still cover execute, cancel, resume, log parsing, and recovery.
- [ ] 5.3 Stop tenant listing from scanning all CLI workspaces; keep startup/import discovery global and idempotent; verify legacy `job.json` import and CLI discovery tests still pass while tenant lists exclude unowned jobs.

## 6. Tenant-scoped API behaviour and legacy assignment

- [ ] 6.1 Update job creation, listing, detail, log, queue position, sources, cancel, and resume routes to resolve ownership through the scoped store methods; verify cross-tenant tests return `404` with no state or data leakage for every route.
- [ ] 6.2 Update video playback and download routes to authorize the owning workspace before path resolution or range handling; verify cross-tenant playback, range, and download requests return `404` with no bytes.
- [ ] 6.3 Add an operator-only unowned-job list/assign command that requires explicit job and workspace IDs; verify tests cover successful assignment, unknown IDs, missing arguments, and proof that no automatic assignment occurs.
- [ ] 6.4 Reconcile the in-flight `add-clip-review`, `web-api`, and `video-jobs` artifacts with workspace auth so review, swap, and approval subresources cannot bypass the boundary; verify `openspec validate --all --strict` and a documented dependency note.

## 7. Frontend authentication experience

- [ ] 7.1 Add an auth hook/context that loads `/api/auth/me`, exposes the account/workspace/CSRF token, and refreshes after login/logout; verify frontend tests cover signed-in, signed-out, and loading states.
- [ ] 7.2 Update the API client with `401` handling, CSRF headers for unsafe requests, safe return paths, and precise network versus server-error reporting; verify tests cover `401` redirect, `403`, `409`, `422`, network failure, and `5xx`.
- [ ] 7.3 Add a provider-redirect `/login` page and gate protected studio pages so no job data renders before auth resolves; show the quick-login button only in an explicitly enabled development build; verify tests cover anonymous redirect, local quick login, and safe return to the requested page.
- [ ] 7.4 Update the shell with account/workspace identity, sign-out, and account-appropriate copy, removing anonymous/local-only claims; verify component tests and `npm run build` pass.
- [ ] 7.5 Update Playwright setup to mock the OIDC provider and sign in a demo identity before exercising jobs; verify the flow covers provider redirect/callback, create, playback/download, and sign-out.

## 8. Documentation and integration verification

- [ ] 8.1 Document OIDC provider setup, callback/cookie/HTTPS settings, origin configuration, guarded dev quick-login, platform-owned provider keys, migration behaviour, unowned legacy jobs, and the operator assignment command in `README.md` and `.env.example`; verify every documented command runs as written in a clean local setup.
- [ ] 8.2 Run the complete backend suite, including migration and PostgreSQL integration tests; verify `python -m pytest` passes and record any skipped real-service checks.
- [ ] 8.3 Run the complete frontend verification (`npm test`, `npm run lint`, `npm run build`, Playwright); verify all pass with authentication enabled.
- [ ] 8.4 Review the final diff for unscoped API store calls, client-supplied owner IDs, secret/log leakage, and missing tenant tests; verify the review checklist is attached to the implementation summary.
- [ ] 8.5 Run `openspec validate add-saas-auth-tenancy --strict` and `openspec validate --all --strict`; verify the new change and all existing changes still validate.

## Workflow follow-up

- Reconcile and archive the older `web-api`, `video-jobs`, and `add-clip-review` changes before or alongside this change according to the project’s archive order; do not archive this change while any of them still assert anonymous global job access.
- Design usage metering and server-side quotas as the next product milestone before billing; design hosted storage and confirm its retention policy separately.
- After archive, verify the main `user-auth` and `workspace-tenancy` specs contain the intended purpose and requirements.
