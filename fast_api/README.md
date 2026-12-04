# Pipeline CLI: voiceover and music modes

Run the CLI from the repository root so paths such as `assets/bgm/` resolve correctly.
Voiceover is enabled by default. When voiceover is disabled, subtitles are also disabled;
the pipeline skips speech synthesis and transcription and generates scene timings from the
requested duration.

## Language, voices and fonts

Bangla (`bn`) is the default language; pass `--language en` (or set `LANGUAGE=en`) for English.
`TTS_VOICE` is only the default for the language its locale belongs to, so a configured English
voice does not make a Bangla job fail: the job uses `bn-BD-NabanitaNeural` instead. An explicitly
requested voice in the wrong language still fails preflight before any synthesis.

Narrated Bangla videos need a font with Bengali glyphs. The repository ships Noto Sans Bengali
(regular and bold, SIL Open Font License, see `assets/fonts/OFL.txt`) under `assets/fonts/`;
override the family with `SUB_FONT` or, for Bangla only, `SUB_FONT_BN`. Burning those glyphs needs
FFmpeg built with `libass` and HarfBuzz, otherwise conjuncts render incorrectly.

## Music-only video

Choose a licensed music file already present under `assets/bgm/`:

```powershell
.\.venv\Scripts\python.exe fast_api\main.py "A quiet walk through a forest" `
  --duration 10 --no-voiceover --bgm assets/bgm/forest-music.wav
```

The music is rendered at the configured BGM volume without speech ducking. Source-clip audio
is not included.

## Silent video

```powershell
.\.venv\Scripts\python.exe fast_api\main.py "A quiet walk through a forest" `
  --duration 10 --no-voiceover --no-bgm
```

This produces a video-only MP4 without an audio stream. General FFmpeg and ffprobe support are
still required. The selected BGM file must exist when `--bgm` is used.

Subtitles depend on narration and transcription. `--no-voiceover` automatically turns subtitles
off, so it does not require a TTS key, a selected voice, Whisper, or FFmpeg's `libass` subtitle
filter. For narrated videos, use `--no-subtitles` to skip captions while keeping voiceover.

## Resume behavior

Pass the desired audio mode explicitly when resuming, especially when changing modes:

```powershell
.\.venv\Scripts\python.exe fast_api\main.py --resume assets/temp/<workspace> `
  --no-voiceover --no-bgm
```

New workspaces record timing mode, narration inputs, caption audio digest/settings and render
options. Changing voice/provider/model/rate/pitch/gap regenerates speech and invalidates captions
and video; changed caption inputs regenerate transcription and video. Unchanged verified stages
are reused. Legacy unverified speech/captions may regenerate once to establish provenance.
Pruned workspaces reuse matching output, or recreate intermediates when options require rebuilding.

## Stock media providers

B-roll uses Pexels and Pixabay videos, then Unsplash photos as a last resort. Set any of
`PEXELS_API_KEY`, `PIXABAY_API_KEY` or `UNSPLASH_ACCESS_KEY`; missing or failing providers are
skipped in that order. Unsplash needs only `UNSPLASH_ACCESS_KEY` for public search
(`UNSPLASH_SECRET_KEY` is stored and redacted but not sent). Each photo becomes a 2-second silent
MP4 matched to the output resolution and frame rate; its source record keeps the photographer,
public page and `https://unsplash.com/license` link, but not signed download URLs. Photo licensing
also requires the app to notify Unsplash when a photo is used, which the pipeline does.

## Intelligent stock video search

Choose **Intelligent search** in the studio, or pass `--stock-search-mode intelligent` to the CLI.
Standard search remains the default and needs no embedding dependencies. Intelligent mode uses the
existing DeepSeek key for scene-context queries, plus a local multilingual E5 embedding model.

From the repository root, install the optional dependency, then prepare the public model:

```powershell
.\.venv\Scripts\python.exe -m pip install -r fast_api/requirements-search.txt
Set-Location fast_api
..\.venv\Scripts\python.exe -m pipeline.stock_embeddings --prepare
```

Model files go under the data root's ignored `.tools/models/`; ordinary generation never downloads them.
`VIDEO_MAKER_ROOT` changes the data/model root. First setup downloads model weights and uses disk/CPU.
DeepSeek planning is a billed API call during real intelligent generation; verification uses mocks.
The new optional `sentence-transformers` dependency supplies actual local multilingual text embeddings.

