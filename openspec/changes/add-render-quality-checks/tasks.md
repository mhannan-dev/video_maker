# Tasks

## 1. Framing setting

- [x] 1.1 Add `frame_fit` (`auto|crop|blur`, default `auto`) to `Settings` with validation naming `FRAME_FIT`, to `.env.example`, to the CLI (`--frame-fit`), to `CreateJob` (optional, `422` on other values), to stored job options and to `JobRunner.command_for`; tests: default, each valid value, invalid value from env/CLI/API, the runner passes the stored value; verify `pytest tests/test_config.py tests/test_cli.py tests/api` passes
- [x] 1.2 Add `frame_fit` to `render_fingerprint` only when it is not `crop`; tests: `crop` fingerprint equals the pre-change fingerprint, changing `FRAME_FIT` makes `done("render")` false and leaves earlier steps done; verify `pytest tests/test_workspace.py tests/test_generation_dependencies.py` passes

## 2. Scene fill and framing in the render

- [x] 2.1 Add `scene_fill_plan(D, L, F)` returning `{speed, main_seconds, fill_seconds, hold_seconds}` (speed ≥ 0.75, sums equal `D`); unit tests for `L ≥ D`, slow-only, slow + fill, slow + fill + hold, slow + hold, very short clips; verify the tests pass
- [x] 2.2 Add the framing helper (crop fraction, `auto` threshold 0.25, blur graph); unit tests on the generated filter strings for 16:9→9:16 (blur), 16:9→16:9 (crop), 4:3→16:9 under `auto` (crop), forced `blur`/`crop`; verify the tests pass
- [x] 2.3 Rewrite `normalise_command` and `effects.scene_command` to use the fill plan and framing helper with no `-stream_loop`; write `render/fill_plan.json`; tests assert no `-stream_loop` in either command and the filter order (fill → effects → fades); verify `pytest tests/test_render.py tests/test_effects.py` passes
- [x] 2.4 FFmpeg integration test (skipped without FFmpeg): a 2-second test clip in a 4-second scene renders exactly 4 s ± 1 frame and its last second has no frame equal to the first frame of the clip; a 16:9 clip in a vertical render under `auto` keeps the whole clip width; verify `pytest tests/test_render_integration.py` passes

## 3. Fill clips during B-roll

- [ ] 3.1 Probe each downloaded main clip; when it is short for the estimated scene length (×1.25 margin), download one unused fill clip as `clips/fill_NN.mp4` and record `fill` provenance (standard and intelligent modes); failures log and continue; tests with mocked providers/probe: short clip gets a fill, long clip does not, fill never reuses a used clip, fill download failure still succeeds; verify `pytest tests/test_broll.py tests/test_stock_search.py` passes
- [ ] 3.2 `Workspace.done("broll")` fails when a recorded fill file is missing; legacy records without `fill` stay done; verify `pytest tests/test_workspace.py` passes
- [ ] 3.3 Expose `fill` in `/api/jobs/{id}/sources` (file fallback and DB path) through the same whitelist as cutaways; the studio sources table shows a "Fill clip" credit row; verify `pytest tests/api` and `npm test` pass

## 4. Quality report

- [x] 4.1 Implement `pipeline/qa.py`: one analysis pass, regex parsers for blackdetect/freezedetect/silencedetect/ebur128, length check, caption checks, held-scene checks, planned-hold freeze suppression, report schema v1, `unavailable` on any exception; unit tests with recorded stderr samples for each check and for the exception path; verify `pytest tests/test_qa.py` passes
- [ ] 4.2 Call QA from `render_video` after the output is written; QA errors never fail the step; integration test (skipped without FFmpeg) on a rendered sample writes a valid `qa.json`; verify `pytest tests/test_render_integration.py` passes
- [ ] 4.3 Add `GET /api/jobs/{job_id}/qa` (whitelist, `200`/`404`/`401`, tenant check); tests: report returned, missing report 404 with "Quality report not available", other workspace 404, non-succeeded job 404, extra keys and string details stripped; verify `pytest tests/api` passes
- [ ] 4.4 Fake pipeline (`tests/fixtures/fake_pipeline.py`) writes a sample `qa.json` with one warning so the studio and e2e tests have data; verify `pytest tests/api` passes

## 5. Studio

- [x] 5.1 Add `QaReport` types, `api.qa(jobId)` returning `null` on 404, and the "Quality checks" panel in `JobView` (passed / warnings with `m:ss` ranges and scene numbers / unavailable / no report); component tests for all four states; verify `npm test` and `npm run lint` pass
- [ ] 5.2 Playwright: a fake-mode job shows the Quality checks panel with its warning; verify `npx playwright test` passes

## 6. Docs and verification

- [x] 6.1 Document `FRAME_FIT`, fill behaviour and the quality report (checks, thresholds, warnings only) in `fast_api/README.md` and the root README settings table; verify the documented keys match `.env.example`
- [ ] 6.2 Human review: render three real jobs (one vertical with landscape footage, one with a very short clip, one silent), watch them, and confirm no visible loop, acceptable blur-fill look, and that QA warnings match what is seen and heard; record the findings and any threshold changes
- [ ] 6.3 Run full `pytest`, `npm test`, `npm run lint`, `npm run build` and `openspec validate add-render-quality-checks --strict`; verify all pass
