# Tasks

## 1. Retrieval and ranking
- [x] 1.1 Implement bounded DeepSeek query planning, local multilingual embeddings/setup and a workspace SQLite exact vector index; verify mocked planner validation/fallback, vector validation/model invalidation/cache/isolation tests, and document dependencies/setup.
- [x] 1.2 Implement normalized five-component ranking, deterministic cross-provider pooling, duplicate/quality filters and cached-candidate download/probe fallback; verify provider/ranking/source tests and document proxy limitations.

## 2. Execution and API
- [x] 2.1 Add validated settings, CLI flags, B-roll completion fingerprints and saved worker options; verify defaults/env overrides, mode-changing resume and legacy standard behavior with CLI/API/worker tests.
- [x] 2.2 Expose readiness and owned source ranking metadata without schema changes; verify API shape, tenant isolation, missing setup and no secret/signed-URL leakage; document additive contract.

## 3. Studio
- [x] 3.1 Add intelligent/standard selection, readiness copy, job mode and source explanations; verify payloads, legacy fallback, scores and setup states with component tests and browser flow.

## 4. Integration verification
- [x] 4.1 Run full pytest, web test/lint/build, relevant Playwright and targeted/all strict OpenSpec validation. Run local embedding/FFmpeg integration checks if available, report unavailable/live-provider acceptance honestly.

## Workflow follow-up
- No archive or commit without the user's explicit request. Frozen backends remain untouched.
