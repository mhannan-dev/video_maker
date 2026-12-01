# Spec Delta

## MODIFIED Requirements

### Requirement: Job status lifecycle
A job's status SHALL be one of `queued`, `running`, `awaiting_review`, `succeeded`, `failed`, `cancelled` or `interrupted`, and the system SHALL record the start and end time of each run attempt.

#### Scenario: Successful job
- **WHEN** a running job's pipeline completes and produces a video
- **THEN** its status becomes `succeeded` and it records the output video file name

#### Scenario: Failed job
- **WHEN** a running job's pipeline exits with an error
- **THEN** its status becomes `failed` and it records the failed step and an error message with secrets redacted

#### Scenario: Paused for review
- **WHEN** a running job created with review enabled finishes every step before render
- **THEN** its status becomes `awaiting_review`, `render` stays `pending`, and the next queued job starts

## ADDED Requirements

### Requirement: Review option on jobs
The system SHALL accept a `review_clips` option (default `false`) when a job is created. Jobs with it SHALL pause before rendering; jobs without it SHALL run to completion as before. The option SHALL be kept with the job and SHALL NOT apply again after the job is approved.

#### Scenario: Review off
- **WHEN** a job is created without `review_clips`
- **THEN** it runs straight through to `succeeded` without pausing

#### Scenario: Resume a failed reviewed job
- **WHEN** a job with `review_clips` fails during voiceover before ever being approved and is resumed
- **THEN** it pauses again in `awaiting_review` before render

### Requirement: Cancel while awaiting review
The system SHALL allow cancelling a job in `awaiting_review`, which sets it to `cancelled` without deleting its workspace; resuming it later SHALL return it to `awaiting_review`.

#### Scenario: Cancel paused job
- **WHEN** the user cancels a job in `awaiting_review` and later resumes it
- **THEN** it is `cancelled` in between and returns to `awaiting_review` without repeating finished steps
