# Design

## Context

See proposal.md (Why). Current state:

- **Search** (`pipeline/broll.py::source_scene`):
  - For each query in `[keyword, first word, FALLBACK_KEYWORD]`, it searches Pexels videos, then Pixabay videos, and returns the first clip not yet used by another scene.
  - Failing that, it returns a used clip; failing that, it raises.
  - `source_broll` downloads each scene to `clips/scene_NN.mp4` and writes `sources.json`.
- **Steps run in the order** script → broll → voiceover → subtitles → render. Scene durations are only known after the voiceover, so anything that needs a duration (motion, card length) must be produced at render time.
- **Render** (`pipeline/render.py`):
  - Pass 1 turns each `clips/scene_NN.mp4` into a fixed-size, fixed-rate segment (`normalise_command`, which loops the input and trims it to the duration).
  - Pass 2 concatenates the segments with `-c copy`. Pass 3 mixes the audio and burns the captions with libass.
  - Fonts are copied to `render/fonts` before pass 3.
- **Done check:** `workspace.done("broll")` requires `sources.json` with one record per scene, and `clips/scene_NN.mp4` for every scene.
- **Database:** sources are mirrored into `job_sources`, whose columns are fixed: provider, video_id, page_url, author, keyword, file, license_url. Alembic (`app/migrations`, latest `0002_add_auth_tenancy`) owns that schema.

## Goals / Non-Goals

**Goals:**
- Every scene gets a relevant visual or an honest text card. A missing keyword never fails a job while cards are on.
- The render passes stay uniform. Every scene, whatever its kind, becomes a segment with the same codec, size and rate, so the `-c copy` concat is unchanged.
- No new Python dependency. FFmpeg handles photo decoding, motion and text.

**Non-Goals:**
- AI image generation, CC0/Wikimedia sources, and per-job fallback controls.
- Choosing between several photos interactively. That belongs to `add-clip-review`.
- Changing the script prompt to add on-screen text fields.

## Decisions

### 1. Tiered search inside `source_scene`

The tiers are built per scene:

```
tiers = [("video", kw), ("photo", kw), ("video", first), ("photo", first)]
if not cards: tiers += [("video", FALLBACK_KEYWORD), ("photo", FALLBACK_KEYWORD)]
```

- Photo tiers are dropped when `FALLBACK_PHOTOS=false`. A tier whose query duplicates an earlier one is skipped, so a single-word keyword is searched only once per kind.
- Video tiers try Pexels, then Pixabay. Photo tiers try Pexels, Pixabay, then the existing Unsplash provider; Unsplash remains converted to a short MP4 for compatibility with its download-notification contract. A provider with no key is skipped. A provider error is logged and skipped, as today.
- The first candidate not in `used` and not in `unusable` (a failed download) is returned.
- If nothing is found and cards are on, a `Visual(kind="card", …)` is returned. Otherwise the function raises `No footage for scene N; keywords tried: …`.
- **Why tiered, not "all videos first":** a photo of the exact subject is more relevant than a video of the keyword's first word. For example, "chemical ripened mango" → "chemical" gives lab footage.
- **Alternative considered:** keep reusing used clips. Rejected because the user found repeated or unrelated footage worse than a card. The used-clip fallback is removed.

`Clip` becomes `Visual`, with `kind` (`video|photo|card`) and the existing fields. For cards, `download_url` is empty.

### 2. Photo search

- **Pexels:** `GET https://api.pexels.com/v1/search?query=…&orientation=landscape|portrait&per_page=10`, sending the same `Authorization` header.
  - Each item gives `id`, `url`, `photographer`, `width`, `height` and `src.original`.
  - The download URL is `src.original` with `?auto=compress&cs=tinysrgb&w=<1.5 × output width>` (or `h=` for vertical). That asks the provider's image CDN for a rendition large enough for zoom headroom without downloading 6000-pixel originals.
