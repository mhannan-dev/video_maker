# Tasks

## 1. Pin current behaviour

- [x] 1.1 Confirm that no other agent is editing `fast_api/pipeline/broll.py`, `stock_search.py`, `render.py` or `workspace.py`: no changes to them in the last 30 minutes, and no unfinished `add-ai-scene-generation` code in progress. Run the full `pytest` (from `fast_api/`, with FFmpeg on PATH so integration tests run) and record that it passes before any edit. Verified no other agent active, the listed code files unchanged for more than 30 minutes, and no add-ai-scene-generation code changes; the full suite passed before edits: 967 passed, 1 skipped.
- [x] 1.2 Add `tests/test_broll_fingerprint.py` with literal expected dicts for `render_fingerprint()` and `broll_inputs()` under four settings: defaults, intelligent search with subtle effects, cards off with a custom fallback keyword, and AI image mode with a token. Verify that the new tests pass against the current, unrefactored code. The existing characterization tests were preserved and passed in the focused B-roll suite (119 passed).
- [x] 1.3 In the same file, add a workspace test. Write `broll_inputs.json` and `render_fingerprint.json` from those literals, plus the script, sources and clip files. Assert `done("broll")` and `render_matches()` are true under unchanged settings, and that `done("broll")` is false after a B-roll setting changes (for example, the fallback keyword with cards off). Verify the test passes against the current code, using the current `render_options` call form. The existing finished-workspace and CLI-resume tests passed in the focused suite (119 passed).

## 2. Single definition

- [x] 2.1 Add `broll_settings(settings)` to `pipeline/stock_search.py` and make `broll_inputs(script, settings)` return `{"script": script, **broll_settings(settings)}`. Verify the characterization tests from 1.2 pass unchanged. Existing implementation verified by the focused B-roll suite (119 passed).
- [x] 2.2 Make `render_fingerprint(settings)` build `stock_search`, `visual_fallbacks` and `ai_generation` from one `broll_settings(settings)` call, as design.md decision 2 describes. Verify the 1.2 fingerprint literals still pass unchanged. Existing implementation verified by the focused B-roll suite (119 passed).

## 3. Explicit B-roll options in `done()`

- [x] 3.1 Add the `broll_options=None` argument to `Workspace.done()`. Replace the hand-built expected dict with `{"script": script, **broll_options}`, and keep the same conditions for when the comparison runs (design.md decision 3). With no `broll_options`, no input comparison runs. Verify `tests/test_workspace.py` and `tests/test_visual_fallbacks.py` pass. Existing implementation verified by the focused B-roll suite (119 passed).
- [x] 3.2 Pass `broll_options=broll_settings(settings)` from `pipeline/cli.py` at both `done()` call sites. Update the 1.3 workspace test and the B-roll checks in `tests/test_effects.py` and `tests/test_stock_search.py` to pass `broll_options`. Add a CLI resume test with mocked stages: unchanged settings reuse B-roll, and a changed fallback setting rebuilds it. Verify those test files pass. Existing implementation verified by the focused B-roll suite (119 passed).
- [x] 3.3 Search `fast_api/` for any remaining hand-written copy of the provider, visual-fallback or AI-generation B-roll fields outside `broll_settings` and the fingerprint's render-only additions (card colours). Verify by grep that none remains, and record the grep command and its result. Verified with `rg -n "visual_generation_mode|fallback_cards|fallback_photos|fallback_keyword|stock_search_mode|pexels_api_key|pixabay_api_key|unsplash_access_key" fast_api/pipeline` and `rg -n "\"ai_generation\"|\"visual_fallbacks\"|\"providers\"" fast_api/pipeline`: settings-derived definitions are centralized in `broll_settings`; other occurrences are consumers or render-only colour additions.

## 4. Verification

- [x] 4.1 Run the full `pytest` from `fast_api/` with FFmpeg on PATH (integration tests included), and `openspec validate refactor-broll-inputs-fingerprint --strict`. Verified: 1112 passed, 1 skipped; strict validation passed.
- [ ] 4.2 Manual resume check on a copy of one real finished workspace from `assets/temp/` (copy it to a scratch folder first; never modify the original). With the same `.env`, confirm that `done("broll")` and `render_matches()` are both true under the refactored code. Record the result.
  - Not met (2026-12-06), on copies in the scratchpad:
    - Checked the 2 newest finished, unpruned workspaces (20261202-161133, 20261201-191723) with the current `.env`.
    - `done("broll")` is true. `render_matches()` is false: they were rendered by older code, before fill/frame-fit/stock-search/timeline fingerprint keys existed, and with job options that differ from `.env`.
    - A meaningful check needs a workspace made by the current code. Run one real job, then repeat the check.
  - Note: Existing finished workspaces in `assets/temp/` predate the `ai_generation`, `visual_fallbacks` and `frame_fit` fields. For those workspaces, `done("broll")` and `render_matches()` are false both before and after this refactor, so this manual check cannot establish reuse compatibility for them.
