# Proposal

## Why

The biggest quality gap in generated videos is footage relevance: each scene gets the first stock clip that matches a 1–3 word keyword, and a single bad clip means re-running the whole job. Tools like Pictory let users swap scenes before export. Letting the user check each scene's clip, and swap it, before the final render fixes most bad clips. It costs little extra time and no extra rendering.

## What Changes

- New job option **"Review clips before render"** on the new-video form (off by default). Jobs without it behave exactly as today.
- With review on, the job runs script, B-roll, voiceover and subtitles, then pauses with a new status **`awaiting_review`** instead of rendering.
- When sourcing B-roll, the pipeline now saves the alternative search results it already fetches (up to 6 per scene, with thumbnail and preview URLs) in `candidates.json`. Previously only the first match was kept and the rest were thrown away.
- A review screen on the job page lists each scene with:
  - its narration and narration length
  - the current clip (playable)
  - alternative candidates (thumbnail and preview)
  - a keyword search box for new candidates
  - a **My library** picker for the user's own clips
- **Local library**: video files the user puts in `assets/library/` (any sub-folders) can be picked for any scene. The user is responsible for the rights to these files, and their licence note is recorded as "user-provided".
- Swapping a clip replaces `clips/scene_NN.mp4` and that scene's `sources.json` record. A clip already used by another scene in the job cannot be chosen.
- **Approve & render** re-queues the job, which skips the finished steps and renders with the chosen clips.
- New CLI option `--stop-before render` makes the pipeline pause cleanly (exit 0) before rendering. A later `--resume` finishes the render. The web studio uses this to pause.

Assumptions (adjust before apply if wrong):
- No timeline editor, trimming, reordering, or script and narration editing in this change.
- Picking from the local library is manual only. Automatic matching of library clips by keyword or filename is a possible later change.
- Candidate thumbnails and previews are loaded in the browser directly from Pexels and Pixabay CDN URLs. Only the chosen clip is downloaded.
- Clip review is a web studio feature. The CLI gets only the pause flag.

## Capabilities

### New Capabilities
- `clip-review`: Reviewing and swapping scene clips before rendering: the review data, candidate and keyword search, local library clips, swap rules, and approval.

### Modified Capabilities
- `broll-sourcing`: also records ranked alternative candidates per scene (with preview data) in `candidates.json`.
- `pipeline-orchestration`: adds `--stop-before render`, a clean pause that exits 0 and logs a pause line.
- `video-jobs`: the status lifecycle gains `awaiting_review`; a review option on jobs; approval re-queues the job.

## Impact

- Backend: `fast_api/pipeline/broll.py` (keep candidates and preview fields; search and download one candidate), `fast_api/pipeline/cli.py` (stop-before), `fast_api/pipeline/workspace.py` (`candidates.json` path, library folder), `fast_api/app/runner.py` (pause line → `awaiting_review`; approval), `fast_api/app/main.py` and `schemas.py` (review endpoints and option).
- Frontend: job page review panel, form checkbox, a status badge for `awaiting_review`, history filter.
- New folder `assets/library/` (git-ignored except `.gitkeep`).
- Stock API usage: each review keyword search costs one provider search call. Each swap downloads one clip.
- Works with the other in-progress changes:
  - Retention never prunes runs without a final video, so paused runs are safe.
  - With Postgres, `awaiting_review` is just another status value, and candidates stay in the workspace file.
- Depends on `build-faceless-video-pipeline` and `add-web-ui`. Archive after both.
