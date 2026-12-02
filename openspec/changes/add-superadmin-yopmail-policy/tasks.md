# Tasks

## 1. Persist the global account role

- [ ] 1.1 Confirm `add-saas-auth-tenancy` has completed its user/session schema and auth flow before
  starting this follow-up; verify the prerequisite migration and focused auth tests pass.
- [ ] 1.2 Add the global user role to the FastAPI model and an Alembic migration after
  `0002_add_auth_tenancy`, defaulting existing and new accounts to `user`; verify upgrade,
  downgrade, allowed role values, and existing-row preservation with migration tests.
- [ ] 1.3 Add the role to the authenticated account context and type-safe auth response model;
  verify the project type checks and focused auth tests pass.

## 2. Enforce the account email policy

- [ ] 2.1 Add shared email normalization and exact `yopmail.com` domain validation to account
  provisioning and returning-identity authentication; verify tests accept case-insensitive
  `@yopmail.com` and reject missing, malformed, lookalike, and other-domain addresses without
  creating a session or partial account.
- [ ] 2.2 Enforce the domain policy when resolving existing sessions; verify sessions for users
  with missing or disallowed stored emails are rejected and a later valid identity update can
  authenticate.

## 3. Add the built-in superadmin seed

- [ ] 3.1 Update every fixed quick-login seed to use `@yopmail.com` and add a deterministic
  `superadmin@yopmail.com` seed with role `superadmin`; verify repeated seeding updates existing
  seed records without duplicates and every listed seed email passes the domain policy.
- [ ] 3.2 Ensure only the fixed synthetic superadmin identity receives the role, independent of
  email address; verify a different identity using `superadmin@yopmail.com` remains `user` and
  cannot access another workspace's jobs.

## 4. Expose the role through existing auth responses

- [ ] 4.1 Add `user.role` to successful `GET /api/auth/me` and `POST /api/auth/dev/quick-login`
  responses without changing existing fields or status codes; verify API tests cover ordinary,
  superadmin, anonymous, disabled, and unknown-seed responses.
- [ ] 4.2 Keep the existing default quick-login account and account-list structure, include the
  superadmin seed, and update web auth types/tests to consume the role without adding role-based
  controls; verify the focused frontend tests pass.

## 5. Integration verification

- [ ] 5.1 Run the FastAPI migration/auth/tenancy tests and full `pytest`; verify no regression in
  job ownership or existing auth behavior.
- [ ] 5.2 Run web `npm test`, `npm run lint`, `npm run build`, and `npx playwright test`; verify the
  additive auth response field does not change existing studio behavior or appearance.
- [ ] 5.3 Run `openspec validate add-superadmin-yopmail-policy --strict` and
  `openspec validate --all --strict`; verify all change artifacts and scenarios validate.

## Workflow follow-up

- Do not add any superadmin authorization powers without a separate reviewed change and explicit
  requirements.
- Do not archive this change before the prerequisite `add-saas-auth-tenancy` account/session
  implementation is complete and the integration checks above pass.
