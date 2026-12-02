# Proposal

## Why

The topic field currently allows up to 5000 characters regardless of target video length. Short videos need a proportionally smaller topic input so the submitted idea stays aligned with the selected duration.

## What Changes

- Set the topic limit to `min(5000, floor(duration * 40))` Unicode code points after trimming; a 10-second video allows 400 characters.
- Show the selected-duration limit and live character count in the web form, and reject over-limit topics before submission.
- Enforce the same limit in FastAPI, returning a `422` topic field error without creating a job.
- Touch only `fast_api/` and `web/`.

## Capabilities

### New Capabilities

- `topic-validation`: Duration-based topic limits shared by the web form and job-creation API.

### Modified Capabilities

None.

## Impact

Update `fast_api/app/schemas.py` and its API tests, `web/components/studio.tsx` and its component tests, and add focused OpenSpec scenarios for the shared validation behavior. The `POST /api/jobs` request shape is unchanged; accepted topic lengths become duration-dependent, with the existing 5000-character maximum retained.
