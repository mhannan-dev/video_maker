# Tasks

## 1. Pipeline canvas catalog and dimensions

- [ ] 1.1 Add a `CANVAS_FORMATS` catalog in `fast_api/pipeline/config.py` for `landscape`, `vertical`, `square`, `portrait` and `cinema` and validate `Settings.video_format` against it; verify `fast_api/tests/test_config.py` accepts all five values, rejects an unknown value and keeps `landscape` as the default.
- [ ] 1.2 Derive `Settings.resolution` from the short edge and ratio with even rounding, preserving existing 16:9 and 9:16 dimensions and adding 1:1, 4:5 and 21:9; verify parametrized `fast_api/tests/test_config.py` cases assert `720p`, `1080p` and `1440p` pixel sizes for every canvas.
- [ ] 1.3 Derive CLI `--format` choices and `VIDEO_FORMAT` validation from the same catalog; verify `fast_api/tests/test_cli.py` parses every new format, rejects an unknown format and keeps all existing `test_documented_usage_parses` cases passing.

## 2. API and options contract

- [ ] 2.1 Expand `CreateJob.format` in `fast_api/app/schemas.py` and expose `format_presets` from `OptionService.options()` with `defaults.format`; verify `fast_api/tests/api/test_api.py` creates a job for each format, returns `422` for an unknown format and asserts the `format_presets` array shape.
- [ ] 2.2 Pass all five formats through `JobStore`, `JobRunner` and the fake CLI flags; verify `fast_api/tests/api/test_jobs.py` and `fast_api/tests/fixtures/fake_pipeline.py` round-trip a new format from request to stored `options.format` and rendered `--format`.
- [ ] 2.3 Document the five canvases, their ratios and `VIDEO_FORMAT` in `README.md` and `.env.example`; verify the documented CLI examples parse with `fast_api/tests/test_cli.py` and the options contract matches `specs/video-canvas/spec.md`.

## 3. Stock sourcing

- [ ] 3.1 Map canvases to provider orientation in `fast_api/pipeline/broll.py` (`landscape`/`cinema` → landscape, `vertical`/`portrait` → portrait, square → square) without adding an orientation parameter to Pixabay; verify `fast_api/tests/test_broll.py` asserts each Pexels orientation and unchanged Pixabay request parameters.
- [ ] 3.2 Keep `_choose_file` and `_rank` selecting the closest clip for the new canvas dimensions; verify parametrized `fast_api/tests/test_broll.py` cases cover square, portrait and cinema frames.

## 4. Render geometry

- [ ] 4.1 Extend `fast_api/tests/test_render.py` to assert `render.normalise_command` crops to `Settings(video_format=...).resolution` for all five canvases while keeping `force_original_aspect_ratio=increase`, `fps=30`, `setsar=1` and `-an`; verify `pytest` passes with no render-code regression for landscape or vertical.

## 5. Web types, form and presentation

- [ ] 5.1 Expand `VideoFormat` and `StudioOptions` in `web/lib/types.ts` with the five formats and `format_presets`; verify `npm run build` passes and `web/tests/studio.test.tsx` compiles with the new options fixture.
- [ ] 5.2 Render the canvas picker from `options.format_presets` in `NewVideoForm` and send the selected value; verify `web/tests/studio.test.tsx` finds all five labelled radios with ratio hints and submits `format: "square"` in the request body.
- [ ] 5.3 Update `PosterPreview`, `JobView` player class, job-detail ratio text, `HistoryTable` labels and `web/app/globals.css` for square, portrait and cinema; verify `web/tests/studio.test.tsx` asserts the new classes and `4:5`/`21:9` labels and `npm run lint` passes.
- [ ] 5.4 Update `web/e2e/studio.spec.ts` and `web/e2e/visual-baseline.spec.ts` with new-canvas selection and screenshots; verify `npx playwright test` passes for desktop and mobile viewports.

## 6. Integration checks

- [ ] 6.1 Run `pytest` from `fast_api/`; verify the full backend suite passes.
- [ ] 6.2 Run `npm test`, `npm run lint`, `npm run build` and `npx playwright test` from `web/`; verify all frontend checks pass.
- [ ] 6.3 Run `openspec validate --all --strict`; verify all planning artifacts are valid.
- [ ] 6.4 Human review: render one 720p job for each canvas in demo/fake mode and inspect the finished video; verify output frame size and on-screen ratio labels match `specs/video-canvas/spec.md` with no landscape/vertical regression.

## Workflow follow-up

- Archive the change only after the user asks and all review tasks pass.
