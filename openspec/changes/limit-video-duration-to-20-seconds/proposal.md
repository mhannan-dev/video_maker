# Proposal

## Why

The Generate Video form currently offers 30- and 60-second videos, while the product is now targeting clips no longer than 20 seconds. Keeping the limit in the API as well as the form prevents other clients from creating jobs outside that launch scope.

## What Changes

- Cap generated video jobs at 20 seconds in FastAPI, the pipeline settings, and the web form.
- Limit duration choices to values at or below 20 seconds and default new jobs to 15 seconds.
- Correct the form prompt to “How long should the video be?”.

## Capabilities

### New Capabilities

- `video-duration-limits`: the maximum duration accepted for a generated video job and the choices shown in the new-video form.

### Modified Capabilities

None. The project has no archived specs yet.

## Impact

Touches `fast_api/` and `web/`: FastAPI job validation and options, pipeline settings validation, the new-video form, and focused API, pipeline, and component tests. No database migration or request shape change is needed.
