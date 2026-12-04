# Design

## Context

- **Scene render.** The render step fits each scene's clip to its planned duration in one FFmpeg pass per scene:
  - plain mode: `render.normalise_command`
  - effects mode: `effects.scene_command`
  Both read the clip with `-stream_loop -1` and cut it with `-t`, so a short clip restarts mid-scene. Both scale with `force_original_aspect_ratio=increase` and crop.
- **Sourcing order.** B-roll sourcing runs before voiceover, so exact scene durations are not known when clips are chosen. Durations come from `durations.json`, written by the voiceover step (or by `timing.write_non_narrated_durations` when voiceover is off).
- **Stage reuse.** Stage reuse is decided by `Workspace.done()` and by the render fingerprint (`render.render_fingerprint`).
- **HTTP access.** `job_or_404(job_id, workspace_id)` enforces tenant access. `/sources` is the model for a per-job, read-only JSON route.

## Goals / Non-Goals

**Goals**
- Never restart a clip inside a scene, while keeping every scene at its exact planned length.
- Show whole clips on canvases of a different shape, with a predictable rule.
- Produce a cheap, deterministic technical report for every render, without blocking jobs.

**Non-Goals**
- Loudness normalisation.
- Visual relevance scoring.
- Machine-learned quality scores.
- Changing the step list (still five steps).

## Decisions

### 1. Fill plan per scene

Inputs:
- `D`: the scene's planned duration
- `L`: the main clip's measured length (ffprobe, during render)
- `F`: the fill clip's length, if a fill clip exists

The plan is computed in this order:
1. If `L ≥ D`: play the main clip at speed 1 and trim it to `D` (as today).
2. Otherwise, set `speed = max(0.75, L / D)`. The slowed main clip covers `L / speed`.
3. If time remains and a fill clip exists: play the fill clip at speed 1 for `min(F, remaining)`.
4. If time still remains: hold the last frame (`tpad=stop_mode=clone`) for exactly the remainder.

Plan output: `{speed, main_seconds, fill_seconds, hold_seconds}`.

Why this order:
- Slowing by up to 25% is barely noticeable in stock B-roll.
- A second shot looks intentional.
- A hold is the least visible fallback and never jumps backwards.
- Reverse playback (ping-pong) was rejected: it needs the whole clip in memory and looks unnatural for people and vehicles.

FFmpeg:
- Remove `-stream_loop -1` from both scene commands.
- Slow the clip with `setpts=PTS/speed`.
- Join the main and fill segments with the `concat` filter inside the scene graph, after each is framed.
- Apply `tpad` last, then `-t D`, so the scene is exactly `D` long.

Plain and effects modes share one helper, `scene_fill_plan(...)`. In effects mode:
- The cutaway overlay, key text and fades are applied after fill, on the combined stream.
- The zoom/pan expression uses `D`, unchanged.

The plan is written to `render/fill_plan.json`, a list per scene, so QA and the timeline manifest can read it.

### 2. Fill clips during B-roll

- After downloading a main clip, probe its length.
- Estimate the scene's length:
  - narration on: `words / language.words_per_minute × 60`
  - narration off: `target_duration / scene_count`
- If `L / 0.75 < estimate × 1.25`, find one more candidate from the same provider search results (same keyword order as `source_scene`):
  - The candidate must not be in `used`.
  - Download it as `clips/fill_NN.mp4`.
  - Add `{provider, video_id, page_url, author, keyword, license_url}` under the scene record's `fill` key.
- The 1.25 margin covers the estimate's error.
- A failed or missing fill is logged and skipped; the scene falls back to the hold.
- The fill clip's identity is added to `used`.
- Intelligent mode uses the next ranked candidate.

`/sources` (API and DB fallback) exposes `fill` through a whitelist like `public_cutaway`. `public_cutaway` can be reused as is: same fields, same URL checks.

Reuse checks:
- The B-roll step is not "done" if a record has `fill` but its file is missing.
- A run sourced before this change has no `fill` keys, so it is still considered done, and its short scenes use slow + hold.

### 3. Framing (`FRAME_FIT`)

- `Settings.frame_fit` accepts `auto`, `crop` or `blur`, validated in `__post_init__`. It is added to `.env.example`, a CLI `--frame-fit` flag and the job options (stored, like `frame_rate`).
- Cropped fraction: `1 − min(clip_ratio/canvas_ratio, canvas_ratio/clip_ratio)`. `auto` chooses blur when this is above 0.25.
- The blur filter graph per segment:
  `split[a][b]; [a]scale=W:H:force_original_aspect_ratio=increase,crop=W:H,boxblur=20:2,eq=brightness=-0.15[bg]; [b]scale=W:H:force_original_aspect_ratio=decrease[fg]; [bg][fg]overlay=(W-w)/2:(H-h)/2`
