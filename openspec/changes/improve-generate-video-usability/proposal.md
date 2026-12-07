# Proposal

## Why

The Generate Video form shows roughly twenty controls in one long column. A first-time creator meets topic, presets, canvas, length, language, voice, provider, music, subtitles, advanced settings and own media in an order that does not say which decisions matter first or how they relate.

Two specific gaps cause dead ends:

- "Create video" is disabled for four different reasons (an upload still running, intelligent search not set up, an unsupported ElevenLabs model, or an unconfigured voice provider), but the button never says which one applies. The creator is left clicking a dead button.
- Nothing is remembered. A reload loses the idea and every choice, and there is no way to clear an experiment except to undo each control by hand.

This change makes the same form easier to read and recover from, without removing a single feature and without changing the job request.

## What Changes

- **Three visible steps.** Idea (topic or own script, preset, language), Look and sound (canvas, length, effects, voice, music, subtitles) and Extras (your own media, advanced settings) sit on one page with a small progress indicator. Earlier answers stay visible; no wizard.
- **Reasons next to Create.** When the button is disabled, a short list explains each reason using the exact conditions the button already uses. Each entry scrolls to the field that fixes it, or opens Setup.
- **A one-line recap.** "20 s · 9:16 · Bangla · Voice: Nabanita · Music: Random · Subtitles off" above the button; each part jumps to its field.
- **Less noise.** Subtitle detail stays hidden until Subtitles is on. Advanced settings stays collapsed with a one-line note about values that differ from the defaults.
- **A short hint per field**, in plain words, including that empty own-media slots are generated automatically.
- **Field errors and focus.** Errors stay next to the field, and submitting moves focus to the first error. The existing topic limit (40 characters per second of duration, at most 5000) keeps its live counter.
- **A local draft.** Topic and chosen options are saved in `localStorage` and restored after a reload, wrapped in `try/catch`, never including uploads or secrets. A "Start over" button clears the form and the draft.
- **Accessibility and mobile.** Visible labels, `aria-describedby` hints and errors, `role="alert"`/`role="status"` regions, theme-token colours that meet WCAG AA in both themes, the aside below the form and a submit bar sticky to the bottom, with no horizontal scroll at 375 px.

Not included: any new HTTP route, any change to the `POST /api/jobs` body, uploads or secrets in storage, or a multi-page wizard.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `web-ui`: the Generate Video form's layout, guidance, disabled-reason disclosure, summary, defaults, error focus, draft persistence, accessibility and mobile behaviour.

## Impact

- **Folders:** `web/` only. No `fast_api/` change, so no HTTP contract change. `rust_api/` and `laravel_rust_api/` stay untouched (Phase 1).
- **web:**
  - `components/studio.tsx` (split the form into smaller components and add the new behaviour);
  - new `lib/new-video-draft.ts` (the `localStorage` draft, guarded);
  - `app/controls.css` and `app/globals.css` (step layout, progress, summary, disabled reasons, mobile aside and sticky footer);
  - tests in `tests/studio.test.tsx` and `tests/setup.ts`; no new dependency.
- **Business rules:** limits and required combinations stay in `fast_api/`; the frontend only mirrors them for hints and the already-existing button conditions.
- **Storage:** one key in `localStorage`, primitives only, every call in `try/catch`.
