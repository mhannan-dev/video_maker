# Proposal

## Why

FastAPI currently relies on console output and in-memory/test log capture, making it difficult to inspect what happened across restarts or review a particular day’s pipeline and API activity. A daily log channel, similar to Laravel’s `daily` channel, will retain useful operational history while keeping secrets masked and old log files bounded.

## What Changes

- Add daily rotating file logging for the active FastAPI app and pipeline, writing under `fast_api/logs/` with date-based filenames.
- Keep console logging available and ensure both channels apply the existing secret-redaction filter.
- Define a configurable retention window and safe behavior when the log directory cannot be written.
- Ignore generated log files so operational logs are not committed.

## Capabilities

### New Capabilities

- `fast-api-daily-logs`: Daily log files, retention, console compatibility, and secret redaction for FastAPI and its pipeline.

### Modified Capabilities

None.

## Impact

- Affects `fast_api/` logging configuration, app startup, pipeline CLI setup, and tests; updates the root `.gitignore` and `fast_api/README.md`.
- No HTTP routes, database schema, or web behavior change. `rust_api/` and `laravel_rust_api/` remain untouched.
