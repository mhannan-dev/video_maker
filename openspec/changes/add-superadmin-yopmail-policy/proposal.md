# Proposal

## Why

The in-flight authentication design has no global user role and accepts identities without a
specific email-domain policy. A fixed synthetic superadmin identity and a single enforced email
domain provide a predictable account policy for the studio.

## What Changes

- Require every authenticated account to have an email address whose domain is `yopmail.com`,
  case-insensitively; reject missing or other-domain addresses before creating or accepting an
  account.
- Add a persisted global user role with `user` as the default.
- Add a built-in `superadmin@yopmail.com` synthetic account to the guarded local/test quick-login
  seeds. Assign its role only from its fixed synthetic identity, never from an email match.
- Include the role in the current-account and quick-login responses. The role is informational in
  this change and grants no additional capabilities.
- Update the other synthetic seed email addresses to use `@yopmail.com`.
- This is a follow-up to `add-saas-auth-tenancy`; implement it only after that change's account
  and session foundations are available.

## Capabilities

### New Capabilities

- `user-auth`: Extend account provisioning and authentication with the fixed email-domain policy
  and global role identity.

### Modified Capabilities

- None. `user-auth` is planned by the prerequisite auth change but is not yet present under
  `openspec/specs/`.

## Impact

- Touch `fast_api/` and `web/` only, consistent with the active Phase 1 boundary.
- FastAPI user persistence, auth provisioning, synthetic seed data, auth response schemas, and
  migrations change; `/api/auth/me` and the existing quick-login response gain `user.role`.
- Frontend auth types/tests consume the role without introducing role-based controls.
- No new routes, external dependencies, or superadmin permissions are introduced.
- `rust_api/` and `laravel_rust_api/` remain frozen.
