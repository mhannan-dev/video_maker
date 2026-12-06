# Tasks

## 1. Pipeline setting and CLI

- [x] 1.1 Add `frame_rate: int = 30` to `Settings` in `fast_api/pipeline/config.py`, parse it with a dedicated coercion branch (so a non-integer like `29.97` also gets the allowed-values message), and reject values outside `{24, 25, 30, 60}` in `__post_init__` with an error naming `FRAME_RATE` and the allowed values. Verify new `tests/test_config.py` cases: the default is 30, `.env` `FRAME_RATE=25` is loaded, an environment value overrides `.env`, and `FRAME_RATE=29.97` / `FRAME_RATE=50` raise errors naming `FRAME_RATE`.
- [x] 1.2 Add `--fps` (`type=int`, choices 24/25/30/60) to `pipeline/cli.py` and map it to the `frame_rate` override. Verify `tests/test_cli.py`: `--fps 60` overrides `.env` `FRAME_RATE=25`, omitting it leaves the override `None`, and `--fps 50` exits with an argparse usage error.
- [x] 1.3 Add `FRAME_RATE=30` with a one-line comment to `.env.example`, and document the setting and `--fps` in README.md next to the resolution docs, replacing the "at 30 fps" wording with "at the chosen frame rate (default 30 fps)". Verify by reading the diff; no secret values are touched.

## 2. Renderer

- [x] 2.1 Give `normalise_command` a `frame_rate` parameter that emits `fps={frame_rate}`, and make `mix_command` emit `-r {settings.frame_rate}`. Pass `settings.frame_rate` from `render_video`. Verify `tests/test_render.py`:
  - for each of 24/25/30/60, both commands contain the chosen rate
  - with the default settings, both argument lists are identical to the current ones (`fps=30`, `-r 30`)
- [x] 2.2 Extend `tests/test_render_integration.py` (integration-marked, skipped without FFmpeg) with a case that renders lavfi clips at 25 and 60 fps into one job at `frame_rate` 24 and 60. Verify with ffprobe that the MP4's `r_frame_rate` and `avg_frame_rate` equal the target, and that its duration matches the voiceover within one frame. Run `pytest -m integration tests/test_render_integration.py` locally and record the result.

## 3. Backend API

- [x] 3.1 Add `frame_rate: Literal[24, 25, 30, 60] = 30` to `CreateJob` in `fast_api/app/schemas.py`, and store `"frame_rate"` in the job options in `create_job`. Verify `tests/api/test_api.py`:
  - each preset is accepted and returned as `options.frame_rate`
  - an omitted value stores `30`
  - `50` and `29.97` return `422` with `loc` `["body","frame_rate"]` and create no job
  - a test pins the behaviour for the string `"30"`
- [x] 3.2 In `app/runner.py::command_for`, always append `--fps str(options.get("frame_rate", 30))`. Verify `tests/api/test_jobs.py`: a job with `frame_rate` 60 produces `--fps 60`, and an options dict with no `frame_rate` produces `--fps 30` even when `.env` has `FRAME_RATE=60`.
- [x] 3.3 Make job reads include `options.frame_rate`: `30` for stored web jobs without the key, and `settings.frame_rate` for CLI-only workspaces in the `JobStore` legacy listing. Verify API tests for an older stored job and for a CLI-only workspace, with `.env` set to `FRAME_RATE=25`.
- [x] 3.4 Add `frame_rate_presets` (four `{value,label}` entries, ascending, with the labels from design.md) and `defaults.frame_rate` (the install default) to `/api/options` in `app/options.py`. Verify the options test in `tests/api/test_api.py` with and without `FRAME_RATE` in `.env`.
- [x] 3.5 Make sure the fake/demo pipeline (`tests/fixtures/fake_pipeline.py`) accepts `--fps` without error. Verify the full `pytest` run (from `fast_api/`) passes.

## 4. Web UI

- [x] 4.1 In `web/lib/types.ts`, add `FrameRate` (`24|25|30|60`), `NewJob.frame_rate`, `JobOptions.frame_rate?`, `StudioOptions.frame_rate_presets` and `defaults.frame_rate`. Update the options fixtures in `web/tests/*.test.tsx` to match. Verify `npx tsc --noEmit` passes.
- [x] 4.2 Add a "Frame rate" select (`id="frame-rate"`) after "Video resolution" in `web/components/studio.tsx`, initialised from `defaults.frame_rate`, with the hint text from design.md. Send it as a number in `frame_rate` on create. Verify `web/tests/studio.test.tsx`: selecting "60 fps" sends `frame_rate: 60`, and an untouched form sends `defaults.frame_rate`.
- [x] 4.3 Show "Frame rate: N fps" in the job detail settings in `studio.tsx`, falling back to 30 when `options.frame_rate` is missing. Verify a `studio.test.tsx` case for a job with `frame_rate` 25 and one without the field.
- [x] 4.4 Extend `web/e2e/studio.spec.ts` to pick a frame rate on the Generate Video form and assert it on the job page. Verify `npx playwright test` passes. If `e2e/visual-baseline.spec.ts` snapshots the form, update the baseline and say so.
- [x] 4.5 Verify `npm test` (from PowerShell), `npm run lint` and `npm run build` pass in `web/`.

## 5. Integration and review

- [x] 5.1 Run `openspec validate add-frame-rate-option --strict` and verify it passes.
- [ ] 5.2 Human review: render the same short topic at 24, 30 and 60 fps in the real pipeline. Confirm that each MP4 plays smoothly with no stutter at scene joins, that ffprobe reports the chosen rate, and that captions (when enabled) stay in sync. Record the render times in the change notes.
- [x] 5.3 Coordination check: for each in-flight change that assumes 30 fps (`add-data-graphics`, `add-optional-voiceover`, `add-video-canvases`), confirm whether it has landed. If it has, verify its code now uses `settings.frame_rate`. If it hasn't, add a one-line note to its design.md pointing to this change. Verify by grepping `fast_api/` for a hard-coded `fps=30` or `-r 30` outside tests.
