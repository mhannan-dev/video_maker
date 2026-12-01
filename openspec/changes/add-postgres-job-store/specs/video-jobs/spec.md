# Spec Delta

## MODIFIED Requirements

### Requirement: Create a job
The system SHALL create a job from a topic and options (duration, format, voice, BGM choice), give it a unique ID and its own run workspace in `assets/temp/`, record the job in the job database, and place it in the queue with status `queued`.

#### Scenario: Job created
- **WHEN** a job is submitted for "how volcanoes form" with duration 15 and format vertical
- **THEN** a new workspace exists and the job database holds a job with that workspace's ID, the topic, the options and status `queued`

### Requirement: Survive server restart
The system SHALL load all jobs from the job database at startup, and SHALL mark any job that was `queued` or `running` when the server stopped as `interrupted`.

#### Scenario: Restart during a run
- **WHEN** the server stops while a job is running and is started again
- **THEN** that job appears with status `interrupted` and can be resumed

### Requirement: Include command-line runs in history
The system SHALL add run workspaces that have no job database record (runs started from the CLI) to the job database as CLI entries whenever runs are listed or opened, with their status derived from which step outputs exist (`succeeded` when the video exists, otherwise `interrupted`), and SHALL allow resuming them when the topic can be read from their `script.json`.

#### Scenario: CLI run listed
- **WHEN** a run created by `python fast_api/main.py "black holes"` completed and the runs are listed
- **THEN** it appears in the history with status `succeeded` and its video available, and it is stored in the job database as a CLI entry

## ADDED Requirements

### Requirement: Import existing file-based jobs
The system SHALL import every workspace's `job.json` that has no matching job database record when the backend starts, keeping its status, steps, attempts, options and timestamps, and SHALL leave the `job.json` files unchanged. Running the import again SHALL NOT create duplicates or overwrite records already in the database.

#### Scenario: First start after upgrade
- **WHEN** the backend starts against an empty database and `assets/temp/` holds 8 workspaces with `job.json`
- **THEN** the job database holds those 8 jobs with their original statuses and the `job.json` files are unchanged

#### Scenario: Import is repeatable
- **WHEN** the backend is restarted after the import
- **THEN** the job count stays the same and jobs updated since the first import keep their newer state

### Requirement: Store clip sources with the job
The system SHALL store a job's clip source records in the job database once its B-roll step has completed, and the sources endpoint SHALL return them from the database; until then it SHALL return the records from the workspace's `sources.json` if present, otherwise an empty list.

#### Scenario: Sources after completion
- **WHEN** a job finishes and its `sources.json` is later deleted from the workspace
- **THEN** the job's sources are still returned from the database
