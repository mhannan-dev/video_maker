# Tasks

## 1. Output ownership
- [x] 1.1 Use unique job-based output names and reject ambiguous legacy downloads; verify workspace and authenticated cross-workspace regression tests, and document legacy behavior.

## 2. Retention safety
- [x] 2.1 Coordinate managed retention with database state and worker transitions; verify active/failed workspaces survive, succeeded jobs prune, generic CLI skips managed workspaces, and document safeguards.

## 3. Saved options and music credits
- [x] 3.1 Pass explicit subtitle/music CLI overrides and freeze empty random selection as none; verify conflicting environment defaults and post-submission imports with API/CLI/worker tests; document flags.

## 4. Resume dependencies
- [x] 4.1 Track public speech/caption inputs, invalidate downstream artifacts and support pruned rebuilds; verify voice/model/rate changes, mode transitions, stale SRT rejection and unchanged resume reuse with offline tests; document legacy regeneration.

## 5. Integration
- [x] 5.1 Run full backend pytest, generated-fixture FFmpeg audio-mode checks, web tests/lint/build, relevant Playwright flows and targeted/all strict OpenSpec validation; record actual results.

Verification on 2026-12-03:

- Full backend `pytest -q`: 281 passed, 13 integration tests deselected; only existing deprecation warnings.
- Real generated-fixture `test_render_integration.py -m integration -k audio_modes`: 3 passed.
- Web `npm test -- --pool=threads --maxWorkers=1`: 53 passed; `npm run lint` and `npm run build`: passed.
- Playwright `studio.spec.ts`: 4 passed. Ran using the ignored temporary configuration/frontend copy
  on ports 3101/8101 with an isolated SQLite database and data root, preserving the running local studio.
  The music flow imports an explicit offline fixture instead of relying on an empty random selection.
- Targeted OpenSpec strict validation and all-change strict validation passed (20 changes).
- No real provider calls, root environment changes, dependencies, database migrations, commits or archives.

## Workflow follow-up
- Do not commit or archive without the user's request.
