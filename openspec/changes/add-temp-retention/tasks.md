# Tasks

## 1. Setting

- [x] 1.1 Add `temp_retention_days: int = 20` to `Settings` (`TEMP_RETENTION_DAYS`, in `_INT_FIELDS`, validated `>= 0`) and to `.env.example`; tests for default 20, `0`, and `-3`/`abc` rejected with the setting name; verify `cd fast_api; pytest tests/test_config.py` passes

## 2. Pruning and completed-state marker

- [x] 2.1 Update `Workspace.done()` so that `pruned.json` plus an existing final video means every step is done, and the marker alone means non-render steps are done when no `output_dir` is given; tests: pruned + video → all done, pruned + video deleted → render not done, no marker → unchanged behaviour; verify `pytest tests/test_workspace.py` passes
- [x] 2.2 Implement `fast_api/pipeline/retention.py` `prune_workspaces(temp_base, output_dir, days, now=None)`: eligibility rules (video exists, video mtime older than N days, no `job.json` or status `succeeded`, valid run-name directory), delete only `clips/`, `audio/` and `render/` with path checks, size accounting, atomic `pruned.json`, per-workspace error capture, `days == 0` → no-op; tests with `tmp_path` and `os.utime` for: old finished → pruned with records kept, recent → untouched, old failed/no-video → untouched, `job.json` status `failed` with a video → untouched, disabled, a locked file (simulated `rmtree` error) → warning and the others still processed, second run is a no-op, nothing outside `assets/temp/` or in `output/` touched; verify `pytest tests/test_retention.py` passes
- [x] 2.3 Add logging: an info line with the count and freed MB when anything was cleaned, debug otherwise; test with `caplog`; verify the test passes

## 3. Callers

- [x] 3.1 Call cleanup in `pipeline/cli.py` `main()` after settings load and before creating or resuming the workspace, skipping the resumed workspace, with errors logged as warnings; tests: an eligible old run is pruned when a new run starts, a cleanup exception doesn't fail the run, resuming a pruned run skips every step with no stage called; verify `pytest tests/test_cli.py` passes
- [x] 3.2 Start a retention thread in the FastAPI lifespan (`fast_api/app/main.py`): run once at startup, then every 24 h, stop on shutdown, warnings only; tests with a short interval injected for: runs at startup, runs again, stops cleanly, and a pruned CLI run is listed as `succeeded` with all steps done; verify `pytest tests/api` passes

## 4. Docs and verification

- [x] 4.1 Document `TEMP_RETENTION_DAYS` in README (what is deleted and kept, default 20, `0` disables, the caveat about deleting a final video, how to trigger cleanup by starting any run); verify the documented settings match `.env.example`
- [ ] 4.2 On a copy of the real `assets/temp/` (or with `TEMP_RETENTION_DAYS=0` first, then a temporary `1`), check that eligible runs are pruned, the freed MB in the log matches the folder size difference, and the studio history still shows them as succeeded; record the numbers
- [x] 4.3 Run full `pytest` from `fast_api/` and `openspec validate add-temp-retention --strict`; verify both pass
