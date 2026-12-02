# Spec Delta

## Purpose

Provides managed OIDC sign-in, first-login account provisioning, secure application sessions, and the authentication boundary that protects the hosted web studio.

## ADDED Requirements

### Requirement: OIDC sign-in and account provisioning

The system SHALL authenticate through one operator-configured managed OIDC provider using authorization code flow with PKCE. It SHALL identify accounts by the validated issuer and subject, and SHALL create the account, personal workspace, and owner membership atomically on first successful sign-in.

#### Scenario: First successful sign-in
- **WHEN** a visitor completes a valid OIDC flow for an identity not previously seen
- **THEN** exactly one account and personal workspace are created and an application session is established

#### Scenario: Returning identity
- **WHEN** an existing OIDC identity completes a valid sign-in
- **THEN** the existing account and workspace are used without creating duplicates

#### Scenario: Provider failure
- **WHEN** the provider returns an error or the identity cannot be validated
- **THEN** no account, workspace, or application session is created

### Requirement: OIDC transaction and token validation

The system SHALL bind each OIDC callback to a short-lived, single-use state transaction and SHALL validate PKCE, nonce, signature, issuer, audience, and token expiry before accepting identity claims.

#### Scenario: Invalid or mismatched state
- **WHEN** a callback has missing, expired, replayed, or mismatched state or transaction cookie
- **THEN** it is rejected and no authenticated session is created

#### Scenario: Invalid ID token
- **WHEN** a callback contains an ID token with an invalid signature, issuer, audience, nonce, or expiry
- **THEN** it is rejected and no account or session is created

#### Scenario: Callback replay
- **WHEN** a valid callback transaction is submitted a second time
- **THEN** the second request is rejected

### Requirement: Identity and provider-token privacy

The system SHALL use `(issuer, subject)` as the stable external identity and SHALL NOT automatically link accounts by email. It SHALL NOT persist provider access or refresh tokens, and SHALL NOT log or return provider secrets, authorization codes, ID tokens, or session tokens.

#### Scenario: Email matches a different identity
- **WHEN** a validated OIDC identity has an email matching another account but a different issuer or subject
- **THEN** the system does not link the identities by email

#### Scenario: Provider credentials stay private
- **WHEN** an OIDC flow succeeds or fails
- **THEN** provider secrets and token material are absent from API payloads and application logs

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

The system SHALL expose OIDC login-start and callback routes, sign-out, and a current-account endpoint. The current-account endpoint SHALL return the signed-in account and active workspace, and SHALL return `401` when there is no valid session. It SHALL NOT require a CSRF token, because it is a safe read and is how the client obtains the token. Callback redirects SHALL use only a safe relative return path.

#### Scenario: Current account
- **WHEN** a signed-in client asks for the current account
- **THEN** the response contains the account identity, active workspace ID, and CSRF token and contains no provider token or session token

#### Scenario: Anonymous current account
- **WHEN** an anonymous client asks for the current account
- **THEN** the response is `401`

### Requirement: OIDC login-start throttling

The system SHALL limit creation of OIDC login transactions to 20 per client address in a rolling 15-minute window and SHALL return `429` when the limit is exceeded. Credential-attempt throttling is delegated to the configured identity provider.

#### Scenario: Login starts exceed the limit
- **WHEN** a client address requests more than 20 new OIDC login transactions within 15 minutes
- **THEN** further login-start requests return `429` until the window allows another attempt

#### Scenario: Provider handles credential failures
- **WHEN** a user submits invalid credentials to the managed identity provider
- **THEN** the provider handles the credential failure and the application does not receive or store the user's password

### Requirement: Browser authentication experience

The web studio SHALL provide a sign-in screen that starts the configured provider flow, show the signed-in account, and offer sign-out. A visitor without a valid session SHALL be redirected to sign-in instead of seeing job data, and a `401` from a protected request SHALL return the browser to sign-in.

#### Scenario: Anonymous visitor
- **WHEN** an anonymous visitor opens the studio
- **THEN** the browser shows a provider sign-in action and makes no job request that renders protected data

#### Scenario: Session expires during use
- **WHEN** a protected API request returns `401`
- **THEN** the browser redirects to sign-in and does not report a backend outage

#### Scenario: Sign out from the studio
- **WHEN** the signed-in user chooses sign-out
- **THEN** the session ends and the studio returns to sign-in

#### Scenario: Local sign-out leaves provider session
- **WHEN** a signed-in user signs out of the web studio
- **THEN** the application session is revoked even if the identity provider maintains its own browser session

### Requirement: Development-only quick login

The system SHALL provide an idempotent synthetic-user seeder and a quick-login route only when explicitly enabled in development or test on a loopback bind address. It SHALL use the normal application session and API authorization flow, and SHALL refuse to start if quick-login is enabled in production or on a non-loopback bind address.

#### Scenario: Enabled local quick login
- **WHEN** quick-login is enabled in development or test and the server binds to loopback
- **THEN** the quick-login route seeds or reuses only the synthetic identity and issues normal session and CSRF cookies

#### Scenario: Choose a seed account
- **WHEN** quick-login is enabled and a local client lists the seed accounts and signs in with one of their keys
- **THEN** the session belongs to that synthetic account and its own workspace, and a key that is not in the predefined list is rejected without seeding anything

#### Scenario: Disabled quick login
- **WHEN** quick-login is disabled
- **THEN** the quick-login route is unavailable and no synthetic identity is created

#### Scenario: Unsafe quick-login configuration
- **WHEN** quick-login is enabled in production or with a non-loopback bind address
- **THEN** application startup fails closed before serving requests

#### Scenario: Seeder runs repeatedly
- **WHEN** the developer seeder runs more than once
- **THEN** it reuses the same synthetic identity and personal workspace without creating duplicates