Ranking is `.45 semantic + .20 metadata quality + .15 keywords + .10 aspect fit + .10 metadata continuity`.
All scores are 0..1. Semantic matching uses provider descriptions/tags/public page slugs, not inferred
visual content from the search query. Missing descriptions receive zero semantic/keyword scores.
Quality uses resolution/FPS; continuity uses aspect/FPS similarity. They do not measure blur, colour,
aesthetics or scene action. The sources panel explains this basis and each component's weight.

Pexels/Pixabay results share one pool, with at most three queries and 30 candidates by default.
If that pool has no unused video and `UNSPLASH_ACCESS_KEY` is set, Unsplash photos are searched
instead, so photos never outrank an available video. Only unused candidates meeting the minimum
short side (360 px default) qualify. Invalid downloads/video
advance to the next ranked result without repeated planning/search. A workspace-local SQLite index caches
vectors and performs exact cosine retrieval over these candidates; it is not a global provider media index.
Search plans/vectors are intermediates and are pruned with old completed workspaces; source explanations remain.

POST `/api/jobs` accepts `stock_search_mode` (`standard` or `intelligent`, omitted/null uses installation
default). Missing intelligent setup is a field 422. Saved options snapshot the mode, planning model, query
limit, candidate limit and minimum resolution; workers explicitly reuse them, with legacy jobs standard.
GET `/api/options` adds readiness/weights and the default mode. GET `/api/jobs/{id}/sources` adds optional
`ranking` (total/components/weights/reason/basis), merged from the owned workspace without schema changes.
No keys or signed download URLs are included. Changed search settings invalidate stale B-roll/video.

See `.env.example` for `STOCK_SEARCH_*`, `STOCK_MAX_*` and `STOCK_MIN_SHORT_SIDE` configuration.

Generation integrity: new MP4 filenames contain the complete job identifier, so matching titles
cannot overwrite another job. Existing saved video filenames remain downloadable when unique;
ambiguous legacy filenames return 404 because the original ownership cannot be recovered safely.
Retention skips database-managed workspaces from standalone CLI cleanup. API cleanup checks the
database's succeeded state and coordinates deletion with worker/cancel/resume transitions.
Random music is fixed at submission (including required credits); an empty library saves no music.
CLI `--subtitles` / `--no-subtitles` and `--random-bgm` explicitly override installation defaults;
`--bgm <file>` also enables music even when the installation default disables it.

## API mode fields

`POST /api/jobs` accepts the optional `voiceover_enabled` boolean. If omitted or `null`, the
installation's `VOICEOVER_ENABLED` default is used; the saved job always contains the resolved
boolean. Disabling voiceover also saves `subtitles_enabled: false`, while the BGM choice remains
independent. `GET /api/options` exposes the installation value as `defaults.voiceover_enabled`.

`GET /api/status` reports general FFmpeg readiness separately from the optional subtitle filter.
Conditional dependencies include `required_for` metadata (for example `["voiceover"]` or
`["subtitles"]`) so clients can decide whether to surface a warning for the current selections.


## Automatic video effects

The studio's **Video effects** control initially selects **Subtle**. It adds gentle
zoom/pan, short fades through black, animated key phrases and related cutaways when
available. Select **Off** to retain plain framing and hard cuts. The job page shows
the saved mode; Behind the footage includes separate cutaway source/licence links.

CLI example (from `fast_api/`):

```powershell
python main.py "Why ocean waves form" --language en --effects subtle --duration 20
```

`EFFECTS_MODE=off` is the backward-compatible CLI/API installation default. Use
`--effects off` or API `effects_mode: "off"` explicitly for plain renders. Saved
legacy jobs always pass off. New API jobs accept off/subtle/null; omitted/null uses
the install default. `GET /api/options` adds `effects_presets` and `defaults.effects_mode`.

Subtle motion is deterministic and crops at most six percent; it does not detect
subjects. Scene fades preserve the timeline, with narration and subtitles untouched.
Key text comes from a bounded phrase in the script, or the first six narration words
for older scripts; Bangla uses the bundled Bengali font and libass. Top-aligned
captions move key text to a lower safe zone. Subtle requires libass even with captions
off. Effects increase rendering time.

Related cutaways use existing Pexels/Pixabay credentials and one supporting-detail
query per configured video provider for scenes 1, 3, 5 and 7, at most four per video.
The renderer uses them only on scenes at least four seconds long. An unavailable or
failed secondary clip is logged and the main shot is retained. Off makes no extra
cutaway queries. Download URLs and credentials are excluded from public credits.
Changing effects or losing recorded cutaway files invalidates stale resume artifacts.
