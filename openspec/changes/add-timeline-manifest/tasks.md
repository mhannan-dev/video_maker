# Tasks

Apply `add-render-quality-checks` first; this change records its fill plan and framing.

## 1. Timeline manifest

- [x] 1.1 Add `pipeline/timeline.py` with the version-1 schema, a strict validator (unknown keys, absolute/`..`/escaping paths, missing files, music not in `assets/bgm`, scene timing sums within 1 ms) and the inputs fingerprint with a size+mtime media hash cache; unit tests for a valid manifest and each rejection; verify `pytest tests/test_timeline.py` passes
- [x] 1.2 Implement `build_or_reuse`: builds from durations, sources, fill plan, framing, effects choices, captions and a music choice made at build time; reuses when `inputs` match; rebuilds with a log line when they don't or the recorded track is gone; tests: build, reuse keeps a manual clip swap, input change rebuilds and logs, random music stays the same on reuse; verify `pytest tests/test_timeline.py` passes
- [x] 1.3 Replace the scene commands and mix with `render_from_timeline` (one renderer; plain mode is `motion: none`, no cutaway/key text/fades; voiceover, creator clip-sound bed, music, volume and ducking read from manifest); port the existing render and effects command tests to manifest → command; verify `pytest tests/test_render.py tests/test_effects.py` passes. Verified: 38 passed; timeline + render + effects suite: 54 passed.
- [ ] 1.4 Add `timeline_sha256` to the render fingerprint and `timeline.expected_sha256`; tests: edited manifest re-renders only the render step, unchanged inputs reuse everything, legacy run builds a manifest and renders once; verify `pytest tests/test_workspace.py tests/test_generation_dependencies.py tests/test_cli.py` passes
- [ ] 1.5 FFmpeg integration test (skipped without FFmpeg): render a two-scene job, swap scene 2's clip file in `timeline.json`, resume, and check the second scene changed while the first scene's frames are identical; verify `pytest tests/test_render_integration.py` passes

## 2. Near-duplicate detection

- [ ] 2.1 Add `pipeline/dedupe.py`: three-frame sampling in one FFmpeg call, 64-bit dHash, signature v1, the 2-of-3 / distance ≤ 10 match with ±1 alignment; unit tests on synthetic frames (identical, re-encoded, trimmed by one sample position, different); verify `pytest tests/test_dedupe.py` passes
- [ ] 2.2 Use signatures in standard, intelligent, fill and cutaway sourcing: reject in-job matches, prefilter search results by provider ID against job + history, last-resort least-recently-used reuse marked `repeated`, unreadable clip → unusable; tests with mocked providers/FFmpeg for each path; verify `pytest tests/test_broll.py tests/test_stock_search.py tests/test_effects.py` passes
- [ ] 2.3 Add CLI `--history <file>` (missing → continue, invalid → warning and continue); tests; verify `pytest tests/test_cli.py` passes
- [x] 2.4 Add Alembic `0005_media_usage_and_licences` with `down_revision = "0004_add_ai_source_metadata"` (`media_usage` table and indexes; `job_sources.license_id`, `license_version`), models in `app/db.py`; add tests that upgrade from 0004 to 0005 and downgrade back to 0004, verifying created/dropped tables and columns; verify `pytest tests/api/test_db.py` passes (and `tests/api/test_postgres_integration.py` with Docker Postgres running). Verified: migration lifecycle tests and PostgreSQL integration passed in the full pytest run.
- [ ] 2.5 Add `DEDUPE_HISTORY_DAYS` (integer ≥ 0, default 30) to settings and `.env.example`; the runner writes `history.json` (tenant-scoped, window, newest 2,000, excluding the current job) and passes `--history`; after success it stores `media_usage` rows in the `replace_sources` transaction; tests: other workspace ignored, `0` disables, failed job stores nothing, job deletion cascades; verify `pytest tests/api` passes

## 3. Licence registry and records

- [ ] 3.1 Add `pipeline/licences.py` with `REGISTRY`/`REGISTRY_VERSION` and `allowed()`; tests: every searchable provider has a complete entry, non-commercial and unknown providers are not allowed; verify `pytest tests/test_licences.py` passes
- [ ] 3.2 Gate provider and cutaway selection on `allowed()`; move the Unsplash download ping behind registry obligations with unchanged behaviour; add licence fields to every source record; tests including the existing Unsplash tests unchanged; verify `pytest tests/test_broll.py tests/test_effects.py` passes
- [ ] 3.3 Return `license_id`, `license_version`, `license_name`, `license_url`, `attribution` from `/api/jobs/{id}/sources` (file and DB paths; legacy records unchanged); verify `pytest tests/api` passes

## 4. Credits

- [ ] 4.1 Check each registry entry against the provider's current published licence page and API terms; record the check date as the entry version; note any difference in this task before ticking it
- [ ] 4.2 Write `output/<stem>.credits.txt` from the render step (footage incl. fill/cutaway, music title and attribution, review notice; no music section without music); tests for content, ordering and the no-music case; verify `pytest tests/test_render.py` passes
- [ ] 4.3 Add `GET /api/jobs/{job_id}/credits` (`200 text/plain; charset=utf-8`, `404 Credits not available`, `401`, tenant and uniqueness checks as `/video`); tests; verify `pytest tests/api` passes
- [ ] 4.4 Studio: `api.credits`, "Copy credits" button with "Copied" confirmation (hidden on 404), licence name in the sources table; fake pipeline writes a credits file; component tests; Playwright test copies credits for a fake job; verify `npm test`, `npm run lint` and `npx playwright test` pass

## 5. Docs and verification

- [ ] 5.1 Document the manifest (what it contains, reuse/rebuild rule, editing caveat), duplicate rules and `DEDUPE_HISTORY_DAYS`, the licence registry and credits in `fast_api/README.md` and the root README; verify the documented keys match `.env.example`
- [ ] 5.2 Human review: run two real jobs on similar topics in one workspace and confirm the second avoids the first's clips; confirm the credits text is correct and paste-ready; record the result
- [ ] 5.3 Run full `pytest`, `npm test`, `npm run lint`, `npm run build`, `npx playwright test` and `openspec validate add-timeline-manifest --strict`; verify all pass
