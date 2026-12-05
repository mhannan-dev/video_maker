# Tasks

## 1. Logging configuration

- [x] 1.1 Add validated `LOG_LEVEL` and `LOG_RETENTION_DAYS` settings with documented defaults; verify config tests cover defaults, environment loading, and invalid values.
- [x] 1.2 Implement reusable daily file handler setup under `fast_api/logs/` with role-based filenames, date rollover, retention cleanup, UTF-8 formatting, and `SecretFilter`; verify unit tests for rollover, pruning, redaction, and handler failure fallback.

## 2. FastAPI and pipeline integration

- [x] 2.1 Attach the API daily handler during FastAPI startup after settings register secrets; verify API log records reach the expected daily file and existing app tests still pass.
- [x] 2.2 Attach the pipeline daily handler while preserving its console handler; verify CLI success/failure log contract tests and secret-redaction tests pass.
- [x] 2.3 Prevent duplicate handlers when app factories or CLI entrypoints are initialized repeatedly; verify repeated initialization writes each record once.

## 3. Documentation and integration verification

- [x] 3.1 Document log location, daily filename pattern, log-level/retention settings, and troubleshooting in `fast_api/README.md`; verify the documented defaults match configuration.
- [x] 3.2 Ignore generated `fast_api/logs/` files in Git; verify `git check-ignore fast_api/logs/api-YYYY-MM-DD.log` succeeds.
- [x] 3.3 Run FastAPI logging and app/CLI regression tests; verify the focused pytest command passes and `openspec validate add-fastapi-daily-logs --strict` succeeds.
