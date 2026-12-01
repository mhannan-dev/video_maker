# Spec Delta

## Purpose

Keeps `assets/temp/` from growing without limit by removing heavy intermediate files from old, finished run workspaces, while keeping each run's records and its completed status.

## ADDED Requirements

### Requirement: Retention setting
The system SHALL read `TEMP_RETENTION_DAYS` from configuration as a whole number of days, defaulting to `20`. A value of `0` SHALL disable cleanup, and a negative or non-integer value SHALL be rejected as a configuration error naming the setting.

#### Scenario: Default
- **WHEN** `TEMP_RETENTION_DAYS` is not set
- **THEN** cleanup uses a retention of 20 days

#### Scenario: Disabled
- **WHEN** `TEMP_RETENTION_DAYS` is `0`
- **THEN** no workspace is changed by cleanup

#### Scenario: Invalid value
- **WHEN** `TEMP_RETENTION_DAYS` is `-3`
- **THEN** configuration fails with an error naming `TEMP_RETENTION_DAYS`

### Requirement: Prune only old finished runs
The system SHALL clean a workspace only when its final video exists in `output/`, the video was last modified more than the retention period ago, and the workspace has no `job.json` or its `job.json` status is `succeeded`. Workspaces that do not meet all three conditions SHALL NOT be changed.

#### Scenario: Old finished run
- **WHEN** a workspace's final video was written 25 days ago and retention is 20 days
- **THEN** that workspace is cleaned

#### Scenario: Recent finished run
- **WHEN** a workspace's final video was written 5 days ago and retention is 20 days
- **THEN** that workspace is not changed

#### Scenario: Old unfinished run
- **WHEN** a workspace is 40 days old, has no final video, and its job status is `failed`
- **THEN** that workspace is not changed and can still be resumed

### Requirement: Remove only heavy intermediates
Cleaning a workspace SHALL delete only its `clips/`, `audio/` and `render/` folders, SHALL keep every other file in the workspace (including `script.json`, `sources.json`, `durations.json`, `subtitles.srt`, `job.json` and `job.log`), and SHALL NOT touch anything in `output/` or outside `assets/temp/`.

#### Scenario: Records kept
- **WHEN** a workspace is cleaned
- **THEN** its `clips/`, `audio/` and `render/` folders are gone, and its `script.json`, `sources.json`, `job.log` and final video are still present

### Requirement: Pruned runs stay complete
The system SHALL record that a workspace was cleaned, and SHALL treat every pipeline step of a cleaned workspace as done while its final video exists, so that history shows the run as complete and resuming it runs no step.

#### Scenario: History after cleanup
- **WHEN** a cleaned CLI run is listed in the web studio
- **THEN** it shows status `succeeded` with all five steps done

#### Scenario: Resume after cleanup
- **WHEN** the user runs `--resume` on a cleaned workspace
- **THEN** every step is skipped and no external service is called

### Requirement: When cleanup runs
The system SHALL run cleanup at the start of every CLI run (before the new run's workspace is created), and in the web backend once at startup and then every 24 hours while it runs. A cleanup failure SHALL be logged as a warning and SHALL NOT stop the run or the backend.

#### Scenario: CLI run triggers cleanup
- **WHEN** the user starts a new CLI run and an eligible old workspace exists
- **THEN** that workspace is cleaned before the new run starts

#### Scenario: Cleanup error does not block
- **WHEN** a file in an eligible workspace cannot be deleted because it is locked
- **THEN** a warning is logged, the other workspaces are still processed, and the run continues

### Requirement: Report freed space
Each cleanup SHALL log the number of workspaces cleaned and the total space freed, and SHALL log nothing above debug level when nothing was cleaned.

#### Scenario: Space reported
- **WHEN** cleanup removes intermediates from 3 workspaces totalling 61 MB
- **THEN** an info log line reports 3 workspaces and about 61 MB freed
