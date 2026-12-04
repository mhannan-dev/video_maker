# Design

## Context

The pipeline CLI currently attaches a redacting console handler for each run. The FastAPI app uses normal Python logging and does not configure a persistent file channel. Both live in `fast_api/`; run data and `.env` live at the repository root.

## Goals / Non-Goals

**Goals:**
- Provide a daily file per process role so API and pipeline activity can be reviewed separately.
- Keep log rotation and cleanup predictable without adding a third-party logging dependency.
- Reuse the existing secret filter and keep console diagnostics available.

**Non-Goals:**
- Add a web log viewer, remote log shipping, structured audit events, or change log content contracts.
- Change Rust or Laravel backends.

## Decisions

- Use Python's standard-library timed rotating file handler, with date suffixes and a configurable retention count. This avoids a new dependency and matches daily log-channel behavior.
- Write distinct `api-YYYY-MM-DD.log` and `pipeline-YYYY-MM-DD.log` files under `fast_api/logs/`. The API server and CLI run in separate processes, so separate role files avoid concurrent processes rotating the same file.
- Keep the existing console handler and formatter. Add the daily handler to the relevant logger setup and apply `SecretFilter` to both file and console channels.
- Configure file logs as UTF-8, include timestamps/level/logger names, and set the default level to INFO. Allow level and retention to be overridden through `LOG_LEVEL` and `LOG_RETENTION_DAYS`.
- Treat inability to initialize the file handler as a non-fatal logging configuration issue: retain console output and emit a safe warning. Do not log raw exception details from handler setup.
- Ignore `fast_api/logs/` in Git. Keep logs with the code directory as requested, not in the shared media/output data root.

## Risks / Trade-offs

- [Logs may contain sensitive context beyond registered provider secrets] → Apply the existing secret filter before writing and avoid adding request bodies or credential values to log messages.
- [Retention cleanup may remove files operators still need] → Make retention configurable and default it to 14 days.
- [A handler can miss a record if the process changes date during emission] → Use the standard midnight rotation boundary and test both rollover naming and retention behavior.

## Migration Plan

No data migration is needed. On startup, each process adds its daily file handler and can write to an existing `fast_api/logs/` directory. Rollback consists of removing the handler setup; existing log files can be retained or deleted manually.
