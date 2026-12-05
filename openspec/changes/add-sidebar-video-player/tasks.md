# Tasks

## 1. Latest success data

- [x] 1.1 Add a selector that returns the newest job with `status === "succeeded"` and a non-empty `output_file`, comparing `created_at` and using `id` as a tie-breaker; verify a unit test covers no jobs, non-success statuses, missing outputs, newest-wins and tie-breaking.
- [x] 1.2 Pass the selected job from `web/app/new/video/page.tsx` to `NewVideoForm` as an optional `latestJob` prop; verify `npm run build` passes and the form type-checks without the prop for existing callers.

## 2. Sidebar player

- [x] 2.1 Add a sidebar player that renders a native `<video controls playsInline preload="metadata">` with `aria-label="Latest video"` and no autoplay, plus the title, canvas ratio, resolution, duration, open-project link and MP4 download link; verify `web/tests/studio.test.tsx` asserts the label, `src`, controls, download URL and project link.
- [x] 2.2 Render the player only when `latestJob` exists and keep the existing inspiration poster and workflow guide otherwise; verify component tests cover both states and the poster remains `aria-hidden`.

## 3. Styling and responsive coverage

- [x] 3.1 Add the modern player card and frame styles in `web/app/globals.css` and `web/app/theme.css` for landscape, vertical, square, portrait and cinema, with a 16:9 fallback, capped height, contained video and visible focus states; verify `npm run lint` and `npm run build` pass.
- [x] 3.2 Extend `web/e2e/studio.spec.ts` to finish a demo video, return to `/new/video`, play the sidebar video and download it; verify the player is visible and the download filename ends in `.mp4`.
- [x] 3.3 Add a visual-baseline screenshot of `/new/video` with a finished video and a mobile check that the page has no horizontal overflow; verify `npx playwright test` passes.

## 4. Integration checks

- [x] 4.1 Run `npm test`, `npm run lint` and `npm run build` from `web/`; verify all pass.
- [x] 4.2 Run `npx playwright test` from `web/`; verify the desktop and mobile suites pass.
- [x] 4.3 Run `openspec validate --all --strict`; verify the change is valid.
- [x] 4.4 Human review: open `/new/video` with a finished vertical video, confirm the sidebar player, controls, metadata, open and download actions, and no layout overflow; tick after watching the result. Verified the Playwright screenshot and focused browser run: vertical 9:16 preview, native controls, 720p/10s metadata, open/download actions, and no horizontal overflow.

## Workflow follow-up

- Archive the change only after the user asks and the review task passes.
