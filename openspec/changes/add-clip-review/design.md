# Design

## Context

Visual fallback scenes may be photos or cards; a swap to a stock video writes `kind: "video"`.

See proposal.md (Why) and `specs/`. How the current code works:
- `pipeline/broll.py`:
  - `search_pexels` and `search_pixabay` request `per_page=10`, build `Clip(provider, video_id, page_url, author, keyword, download_url, width, height)` and return them ranked by `_rank()`.
  - `source_scene()` returns the first unused clip and drops the rest.
  - `source_broll()` writes `clips/scene_NN.mp4` and `sources.json`.
  - No thumbnail, preview or duration is kept.
- `pipeline/cli.py` `run_pipeline()` loops over `STEPS`, skipping steps that are done on resume. Success means the final MP4 exists.
- `app/runner.py`:
  - Launches `main.py <topic> --resume <ws> …` and parses the log lines `Starting step`, `Finished step`, `Skipping completed step` and `Step X failed`.
  - On exit, it sets `succeeded` if the output exists, otherwise `failed` (or `interrupted` if stopping).
  - Resume is allowed from `failed`, `cancelled` and `interrupted`.
- The web job page is `JobView` in `web/components/studio.tsx`. It polls every 2 s while the job is queued or running.
- The concurrent changes `add-postgres-job-store` and `add-temp-retention` touch `jobs.py`, `main.py` and `workspace.py`.

## Goals / Non-Goals

**Goals:** pause before render without breaking resume, retention or Postgres; swap with no stray downloads (only listed candidates); no extra provider calls unless the user searches.

**Non-Goals:** editing the timeline or script, trimming clips, reordering scenes, reviewing again after a render, automatic library matching, reviewing from the CLI.

## Decisions

### Pause = `--stop-before render` in the CLI, parsed by the runner
`run_pipeline(..., stop_before=None)`: when the loop reaches `stop_before` and that step is not already done, it logs `Paused before step render in workspace <path>`, prints the path and returns 0. The runner adds `--stop-before render` when `job.options.review_clips` is true and `job.options.get("approved")` is not. When the process exits it checks the log, and if it saw `Paused before step render`, it sets `status = "awaiting_review"`, keeps `render = "pending"`, and doesn't call it a failure. This is checked before the output-exists success check.
*Alternative:* pausing inside the backend by running steps in process. Rejected for the same isolation reasons as `add-web-ui`.

### Candidates come from searches already made
- `Clip` gains `thumbnail_url`, `preview_url` and `duration` (all optional).
- Pexels mapping:
  - thumbnail = `video.image`
  - preview = the smallest `video_files` entry that is at least 360p
  - duration = `video.duration`
- Pixabay mapping:
  - thumbnail = `videos.tiny.thumbnail` if present, else `https://i.vimeocdn.com/video/{picture_id}_640x360.jpg` when `picture_id` exists, else empty
  - preview = `videos.tiny.url`
  - duration = `duration`
- `source_scene()` returns `(chosen, ranked_candidates)` instead of just the clip. `source_broll()` writes `candidates.json` as `[{scene, keyword, candidates:[…≤6]}]`, with the chosen clip first, atomically and next to `sources.json`.
- `Workspace.done("broll")` is unchanged, so `candidates.json` is optional. Older runs without it still review fine, with only the current clip and search.

### Review API (FastAPI, `app/review.py` router)
All routes validate the job ID as today and require `status == "awaiting_review"`, otherwise they return 409.

| Route | What it does |
|---|---|
| `GET /api/jobs/{id}/review` | `{scenes:[{index, narration, duration, keyword, current:{…source, width, height, clip_duration, url:"/api/jobs/{id}/scenes/{n}/clip"}, candidates:[…]}]}`. `duration` comes from `durations.json`; `clip_duration` from `ffprobe` (cached in `review_cache.json`) |
| `GET /api/jobs/{id}/scenes/{n}/clip` | serves `clips/scene_NN.mp4` with Range support (same as the video route) |
| `POST /api/jobs/{id}/scenes/{n}/search` `{keyword}` | calls `search_pexels` and then `search_pixabay` with the job's format and resolution, merges new results into that scene's candidates (de-duplicated, keeping at most the 12 newest) and returns them |
| `GET /api/library` | lists library files: `{path (POSIX, relative), folder, size, duration}`. Durations are probed lazily and cached by mtime |
| `POST /api/jobs/{id}/scenes/{n}/clip` `{provider, video_id}` or `{library_path}` | swaps the clip |
| `POST /api/jobs/{id}/approve` | sets `options.approved = true`, then `status = "queued"`, and enqueues the job |

