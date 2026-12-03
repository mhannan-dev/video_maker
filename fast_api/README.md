# Pipeline CLI: voiceover and music modes

Run the CLI from the repository root so paths such as `assets/bgm/` resolve correctly.
Voiceover is enabled by default. When voiceover is disabled, subtitles are also disabled;
the pipeline skips speech synthesis and transcription and generates scene timings from the
requested duration.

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
Only unused candidates meeting the minimum short side (360 px default) qualify. Invalid downloads/video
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
