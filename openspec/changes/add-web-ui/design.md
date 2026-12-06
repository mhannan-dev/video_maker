# Design

## Context

See proposal.md for motivation; requirements are in `specs/`. The existing pipeline (from `build-faceless-video-pipeline`) already provides what a job system needs:
- `pipeline.workspace.Workspace`: one directory per run under `assets/temp/<YYYYMMDD-HHMMSS>_<slug>/`, `done(step)` checks, `output_path()`, and atomic `write_json`.
- `pipeline.cli`: `python main.py <topic> [--duration --format --voice --language --bgm --resume <ws> --cleanup]`. With `--resume` it skips finished steps; an empty, freshly created workspace passed to `--resume` simply runs every step.
- CLI log lines (stderr, format `LEVEL message`): `Starting step X`, `Finished step X`, `Skipping completed step X`, `Step X failed in workspace W: …`, and `Configuration failed …`. Secrets are already redacted by `SecretFilter`.
- `pipeline.config.Settings.load()`, `media.ffmpeg_available()/has_subtitles_filter()/ffprobe_available()`, `config.redact()`.

Dev machine is Windows 11 with Node 24 / npm 11 and Python in `.venv`; FFmpeg may only be in `.tools/ffmpeg` (as `run.ps1` handles).

## Goals / Non-Goals

**Goals:**
- Reuse the CLI as the single way a video is made, so UI and CLI runs behave identically and resume works across both.
- No database: the run workspace is the source of truth (`job.json`), so history survives restarts and includes CLI runs.
- Backend fully testable without API keys, FFmpeg or Node; frontend testable without the real pipeline.

**Non-Goals:**
- Authentication, multi-user, remote access, HTTPS.
- Push updates (SSE/WebSocket), parallel jobs, distributed workers.
- Static export of the frontend into FastAPI (two processes are simpler with dynamic routes).

## Decisions

### Layout
Reorganised after implementation: all Python code lives under `fast_api/`, run data stays at the repository root, and `rust_api/` is reserved (empty) for a possible Rust backend. (Tasks 1–7 below were written against the earlier flat layout: `webapi/` is now `fast_api/app/`, `webapi/app.py` is `fast_api/app/main.py`, `tests/webapi/` is `fast_api/tests/api/`.)
```
fast_api/
  main.py                   # CLI entry point (unchanged behaviour)
  pipeline/                 # pipeline stages + CLI; paths.py = CODE_ROOT / PROJECT_ROOT / CLI_SCRIPT
  app/                      # FastAPI backend — run: uvicorn app.main:app (cwd fast_api/)
    main.py                 # app factory, lifespan (start worker, load jobs), routers
    jobs.py                 # Job model, JobStore (load/save job.json, list incl. CLI runs)
    runner.py               # single worker thread, subprocess launch, log parsing, cancel
    schemas.py              # pydantic request/response models + validation
    options.py              # voices (cached), BGM list, presets, setup status
  tests/                    # pytest (pipeline), tests/api/ (FastAPI TestClient)
  tests/fixtures/fake_pipeline.py   # stand-in CLI for tests/e2e
  requirements.txt, requirements-dev.txt, requirements-web.txt, pytest.ini
web/                        # Next.js (App Router, TypeScript, Tailwind)
  app/page.tsx              # Generate Video form + recent jobs
  app/jobs/page.tsx         # History with status filter
  app/jobs/[id]/page.tsx    # Progress, log, actions, player, sources
  app/setup/page.tsx        # Setup status
  lib/api.ts                # typed fetch client; lib/types.ts mirrors API schemas
rust_api/                   # reserved, empty
assets/, output/, .env      # shared run data at the repository root
run.ps1, run-web.ps1        # launchers
```

**Code root vs data root.** `pipeline/paths.py` defines `CODE_ROOT` (`fast_api/`) and `PROJECT_ROOT` (the repository root, overridable with `VIDEO_MAKER_ROOT`). The CLI and the API default to `PROJECT_ROOT` for `.env`, `assets/` and `output/`; the runner launches `CODE_ROOT/main.py` and passes `VIDEO_MAKER_ROOT=<store root>` to the child so CLI and API always agree on the data root.

### Run the CLI as a child process (not in-process)
The worker launches `sys.executable main.py <topic> --resume <workspace> [flags]` with `cwd` at the project root. *Why:* `pipeline.cli.main` mutates the root logger, Whisper holds large memory, FFmpeg spawns grandchildren, and a thread cannot be killed — a process gives isolation, crash containment and real cancellation. Passing `--resume` on a new workspace means the API creates the workspace (and so knows the job ID up front) without any CLI change. Options are re-sent on every resume from `job.json`, so a resumed run uses the original settings. *Alternative:* call `run_pipeline()` in a thread with custom `stages` — rejected for the reasons above.

The runner command is injectable (`RUNNER_CMD` setting/constructor arg) so tests and the e2e mode can use `tests/fixtures/fake_pipeline.py`, which emits the same log lines and writes a dummy MP4.

### Progress from log lines
The runner reads child stderr line by line, appends each (redacted again as defence in depth) to `job.log`, and maps lines with regexes to step states: `Starting step X` → running, `Finished step X` → done, `Skipping completed step X` → skipped, `Step X failed …` → failed + error. A **contract test** imports `pipeline.cli` and runs `run_pipeline()` with stub stages, asserting the exact messages the parser depends on, so a CLI wording change breaks a test rather than the UI. Exit code 0 + `workspace.output_path(output/)` existing → `succeeded`; otherwise `failed` (step `preflight`/`configuration` when no step started).