- Each segment (main and fill) decides its own framing from its own shape.

Render fingerprint:
- The fingerprint gains `frame_fit` only when it is not `crop`. This keeps legacy fingerprints equal for `crop`.
- The default is `auto`, so legacy runs resumed with defaults re-render once. This is accepted, because the result changes visibly.

API and studio:
- The API `POST /api/jobs` accepts an optional `frame_fit` (`auto|crop|blur`). An invalid value returns `422` with the field error on `frame_fit`.
- The studio has no control in this change; the installation default applies.

### 4. QA (`pipeline/qa.py`)

QA runs inside `render_video` after the output is atomically written and before the fingerprint is saved. It runs one FFmpeg analysis pass over the final MP4:

- `-vf blackdetect=d=0.5:pix_th=0.10,freezedetect=n=0.003:d=3`
- `-af silencedetect=n=-50dB:d=2,ebur128=peak=true`
- `-f null -`

stderr is parsed with fixed regexes. Video-only videos skip the audio filters.

Further checks, without FFmpeg:
- Length, from ffprobe.
- Captions, from `render/subs.srt`, parsed with the existing SRT helpers.
- Held scenes, from `render/fill_plan.json`. A freeze interval overlapping a planned hold by at least 80% is not reported as frozen.

Report schema (`qa.json`, version 1):
```json
{"version":1,"status":"passed|warnings|unavailable","created_at":"ISO-8601",
 "checks":[{"id":"duration|black_frames|frozen_frames|silence|loudness|true_peak|caption_timing|held_scene",
            "ok":false,"message":"plain text","details":{"start":12.0,"end":13.2,"scene":4,"value":-23.1}}],
 "reason":"only when unavailable"}
```

- `details` holds numbers and scene indexes only.
- Messages are built from templates. They never include paths or tool output.
- A QA exception is caught: QA writes `{"status":"unavailable","reason":"Quality analysis failed"}`, logs a warning, and the render step still finishes.

Reuse: `Workspace.done("render")` does not require `qa.json`. A render that is reused keeps its existing report.

### 5. HTTP route (frozen contract addition)

`GET /api/jobs/{job_id}/qa`
- Auth: same dependency as `/sources` (`current_auth`); tenant check with `job_or_404(job_id, context.workspace_id)`.
- `200`: the `qa.json` object above, filtered through a whitelist:
  - top-level keys `version`, `status`, `created_at`, `checks`, `reason`
  - per check `id`, `ok`, `message`, `details`
  - details keys `start`, `end`, `scene`, `value`, `expected`, `limit`, all numbers
- `404 {"detail":"Quality report not available"}`: the job is not succeeded, the report is missing, or the report is invalid.
- `404 {"detail":"Job not found"}`: the job is not accessible (the existing `job_or_404` behaviour).
- `401`: not signed in (existing behaviour).

### 6. Studio

- `web/lib/api.ts` gains `qa(jobId)`. It returns `null` on 404.
- `JobView` loads the report with SWR only for succeeded jobs and renders a "Quality checks" panel under the player:
  - a passed state with a check icon
  - a warnings list, with times formatted `m:ss`
  - or an "unavailable" note
- Copy comes from a map keyed by check `id`. The server `message` is the fallback.

## Risks / Trade-offs

- **Extra time.** QA adds one decode of the final video: roughly 0.3–1× real time on CPU. It is accepted as the cost of the report.
- **Wrong length estimate.** A wrong estimate can skip a needed fill clip; the hold covers the gap and QA reports it.
- **Blur-fill style.** Blur-fill changes the look of existing installs on upgrade (default `auto`). `FRAME_FIT=crop` restores the old look.
- **Freeze false positives.** Very static stock shots may trigger freeze warnings. The threshold is 3 seconds, and the findings are warnings only.

## Migration Plan

- No database migration.
- Existing runs:
  - Reused renders keep no report, so `/qa` returns 404 and the UI note says so.
  - Any re-render produces a report.
- Rollback: set `FRAME_FIT=crop`. QA files are ignored by older code.

## Open Questions

- None blocking. Thresholds (0.75× speed, 25% crop, −18…−10 LUFS) are starting values to tune after the human viewing review.
