## 1. Planning
- [x] 1.1 Define hint rules, API response shapes, and the three Studio paths in proposal, spec, and design.

## 2. FastAPI rules and contract
- [x] 2.1 Implement the pure hint evaluator, centralized documented abstract-word list, local-library matching, and language-aware pacing/digit checks.
- [x] 2.2 Add hints to draft and split responses and add authenticated CSRF-protected `POST /api/scripts/check` with 422 validation.
- [x] 2.3 Add unit tests for every hint code and API tests for draft, split, check, validation, auth/CSRF, and narration preservation; run focused FastAPI tests.

## 3. Studio guidance
- [x] 3.1 Add hint types, debounced script-check client hook, and reusable warning/positive display with a summary line.
- [x] 3.2 Display initial and live hints in the topic-to-draft review path without blocking creation.
- [x] 3.3 Display split-script and custom-media scene hints, retain verbatim narration, and explain creator clip upload for abstract/non-English keywords.
- [x] 3.4 Add the requested Bangla script-writing guidance to the guide page.
- [x] 3.5 Add Vitest coverage for review/split display, debounce and positive styling, plus Playwright coverage for hint, correction, and creation while hints remain; run focused web tests.

## 4. Verification and review
- [x] 4.1 Run full pytest, `npm test`, `npm run lint`, `npm run build`, `npx playwright test`, and `openspec validate --all --strict`.
- [ ] 4.2 Human review: creator writes one Bangla and one English script and confirms the hints are useful and not noisy.
