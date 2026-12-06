# Remove video jobs

## Why

The Jobs page keeps every project indefinitely and currently offers no way to remove a finished or stopped project. Users need a deliberate, clearly confirmed way to clean up jobs they no longer want.

## What changes

- Add an authenticated `DELETE /api/jobs/{job_id}` action for jobs in a stopped state.
- Remove the job record, its source and usage records, its job workspace, and its associated generated MP4 with its subtitle and credits files.
- Add a Remove action to the full Jobs page with an accessible confirmation dialog that explains the deletion is permanent.
- Keep queued and running jobs protected; users must stop them before removal.
- Keep the web API routed through `web/lib/api.ts` and the existing `/api` proxy.

## Scope

This change touches `fast_api/` and `web/` only. It does not change job retention, the compact recent-project list, or removal of uploaded media shared with other jobs.
