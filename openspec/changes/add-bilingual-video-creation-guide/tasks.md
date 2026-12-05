# Tasks

## 1. Sidebar guide

- [x] 1.1 Add a `Video guide` link to the signed-in sidebar, an active state for `/guide`, and an accessible name at the icon-only mobile breakpoint; verify shell tests cover its destination and accessible label.
- [x] 1.2 Create the responsive `/guide` page with numbered English-Bangla instructions explaining topic-driven story/voiceover-script/narration and stock B-roll generation, video settings, and the supported YouTube Audio Library MP3 import with track details and required attribution; explicitly avoid custom-script or video-clip upload instructions. Verify page tests check the relevant control labels and Bangla copy.
- [x] 1.3 Verify the guide does not submit or modify video jobs and remains keyboard accessible at desktop and mobile widths; add/run the focused browser flow and verify there is no horizontal overflow.

## 2. Integration verification

- [x] 2.1 Run `npm test`, `npm run lint`, and `npm run build` from `web/`; verify all guide and existing web checks pass.
- [x] 2.2 Run `npx playwright test` from `web/` and `openspec validate add-bilingual-video-creation-guide --strict`; verify navigation, guide display, responsive behavior and change validity.

## Workflow follow-up

- Do not archive this change unless the user asks.
