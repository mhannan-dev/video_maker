# Design

## Context

See proposal.md (Why). Current state:

- `pipeline/render.py` hard-codes the rate in two places:
  - `normalise_command` uses `...crop=W:H,fps=30,setsar=1` for every scene clip.
  - `mix_command` passes `-r 30` for the final MP4.
- Pass 2 joins the scenes with the concat demuxer and `-c copy`. That only works because every scene clip shares a size, codec, time base and frame rate.
- Settings precedence lives in `Settings.load` (defaults < `.env` < environment < overrides). Each field is read from the environment by its upper-cased name. Integers go through `_INT_FIELDS`.
- The web runner (`app/runner.py::command_for`) turns persisted job options into CLI flags. Job options are a JSON column (`app/db.py`), so a new option key needs no migration.
- `/api/options` already returns `resolution_presets` and `defaults.resolution`. The Generate Video form and job detail live in `web/components/studio.tsx`.

## Goals / Non-Goals

**Goals:**
- One setting, `frame_rate`, flows from `.env`/CLI/API to both FFmpeg passes.
- With the default of 30, the FFmpeg arguments are byte-for-byte the same as today, so nothing regresses.

**Non-Goals:**
- Motion interpolation (`minterpolate`) or optical-flow frame synthesis. It is too slow and causes artefacts on stock footage.
- Variable frame rate output, NTSC fractional rates, and per-scene frame rates.
- Choosing stock clips by their native frame rate in `broll.py`. It could be a later optimisation for 60 fps; for now clips are picked as before.

## Decisions

### 1. Integer presets `{24, 25, 30, 60}`, not a free number
- **Why:** a small allow-list keeps the API contract and UI simple. Each preset maps to a real delivery target (cinema, PAL broadcast, web standard, smooth motion), and it avoids rates like 7 or 120 that players and platforms handle badly.
- **Alternatives:**
  - A free integer in a range: harder to test and gives no clear guidance to users.
  - Fractional NTSC rates: they need rational time bases (`30000/1001`) all the way through the concat, and no current user target needs them.

### 2. Names: `frame_rate` everywhere, CLI `--fps`
- `Settings.frame_rate: int = 30` is read from `FRAME_RATE` by the existing upper-case mapping and added to `_INT_FIELDS`.
- `__post_init__` rejects values outside the presets with `FRAME_RATE must be one of 24, 25, 30, 60, got …`.
- The CLI adds `--fps` with `type=int, choices=(24, 25, 30, 60)`, mapped to the `frame_rate` override. `--fps` is the familiar FFmpeg/creator term; the API and settings use the explicit `frame_rate`.
- **Alternative:** `VIDEO_FPS`. Rejected because it breaks the field-name = env-name convention that `Settings.load` relies on.

### 3. Conform in pass 1, re-assert in pass 3
- `normalise_command(source, destination, duration, resolution, frame_rate)` emits `fps={frame_rate}`. Every scene is conformed before the concat, so `-c copy` stays valid.
- `mix_command` emits `-r {frame_rate}`. The subtitles filter can't change the rate, but the explicit output rate keeps a constant frame rate and matches the current command structure.
- The FFmpeg `fps` filter drops or duplicates frames to match the rate, which is the behaviour the spec describes. Scene lengths still come from `-t duration`, and the final `-t` is the voiceover duration, so the total length is unaffected. Each scene boundary can be off by at most one frame (≤ 41.7 ms at 24 fps), as it already is at 30.
- **Alternative:** a single `-r` on the final pass only. Rejected because clips at mixed rates would make the `-c copy` concat produce timestamp jumps and stutter.

