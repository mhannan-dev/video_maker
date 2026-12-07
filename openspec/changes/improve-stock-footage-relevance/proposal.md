## Why

An audit of real jobs (2026-12-07) showed that stock footage often doesn't match the scene:

- **A half-matching local clip always wins.** The local library is searched first, and a clip that matches half the keyword's words is used without asking any online provider. "corporate layoffs" got an aerial shot of city buildings because only "corporate" matched.
- **Standard search takes the first provider that answers.** Pexels → Pixabay → Coverr is a fixed order, and the first result list that is not empty wins. Within that list, clips are sorted by aspect ratio, not relevance. Across 61 real scenes, Coverr was chosen 0 times even with a key, because Pixabay almost always returns something.
- **The broader retry uses the keyword's first word.** In English visual keywords the first word is usually an adjective: "social media comment" → "social", "motivational applause" → "motivational", "chemical ripened mango" → "chemical". The retry footage is then unrelated.

## What Changes

- **Candidates compete on relevance.** For each search step, standard search collects the results of the local library and every configured stock video or photo provider (Pexels, Pixabay, Coverr, Unsplash), then picks the eligible candidate whose text matches the most query words. Ties go to a clip whose shape fits the canvas, then to the provider order, then to the provider's own result order. The public providers (Wikimedia Commons, Internet Archive) are searched only when none of the others has an eligible candidate.
- **A local clip skips online search only on a full match.** If a local clip matches every word of the query, it is used without calling online providers. A partial local match competes with the online results instead.
- **Intelligent search follows the same local rule.** Local candidates no longer block online search unless one fully matches a planned query; otherwise local and online candidates are ranked together.
- **The broader retry uses the keyword's main noun.** The retry step uses the last word of the keyword (its head noun), skipping filler words such as "footage", "shot", "close up" or "slow motion": "chemical ripened mango" → "mango", "motivational applause" → "applause".
- Each choice is logged with its provider, match share and candidate count, so footage choices can be checked later.

## Capabilities

### New Capabilities
- `stock-footage-selection`: how one scene's footage is chosen among local and online candidates, and which query the broader retry uses.

### Modified Capabilities
None in `openspec/specs/` (it holds no archived specs yet). This change supersedes these not-yet-archived requirements:
- `add-visual-fallbacks` → `visual-fallbacks`, "first unused match … trying Pexels before Pixabay" and "the keyword's first word";
- `add-local-footage-library` → local-first ordering in intelligent mode;
- `build-faceless-video-pipeline` → `broll-sourcing`, "the first word of the keyword".
They must be reconciled before those changes are archived (task 4.1).

## Impact

- `fast_api/pipeline/broll.py` (`source_scene`, a new head-word helper), `fast_api/pipeline/stock_search.py` (`intelligent_candidates`), `fast_api/pipeline/local_library.py` (a shared query-match helper).
- Tests: `tests/test_visual_fallbacks.py`, `tests/test_broll.py`, `tests/test_stock_search.py`, `tests/test_local_library.py` and new tests.
- More provider calls per scene in standard mode: one per configured video provider instead of usually one. Wikimedia Commons and Internet Archive are still called only as a fallback.
- No API, database or `web/` change. Nothing in `rust_api/` or `laravel_rust_api/`.
