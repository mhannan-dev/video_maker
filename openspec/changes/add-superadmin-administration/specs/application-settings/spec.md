# Spec Delta

## Purpose

Let the local/test superadmin manage consistent application defaults and provider credentials
without disclosing secrets or changing already-running video jobs.

## ADDED Requirements

### Requirement: Manage validated pipeline defaults
The system SHALL provide superadmin-only read/update/reset operations for supported pipeline
defaults. Updates SHALL use the pipeline's type, range and enum validation, reject unknown or
infrastructure fields, and persist atomically. Persisted overrides SHALL take precedence over
startup defaults, and explicit per-job options SHALL take precedence over those overrides.

#### Scenario: Change defaults for future jobs
- **WHEN** a superadmin saves valid language, rendering, voice or retention defaults
- **THEN** subsequent options/status reads and future job configuration use the saved values

#### Scenario: Reject an invalid update
- **WHEN** an update contains an invalid value or unsupported field
- **THEN** it returns `422` without partially changing the saved settings

#### Scenario: Reset a default
- **WHEN** a superadmin explicitly resets a setting
- **THEN** its stored override is removed and the startup default becomes effective again

### Requirement: Keep provider credentials write-only
The system SHALL allow a superadmin to replace or clear supported provider API keys without
returning their plaintext. Saved credentials SHALL use authenticated encryption with a master key
supplied outside the database. Responses SHALL report only whether each credential is configured.
Missing or invalid encryption configuration SHALL prevent saving credentials without exposing values.

#### Scenario: Save a provider key
- **WHEN** a superadmin saves a provider API key with valid encryption configuration
- **THEN** storage contains ciphertext, subsequent jobs can use the key, and the response exposes
  only its configured state

#### Scenario: Read settings or audit history
- **WHEN** a superadmin reads settings, audit history, an error response or application logs
- **THEN** no provider key, encryption key, database credential or session token is disclosed

#### Scenario: Explicitly clear a credential
- **WHEN** a superadmin explicitly clears a provider key
- **THEN** the effective credential becomes unconfigured, including when a startup key exists

#### Scenario: Cannot encrypt
- **WHEN** a credential update is attempted without valid encryption configuration
- **THEN** it returns `503` and no plaintext credential is persisted

### Requirement: Apply settings consistently to video execution
The API and worker SHALL share effective application settings. Each job SHALL retain its resolved
public options, and a running subprocess SHALL retain its start-time provider configuration.
Credential changes SHALL affect subsequent subprocess starts, including resumed jobs, without
placing secrets in job JSON, command-line arguments, logs or downloadable artifacts.

#### Scenario: Update during a render
- **WHEN** a superadmin changes settings while a job is running
- **THEN** the running render is unaffected and a later subprocess uses the updated provider configuration

#### Scenario: Per-job options override defaults
- **WHEN** a new job explicitly requests an allowed option different from the application default
- **THEN** the job preserves that explicit option while inheriting other current defaults

### Requirement: Keep administration settings access guarded
The settings endpoints SHALL apply the same local/test, current-role, session, origin and CSRF
checks as other administration endpoints. Database URLs, bind addresses, cookie/auth guards,
filesystem roots and the encryption master key SHALL NOT be editable through these endpoints.

#### Scenario: Ordinary user edits settings
- **WHEN** an ordinary account attempts a settings mutation
- **THEN** the response is `403` and settings remain unchanged

#### Scenario: Try to weaken the guard
- **WHEN** a superadmin submits a bind address, auth guard or filesystem-root setting
- **THEN** the request returns `422` and the guard and filesystem boundary remain unchanged
