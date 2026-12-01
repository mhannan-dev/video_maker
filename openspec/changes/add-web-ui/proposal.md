# Proposal

## Why

The pipeline is only usable from the command line: choosing options means remembering flags, a run gives no visible progress beyond log lines, finding a failed run's workspace to `--resume` it is manual, and watching the result means opening files in `output/`. A browser UI makes creating, monitoring, resuming and reviewing videos fast enough for daily use, and is the base for later multi-user features.

## What Changes

- New FastAPI backend (`webapi/` Python package) that reuses the existing `pipeline/` package and CLI.
- New CLI option `--no-bgm` to render without background music; existing CLI behaviour is unchanged.
- New Next.js frontend (`web/`, TypeScript, App Router, Tailwind CSS) talking to the backend through `/api`.
- Create a video job from a form: topic, duration (presets 10/15/20/30/60 s), format (landscape/vertical), voice, and background music (random, none, or a specific track from `assets/bgm/`).
- Jobs run in the background, one at a time, with a visible queue and live step progress (script → B-roll → voiceover → subtitles → render).
- History of all runs, including runs started from the CLI, with their status.
- Resume a failed, cancelled or interrupted run from the step where it stopped; cancel a queued or running job.
- Preview finished videos in the browser and download them.
- Show each clip's source and licence details from `sources.json`.
- A setup status panel showing whether API keys, FFmpeg and BGM are present (never showing key values).
- A launcher script to start backend and frontend together on Windows.

Assumptions (adjust before apply if wrong):
- Local, single-user tool: the backend listens on `127.0.0.1` only and has **no authentication**. Exposing it on a network or the internet is out of scope.
- Progress updates by polling every ~2 seconds; push (SSE/WebSocket) is out of scope.
- No editing of the generated script before rendering, no BGM upload, no deleting runs, no YouTube upload in this change.
- Depends on `build-faceless-video-pipeline`; that change should be archived before this one is archived.

## Capabilities

### New Capabilities
- `video-jobs`: Running pipeline runs as managed background jobs: queueing, single-worker execution, step progress, cancel, resume, persistence across server restarts, and run history including CLI runs.
- `web-api`: The HTTP API the UI uses: job endpoints, option lists (voices, BGM tracks), setup status, run sources, and safe video streaming/download.
- `web-ui`: The browser interface: new-video form, job progress view, run history, video player and download, sources view, and setup status.

### Modified Capabilities
- `pipeline-orchestration`: adds a `--no-bgm` option so a run can render without music (needed for the UI's "no music" choice). All existing CLI behaviour is unchanged. This capability is introduced by `build-faceless-video-pipeline`, which must be archived first.

## Impact

- New code: `fast_api/app/` (originally `webapi/`), `web/`, `run-web.ps1`, tests under `fast_api/tests/api/` and `web/`.
- Project reorganised: all Python code moved into `fast_api/`; `rust_api/` reserved (empty); `.env`, `assets/`, `output/` stay at the repository root.
- New Python dependencies (in a separate `fast_api/requirements-web.txt`): `fastapi`, `uvicorn`; `httpx` for tests.
- New toolchain: Node.js (≥20) and npm for the frontend; `node_modules/` and `.next/` ignored.
- Runtime: each job runs the existing CLI as a child process, so pipeline load (Whisper, FFmpeg) is unchanged; only one job runs at a time.
- New files per run: `job.json` and `job.log` inside the run's workspace in `assets/temp/`.
- README gains a "Web UI" section.
