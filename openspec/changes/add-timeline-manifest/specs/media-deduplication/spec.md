# Spec Delta

## Purpose

Prevents the same or visually near-identical footage from appearing more than once in a video, and limits reuse of footage across a workspace's recent videos.

## ADDED Requirements

### Requirement: Every chosen clip has a visual signature
Each downloaded footage clip (main, fill and cutaway) SHALL get a visual signature made from frames sampled at fixed positions. The signature SHALL be stored in the scene's source record.

#### Scenario: Signature recorded
- **WHEN** a clip is downloaded and chosen for a scene
- **THEN** its source record contains a signature with a version number

#### Scenario: Signature cannot be made
- **WHEN** frames cannot be read from a downloaded clip
- **THEN** the clip is treated as unusable and the next candidate is tried, as for a failed download

### Requirement: Near-duplicates are rejected within a job
A candidate whose signature matches a clip already chosen in the same job SHALL be rejected, even if its provider or ID differs, and the next candidate SHALL be tried.

#### Scenario: Same footage on two providers
- **WHEN** scene 3's best candidate is a Pixabay upload of footage already used from Pexels for scene 1
- **THEN** that candidate is rejected and scene 3 uses the next candidate

#### Scenario: Different footage
- **WHEN** two candidates share a keyword but look different
- **THEN** both may be used in the same job

### Requirement: Recent workspace footage is avoided
When a job runs through the API, candidates used by other jobs of the same workspace within the last `DEDUPE_HISTORY_DAYS` days (default 30) SHALL be rejected by provider ID or by signature. Jobs of other workspaces SHALL have no effect.

#### Scenario: Reused in the same workspace
- **WHEN** a clip was used by another job in the same workspace 10 days ago
- **THEN** a new job in that workspace does not choose it while other candidates exist

#### Scenario: Different workspace
- **WHEN** a clip was used only by a job in another workspace
- **THEN** it may be chosen

#### Scenario: History disabled
- **WHEN** `DEDUPE_HISTORY_DAYS=0`
- **THEN** only duplicates within the same job are rejected

#### Scenario: Invalid setting
- **WHEN** `DEDUPE_HISTORY_DAYS` is negative or not an integer
- **THEN** configuration fails with an error naming the setting

### Requirement: Repetition is allowed only as a last resort
When every remaining candidate for a scene is a duplicate, the system SHALL choose the least recently used one rather than fail. It SHALL log the reuse and mark the source record as repeated.

#### Scenario: Only used footage left
- **WHEN** all candidates for a scene were used by recent workspace jobs
- **THEN** the least recently used candidate is chosen, the log names the scene, and its source record is marked as repeated

#### Scenario: Within-job repeat
- **WHEN** the only candidates left are already used in the same job
- **THEN** the scene reuses the least recently chosen one, and it is marked as repeated

### Requirement: Usage history is recorded after success
When a job succeeds, the system SHALL record each used clip's provider, ID, signature, job and workspace, and the time of use. Records of failed or cancelled attempts SHALL NOT be stored.

#### Scenario: Succeeded job
- **WHEN** a job succeeds
- **THEN** its clips appear in its workspace's usage history

#### Scenario: Failed job
- **WHEN** a job fails after sourcing footage
- **THEN** its clips are not added to the usage history

#### Scenario: Deleted job data
- **WHEN** a job is deleted from the database
- **THEN** its usage history entries are deleted with it

### Requirement: Standalone CLI runs work without history
A CLI run without a history input SHALL apply only the within-job rules and SHALL NOT need a database.

#### Scenario: CLI only
- **WHEN** the pipeline is run from the command line without a history file
- **THEN** near-duplicates within the run are still rejected and the run needs no database connection
