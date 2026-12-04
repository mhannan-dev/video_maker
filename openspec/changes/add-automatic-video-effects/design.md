# Design

## Context
The production renderer fits each scene, concatenates with stream copy, then mixes
audio and captions. B-roll has one clip per scene, source JSON plus fixed DB rows,
and input fingerprints. Caption options and five canvases are in-flight changes.

## Goals / Non-Goals
Implement all four requested effects in fast_api/ and web/, preserving timing,
saved choices and caption work. Object segmentation, speed ramps, PiP, additional
effect presets, external providers and manual editing are outside this change.

## Decisions
- `effects_mode` is off|subtle, `EFFECTS_MODE=off`, CLI `--effects`. Studio defaults
  subtle independently of the backward-compatible API default. Store a concrete
  value in job options; legacy workers explicitly pass off. No migration.
- Extend script prompts only in subtle mode with optional `key_text` (1..60
  characters, narration language) and `cutaway_keyword` (1..60, English related
  detail). Validate optional fields; retained scripts use the scene's narration
  and visual keyword as deterministic fallbacks.
- A new effects helper builds deterministic per-scene motion, ≤6% crop, fps-aware
  FFmpeg zoompan with one output per input frame, and ≤0.18s fades through black.
  Fade does not overlap scene durations, keeping concat stream copy and speech sync.
- ASS key-text files use the existing caption font, copied before scene renders.
  Use fade and short vertical entrance animation, upper safe zone (lower safe zone
  when captions are top-aligned), short readable lines and literal sanitized text.
- After main sourcing, attempt secondary videos on scenes 1,3,5,7, bounded by four
  cutaways and expected scene duration ≥4s. Use the related keyword once per
  configured Pexels/Pixabay provider, at most five candidates each; exclude all
  selected IDs. Download/probe candidates, then record `cutaway` nested in the
  primary sources entry. Missing/unusable footage is an explicitly logged optional
  omission. The render uses cutaways only when measured scene duration ≥4s.
- Cutaway visual appears around scene midpoint for ≤1.6 seconds. Overlay a fitted
  secondary stream in that interval; narration is untouched. Both streams share
  dimensions/fps. Ignore stale secondary files without matching source records.
- Keep the main provider's provenance plus bounded public nested cutaway fields in
  owned sources responses, using the existing matching scene/provider/ID merge.
  Strip download URLs, arbitrary fields, file paths and query-bearing links.
- Add effects mode only for subtle B-roll fingerprints, preserving old standard
  off manifests; missing recorded cutaways invalidate B-roll. Effects enter the
  render fingerprint. No cleanup or shared library mutations.

## HTTP contract
`POST /api/jobs`: optional `effects_mode: "off"|"subtle"|null`; omitted/null uses
installation default off. Invalid values return existing 422 body-field errors;
valid requests retain existing 201 Job envelope with concrete options.effects_mode.
`GET /api/options`: additive effects_presets [{value,label}] and defaults.effects_mode.
Job list/detail identify concrete effects, with off for legacy records.
`GET /api/jobs/{id}/sources`: existing status/auth/ownership behavior; optional
cutaway {provider,video_id,page_url,author,keyword,license_url}. No new routes.
Web calls continue through lib/api.ts and /api. Source credits mark Cutaway.

## Risks / Trade-offs
Motion and overlays increase encoding cost. Extra sourcing is bounded and optional;
cross-provider text matching is a relevance proxy. Fades through black preserve
timing with stream-copy concat and intentionally differ from overlapping crossfades.
Text must be shaped by libass; effects preflight requires it even without captions.

## Migration Plan
Additive deploy. Existing jobs retain off. Users can select off for plain renders.
Verify mocked sourcing/contracts, full suites, real FFmpeg at several fps/canvases,
Bangla text frames and an offline browser flow. Do not archive or commit.
