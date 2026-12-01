Implement the OpenSpec change `add-web-ui` in this repository: a local web UI for the existing faceless video pipeline, with a FastAPI backend (`webapi/`) and a Next.js frontend (`web/`). The plan is written and reviewed. Build exactly what it describes.

## Read these first (source of truth)

1. `openspec/changes/add-web-ui/proposal.md`: scope, assumptions, out of scope
2. `openspec/changes/add-web-ui/specs/*/spec.md`: 4 specs (`video-jobs`, `web-api`, `web-ui`, `pipeline-orchestration`). Every `#### Scenario` is an acceptance test.
3. `openspec/changes/add-web-ui/design.md`: layout, child-process runner, log-line parsing, job IDs and storage, cancellation, API and frontend details
4. `openspec/changes/add-web-ui/tasks.md`: the ordered checklist you will execute
5. Existing code you build on (read, don't rewrite): `pipeline/cli.py`, `pipeline/workspace.py`, `pipeline/config.py`, `pipeline/media.py`, `pipeline/render.py`, `run.ps1`, `README.md`

The earlier change `build-faceless-video-pipeline` is implemented but not archived. Do not archive either change.

## Environment facts

- Windows 11, PowerShell. Python venv: `.venv\Scripts\python.exe`. Node 24 and npm 11 are installed.
- FFmpeg is not on PATH. A portable build is in `.tools\ffmpeg\…\bin`. For your session:
  `$env:PATH = (Get-ChildItem .tools\ffmpeg -Filter ffmpeg.exe -Recurse | Select-Object -First 1).DirectoryName + ';' + $env:PATH`
  Do not hard-code this path in Python or TypeScript code. Only `run-web.ps1` may look in `.tools\ffmpeg`, the same way `run.ps1` does.
- `.env` may have empty keys. Never invent or print key values.
- The current test suite is green (`pytest`: 79 passed). Keep it green.

## How to work

- Work through `tasks.md` in order, group by group. Group 1 (`--no-bgm` and the log-line contract test) must be finished before the runner work in group 3.
- Tick a task (`- [ ]` → `- [x]`) only after its stated verification passes. Write tests in the same group as the code.
- After each group, run the full suites that exist so far: `pytest`, plus `npm test` and `npm run build` in `web/` once group 5 exists. Fix failures before moving on.
- Follow the design's layout: `webapi/app.py`, `jobs.py`, `runner.py`, `schemas.py`, `options.py`; `web/app/...`, `web/lib/api.ts`, `web/lib/types.ts`; `tests/webapi/`; `tests/fixtures/fake_pipeline.py`; `run-web.ps1`.

## Key constraints

- **Do not change existing CLI behaviour.** The only CLI change allowed is the additive `--no-bgm` flag (task 1.1).
- **Run the pipeline as a child process.** The worker runs `main.py <topic> --resume <workspace> …`. Do not call `run_pipeline()` in a thread.
- **Job ID = workspace folder name.** Validate it with the design's regex and resolve it safely under `assets/temp/` on every `{id}` route. Path traversal must return 404.
- **No database.** Each job lives in `job.json` inside its workspace, written with `pipeline.workspace.write_json`.
- **Cancel kills the whole process tree.** Use `taskkill /PID <pid> /T /F` on Windows and a process group plus `killpg` on POSIX. Cancel must work on Windows. Test it with the fake runner.
- **Secrets:** no API key value may appear in any API response, `job.json` or `job.log`. Redact log lines again before writing them, and add the test from task 4.4.
- **BGM input:** accept only `random`, `none`, or a file name that exists in the `assets/bgm/` listing. Never pass a client-supplied path to the CLI.
- **Local only:** default to `127.0.0.1:8000`, with no auth. Do not add CORS unless the design's fallback mode is turned on.
- **Offline tests:** backend tests use FastAPI `TestClient` and the fake runner, with no network, API keys, FFmpeg or Node. Frontend unit tests mock the API.
- **Frontend:** Next.js App Router, TypeScript, Tailwind, SWR. Poll every 2 s while a job is queued or running. Send `/api` to the backend through `next.config` rewrites.
- **Dependencies:** Python web dependencies go in `requirements-web.txt`, not `requirements.txt`. Don't add dependencies beyond those in design.md without explaining why in your report.
- **OpenSpec files:** don't edit anything under `openspec/` except the checkboxes in `openspec/changes/add-web-ui/tasks.md`.

## When the plan is wrong or unclear

If a scenario can't be met as written, or the design conflicts with a spec or with the existing code, don't silently change behaviour. Implement the closest faithful version, leave the task unticked, and report the conflict with a suggested spec or design change.

## Tasks you may not be able to finish

- **7.4** needs real API keys and a person watching. Leave it unticked unless `.env` has real keys, and even then report what you saw rather than claiming quality.
- **7.2** (Playwright) needs browsers installed (`npx playwright install chromium`). If that's blocked, say so.

## Final report

- Ticked and unticked tasks, with the reason for each unticked one
- The last lines of `pytest`, `npm test`, `npm run build`, `npx playwright test` and `openspec validate add-web-ui --strict`
- Any conflicts with the spec or design, and any added dependencies
- The exact steps the user runs next: install `requirements-web.txt`, run `.\run-web.ps1`, open http://localhost:3000, and try fake mode with `$env:VIDEO_UI_FAKE_PIPELINE=1`
