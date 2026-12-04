# Tasks

## 1. Replicate client and configuration

- [x] 1.1 Add settings for server-side Replicate token, image/video model IDs, CLI generation mode, prediction timeout, and maximum generated scenes; validate model IDs, timeout, and the default three-scene cap. Verify config unit tests and `.env.example` parity.
- [x] 1.2 Implement Replicate prediction creation, polling with a deadline, output URL allowlisting, bounded atomic downloads, MIME/size validation, and credential-safe errors. Verify mocked client tests for success, polling, failure, timeout, unsafe URL, and malformed output.

## 2. Pipeline integration

- [x] 2.1 Add image/video generation to the unmatched-scene fallback chain after stock videos/photos and before text cards, honoring per-job mode and the maximum scene count. Verify source tests for mode off, image/video success, cap reached, provider missing/failure, and preserved stock-first ordering.
- [x] 2.2 Store generated files and provenance (`kind`, provider, model, generation mode) in the job workspace and keep generated video audio out of the final mix. Verify mixed source-manifest and FFmpeg command tests.
- [x] 2.3 Update pipeline documentation and `.env.example` for Replicate setup, default models, generated-scene limits, fallback behavior, and provider charges. Verify documented setting names match `Settings`.

## 3. FastAPI contract

- [x] 3.1 Add optional `visual_generation_mode` to job creation with default `off`, persist and pass it to the pipeline, and add readiness/modes/models/limit to `GET /api/options` without exposing credentials. Verify request validation, option responses, stored job parameters, and secret-redaction tests.
- [x] 3.2 Add nullable `model` and `generation_mode` columns to `job_sources`, migrate existing rows unchanged, and return optional source metadata while preserving legacy video/photo/card records. Verify migration up/down and `/api/jobs/{id}/sources` for generated image/video and old source records.

## 4. Web studio

- [x] 4.1 Add generation mode to web API types and the create-video form, show provider readiness and the per-job cap/possible provider charges, and submit the selected mode. Verify form and API request tests for all modes and default-off behavior.
- [x] 4.2 Label generated image/video sources with their model and omit stock license links. Verify source table tests for generated and stock items.
- [x] 4.3 Document the creator workflow and server-side provider setup. Verify the README matches the API choices and environment variables.

## 5. Integration verification

- [ ] 5.1 Run `pytest` from `fast_api/`, `npm test`, `npm run lint`, `npm run build`, and `npx playwright test` from `web/`, and `openspec validate add-ai-scene-generation --strict`; record every result and leave any failing verification task unchecked.
- [ ] 5.2 Human review: configure a Replicate test account, create one image-fallback job and one video-fallback job with rare stock keywords, and confirm generated files render, sources show the correct model, no credentials appear in responses/logs, and the fallback limit is respected.

Verification notes:
- Backend full suite: 910 passed, 21 deselected; the subsequently added AI mode-off case also passed in the focused AI sourcing run (6 passed).
- Web unit suite: 85 passed. `npm run lint` and `npm run build` passed.
- Playwright run: 3 passed and 4 failed on existing end-to-end expectations for demo job completion and subtitle controls. AI UI payload/source-label tests pass in the web unit suite.
- Live provider review is still pending; no Replicate prediction was made during automated verification.
