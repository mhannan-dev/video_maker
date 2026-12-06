# Spec Delta

## Purpose

Defines the maximum length accepted for a generated video and keeps the new-video form's duration choices within that product limit.

## ADDED Requirements

### Requirement: Generated videos are limited to twenty seconds
The job-creation API and explicit pipeline settings SHALL accept generated-video durations from 5 through 20 seconds and reject longer or shorter values before a job is created or rendered. Legacy configured defaults above 20 seconds SHALL fall back to the 15-second default with a warning. Final rendered output SHALL NOT exceed 20 seconds, including when rendering a legacy workspace.

#### Scenario: API accepts the maximum duration
- **WHEN** a client creates a generated video job with a duration of 20 seconds
- **THEN** the API accepts the duration

#### Scenario: API rejects a duration above the maximum
- **WHEN** a client creates a generated video job with a duration greater than 20 seconds
- **THEN** the API returns a `422` duration field error and creates no job

#### Scenario: Explicit pipeline settings reject a duration above the maximum
- **WHEN** a pipeline run is given an explicit target duration greater than 20 seconds
- **THEN** settings validation fails before any generation or external service call

#### Scenario: Legacy configuration falls back to the default
- **WHEN** a legacy configuration contains a target duration greater than 20 seconds
- **THEN** the pipeline uses the 15-second default and logs a warning

#### Scenario: Final output is hard-capped
- **WHEN** a rendered video has narration or a scene plan longer than 20 seconds
- **THEN** the output file is no longer than 20 seconds

### Requirement: New-video form only offers supported durations
The new-video form SHALL offer only durations from 5 through 20 seconds and SHALL label the duration question “How long should the video be?”.

#### Scenario: Form shows durations within the limit
- **WHEN** the user opens the new-video form
- **THEN** each displayed duration is no greater than 20 seconds and the duration question uses the required label
