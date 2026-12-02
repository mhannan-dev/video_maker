# Spec Delta

## Purpose

Allow a local/test superadmin to manage the video-maker application across accounts and workspaces
through authenticated, auditable administration operations.

## ADDED Requirements

### Requirement: Local administration authorization
The system SHALL expose administration only when guarded local/test quick-login is enabled on
loopback. Each administration request SHALL require a valid session for an enabled user whose
current persisted role is `superadmin`. Every mutation SHALL also require the existing origin and
CSRF checks. Production and disabled administration routes SHALL return `404`.

#### Scenario: Superadmin manages another workspace
- **WHEN** an enabled superadmin with a valid session calls an admin endpoint in local/test mode
- **THEN** the endpoint permits its documented platform-wide operation without requiring membership
  in the target workspace

#### Scenario: Ordinary or anonymous caller
- **WHEN** an ordinary user or an anonymous caller calls an enabled administration endpoint
- **THEN** the response is respectively `403` or `401`, with no target data disclosed or changed

#### Scenario: Invalid CSRF or origin
- **WHEN** a superadmin submits an administrative mutation without valid CSRF and origin proofs
- **THEN** the request returns `403` without changing application state

#### Scenario: Production or remote request
- **WHEN** an administration route is requested in production, with quick-login disabled, or from
  a non-loopback client
- **THEN** the response is `404` and no administrative operation occurs

### Requirement: Protect the built-in superadmin
The system SHALL retain exactly one built-in development superadmin identity with email
`superadmin@yopmail.com`. Its identity SHALL be fixed independently of email matching. Management
operations SHALL NOT delete, disable, demote, or remove the required workspace access of that
identity. Other accounts SHALL gain superadmin only through an explicit authorized role grant.

#### Scenario: Protected account mutation
- **WHEN** an administrator attempts to delete, disable, demote, or remove the required workspace
  access of the built-in superadmin
- **THEN** the operation returns `409` and the account remains usable

#### Scenario: Email does not grant administration
- **WHEN** a different identity has email `superadmin@yopmail.com` without an explicit role grant
- **THEN** its role remains `user` and administrative access returns `403`

#### Scenario: Role grant survives sign-in
- **WHEN** an administrator grants a non-built-in account the superadmin role and that development
  account signs in again
- **THEN** its authorized role persists without creating another user or workspace

### Requirement: Manage users and sessions
The system SHALL let a superadmin list registered users, view their memberships, edit their
display name, allowed-domain email, role and enabled state, revoke their sessions, and delete
unprotected accounts. Disabling, deleting, or demoting an account SHALL immediately invalidate its
administrative authority. Deleting an account SHALL preserve its workspaces and jobs for reassignment.

#### Scenario: Disable an ordinary account
- **WHEN** a superadmin disables an ordinary account
- **THEN** its existing sessions stop authenticating, and quick-login does not silently re-enable it

#### Scenario: Revoke a role with an existing session
- **WHEN** a superadmin demotes another administrator with an existing session
- **THEN** that session cannot authorize its next admin request

#### Scenario: Delete without erasing workspace data
- **WHEN** a superadmin deletes an unprotected registered account
- **THEN** its sessions and memberships are removed while workspace and video-job data remain

### Requirement: Manage all workspaces and jobs
The system SHALL let a superadmin create, list, inspect, rename and delete workspaces, manage
memberships, and create, inspect, assign, cancel, resume and delete video jobs across all workspaces,
including unassigned jobs. Existing job transition rules SHALL apply. A running job or nonempty
workspace SHALL NOT be deleted; it SHALL return `409` until its conflicting resources are resolved.

#### Scenario: Operate on a foreign or unassigned job
- **WHEN** a superadmin inspects a job outside its own workspace or with no assigned workspace
- **THEN** the admin endpoint returns that job, its scrubbed logs, sources and available media

#### Scenario: Cancel or resume a job
- **WHEN** a superadmin requests cancellation or resumption through an admin endpoint
- **THEN** the existing worker transition is used, or `409` is returned for an invalid transition

#### Scenario: Unsafe deletion
- **WHEN** a superadmin tries to delete a running job or a nonempty workspace
- **THEN** the response is `409` without removing its data

#### Scenario: Ordinary tenant routes stay scoped
- **WHEN** any account requests a foreign job through an ordinary studio endpoint
- **THEN** the existing workspace authorization rules still apply; global access requires an
  explicitly authorized admin endpoint

### Requirement: Manage application media and audio
The system SHALL let a superadmin list, preview, import, edit attribution metadata and delete
managed media/audio assets using server-issued identifiers. It SHALL preserve upload, licensing
and range-download rules, reject traversal or symlink escapes, and refuse deletion of an asset
referenced by a queued or running job with `409`.

#### Scenario: Import and preview music
- **WHEN** a superadmin imports a valid MP3 with required attribution
- **THEN** the track becomes available in the shared audio library and can be previewed by asset ID

#### Scenario: Refuse an escaping path
- **WHEN** an admin asset request contains a traversal identifier or resolves outside a managed root
- **THEN** the request is refused without reading or deleting the outside file

#### Scenario: Keep an active job's asset
- **WHEN** a superadmin tries to delete an asset referenced by a queued or running job
- **THEN** the response is `409` and the asset remains intact

### Requirement: Audit administrative changes
The system SHALL record successful administrative mutations with actor ID, action, target ID,
outcome and timestamp. It SHALL expose a paginated, read-only audit history to superadmins.
Audit entries SHALL omit credentials, session/CSRF values, request bodies and media bytes.
Administrative database changes SHALL fail without partial changes if their audit write fails.

#### Scenario: Audit a role or settings change
- **WHEN** a superadmin successfully changes a role or application setting
- **THEN** the audit history identifies the actor, action and target without recording secret values

#### Scenario: Audit persistence failure
- **WHEN** a database-backed administrative mutation cannot persist its audit entry
- **THEN** the operation fails and its database changes are rolled back

### Requirement: Provide a superadmin panel
The web studio SHALL provide an admin panel for users/roles, workspaces/memberships, all jobs,
media/audio assets, settings and audit history. It SHALL show the entry only to superadmins,
handle direct unauthorized navigation, require confirmation for destructive actions, and refresh
affected views after successful operations.

#### Scenario: Open administration
- **WHEN** the built-in superadmin signs in through enabled local/test quick-login
- **THEN** the studio shows the admin entry and the account can operate all administration sections

#### Scenario: Ordinary user navigates directly
- **WHEN** an ordinary user navigates directly to an admin page
- **THEN** the page shows an access-denied state without rendering administrative data
