# Tasks

## 1. Pipeline: pause and candidates

- [ ] 1.1 Add `--stop-before {render}` to `fast_api/pipeline/cli.py` and `run_pipeline(stop_before=…)`: log `Paused before step render in workspace <path>`, print the path, return 0 without a video, and leave resume unaffected; add the line to `tests/test_cli_log_contract.py`; tests for pause, later resume rendering only, and invalid value usage error; verify `cd fast_api; pytest tests/test_cli.py tests/test_cli_log_contract.py` passes
- [ ] 1.2 Extend `Clip` with `thumbnail_url`, `preview_url` and `duration` and map them for Pexels and Pixabay (including the Pixabay fallbacks in design.md); update the fixtures `tests/fixtures/pexels.json` and `pixabay.json` with these fields plus a variant without them; verify `pytest tests/test_broll.py` passes
- [ ] 1.3 Make `source_scene()` return the chosen clip and its ranked candidates, and make `source_broll()` write `candidates.json` atomically (≤6 per scene, chosen first, no extra provider calls); tests for the file shape, the chosen-first order, and the call count unchanged; verify tests pass
- [ ] 1.4 Add a `Workspace.candidates` path and a `library` base helper (`PROJECT_ROOT/assets/library`); create `assets/library/.gitkeep` and the `.gitignore` entries; verify `pytest tests/test_workspace.py` passes

## 2. Jobs: status, option, approve

- [ ] 2.1 Add `review_clips: bool = False` to `CreateJob` and store it in job options; the runner adds `--stop-before render` when `review_clips` is on and `approved` is not; tests for the command contents in both cases; verify `pytest tests/api` passes
- [ ] 2.2 Runner: detect the pause line and set `awaiting_review` (render stays `pending`) before the success/failure check; allow `cancel()` from `awaiting_review`; a resumed, unapproved reviewed job pauses again; tests with `fake_pipeline.py` extended to honour `--stop-before`; verify tests pass
- [ ] 2.3 Implement `POST /api/jobs/{id}/approve` (409 unless `awaiting_review`; sets `approved`, re-queues; the run renders only); if `add-postgres-job-store` is already applied and has a status constraint, add a migration allowing `awaiting_review`; tests for approve → render-only and approve twice → 409; verify tests pass

## 3. Review API (`clip-review`)

- [ ] 3.1 Create `fast_api/app/review.py` router: `GET /api/jobs/{id}/review` (narration, durations, current clip with cached `ffprobe` duration, candidates; 409 unless `awaiting_review`) and `GET …/scenes/{n}/clip` with Range support; tests for the shape, the 409, and a scene index out of range → 404; verify tests pass
- [ ] 3.2 Implement `POST …/scenes/{n}/search` (keyword 1–60 chars, job format and resolution, merge and de-dup, ≤12 kept, empty → "no results" with nothing changed); tests with mocked providers; verify tests pass
- [ ] 3.3 Implement `GET /api/library` (allowed extensions, recursive, POSIX relative paths, paged at 100, durations cached by path+mtime+size) and reject any path outside `assets/library/`; tests including `../` and absolute paths; verify tests pass
- [ ] 3.4 Implement `POST …/scenes/{n}/clip` for a candidate (must be in that scene's `candidates.json`; download from the saved URL) and for a library file (copy). Write atomically, keep the old clip on failure, update the `sources.json` record (library: `provider:"library"`, `licence:"user-provided"`), reject duplicates naming the other scene, and reject when not `awaiting_review`; tests for each spec scenario, including an arbitrary ID refused and a failed download keeping the old clip; verify tests pass

## 4. Frontend (`clip-review` UI)

- [ ] 4.1 Add types and API client methods for review, search, library, swap and approve; add the form checkbox "Review clips before render"; add the `awaiting_review` badge ("Needs review") and history filter; stop polling on `awaiting_review`; component tests; verify `npm test` passes
- [ ] 4.2 Build the `ClipReview` panel: scene cards with narration, duration, a current clip player, the "will loop" chip, a candidate strip with thumbnail and hover preview, "Use this", keyword search, a library picker modal with the rights notice, swap/search errors inline, and a sticky "Approve & render"; component tests for each state (loading, swap error, duplicate message, loop chip, approve); verify `npm test` and `npm run build` pass
- [ ] 4.3 Extend the Playwright demo flow: create a job with review on, wait for "Needs review", swap scene 1 to a candidate and scene 2 to a library fixture clip, approve, see succeeded and play the video; verify `npx playwright test` passes (requires ports 8000/3000 free)

## 5. Docs and verification

- [ ] 5.1 README: the review option, what the review screen does, `assets/library/` usage and the rights notice, `--stop-before render` for the CLI, and that each review search uses one provider call; verify the documented commands run as written
- [ ] 5.2 With real keys: create a 20 s vertical job with review on, swap one clip from search and one from the library, approve, and confirm the final video uses both and `sources.json` records them; record the results
- [ ] 5.3 Run the full `pytest`, `npm test`, `npm run build` and `openspec validate add-clip-review --strict`; verify all pass

## Workflow follow-up

- Archive after `build-faceless-video-pipeline` and `add-web-ui` (this change MODIFIES `video-jobs` and ADDs to `broll-sourcing` and `pipeline-orchestration`).
