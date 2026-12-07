## 1. API

- [x] 1.1 Add the publishing fields, defaults, normalization and limits to `ProductionSheet`. Verify with tests in `fast_api/tests/api/test_youtube_projects_api.py` for every scenario in the spec. Verified 2026-12-07: `test_youtube_projects_api.py` 14 passed (new: publishing fields saved, older-sheet defaults, friendly words normalized, 8 invalid cases return 422 and create nothing).

## 2. Web

- [x] 2.1 Extend `ProductionSheet` in `web/lib/types.ts` with optional fields; show the Publishing section and the voiceover script in `ProjectCard`; update the importer hint and example. Verify with vitest in `web/tests/youtube-dashboard.test.tsx` (new sheet, older sheet), `npx tsc --noEmit` and `npm run lint`. Verified 2026-12-07: `youtube-dashboard.test.tsx` 8 passed (new: publishing plan and voiceover script; older project defaults); tsc and eslint clean on the changed files.

## 3. Review

- [ ] 3.1 Human review: import a real sheet for a Reel and a long video and check the card.
