# Design

## Context

See `proposal.md` for motivation. Today `pipeline/broll.py` builds a per-query provider tuple from `Settings.pexels_api_key` and `Settings.pixabay_api_key`, skips providers without a key, catches provider errors, and tests candidates until one downloads. `Workspace.clip(index)` is always `clips/scene_NN.mp4`, `done("broll")` requires one MP4 per scene, and `render.py` stream-loops each clip to the scene duration. `add-visual-fallbacks` is an unimplemented, separate change that will later add photo motion and text cards; this design must not block or duplicate it.

Unsplash exposes photos only. Its public search endpoint is `GET https://api.unsplash.com/search/photos?query=…&per_page=…&orientation=…&content_filter=high`, authenticated with the access key, and it returns a bounded result list plus a `links.download_location` endpoint that API consumers must call when a photo is used. `add-visual-fallbacks` places this existing MP4-converted Unsplash photo after Pexels/Pixabay photo tiers for a query. No HTTP route, database table or web contract is touched.

## Goals / Non-Goals

**Goals:**

- Add Unsplash as an optional, last-resort visual source after Pexels and Pixabay videos in standard and intelligent modes.
- Reuse the existing download, quality, ranking, workspace, render and completion rules with no change to the rendered output contract.
- Keep both credentials out of logs, provenance and HTTP URLs persisted by the pipeline.
- Fail softly: an Unsplash problem advances or reports the existing no-footage error, never a new hard requirement.

**Non-Goals:**

- Ken Burns motion, Pexels/Pixabay photo tiers, text cards, source `kind`, new UI labels, new API fields or database migrations.
- Requiring Unsplash, or changing existing Pexels/Pixabay precedence.
- Touching `rust_api/` or `laravel_rust_api/`.

## Decisions

### 1. Unsplash is a photo provider that becomes a seamless MP4 clip

The pipeline's unit of work is an MP4 per scene. Unsplash photos are downloaded, verified as `image/*`, and converted once to a silent 2-second MP4 at the job's resolution and frame rate with `-loop 1 -i photo -t 2 … -an -c:v libx264 -pix_fmt yuv420p`. Because the image is static, `render.py`'s existing `-stream_loop -1` loop is seamless and no render or duration code changes.

- **Alternative:** teach `render.py` to detect photo records and apply Ken Burns for the exact scene duration. Rejected here because it would fork the render contract and overlap `add-visual-fallbacks`; that change remains the home for photo motion.
- **Alternative:** download the photo as `clips/scene_NN.jpg` and relax `done("broll")`. Rejected because it touches workspace completion and render dispatch for no benefit in this change.

### 2. Choose the photo rendition by requested pixels, not by a fixed preset

Use the photo's `urls.raw` URL with `w` set to 1.5× the output's long edge (capped at 5120), `fit=max`, `fm=jpg` and `q=85`. This gives a sharp still for 720p–1440p and matches the 1.5× rule already planned by `add-visual-fallbacks`. `Clip.width`/`height` stay the photo's original dimensions for ranking and provenance.

- **Alternative:** use `urls.full` (about 1920 px). Rejected because 1440p output would always upscale.

### 3. Authenticate with a header, and trigger the download endpoint

Search uses `Authorization: Client-ID <access key>` so the key never appears in a URL, request log or provenance field. After a photo is selected, call its `links.download_location` with the same header and ignore the body, as required by the Unsplash API guidelines. Failures of that call are logged (redacted) but do not invalidate the photo.

`UNSPLASH_SECRET_KEY` is accepted, redacted and stored for future authenticated/OAuth use, but the public search/download endpoints do not need it. Only the access key enables the provider.

- **Alternative:** send `client_id` as a query parameter. Rejected because query strings are more likely to leak into logs and error messages.
- **Alternative:** require both keys. Rejected because Unsplash's public endpoints reject or ignore the secret; requiring it would block a valid access key.

### 4. Provider chain and intelligent mode

Standard mode extends the existing tuple to `(pexels video, pixabay video, unsplash photo)`; missing keys and provider errors are handled by the current loop unchanged. An Unsplash `Clip` uses `provider="unsplash"`, `video_id=<photo id>`, `page_url=links.html`, `author=user.name`, `keyword`, `description=alt_description or description`, `fps=0`, `duration=0`.

Intelligent mode pools video results across queries as today. Unsplash is searched only when that pool is empty, so a photo never outranks an available video. The existing ranking tolerates `fps=0`; the photo description is embedded like any other metadata.

- **Alternative:** add Unsplash to the intelligent pool unconditionally. Rejected because photos could then be chosen while usable video exists, contradicting "last resort".
- **Alternative:** re-run Unsplash when every pooled video fails download. Deferred; the job reports the existing no-footage error if the pool cannot deliver.

### 5. Settings, readiness and preflight

Add `unsplash_access_key` and `unsplash_secret_key` to `Settings`, both in `_SECRET_FIELDS`. The stock readiness item is ok when any of the three keys is set; its hint names all three. Preflight requires at least one and reports `PEXELS_API_KEY, PIXABAY_API_KEY or UNSPLASH_ACCESS_KEY is required`. `download()` gains an optional expected content-type prefix; existing callers are unchanged.

## Risks / Trade-offs

- **[Static photo clip looks frozen]** → Accepted for a last-resort source; `add-visual-fallbacks` owns Ken Burns motion.
- **[Unsplash rate limits or outages]** → Search is bounded to 10 results, errors are logged redacted and treated as "no result"; Pexels/Pixabay keep working and vice versa.
- **[Download URL/credentials leak into persisted data]** → `download_url` is already stripped from `sources.json`; auth is header-only; both keys are redacted and never logged.
- **[Unsplash attribution/download requirements]** → Record page URL, photographer and licence URL, and call `links.download_location` on use as their guidelines require.
- **[1440p sharpness]** → Request 1.5× pixels; a cap or unavailable original can still upscale, accepted for fallback.
- **[Overlap with `add-visual-fallbacks`]** → This change stays at provider + still-clip preparation; that change must layer motion/cards on top and replace the still-clip path, not create a second provider list.

## Migration Plan

No migration. Installations without Unsplash keys behave exactly as before. Adding the two keys enables the fallback on the next job; removing the access key disables it. No data or output filenames change.

## Open Questions

None blocking. The ordering of Unsplash relative to the future photo/card tiers belongs to `add-visual-fallbacks`; this change only guarantees it runs after the current video providers and before the existing no-footage failure.
