# Proposal

## Why

Once a video job is created, creators currently have to rebuild its inputs manually to change the topic, script, or render settings. Starting from a saved job makes revisions faster while keeping the previous render available for comparison.

## What Changes

- Add an authenticated, workspace-scoped API read that returns a safe, editable regeneration draft for a finished or otherwise inactive job.
- Add an **Edit & Regenerate** action on inactive job details, and on each inactive row of the Jobs list, that opens Generate Video with the saved topic, render settings, and script prefilled.
- Submit edits through the existing create-job flow so regeneration creates a separate job and never overwrites the source job or video.
- Explain that custom voice recordings and scene clips must be uploaded again for the new job.

## Capabilities

### New Capabilities

- `video-job-edit-regenerate`: Reuse an inactive video job's saved inputs to create a separately editable and renderable job.

### Modified Capabilities

None.

## Impact

- Phase 1 code changes are limited to `fast_api/` and `web/`; OpenSpec planning artifacts describe this behavior.
- FastAPI gains a workspace-scoped regeneration-draft read route. Next.js gains the job action and prefilled Studio flow through its existing `/api` proxy.
- No database migration or new dependency is required. Existing create-job validation and upload flows remain authoritative.
