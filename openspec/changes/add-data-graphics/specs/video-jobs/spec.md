# Spec Delta

## ADDED Requirements

### Requirement: Graphics job option
Creating a job SHALL accept an optional boolean `graphics` (default `false`). It SHALL be stored in the job options and passed to the pipeline as `--graphics` when true, including on resume. Any non-boolean value SHALL return `422`.

#### Scenario: Job with graphics
- **WHEN** a job is created with `"graphics": true`
- **THEN** the job options record `graphics: true` and the pipeline command includes `--graphics`

#### Scenario: Default job
- **WHEN** a job is created without `graphics`
- **THEN** the pipeline command does not include `--graphics`

### Requirement: Job graphics listing
`GET /api/jobs/{id}/graphics` SHALL return, for each graphic scene in the job's script, the scene number, type, title, unit, displayed values and source. It SHALL return an empty list when the script has no graphics or does not exist yet, and `404` for an unknown job.

#### Scenario: Finished job with graphics
- **WHEN** a finished job's script has two graphics
- **THEN** the response lists both, with their sources

#### Scenario: Job without script yet
- **WHEN** a queued job has no `script.json`
- **THEN** the response is an empty list
