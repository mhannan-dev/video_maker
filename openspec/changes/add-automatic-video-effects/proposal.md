# Proposal

## Why
Generated scenes currently have fixed framing and hard cuts. Creators want subtle
motion, fades, animated key phrases and related supporting shots applied during generation.

## What Changes
- Add an Off/Subtle effects setting across CLI, API and studio. New studio jobs
  default to Subtle; omitted API options and legacy jobs retain Off unless the
  installation explicitly enables effects.
- Apply small deterministic zoom/pan, brief fades through black, and animated key
  text in the narration language with a layout zone separate from captions.
- Obtain a bounded number of related second shots from existing stock providers,
  preserving licences and gracefully retaining the main shot when unavailable.
- Preserve narration duration, chosen frame rate, canvas, audio and subtitle options.
- Persist effects and footage fingerprints so resume cannot reuse stale output.

## Capabilities
### New Capabilities
- `automatic-video-effects`: Creator-selected subtle motion, fades, animated key
  text, related cutaways, provenance and deterministic resume.
### Modified Capabilities
None; the main specification inventory is empty.

## Impact
Phase 1 implementation touches `fast_api/` and `web/` only, plus non-secret
`.env.example` and OpenSpec planning artifacts. No migration, new provider,
dependency, paid acceptance call, frozen backend edit, commit or archive.
