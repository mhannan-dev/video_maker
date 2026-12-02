# Spec Delta

## Purpose

Keeps the topic description proportionate to the selected video duration and applies the same limit consistently in the web form and job-creation API.

## ADDED Requirements

### Requirement: Duration-scaled topic limit
The system SHALL limit a trimmed topic to `min(5000, floor(duration * 40))` Unicode code points.

#### Scenario: Ten-second topic at the limit
- **WHEN** a user submits a 10-second video topic containing exactly 400 Unicode code points
- **THEN** the topic passes length validation

#### Scenario: Topic exceeds the limit
- **WHEN** a user submits a 10-second video topic containing 401 Unicode code points
- **THEN** the topic fails length validation

#### Scenario: Long duration keeps the absolute maximum
- **WHEN** a user submits a 300-second video topic containing 5000 Unicode code points
- **THEN** the topic passes length validation and any longer topic fails

### Requirement: Web form communicates the topic limit
The new-video form SHALL display the live Unicode code-point count and the maximum allowed for the selected duration, and SHALL block submission when the topic exceeds that maximum.

#### Scenario: Changing duration updates the limit
- **WHEN** the user changes the selected duration from 10 seconds to 20 seconds
- **THEN** the form displays a maximum of 800 characters and validates against that limit

### Requirement: API enforces the topic limit
The job-creation API SHALL enforce the same duration-scaled topic limit and reject an over-limit topic with a `422` error on `topic` without creating a job.

#### Scenario: API rejects an over-limit topic
- **WHEN** a client posts a 10-second job with a topic containing 401 Unicode code points
- **THEN** the API returns `422` naming `topic` and creates no job
