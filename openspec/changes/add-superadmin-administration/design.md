# Design

## Context

See `proposal.md` for motivation and the two spec deltas for behavior. The inspected application
already has a guarded development account picker, opaque sessions, workspace-owned jobs, shared
MP3 imports, pipeline settings and one CLI worker. `UserRecord` currently lacks a global role and
enabled flag. `/setup` reports readiness but cannot save settings, and there are no admin routes.

The owner confirmed local/test quick-login only and administration of users/roles, all workspaces
and jobs, media/audio assets and settings. The separate `add-superadmin-yopmail-policy` change owns
the first role migration and fixed seed. This follow-up enables the real permissions that its
role-only scope deliberately defers. Prerequisite user/session, membership and role contracts must
be verified before implementing dependent tasks, without checking off unrelated prerequisite work.

## Goals / Non-Goals

**Goals:** explicit global operations, immediate role revocation, usable admin screens, safe
managed-file operations, consistent settings and an audit record for every successful mutation.

**Non-Goals:** production authentication/administration, new identity-provider integrations,
passwords for development seeds, shell/SQL execution, arbitrary filesystem browsing, or a rewrite
of the rendering pipeline. User management operates on registered identities; account registration
and provider identity linking continue to belong to the authentication flow.

## Decisions

### Separate administrative authority from normal workspace access

Add a centralized admin dependency that checks the same local/test, quick-login-enabled, configured
loopback host and request-origin boundary as development auth. Outside that boundary return `404`
before disclosing resource existence. Within it require a valid enabled session (`401`) and the
current database role `superadmin` (`403` for others); unsafe methods also require valid CSRF and
origin proofs (`403`). Re-read role/enabled state on every request, rather than caching it in the
browser or session. Normal studio endpoints continue to use existing workspace-scoped methods.

Use explicit admin service/store methods for global operations. Reuse job serialization, worker
cancel/resume, MP3 validation and media range responses instead of weakening tenant methods.
Alternative rejected: letting any `superadmin` flag bypass all existing ownership checks globally.
The separate namespace makes the cross-workspace authority visible, testable and auditable.

### Protect bootstrap access and support explicit role management

Add `users.enabled`, default true, after the prerequisite role migration. Session resolution and
quick-login must reject disabled users. Identify the one built-in administrator by the trusted
seed issuer/subject, not by email or a client-controlled `built_in` field. Its email/identity, role,
enabled state and required default workspace membership are protected (`409`). Display name may
be edited; revoking its sessions is allowed because guarded quick-login can restore access.

Administrative role grants to other registered users are explicit and audited. This means exactly
one *built-in* superadmin, not a limit of one account holding the role. Extend the prerequisite
seeder so ordinary seed defaults are assigned on creation and later administrative role/enabled
changes survive reseeding; only the fixed built-in identity is restored to its protected defaults.
An unrelated account sharing its email receives no special authority.

Deleting an ordinary user revokes sessions and removes memberships in one transaction, but retains
workspaces/jobs, including workspaces without members, for admin reassignment. Do not introduce a
parallel password or registration system through the admin panel.

### HTTP contracts

All paths below start with `/api/admin`. JSON bodies reject unknown fields. Every endpoint applies
the shared guard above. Missing resources return `404`; invalid fields return `422`; unsafe state
transitions and protected resources return `409`. Admin action errors use
`{"detail":"message","code":"stable_code"}`; validation errors retain existing FastAPI `422`
field-error handling. Success bodies use the envelopes below; deletes return empty `204`.

Lists accept `limit` (default 25, range 1..100) and an opaque `cursor`, ordered by creation time and
ID, and return `{"items":[...],"next_cursor":string|null}`. Text search is `q`, at most 200
characters. Filters below use validated IDs/enums. Authenticate before processing a list/filter.

