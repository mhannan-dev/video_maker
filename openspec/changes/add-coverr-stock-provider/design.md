# Design

## Context

Facts about the Coverr API come from api.coverr.co/docs (start, auth, videos, audios and video-scenes pages, read 2026-12-05/06):

- **Endpoints and auth:**
  - Documented sections: videos, collections, categories, **audios**, video scenes, MCP. There is **no images endpoint**.
  - Auth is the `x-api-key` header, `Authorization: Bearer`, or the `api_key` query parameter.
- **Videos (`GET /videos`):**
  - Parameters: `query`, `page`, `page_size`, `filter` (keys `is_premium`, `is_vertical`, `is_ai_generated`, `tags`, `scene`, `id`; comma-combined), `sort`, `urls=true`.
  - Each hit has `id`, `title`, `description`, `tags`/`search_keywords`, `is_vertical`, `duration`, `max_width`, `max_height` and `urls.{mp4, mp4_preview, mp4_download}`. The URLs are empty strings unless `urls=true`.
  - Downloading through `mp4_download` registers the download, and "no additional action is required". The `PATCH /videos/:id/stats/downloads` ping is only for apps that already hold the file, and it counts against the request limit.
- **Watermarks:**
  - Every file of a premium item is watermarked unless the key has premium access.
  - **Original renditions** of any video are also watermarked without premium access.
  - Demo keys have no premium access.
  - The filter `is_premium:false` returns free items only.
- **Audios (`GET /audios`):**
  - Parameters: `query`, `page`, `page_size`, `filter` (`genres`, `instruments`, `is_premium`), `sort`.
  - Each hit has `id`, `slug`, `title`, `name`, `genres`, `moods`, `instruments`, `videoThemes`, `duration`, `tempo`, `isPremium`, `createdBy`, `baseFilename` and `urls.{preview, previewDownload, masterDownload}`. The master is a WAV file.
- **Rate limit:** Demo keys allow 50 requests/hour.

Project hooks:
- Video provider functions `search_x(query, key, settings) -> list[Visual]` live in `pipeline/broll.py`. They are listed in `_scene_providers`/`stock_providers`, `stock_search.intelligent_candidates`, `scene_fill._searched_candidates` and `effects.source_cutaways`.
- `broll.download` streams a file atomically.
- The local footage library (`pipeline/local_library.py`) reads record-list JSON files anywhere under `assets/`.
- The music library keeps tracks in `assets/bgm` with a `<file>.json` sidecar, `{filename, title, artist, source, source_url, attribution_required, attribution}`. The runner copies `title` and `attribution` into the credits.

## Goals / Non-Goals

**Goals:**
- One reusable client module serves both the command-line tool and the pipeline.
- Licence conditions are met: free items only, attribution, no stored signed URLs, no bulk download, and no claiming the media as our own.

**Non-Goals:**
- No images: Coverr has no image API.
- No premium access, collections, categories, video-scenes or MCP use.
- No automatic music download during a job. Music is fetched with the tool and then used by the existing BGM picker. Auto-fetching per job would need a mood-from-script design and could be a follow-up.
- No web UI for the tool.

## Decisions

### 1. Module layout: `pipeline/coverr.py`
- **Data types:**
  - `CoverrVideo` (id, title, description, tags, width, height, duration, is_vertical, creator, download_url);
  - `CoverrTrack` (id, title, genres, moods, duration, creator, download_url, filename hint).

  The download URL is kept only in memory.
- **Client functions:**
  - `CoverrClient(key, session=None)` with `search_videos(query, orientation="any", limit=10, min_short_side=0)` and `search_audios(query, genre=None, limit=10)`;
  - `_get(path, params)` handles auth, budget, 429 and safe errors.
- **File writers:**
  - `save_video(item, folder, query)` downloads, checks with ffprobe, and appends a record to `coverr-videos.json`;
  - `save_track(item, bgm_dir)` downloads and writes the sidecar.
- **Entry point:** `main(argv)` provides the `search`/`download` sub-commands; `python -m pipeline.coverr` calls `main`.
- *Alternative considered:* putting everything in `broll.py`. Rejected, because the user asked for a modular pipeline and `broll.py` is already large and shared with other agents.

### 2. Auth, budget and safe errors
- **Auth:** the header only. The query-parameter method is rejected, because `requests` puts the full URL into `HTTPError` text.
- **Budget:** a module-level `_Budget` (lock, window start, count, blocked-until). The default is 45 per hour. A 429 blocks for `Retry-After` seconds, or until the hour ends.
- **Errors:** they become `CoverrError(f"Coverr {what} failed: HTTP {status}")` or `CoverrError(f"Coverr {what} failed: {ExceptionClass}")`, so the message never contains a URL. Search functions catch these, log them, and return `[]`.

