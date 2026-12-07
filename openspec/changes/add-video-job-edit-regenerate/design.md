# Design

## Context

FastAPI already returns workspace-scoped job details and accepts validated `POST /api/jobs` requests. A job's normalized settings live in its record, while its final script and creator-media manifest live in its private workspace. See proposal.md and the `video-job-edit-regenerate` spec.

## Goals / Non-Goals

**Goals:**
- Let creators revise a saved topic, script, and supported render settings without mutating the source job.
- Keep the standard job creation validation, queueing, and ownership behavior for the new render.
- Give a clear re-upload notice for creator media attached to the source job.

**Non-Goals:**
- Editing a job in place, replacing its output, or rerunning it with the original job id.
- Copying old voice/clip files automatically into a new job.
- Changing retry/resume behavior for failed or interrupted jobs.

## Decisions

- Add authenticated `GET /api/jobs/{job_id}/regeneration` (`200`, `404`, or `409`). It uses the existing workspace ownership guard, rejects queued/running jobs, reads and validates the saved script, and returns only an explicit allowlist of create-job options plus a summary of creator media. It never returns workspace paths or raw files.
- Regeneration is a browser flow at `/generate/video?from=<job_id>`. The page fetches the draft through `web/lib/api.ts` and the existing `/api` proxy. Job detail links to it only for terminal jobs.
- Initialize the existing form fields from that draft. Show an auto-generated script in Script Review and a creator-provided script in Own Media; the creator can edit either before submitting. Submit through the existing `POST /api/jobs` endpoint, so the new render receives its own id and normal validation.
- Creator voice recordings and clips remain in the source workspace. Return only media-presence metadata and show a notice to upload them again if wanted. This avoids relying on expired upload-library records or silently attaching files from another job.
- Carry only editable render inputs. Runtime-only settings such as demo mode and provider credentials always come from current server configuration.

## Risks / Trade-offs

- [A previously selected BGM or voice may no longer be available] → Keep current option validation and let the creator select a currently available item before submitting.
- [Legacy jobs may not have a readable script file] → Return a topic/settings draft with a null script for ordinary jobs; reject a job marked as a creator-script job if its required saved script is missing or invalid.
- [A creator may expect old media to carry over] → Display the re-upload notice whenever the source manifest contains a voice recording or scene clips.

## Migration Plan

No database migration is required. Deploy the API and web changes together. Rollback removes the regeneration endpoint and UI action; existing jobs and their files remain unchanged.
