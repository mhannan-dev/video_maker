# Spec Delta

## Purpose

Defines which email identities may use the studio and how the built-in synthetic superadmin role
is represented without granting it additional capabilities.

## ADDED Requirements

### Requirement: Yopmail account email policy

The system SHALL accept an account only when it has a non-empty email address whose domain is
exactly `yopmail.com`, compared case-insensitively. It SHALL apply this policy to new and returning
authenticated identities before creating or accepting an account.

#### Scenario: Accept an address on the allowed domain
- **WHEN** an identity supplies a non-empty address ending in `@yopmail.com`, regardless of domain
  letter case
- **THEN** the identity may continue account provisioning or authentication

#### Scenario: Reject missing or other-domain email
- **WHEN** an identity has no email address or its domain is not exactly `yopmail.com`
- **THEN** the system rejects the identity without creating an account or session

#### Scenario: Reject a lookalike domain
- **WHEN** an identity supplies an address such as `person@yopmail.com.example`
- **THEN** the system rejects the identity

### Requirement: Global user role

Each account SHALL have a global role of `user` or `superadmin`, independent of its workspace
membership role. The current-account and quick-login responses SHALL return that role as
`user.role`.

#### Scenario: Ordinary account role
- **WHEN** a regular identity is provisioned or returned by an auth endpoint
- **THEN** its `user.role` is `user`

#### Scenario: Superadmin role response
- **WHEN** the built-in superadmin signs in or requests its current account
- **THEN** the auth response contains `user.role` equal to `superadmin`

### Requirement: Built-in development superadmin identity

The guarded local/test quick-login account list SHALL include exactly one built-in synthetic
superadmin identity with the email `superadmin@yopmail.com`. Its role SHALL be assigned only to
that fixed synthetic identity, never inferred from an email address.

#### Scenario: Sign in with the built-in superadmin
- **WHEN** local/test quick-login is enabled and a client selects the predefined superadmin account
- **THEN** the system signs in the fixed synthetic identity with `user.role` set to `superadmin`

#### Scenario: Email does not grant the role
- **WHEN** another identity uses the email `superadmin@yopmail.com`
- **THEN** that identity does not receive the `superadmin` role because of its email

#### Scenario: Seed email addresses follow the domain policy
- **WHEN** the system lists its built-in local/test quick-login accounts
- **THEN** every listed account email uses the `@yopmail.com` domain

### Requirement: Superadmin role has no additional capabilities

The `superadmin` role SHALL NOT bypass authentication, workspace membership, or resource ownership
checks in this change.

#### Scenario: Superadmin accesses an unowned or foreign job
- **WHEN** the built-in superadmin requests a job outside its active workspace
- **THEN** the request is denied under the same workspace authorization rules as for a `user`
