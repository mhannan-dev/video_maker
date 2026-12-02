# Design

## Context

See `proposal.md` for motivation and `specs/user-auth/spec.md` for the behavior contract. The
in-progress `add-saas-auth-tenancy` change introduces `users`, opaque sessions, and a guarded
quick-login seeder. Its current user model has optional email and no global role; workspace
membership already has a separate owner role.

## Goals / Non-Goals

**Goals:**

- Add a portable persisted global role without changing workspace membership semantics.
- Apply one exact domain rule at every account authentication/provisioning boundary.
- Keep the superadmin seed synthetic, fixed, and separate from any production identity.

**Non-Goals:**

- Add role-based authorization, an admin UI, a real production superadmin login, email verification,
  or a user profile-editing flow.
- Change the managed identity provider or workspace/job ownership model.

## Decisions

### Persist global role separately from workspace membership

Add `users.role` with the allowed values `user` and `superadmin`. A follow-up Alembic migration
after `0002_add_auth_tenancy` adds the column as non-null with a database default of `user` and a
constraint limiting stored values to the two supported roles. Existing accounts become `user`;
the user model and account context expose the role for auth responses. The workspace-membership
`role` remains `owner` and is not changed.

An application role is stored rather than derived from email. Only the fixed development seed
definition for the superadmin identity sets `superadmin`; all OIDC-provisioned identities default
to `user`, even if they present the same email address.

Alternative considered: reuse `workspace_members.role`. That would conflate global account
identity with workspace authority and would make the superadmin role depend on membership rows.

### Enforce a single normalized email domain at authentication boundaries

Use one validation helper for OIDC account provisioning and seed-account definitions. Trim outer
whitespace, require a non-empty local part and domain, and compare the domain exactly to
`yopmail.com` with case-insensitive comparison; do not use a suffix match. Store the trimmed
address with the domain canonicalized to lowercase. Validate returning identities before accepting
them, then update their stored email only after the new address passes validation. Session
resolution also rejects accounts whose stored email is missing or outside the allowed domain, so
sessions created before rollout cannot bypass the policy.

The policy does not infer a role from the email address. A disallowed identity is rejected before
provisioning or session creation, with no partial account/workspace records.

Alternative considered: enforce the rule only in the web form or quick-login list. That would not
cover OIDC identities or returning sessions and would not establish a backend boundary.

### Extend the fixed quick-login seed data

Keep the existing `demo` account as the default quick login and retain the other fixed seed keys.
Change each seed email to `@yopmail.com` and add a fixed `superadmin` seed with email
`superadmin@yopmail.com` and its own deterministic user/workspace IDs. Make seed role part of the
trusted seed definition, not input accepted from the client. When an existing seeded user is found,
the seeder updates its email and role from that fixed definition so old local databases converge
without duplicate accounts.

The account-list route remains `GET /api/auth/dev/accounts` with status `200` and the existing
`{"accounts":[...]}` shape; it lists the additional fixed account and each listed email uses the
allowed domain. The existing `POST /api/auth/dev/quick-login` remains `200` on success, `403` for
disallowed origin, and `404` when disabled or given an unknown seed key. Its existing response
shape gains `user.role`. The existing `GET /api/auth/me` remains `200` for a valid session and
`401` for no valid session; its `user` object gains `role`. No routes are added.

Alternative considered: change the default quick-login to superadmin. Keeping `demo` as default
preserves current local behavior and ensures admin identity is an explicit selection.

### Keep the role informational

Return the role in auth payloads and TypeScript auth types, but do not alter any page controls,
authorization dependency, or job access rule. The superadmin can access only its own workspace,
like any other account, until a separately reviewed change defines admin powers.

Alternative considered: grant platform-wide access immediately. That would contradict the
confirmed role-only scope and bypass current workspace isolation.

## Risks / Trade-offs

- [Existing sessions belong to accounts with non-yopmail email] → Reject those sessions during
  resolution; retain rows and allow a later successful identity login with an allowed address to
  update the profile before issuing a new session.
- [A refactor accidentally assigns superadmin from the email string] → Assign role only from the
  predefined synthetic seed record and test a different identity using the same address.
- [Seed email changes break local account fixtures] → Update the existing deterministic seed row
  in place and update focused API/frontend tests; do not create duplicate identities.
- [Consumers assume an exact current-account response shape] → Add `user.role` as an additive field
  and retain all existing fields and status codes.

## Migration Plan

1. Complete `add-saas-auth-tenancy` first, including its `0002_add_auth_tenancy` migration and
   account/session flow.
2. Deploy the additive role migration. Existing users receive `role=user`; no jobs, workspaces, or
   sessions are deleted.
3. Deploy backend email enforcement and updated seed definitions. Existing sessions with invalid
   stored emails stop authenticating; a returning OIDC identity can resume only after presenting an
   allowed address.
4. Deploy the additive auth response field and frontend type updates with the backend.
5. Verify migrations, email-domain edge cases, seed idempotency, same-email role isolation,
   workspace isolation for superadmin, auth API tests, and frontend tests/build.

Rollback by redeploying the prior application and downgrading the role migration only if no
superadmin role data needs to be retained. The migration is additive; account, workspace, job, and
media data remain intact.
