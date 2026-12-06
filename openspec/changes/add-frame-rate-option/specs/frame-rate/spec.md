# Spec Delta

## Purpose

Lets the creator choose the output frame rate of each video from a small set of presets, and guarantees the rendered MP4 plays at exactly that rate.

## ADDED Requirements

### Requirement: Frame rate presets and default
A run's frame rate SHALL be one of `24`, `25`, `30` or `60` frames per second. When no frame rate is chosen for a job, CLI run or `.env`, it SHALL be `30`.

#### Scenario: Default frame rate
- **WHEN** a video is created with no frame-rate option and no `FRAME_RATE` in `.env`
- **THEN** the output MP4 is 30 fps

#### Scenario: Cinematic frame rate
- **WHEN** a job is created with `frame_rate: 24`
- **THEN** the output MP4 is 24 fps

### Requirement: Frame rate precedence
The frame rate SHALL follow the same precedence as other pipeline settings: built-in default < `.env` `FRAME_RATE` < environment < CLI `--fps`. A web or API job SHALL use its own `frame_rate` when given, and otherwise the install default.

#### Scenario: Install default from .env
- **WHEN** `.env` has `FRAME_RATE=25` and a job is created without `frame_rate`
- **THEN** the job's frame rate is 25 and the output MP4 is 25 fps

#### Scenario: CLI flag wins
- **WHEN** `.env` has `FRAME_RATE=25` and the CLI runs with `--fps 60`
- **THEN** the output MP4 is 60 fps

### Requirement: Frame rate validation
Values other than the presets SHALL be rejected: with `422` naming `frame_rate` in the API, a usage error in the CLI, and a configuration error naming `FRAME_RATE` and the allowed values for `.env`.

#### Scenario: Unknown API value
- **WHEN** a job is created with `frame_rate: 50`
- **THEN** the response is `422` with a field error on `frame_rate` and no job is created

#### Scenario: Unknown .env value
- **WHEN** `.env` has `FRAME_RATE=29.97`
- **THEN** configuration fails with an error naming `FRAME_RATE` and the values 24, 25, 30 and 60

### Requirement: Output conforms to the frame rate
Every scene SHALL be conformed to the run's frame rate before scenes are joined, and the final MP4 SHALL have a constant frame rate equal to it. Source clips at a different rate SHALL be conformed by dropping or duplicating frames. The video's duration SHALL still match the narration.

#### Scenario: 60 fps from 25 fps footage
- **WHEN** a job uses `frame_rate: 60` and a scene's stock clip is 25 fps
- **THEN** the output MP4 reports a constant 60 fps and its length still matches the voiceover

#### Scenario: Mixed source rates
- **WHEN** a job uses `frame_rate: 30` and its scene clips are 24, 25 and 60 fps
- **THEN** every scene is joined without re-encoding errors and the output is a constant 30 fps

### Requirement: Frame rate is part of the job
A job's frame rate SHALL be stored with its options and returned as `options.frame_rate` by the job endpoints. A job resumed after failure or cancellation SHALL render at its stored frame rate. Web jobs without a stored frame rate SHALL report and render at `30`, whatever `FRAME_RATE` says. CLI-only workspaces SHALL report the install default, like their other options.

#### Scenario: Stored and returned
- **WHEN** a job is created with `frame_rate: 60` and then read with `GET /api/jobs/{id}`
- **THEN** the response has `options.frame_rate` equal to `60`

#### Scenario: Older job
- **WHEN** `.env` has `FRAME_RATE=60` and a web job created before this change is read or resumed
- **THEN** it reports `options.frame_rate` as `30` and renders at 30 fps

### Requirement: Frame rate options for clients
`GET /api/options` SHALL return `frame_rate_presets`, a list of `{value, label}` with one entry per preset in ascending order, and `defaults.frame_rate` set to the install default.

#### Scenario: Options listing
- **WHEN** a signed-in client requests `/api/options` with no `FRAME_RATE` in `.env`
- **THEN** `frame_rate_presets` lists 24, 25, 30 and 60 with labels, and `defaults.frame_rate` is `30`

### Requirement: Frame rate on the Generate Video form
The Generate Video form SHALL have a "Frame rate" select, populated from `frame_rate_presets` and initially set to `defaults.frame_rate`. Its hint SHALL say that higher frame rates take longer to render and make larger files. The chosen value SHALL be sent as `frame_rate` when the video is created.

#### Scenario: Choose 60 fps
- **WHEN** the user selects "60 fps" and creates a video
- **THEN** the create request includes `frame_rate: 60`

#### Scenario: Untouched form
- **WHEN** the user creates a video without changing the frame rate
- **THEN** the create request includes `frame_rate` equal to `defaults.frame_rate`

### Requirement: Frame rate on job detail
The job detail page SHALL show the job's frame rate, for example "30 fps".

#### Scenario: Job detail shows frame rate
- **WHEN** the user opens a job created with `frame_rate: 25`
- **THEN** the page shows "25 fps" among the job's settings