| Method and suffix | Input | Success contract |
|---|---|---|
| GET `/overview` | none | 200 `{users,workspaces,jobs_by_status,assets}` aggregate counts |
| GET `/users` | pagination, q, role, enabled | 200 page of UserPublic |
| GET `/users/{id}` | none | 200 `{user:UserPublic,memberships:[MembershipPublic]}` |
| PATCH `/users/{id}` | partial `{email,display_name,role,enabled}`; role `user` or `superadmin` | 200 `{user:UserPublic}` |
| POST `/users/{id}/revoke-sessions` | empty body | 200 `{revoked:integer}` |
| DELETE `/users/{id}` | none | 204; protects the built-in identity |
| GET `/workspaces` | pagination, q | 200 page of WorkspacePublic |
| POST `/workspaces` | `{name,owner_user_id}` | 201 `{workspace:WorkspacePublic}` and owner membership |
| GET `/workspaces/{id}` | none | 200 `{workspace:WorkspacePublic,memberships:[MembershipPublic]}` |
| PATCH `/workspaces/{id}` | `{name}` | 200 `{workspace:WorkspacePublic}` |
| POST `/workspaces/{id}/members` | `{user_id}`; existing user, existing membership role `owner` | 201 `{membership:MembershipPublic}`; duplicate 409 |
| DELETE `/workspaces/{id}/members/{user_id}` | none | 204; required built-in membership protected |
| DELETE `/workspaces/{id}` | none | 204 only with no jobs; nonempty/protected workspace 409 |
| GET `/jobs` | pagination, q, status, workspace_id; `unassigned=true` mutually exclusive with workspace_id | 200 page of JobPublic |
| POST `/jobs` | existing CreateJob fields plus required workspace_id | 201 `{job:JobPublic}` using existing validation/queue |
| GET `/jobs/{id}` | none | 200 `{job:JobPublic,log:[string]}`; existing scrubbed log tail |
| PATCH `/jobs/{id}` | `{workspace_id}`; known workspace, job not running | 200 `{job:JobPublic}`; active reassignment 409 |
| POST `/jobs/{id}/cancel` | empty body | 200 `{job:JobPublic}` or existing invalid-transition 409 |
| POST `/jobs/{id}/resume` | empty body | 200 `{job:JobPublic}` or existing invalid-transition 409 |
| GET `/jobs/{id}/sources` | none | 200 existing sources response shape |
| GET `/jobs/{id}/video` | existing range/download query and headers | existing 200/206 media or 416 invalid range |
| DELETE `/jobs/{id}` | none | 204 after managed job artifacts are removed; running job 409 |
| GET `/assets` | pagination, q, kind, workspace_id, job_id | 200 page of AssetPublic |
| POST `/assets/audio` | existing ImportTrack JSON and size/attribution rules | 201 `{asset:AssetPublic}` |
| PATCH `/assets/{id}` | partial `{title,artist,attribution_required,attribution}` for editable audio metadata | 200 `{asset:AssetPublic}`; unsupported asset kind 409 |
| GET `/assets/{id}/content` | existing media range/download semantics | 200/206 content, 416 invalid range |
| DELETE `/assets/{id}` | none | 204; queued/running reference 409 |
| GET `/settings` | none | 200 `{defaults,overrides,credentials:{provider:{configured:boolean}}}` |
| PATCH `/settings` | `{defaults?:object,reset?:[name],credentials?:object}` | 200 same safe settings response |
| GET `/audit` | pagination, actor_id, action, target_type, target_id | 200 page of AuditPublic |

UserPublic contains `id,email,display_name,role,enabled,built_in,created_at`; never issuer secrets
or session values. WorkspacePublic contains `id,name,member_count,job_count,created_at`.
MembershipPublic contains `workspace_id,user_id,role`. JobPublic reuses the existing public job
shape and adds `workspace_id`. AssetPublic contains `id,kind,filename,title,artist,job_id,
workspace_id,size_bytes,content_type,attribution_required,attribution`; absent values are null,
and no absolute path is returned. AuditPublic contains `id,actor_user_id,action,target_type,
target_id,outcome,created_at`. String lengths follow existing schemas where available; new names
are nonempty and at most 255 characters. Emails use the prerequisite normalized-domain validator.

### Managed assets and deletion

Introduce managed-asset metadata mapping opaque IDs to validated relative paths under `assets/bgm`,
job-owned `assets/temp` and `output`. Catalog existing files idempotently so earlier jobs/audio can
be managed too. Re-resolve paths before access and deletion, reject symlinks escaping those roots,
and never accept client-supplied absolute paths. MP3 upload continues to use existing ImportTrack
and attribution validation; generated video/scene assets are discovered from existing job records.

Check queued/running references before deletion; repeat the check under the worker/store lock to
avoid a check/delete race. Deleting a job does not delete shared music. Reject running-job deletion
until cancellation completes, and reject workspace deletion until its jobs are resolved. Keep normal
history/media failure states coherent when a completed job's media is deliberately removed.

For filesystem mutations, persist an audited pending operation first, stage files inside their
validated managed root, finalize metadata and a success audit entry, then remove staged files.
Startup recovery reconciles pending/staged operations idempotently. Never report success before
finalization; a crash cannot leave an unaudited deletion. Tests simulate failures before and after
staging. Alternative rejected: deleting arbitrary persisted paths and then attempting an audit insert.

