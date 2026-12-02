# Proposal

## Why

The owner needs one built-in superadmin who can operate the whole video-maker application.
The existing `add-superadmin-yopmail-policy` plan introduces an informational role but deliberately
does not grant administrative permissions or provide an admin panel.

## What Changes

- Add platform-wide administration for users and roles, workspaces and memberships, video jobs,
  managed media/audio assets, application settings, and an administration audit trail.
- Use the fixed `superadmin@yopmail.com` development identity from the prerequisite role change.
  Keep `demo` as the default quick-login account and protect the built-in superadmin from lockout.
- Permit additional role grants only through an authenticated superadmin action; email matching
  never grants privileges. Preserve explicit grants when ordinary development users sign in again.
- Add guarded `/api/admin/...` endpoints and a web `/admin` panel. Enforce authorization in the
  backend on every request; ordinary studio routes retain their existing workspace boundaries.
- Make administration available only in local/test mode with the existing quick-login and
  loopback guards. Production sign-in and production administration are outside this change.
- Persist validated pipeline defaults and encrypted provider credentials without returning secrets.

## Capabilities

### New Capabilities

- `platform-administration`: Local/test superadmin authorization, account/workspace/job/media
  management, protected built-in identity, audit events, and the administration UI.
- `application-settings`: Persisted pipeline defaults and write-only encrypted provider settings
  applied consistently to the API and future video jobs.

### Modified Capabilities

None. There are currently no archived specifications under `openspec/specs/`. This change follows
`add-saas-auth-tenancy` and `add-superadmin-yopmail-policy`; their ordinary tenant rules remain intact.

## Impact

- Feature implementation touches `fast_api/` and `web/` only, including migrations, API schemas,
  auth dependencies, job/asset services, CLI subprocess configuration, admin pages, and tests.
  New non-secret configuration placeholders belong in `.env.example`, never an existing `.env`.
- Adds explicit admin HTTP contracts, an account-enabled field, audit records, settings storage,
  and managed-asset metadata. FastAPI/Alembic owns the schema.
- Proposes `cryptography` for authenticated encryption of saved provider credentials, declared
  as a direct backend dependency if it is not already declared. No dependency is added by planning.
- Depends on the prerequisite user/session/workspace foundations and the persisted role/seed
  contract. Those prerequisites must be verified before the dependent implementation tasks run.
- `rust_api/`, `laravel_rust_api/`, existing `.env` files, and production identity-provider setup
  remain outside the implementation scope. Nothing is committed or archived automatically.
