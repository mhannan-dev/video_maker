## Context

`broll.source_scene` walks search steps (video for the keyword, photo for the keyword, video for a broader query, photo for a broader query, then the generic keyword when cards are off). Today each step returns the first eligible candidate of the first provider that answers, and the local library is that first provider. `stock_search.intelligent_candidates` ranks well, but treats any local match as a reason to skip online search.

## Decisions

1. **Match score.** `local_library.query_match(query, text)` is the share of the query's words found in the text, using the library's existing tokenizer (case folding, plural stripping, noise words). The text is the candidate's description, its page name (`page_description(page_url)`) and, for local clips, the library file stem. The provider's own `keyword` field is not used, because it echoes the query.
2. **Ranking key per step.** `(-match, not aspect_fits, provider_order, result_position)`. `aspect_fits` is `ratio_fit(clip, canvas) >= 0.75`, so a landscape clip on a vertical canvas loses ties without ever beating a better match. Rounding the match share to 3 decimals keeps ties stable.
3. **Two provider groups.** Group 1 is the local library (video steps) plus the keyed providers in the existing order. Group 2 is Wikimedia Commons and Internet Archive. Group 2 runs only when group 1 has no eligible candidate, because the archives are slow, keyless and usually less relevant. This keeps their call count as today.
4. **Full local match short-circuits.** The local library runs first. If one of its eligible candidates has match 1.0, it is returned before any online call. This keeps the creator's library preferred, and keeps API use low, when the library really has the subject.
5. **Head-noun retry.** English visual keywords put the head noun last. `broll.head_word(keyword)` drops trailing filler words and returns the last remaining word. The previous first-word retry is removed. The existing "skip a query already tried" rule prevents a duplicate search for one-word keywords.
6. **Intelligent mode.** Local candidates are still collected first. If any has match 1.0 against a planned query, only local candidates are ranked, as before. Otherwise the online pool is fetched and both pools are ranked together by the existing weighted score. Photos remain a last resort when neither pool has a candidate.
7. **Logging.** The chosen candidate is logged at INFO with provider, id, match percentage and candidate count. No URLs or keys are logged.

## Risks / Trade-offs

- **More API calls:** standard mode now calls every keyed video provider per step instead of usually one. With three keyed providers and five scenes, this is about fifteen calls per job, well within the Pexels, Pixabay and Coverr limits. Retries after a failed download search again, as today.
- **Sparse metadata:** Pixabay tags and Pexels page names are short, so matches are coarse. Ties then fall back to shape and provider order, which is no worse than today.
- **Retry noun can still be abstract**, for example "layoffs". The generic fallback and text cards still apply after it.
