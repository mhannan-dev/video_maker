# Proposal

## Why

When stock search finds no video for a scene's keyword, the pipeline falls back to the first word of the keyword and then to a generic `FALLBACK_KEYWORD` (`nature`). Often that puts an unrelated clip on screen: narration about spotting chemically ripened mangoes over random forest footage. If even that fails, the whole job fails with "No footage for scene N". Pexels and Pixabay have far more photos than videos, and a clear on-screen text card is better than an unrelated clip, yet neither is used today.

## What Changes

- **Photo fallback with motion.** When no unused stock *video* matches a scene's keyword, the pipeline searches stock *photos* for the same keyword (Pexels, then Pixabay, with the same API keys). It renders the photo with a slow zoom or pan (a Ken Burns effect) for exactly the scene's duration.
- **Text-card fallback.** When neither a video nor a photo is found, the scene becomes a generated **text card**: the opening words of that scene's narration, centred on a plain background, with a short fade-in. It is drawn with the same text engine as captions, so Bangla is shaped correctly. Cards need no network call and always succeed, so a missing keyword no longer fails the job.
- **New search order per scene** (each step tries Pexels, then Pixabay):
  1. video for the full keyword
  2. photo for the full keyword
  3. video for the keyword's first word
  4. photo for the keyword's first word
  5. text card
- **The generic `FALLBACK_KEYWORD` is no longer used by default.** It is tried, before failing, only when text cards are turned off. Existing `.env` files that set `FALLBACK_KEYWORD=nature` therefore get a text card instead of an unrelated clip, with no edit needed.
- **No repeated footage.** A video or photo already used by another scene of the same job is skipped. If only used ones remain, the scene gets a text card instead of repeating a clip. (Today a used clip is reused.)
- **Install settings:**
  - `FALLBACK_PHOTOS` (default `true`) and `FALLBACK_CARDS` (default `true`). With both off, behaviour matches today: generic keyword, then failure.
  - `CARD_BACKGROUND` and `CARD_TEXT_COLOR` (hex colours, neutral defaults).
- **Provenance and UI.** Each scene's source record gets a `kind`: `video`, `photo` or `card`.
  - Photos keep their provider, author, page and licence links.
  - Cards are recorded as provider `generated`, with no external source.
  - The job page's "Behind the footage" table labels photo and text-card scenes. The log names each scene that used a fallback, and why.

Assumptions (recommended defaults; confirm before apply if wrong):

- AI image generation is **out of scope**. It needs a paid API key, carries licence and accuracy risks, and is a separate opt-in change if wanted later.
- Card text is the scene narration's first sentence, cut at a word boundary to at most 60 characters with "…". The script prompt is not changed to ask for separate on-screen text.
- Photo and card scenes are rendered at the job's format, resolution and frame rate, with motion added at render time. No intermediate video file is written during B-roll sourcing.
- A CC0/public-domain media source (the third step of the agreed footage order) is a separate change. This one only adds photos from the providers already configured, plus generated cards.
- Fallback settings are install-wide. There is no per-job form control in this change.

## Capabilities

### New Capabilities

- `visual-fallbacks`: what a scene shows when no stock video fits (the per-scene search order, photo motion, text cards, the no-repeat rule, their settings and their provenance).

### Modified Capabilities

- None under `openspec/specs/` (the directory is empty). This change replaces the fallback-keyword step of `broll-sourcing` from the in-flight `build-faceless-video-pipeline`. The new `visual-fallbacks` capability owns the replacement rules, and design.md explains how the two reconcile.

## Impact

- Folders: `fast_api/` and `web/` only. `rust_api/` and `laravel_rust_api/` are not touched (Phase 1).
- Pipeline:
  - `pipeline/broll.py`: photo search for both providers, the tiered search order, the no-repeat rule, card records
  - `pipeline/render.py`: input commands for photos (motion) and cards (libass text on a colour source)
  - `pipeline/workspace.py`: each scene's visual path depends on its kind; `done("broll")` checks the visual each record names
  - `pipeline/config.py`: the new settings
  - `pipeline/cli.py` preflight: libass is required when cards are on
- Backend:
  - an Alembic migration adding `job_sources.kind` (default `video`)
  - source import and serialisation carry `kind`
  - `GET /api/jobs/{id}/sources` returns `kind`
- Frontend:
  - `web/lib/types.ts` (`Source.kind`)
  - kind labels in the "Behind the footage" table in `web/components/studio.tsx`
- Docs: README and `.env.example`.
- External calls: at most two extra photo searches per scene, and only when no video fits. Cards make no calls.
- Dependencies: none new. Photos are decoded by FFmpeg.
- Coordination:
  - `add-clip-review`: its candidates and swaps must handle `photo` and `card` scenes. A swap to a video sets `kind` back to `video`.
  - `add-data-graphics`: graphic scenes still skip B-roll; card text rendering and the graphics text burn should share one libass helper, whichever lands second.
  - `add-bilingual-language-support`: cards use the language's subtitle font, so Bangla cards need its bundled Bengali font.
  - `add-frame-rate-option`: photo and card clips use `settings.frame_rate`.