- **Pixabay:** `GET https://pixabay.com/api/?key=…&q=…&image_type=photo&orientation=horizontal|vertical&safesearch=true&per_page=10`.
  - Each item gives `id`, `pageURL`, `user`, `imageWidth`, `imageHeight` and `largeImageURL`.
  - `largeImageURL` is at most 1280 px on the long edge without full-API approval, so Pixabay photos rank after Pexels and will be soft at 1080p and above. That is accepted for a fallback.
- **Ranking** reuses `_rank`: orientation match first, then adequate size.
- **Download:** the existing `download()`, written to `clips/scene_NN.jpg`. A response that isn't an image (checked by `Content-Type` starting with `image/`) is treated as unusable.
- **Licence URLs** are the same as for the provider's videos (both licences cover photos).

### 3. Workspace and done check

- `sources.json` records gain `kind`.
  - `file` is `clips/scene_NN.mp4` for video, `clips/scene_NN.jpg` for photo, and absent for card.
  - Card records carry `provider: "generated"`, `video_id: ""`, `page_url: ""`, `author: ""` and the scene keyword, with no `license_url`.
- `Workspace.visual(index)` reads the record and returns `(kind, path|None)`. A record without `kind` is a `video` at `clip(index)`.
- `done("broll")` requires one record per scene, and that the file each non-card record names exists. Old workspaces stay done, because their records have no kind, mean video, and their mp4 exists.

### 4. Render pass 1 by kind

All three kinds produce `render/scene_NN.mp4` with the same codec flags (`libx264 veryfast crf 20 yuv420p`, no audio), size W×H and `settings.frame_rate`. The concat and pass 3 are unchanged.

- **video:** the existing `normalise_command`.
- **photo:**
  ```
  -loop 1 -framerate R -i clips/scene_NN.jpg -t D -vf
  scale=1.5W:1.5H:force_original_aspect_ratio=increase,crop=1.5W:1.5H,
  zoompan=z=<expr>:x=<expr>:y=<expr>:d=1:s=WxH:fps=R,setsar=1
  ```
  - Scaling to 1.5× first gives zoompan sub-pixel headroom, which avoids the familiar zoompan jitter.
  - Four motions, chosen by `index % 4`: zoom in 1.00→1.12, zoom out 1.12→1.00, pan left→right, and pan right→left, all linear in `on/(R·D)`. Consecutive scenes therefore never share a motion.
  - **Alternative:** pre-render a fixed-length motion clip during B-roll. Rejected because the duration isn't known yet, and looping a motion clip makes a visible jump.
- **card:**
  ```
  -f lavfi -i color=c=<CARD_BACKGROUND>:s=WxH:r=R:d=D -vf subtitles=render/card_NN.ass:fontsdir=render/fonts
  ```
  - `card_NN.ass` sets `PlayResX=W` and `PlayResY=H`.
  - It has one style: font = the job's subtitle font (`SUB_FONT` today, or the per-language font once `add-bilingual-language-support` lands), size `round(H × 0.055)`, colour `CARD_TEXT_COLOR` as `&H00BBGGRR`, `Alignment=5` (centre), side margins 10% of W, and `WrapStyle=0`.
  - It has one dialogue event lasting the whole scene, with `{\fad(400,0)}`.
  - Text is cleaned first: ASS override characters `{`, `}` and `\` are removed, and newlines become spaces.
  - The text is centred, well above the bottom caption band. When `add-subtitle-options` lands and the caption position is `middle`, the card moves to the upper third (`Alignment=8` with a top margin of 20% of H).
  - **Text rule:** take the first sentence of the narration (split on `.`, `!`, `?` or `।`). If it is longer than 60 characters (grapheme count via `len()` on the NFC string, which is close enough for Bangla), cut it at the last space at or before 57 characters and append "…".
  - **Why libass, not `drawtext`:** libass already shapes Bangla correctly for captions; drawtext needs a HarfBuzz-enabled build and handles wrapping poorly.
- Fonts are copied to `render/fonts` **before** pass 1, moved up from just before pass 3, so card segments can use them.

### 5. Settings

In `pipeline/config.py`:
- `fallback_photos: bool = True` and `fallback_cards: bool = True`, both added to the boolean coercion set.
- `card_background: str = "#1F2433"` and `card_text_color: str = "#FFFFFF"`. They are validated as `^#[0-9A-Fa-f]{6}$`, and the error names the setting and the `#RRGGBB` form.
- `.env.example` gains all four, with comments. `FALLBACK_KEYWORD` stays, documented as "used only when FALLBACK_CARDS=false".
- Preflight changes from `settings.subtitles_enabled and not has_subtitles_filter()` to `(settings.subtitles_enabled or settings.fallback_cards) and not has_subtitles_filter()`. The message names libass and both reasons.

