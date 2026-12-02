# Tasks

## 1. Establish and guard administrative authority

- [ ] 1.1 Verify the actual user/session/workspace foundations from `add-saas-auth-tenancy` and
  persisted role/fixed superadmin contracts from `add-superadmin-yopmail-policy`; verify their
  migration and focused auth tests pass before dependent work. Report missing prerequisites
  without silently implementing or checking off unrelated tasks.
- [ ] 1.2 Add enabled-user state and append-only audit storage after the prerequisite role migration;
  verify upgrade/downgrade, existing-row preservation, constraints and transactional audit rollback.
- [ ] 1.3 Add the shared admin guard and public account enabled-state checks; verify the full matrix
  of anonymous, ordinary, disabled, demoted, superadmin, production, remote, disabled-quick-login,
  invalid-origin and missing-CSRF requests, including sessions issued before a role/state change.
- [ ] 1.4 Protect the built-in identity and required workspace access, and preserve authorized role
  and enabled-state changes on ordinary reseeding; verify no duplicate identities, no email-based
  escalation, no disabled-account bypass and no built-in lockout. Document local/test bootstrap and
  the separate admin/tenant authorization boundaries in `fast_api/` documentation.

## 2. Manage accounts and workspaces

- [ ] 2.1 Add user list/detail/edit/delete and session-revocation services/endpoints with current-role
  checks and same-transaction auditing; verify pagination, domain/role validation, protected-account
  `409`, immediate revocation and preservation of workspace/job data after account deletion.
- [ ] 2.2 Add workspace creation/list/detail/rename/delete and membership add/remove operations;
  verify foreign-workspace administration, registered-user validation, nonempty/protected `409`,
  duplicate membership handling and unchanged ordinary workspace access rules.
- [ ] 2.3 Document the account/workspace API envelopes and errors under `fast_api/`; verify all
  examples against isolated test data and ensure authorization runs before resource lookup.

## 3. Manage global jobs, assets and recoverable deletion

- [ ] 3.1 Add managed-asset and administrative-file-operation metadata/migrations, idempotent catalog
  discovery and audited staging/recovery; verify existing MP3/job-media/output discovery, migration
  round trips, traversal/symlink rejection and recovery before/after simulated file-operation crashes.
- [ ] 3.2 Add admin overview and global job list/create/detail/sources/video endpoints using existing
  job validation, serialization and range handling; verify foreign/unassigned jobs, pagination and
  filters, scrubbed logs, 200/206/416 playback, and ordinary tenant endpoint isolation.
- [ ] 3.3 Add global job assign/cancel/resume/delete actions using existing worker transitions and
  staged deletion; verify invalid-state `409`, active-reference locking, running-job protection,
  worker cancellation behavior, shared-audio preservation and successful audited cleanup.
- [ ] 3.4 Add asset list/import/metadata/content/delete endpoints; verify MP3 limits and attribution,
  opaque IDs, preview/download/range handling, queued/running-reference `409`, safe managed-root
  deletion and refusal of outside/symlink paths without exposing their contents.
- [ ] 3.5 Document job/asset administration and deletion recovery under `fast_api/`; verify examples
  against temporary fixtures and attach failure/recovery test results for the file-operation contract.

## 4. Manage application settings and provider credentials

- [ ] 4.1 Add settings persistence and migration, public-field allowlisting, revisioning and atomic
  PATCH/reset behavior; verify defaults/environment/override/job-option precedence, invalid `422`,
  rejection of auth/database/path fields, and no partial save on validation or audit failures.
- [ ] 4.2 Declare `cryptography` for credential encryption if not already declared and implement
  encrypted write-only credential overrides with explicit clear/reset semantics; verify ciphertext
  storage, missing/invalid-key `503`, no silent fallback after decryption failure, and no plaintext
  in response/error/log/audit payloads. Document the master key with a non-secret `.env.example`
  placeholder and local setup/backup/replacement instructions; do not edit an existing `.env`.
- [ ] 4.3 Connect effective settings to options/status, voice cache invalidation, retention and the
  worker's subprocess environment; verify future-job public defaults, running-render stability,
  resumed/new subprocess credential refresh, and no secrets in arguments, job JSON or artifacts.
- [ ] 4.4 Add GET/PATCH settings and read-only audit-list endpoints; verify guarded access, CSRF,
  cursor/filter behavior, configured-only credential responses and the precise documented contracts.

## 5. Provide the web administration panel

- [ ] 5.1 Add role-aware admin navigation, `/admin` overview and reusable guarded admin layout/API
  handling through `web/lib/api.ts`; verify anonymous/ordinary direct navigation, loading, denied
  and expired-session states, and no administrative data rendered before authorization resolves.
- [ ] 5.2 Build users/roles and workspaces/memberships screens with details, filters, pagination,
  protected-account controls and destructive confirmations; verify component/API interaction tests
  for successful mutations, `409`/`422` handling and refreshed data after writes.
- [ ] 5.3 Build all-jobs and media/audio screens with existing playback/import rules and global
  actions; verify foreign/unassigned visibility, cancellation/resume/reassignment, reference conflicts,
  preview/download behavior and confirmed deletion using component and browser tests.
- [ ] 5.4 Build settings and audit screens with blank credential-replacement inputs and explicit
  clear/reset controls; verify validation, masked configured states, read-only audit history and
  absence of any reveal-existing-secret behavior. Document the admin workflow under `web/`.

## 6. Integration verification and review

- [ ] 6.1 Run full backend `pytest`, migration tests and explicitly enabled PostgreSQL integration
  checks; verify admin scenarios and existing authentication, tenancy, job, worker and media behavior,
  reporting any unavailable real-service checks without marking them passed.
- [ ] 6.2 Run web `npm test`, `npm run lint`, `npm run build` and `npx playwright test`; verify the
  built-in superadmin management flow plus ordinary-user isolation and existing studio workflows.
- [ ] 6.3 Run `openspec validate add-superadmin-administration --strict` and
  `openspec validate --all --strict`; verify the artifacts and contracts match the final implementation
  and review the diff for missing guards, privilege escalation, secret disclosure and unsafe paths.
- [ ] 6.4 Present the local/test admin panel and destructive/settings workflows to the owner;
  verify explicit human review before marking this review task complete.

## Workflow follow-up

- Keep `rust_api/` and `laravel_rust_api/` frozen. Do not add production login or admin exposure.
- No automatic commit or archive. Archive only after explicit user instruction and completed
  prerequisites, implementation verification and human review.
