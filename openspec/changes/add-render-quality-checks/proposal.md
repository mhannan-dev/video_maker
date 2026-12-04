# Proposal

## Why

Three problems are visible in finished videos today:

- **Visible loops.** When a stock clip is shorter than its scene, the render plays it with `-stream_loop -1`. The clip jumps back to its first frame in the middle of the scene. Both the plain render (`normalise_command`) and the effects render (`scene_command`) do this.
- **Heavy cropping.** Every clip is scaled to fill the canvas and cropped. A landscape clip in a vertical video keeps only about a third of its width, so subjects are often cut off.
- **No check after rendering.** A job succeeds as soon as an MP4 exists. Black frames, frozen frames, long silences, wrong length, or loudness far from platform targets are only found by watching the video.

## What Changes

- **No looping.** A scene whose clip is too short is filled in this order:
  1. Slow the clip down, but never below 0.75× speed.
  2. Play a second clip for the same scene, sourced during B-roll from the same search.
  3. Hold the last frame for whatever time remains.
  A clip is never restarted inside a scene. This applies to both the plain and the effects render.
- **Fill clips during B-roll.** If a downloaded clip is shorter than the scene's estimated length, B-roll sourcing downloads one extra unused clip for that scene. Its provenance is recorded like the main clip's.
- **Blur-fill framing.** A new `FRAME_FIT` setting (`auto`, `crop` or `blur`, default `auto`) controls how a clip that doesn't match the canvas is framed:
  - With `blur`, the whole clip is shown, centred on a blurred, darkened, cropped copy of itself.
  - With `auto`, blur-fill is used only when cropping would discard more than 25% of the clip's width or height; otherwise the clip is cropped as today.
- **Quality report.** After the final MP4 is written, the render step measures it and writes `qa.json` in the run workspace:
  - duration against the expected length
  - black frames and frozen frames
  - long silences during narration
  - integrated loudness and true peak
  - caption timing
  - scenes that needed a frame hold
  Every finding is a **warning**. QA never fails a job, and a QA error is recorded as "unavailable".
- **API and studio.**
  - New read-only route `GET /api/jobs/{job_id}/qa`.
  - The job page shows a "Quality checks" panel listing warnings in plain language.
- **Resume.**
  - `FRAME_FIT` is part of the render fingerprint, so changing it re-renders.
  - A missing `qa.json` alone does not re-render. It is regenerated on the next render.
- Folders touched: `fast_api/` and `web/` only.

**Out of scope:**
- Automatically correcting loudness (normalising it to a target). This change only measures loudness.
- Visual relevance scoring.
- Duplicate detection, licence registry and the timeline manifest. These are in `add-timeline-manifest`.

## Capabilities

### New Capabilities
- `scene-fill`: how a scene is filled when its footage is shorter than the scene (speed limit, fill clip, last-frame hold, no looping) and how footage that doesn't match the canvas is framed (`FRAME_FIT`).
- `render-quality-report`: the automatic post-render checks, the `qa.json` report, its HTTP route and its display in the studio.

### Modified Capabilities
<!-- None: openspec/specs/ has no archived capabilities yet. -->

## Impact

- `fast_api/pipeline/render.py`, `fast_api/pipeline/effects.py`: fill plan (speed, fill clip, hold) and blur-fill filter in both scene commands.
- `fast_api/pipeline/broll.py`: probe clip length; download a fill clip when the clip is short; record its provenance.
- New `fast_api/pipeline/qa.py`: FFmpeg-based measurements (`blackdetect`, `freezedetect`, `silencedetect`, `ebur128`) and caption checks.
- `fast_api/pipeline/config.py`, `.env.example`: `FRAME_FIT`.
- `fast_api/app/main.py`: `GET /api/jobs/{job_id}/qa`.
- `web/lib/types.ts`, `web/lib/api.ts`, `web/components/studio.tsx`: Quality checks panel.
- Render time rises by roughly one extra decoding pass of the final video for QA.
- No new Python dependencies; no database migration.
- Related changes:
  - `add-automatic-video-effects`: its scene command gets the same fill and framing rules.
  - `add-visual-fallbacks`: its photo and card scenes don't need fill clips.
  - `add-timeline-manifest`: it records the fill plan and framing per scene.
