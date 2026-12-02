# Proposal

## Why

The studio only offers two output shapes, landscape 16:9 and vertical 9:16, so creators targeting square social posts, 4:5 feed portraits or cinematic 21:9 must crop or letterbox outside the app. More canvas choices keep the video correctly shaped from stock sourcing through the final render.

## What Changes

- Add three canvases alongside `landscape` (16:9) and `vertical` (9:16): `square` (1:1), `portrait` (4:5) and `cinema` (21:9).
- Define one format catalog (value, label, ratio, orientation) shared by the API, CLI and web UI.
- Compute output pixels from the resolution preset as the short edge and the canvas ratio as the long edge, rounded to even values. Existing landscape/vertical dimensions stay exactly the same.
- Accept the five formats in `POST /api/jobs`, the CLI `--format` flag and `VIDEO_FORMAT`; expose `format_presets` from `GET /api/options`; keep rejecting unknown formats with `422`.
- Map stock-footage orientation per canvas (`square` → square, `portrait`/`vertical` → portrait, `landscape`/`cinema` → landscape) and keep scale-and-crop rendering for every canvas.
- Update the studio canvas picker, poster preview, finished-video sizing and history/job labels for all five formats.
- Existing jobs and CLI runs keep their stored format and render/display unchanged; no database migration.
- Folders touched: `fast_api/` and `web/` only.

## Capabilities

### New Capabilities

- `video-canvas`: Selectable output canvases (aspect ratios), their catalog and dimensions, API/CLI acceptance, stock orientation, render cropping, and the studio picker, preview and player presentation.

### Modified Capabilities

- None under `openspec/specs/` (it is empty). This builds on the in-flight `video-jobs`, `web-api`, `web-ui`, `video-rendering` and `broll-sourcing` capabilities without changing their existing requirements.

## Impact

- Backend: `fast_api/pipeline/config.py` (format validation and resolution), `pipeline/broll.py` (orientation mapping), `pipeline/cli.py` (`--format`), `fast_api/app/schemas.py`, `fast_api/app/options.py`, and their tests. `pipeline/render.py` already scales and crops to the resolved dimensions.
- Frontend: `web/lib/types.ts`, `web/components/studio.tsx`, `web/app/globals.css`, unit tests and Playwright visual baselines.
- Documentation/config: README canvas table and the `VIDEO_FORMAT` example in `.env.example`. No new dependency, secret or database migration.
