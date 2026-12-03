# Design

## Context

See proposal.md. `pipeline/broll.py` returns the first unused video; provider records have dimensions,
IDs and public page URLs but inconsistent descriptions/tags. Job options are JSON. Source rows use
fixed PostgreSQL columns while `sources.json` is retained by cleanup.

## Goals / Non-Goals

Goals: bounded, reproducible semantic search, all five weights, offline testability and visible provenance.
Non-goals: generative media, global media-corpus crawling, ANN infrastructure, frame/colour/blur scoring,
automatic stock-photo/card fallback, and changing the existing standard selection algorithm.

## Decisions

### Providers and embeddings

DeepSeek (`stock_search_model`, default `deepseek-flash`) plans one scene at a time using JSON output,
30-second timeout, one transport retry and at most 3 total queries including the original keyword.
Validate bounded strings and ignore invalid JSON; fallback to the original keyword without logging raw output.
Cache plans by scene content, model and query limit. Do not invent media descriptions from search queries.

Use `intfloat/multilingual-e5-small` via optional `sentence-transformers`, CPU inference, normalized vectors,
and required `query:`/`passage:` prefixes. The model supports Bangla and English. Prepare it explicitly under
the data root's ignored `.tools/models/`; ordinary generation only loads local files. A prepared-model marker
records repository/revision. No new embedding API or credentials are needed.

SQLite in `<workspace>/search/index.sqlite3` stores only bounded candidate IDs, descriptions, model identity
and vectors. Exact cosine search over the current candidate pool is appropriate for <=60 candidates per scene;
this is not a global provider-wide vector database. No private text/vector cache crosses workspaces.

References: https://api-docs.deepseek.com/guides/json_mode/ ;
https://huggingface.co/intfloat/multilingual-e5-small ;
https://www.sbert.net/docs/package_reference/sentence_transformer/model.html .

### Ranking and quality

Extract real descriptions/tags or human-readable provider page slugs. Missing descriptions score zero semantic
and keyword relevance. Collect at most 10 results per provider per query, deduplicate provider/ID, with a
configurable pool cap (default 30, maximum 60). Interleave provider results before applying the cap.
Exclude previously selected IDs and short sides below `stock_min_short_side` (default 360).

Semantic = cosine clamped to [0,1]; keyword = best query-token Jaccard overlap; quality = .8 times min(width/targetW,
height/targetH,1) plus .2 times min(fps/30,1), unknown FPS .5. Aspect fit = min(sourceAR/targetAR,targetAR/sourceAR).
Continuity = mean of aspect and FPS similarity to the previous selected clip, unknown FPS .5; first scene .5.
Tie-break by provider and video ID. These are metadata proxies, not claims about aesthetic quality or actual motion.

Each selected record carries ranking {total, components, weights, reason, basis}. Probe the downloaded video
before accepting it; remove unusable downloaded output, then try the next ranked result. No repeated searches
or paid planning on a download retry. If none is eligible, fail honestly with a scene-specific error.

### Settings, persistence and resume

Settings: stock_search_mode standard|intelligent (default standard), stock_search_model, stock_max_queries 1..3,
stock_max_candidates 1..60, stock_min_short_side 90..2160. CLI flags explicitly forward these saved public settings;
legacy jobs default to standard. DeepSeek's existing key is reused only by the chosen provider integration.
No live paid calls are part of verification. `.env.example` gains non-secret examples only.

Store a B-roll input fingerprint including script, canvas/resolution, public search settings and embedding identity
after successful sourcing. Standard legacy manifests remain reusable; intelligent mode requires a matching
fingerprint. A rebuilt B-roll stage invalidates rendered completion even if audio is unchanged.

No migration: ranking details remain in `sources.json`. Authorized source responses merge only validated ranking
details for matching scene/provider/ID from the owned workspace into DB source rows. Existing workspace scoping,
CSRF, 401/403/404 behavior and video/download routes stay unchanged.

### HTTP and studio contract

POST /api/jobs adds optional stock_search_mode standard|intelligent, omitted/null resolves installation default,
invalid values 422, success 201 same Job envelope. Saved options include concrete mode and resolved public
search settings. GET /api/options adds defaults.stock_search_mode and stock_search readiness/weights metadata.
GET /api/status adds optional intelligent-search readiness. GET /api/jobs/{id}/sources keeps 200/404 and adds
optional ranking {total:number,components:{semantic,quality,keyword,aspect,continuity},weights:{same keys},
reason:string,basis:string}; old source items omit it. Secrets and signed URLs never enter these additions.
Web calls continue through lib/api.ts and /api, adding a search-mode control and expandable score explanation.

## Risks / Trade-offs

- Sparse provider descriptions limit semantic matching: explain the metadata basis rather than inventing evidence.
- Local model setup consumes disk and initial download time: optional dependency and explicit setup command.
- Metadata ranking cannot establish true visual continuity: label the proxy and retain the score breakdown.
- Cache or planner failures must not masquerade as successful semantic inference; model failure is actionable.

## Migration Plan

Deploy additive code/options, prepare the local model if intelligent mode is desired, then restart the backend.
Existing jobs and installations default to standard search. No schema extension, archive or commit is required.
