# Spec Delta

## ADDED Requirements

### Requirement: Health reports database status
`GET /api/health` SHALL return `200` with `{"status": "ok", "database": "ok"}` when the job database answers a query, and `503` with `{"status": "degraded", "database": "unavailable"}` when it does not, without including connection credentials.

#### Scenario: Database reachable
- **WHEN** the database is running and a client requests `/api/health`
- **THEN** the response is `200` with `database` set to `ok`

#### Scenario: Database stops while serving
- **WHEN** the database container is stopped after the backend started and a client requests `/api/health`
- **THEN** the response is `503` with `database` set to `unavailable` and no password in the body
