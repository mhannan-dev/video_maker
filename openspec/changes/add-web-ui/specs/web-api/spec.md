# Spec Delta

## Purpose

Exposes the video jobs, option lists, setup status, sources and finished videos over a local JSON HTTP API under `/api` for the web UI.

## ADDED Requirements

### Requirement: Local-only binding
The API server SHALL listen on `127.0.0.1` by default and SHALL NOT require authentication; binding to another address SHALL require an explicit setting.

#### Scenario: Default start
- **WHEN** the API is started with default settings
- **THEN** it accepts connections on `127.0.0.1` only

### Requirement: Create job endpoint
`POST /api/jobs` SHALL accept `topic` (1–5000 Unicode code points after trimming), `duration` (5–300 seconds), `format` (`landscape` or `vertical`), optional `voice`, and `bgm` (`random`, `none`, or a file name from `assets/bgm/`), and SHALL return `201` with the created job. Invalid input SHALL return `422` naming the invalid fields, and no job SHALL be created.

#### Scenario: Maximum topic length
- **WHEN** a client posts a topic containing exactly 5000 Unicode code points after trimming
- **THEN** the response is `201` and the full trimmed topic is preserved

#### Scenario: Topic exceeds maximum length
- **WHEN** a client posts a topic containing more than 5000 Unicode code points after trimming
- **THEN** the response is `422` naming `topic` and no job is created

#### Scenario: Valid request
- **WHEN** a client posts `{"topic": "black holes", "duration": 15, "format": "vertical", "bgm": "random"}`
- **THEN** the response is `201` with a job whose status is `queued`

#### Scenario: Invalid duration
- **WHEN** a client posts a job with `duration` 1000
- **THEN** the response is `422` naming `duration` and no job is created

#### Scenario: Unknown BGM file
- **WHEN** a client posts a job with `bgm` set to `../secret.mp3` or a file not in `assets/bgm/`
- **THEN** the response is `422` naming `bgm`

### Requirement: Read jobs
`GET /api/jobs` SHALL return all jobs and history entries, newest first, each with ID, topic, title (when known), options, status, step states, timestamps and output video name. `GET /api/jobs/{id}` SHALL return one job, plus the last 200 lines of its log; an unknown ID SHALL return `404`.

#### Scenario: Job list
- **WHEN** three jobs exist
- **THEN** `GET /api/jobs` returns all three, newest first

#### Scenario: Unknown job
- **WHEN** a client requests `GET /api/jobs/does-not-exist`
- **THEN** the response is `404`

### Requirement: Job action endpoints
`POST /api/jobs/{id}/cancel` and `POST /api/jobs/{id}/resume` SHALL perform the cancel and resume actions and return the updated job, or `409` with a reason when the job's status does not allow the action.

#### Scenario: Resume succeeded job
- **WHEN** a client posts to `/resume` for a `succeeded` job
- **THEN** the response is `409` and the job is unchanged

### Requirement: Sources endpoint
`GET /api/jobs/{id}/sources` SHALL return the clip source records (scene, provider, video ID, page URL, author, keyword) for a job, or an empty list when B-roll has not been downloaded yet.

#### Scenario: Sources after B-roll
- **WHEN** a job has completed B-roll sourcing for 3 scenes
- **THEN** the endpoint returns 3 source records with page URLs

### Requirement: Video streaming and download
`GET /api/jobs/{id}/video` SHALL serve the job's finished MP4 with HTTP range support for in-browser seeking, and with `?download=1` SHALL send it as an attachment. It SHALL only serve the file recorded for that job inside `output/`, and SHALL return `404` when the job has no finished video.

#### Scenario: Seek in browser
- **WHEN** the browser requests the video with a `Range: bytes=1000-` header
- **THEN** the response is `206` with the requested byte range

#### Scenario: No video yet
- **WHEN** the video is requested for a running job
- **THEN** the response is `404`

### Requirement: Options endpoint
`GET /api/options` SHALL return the available voices (name, locale, gender), the BGM file names in `assets/bgm/`, the duration presets `[10, 15, 20, 30, 60]`, and the default values from configuration. If the voice list cannot be fetched, it SHALL still return the configured default voice.

#### Scenario: Voice service unreachable
- **WHEN** the voice list cannot be fetched
- **THEN** the response still succeeds and lists the configured default voice

### Requirement: Setup status endpoint
`GET /api/status` SHALL report, as booleans and messages, whether the DeepSeek key, at least one stock-footage key, FFmpeg with the subtitles filter, ffprobe, and at least one BGM file are available, and SHALL NOT include any secret value in any API response.

#### Scenario: Missing key reported without values
- **WHEN** the DeepSeek key is missing and the Pexels key is set
- **THEN** the status shows DeepSeek as missing and stock footage as available, and the response body contains no key value
