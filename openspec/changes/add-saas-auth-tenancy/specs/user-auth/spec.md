# Spec Delta

## Purpose

Provides account creation, secure sign-in and sign-out, browser sessions, and the authentication boundary that protects the hosted web studio.

## ADDED Requirements

### Requirement: Account registration

The system SHALL let a visitor register with an email address and password. It SHALL normalize the email for uniqueness, reject an invalid or already-used email with a safe validation error, and reject passwords shorter than 12 or longer than 128 characters.

#### Scenario: New account
- **WHEN** a visitor registers with a valid unused email and a 12-character password
- **THEN** the account is created and the visitor is signed in

#### Scenario: Duplicate email
- **WHEN** a visitor registers with an email that already exists ignoring case
- **THEN** the request is rejected and no second account is created

#### Scenario: Weak password
- **WHEN** a visitor registers with an 11-character password
- **THEN** the request is rejected and no account is created

### Requirement: Password storage

The system SHALL store only a memory-hard password hash and SHALL never store, log, or return a plaintext password or password hash.

#### Scenario: Password is not stored in plaintext
- **WHEN** an account is created with password `correct horse battery staple`
- **THEN** the stored credential is an Argon2id hash and the plaintext value appears in no database column, log line, or API response

### Requirement: Sign in and generic failure

The system SHALL authenticate an existing account by email and password. A valid pair SHALL create a session; an unknown email or wrong password SHALL return the same generic authentication error and SHALL NOT reveal whether the account exists.

#### Scenario: Valid credentials
- **WHEN** an existing account signs in with the correct email and password
- **THEN** a session is created and the account is returned

#### Scenario: Unknown or wrong password
- **WHEN** sign-in uses an unknown email or a wrong password
- **THEN** the response is the same generic `401` error in both cases

### Requirement: Server-side session lifecycle

The system SHALL use a server-side session referenced by a random cookie value. The stored value SHALL be a hash of the cookie token, sessions SHALL expire, and sign-out SHALL revoke the current session. Session cookies SHALL be `HttpOnly` and `SameSite=Lax`, and SHALL require HTTPS outside explicit local development.

#### Scenario: Session cookie
- **WHEN** an account signs in
- **THEN** the response sets an `HttpOnly`, `SameSite=Lax` session cookie and the raw token is not stored in the database

#### Scenario: Sign out
- **WHEN** a signed-in account signs out
- **THEN** the current session is revoked, the cookie is cleared, and later requests with the old cookie return `401`

#### Scenario: Expired session
- **WHEN** a request uses a session past its expiry
- **THEN** the request returns `401` and no protected resource is returned

### Requirement: CSRF protection

The system SHALL reject state-changing authenticated requests that do not carry a valid CSRF token bound to the current session. Safe read requests SHALL NOT require a CSRF token.

#### Scenario: Missing CSRF token
- **WHEN** a signed-in client sends a state-changing request without the session's CSRF token
- **THEN** the request is rejected with `403` and no state changes

#### Scenario: Safe read
- **WHEN** a signed-in client reads its account or job list
- **THEN** the request succeeds without a CSRF token

### Requirement: Authentication endpoints and current account

The system SHALL expose registration, sign-in, sign-out, and current-account endpoints. The current-account endpoint SHALL return the signed-in account and active workspace, and SHALL return `401` when there is no valid session. It SHALL NOT require a CSRF token, because it is a safe read and is how the client obtains the token.

#### Scenario: Current account
- **WHEN** a signed-in client asks for the current account
- **THEN** the response contains the account email, active workspace ID, and CSRF token and contains no password hash or session token

#### Scenario: Anonymous current account
- **WHEN** an anonymous client asks for the current account
- **THEN** the response is `401`

### Requirement: Sign-in throttling

The system SHALL throttle repeated failed sign-in attempts per normalized email and client address. Throttled attempts SHALL return `429`; a successful sign-in SHALL clear the failure count for that account and address.

#### Scenario: Repeated failures
- **WHEN** the same email and client address fail sign-in five times within the throttle window
- **THEN** further attempts in that window return `429` even if the next password is correct

#### Scenario: Many emails from one address
- **WHEN** one client address fails sign-in 20 times within the throttle window across any emails
- **THEN** further attempts from that address in that window return `429`

#### Scenario: Successful sign-in clears the counter
- **WHEN** a client with fewer than the limit of failures signs in successfully
- **THEN** its failure count is cleared

### Requirement: Browser authentication experience

The web studio SHALL provide sign-in and registration screens, show the signed-in account, and offer sign-out. A visitor without a valid session SHALL be redirected to sign-in instead of seeing job data, and a `401` from a protected request SHALL return the browser to sign-in.

#### Scenario: Anonymous visitor
- **WHEN** an anonymous visitor opens the studio
- **THEN** the browser shows sign-in and makes no job request that renders protected data

#### Scenario: Session expires during use
- **WHEN** a protected API request returns `401`
- **THEN** the browser redirects to sign-in and does not report a backend outage

#### Scenario: Sign out from the studio
- **WHEN** the signed-in user chooses sign-out
- **THEN** the session ends and the studio returns to sign-in
