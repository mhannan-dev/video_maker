# Design

## Context

See proposal.md and `specs/video-duration-limits/spec.md`. The FastAPI job schema currently accepts 5–300 seconds, options expose 10/15/20/30/60, and `Settings.target_duration` defaults to 60 with only a positive-value check. The form reads its presets and default from `GET /api/options`.

## Goals / Non-Goals

**Goals:**
- Keep API job creation, pipeline configuration, API presets, and the web default within the same 5–20 second range.
- Reject invalid explicit pipeline overrides before invoking generation providers.
- Keep the current request shape and `422` field-error format.

**Non-Goals:**
- Change the script-splitting helper's independent maximum; it does not create or render a video job.
- Change historic jobs or the length of existing output files.

## Decisions

- Define shared `MIN_VIDEO_DURATION_SECONDS = 5` and `MAX_VIDEO_DURATION_SECONDS = 20` in pipeline configuration and use them in `CreateJob` validation. This avoids a second hard-coded API ceiling; duplicating the same values in separate modules was rejected because the limits could drift.
- Return `[10, 15, 20]` from the options endpoint and default the new-video form and pipeline settings to 15 seconds.
- Change the root `.env.example` target duration to 15. Existing `.env` files are not rewritten. A legacy configured default above 20 falls back to 15 with a warning so the service can start; an explicit CLI override above 20 fails validation.
- Clamp FFmpeg's final output duration to 20 seconds, including resumed legacy workspaces, so narration or scene timing cannot create a longer file.
- Fix the form's duration legend to “How long should the video be?” while deriving choices only from the API options response.

## Risks / Trade-offs

- [Existing deployments may configure a duration over 20 seconds] → Fall back to the 15-second default with a warning; users can update local configuration separately.
- [Old clients may request a duration over 20 seconds] → Return the standard `422` field error before a job row is created.

## Migration Plan

No database migration is needed. Deploy FastAPI and web together. Rollback by reverting the duration validation and preset changes; no persisted data conversion is required.
