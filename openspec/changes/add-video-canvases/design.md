# Design

## Context

See `proposal.md` for motivation and `specs/video-canvas/spec.md` for the behaviour contract. Today `video_format` is a two-value string (`landscape`/`vertical`) validated in `pipeline/config.py`, mapped to pixels by `Settings.resolution`, used for provider orientation in `pipeline/broll.py`, passed through the CLI/API, and hardcoded again in `web/components/studio.tsx` for the picker, poster and player. `pipeline/render.py` already scales each scene to `force_original_aspect_ratio=increase` and `crop`s to the resolved `(width, height)`, so it needs no new geometry logic once dimensions are correct. Jobs store `options.format` as text; no schema migration is required for new values.

## Goals / Non-Goals

**Goals:**

- One authoritative canvas catalog used by config validation, dimension maths, CLI, API and options.
- Exact, predictable pixel dimensions for all five canvases that preserve today's landscape/vertical sizes.
- Stock sourcing and rendering that honour the chosen canvas without changing other pipeline behaviour.
- A picker, preview, player and history labels that stay consistent with the chosen canvas.

**Non-Goals:**

- Per-canvas subtitle typography, safe-area tuning, custom/user-defined ratios, or background letterboxing.
- New routes, database columns, migrations or dependencies.
- Changing duration, voice, music, caption or job-lifecycle behaviour.

## Decisions

### 1. One catalog, resolved in the pipeline

Add a `CANVAS_FORMATS` mapping in `pipeline/config.py` keyed by the existing identifiers, each with a display label, ratio text, short/long orientation and ratio pair. `Settings.__post_init__` validates `video_format` against its keys; `pipeline/cli.py` derives `--format` choices from the same keys; the FastAPI schema accepts the same identifiers. The web reads the catalog through `/api/options` instead of inventing a second list, with a local fallback only for rendering before options load.

Why: the current two formats are duplicated across Python, Pydantic and TypeScript, which is how drift happens. A single Python catalog that the API exports keeps business rules in the backend, as Phase 1 requires, and lets another backend serve the same options later.

Considered alternatives: a fixed size table per format/preset (many brittle rows) and duplicating the catalog in TypeScript (fast, but guarantees drift).

### 2. Short-edge resolution rule

Treat the preset (`720p`, `1080p`, `1440p`) as the short edge and derive the long edge from the canvas ratio, rounding each dimension to the nearest even pixel:

- Landscape 16:9: 1280×720, 1920×1080, 2560×1440 (unchanged).
- Vertical 9:16: 720×1280, 1080×1920, 1440×2560 (unchanged).
- Square 1:1: 720×720, 1080×1080, 1440×1440.
- Portrait 4:5: 720×900, 1080×1350, 1440×1800.
- Cinema 21:9: 1680×720, 2520×1080, 3360×1440.

Why: this formula reproduces every existing dimension exactly and makes new canvases predictable. Even rounding keeps `yuv420p` H.264 output valid. Portrait keeps the width as the short edge (a true 4:5 frame); cinema keeps the height as the short edge (a wide 21:9 frame).

Considered alternatives: treating the preset as the long edge (would change existing vertical output) and hardcoding full pixel tables (no benefit, more maintenance).

### 3. Canvas-driven stock orientation

`pipeline/broll.py` maps the canvas to the provider orientation: landscape/cinema → `landscape`, vertical/portrait → `portrait`, square → `square`. It sends the parameter to Pexels, which supports all three. Pixabay accepts no orientation parameter, so its existing dimension ranking continues to prefer clips closest to the canvas frame. `_choose_file`/`_rank` already operate from `settings.resolution`, so no new ranking code is needed.

Why: requesting the matching orientation improves source quality and reduces cropping; ranking already guarantees a sensible fallback when a provider cannot satisfy the requested shape.

### 4. HTTP contract changes (frozen-contract detail)

Only two existing routes change; there are no new routes.

| Method and path | Change | Request | Success | Errors |
|---|---|---|---|---|
| `POST /api/jobs` | `format` enum expands to `landscape`, `vertical`, `square`, `portrait`, `cinema` | same body, `format` optional, default `landscape` | `201` job whose `options.format` is the chosen value | `401` unauthenticated, `403` CSRF/origin, `422` unknown format or other invalid fields |
| `GET /api/options` | adds `format_presets` and keeps `defaults.format` | none | `200` with `format_presets` array of `{value,label,ratio,hint}` for all five canvases and `defaults.format` equal to `VIDEO_FORMAT` | `401` unauthenticated |

`GET /api/options` remains a safe read with no CSRF requirement. All other job, source, media and auth contracts are unchanged.

### 5. Frontend presentation

`VideoFormat` becomes a five-value union and `StudioOptions` gains `format_presets`. `NewVideoForm` renders the picker from that list (label, ratio, hint), sends the selected value, and drives the poster ratio. Shared helpers map a format to its ratio text for the poster, the finished-video class, the job-detail summary and the history table. `globals.css` gains sizing rules for `.format-icon`, `.idea-poster` and `.video-player` for `square`, `portrait` and `cinema`, reusing the existing landscape/vertical treatment.

Why: deriving labels and ratios from the backend catalog keeps the UI honest, and CSS aspect-ratio rules are the smallest change that keeps the preview and player accurate.

### 6. Backward compatibility

No migration: `options.format` is already text and old jobs keep `landscape`/`vertical`, both still valid. `Settings` defaults remain `landscape`, so an unset `VIDEO_FORMAT` behaves exactly as before. Existing tests that assert `square` is invalid must switch to a genuinely unknown identifier because `square` is now valid.

## Risks / Trade-offs

- [Odd dimensions from a ratio] → Always round width and height to even values; the chosen ratios already yield even numbers for every preset.
- [Providers lacking square footage] → Send square only to Pexels and fall back to existing dimension ranking on Pixabay.
- [Python/TypeScript enum drift] → Export the catalog through `/api/options` and add a test that asserts all five values are present.
- [Cinema frames look very short on mobile] → Cap player height like the vertical rule and verify the player and poster at mobile widths.
- [Subtitle legibility differs on new shapes] → Explicit non-goal; existing caption style is used unchanged and can be tuned in a later change.
- [Old test expects `square` to fail] → Update the fixture to an unknown value and add positive coverage for the new canvases.

## Migration Plan

1. Add the catalog and resolution maths in `pipeline/config.py`; expand CLI choices and Pydantic/API/options; update broll orientation.
2. Update the web type, form, presentation and CSS.
3. Update backend, frontend and Playwright baselines/docs.
4. Verify `pytest` (from `fast_api/`), and `npm test`, `npm run lint`, `npm run build`, `npx playwright test` (from `web/`), plus `openspec validate --all --strict`.
5. Rollback is code-only: revert the catalog/API/web changes. Existing jobs and media are untouched; no database downgrade is needed.

## Open Questions

None that affect the specs, approach or task breakdown.

## Coordination: frame rate

`add-frame-rate-option` made the output rate selectable (24/25/30/60, default 30). Task 4.1's render test must assert `fps={settings.frame_rate}` (`fps=30` only for default settings).
