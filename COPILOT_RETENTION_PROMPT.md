Implement the OpenSpec change `add-temp-retention` in this repository. It adds automatic, age-based cleanup of heavy intermediate files (`clips/`, `audio/`, `render/`) in finished run workspaces under `assets/temp/`, controlled by `TEMP_RETENTION_DAYS` (default 20). The plan is written and reviewed. Build exactly what it describes.

## Read these first (source of truth)

1. `openspec/changes/add-temp-retention/proposal.md`: scope and impact
2. `openspec/changes/add-temp-retention/specs/workspace-retention/spec.md`: every `#### Scenario` is an acceptance test
3. `openspec/changes/add-temp-retention/design.md`: eligibility rules, `pruned.json` marker, `Workspace.done()` change, callers, concurrency
4. `openspec/changes/add-temp-retention/tasks.md`: the ordered checklist you will execute
5. Existing code you build on: `fast_api/pipeline/workspace.py` (`Workspace`, `done()`, `output_path()`, `write_json`), `fast_api/pipeline/config.py` (`Settings`, `_INT_FIELDS`, `__post_init__`), `fast_api/pipeline/cli.py` (`main()`), `fast_api/app/main.py` (FastAPI lifespan), `fast_api/app/jobs.py` (`_discover` uses `Workspace.done()`), `.env.example`, `README.md`

Do not archive any change.

## Project layout and environment

- **Layout:**
  - All Python code is in `fast_api/`: `pipeline/`, the FastAPI app `app/`, `tests/` and `main.py`.
  - Run data is at the repo root: `.env`, `assets/temp/` (run workspaces) and `output/` (final videos).
- **OS:** Windows 11, PowerShell. Python venv: `.venv\Scripts\python.exe` at the repo root.
- **Tests:** run pytest from `fast_api/`: `cd fast_api; ..\.venv\Scripts\python.exe -m pytest`. Keep the suite green.
- **Launcher:** `.\run.ps1` starts the web studio, `.\run.ps1 cli <args>` runs the CLI.
- **Real data:** `assets/temp/` contains the user's real runs. Never run cleanup against it with a real retention value during development. Tests must use `tmp_path`. For task 4.2, work on a copy (see below).
- **Secrets:** `.env` holds real API keys. Never print, log or commit them. Add `TEMP_RETENTION_DAYS` to `.env.example` only. Never edit `.env` unless the user asks.

## Coordination with another change

`add-postgres-job-store` may be in progress, or recently finished, in `fast_api/app/main.py` and `fast_api/app/jobs.py`.
- Before editing those files, read their current content from disk and build on it.
- Keep your edit to `fast_api/app/main.py` minimal: one retention thread start and stop in the lifespan.
- Do not change `jobs.py` or the job store. Retention works only from files, never from the database.
- If `main.py` is mid-refactor and you can't place the hook cleanly, finish everything else, leave task 3.2 unticked, and say why.

## How to work

- Work through `tasks.md` in order. Tick a task (`- [ ]` → `- [x]`) only after its stated verification passes. Write tests in the same group as the code.
- After each group, run the full `pytest` from `fast_api/`. Fix failures before moving on.

## Key constraints

- **Eligibility comes from files only.** A workspace is cleaned only when all of these hold:
  - its final video exists in `output/`
  - that **video's** mtime is older than the retention period
  - there is no `job.json`, or its `"status"` is `"succeeded"`
  - the directory matches the run-name pattern and is a direct child of `assets/temp/`

  Never read the database. Never touch failed, cancelled, interrupted, queued or running runs, or runs without a final video.
- **Delete only `clips/`, `audio/` and `render/`.** Check each resolved path is a direct child of the workspace before calling `rmtree`. Never delete files in `output/`, the workspace root files (`script.json`, `sources.json`, `durations.json`, `subtitles.srt`, `job.json`, `job.log`), or anything outside `assets/temp/`.
- **`pruned.json` marker.** After cleaning, write `{"pruned_at", "bytes_freed", "retention_days"}` atomically with `write_json`. In `Workspace.done()`:
  - marker + final video present → every step is done
  - marker present but video deleted → `render` is not done
  - marker with no `output_dir` given → non-render steps are done
  - no marker → behaviour unchanged

  Resuming a pruned run must skip every step and call no external service. Add a test for this.
- **Never block work.**
  - `TEMP_RETENTION_DAYS=0` turns cleanup off.
  - A cleanup error (locked file, `FileNotFoundError`, permission error) is logged as a warning, the remaining workspaces are still processed, and the CLI run or the backend continues.
  - Concurrent cleanup from the CLI and the backend must be safe: ignore folders that are already gone.
- **Callers.**
  - CLI: in `main()`, after loading settings and before creating or resuming the workspace. Skip the workspace being resumed.
  - Backend: a daemon thread from the lifespan that runs once at startup, then every 24 h (make the interval injectable for tests), and stops on shutdown.
- **Setting.** `temp_retention_days: int = 20`, added to `_INT_FIELDS`. Validate `>= 0` with an error that names `TEMP_RETENTION_DAYS`. Add it to `.env.example` so the existing fields test keeps passing.
- **Logging.** Write one info line with the number of workspaces cleaned and the MB freed, and only a debug line when nothing was cleaned. Log no secrets.
- **Dependencies.** None. Use the standard library only.
- **OpenSpec files.** Don't edit anything under `openspec/` except the checkboxes in `openspec/changes/add-temp-retention/tasks.md`.

## Task 4.2 (real-data check)

Do not prune the real `assets/temp/`.
1. Copy `assets/temp/` and `output/` into a scratch folder.
2. Set `VIDEO_MAKER_ROOT` to that folder, or call `prune_workspaces` on the copy, with a temporary retention of `1` day. Use `os.utime` on copied videos if needed.
3. Record the runs cleaned, the MB freed (compare folder sizes before and after), and whether those runs still list as succeeded with all steps done.
4. Delete the scratch copy afterwards.

If you can't do this safely, leave 4.2 unticked and say why.

## When the plan is wrong or unclear

If a scenario can't be met as written, or the design conflicts with the existing code, don't silently change behaviour. Implement the closest faithful version, leave the task unticked, and report the conflict with a suggested change.

## Final report

- Ticked and unticked tasks, with the reason for each unticked one
- The last lines of the full `pytest` run and of `openspec validate add-temp-retention --strict`
- Task 4.2 numbers: runs cleaned, MB freed, and the history check result
- Any conflicts with the spec or design, and how you placed the backend hook alongside the Postgres change
- What the user should do next: optionally set `TEMP_RETENTION_DAYS` in `.env` (the default 20 applies otherwise), then start any run or `.\run.ps1`
