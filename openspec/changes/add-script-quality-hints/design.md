# Design: Advisory script quality hints

## Backend

Add a pure `pipeline/script_hints.py` evaluator. Resolve the language through `pipeline.languages.resolve`, estimate speech seconds as whitespace-delimited words divided by the language's WPM, and compare per-scene estimates with 2 and 8 seconds. Compare total estimated speech with the requested duration using a strict 15% threshold. Keep the abstract keyword vocabulary in one documented constant, initially including success, growth, hope, future, economy, idea, motivation, love, freedom, and change.

Check keywords with normalized whitespace tokens and a Latin-letter test; detect Bengali and ASCII digits in Bangla narration. Detect repetition only against the immediately preceding scene after trimming and case-folding. Use `local_library.search_local(keyword, None, settings)` and return a boolean positive hint without exposing local paths or triggering network search.

Append hints to draft and split responses without changing existing script fields. Add `POST /api/scripts/check` with a strict Pydantic model containing CreatorScript fields, bounded duration, and `bn` or `en` language; protect it with `require_csrf`. Reuse normal request validation for 422 responses. The endpoint performs no AI calls.

## Web

Add shared hint types and a debounced hook that calls `api("/scripts/check")`, cancels outdated timers, and ignores stale responses. Reuse a small display component for the warning count and per-field hint styles. Render it in `ScriptReview` and the own-script scene list; show the own-clip message only for `abstract` and `not_english`. Draft and split hints display immediately, then live checks replace them as the creator edits. Hint request failures remain non-blocking.

Update the Bangla guide with the requested concise writing rules. Keep script evaluation and matching decisions in FastAPI; web only renders returned hints.

## Verification

Unit tests cover every code in both language contexts where language affects behavior; API tests cover draft/split/check shapes, validation, CSRF/auth and unchanged split narration. Vitest covers hint placement, positive local styling and debounce. Playwright covers a bad pasted keyword, correction clearing the hint, and creating a video while a hint is visible. Run the full required pytest, web and OpenSpec checks. Leave creator usefulness review unticked pending human input.
