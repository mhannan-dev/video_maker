# Spec Delta

## Purpose

Gives users a browser interface to create faceless videos, watch their progress, manage past runs, and review, play and download the results.

## ADDED Requirements

### Requirement: Generate Video form
The UI SHALL provide a form with a topic field, duration presets (10, 15, 20, 30, 60 seconds; default 15), a format choice (landscape or vertical), a voice picker filled from the available voices, and a BGM choice (random, none, or a listed track), and SHALL submit it as a new job and then show that job.

#### Scenario: Submit Generate Video
- **WHEN** the user enters "how volcanoes form", picks 20 seconds and vertical, and submits
- **THEN** a job is created with those options and the job's page is shown

#### Scenario: Empty topic
- **WHEN** the user submits with an empty topic
- **THEN** the form is not submitted and the topic field shows an error

### Requirement: Show server validation errors
The UI SHALL show the API's validation and action errors next to the relevant field or action, without losing the user's input.

#### Scenario: Server rejects input
- **WHEN** the API returns `422` for the `bgm` field
- **THEN** the form shows the error on the BGM field and keeps the entered values

### Requirement: Live job progress
The job page SHALL show the job's status and each step's state, and SHALL refresh while the job is `queued` or `running` (at least every 3 seconds) until it reaches another status.

#### Scenario: Progress updates
- **WHEN** a job moves from the B-roll step to the voiceover step
- **THEN** the job page shows the new step state within 3 seconds without a manual reload

### Requirement: Failure details and actions
For a `failed`, `cancelled` or `interrupted` job, the job page SHALL show the failed step, the error message and the recent log lines, and SHALL offer a Resume button; for a `queued` or `running` job it SHALL offer a Cancel button that asks for confirmation.

#### Scenario: Resume from UI
- **WHEN** the user clicks Resume on a failed job
- **THEN** the job is re-queued and the page shows its status as `queued`

### Requirement: Play and download video
For a `succeeded` job, the job page SHALL show an in-browser video player sized for the job's format (landscape or vertical) and a Download button.

#### Scenario: Watch result
- **WHEN** the user opens a succeeded vertical job
- **THEN** a vertical video player plays the video and a Download button saves the MP4

### Requirement: Clip sources view
The job page SHALL list each scene's clip source with provider, author, keyword, and a link to the clip's page on the provider's site.

#### Scenario: Check a clip's licence
- **WHEN** the user opens the sources list of a job with B-roll downloaded
- **THEN** each scene shows its provider and a link that opens the provider page in a new tab

### Requirement: Run history
The UI SHALL list all jobs and CLI runs, newest first, with topic or title, duration, format, status and creation time, and SHALL let the user filter by status and open any entry.

#### Scenario: Find failed runs
- **WHEN** the user filters the history by `failed`
- **THEN** only failed jobs are listed

### Requirement: Setup status
The UI SHALL show a setup panel listing each prerequisite from the setup status as ready or missing with a short fix hint, and SHALL warn on the Generate Video form when a required prerequisite is missing.

#### Scenario: Missing DeepSeek key
- **WHEN** the DeepSeek key is not configured
- **THEN** the Generate Video form shows a warning that videos cannot be generated until `DEEPSEEK_API_KEY` is set in `.env`

### Requirement: API unreachable
The UI SHALL show a clear message with the command to start the backend when the API cannot be reached, instead of a blank or broken page.

#### Scenario: Backend not running
- **WHEN** the frontend is open and the API server is stopped
- **THEN** the UI shows that the backend is not reachable and how to start it
