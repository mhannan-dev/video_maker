# Proposal

## Why

Generated videos currently use a concise, evenly split explainer script and stock clips selected from short scene keywords, which can make the result feel formulaic. The pipeline should use broadly popular storytelling and editing conventions so each video feels natural and intentionally assembled.

## What Changes

- Guide script generation toward a compelling opening, a coherent narrative progression, conversational narration, and a satisfying takeaway.
- Make visual keywords and scene choices more specific to each narrative beat, preferring varied footage and purposeful pacing across YouTube, Facebook, and other common platforms.
- Keep the approach platform-agnostic and original; do not imitate a specific creator or claim that generated work was human-authored.
- Touch `fast_api/` only; no web UI, API contract, dependency, or frozen backend changes.

## Capabilities

### New Capabilities

- `video-storytelling`: Producing original, editorially intentional scripts and matching visual sequences using broadly popular multi-platform storytelling conventions.

### Modified Capabilities

None.

## Impact

Likely changes are in `fast_api/pipeline/script_gen.py`, footage selection and video assembly as needed, and their focused tests. The change should preserve current topic, language, duration, and output contracts.
