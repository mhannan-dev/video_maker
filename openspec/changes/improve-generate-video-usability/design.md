# Design

## Context

- **One component, one long line.** `NewVideoForm` in `web/components/studio.tsx` holds every control and the job request. Its returned JSX is a single, very long line, which makes each usability change risky to apply.
- **Four disable conditions.** The submit button is disabled by `busy || searchUnavailable || (hasOwnScript && ownMedia.uploading) || (elevenlabsModelUnsupported && !recordingInUse) || (!recordingInUse && voiceoverEnabled && !selected.configured && !localFallbackReady && !options.fake_mode)`.
- **No storage today.** Nothing in the form is persisted, and the only uploads live in `OwnMedia`'s in-memory state.
- **The contract is fixed.** `POST /api/jobs` keeps the same body. All network calls stay in `web/lib/api.ts`.
- **Theme tokens.** `web/app/theme.css` defines `--surface`, `--ink`, `--accent`, `--muted`, `--focus`, status colours and both themes. New CSS must use them, not hard-coded colours.

## Goals / Non-Goals

**Goals:**
- A first-time creator can see what to do first, why Create is disabled, and what they chose.
- A reload does not lose an unsent idea, and Start over gives a clean slate.
- Keyboard, screen-reader, contrast and 375 px behaviour are all measured by tests or the human-review task.

**Non-Goals:**
- No new route, no request-body change, no business rule moved into the frontend.
- No upload or secret in storage.
- No multi-page wizard; earlier answers never disappear.

## Decisions

### 1. Split the form into presentational pieces

Keep all state and handlers in `NewVideoForm`; it is the single source of truth and the job body is built there. Extract small, module-level components in `studio.tsx`:

- `FormStep({number, title, hint, complete, children})` renders `<section aria-labelledby>` with a numbered badge, a heading, the hint and an optional "Ready" mark.
- `FormProgress({ideaReady})` renders an `aria-label="Form progress"` group listing the three steps and a track. It is **not** `role="status"`, so existing `getByRole("status")` assertions stay unambiguous.
- `SummaryLine({parts})` renders the recap as a list of `<button type="button">` parts; each calls `jumpTo(id)`.
- `DisabledReasons({reasons})` renders a `<ul role="status">` only when the list is non-empty.

The large return is rewritten as multiline JSX using these pieces. Behaviour, labels and accessible names are preserved so the existing suites keep passing.

### 2. Disabled reasons come from the button's own conditions

The conditions are computed once as named booleans (`uploading`, `searchUnavailable`, `providerMissing`, `modelUnsupported`). The button is disabled by `busy || reasons.length > 0`, and the same booleans build the list, so the two can never disagree.

| Reason | Condition | Target |
|---|---|---|
| Upload still in progress | `hasOwnScript && ownMedia.uploading` | `details.own-media` |
| Intelligent search needs setup | `searchUnavailable` | `#stock-search-mode`, opening Advanced |
| Voice provider not configured | `!recordingInUse && voiceoverEnabled && !selected.configured && !localFallbackReady && !fake_mode` | link to `/setup` |
| ElevenLabs model not supported | `elevenlabsModelUnsupported && !recordingInUse` | provider/voice field |

`busy` is not a reason (it is a transient state; the button label already says "Creating your project…").

### 3. Summary parts jump to their field

`jumpTo(targetId)` finds the element, opens any enclosing `<details>` (Advanced or Your own media) and focuses the first focusable control (`requestAnimationFrame`, guarded). Summary labels use the option labels already on screen: ratio from `canvasRatio`, language from `options.languages`, voice label from the selected provider's voices (or "Your recording"/"None"), music title or "Random"/"None", subtitle state.

### 4. Draft storage is a small, guarded module

`web/lib/new-video-draft.ts` owns one key, `vm:generate-video-draft:v1`, a `StoredDraft` type (primitives only), and `readDraft`, `writeDraft`, `clearDraft`, each in `try/catch`. It validates the version and the known enum values before returning a draft; unknown or wrong-typed values are ignored. It never touches uploads, script text or credentials.

- **When it loads:** an effect on mount, only when `initialJob` is absent (regeneration is a fresh "from" flow and must not be overwritten). A `hydrated` flag stops the save effect from writing defaults before the restore runs.
- **When it saves:** an effect over the relevant state, after hydration, when not in regeneration mode.
- **When it clears:** "Start over", and a successful create (the draft is no longer unsent).

### 5. Reordering is layout-only

Controls move between the three steps; their labels, ids and handlers do not change. `OwnMedia` moves to Extras and gets `key={resetToken}`, so Start over can clear its internal fields by remounting; abandoned uploads are left to retention, as the existing code already allows.

### 6. Errors move focus, then render next to the field

`submit` builds a `Record<string,string>` as it does today, but before returning it calls `focusFirstError(map)`. A map from server error keys to control ids covers `topic`, duration, bgm, voice/provider, effects and the advanced/subtitle fields. `focusFirstError` scrolls, opens an enclosing `<details>` and focuses the first control; the form element is the fallback. Server `422` errors use the same helper. The topic counter and limit are unchanged.

### 7. Mobile layout and sticky submit bar

In `globals.css` the `max-width: 1000px` rule stops hiding `.creative-aside`; the grid is already one column, so the aside now follows the form. A `max-width: 760px` rule makes `.form-body` and footer full width and makes `.form-footer` `position: sticky; bottom: 0` with `var(--surface)` background, a top border and `z-index`, so Create, the recap and the reason list stay reachable. New CSS uses tokens only. The full-width `creation-grid` child rule and `min-width: 0` are kept so the poster and tables cannot push the page wide.

### 8. Accessibility contract

- Hints and errors get ids; controls reference them with `aria-describedby` (topic, language, duration, canvas, voice, music, subtitles, advanced).
- The disabled-reason list is `role="status"`; field errors keep `role="alert"`; the progress group is labelled but not a live region.
- Summary and reason entries are real buttons with accessible names such as "Change duration: 20 s".
- New styles use `--line`, `--surface`, `--accent`, `--focus`, `--muted` and status tokens, and the global `:focus-visible` outline is reused.

## Risks / Trade-offs

- [Existing tests query exact text or roles] → Labels, ids and accessible names are preserved; the new live regions are omitted while empty so `getByRole("status")` stays unique.
- [Draft restore can surprise a returning creator] → It only restores topic and options (never uploads), and Start over is always visible.
- [Sticky footer can cover the last field on small screens] → It is only sticky below 760 px and the form body keeps bottom padding; the 375 px no-overflow check is in tests and human review.
- [Moving controls changes muscle memory] → The same controls remain on one page; only their grouping changes.

## Migration Plan

- No backend, database or contract change.
- Rollback: revert the web files; the stored draft key can be ignored or removed.

## Open Questions

- None. The human-review task decides the final look in both themes at 1440 px and 375 px.
