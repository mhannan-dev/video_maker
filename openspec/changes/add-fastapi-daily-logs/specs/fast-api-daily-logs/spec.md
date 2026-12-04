# Spec Delta

## Purpose

Provides durable, date-organized operational logs for the FastAPI service and video pipeline, with bounded retention and the same secret protection used by console logs.

## ADDED Requirements

### Requirement: Daily log files
The FastAPI service and pipeline SHALL write operational log records to a date-based daily log file under `fast_api/logs/` while retaining console output.

#### Scenario: Service or pipeline emits a log record
- **WHEN** the FastAPI service or pipeline emits a record at or above the configured log level
- **THEN** the record is written to that day's file and the existing console channel remains available

#### Scenario: Date changes
- **WHEN** the local calendar date changes while the process remains running
- **THEN** subsequent records are written to a new file for that date

### Requirement: Log retention
The logging system SHALL remove expired daily log files according to the configured retention window and SHALL NOT delete unrelated files in the log directory.

#### Scenario: Retention cleanup runs
- **WHEN** a daily logging handler is initialized
- **THEN** log files older than the configured number of days are removed and current or recent logs are kept

### Requirement: Secret-safe logs
The daily file channel SHALL apply the existing secret-redaction behavior to messages and exception details before writing records.

#### Scenario: A configured secret appears in a record
- **WHEN** a configured provider or database secret is included in a log message or exception
- **THEN** the stored log record contains a redaction marker instead of the secret value

### Requirement: Logging failure isolation
Failure to create or write the daily log file SHALL NOT prevent the FastAPI service or pipeline from continuing to use console logging.

#### Scenario: Log directory is unavailable
- **WHEN** the daily file handler cannot be initialized or written
- **THEN** the service or pipeline continues with console logging and reports a safe diagnostic without exposing secrets
