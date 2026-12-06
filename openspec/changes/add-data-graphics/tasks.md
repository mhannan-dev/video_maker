# Tasks

## 1. Settings and dependencies

- [ ] 1.1 Add `Pillow` to `fast_api/requirements.txt`; verify it installs in the project venv and `from PIL import Image, ImageDraw, ImageFont` works.
- [ ] 1.2 Add `data_graphics` (`on`/`off`, default `off`) and the brand settings (`brand_primary`, `brand_accent`, `brand_text`, `brand_font`, `brand_logo`, `brand_logo_position`) to `Settings` with validation; verify config tests cover defaults, invalid colour, invalid position, a logo name with a path separator, and an invalid `DATA_GRAPHICS`.
- [ ] 1.3 Add `--graphics` to the CLI and map it to the setting; add the new keys, commented out, to `.env.example`; verify the existing `.env.example` fields test and the CLI option tests pass.

## 2. Number formatting

- [ ] 2.1 Implement `pipeline/numbers.py` (`format_number`, `digits`, source label); verify tests cover the spec scenarios (`55B USD`, `২৫ কোটি টাকা`, `6.25%`), values below 1,000, negatives, 95,000 in Bangla grouping, and Bengali years.

## 3. Script schema and prompt

- [ ] 3.1 Extend `validate_script` with `graphics=` handling for `graphic` and `kicker` (types, item counts, finite values, source name/year, count limits, kicker length and frequency); verify a test for each validation scenario in `data-graphics` and `script-generation`.
- [ ] 3.2 Extend the prompt only when graphics are enabled (shape, limits, source rule, prefer topic figures, skip uncertain figures); verify one test that the disabled prompt is byte-identical to the current prompt and one that the enabled prompt contains each rule.

## 4. Layout and graphic rendering

- [ ] 4.1 Implement `layout(format, resolution, caption_position)` with chart, title, kicker, source, logo and caption zones; verify tests for landscape and vertical at every resolution that no zone overlaps `captions` and the chart stays above the lower 20%.
- [ ] 4.2 Implement shape-frame drawing for counter background, bar and line with the animation model and brand colours; verify unit tests on sampled frames (bar heights at t=0, mid and end, line reveal, hold frames identical) without FFmpeg.
- [ ] 4.3 Implement the graphic ASS writer (title, labels, value text, per-frame counter events) with ASS escaping; verify tests for event timing, final counter text, escaping of `{`, `}`, `\` and newlines, and Bangla text passing through unchanged.
- [ ] 4.4 Implement `render_graphic(scene_index, graphic, duration, settings, workspace)` (piped frames → shapes mp4 → ASS burn → atomic `graphics/scene_NN.mp4` + fingerprint JSON); verify an FFmpeg-marked test that the clip has the expected size, 30 fps and duration within one frame.
- [ ] 4.5 Add preflight checks for brand font presence, logo presence, and Bengali font coverage for Bangla runs with graphics; verify each failure is reported before any external call.

## 5. Pipeline wiring and resume

- [ ] 5.1 Add the `graphics` step to `STEPS` and `run_pipeline`, and the `Workspace` paths; make `done("broll")` and `done("graphics")` graphics-aware, with fingerprint comparison, and `done("render")` check that the output is newer than every graphic clip; verify workspace tests for the old workspace, no graphics, matching and changed fingerprints, and graphics turned off on resume.
- [ ] 5.2 Make B-roll sourcing skip graphic scenes when graphics are enabled; verify tests that no provider call is made for those scenes and `sources.json` omits them.
- [ ] 5.3 Add a resume test: edit one graphic value in a finished fake workspace and resume, then verify only that graphic and the final render run and no external service is called.

## 6. Final render and overlays

- [ ] 6.1 Choose the graphic clip or the B-roll clip per scene in `render_video`; verify the normalise inputs for a mixed script.
- [ ] 6.2 Generate `render/overlays.ass` (kicker timing per spec, source tags per graphic scene, brand styles) from cumulative durations; verify timing tests, including the 1.5 s short-scene rule and the Bangla `সূত্র:` label.
- [ ] 6.3 Extend `mix_command` with the overlay `subtitles` filter and the scaled logo `overlay` only when needed; verify that without graphics or a logo the command is identical to the current one, and with them it contains both filters with zone coordinates.

## 7. API and web

- [ ] 7.1 Add `graphics: bool = False` to `CreateJob`, store it in options, and pass `--graphics` in `runner.command_for`, including on resume; verify API tests for true, the default, and a non-boolean value returning `422`.
- [ ] 7.2 Add `GET /api/jobs/{id}/graphics` returning formatted graphics, `[]` without a script, and `404` for unknown jobs; verify API tests for all three cases.
- [ ] 7.3 Add the Generate Video toggle with its warning, the `graphics` step label, and the "Figures & sources" panel on job detail (shown only for graphics jobs); verify component tests and `npm run build`.

## 8. Documentation and verification

- [ ] 8.1 Document `--graphics`, `DATA_GRAPHICS`, the brand kit, `assets/brand/`, the Bengali font requirement, and how to edit a figure and resume, in `README.md`; verify every documented command runs as written.
- [ ] 8.2 Run the full backend `pytest` and frontend `npm test`, `npm run lint`, `npm run build`; verify all pass.
- [ ] 8.3 Render one 30 s English and one 30 s Bangla landscape video and one vertical video with graphics and a test logo from the real pipeline; record render time per graphic and confirm text shaping, caption clearance and source tags by viewing them (human review).
- [ ] 8.4 Run `openspec validate add-data-graphics --strict`; verify it passes.

## Workflow follow-up

- Archive after `build-faceless-video-pipeline` and `add-web-ui`, because this change ADDs requirements to their capabilities.
- `add-saas-auth-tenancy` must scope `/api/jobs/{id}/graphics` to the active workspace. `add-clip-review` must treat graphic scenes as having no swappable clip. `add-subtitle-options` must pass its caption position to `layout()`.
