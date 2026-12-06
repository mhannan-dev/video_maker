## ADDED Requirements

### Requirement: Remove stopped video jobs
The system SHALL let an authenticated workspace member permanently remove a stopped video job after an explicit confirmation in the web UI. Removal SHALL delete the job record, associated source and media-usage rows, the job workspace, and the job's unique generated MP4 together with its subtitle (`.srt`) and credits (`.credits.txt`) files beside it, when it is safe to establish ownership. Uploaded media shared with other jobs SHALL remain. Queued and running jobs SHALL NOT be removable.

#### Scenario: Remove a stopped job from Jobs
- **WHEN** a user confirms removal of a stopped job from the Jobs page
- **THEN** the job and its owned files are deleted and the job disappears from that workspace's list

#### Scenario: Cancel the confirmation
- **WHEN** a user opens the removal confirmation and cancels or presses Escape
- **THEN** the job and its files remain unchanged

#### Scenario: Protect an active job
- **WHEN** a client attempts to remove a queued or running job
- **THEN** the API returns `409` and leaves the job and files unchanged

#### Scenario: Enforce workspace ownership and CSRF
- **WHEN** a request is unauthenticated, has invalid CSRF protection, or targets a job in another workspace
- **THEN** the API returns `401`, `403`, or `404` respectively and does not alter the job

#### Scenario: Successful deletion response
- **WHEN** an owned stopped job is removed
- **THEN** the API returns `204 No Content`
