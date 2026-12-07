# Tasks

## 1. OpenSpec plan

- [x] 1.1 Add `proposal.md`, `specs/web-ui/spec.md`, `design.md`, `tasks.md` and `.openspec.yaml` for `improve-generate-video-usability`, then run `openspec validate improve-generate-video-usability --strict`. (2026-12-07: Change 'improve-generate-video-usability' is valid)

## 2. Form structure and guidance

- [ ] 2.1 Split `NewVideoForm`'s return into `FormStep`, `FormProgress`, `SummaryLine` and `DisabledReasons` components and arrange the controls into Idea, Look and sound and Extras. Verify with vitest that `npx vitest run` still passes and the progress group names the three steps.
- [ ] 2.2 Add the disabled-reason list from the button's existing conditions, with each entry scrolling to its field or linking to Setup. Verify with vitest: an in-progress upload and an unconfigured provider each show their reason and Create is disabled; with no reason the list is absent and Create is enabled.
- [ ] 2.3 Add the one-line summary above Create with duration, ratio, language, voice, music and subtitles, each part jumping to its field. Verify with vitest that the recap shows the chosen values and that activating a part moves focus to its control.
- [ ] 2.4 Hide subtitle details until Subtitles is on and keep Advanced settings collapsed with a one-line summary of values that differ from the defaults. Verify with vitest: subtitle controls are absent until enabled, and the Advanced summary updates when resolution or frame rate changes.
- [ ] 2.5 Add one short hint per field, including "anything left empty is generated automatically" in Your own media.

## 3. Errors, draft and reset

- [ ] 3.1 Keep the topic limit and live counter, show errors next to fields, and move focus to the first error on submit. Verify with vitest: submitting an empty topic shows the error and moves focus to the topic field.
- [ ] 3.2 Add `web/lib/new-video-draft.ts` and persist/restore the topic and chosen options in `localStorage`, guarded by `try/catch` and excluding uploads and secrets. Add Start over and clear the draft on success. Verify with vitest: a written draft is restored, Start over clears the fields and the stored draft, and a throwing `localStorage` does not break the form.

## 4. Accessibility and mobile

- [ ] 4.1 Wire visible labels and `aria-describedby` hints/errors, keep `role="alert"`/`role="status"` regions accurate, and use theme tokens for the new styles. Verify with `npm run lint` and `npx tsc --noEmit`.
- [ ] 4.2 Add the mobile layout: the aside moves below the form and the submit bar sticks to the bottom, with no horizontal scroll at 375 px. Verify with the Playwright suites and a 375 px manual check.

## 5. Verification

- [ ] 5.1 From `web/`, run `npx vitest run`, `npm run lint`, `npx tsc --noEmit`, `npm run build`, `npx playwright test e2e/studio.spec.ts e2e/custom-media.spec.ts` and `openspec validate improve-generate-video-usability --strict`.
- [ ] 5.2 Human review: open `/generate/video` in light and dark themes at 1440 px and 375 px, check contrast, focus, the aside placement and the sticky submit bar.
