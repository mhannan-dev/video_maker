# Proposal

## Why

Every run keeps its whole workspace in `assets/temp/` forever. Downloaded clips, per-scene audio and render intermediates add about 20 MB per run (14 runs already use ~300 MB), so disk use grows without limit. Once a video is finished, those heavy files have no further use, but the small files in the workspace still matter: they hold history, logs and licence records.

## What Changes

- New setting `TEMP_RETENTION_DAYS` (default `20`; `0` turns cleanup off).
- Finished runs whose final video has existed in `output/` for longer than that many days have only their heavy intermediate folders removed: `clips/`, `audio/` and `render/`.
- The rest of the workspace is kept: `script.json`, `sources.json`, `durations.json`, `subtitles.srt`, `job.json`, `job.log`. History, logs and clip licence records stay available, and the final video in `output/` is never touched.
- A pruned workspace still counts as fully completed, so history shows every step done and a resume never re-downloads or re-generates anything.
- Runs that are not finished (failed, cancelled, interrupted, queued, running, or with no final video) are never touched, so they can still be resumed.
- Cleanup runs automatically at the start of every CLI run, and in the web backend at startup and then every 24 hours. It logs how many runs were cleaned and how much space was freed.

## Capabilities

### New Capabilities
- `workspace-retention`: Automatic, age-based cleanup of heavy intermediate files from finished run workspaces, while keeping records and keeping pruned runs reported as complete.

### Modified Capabilities
_None. Workspace step checks gain a "pruned" case, described in the new capability. Existing behaviour for unpruned workspaces is unchanged._

## Impact

- Code: new `fast_api/pipeline/retention.py`. Changes to `fast_api/pipeline/workspace.py` (the `done()` check and a `pruned.json` marker), `fast_api/pipeline/config.py` (new setting), `fast_api/pipeline/cli.py` (call cleanup before a run), `fast_api/app/main.py` (startup + daily timer), `.env.example` and the README.
- No new dependencies.
- Data: intermediate files of old finished runs are deleted permanently. Re-rendering such a run would mean making it again.
- Coordination: `fast_api/app/main.py` is also changed by `add-postgres-job-store`. The backend hook is a small, separate addition to the lifespan.
