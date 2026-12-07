# Tasks

## 1. Regeneration draft API

- [x] 1.1 Add `GET /api/jobs/{job_id}/regeneration` with workspace ownership, inactive-job checks, safe saved-script loading, option allowlisting, and custom-media summary; add API tests for success, script absence/invalidity, active jobs, CSRF-independent authenticated reads, and unknown/foreign jobs.

## 2. Studio Edit & Regenerate flow

- [x] 2.1 Add the terminal-job action and `/generate/video?from=<id>` prefill flow for topic, script, and supported settings; preserve script editing paths, disclose custom-media re-upload, and add Vitest coverage for the source loading and initialized form states.
- [x] 2.2 Add an end-to-end test proving edits submit a distinct new job while the original remains available; document the behavior and custom-media re-upload requirement in `fast_api/README.md` and verify the documentation matches the UI.

- [x] 2.3 Add the Edit & Regenerate action to inactive rows of the Jobs list (not on queued or running rows); add Vitest coverage. Verified 2026-12-07: `npx vitest run tests/studio.test.tsx` 93 passed (new test "jobs list offers Edit & Regenerate on inactive rows only"); tsc and eslint clean.

## 3. Integration verification

- [ ] 3.1 Run the focused FastAPI and web tests, full pytest, web `npm test`, `npm run lint`, `npx tsc --noEmit -p .`, `npm run build`, isolated Playwright suite, and `openspec validate --all --strict`; record exact results before marking complete.
  - Full pytest, web unit tests, typecheck, build, lint, strict OpenSpec validation, and the focused Edit & Regenerate browser scenario passed. The full Playwright run recorded an existing smoke-test failure (`create a video, finish all steps...`: expected default effects mode `subtle`, received `off`); leave this verification task unticked until the full suite passes.
