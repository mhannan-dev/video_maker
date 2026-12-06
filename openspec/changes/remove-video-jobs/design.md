# Design: Remove video jobs

## API contract

Add `DELETE /api/jobs/{job_id}`.

- Authentication: current workspace session; require the existing CSRF cookie/header and allowed origin for this unsafe request.
- `204 No Content`: stopped job removed.
- `401`: no valid session.
- `403`: missing or invalid CSRF/origin.
- `404`: job does not exist or is not owned by the current workspace.
- `409`: job status is `queued` or `running`.
- Response body on success is empty; errors use the existing FastAPI `detail` format.

## Deletion behavior

`JobStore` performs the operation under its existing lock, which also serializes worker state transitions, cancel, resume, and retention. It stages the validated job workspace and any safe, job-unique output MP4 plus its `.srt` and `.credits.txt` sidecars under a hidden directory inside `assets/temp`, deletes source and media-usage rows plus the owned job row in one database transaction, then removes the staged files. If staging or database deletion fails, restore staged files and leave the database record intact. Never delete uploaded media shared by jobs or an output path referenced by another job. Active jobs return a conflict and remain queued/running.

## Web behavior

The full `/jobs` page adds a Remove column for stopped jobs. Each Remove button opens a native accessible `<dialog>` with the project title, a warning that the workspace and generated MP4 will be permanently deleted, Cancel, and a destructive confirmation button. Escape and Cancel close the dialog without a request. While deleting, both actions are disabled; on success, remove the job from the SWR list. Active jobs show that removal is available after the job stops. The compact recent-project list remains unchanged.

All API calls continue through `web/lib/api.ts`, so DELETE uses the existing proxy and CSRF handling.
