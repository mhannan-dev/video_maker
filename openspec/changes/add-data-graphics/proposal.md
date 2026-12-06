# Proposal

## Why

Business, trade and economy explainers in the style of The Business Standard, Vox or Bloomberg depend on on-screen numbers: a figure that counts up, a bar or line chart, a cited source, and a consistent brand look. Today the pipeline can only lay stock footage under narration and captions, so every number exists only in the voiceover and nothing on screen says where a figure came from.

## What Changes

- Add optional **data graphics** to the script. When graphics are enabled, the script generator may attach one graphic to a scene: an animated number `counter`, a `bar` chart, or a `line` chart. Each graphic carries a title, unit, values and a mandatory source (`name`, `year`). The validator rejects graphics without a source, with non-finite values, or beyond the allowed count (at most one graphic per three scenes, and never more than four per video).
- Add a **graphics step** between `subtitles` and `render`. For each graphic scene it renders an animated clip, exactly as long as that scene's narration, at the job's format and resolution. Shapes are drawn as frames with Pillow; all text (title, labels, values, counter digits) is burned in with FFmpeg's libass, the same text engine the captions use, so Bangla and other complex scripts are shaped correctly.
- Graphic scenes use the rendered graphic instead of stock footage. B-roll sourcing skips them, so no provider call is spent on a clip that would be discarded.
- Add **editorial overlays** to the final render:
  - a `Source: <name>, <year>` tag on every graphic scene
  - an optional short `kicker` label (lower-third strip) on any scene the script marks
  - an optional brand logo watermark

  Overlays sit in layout zones that never overlap the caption area.
- Add a **brand kit** read from `.env`: `BRAND_PRIMARY`, `BRAND_ACCENT`, `BRAND_TEXT` (hex colours), `BRAND_FONT` (a font family in `assets/fonts/`), `BRAND_LOGO` (an image under `assets/brand/`) and `BRAND_LOGO_POSITION`. It applies to graphics and overlays. Unset values fall back to neutral defaults.
- Format numbers by language. English uses Western digits with K/M/B/T. Bangla uses Bengali digits with হাজার/লাখ/কোটি.
- Make graphics **opt-in per run**: CLI `--graphics`, `.env` `DATA_GRAPHICS=off|on` (default `off`), and a "Data graphics (beta)" toggle on the Generate Video form. With graphics off, the script prompt, the step list outcome and the rendered video are unchanged.
- Show the figures and their sources on the job detail page with the note: "Figures were written by AI. Check them before publishing."
- Editing a graphic in `script.json` and resuming the run re-renders only that graphic. Each graphic clip records a fingerprint of its spec, duration, resolution and brand kit, and a changed fingerprint makes the step not done for that scene.

Assumptions (recommended defaults; confirm before apply if wrong):

- Figures come from the script model, which can be wrong. This change does not fact-check them. It forces every figure to carry a named source, shows that source on screen, surfaces all figures for human review, and keeps graphics off by default. A topic may include the user's own figures, and the prompt tells the model to prefer them over its own.
- Supported graphic types are `counter`, `bar` (up to 8 bars) and `line` (2–24 points, one series). Other chart types are deferred.
- Bangla number words use the Indian grouping (লাখ = 10⁵, কোটি = 10⁷). English uses short scale.
- Brand kit settings live in `.env` for the whole install. Per-job brand overrides and a brand settings screen are deferred.
- Output stays at 30 fps and the existing 720p/1080p/1440p presets. 4K/60 fps is out of scope.

Out of scope (from the same wishlist, separate future changes): world and regional maps, trade-route and flow animation, CSV/Excel upload, article/PDF highlighter shots, auto-reframing a finished video to another aspect ratio, voice noise removal, 4K/60 fps export.

## Capabilities

### New Capabilities

- `data-graphics`: Graphic specs in the script, their validation and provenance rules, number formatting, and rendering animated counter, bar and line clips.
- `brand-kit`: Install-wide brand colours, font and logo, their validation, and their use by graphics and overlays.

### Modified Capabilities

- None under `openspec/specs/`, because that directory is currently empty. The ADDED requirements in this change's `script-generation`, `broll-sourcing`, `video-rendering`, `pipeline-orchestration`, `video-jobs` and `web-ui` delta specs extend capabilities introduced by the in-flight changes `build-faceless-video-pipeline` and `add-web-ui`, which must be archived first.

## Impact

- Pipeline:
  - `pipeline/script_gen.py`: prompt, validation and graphic schema
  - new `pipeline/graphics.py`: layout, frames, ASS text, fingerprint
  - new `pipeline/numbers.py`
  - `pipeline/broll.py`: skips graphic scenes
  - `pipeline/workspace.py`: new paths and `done("graphics")`; `done("broll")` counts only footage scenes
  - `pipeline/render.py`: per-scene clip choice, overlay ASS, logo overlay
  - `pipeline/config.py`: `DATA_GRAPHICS` and brand settings
  - `pipeline/cli.py`: `--graphics` and the new step
- Workspace files: `graphics/scene_NN.mp4` plus `graphics/scene_NN.json` (fingerprint), and `render/overlays.ass`. Existing workspaces without graphics resume unchanged, because the `graphics` step is complete when no scene has a graphic.
- Backend: the `CreateJob.graphics` boolean (default `false`) is passed to the runner as `--graphics`, and a `GET /api/jobs/{id}/graphics` endpoint returns the job's graphic specs and sources.
- Frontend: the Generate Video toggle and its warning copy, a "Figures & sources" panel on job detail, and a "Graphics" entry in the step labels.
- Dependencies: `Pillow` added to `fast_api/requirements.txt`. No new services and no network use during rendering.
- Assets: an optional `assets/brand/` directory for the logo. Bangla graphics need a Bengali-capable font in `assets/fonts/`, and preflight reports when none is found.
- Tests: validation, number formatting (English/Bangla), layout zones, frame rendering, fingerprint invalidation, broll skip, render command composition, CLI/API option passing, and frontend toggle/panel. Every test is offline.
- Coordination:
  - `add-subtitle-options` (planned) can move captions; overlay zones are computed from the caption position, so both changes share one layout function.
  - `add-saas-auth-tenancy` must apply its workspace scope to the new `/api/jobs/{id}/graphics` route.
  - `add-clip-review` must treat graphic scenes as having no swappable clip.
