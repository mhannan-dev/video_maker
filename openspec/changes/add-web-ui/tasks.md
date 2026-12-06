# Tasks

## 1. CLI: `--no-bgm` and log-line contract

- [x] 1.1 Add `--no-bgm` (mutually exclusive with `--bgm`) to `pipeline/cli.py`, `Settings.bgm_disabled` / `BGM_DISABLED` to `pipeline/config.py` and `.env.example`, and make `render.select_bgm` return `None` when disabled; add tests for the flag, the usage error when combined with `--bgm`, and the disabled selection; verify `pytest tests/test_cli.py tests/test_render.py tests/test_config.py` passes
- [x] 1.2 Add `tests/test_cli_log_contract.py` running `run_pipeline()` with stub stages (success, resume with skips, failure) and asserting the exact `Starting/Finished/Skipping completed/Step X failed` messages; verify it passes
- [x] 1.3 Document `--no-bgm` in README usage; verify `python main.py --help` shows it

## 2. Backend scaffolding

- [x] 2.1 Add `requirements-web.txt` (`fastapi`, `uvicorn[standard]`, `httpx`) and install into `.venv`; verify `python -c "import fastapi, uvicorn, httpx"` succeeds
- [x] 2.2 Create `webapi/` package with `app.py` app factory (`create_app(project_root, runner_cmd=None)`), lifespan hook, `/api/health`, and `WEB_HOST`/`WEB_PORT` settings defaulting to `127.0.0.1:8000`; test `/api/health` with TestClient; verify `python -m uvicorn webapi.app:app` starts on 127.0.0.1
- [x] 2.3 Add `tests/fixtures/fake_pipeline.py` that accepts the CLI's arguments, emits the real log lines per step (with optional `FAKE_FAIL_STEP` and `FAKE_STEP_DELAY` env vars), honours already-done steps on resume, and writes a tiny MP4 to `output/`; verify a direct run produces the expected stderr lines and file

## 3. Job store and runner (`video-jobs`)

- [x] 3.1 Implement `webapi/jobs.py`: Job model, ID validation + safe path resolution, atomic `job.json` save/load, in-memory store with lock, newest-first listing; tests for create/save/load, invalid and traversal IDs; verify tests pass
- [x] 3.2 Add CLI-run discovery (workspaces without `job.json`: topic/title from `script.json`, status from `Workspace.done()`, resumable when `script.json` exists); test with hand-made workspaces; verify tests pass
- [x] 3.3 Implement `webapi/runner.py`: single worker thread + FIFO queue, child launch with options → CLI flags (`random`/`none`/file BGM mapping), stderr → `job.log` (redacted) and step-state parsing, success/failure detection; tests with the fake runner for ordering, step progress, success with output name, failure with failed step and redacted error; verify tests pass
- [x] 3.4 Implement cancel (queued → removed; running → process-tree kill via `taskkill /T /F` on Windows or `killpg` on POSIX, within 10 s) and resume (allowed only for failed/cancelled/interrupted, re-sends original options, skipped steps reported); tests for each scenario including a cancel during a slow fake step; verify tests pass on Windows
- [x] 3.5 Implement startup recovery: mark `queued`/`running` jobs `interrupted`; test by writing such `job.json` files then creating the app; verify test passes

## 4. API endpoints (`web-api`)

- [x] 4.1 Implement `schemas.py` and `POST /api/jobs` (topic 1–200 trimmed, duration 5–300, format, voice, bgm validated against `assets/bgm/` listing) returning 201; tests for valid, invalid duration, empty topic, `../` and unknown BGM → 422 with field names and no job created; verify tests pass
- [x] 4.2 Implement `GET /api/jobs`, `GET /api/jobs/{id}` (with last 200 log lines), `POST …/cancel`, `POST …/resume` (409 with reason when not allowed), `GET …/sources`; tests per spec scenario incl. 404 for unknown/traversal IDs; verify tests pass
- [x] 4.3 Implement `GET /api/jobs/{id}/video` with Range support and `?download=1` attachment, serving only the job's recorded file in `output/`; tests for 200, 206 with `Range`, attachment header, and 404 before completion; verify tests pass
- [x] 4.4 Implement `webapi/options.py`: `GET /api/options` (cached edge-tts voices with fallback to default voice, BGM files, presets, defaults) and `GET /api/status` (`{name, ok, hint}` items); tests with mocked `edge_tts` failure and a test asserting no configured key value appears in any API response body; verify tests pass
- [x] 4.5 Add a "Web UI → API" section to README (endpoints table, local-only warning about `WEB_HOST`); verify documented `curl` examples work against a running server