### 6. Database and HTTP contract

- **Migration `0003_add_source_kind`:** `op.add_column("job_sources", sa.Column("kind", sa.String(16), nullable=False, server_default="video"))`, removed on downgrade. `JobSourceRecord.kind` is added with the same default.
- `JobStore.replace_sources` stores `record.get("kind", "video")`, and `sources()` returns it.

`GET /api/jobs/{job_id}/sources`:
- Path, auth, workspace scoping and status codes are unchanged (`200`; `404` for an unknown or foreign job).
- Each item:
  ```
  {"scene_index": int,
   "kind": "video" | "photo" | "card",
   "provider": "pexels" | "pixabay" | "generated",
   "video_id": str,          // provider ID; "" for cards (field name kept for compatibility)
   "page_url": str,          // "" for cards
   "author": str,            // "" for cards
   "keyword": str,
   "file": str,              // optional; absent for cards
   "license_url": str}       // optional; absent for cards
  ```
- Records stored before the migration read back with `kind: "video"` (the server default).

No other route changes.

### 7. Web UI

- `Source` in `web/lib/types.ts` gains `kind: "video" | "photo" | "card"`, and `provider` widens to include `"generated"`.
- In "Behind the footage", photo rows show a "Photo" label beside the provider and keep their View/licence links. Card rows show "Text card · no footage found" and no links.
- No form changes.

### 8. Logging

On fallback, `source_broll` logs one INFO line per scene:
- `Scene 3: no video for "chemical ripened mango"; using pexels photo 12345`
- `Scene 5: no video or photo for "x", "y"; using a text card`

The lines follow the existing log format, so the job log on the web page shows them.

## Risks / Trade-offs

- **[Pixabay photos are at most 1280 px]** → they rank after Pexels. A soft photo is still better than an unrelated clip, and the log names the provider.
- **[zoompan cost at 1440p]** → upscaling to 1.5× (3840×2160 for 1440p) is CPU-heavy but limited to fallback scenes. An integration test records the render time, and the 1.5× factor can drop to 1.25× if the human review finds 1440p too slow.
- **[Card text can be read twice when captions are on]** → this is accepted. The card shows the opening words while the captions follow the speech, and in short-form video that repetition reads as emphasis. The two never overlap.
- **[A card may hide a temporary provider outage]** → provider errors are already logged per scene, and the card line names the keywords that found nothing, so an outage is visible in the log. A job made entirely of cards because both providers were down logs a WARNING summary line: "N of M scenes used text cards".
- **[Stock photo content]** → Pixabay requests use `safesearch=true`. Pexels has no adult content by policy.
- **[In-flight changes]**
  - `add-clip-review` must treat `photo` and `card` records in its review list. A swap writes a video and sets `kind: "video"`.
  - `add-data-graphics` should reuse this change's libass card helper for its text burn, or the reverse, whichever lands second.
  - Neither change is edited here; design notes are added to both during apply.

## Migration Plan

- Deploy the Alembic migration `0003_add_source_kind` with the code; it is additive, with a server default. The later timeline/licence change uses migration `0004` to avoid revision collisions.
- Existing workspaces and resumed jobs keep working: records without `kind` mean video.
- Rollback: downgrade drops the column. Workspaces that contain photo or card records would then have to re-run B-roll on resume, because the old `done("broll")` expects every `scene_NN.mp4`. The runner already re-runs a step that isn't done.
