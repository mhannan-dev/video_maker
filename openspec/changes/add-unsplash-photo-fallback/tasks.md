# Tasks

## 1. Settings and readiness

- [x] 1.1 Add `unsplash_access_key` and `unsplash_secret_key` to `Settings` in `fast_api/pipeline/config.py`, register both in `_SECRET_FIELDS`, and add `UNSPLASH_ACCESS_KEY`/`UNSPLASH_SECRET_KEY` to `.env.example`. Verify `tests/test_config.py`: defaults are blank, `.env`/environment overrides load, `redact()` masks both, and `test_env_example_matches_all_settings_fields` still passes.
- [x] 1.2 Update `preflight` in `pipeline/cli.py` and the stock-footage item in `app/options.py` so any of Pexels, Pixabay or the Unsplash access key satisfies readiness and the error names all three. Verify `tests/test_cli.py` for only-Unsplash and no-key cases, `tests/api/test_api.py`/options readiness for the only-Unsplash case, and `tests/test_broll.py::test_no_keys` still passes.

## 2. Unsplash search and photo clips

- [x] 2.1 Implement `search_unsplash` in `pipeline/broll.py`: `GET https://api.unsplash.com/search/photos` with header `Authorization: Client-ID <access key>`, `query`, `per_page=10`, `orientation` from `video_format`, `content_filter=high`; map `results` to `Clip` (`provider="unsplash"`, photo id, `links.html`, `user.name`, keyword, raw rendition at 1.5× long edge, original width/height, `alt_description`/`description`, fps/duration 0) and rank with the existing helpers. After selection, call `links.download_location` with the same header; ignore its body and never persist it. Verify new `tests/test_broll.py` fixture cases for the request method/params/header, landscape and portrait orientation, malformed-result skipping, the 1.5× rendition, and ranking.
- [x] 2.2 Extend `download()` with an optional expected content-type prefix and add a photo-to-clip helper that writes a 2-second silent H.264 MP4 at `settings.resolution` and `settings.frame_rate` using `ffmpeg`'s image loop. Verify `tests/test_broll.py`: a non-image response is rejected, the MP4 command carries the expected scale/crop/fps arguments, and an existing video-download test is unchanged.

## 3. Sourcing integration

- [x] 3.1 Extend the standard per-query provider chain in `source_scene` to Pexels video → Pixabay video → Unsplash photo, keeping the existing missing-key/error/empty-result skip. Verify `tests/test_broll.py`: Pixabay empty and Pixabay error both fall through to Unsplash, a Pixabay video prevents the Unsplash search, and a missing Unsplash key is skipped.
- [x] 3.2 Route Unsplash candidates through photo download + conversion in `_source_standard_scene`, record `provider: "unsplash"` with `license_url: "https://unsplash.com/license"`, strip `download_url`, and mark non-image/conversion failures unusable so the next candidate is tried. Verify `tests/test_broll.py` asserts a complete `sources.json` record, no download URL or credentials, the Unsplash licence URL, and fallback after an invalid photo download.
- [x] 3.3 Make intelligent mode search Unsplash only when the video candidate pool is empty, and use the same photo download/conversion path in `source_broll`. Verify `tests/test_stock_search.py`: video candidates suppress the Unsplash search, and an empty video pool adds and ranks an Unsplash photo.

## 4. Documentation and integration

- [x] 4.1 Document the three-provider order, the two Unsplash settings, the photo-to-still-clip behaviour, attribution and the access-key/secret-key distinction in `fast_api/README.md`. Verify by reading the diff and running `pytest tests/test_config.py::test_env_example_matches_all_settings_fields`.
- [x] 4.2 Confirm no `web/` change is needed because `Source.provider` is already a string and the studio renders provenance generically. Verify by inspecting `web/lib/types.ts` and `web/components/studio.tsx`; no source or test edit is expected.
- [x] 4.3 Run `pytest` from `fast_api/`, then `openspec validate --all --strict`, and `git diff --check`; report results. Leave the human-review task unticked unless a real Unsplash run is performed.
- [ ] 4.4 Human review: (blocked: needs a real `UNSPLASH_ACCESS_KEY` and a live generation run) with a real `UNSPLASH_ACCESS_KEY`, generate a topic whose keyword has no Pexels/Pixabay video and confirm a still Unsplash clip renders, attribution appears in "Behind the footage", and the job no longer fails with "No footage for scene N".

## Workflow follow-up

- Archive only after every task, including human review, is verified and the user asks.
- Do not commit unless the user asks. Frozen backends remain untouched.
