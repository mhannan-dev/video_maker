# Spec Delta

## Purpose

Runs video pipeline runs as managed background jobs so they can be queued, watched step by step, cancelled, resumed and listed later, including runs started from the command line.

## ADDED Requirements

### Requirement: Create a job
The system SHALL create a job from a topic and options (duration, format, voice, BGM choice), give it a unique ID and its own run workspace in `assets/temp/`, record the job in a `job.json` file in that workspace, and place it in the queue with status `queued`.

#### Scenario: Job created
- **WHEN** a job is submitted for "how volcanoes form" with duration 15 and format vertical
- **THEN** a new workspace exists containing `job.json` with the topic, options and status `queued`

### Requirement: Run one job at a time in submission order
The system SHALL run at most one job at a time, starting queued jobs in the order they were submitted.

#### Scenario: Second job waits
- **WHEN** two jobs are submitted while none is running
- **THEN** the first job becomes `running` and the second stays `queued` until the first ends

### Requirement: Job status lifecycle
A job's status SHALL be one of `queued`, `running`, `succeeded`, `failed`, `cancelled` or `interrupted`, and the system SHALL record the start and end time of each run attempt.

#### Scenario: Successful job
- **WHEN** a running job's pipeline completes and produces a video
- **THEN** its status becomes `succeeded` and it records the output video file name

#### Scenario: Failed job
- **WHEN** a running job's pipeline exits with an error
- **THEN** its status becomes `failed` and it records the failed step and an error message with secrets redacted

### Requirement: Step progress
The system SHALL track, for each job, the state of each pipeline step (`script`, `broll`, `voiceover`, `subtitles`, `render`) as `pending`, `running`, `done`, `skipped` or `failed`, updated while the job runs.

#### Scenario: Progress during a run
- **WHEN** a job has finished the script and B-roll steps and is generating the voiceover
- **THEN** the job shows `script` and `broll` as `done`, `voiceover` as `running`, and the rest as `pending`

### Requirement: Keep the job log
The system SHALL save the pipeline's log output for each job to `job.log` in its workspace, with secrets redacted.

#### Scenario: Log available after failure
- **WHEN** a job fails during rendering
- **THEN** `job.log` contains the log lines up to and including the render failure

### Requirement: Cancel a job
The system SHALL allow cancelling a `queued` job (it is removed from the queue) or a `running` job (its pipeline process is stopped), setting its status to `cancelled`.

#### Scenario: Cancel running job
- **WHEN** a running job is cancelled
- **THEN** its pipeline process is stopped within 10 seconds, its status is `cancelled`, and the next queued job starts

### Requirement: Resume a job
The system SHALL allow resuming a `failed`, `cancelled` or `interrupted` job with its original options, re-queueing it so that steps whose outputs already exist are skipped.

#### Scenario: Resume after render failure
- **WHEN** a job that failed at `render` is resumed
- **THEN** it is queued again, and when it runs, `script`, `broll`, `voiceover` and `subtitles` are `skipped` and only `render` runs

#### Scenario: Resume not allowed
- **WHEN** resuming a job whose status is `running` or `succeeded` is requested
- **THEN** the request is rejected and the job is unchanged

### Requirement: Survive server restart
The system SHALL load all jobs from their `job.json` files at startup, and SHALL mark any job that was `queued` or `running` when the server stopped as `interrupted`.

#### Scenario: Restart during a run
- **WHEN** the server stops while a job is running and is started again
- **THEN** that job appears with status `interrupted` and can be resumed

### Requirement: Include command-line runs in history
The system SHALL list run workspaces that have no `job.json` (runs started from the CLI) as read-only history entries, with their status derived from which step outputs exist (`succeeded` when the video exists, otherwise `interrupted`), and SHALL allow resuming them when the topic can be read from their `script.json`.

#### Scenario: CLI run listed
- **WHEN** a run created by `python main.py "black holes"` completed
- **THEN** it appears in the history with status `succeeded` and its video available
