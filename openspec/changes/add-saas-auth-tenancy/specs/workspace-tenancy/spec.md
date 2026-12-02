# Spec Delta

## Purpose

Defines personal workspace ownership and the tenant boundary that prevents one account from reading, changing, or downloading another account's jobs, logs, sources, or media.

## ADDED Requirements

### Requirement: Personal workspace provisioning

The system SHALL create exactly one personal workspace and one owner membership for each new account in the same transaction that creates the account. A failed account creation SHALL leave no workspace or membership behind.

#### Scenario: New account gets a workspace
- **WHEN** an account is created
- **THEN** it has one personal workspace and is the owner of that workspace

#### Scenario: Failed account creation
- **WHEN** account creation fails validation or uniqueness
- **THEN** no workspace or membership row remains

### Requirement: Session-selected workspace

The system SHALL derive the active workspace from the authenticated session. It SHALL NOT trust a workspace ID, owner ID, or account ID supplied by the client for authorization.

#### Scenario: Client supplies another workspace ID
- **WHEN** a signed-in client sends requests naming a workspace it does not belong to
- **THEN** the supplied ID is ignored for authorization, the request acts only on the active workspace, and no resource from the named workspace is returned or changed

#### Scenario: Personal workspace is active
- **WHEN** a signed-in account makes a protected request
- **THEN** the active workspace is that account's personal workspace

### Requirement: Workspace-owned job creation

Every job created through the authenticated web API SHALL be owned by the active workspace. The owner SHALL be recorded before the job becomes visible or runnable.

#### Scenario: Create job
- **WHEN** a signed-in account creates a video job
- **THEN** the job is owned by that account's active workspace and appears only there

#### Scenario: Missing workspace context
- **WHEN** a job creation request cannot resolve an active workspace
- **THEN** the request is rejected and no job is created

### Requirement: Tenant-scoped job listing and detail

The system SHALL return only jobs owned by the active workspace in job listings, and SHALL return a job's detail only when it belongs to the active workspace. A job ID owned by another workspace SHALL be indistinguishable from a missing job.

#### Scenario: List is scoped
- **WHEN** two workspaces own different jobs and one account lists jobs
- **THEN** the response contains only that account's workspace jobs

#### Scenario: Guessed job ID
- **WHEN** a signed-in account requests another workspace's job ID
- **THEN** the response is `404` with no job data

### Requirement: Tenant-scoped job actions and media

Cancel, resume, sources, logs, video playback, and video download SHALL be allowed only for jobs owned by the active workspace. A cross-workspace request SHALL return `404` and SHALL NOT change job state, expose log lines, or stream any bytes.

#### Scenario: Cross-tenant cancel
- **WHEN** an account tries to cancel another workspace's job
- **THEN** the response is `404` and the target job is unchanged

#### Scenario: Cross-tenant media
- **WHEN** an account requests another workspace's video or source records, including with a valid range request or download flag
- **THEN** the response is `404` and no media or source data is returned

#### Scenario: Owned media
- **WHEN** an account requests media for a finished job in its workspace
- **THEN** playback and download behave as before

### Requirement: Future job subresources inherit the boundary

Every job subresource added later, including clip review, candidate search, clip swap, and approval, SHALL use the same workspace authorization boundary and SHALL expose or change only jobs owned by the active workspace.

#### Scenario: Review route from another workspace
- **WHEN** a signed-in account requests or changes a review subresource for another workspace's job
- **THEN** the response is `404` and the job is unchanged

### Requirement: Legacy and CLI jobs stay unowned

Existing jobs and jobs created by the CLI SHALL keep `workspace_id` unset unless an operator explicitly assigns them. They SHALL be retained on disk and in the database, SHALL be invisible through tenant APIs, and SHALL NOT be assigned to an account automatically.

#### Scenario: Existing jobs after migration
- **WHEN** the migration runs against a database containing jobs
- **THEN** every existing job is preserved with no workspace owner

#### Scenario: Tenant listing hides legacy jobs
- **WHEN** a signed-in account lists jobs after migration
- **THEN** unowned legacy and CLI jobs do not appear

#### Scenario: CLI still runs
- **WHEN** the CLI creates or resumes a video without the web API or database
- **THEN** the existing CLI workflow still succeeds

### Requirement: Operator assignment of unowned jobs

The system SHALL provide an operator-only command that lists unowned jobs and assigns selected jobs to an explicitly named workspace. It SHALL require explicit identification of the jobs and workspace and SHALL NOT assign any job automatically.

#### Scenario: Operator assigns a job
- **WHEN** an operator runs the command with an existing unowned job ID and an existing workspace ID
- **THEN** that job becomes owned by the workspace and appears in its listings

#### Scenario: Ambiguous or missing target
- **WHEN** the command is run without explicit job and workspace identifiers, or with an unknown identifier
- **THEN** it changes no ownership and reports the problem

### Requirement: Migration preserves data

The schema migration SHALL add workspace ownership without deleting or rewriting existing job, source, workspace-file, or media data. It SHALL be safe to apply before any account or workspace exists.

#### Scenario: Empty database
- **WHEN** the migration runs against an empty database
- **THEN** the auth and tenancy tables are created and the backend can start

#### Scenario: Database with jobs
- **WHEN** the migration runs against a database with jobs and sources
- **THEN** all rows remain present and source records stay attached to their jobs
