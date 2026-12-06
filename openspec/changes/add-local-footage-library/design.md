# Design

## Context

Footage is sourced in `fast_api/pipeline/broll.py`:

- **Standard mode:** `source_scene` walks keyword tiers. Each tier runs a list of `(credential, search_fn)` providers from `_scene_providers`; each search returns `Visual` objects. `_source_standard_scene` downloads the first usable one with `download_visual`.
- **Intelligent mode:** `stock_search.intelligent_candidates` searches and ranks local matches first. Online video providers are queried only when there is no local match or every local candidate fails validation.
- **Fill clips and cutaways:** `scene_fill._searched_candidates` and `effects.source_cutaways` call Pexels/Pixabay search directly and download with `broll.download`.
- **Records and credits:** source records are `asdict(Visual)` minus the download URL. `media_credits.credits_text` builds credits from `provider`, `author`, `page_url` and the licence fields.
- **Fingerprint:** `stock_search.broll_settings` is the single settings fingerprint for B-roll and render staleness.

The in-progress `add-open-media-search-providers` change has already added Commons/Archive to these lists. It also set `has_stock_provider = True` in preflight and `source_broll`, so a no-key run is already allowed. This change keeps that behaviour and adds the library in front of the online providers.

The library folder holds two metadata shapes today, both written by the download helpers:
- `pexels-downloads-*.json` / `mixkit-downloads-*.json`: a list of records with `filename`, `provider`, `source_url`, `license`, `width`, `height`.
- `05-12-2026.json` / `pexels-business-videos.json`: an object with folder-level `license` and `videos[]` items carrying `file`, `status` and `id`.

`mixkit-video-links.json` has neither shape's file field, so it yields no entries.

## Goals / Non-Goals

**Goals:**
- Library search behaves like one more provider. All existing tiers, fallbacks, dedupe (`used`/`unusable`), ranking and credits apply to it unchanged.
- No network access and no API key are needed to use the library.
- Library files are never changed.

**Non-Goals:**
- No web UI or HTTP route for browsing or managing the library. Settings come from `.env` only.
- No content analysis of the videos (frames, embeddings of pixels). Matching uses metadata text only.
- No automatic downloading or metadata writing for files dropped into the folder by hand.
- No library search for photos. Its entries are videos only.

## Decisions

### 1. New module `pipeline/local_library.py` with a provider-shaped search
- **Interface:** `search_local(query, key, settings) -> list[Visual]` has the same signature as the other search functions, so every call site can list it as `(None, search_local)`.
- **Supporting functions:**
  - `load_library(settings)` builds the entry list.
  - `library_fingerprint(settings)` returns `{enabled, dir, min_match, entries: sha256 of sorted (file, size, mtime_ns)}`.
- **Visuals returned:**
  - `provider`, `video_id`, `page_url`, `author` and the licence fields come from the record.
  - `download_url` holds the absolute library path. It is never written to records, because `source_broll` already pops it.
  - A new optional `Visual.library_file` field is added.
- *Alternative considered:* a separate `provider="local"`. Rejected, because credits and dedupe would lose the real source. A Pexels item downloaded by hand and the same item from the Pexels API share `(pexels, id)`, so `used` prevents duplicates across both.

### 2. Record parsing and eligibility
**Scope change (user decision, 2026-12-05):** the library is the whole `assets/` tree, default `LOCAL_FOOTAGE_DIR=assets`, scanned recursively.
- **Excluded folders:** `temp`, `uploads`, `bgm`, `fonts` (relative to the project `assets/`) and dot-folders. Symlinked directories are not followed (`os.walk(followlinks=False)`).
- **Metadata:** JSON files are read in every scanned folder. A record's file name resolves in the JSON file's own folder.
- **Entry key:** the file's POSIX path relative to the library root, e.g. `free-stock-video/x.mp4`. `library_file` stores this relative path.
- **Files with no record, or with no or an unrecognised licence:** these are eligible (user decision). They use `provider="local"`, `video_id` = the relative path, `license_id="unknown"`, `license_name` = the recorded name or "Unknown licence", and `attribution="check"`. `media_credits` prints "Licence unknown — check before publishing" plus the file name.
- **Ordering among equal scores:** known-licence entries come first, then by relative path.
- **Cost:** the tree is walked once per run and memoised per `(dir, min_short_side)` inside the process, because search is called per scene and per tier.

Details carried over from the first draft:
- **Fields:**
  - File field: `filename` or `file`.
  - Item id: `id`, then the trailing number in the source URL, then the file stem.
  - Provider: record `provider`, then the source URL host (`pexels.com` → `pexels`, `mixkit.co` → `mixkit`), then `"local"`.
  - Page URL: `source_url` or `url`.
  - Licence: record `license`/`license_url`, else the parent object's.
  - Status: missing or `downloaded`.
