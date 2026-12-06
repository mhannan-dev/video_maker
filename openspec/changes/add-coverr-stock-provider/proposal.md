# Proposal

## Why

Some scenes can't be covered by the local library, Pexels or Pixabay. They fall back to photos, text cards or AI generation, which look worse than real footage. Background music comes only from tracks placed in `assets/bgm` by hand. Coverr has a REST API with a large library of high-quality stock videos (mostly 4K, always HD) and royalty-free music tracks. Its current licence (coverr.co/license, updated 2026-11-04) allows commercial use on every API tier, including content made inside an app. That covers a creator publishing YouTube videos made with this tool.

The user asked for a modular Python pipeline. It should search and download Coverr media by query, orientation and media type, and be integrated into the project.

**Licence note:** the text the user first pasted is older API wording, and it is non-commercial. It conflicts with the current licence page, which says "Every API tier is licensed for commercial use". This change follows the current licence and meets the Demo-tier condition: credit Coverr and the creator. The user confirms this reading in task 1.1.

**Images:** the Coverr API documents endpoints only for videos, collections, categories, video scenes and audios. It has **no image or photo endpoint**. Image search therefore stays with the existing photo providers (Pexels, Pixabay, Unsplash, Commons, Archive). The Coverr tool rejects the media type `image` with a clear message.

## What Changes

- **New module `fast_api/pipeline/coverr.py`.** A self-contained Coverr client:
  - search videos (`GET /videos`) and audio tracks (`GET /audios`) by query, orientation (videos) and genre/mood filters (audio);
  - free, non-AI and non-premium items only;
  - normalised result objects;
  - safe, size-bounded downloads;
  - a shared hourly request budget and HTTP 429 handling;
  - the API key sent only in the `x-api-key` header and never logged.
- **New command-line tool `python -m pipeline.coverr`** (run from `fast_api/`):
  - `search` lists results;
  - `download` saves up to 10 items per run;
  - `--type video|audio` (`image` is rejected), plus `--query`, `--orientation landscape|portrait|any`, `--limit` and `--dry-run`.
  - Videos go to `assets/free-stock-video/coverr/` together with a metadata JSON that the local footage library reads, including licence and credit.
  - Music goes to `assets/bgm/` with the same `<file>.json` sidecar that the existing music library uses, so the title and attribution reach the credits.
  - Each run is small and query-driven, because the licence forbids bulk-downloading the library.
- **Pipeline integration (videos).** When `COVERR_API_KEY` is set, Coverr becomes a scene video provider. The order is: local library → Pexels → Pixabay → **Coverr** → Wikimedia Commons / Internet Archive → the existing photo, card and AI fallbacks. Coverr also joins intelligent-mode pooling, fill clips and cutaways.
- **Pipeline integration (music).** Coverr tracks downloaded with the tool are ordinary `assets/bgm` tracks. The existing BGM picker and the credits use them with no extra code.
- **Credits:** "Video by <creator> on Coverr", or "Video on Coverr" when no creator is listed. Attribution is required, which covers the Demo tier.
- **Settings:**
  - `COVERR_API_KEY` is new (empty means off), documented in `.env.example`.
  - The B-roll fingerprint records whether Coverr is configured.
  - The setup status "Stock footage" check counts the key.

## Capabilities

### New Capabilities
- `coverr-stock-search`: a Coverr client and command-line tool that searches and downloads free Coverr videos and music by query, orientation and type, with safe auth, rate-limit and size handling, saves licence/credit metadata, and makes Coverr a scene video provider in the pipeline.

### Modified Capabilities
- None. `openspec/specs/` has no archived capabilities yet. The orders of the local library and the open-media providers belong to their own in-progress changes. This change inserts Coverr after Pixabay.

## Impact

- **Folders:** `fast_api/` only. No `web/` change: the setup status JSON shape is unchanged. Nothing in `rust_api/` or `laravel_rust_api/` changes.
- **Code:**
  - new `pipeline/coverr.py` (client, CLI, metadata writers);
  - `pipeline/broll.py`: provider wrapper, provider lists, optional `max_bytes` on `download`;
  - `pipeline/stock_search.py`, `pipeline/scene_fill.py`, `pipeline/effects.py`: provider lists and the cutaway allowlist;
  - `pipeline/config.py`: the key and secret redaction;
  - `pipeline/media_credits.py`;
  - `app/options.py`;
  - `.env.example`, tests and `fast_api/README.md`.
- **HTTP contract:** no route or schema change. Source records may now have `provider: "coverr"`.
- **External service:** `https://api.coverr.co` (`GET /videos`, `GET /audios`). It needs a Coverr API key from coverr.co/developers. The Demo tier allows 50 requests/hour, has no premium access, and requires attribution.
- **Dependencies:** none new.
- **Coordination:** `add-local-footage-library` (another agent; tasks 4.1–4.2 still open) and `add-open-media-search-providers` edit the same provider lists. Edit on top of their current code.
