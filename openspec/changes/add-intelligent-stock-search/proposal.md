# Proposal

## Why

Stock search currently takes the first unused result from the first successful provider/query.
Creators need scene-context matching, cross-provider ranking and an explanation of why a clip was selected.

## What Changes

- Add an opt-in intelligent search mode, retaining standard search and legacy jobs.
- Use DeepSeek for bounded English search queries/context, and multilingual local embeddings for retrieval.
- Collect Pexels/Pixabay candidates together and use a workspace-scoped SQLite exact vector index.
- Rank with semantic relevance 45%, metadata quality 20%, keyword relevance 15%, aspect fit 10%,
  metadata continuity 10%; filter unusable/repeated clips and retry the next ranked download.
- Persist score breakdowns and display them with selected sources in the studio.
- Add installation/readiness documentation and optional local embedding dependencies.

## Capabilities

### New Capabilities
- `intelligent-stock-search`: Contextual stock retrieval, ranking, provenance and creator controls.

### Modified Capabilities
None; no main specs have been archived. Other in-flight visual fallback/graphics tasks remain untouched.

## Impact

Only `fast_api/`, `web/`, non-secret `.env.example` and OpenSpec artifacts change.
SQLite stores per-workspace vectors; existing PostgreSQL job/source tables remain unchanged.
No OpenAI API/key, new image/video generation, or paid acceptance calls are required.