**Swap safety:**
- Stock clips: the `(provider, video_id)` pair must be in that scene's `candidates.json`. The download URL comes from that saved record, never from the client.
- Library clips: the path must resolve to a file under `assets/library/` with an allowed extension. This uses the same resolve-and-parent check as job IDs.
- Duplicates: a clip is rejected if another scene's `sources.json` record has the same `(provider, video_id)` or the same library path.
- Writes:
  - The new clip is written via `atomic_output` to `clips/scene_NN.mp4`, then the `sources.json` record is replaced (`write_json`).
  - The render step has never run for this workspace, so no stale `render/scene_NN.mp4` exists. The swap still deletes `render/scene_NN.mp4` defensively if present.
- A per-job lock (the store lock) is held during a swap, so approve and swap cannot interleave.

Library `sources.json` record: `{scene, provider:"library", video_id:"<relative path>", page_url:"", author:"", keyword:<scene keyword>, licence:"user-provided"}`.

### Status and option plumbing
- `CreateJob` gains `review_clips: bool = False`.
- Allowed statuses gain `awaiting_review`.
- `cancel()` allows `awaiting_review` (no process to kill; it just sets `cancelled`).
- `resume()` keeps its rules. Since `approved` isn't set, a resumed reviewed job pauses again.
- The step parser also maps `Skipping completed step` (unchanged).
- With Postgres, `options` is JSON and `status` a string, so no migration is needed beyond accepting the value. If the Postgres change has a status CHECK constraint, add `awaiting_review` in a small migration (a task covers it).

### Frontend
- Form: a checkbox "Review clips before render".
- `Badge`: a new `awaiting_review` label "Needs review". History filter option added.
- Polling stops on `awaiting_review`, like other non-running statuses.
- `JobView`: when the status is `awaiting_review`, render a `ClipReview` panel (one card per scene) containing:
  - the narration and a duration chip
  - a `<video controls preload="metadata">` for the current clip and a "will loop" chip when `clip_duration < duration`
  - a candidate strip (thumbnail `<img>`; hover or click plays the `preview_url` in a small `<video muted>`)
  - "Use this" buttons
  - a keyword search input
  - a "My library" picker (modal list with a folder filter)
  - a sticky footer with **Approve & render**
- Thumbnails and previews load directly from the Pexels and Pixabay CDNs (plain `<img>`/`<video>`, so no Next image domain config is needed).

### Library folder
`assets/library/` is created with `.gitkeep`. `.gitignore` gets `assets/library/*` and `!assets/library/.gitkeep`. Retention never touches it (retention only works inside `assets/temp/`).

## Risks / Trade-offs

- [Pixabay thumbnail field naming has varied across API versions] → fall back as above and test with a fixture that has each shape; an empty thumbnail still shows a text card.
- [Preview URLs expire or are blocked by hotlink rules] → only display is affected; the swap uses the saved download URL, and the failure shows an error with the clip unchanged.
- [User-provided library clips may carry copyright risk] → the licence note says `user-provided`, and the UI shows "You are responsible for rights to library clips".
- [Large library folders are slow to probe] → probe lazily and cache by `(path, mtime, size)`. The list is paged at 100.
- [Overlap with concurrent changes in `main.py`/`runner.py`/`jobs.py`] → the review routes go in a separate router module. Runner changes are limited to the pause detection, flag and approve. Read current files before editing.
- [Old runs paused by hand with the CLI] → they appear as CLI history entries without `review_clips`. Review is offered only for web jobs in `awaiting_review`. CLI users resume with `--resume`.

## Migration Plan

Additive. Existing jobs and workspaces are unaffected; `candidates.json` exists only for runs sourced after this change. Rollback: remove the router, the flag and the UI panel. Jobs left in `awaiting_review` can then be finished with `.\run.ps1 cli --resume <workspace>`.