### Persist settings and protect credentials

Add a small settings repository with public override values, encrypted credential overrides and a
revision. Allowed public defaults are all non-secret `pipeline.config.Settings` fields except
`bgm_file`; use a validated `bgm_asset_id` instead. Reject infrastructure/auth/database/path fields.
Validate effective settings with the existing Settings coercion/range rules before an atomic save.
Disallow specifying the same key in `defaults` and `reset`. Empty PATCH bodies return `422`.

Credential keys are limited to `deepseek_api_key`, `pexels_api_key`, `pixabay_api_key` and
`elevenlabs_api_key`. A nonempty string replaces a key; null explicitly disables it; omission keeps
it; `reset` removes the override and restores the startup environment value. Explicit clearing is
stored as a disabled marker so a startup environment value cannot unexpectedly become active.
GET and PATCH responses expose only configured booleans, not ciphertext or partial secret text.

Use authenticated encryption through `cryptography.Fernet`, with `ADMIN_SETTINGS_ENCRYPTION_KEY`
supplied by the operator outside the database. Invalid/missing key configuration allows normal
startup/default reads but blocks credential writes with `503`; stored unreadable ciphertext reports
a redacted settings error and never falls back silently to an older key. Document master-key
backup/replacement; a lost master key requires re-entering provider keys. Add only placeholder
configuration in `.env.example`; do not modify an existing `.env`.

Resolve effective values as startup Settings -> persisted overrides -> explicit per-job public
options. Capture public defaults when a job is created. Resolve credentials when its subprocess
starts, including resume, and pass them via its private environment, never CLI flags/job JSON.
Current subprocesses retain their start-time environment. Option/status services use the same
settings repository and invalidate voice/options caches when its revision changes. Retention reads
the effective setting on its next sweep. Enforce generation-time access through the same provider
configuration path; do not create another pipeline implementation.

Alternative rejected: rewriting `.env` over HTTP or storing provider keys in public job options.
The database override model works with environment configuration while keeping old `.env` files
untouched and secrets out of API responses, logs, migrations and audit payloads.

### Audit and frontend

Add append-only admin audit rows. Database-backed state changes and their audit insertion share
one transaction; role/enabled edits revoke affected sessions as needed. Record action/target IDs
and outcome only, never raw request bodies, secret-bearing before/after values or media bytes.
Audit is read-only through the API. User deletion preserves historical audit identity references
as immutable actor identifiers without a cascading foreign key that would erase history.

Add `/admin`, `/admin/users`, `/admin/workspaces`, `/admin/jobs`, `/admin/assets`, `/admin/settings`
and `/admin/audit` pages using `web/lib/api.ts` and the existing `/api` proxy. Load current account
before rendering protected data. Show navigation to superadmins only, while still relying on the
backend guard for security. Include pagination, filters, empty/loading/error states, target details,
confirmation dialogs and refresh after writes. Credential inputs are blank replacement fields with
explicit clear/reset actions. Never offer a reveal-existing-secret action. Keep ordinary studio
navigation and creation/playback workflows functioning.

## Risks / Trade-offs

- [Large administrative surface] -> Split implementation into backend boundaries, domain services
  and UI tasks; require negative authorization tests for every new endpoint.
- [Stale role or disabled sessions] -> Resolve current persisted authority on each request and
  test demotion/disable with already-issued sessions, including reseeding.
- [Deleting files is not a database transaction] -> Audited staging and idempotent recovery,
  active-reference locking and traversal/symlink tests on Windows and Linux.
- [Local credentials stored in the application database] -> Authenticated encryption and an
  external operator-managed key, write-only inputs, redaction and subprocess-environment tests.
- [Prerequisite changes are in flight] -> Verify their actual migration/auth boundaries before
  dependent work. Do not treat unchecked unrelated tasks as implicitly complete.

## Migration Plan

1. Verify the prerequisite tenancy/session and persisted-role/seed contracts and focused tests.
2. Add Alembic migration(s) after the prerequisite role migration for enabled flags, audit rows,
   settings, managed assets and recoverable administrative file operations; preserve existing data.
3. Deploy shared admin authorization and services, then admin UI. Production remains disabled.
4. Supply the local encryption key only when configuring provider credentials through the panel.
5. Verify all negative authorization cases, existing tenant flows, migration round trips and the
   full backend/frontend suites before marking implementation tasks complete.

Rollback disables the admin UI/API and returns to prerequisite behavior. Export or preserve
settings/audit data before downgrading the additive admin migration; never automatically delete
workspaces, media or existing `.env` files during rollback.
