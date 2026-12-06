# Proposal

## Why

The new-video form shows about fifteen controls at once (resolution, frame rate, stock search mode, unmatched visuals, voice provider, caption details). A new creator has to understand all of them before making a first video. The common cases, like a vertical short with captions or a landscape explainer, need the same handful of settings every time.

The script is also a black box. The studio writes it during the job, so a wrong fact or an awkward line is only found after footage, voice and render are done. Fixing it means making the whole video again.

## What Changes

- **Presets.** A "Start from a preset" row on the new-video form: YouTube Short / Reel, Explainer, Square post and Calm documentary. One click sets canvas, length, effects and caption style; subtitles stay off by default (creator decision, 2026-12-06). Every value stays editable, and nothing changes in the job request shape.
- **Advanced settings fold.** Resolution, frame rate, stock video search and unmatched scene visuals move into a folded "Advanced settings" section. It opens by itself when it holds a problem the creator must see (for example intelligent search that needs setup, or a server error for one of those fields).
- **Review script first.** A new, optional "Review script first" button under the topic. It drafts the script with the same generator a job uses and shows each scene's narration and visual keyword for editing. Scenes can be removed. "Create video" then sends the reviewed script as a creator script (the existing `script` field), so the narration is spoken word for word. Editing the topic or discarding the draft returns to the normal topic flow.
- **New route** `POST /api/scripts/draft`. It returns `{title, scenes:[{narration, visual_keyword}]}` without creating a job. A missing DeepSeek key or a provider failure is a `409` with a friendly message. Fake mode returns a deterministic offline draft.

Not included: saving the last-used settings in the browser, and custom user presets.

## Capabilities

### New Capabilities
- `studio-presets`: presets and the folded advanced settings on the new-video form.
- `script-review`: drafting a script for review and submitting the reviewed script.

### Modified Capabilities
- None. A reviewed script uses the existing creator-script job path (`custom-media`) unchanged.

## Impact

- **Folders:** `fast_api/` and `web/` only (Phase 1).
- **fast_api:**
  - `pipeline/script_gen.py`: `compose_script` is split out of `generate_script`, with no change in behaviour.
  - `app/schemas.py`: `DraftScript`.
  - `app/main.py`: the new route.
  - tests in `tests/api/test_scripts_api.py`.
- **web:**
  - `components/studio.tsx`;
  - new `components/script-review.tsx` and `lib/presets.ts`;
  - `app/controls.css`;
  - tests in `tests/studio.test.tsx` and `e2e/studio.spec.ts`.
- **HTTP contract:** one new route, described in design.md. No existing route or field changes.
- **Cost:** each draft is one DeepSeek call, the same as the script step of a job. A job made from a reviewed script skips script generation.
