## 1. Shared matching

- [x] 1.1 Add `local_library.query_match(query, text)` and `broll.head_word(keyword)`; verify with unit tests in `tests/test_footage_relevance.py` (plurals, noise words, filler words, one-word keywords). Verified 2026-12-07: `tests/test_footage_relevance.py` 22 passed.

## 2. Standard search

- [x] 2.1 Rewrite `broll.source_scene` steps to collect group-1 candidates (local + keyed providers), short-circuit on a full local match, rank by the design key, and fall back to group 2 (Commons, Archive) only when group 1 is empty; use the head-noun retry. Verify with tests for every scenario in the spec, plus the updated `tests/test_visual_fallbacks.py`. Verified 2026-12-07: relevance, fallback, broll, open-media and Coverr tests pass (218 across the stock test files). Superseded assertions updated: first-word retry → head noun; Coverr is searched alongside Pexels; keyed photo providers compete; a local clip skips online search only on a full match. Commons and Archive stay sequential. Live check with the real keys on six reel keywords: "corporate layoffs" now gets an office-with-employees clip instead of aerial city buildings.

## 3. Intelligent search

- [x] 3.1 Change `stock_search.intelligent_candidates` so local candidates block online search only on a full match; otherwise rank local and online together. Verify with tests in `tests/test_stock_search.py`. Verified 2026-12-07: `test_stock_search.py` passes unchanged (its local case is a full match), plus two intelligent cases in `tests/test_footage_relevance.py`.

## 4. Wrap-up

- [ ] 4.1 Reconcile the superseded requirements in `add-visual-fallbacks`, `add-local-footage-library` and `build-faceless-video-pipeline` before those changes are archived.
- [ ] 4.2 Run the pipeline test files (`test_broll`, `test_visual_fallbacks`, `test_stock_search`, `test_local_library`, `test_dedupe`, `test_licences`, `test_open_media_providers`, `test_footage_relevance`) and then the full pytest suite.
- [ ] 4.3 Human review: make one 20 s video on a real topic and check in Sources that each scene's clip matches its keyword.