### 3. Orientation and filters
- **Filter:** `is_premium:false,-is_ai_generated:true`, plus `,is_vertical:true` for portrait.
- **Client-side checks:** `is_premium`, `is_ai_generated`, any `sponsored`/`partner` flag, an empty URL, the requested orientation (landscape means `is_vertical` is false), and the minimum short side computed from `max_width`/`max_height`.
- **Watermark risk:** with a Demo key, `mp4_download` of a free video might still be an "original rendition", which would be watermarked. Free items are requested, and the live check in task 4.2 confirms it on one real download. If downloads turn out watermarked, Coverr stays disabled (key removed) until a Production key is used.

### 4. Downloads
- `broll.download(url, path, expected_type=None, max_bytes=None)` checks `Content-Length` before streaming and the running size while streaming. Over the limit, it raises `IOError("Download exceeds size limit")`.
- Coverr passes 500 MB for videos and 200 MB for audio.
- The tool's video saves then run `media.probe`. They require a video stream at least `--min-short-side` (default 720) on its shorter side, and delete the file if the check fails.
- Audio requires an audio stream.
- **No ping:** downloads use `mp4_download`, which counts as the download per the docs, so the extra `PATCH` (which costs budget) is not sent.

### 5. Saved metadata
- **Videos:**
  - Folder: `assets/free-stock-video/coverr/`.
  - File name: `coverr-<slug(title)>-<id>.mp4`.
  - Record list: `coverr-videos.json`, updated atomically and deduplicated by `id`, in exactly the local library's record shape, with `attribution: "Video on Coverr"` or `"Video by X on Coverr"`.
- **Music:**
  - Folder: `assets/bgm/`.
  - File name: `coverr-<slug>-<id>.<wav|mp3>`; the extension comes from the URL path or `Content-Type`.
  - Sidecar: `source: "coverr"`, `source_url: "https://coverr.co"`, `attribution_required: true`, `attribution: "Music by X on Coverr"` or `"Music on Coverr"`.
- **Path safety:** every output path is resolved and must stay inside its target folder.

### 6. Pipeline provider
- **Wrapper:** `broll.search_coverr(query, key, settings)` builds a `CoverrClient` and maps each `CoverrVideo` to a `Visual`:
  - `provider="coverr"`, `page_url=""`, `author=creator`;
  - licence fields `Coverr License`, `https://coverr.co/license`, `required`;
  - orientation taken from `settings.stock_orientation`, and the minimum short side from `settings.stock_min_short_side`.
- **Wiring:**
  - `stock_providers` gains Coverr after Pixabay, so video order is local → pexels → pixabay → coverr → commons → archive;
  - Coverr joins `intelligent_candidates`, `scene_fill`, `effects.source_cutaways` (first three keyed providers) and `public_cutaway`;
  - `broll_settings.providers.coverr` is added;
  - the `app/options.py` status check counts the key.
- **Download size:** `download_visual` passes `max_bytes` for Coverr.

### 7. Credits
- In `media_credits`, the Coverr branch writes `Scene N: Video by X on Coverr — coverr` (or `Video on Coverr`), `Source: https://coverr.co`, the licence line, and `Attribution required`.
- Library entries from `coverr-videos.json` are credited through the same branch, because their provider is `coverr`.

## Risks / Trade-offs

- [The licence reading is wrong or changes] → Coverr is opt-in, the user confirms the reading (task 1.1), and credits always attribute.
- [Watermarked originals on a Demo key] → Only free items are requested, the live check runs in task 4.2, and removing the key disables Coverr.
- [Demo limit shared across processes] → A 429 is a miss, and the next provider is used.
- [4K originals are large] → Size caps apply, the render scales down, and temp retention clears workspaces. Tool downloads are user-initiated and capped at 10 per run.
- [Concurrent edits by other agents] → Edit on top of their current code, and run their provider and local-library tests.

## Migration Plan

The change adds behaviour only, and nothing changes until `COVERR_API_KEY` is set. Rollback is removing the key or reverting the code. Files already downloaded remain ordinary library and BGM files.

## Open Questions

- The live creator field name (`createdBy` for audios, unknown for videos) is confirmed in task 4.2. Credits fall back to "on Coverr" without a name.