## 5. Frontend scaffolding

- [x] 5.1 Create `web/` with `create-next-app` (TypeScript, App Router, Tailwind, ESLint, npm), add SWR, Vitest + React Testing Library, and Playwright; add `/api/:path*` rewrite to `API_URL` (default `http://127.0.0.1:8000`); update `.gitignore` for `web/node_modules`, `web/.next`; verify `npm run build` and `npm test` succeed
- [x] 5.2 Implement `lib/types.ts` (mirrors API schemas) and `lib/api.ts` (typed client, 422 → field errors, 409 → action error, network error → `ApiUnreachable`) with unit tests; verify `npm test` passes
- [x] 5.3 Implement app shell: nav (Generate Video, History, Setup), API-unreachable banner with the start command; component test for the banner; verify `npm test` passes

## 6. Frontend pages (`web-ui`)

- [x] 6.1 Generate Video page: form (topic, duration presets default 15, format, voice from `/api/options`, BGM random/none/files), client validation, server 422 mapping, missing-prerequisite warning from `/api/status`, redirect to job page on success; component tests for empty topic, 422 on `bgm`, and warning display; verify `npm test` passes
- [x] 6.2 Job page: status, step list, queue position, polling every 2 s while queued/running, failed step + error + log tail, Cancel (with confirm) / Resume buttons by status; component tests for step rendering and button visibility per status; verify `npm test` passes
- [x] 6.3 Job page media: video player sized by format, Download button, sources table with provider/author/keyword and external links (`target="_blank" rel="noopener"`); component tests; verify `npm test` passes
- [x] 6.4 History page: newest-first table (topic/title, duration, format, status, created), status filter, links to job pages, CLI runs marked; component test for filtering; verify `npm test` passes
- [x] 6.5 Setup page: prerequisite list with ready/missing and fix hints; component test; verify `npm test` passes

## 7. Launcher and integration

- [x] 7.1 Write `run-web.ps1` (venv, FFmpeg PATH, `.env` check, `npm ci` on first run, start uvicorn + Next dev or `--prod` build/start, stop both on Ctrl+C); verify `.\run-web.ps1` serves the UI at http://localhost:3000 and `/api/health` through the proxy
- [x] 7.2 Add a fake-pipeline mode (`VIDEO_UI_FAKE_PIPELINE=1` selects `tests/fixtures/fake_pipeline.py`) and a Playwright smoke test: create job → all steps done → video plays with a `206` range response through the Next proxy; verify `npx playwright test` passes
- [x] 7.3 Add a "Web UI" section to README (prerequisites incl. Node ≥20, `.\run-web.ps1`, dev vs prod, fake mode, local-only warning); verify each documented command runs as written
- [ ] 7.4 With real keys, create one 10 s vertical job from the UI, watch progress, play and download the video, and resume a job cancelled mid-voiceover; record results
- [x] 7.5 Run full `pytest`, `npm test`, `npm run build`, and `openspec validate add-web-ui --strict`; verify all pass

## 8. Project reorganisation (fast_api / web / rust_api)

- [x] 8.1 Move all Python code (`pipeline/`, `webapi/` → `app/` with `app.py` → `main.py`, `tests/` with `tests/webapi/` → `tests/api/`, `main.py`, `requirements*.txt`, `pytest.ini`) into `fast_api/`; create empty `rust_api/.gitkeep`; keep `.env`, `assets/`, `output/` at the repository root; verify `cd fast_api; pytest` passes
- [x] 8.2 Add `pipeline/paths.py` (`CODE_ROOT`, `PROJECT_ROOT` with `VIDEO_MAKER_ROOT` override, `CLI_SCRIPT`); use it in the CLI default root, API default root, fake-runner path and runner command, and pass `VIDEO_MAKER_ROOT` to child runs; add `tests/test_paths.py`; verify tests pass
- [x] 8.3 Update `run.ps1`, `run-web.ps1`, `web/playwright.config.ts` and README for the new paths; verify `.\run.ps1 --resume assets\temp\<run>` finds the run and output at the repo root, and `uvicorn app.main:app` from `fast_api/` lists existing runs
- [x] 8.4 Stop any server started before the reorganisation (ports 8000/3000), then run `npx playwright test` in `web/`; verify both smoke tests pass against the new `app.main:app` backend

## Workflow follow-up

- Archive `build-faceless-video-pipeline` before archiving this change, so the `pipeline-orchestration` delta applies to an existing spec.
- Archive with `openspec archive add-web-ui` after review.
