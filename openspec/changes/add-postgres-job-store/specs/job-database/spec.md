# Spec Delta

## Purpose

Provides the local PostgreSQL database that stores video job records: running it in Docker, connecting to it, keeping its schema up to date, and failing clearly when it is not available.

## ADDED Requirements

### Requirement: Local database in Docker
The project SHALL provide a Docker Compose definition at the repository root with one PostgreSQL service whose data is kept in a named volume and which is published only on `127.0.0.1` on a configurable host port (default `55432`).

#### Scenario: Start the database
- **WHEN** the user runs `docker compose up -d db` from the repository root
- **THEN** a PostgreSQL server becomes reachable on `127.0.0.1:55432` and reports healthy

#### Scenario: Data survives container restart
- **WHEN** jobs exist and the database container is stopped and started again
- **THEN** the same jobs are still listed by the API

### Requirement: Connection configuration
The backend SHALL read the database connection from `DATABASE_URL`, or build it from `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and `DB_PORT` in the root `.env`, and SHALL never include the password in logs, errors or API responses.

#### Scenario: Password not exposed
- **WHEN** the backend fails to connect because the password is wrong
- **THEN** the error message names the host and database but does not contain the password

### Requirement: Schema versioning
The backend SHALL apply any pending database schema migrations at startup before serving requests, and SHALL refuse to start when the database schema is newer than the code supports.

#### Scenario: Fresh database
- **WHEN** the backend starts against an empty database
- **THEN** the job tables are created and the backend serves requests

#### Scenario: Already up to date
- **WHEN** the backend starts against a database at the current schema version
- **THEN** no schema change is made

### Requirement: Database unavailable
The backend SHALL fail to start, with a message naming the database address and the command to start it, when the database cannot be reached within 30 seconds; it SHALL NOT fall back to file-based job records.

#### Scenario: Docker not running
- **WHEN** the backend starts while the database container is not running
- **THEN** startup fails with a message that includes `docker compose up -d db`

### Requirement: Launcher starts the database
`.\run.ps1` in web mode SHALL start the database container if it is not running and wait until it reports healthy before starting the backend; `.\run.ps1 cli` SHALL NOT require Docker or the database.

#### Scenario: Web studio start
- **WHEN** the user runs `.\run.ps1` with Docker Desktop running and the database stopped
- **THEN** the database is started, becomes healthy, and then the studio starts

#### Scenario: Docker Desktop not running
- **WHEN** the user runs `.\run.ps1` and the Docker engine is not available
- **THEN** the launcher stops with a message asking to start Docker Desktop

#### Scenario: CLI without Docker
- **WHEN** the user runs `.\run.ps1 cli "black holes"` with Docker stopped
- **THEN** the video is generated as before