### Job identity and storage
Job ID = workspace directory name (e.g. `20261201-153000_black-holes`), so CLI runs have IDs too. IDs are validated against `^\d{8}-\d{6}_[a-z0-9-]+(_\d+)?$` and resolved paths must be a direct child of `assets/temp/` — this blocks path traversal on every `{id}` route. `job.json` holds: id, topic, options, status, steps map, attempts (start/end/exit code), error, failed_step, output file name, created_at. Written with `pipeline.workspace.write_json` (atomic). An in-memory `JobStore` guarded by a lock is the live view; disk is reloaded at startup. CLI runs (no `job.json`) are synthesised on list: topic/title from `script.json`, status from `Workspace.done()`.

### Queue and worker
One daemon thread + `queue.Queue` of job IDs, started in FastAPI lifespan. Startup marks `queued`/`running` jobs as `interrupted` (spec) rather than auto-restarting them — avoids surprise API spend after a crash.

### Cancellation (cross-platform)
Children start in their own process group (`CREATE_NEW_PROCESS_GROUP` on Windows, `start_new_session=True` on POSIX). Cancel kills the whole tree: `taskkill /PID <pid> /T /F` on Windows, `os.killpg(SIGTERM)` then `SIGKILL` after 5 s on POSIX — so FFmpeg/Whisper grandchildren die too. Queued jobs are just marked `cancelled`; the worker skips non-`queued` IDs it dequeues.

### `--no-bgm` CLI flag
Add `--no-bgm` to `pipeline/cli.py` in a mutually exclusive argparse group with `--bgm`, mapped to a new `Settings.bgm_disabled` (env `BGM_DISABLED`), and make `render.select_bgm` return `None` when disabled. API maps `bgm`: `random` → no flag, `none` → `--no-bgm`, `<file>` → `--bgm assets/bgm/<file>` (file name validated against the directory listing, never a client-supplied path).

### API details
- pydantic models in `schemas.py`; FastAPI's 422 body is passed through unchanged so the UI can map `loc` → field.
- Video: `FileResponse` (Starlette ≥ 0.39 serves `Range` → `206`); `?download=1` sets `Content-Disposition: attachment`.
- Voices: `edge_tts.list_voices()` cached in memory for 24 h; on failure return `[default voice]`.
- Status: reuses `Settings.load()` and `media.*` checks; returns `{name, ok, hint}` items only.
- Uvicorn host from `WEB_HOST` (default `127.0.0.1`), port `WEB_PORT` (default 8000).

### Frontend
- Next.js App Router, TypeScript, Tailwind, client components. **SWR** for data fetching: `refreshInterval: 2000` while status is `queued`/`running`, off otherwise.
- `next.config` rewrites `/api/:path*` → `${API_URL:-http://127.0.0.1:8000}/api/:path*`, so the browser sees one origin and no CORS is needed. The `<video>` element uses `/api/jobs/{id}/video`; Range headers pass through the rewrite.
- Form: client-side validation mirrors the API rules (topic required, ≤5000 Unicode code points after trimming); its counter uses the same definition, including Bangla and emoji, and server 422s are mapped to fields.
- Player aspect: `aspect-video` for landscape, `aspect-[9/16] max-h-[80vh]` for vertical.
- API-unreachable: `lib/api.ts` turns network errors into an `ApiUnreachable` error; a top-level banner shows "Backend not running — start it with `.\run-web.ps1`".

### Launcher
`run-web.ps1`: same venv/FFmpeg/.env checks as `run.ps1`; installs `web/` deps on first run (`npm ci`); starts uvicorn and `npm run dev` (or `--prod`: `npm run build` + `npm start`) as two processes, prints `http://localhost:3000`, and stops both on Ctrl+C.

### Testing
- **Backend (pytest, offline):** TestClient against an app built with a temp project root and the fake runner. Covers every spec scenario: validation 422s, ordering, lifecycle, step mapping, cancel (fake runner sleeps), resume with skipped steps, restart → interrupted, CLI-run listing, path traversal IDs → 404, range request → 206, no secrets in `/api/status`.
- **CLI:** unit tests for `--no-bgm`, mutual exclusion, and `select_bgm` disabled; the log-line contract test.
- **Frontend:** Vitest + React Testing Library for form validation/422 mapping, step list rendering, action buttons per status, unreachable banner. One Playwright smoke test against backend in fake-runner mode (`VIDEO_UI_FAKE_PIPELINE=1`): create job → see steps complete → video element present.

## Risks / Trade-offs

- [Progress depends on CLI log wording] → contract test pins the messages; parser ignores unknown lines.
- [Next.js rewrite proxy could buffer large video responses or drop Range] → verified in the Playwright smoke test; fallback is `NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000` with CORS for `localhost:3000` enabled only in that mode.
- [No auth: anyone who can reach the port can spend API credits] → bind to `127.0.0.1` by default; README warns before changing `WEB_HOST`.
- [Killing the process tree on Windows needs `taskkill`] → built into Windows; covered by a Windows-run test using the fake runner.
- [One job at a time means a 60 s video blocks the queue for minutes] → deliberate (Whisper/FFmpeg are CPU-heavy); queue position shown in UI.
- [Two dev servers to start] → `run-web.ps1` wraps both.
- [Node toolchain adds weight to a Python project] → isolated in `web/`; CLI users don't need it.

## Migration Plan

Additive. Existing runs in `assets/temp/` appear automatically as CLI history entries; no data migration. Rollback = remove `fast_api/app/`, `web/`, `run-web.ps1` and revert the `--no-bgm` flag (no stored data depends on it).

## Open Questions

- Visual styling details (colours, dark mode) — decided during implementation; doesn't affect specs or tasks.