### 4. Persisted job option with an explicit fallback
- `CreateJob.frame_rate: Literal[24, 25, 30, 60] = 30`. Pydantic returns a standard `422` on `body.frame_rate` for any value outside the presets, such as `50` or `29.97`. A test pins how a numeric string like `"30"` is handled, so the contract doesn't change by accident when Pydantic is upgraded.
- `create_job` stores `"frame_rate": body.frame_rate` in the job options.
- `command_for` always passes `--fps str(options.get("frame_rate", 30))`. A web job created before this change therefore renders at 30, even if `.env` later sets a different `FRAME_RATE`. This is what the spec's "Older job" scenario requires.
- The API default is a literal 30, not the install default. This matches how `resolution` defaults to `720p` in the schema while the form sends the value shown. The form always sends `defaults.frame_rate` from `/api/options`, so `.env` still sets what web users get by default.
- CLI-only workspaces (`JobStore` legacy listing) report `settings.frame_rate`, the same way they already report `format` and `voice` from the current settings.

### 5. HTTP contract changes (for the frozen contract)

`POST /api/jobs`
- **Request body:** new optional field `frame_rate`, an integer, one of `24 | 25 | 30 | 60`, default `30`.
- **Errors:** any value outside the presets, including a fractional number, returns `422`, using the existing validation error shape, with `loc: ["body","frame_rate"]`.
- Otherwise unchanged: `201` with the job body.

`GET /api/jobs`, `GET /api/jobs/{id}`
- `options.frame_rate` (integer) is present on every job.
- For jobs stored before this change, the field is added when the job is read (`30` for web jobs, the install default for CLI-only workspaces). Stored rows are not rewritten.

`GET /api/options`
- New `frame_rate_presets`:
  ```
  [{"value":24,"label":"24 fps · Cinematic"},
   {"value":25,"label":"25 fps · Broadcast (PAL)"},
   {"value":30,"label":"30 fps · Standard"},
   {"value":60,"label":"60 fps · Smooth motion"}]
  ```
- New `defaults.frame_rate`: an integer equal to the install default `FRAME_RATE` (30 when unset).
- Status codes are unchanged.

No new routes. Auth, CSRF and workspace scoping are unchanged.

### 6. Web UI
- `web/lib/types.ts`:
  - `type FrameRate = 24 | 25 | 30 | 60`
  - `NewJob.frame_rate`
  - `JobOptions.frame_rate?`
  - `StudioOptions.frame_rate_presets` and `defaults.frame_rate`
- `studio.tsx`:
  - A "Frame rate" `<select id="frame-rate">` sits right after "Video resolution", with the same field markup.
  - Hint: "Higher frame rates take longer to render and make larger files. Stock footage is usually 24–30 fps."
  - The value is parsed to a number before it is sent.
- Job detail adds a "Frame rate" entry ("30 fps") next to the format and resolution it already shows.
- All calls go through `web/lib/api.ts`, with no backend-specific logic, as the Phase 1 rules require.

## Risks / Trade-offs

- **60 fps roughly doubles encode time and file size** → the UI hint warns about it, and the default stays 30. No hard block is added, because 1440p60 is a legitimate choice on a fast machine.
- **60 fps from 24–30 fps footage only duplicates frames, so it gives no real smoothness** → the hint says so. Choosing clips by frame rate is a recorded non-goal.
- **In-flight changes assume 30 fps** (`add-data-graphics`, `add-optional-voiceover`, `add-video-canvases`) → whichever change lands second replaces its `30` with `settings.frame_rate`. The specific spots are:
  - the graphics clip rate and its test assertion
  - the voiceover-free frame budget `round(target_duration * frame_rate)`
  - the canvas render test's `fps=30` check, which becomes `fps={rate}`

  This change does not edit their artifacts.
- **Resume consistency:** a workspace whose scene clips were rendered at one rate and resumed with another would mix rates in the concat → this is prevented by passing the job's stored rate on every resume. CLI users who resume with a different `--fps` are re-rendered from pass 1, because `render` is re-run whenever its output MP4 is missing. Partial scene files are temporaries, not resume points.

## Migration Plan

- No database migration (options are JSON).
- Deploy order doesn't matter: the backend accepts requests without `frame_rate`, and the web form only sends it once `/api/options` lists presets.
- To roll back, revert the change. Jobs stored with `frame_rate` keep the extra JSON key, which older code ignores.
