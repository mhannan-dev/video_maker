# Tasks

## 1. Sidebar guide

- [x] 1.1 Add a `Video guide` link to the signed-in sidebar, an active state for `/guide`, and an accessible name at the icon-only mobile breakpoint; verify shell tests cover its destination and accessible label.
- [x] 1.2 Create the responsive `/guide` page with numbered English-Bangla instructions explaining topic-driven story/voiceover-script/narration and stock B-roll generation, video settings, and the supported YouTube Audio Library MP3 import with track details and required attribution; explicitly avoid custom-script or video-clip upload instructions. Verify page tests check the relevant control labels and Bangla copy.
- [x] 1.3 Verify the guide does not submit or modify video jobs and remains keyboard accessible at desktop and mobile widths; add/run the focused browser flow and verify there is no horizontal overflow.

## 2. Integration verification

- [x] 2.1 Run `npm test`, `npm run lint`, and `npm run build` from `web/`; verify all guide and existing web checks pass.
- [x] 2.2 Run `npx playwright test` from `web/` and `openspec validate add-bilingual-video-creation-guide --strict`; verify navigation, guide display, responsive behavior and change validity.

## 3. Worked-example patch

- [x] 3.1 Add an accurate zinc-script walkthrough with settings, selectable sample, scene keywords, ElevenLabs and existing-MP3 paths, length and visual fallback explanations; verify focused guide tests, lint, TypeScript and production build pass.
- [x] 3.2 Verify the worked example at desktop and 375 px with the existing guide browser flow, including no page overflow or job submission; validate this change strictly.

Verification (2026-12-07): guide Vitest 4/4, guide Playwright 2/2 (1440 px and
375 px, no page overflow or job mutations), TypeScript and production build passed.
Lint has zero errors and one existing `web/lib/api.ts` navigation warning. Strict
OpenSpec validation and `git diff --check` passed. Browser tests use isolated
ports 19425/14404 and an offline fixture; no live provider request was made.

## Workflow follow-up

- Do not archive this change unless the user asks.
