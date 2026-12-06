# Tasks

## 1. Licence confirmation and settings

- [x] 1.1 Human decision: the user confirms that the current Coverr licence (commercial use allowed on every API tier; Demo requires attribution) applies to their use, rather than the older non-commercial wording they pasted. Verify by recording the user's answer and date in this task. — Confirmed by the user ("হ্যাঁ") on 2026-12-06.
- [x] 1.2 Add `coverr_api_key` to `pipeline/config.py` (env `COVERR_API_KEY`, default empty) and to `_SECRET_FIELDS`, and add an empty `COVERR_API_KEY=` to `.env.example`. Verify the `tests/test_config.py` cases for loading the key and redacting it.

## 2. Coverr client module

- [x] 2.1 Create `pipeline/coverr.py` with `CoverrClient._get`: `x-api-key` header only, a thread-safe hourly budget (45), 429/`Retry-After` blocking, and URL-free `CoverrError` messages. Verify with mocked tests in `tests/test_coverr.py`: the header is sent and no `api_key` appears in any URL; a 429 blocks later calls; the 46th call is refused; the window reset re-enables calls; logs and errors contain no key or `token=`.
- [x] 2.2 Add `search_videos` with filters, orientation and client-side checks (premium, AI, sponsored, empty URL, orientation, minimum short side), returning `CoverrVideo` items. Verify mocked tests for request params (portrait, landscape, any), each rejection and a malformed body.
- [x] 2.3 Add `search_audios` (with `is_premium:false` and an optional genre filter; `masterDownload`, else `previewDownload`), returning `CoverrTrack` items. Verify mocked tests for mapping, a premium track dropped, an empty URL dropped and a malformed body.
- [x] 2.4 Add an optional `max_bytes` to `broll.download` (checked against `Content-Length` and while streaming). Verify tests: an oversized download fails with no partial file, and other providers' calls are unchanged.

## 3. Command-line tool and saved metadata

- [x] 3.1 Add `save_video`, which downloads to `assets/free-stock-video/coverr/` with an ffprobe check and adds a record to `coverr-videos.json` (atomic, deduplicated by id, local-library shape, no URL), and `save_track`, which downloads to `assets/bgm` with the music-library sidecar. Verify tests with fake downloads: the record and sidecar contents, the path stays in its folder, a failed probe removes the file, no URL is stored, and `local_library.load_library` picks up the saved video with Coverr licence fields.
- [x] 3.2 Add the `python -m pipeline.coverr` `search`/`download` commands (`--type video|audio|image`, `--query`, `--orientation`, `--genre`, `--limit` ≤ 10, `--dry-run`, missing-key message, `image` rejected without a request, already-saved items skipped). Verify CLI tests for each option and error path.

## 4. Pipeline integration

- [x] 4.1 Add `broll.search_coverr` (mapping to `Visual` with Coverr licence fields), insert it after Pixabay in `stock_providers`/`_scene_providers`, and make `download_visual` pass `max_bytes` for Coverr. Verify `tests/test_broll.py`: Coverr is not called when Pexels succeeds, is used when earlier providers miss, and leaves no URL in the record; existing provider-order tests still pass.
- [x] 4.2 Add Coverr to `intelligent_candidates`, `scene_fill._searched_candidates`, `effects.source_cutaways` and `public_cutaway`, and add `providers.coverr` to the fingerprint. Verify the stock_search, scene_fill, effects and fingerprint tests with a Coverr candidate.
- [x] 4.3 Add the Coverr credits branch for videos and check that music sidecar attribution reaches the credits, and count the key in the `app/options.py` stock-footage status and hint. Verify the credits tests and the API status test.
- [x] 4.4 Document Coverr in `fast_api/README.md`: the key, the tool usage with examples, the provider order, free-only filtering, attribution, the rate limit and "no images". Verify the documented commands match `--help`.

## 5. Verification

- [x] 5.1 Run the full FastAPI pytest suite and `openspec validate add-coverr-stock-provider --strict`, and record the counts. - 1173 passed, 27 deselected, 6 warnings in 90s; OpenSpec change is valid. Live key check remains unticked.
- [ ] 5.2 Human/live check with the real key: run `python -m pipeline.coverr search --type video --query "office"` and download one video and one track; confirm the files play, check for watermarks, and confirm the creator field names. Record the result here.
