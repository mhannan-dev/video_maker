# Proposal

## Why

- **No single timeline.** The render is assembled from several files: `durations.json`, `sources.json`, the clips folder, the fill plan, cutaway choices, music selection and caption settings. There is no single file that says "scene 3 shows this clip from 0:12 to 0:18, framed like this, with this effect". That makes three things hard:
  - clip review and swapping (`add-clip-review`)
  - reproducing a render
  - any future manual editing
- **Repeated footage across providers and videos.** Duplicate prevention only compares provider + video ID inside one job. The same footage uploaded to both Pexels and Pixabay gets two IDs and can appear twice in one video. A channel that makes many videos on similar topics also keeps getting the same popular clips.
- **Licence terms aren't recorded.** Source records hold only a licence URL. What each licence allows (commercial use, attribution, provider API terms) is not stored, and the terms that applied when a clip was used are not recorded. There is also no ready credit text to paste into a video description.

## What Changes

### Timeline manifest

The render step first writes `timeline.json` in the run workspace. It then renders only from that file.

The manifest lists:
- the canvas: size, frame rate, format
- each scene: start, duration, its video segments with in/out points, speed, framing, fill and hold, the cutaway and the key text
- the voiceover, the music with its volume and ducking, and the captions

Each scene's media appears as a typed layer: `video` now; `photo` and `card` when `add-visual-fallbacks` lands.

Reuse and edits:
- A manifest whose recorded inputs still match is reused as is. This lets a future clip review edit the manifest and re-render.
- If the inputs change (new footage, narration, settings), the manifest is rebuilt and the log says that manual edits were discarded.

### Near-duplicate detection

- Every downloaded clip gets a visual signature from a few sampled frames (perceptual hashes).
- Within a job: a candidate that looks the same as an already chosen clip is rejected, even with a different provider or ID, and the next candidate is tried.
- Across jobs: the API keeps each workspace's (tenant's) used clips and their signatures. A new job avoids clips that workspace used in the last `DEDUPE_HISTORY_DAYS` days (default 30, `0` disables).
- If only already-used footage remains, the least recently used clip is allowed, and this is logged and recorded.

### Licence registry and credits

- A versioned registry, kept in code, describes each media source: Pexels, Pixabay, Unsplash, user-provided library clips and imported music. For each it states:
  - licence name and URL
  - whether commercial use is allowed
  - whether attribution is required or only requested
  - any provider API obligations
- Every source record stores the registry entry ID and version it was selected under.
- A source with no registry entry, or one that disallows commercial use, is never selected.
- After rendering, a plain-text credits file is written next to the video. It lists footage credits, music attribution and a short notice of what still needs a human check:
  - recognisable people
  - logos and trademarks
  - Content ID claims
- New read-only route `GET /api/jobs/{job_id}/credits`. The job page gets a "Copy credits" button.

Folders touched: `fast_api/` and `web/` only.

### Out of scope

- A timeline editor UI; editing timelines over HTTP; exposing the manifest over HTTP.
- Automatic detection of people, logos or watermarks.
- Content ID or reverse-image lookups.
- Legal verification of licences beyond the provider's published terms.
- Deduplicating music.

## Capabilities

### New Capabilities
- `timeline-manifest`: the per-run timeline file, its contents, how it is reused or rebuilt, and that the render follows it.
- `media-deduplication`: visual signatures, rejecting near-duplicates within a job, and the per-workspace usage history across jobs.
- `media-licensing`: the licence registry, the licence details recorded per source, source eligibility, and the credits file and route.

### Modified Capabilities
<!-- None: openspec/specs/ has no archived capabilities yet. -->

## Impact

**Pipeline (`fast_api/pipeline/`)**
- New modules:
  - `timeline.py`: build, validate and reuse checks
  - `dedupe.py`: frame sampling, hashes, comparison
  - `licences.py`: the registry
- `render.py`, `effects.py`: render scenes, audio and captions from the manifest.
- `broll.py`, `stock_search.py`, `effects.py` (cutaways): signature checks, history, registry eligibility, licence fields on records.
- `cli.py`: optional `--history <file>` input written by the API runner.

**API (`fast_api/app/`)**
- `runner.py`: writes a workspace history file before launch; stores signatures after success.
- `db.py` + Alembic migration `0005_media_usage_and_licences` (down-revision `0004_add_ai_source_metadata`, after visual fallbacks' `0003_add_source_kind`): new `media_usage` table; licence columns on `job_sources`.
- `main.py`: `GET /api/jobs/{job_id}/credits`; licence fields in `/sources`.

**Web (`web/`)**
- `lib/types.ts`, `lib/api.ts`, `components/studio.tsx`: licence name in the sources table; Copy credits button.

**Dependencies, settings and cost**
- Dependencies: none new. Frames are sampled with FFmpeg as raw grayscale, and hashes are computed in Python.
- Settings: `DEDUPE_HISTORY_DAYS`.
- Cost: about one short FFmpeg call per candidate clip that is downloaded. No extra provider API calls, except for retrying the next candidate after a rejected duplicate.

**Depends on and relates to**
- Builds on `add-render-quality-checks`: the manifest records the fill plan and framing. Apply that change first.
- `add-clip-review` will edit the manifest instead of separate files.
- `add-visual-fallbacks` adds `photo` and `card` layers.
- `add-unsplash-photo-fallback`'s provider gets a registry entry.
