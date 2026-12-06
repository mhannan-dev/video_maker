# Proposal

## Why

Every video is rendered at a fixed 30 fps, hard-coded in two FFmpeg commands in `pipeline/render.py`. Creators can't pick 24 fps for a cinematic look, 25 fps for PAL/broadcast delivery, or 60 fps for smooth motion in fast-paced short-form content, and nothing in `.env`, the CLI, the API or the web UI exposes the setting.

## What Changes

- Add a per-run **frame rate** setting with four presets: `24`, `25`, `30` (default) and `60` fps.
  - Install default via `.env` (`FRAME_RATE`), CLI flag `--fps`, and an optional `frame_rate` field on `POST /api/jobs`.
  - Unknown values are rejected (`422` in the API, a CLI usage error, or a configuration error naming `FRAME_RATE`).
- The renderer conforms every scene clip and the final MP4 to the chosen frame rate instead of the fixed 30. Frames are dropped or duplicated to match. There is no motion interpolation.
- `/api/options` returns the frame-rate presets and the default. The Generate Video form gets a "Frame rate" select next to "Video resolution", with a hint that 60 fps takes longer to render and makes larger files.
- The job detail page shows the job's frame rate. Jobs created before this change, and CLI-only workspaces, show `30 fps`.
- The default stays 30 fps, so existing jobs, CLI runs and resumed workspaces render exactly as before.

Assumptions (recommended defaults; confirm before apply if wrong):

- Only the four integer presets are offered. NTSC fractional rates (23.976 / 29.97 / 59.94) and free-form values are out of scope.
- Every resolution can be combined with every frame rate, including 1440p at 60 fps. The UI warns about render time instead of blocking it.
- A resumed job keeps the frame rate it was created with. Changing the frame rate of a finished video is out of scope.
- Stock footage shot at a lower frame rate than the target does not become smoother at 60 fps. The hint text says so.

## Capabilities

### New Capabilities

- `frame-rate`: The output frame-rate setting (presets, default, validation and precedence), how the rendered video conforms to it, and how it is chosen and shown in the API and web UI.

### Modified Capabilities

- None under `openspec/specs/` (the directory is empty). The "30 fps" wording in the in-flight `video-rendering` deltas (`build-faceless-video-pipeline`, `add-bilingual-language-support`) becomes "the run's frame rate (default 30 fps)". The new `frame-rate` capability owns that rule, and the design notes how the in-flight changes reconcile.

## Impact

- Folders: `fast_api/` and `web/` only. `rust_api/` and `laravel_rust_api/` are not touched (Phase 1).
- Pipeline:
  - `pipeline/config.py`: `frame_rate` setting with validation
  - `pipeline/cli.py`: `--fps` flag
  - `pipeline/render.py`: the normalise and mix commands use `settings.frame_rate`
- Backend:
  - `CreateJob.frame_rate` (optional, default 30)
  - `runner.command_for` passes `--fps`
  - job options persist `frame_rate`
  - `/api/options` adds `frame_rate_presets` and `defaults.frame_rate`
  - the `public()` job shape carries `options.frame_rate`
- Frontend:
  - `web/lib/types.ts`
  - the Frame rate select in `web/components/studio.tsx`
  - frame rate shown on the job detail page
- Docs: README and `.env.example` (`FRAME_RATE=30`).
- Dependencies: none.
- Tests:
  - config validation
  - CLI and runner flag mapping
  - render command arguments
  - an FFmpeg-marked integration test checking each output's frame rate with ffprobe
  - API validation and options
  - UI unit and e2e tests
- Coordination: `add-data-graphics` (graphic clips "at 30 fps"), `add-optional-voiceover` (frame budget `round(duration * 30)`) and `add-video-canvases` (the render test asserts `fps=30`) must use the run's frame rate once this change lands, whichever lands second.
