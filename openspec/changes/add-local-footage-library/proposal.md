# Proposal

## Why

The creator has downloaded around 100 HD and Full HD stock videos into `assets/free-stock-video/`, each recorded with its title, topic and licence in a JSON file. The pipeline ignores this folder: it only searches internet providers (Pexels → Pixabay → photo providers → Wikimedia Commons / Internet Archive). It also needs API keys or network access for the best results. The creator wants every video job to search this local library too, so the footage already collected is used and fewer scenes depend on online search.

## What Changes

- Add a **local footage library** provider to the FastAPI pipeline. It scans the whole configured folder tree (default `assets/`, excluding `temp`, `uploads`, `bgm`, `fonts` and dot-folders) and reads the metadata JSON files found there. The two record shapes already there are both supported:
  - a top-level list of download records (`filename`, `title`, `category`, `license`, …);
  - a plan object with `videos[]` (`file`, `title`, `category`/`group`, `query`, `status`) and folder-level `license`/`license_url`.
- Every video file is usable when it meets the minimum resolution and its record, if any, is not pending or failed (user decision, 2026-12-05). Files with no record or no recognised licence are matched by file name. They are marked "Licence unknown — check before publishing" in sources and credits; known-licence files win ties.
- Search the library with the same scene keyword queries as the online providers. A clip is matched on the words in its title, category, search query and file name.
- **Order (combined search):** for each video query the local library is searched **before** the online video providers. A local clip is chosen only if it reaches a minimum match score; otherwise online search continues exactly as today. In intelligent mode, matching local clips are ranked among themselves first; online video providers are queried only when the library has no match or every local candidate is unusable.
- Fill clips and subtle-effect cutaways also try the library before online providers.
- Sourced local clips are copied (never moved or modified) into the run workspace. They keep the original provider, item id, page URL, author and licence in `sources.json` and credits. The library file name is recorded for traceability.
- New settings `LOCAL_FOOTAGE_DIR` (default `assets`; empty disables the library) and `LOCAL_FOOTAGE_MIN_MATCH` (default `0.5`), added to `.env.example`.
  - The folder must be inside the project's `assets/` directory.
  - A library change (folder, minimum match, set of eligible files) is part of the B-roll fingerprint, so resumed jobs do not reuse footage sourced from a different library.
- A run with no API keys and no other fallback can still succeed when the library covers every scene.

## Capabilities

### New Capabilities
- `local-footage-library`: discover licensed footage in a local folder from its metadata files, match it to scene keywords, and use it as the first video source for scenes, fill clips and cutaways, with provenance and licence carried into sources and credits.

### Modified Capabilities
- None. `openspec/specs/` holds no archived capability yet. The in-progress `open-media-search` change keeps its own requirements; this change only adds a provider in front of the online ones.

## Impact

- **Folders:** `fast_api/` only. This change has no work in `web/`; it does not touch `rust_api/` or `laravel_rust_api/`.
- **Code:**
  - new `fast_api/pipeline/local_library.py`;
  - provider ordering in `pipeline/broll.py` (`source_scene`, `download_visual`, `source_broll` provider check);
  - `pipeline/stock_search.py` (`intelligent_candidates`, `broll_settings` fingerprint);
  - `pipeline/scene_fill.py` and `pipeline/effects.py` candidate search;
  - settings in `pipeline/config.py`, plus `.env.example`, tests and `fast_api/README.md`.
- **HTTP contract:** no route, request or response change. Job source records may show a new optional `library_file` field inside existing source metadata.
- **Dependencies:** none new. Uses the existing ffprobe wrapper for files whose metadata has no dimensions.
- **Coordination:** `add-open-media-search-providers` (another agent, tasks 2.x) edits the same provider lists in `broll.py`/`stock_search.py`. Implementation must merge on top of its current code and keep Commons/Archive after the configured providers.
- **Data:** the library folder is read only. Large video files stay out of git, as before.
