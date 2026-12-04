# Proposal

## Why

B-roll sourcing stops at Pexels and Pixabay videos. When those keys are missing or rejected, or both providers return nothing for a scene, the job can still fail with "No footage for scene N" even though the operator has Unsplash credentials and Unsplash has far more photos than either provider has videos. Unsplash is therefore the last-resort visual source before a job fails.

## What Changes

- Add `UNSPLASH_ACCESS_KEY` and `UNSPLASH_SECRET_KEY` settings (both redacted as secrets). `UNSPLASH_ACCESS_KEY` enables the provider; the public search endpoint needs only that key, and the secret is kept for future authenticated use.
- Extend the per-query provider chain from **Pexels video → Pixabay video** to **Pexels video → Pixabay video → Unsplash photo**. A provider with no key is skipped, and a provider error or empty result advances to the next provider exactly as today.
- Search `GET https://api.unsplash.com/search/photos` with the scene keyword, format orientation and safe content filtering. Use the top eligible photo, preferring one not already used by an earlier scene.
- Store the chosen photo in the scene workspace and turn it into a seamless, silent scene clip at the job's resolution and frame rate, so the existing render, duration and completion rules keep working unchanged. The clip is a still image (no Ken Burns motion); photo motion and text cards remain owned by the separate `add-visual-fallbacks` change.
- Record Unsplash provenance in `sources.json` (`provider: "unsplash"`, photo id, page URL, photographer, keyword, licence URL) without persisting the download URL. In intelligent mode, Unsplash is searched only when no video candidate is available, preserving its last-resort role.
- Update stock-footage readiness, preflight messages, `.env.example` and the pipeline README.

**Out of scope:** Pexels/Pixabay photo tiers, Ken Burns motion, text cards, new HTTP routes, database schema changes, and any change to `rust_api/` or `laravel_rust_api/`.

## Capabilities

### New Capabilities

- `unsplash-photo-fallback`: last-resort stock photo sourcing with Unsplash when no Pexels or Pixabay video is available, including credentials, search, still-clip preparation, provenance and failure behaviour.

### Modified Capabilities

- None. No capability under `openspec/specs/` exists yet.

## Impact

- **Folders:** `fast_api/` (pipeline config, b-roll sourcing, preflight, readiness, README, tests) and root `.env.example`. `web/` needs no change because the studio already renders any provider string. No frozen backend is touched.
- **Code:** `fast_api/pipeline/config.py`, `broll.py`, `stock_search.py`, `cli.py`, `app/options.py`, `media.py` if a shared photo-to-clip helper is used.
- **Config:** two new optional credentials; existing installations without them keep today's behaviour.
- **Dependencies:** none new; `requests` and FFmpeg are already required.
- **Contract:** no HTTP route, response field or database column changes.
