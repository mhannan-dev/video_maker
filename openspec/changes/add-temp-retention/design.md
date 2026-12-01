# Design

## Context

See proposal.md (Why) and `specs/workspace-retention/spec.md`. Relevant current behaviour:
- `pipeline.workspace.Workspace.done(step)` checks real files. `broll` needs every `clips/scene_NN.mp4`, `voiceover` needs every `audio/scene_NN.mp3` and `audio/voiceover.wav`, and `render` needs the final MP4 from `output_path(output_dir)`. Deleting `clips/` or `audio/` would therefore make `broll` and `voiceover` look undone. History would then show them pending, and `--resume` would run them again (with billed API calls).
- The web backend lists CLI runs with `Workspace.done()` (`fast_api/app/jobs.py` `_discover`). Web jobs keep their status in `job.json` today, and in the database once `add-postgres-job-store` lands.
- The final MP4 is written atomically at the very end of a run, so "final video exists" means the run finished.

## Goals / Non-Goals

**Goals:** bounded disk use; no loss of history or licence records; pruned runs never trigger re-work; safe if the CLI and backend clean at the same time.

**Non-Goals:** deleting whole workspaces or videos in `output/`; size-based quotas; a UI for cleanup; reading the Postgres job table (the rule must work from files alone, so the CLI can apply it without the database).

## Decisions

### One module, two callers
`fast_api/pipeline/retention.py` exposes `prune_workspaces(temp_base, output_dir, days, now=None) -> PruneResult(cleaned: list[str], bytes_freed: int, errors: list[str])`.
- The CLI calls it in `main()` after loading settings and before `Workspace.create()`/resume, and skips the workspace being resumed.
- The backend calls it in a daemon thread started in the lifespan: once at startup, then every 24 h (`threading.Event().wait(86400)`, stopped on shutdown).
Both wrap the call in `try/except` and log a warning, so cleanup never blocks work. *Alternative:* an OS scheduled task. Rejected, because it needs extra setup on each machine.

### Eligibility from files only
A directory directly inside `assets/temp/` that matches the run-name pattern is eligible when all of these hold:
1. `Workspace(dir).output_path(output_dir)` exists.
2. That video's `mtime` is older than `now - days`. The video's age is used rather than the folder's, because resuming touches the folder.
3. There is no `job.json`, or `job.json` has `"status": "succeeded"`.
4. It is not already pruned with nothing left to delete.

A running web job has no final video yet (the video is written last), so rule 1 already excludes it. Under Postgres, new web jobs have no `job.json`, and rule 1 still guarantees the run finished.

### What is deleted, and the marker
Only `clips/`, `audio/` and `render/` are deleted, each with `shutil.rmtree` after checking that its resolved path is a direct child of the workspace, which is itself a direct child of `assets/temp/`. Sizes are summed before deletion. Afterwards `pruned.json` (`{"pruned_at": ISO, "bytes_freed": N, "retention_days": D}`) is written atomically with `write_json`. If some folder could not be deleted (e.g. a locked file on Windows), the marker is still written for what was removed, the error is recorded, and the next cleanup retries.

### Pruned runs count as complete
`Workspace.done(step)`: if `pruned.json` exists **and** the final video exists (when `output_dir` is given), return `True` for every step. If the final video is later deleted by hand, `done("render")` is false and the other steps are false too, so the run correctly looks unfinished. `ensure_dirs()` recreates the empty sub-folders on resume, so the workspace layout stays valid. No change to `run_pipeline` is needed, because its skip-if-done loop then skips everything.

For `done()` calls without `output_dir` (some callers check `script`/`broll`/`voiceover` without it), the marker alone counts as done for the non-render steps. Pruning only ever happens to finished runs, so this is safe.

### Setting
`temp_retention_days: int = 20` in `Settings`, added to `_INT_FIELDS`, validated `>= 0` in `__post_init__`, read from `TEMP_RETENTION_DAYS`. It is also added to `.env.example` (the existing test checks that every field is listed there).

### Concurrency
The CLI and backend may clean at the same time. `rmtree` on an already-removed folder is treated as nothing to do (`FileNotFoundError` is ignored), and writing the marker is atomic. Resuming a pruned run while cleanup runs is harmless, because resume does nothing for it.

## Risks / Trade-offs

- [Deleted intermediates can't be re-rendered with different styling] → only after 20 days, and configurable; `0` disables it.
- [User deletes the final video and expects to resume an old run] → the run then looks unfinished, but its clips and audio are gone, so resume re-downloads and re-synthesises. Documented in the README.
- [Clock or mtime changes, e.g. copying `output/` resets mtimes] → this only delays cleanup; it never deletes early.
- [`add-postgres-job-store` also edits the backend lifespan] → the hook is one small function call and thread start; whichever change lands second rebases onto the other.

## Migration Plan

No data migration. On the first run after deployment, existing finished runs older than 20 days are pruned. Rollback: remove the call sites. Pruned workspaces still work with the old code for history (status comes from the video), but the old `done()` will show `broll` and `voiceover` as pending for them.