- **Path safety:** names with a path separator, an absolute path or a symlink are skipped. The resolved path must stay inside the folder.
- **Dimensions:** taken from the record. If missing, they are probed with `media.probe` and cached in `assets/temp/local-footage-index.json`, keyed by `(file, size, mtime_ns)`, so each run does not re-probe ~100 files.
- **Logging:** video files with no eligible record are logged once per run, as a count plus up to 10 names.
- *Superseded:* the first draft skipped unlicensed files and scanned only `assets/free-stock-video`. The user chose to use every video under `assets/` and flag unknown licences in credits instead. The open-media allowlist still governs online Commons/Archive results; it does not apply to files the creator placed locally.

### 3. Matching score
- **Tokens:** lower-cased words of length ≥ 2 from title, category/group, query and the file stem, without the id and the `1080p`/`720p`/`pexels`/`mixkit` noise words.
- **Score:** `|query ∩ entry| / |query|`, with simple plural folding (`ships` → `ship`).
- **Ordering:** entries scoring ≥ `LOCAL_FOOTAGE_MIN_MATCH` are returned best first, ties broken by file name, at most 10 per query (the same per-provider bound as the online providers).
- **Description:** the joined title, category and query text, so intelligent ranking gets semantic text.
- *Alternative considered:* the existing embedding index in standard mode. Rejected, because standard mode must not need the embedding model.

### 4. Ordering at each call site
- **`broll._scene_providers`:** for `kind == "video"`, `(None, search_local)` comes first. Photo tiers are unchanged. The credential guard in `source_scene` that skips keyless providers gets `search_local` added to its allow set.
- **`stock_search.intelligent_candidates`:** local results are collected and ranked by themselves, within `stock_max_candidates`. Online video searches are skipped while local candidates remain usable. If every local candidate fails validation, their identities are excluded for the current job before standard search falls through to online providers.
- **`scene_fill._searched_candidates` and `effects.source_cutaways`:** library matches are yielded before the Pexels/Pixabay loop. The cutaway loop's `if not key: continue` stays for online providers only.

### 5. Copying into the workspace
- `download_visual`, and the `download(...)` calls in fill/cutaway, copy the file with `shutil.copyfile` to the same target path when `clip.library_file` is set. They do this through a small `fetch_visual(clip, target)` helper.
- The existing probe validation runs afterwards. On failure the clip goes into `unusable` like a failed download.
- Copying (not hard-linking or symlinking) guarantees workspace cleanup can never touch the library.

### 6. Settings and fingerprint
- **New settings in `config.py`:**
  - `local_footage_dir: str = "assets"` (was `assets/free-stock-video` in the first draft; task 1.2 changes the default)
  - `local_footage_min_match: float = 0.5`
- **Validation:**
  - The resolved dir is inside `PROJECT_ROOT/assets`, checked with `resolve()` and then `is_relative_to`.
  - The minimum match is in the range 0.1–1.0.
- **Fingerprint:** `broll_settings` gains `"local_library": library_fingerprint(settings)`. The intelligent search `ranking_version` advances to 2 because candidate priority has changed. The render fingerprint shares B-roll settings only for its existing render fields; local-library changes invalidate footage sourcing, not the rendered-media contract directly.
- `.env.example` documents both keys.

## Risks / Trade-offs

- [The same few library clips appear in many different videos] → Within one video the `used` set prevents repeats. Across videos it is accepted for now. Setting `LOCAL_FOOTAGE_DIR=` turns the library off.
- [Loose matches pick an off-topic clip because local results come first] → The minimum match score is 0.5 by default and configurable. Intelligent mode ranks local and online clips together.
- [Adding files invalidates resumed jobs' footage] → This is intended for correctness. Resume only re-sources B-roll; voice and script are unaffected.
- [Clashes with `add-open-media-search-providers` tasks 2.x editing the same lists] → Edit on top of the current files, keep their Commons/Archive order after configured providers, and run their provider tests as part of verification.
- [Unknown-licence files end up in a published video] → Credits flag every such scene, and the run log counts them. Known-licence files win ties.
- [Scanning all of `assets/` picks up pipeline output] → `temp`, `uploads`, `bgm`, `fonts` and dot-folders are excluded, and symlinks are not followed.
- [Large copies (≤ ~20 MB each) cost disk in `assets/temp`] → Existing temp retention cleanup already covers run workspaces.

## Migration Plan

- No data migration. The library is on by default, pointing at the existing folder. Rollback is setting `LOCAL_FOOTAGE_DIR=` or reverting the code.
- Existing jobs resumed after deploy re-source B-roll once, because the fingerprint gains a key.
