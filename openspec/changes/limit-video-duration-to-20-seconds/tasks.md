# Tasks

## 1. Backend duration enforcement

- [x] 1.1 Define shared 5- and 20-second limits in `fast_api/pipeline/config.py`, default `TARGET_DURATION` to 15, fall back to 15 with a warning for legacy configured defaults above 20, reject out-of-range explicit pipeline settings before generation, cap final FFmpeg output at 20 seconds, and set `.env.example` accordingly; add config, CLI and render boundary tests; verify `pytest tests/test_config.py tests/test_cli.py tests/test_render.py` passes.
- [x] 1.2 Use the shared range in `CreateJob`, return only `[10, 15, 20]` duration presets and a 15-second default from options; test 5/20 accepted, 20.1 rejected with a field-specific `422` and no job, and options defaults; verify `pytest tests/api/test_api.py tests/api/test_providers.py` passes.

## 2. Web form

- [x] 2.1 Correct the duration legend to “How long should the video be?” and ensure the form renders only API-supplied choices; add component tests for the label and absence of choices above 20 seconds; verify `npm test -- --run tests/studio.test.tsx` passes.

## 3. Documentation and integration

- [x] 3.1 Document the 5–20-second generated-video range and 15-second default in the root README; verify the documented presets match `GET /api/options`.
- [x] 3.2 Run backend tests, web tests/lint/type-check/build, isolated Playwright and `openspec validate limit-video-duration-to-20-seconds --strict`; verify all pass.
