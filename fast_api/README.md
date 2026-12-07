# Pipeline CLI: voiceover and music modes

## Edit & Regenerate

From any completed or stopped video job, choose **Edit & Regenerate** to open a new video form
preloaded with that job's topic, saved script, and supported render settings. Editing creates a
separate job through `POST /api/jobs`; the original job and its rendered files remain available.
Generated scripts reopen in Script Review, while creator-written scripts reopen in Your own media
with their narration and visual keywords intact. Active queued or running jobs cannot be used as
regeneration sources.

Voice recordings and scene clips are not copied into the new job. If the source job used either,
the form explains that those files need to be uploaded again. This keeps each job's private media
separate and avoids depending on expired upload records.

## YouTube Studio integration

Install the backend requirements from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r fast_api\requirements-web.txt
```

In Google Cloud Console, create a **Web application** OAuth client, enable **YouTube Data API v3**
and **YouTube Analytics API**, and configure the OAuth consent screen and test users. Add the exact
public web callback URL `http://localhost:3000/api/auth/youtube/callback` to the OAuth client's
authorized redirect URIs for local development. Use your public HTTPS web origin in production.
The application requests channel read, upload, Analytics read, and `youtube.force-ssl` scopes.
Google may require consent-screen verification before other accounts can use the integration.

Add these settings to the local `fast_api/.env` file; never commit that file or place credentials in
the browser. Keep the checked-in `.env.example` values blank:

```dotenv
YOUTUBE_CLIENT_ID=
YOUTUBE_CLIENT_SECRET=
YOUTUBE_REDIRECT_URI=http://localhost:3000/api/auth/youtube/callback
YOUTUBE_TOKEN_ENCRYPTION_KEY=
```

Generate a Fernet encryption key with:

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Copy the generated key into `YOUTUBE_TOKEN_ENCRYPTION_KEY` in your local environment. Back it up
securely: losing it makes stored channel credentials unreadable. `YOUTUBE_CLIENT_ID`,
`YOUTUBE_CLIENT_SECRET`, and `YOUTUBE_TOKEN_ENCRYPTION_KEY` are server-only values. Set the redirect
URI to match the URL registered with Google exactly. YouTube uploads are limited by the web proxy to
300 MB in this version; upload visibility defaults to private.

No new frontend npm dependency is needed. Start the FastAPI service and Next.js app normally; the
dashboard is available at `/youtube`. Without the YouTube settings, the rest of the Studio continues
to work, and the dashboard explains that channel setup is required.

## Operational logs

The FastAPI service and pipeline write UTF-8 daily logs to fast_api/logs/, separately as
api-YYYY-MM-DD.log and pipeline-YYYY-MM-DD.log. Console logging remains enabled. The defaults
are LOG_LEVEL=INFO and LOG_RETENTION_DAYS=14; supported levels are DEBUG, INFO, WARNING,
ERROR and CRITICAL, and retention accepts 1–3650 days. Expired files for the matching role are
removed at startup and daily rollover. If file logging is unavailable, work continues through the
console channel and a safe warning is recorded. Check that fast_api/logs/ is writable when daily
files do not appear. Configured provider and database secrets are redacted from both channels.

Run the CLI from the repository root so paths such as `assets/bgm/` resolve correctly.
Voiceover is enabled by default. When voiceover is disabled, subtitles are also disabled;
the pipeline skips speech synthesis and transcription and generates scene timings from the
requested duration.

## Language, voices and fonts

Bangla (`bn`) is the default language. Choose Bangla or English on the Generate Video form; API jobs
accept `language: "bn"` or `language: "en"`. Existing CLI and `.env` values `Bangla`, `Bengali`,
`বাংলা` and `English` remain accepted. A CLI run can select English with `--language en`, and an
installation can set `LANGUAGE=en` as its default. Each saved job keeps its chosen language when it
is resumed.

The form filters voices to the selected language. Edge voices are matched from their locale, and the
Bangla default is `bn-BD-NabanitaNeural`; English defaults to `en-US-AriaNeural`. `TTS_VOICE` only
sets the default for the language in its locale. An explicitly requested Edge voice in the wrong
language is rejected before synthesis.

When ElevenLabs is selected, the studio reads the account's voice list and `GET /v1/models`; this
metadata is cached for 24 hours by API-key hash. A model known not to support the selected language
is rejected before the job is queued. Set `ELEVENLABS_MODEL_ID_BN` to use a separate Bangla model;
otherwise Bangla uses `ELEVENLABS_MODEL_ID`. Select a model whose account model metadata includes
the target language. In particular, Eleven Multilingual v2 does not accept `language_code`; see the
[ElevenLabs model list](https://elevenlabs.io/docs/api-reference/models/list) and
[Create speech reference](https://elevenlabs.io/docs/api-reference/text-to-speech/convert) for the
current model fields and enforcement behavior. If provider metadata is missing, language support is
treated as unknown rather than unsupported.

For Bangla, numeric text is expanded for speech without changing the saved script. After
voiceover, Whisper checks the first 30 seconds for the expected language. It warns and continues if
Whisper is unavailable; set `VERIFY_TTS_LANGUAGE=false` to turn this check off.

## Local TTS fallbacks

The selected `TTS_PROVIDER` remains the primary voice engine. If it fails, `TTS_FALLBACK_PROVIDERS`
tries installed local engines in order (default: `coqui,piper`). Optional fallbacks do not block
video creation when they are not installed. Check `/api/options` or the studio voiceover hint for
their current readiness.

For Piper, install its optional runtime once from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r fast_api\requirements-tts-piper.txt
```

When Piper is the first compatible fallback for a Bengali job, it downloads the fixed
`bn_BD-google-medium` voice from Piper's official voice catalog on first use (about 77 MB), then
reuses the cache under `~/.cache/video_maker/piper`. Set `PIPER_DATA_DIR` to choose another cache
directory, or `PIPER_AUTO_DOWNLOAD=false` to require a manually downloaded voice. The download has
a 5-minute default timeout (`PIPER_DOWNLOAD_TIMEOUT_SECONDS`) and does not send narration text.
Piper's Python package is GPL-3.0-or-later, and each voice has its own model card/license; review
both before distributing an installation or generated material.

Coqui remains a separately installed option because it needs PyTorch and a compatible local model.
Install PyTorch for the machine first, then `fast_api/requirements-tts-coqui.txt`. Configure
`COQUI_TTS_MODEL_PATH`, `COQUI_TTS_CONFIG_PATH`, and `COQUI_TTS_LANGUAGE`; Coqui will only be tried
when the declared language matches the job. The standard XTTS-v2 model does not list Bengali, so a
Bengali Coqui fallback requires a separate compatible Bengali model. No Coqui model is downloaded
automatically.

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

## Caption style and SRT delivery

API-created videos default to no subtitles; turn them on in the studio's **Subtitles** section.
The form can choose an outline, boxed or word-highlight style; top, middle or bottom position;
small, medium or large size; white or yellow text; a highlight colour; and 1–8 words per cue.
**Burn into video** controls whether captions are rendered into the MP4. With burn-in off,
the video is clean and the SRT is still delivered.

The job page shows the saved caption settings. For a completed job with subtitles enabled,
use **Download SRT**, or request `GET /api/jobs/{id}/subtitles`. The file is named beside the
MP4 as `output/<video-name>.srt` and can be uploaded as closed captions. Requests for jobs
without an available SRT return `404`.

CLI example (from `fast_api/`):

```powershell
python main.py "A quiet walk through a forest" --duration 20 --subtitle-style highlight `
  --subtitle-position middle --subtitle-size large --subtitle-color yellow `
  --subtitle-highlight-color cyan --subtitle-words 3
```

The CLI and `.env` use `SUB_STYLE`, `SUB_POSITION`, optional `SUB_SIZE`, optional
`SUB_TEXT_COLOR`, `SUB_HIGHLIGHT_COLOR`, `SUB_MAX_WORDS` and `BURN_SUBTITLES`. Empty
`SUB_SIZE` and `SUB_TEXT_COLOR` keep the legacy `SUB_FONT_SIZE` and `SUB_COLOR` values.
Use `--no-burn-subtitles` for file-only delivery. Existing workspaces without `words.json`
keep their saved SRT; a requested highlight style or changed cue length falls back to outline
captions with a warning and does not run Whisper again.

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

## Your own script, voice and clips

Instead of a topic, give your own script. Its words are used exactly as written.

```powershell
.\.venv\Scripts\python.exe fast_api\main.py --script-file my-review.json `
  --voice-recording my-voice.m4a `
  --scene-clip 1=unboxing.mp4:sound --scene-clip 3=closeup.mov
```

- `--script-file`: a `.json` file `{"title": ..., "scenes": [{"narration": ..., "visual_keyword": ...}]}`
  (1–40 scenes, title up to 200 characters, narration up to 2000, keyword up to 60), or a text file
  of up to 8000 characters that is split into scenes without changing its words (DeepSeek groups the
  sentences when `DEEPSEEK_API_KEY` is set; otherwise sentences are grouped by length).
- `--voice-recording`: one recording of the whole script (`.mp3`, `.wav`, `.m4a`; up to 100 MB and
  15 minutes). It replaces text-to-speech and turns voiceover on. Whisper finds where each scene
  starts; a warning is logged when under half of the script's words are recognised.
- `--scene-clip N=PATH[:sound]`: your clip for scene N (`.mp4`, `.mov`, `.webm`; up to 300 MB and
  10 minutes). Repeat for more scenes. Add `:sound` to keep the clip's own sound, mixed under the
  narration at `CLIP_AUDIO_VOLUME` (default 0.35). Scenes without a clip use stock footage as usual;
  when every scene has a clip no stock key is needed.

These are the same checks as the studio's uploads. The files are copied into the new workspace, so
`--resume` reuses them; the flags cannot be combined with `--resume`.

## Local footage library

Video jobs scan the configured local library before searching online stock footage.
By default, `LOCAL_FOOTAGE_DIR=assets` scans the `assets/` tree recursively. Files in
`temp/`, `uploads/`, `bgm/`, `fonts/`, dot-folders, and symbolic links are ignored.
Set `LOCAL_FOOTAGE_DIR=` to disable local footage, or point it at a subfolder under
`assets/`; paths outside `assets/` are rejected.

The scanner reads JSON metadata next to each video. It supports either a list of
records with a `filename` field, or an object with `license` and a `videos` list
whose entries have a `file` field. A record may include title, category/group, query,
provider, id, page/source URL, author, licence, status, and dimensions. Only missing
or `downloaded` status entries are considered. Files with no record or an unknown
licence can still match by their file name; their credits say “Licence unknown — check
before publishing” and include the relative local file name. Clips below
`STOCK_MIN_SHORT_SIDE` are skipped; missing dimensions are probed and cached under
`assets/temp/local-footage-index.json`.

For each scene, the best unused local video match is tried first. If it misses
`LOCAL_FOOTAGE_MIN_MATCH` (default `0.5`, range `0.1`–`1.0`) or fails validation, the
pipeline continues to online providers and existing fallbacks. Local clips are also
offered first for fill clips and subtle cutaways. In intelligent mode, matching local
clips are ranked first; online video search starts only when there is no local match
or every local candidate fails validation. Selected media is copied into the job
workspace; the library files are never moved or modified. Changing the eligible
library contents invalidates the B-roll resume fingerprint.

## Stock media providers

B-roll searches Pexels, Pixabay then Coverr videos for the full keyword, matching
Pexels/Pixabay photos, then video/photo results for the keyword's first word. When no video or
photo matches, the default text-card fallback uses the narration's opening sentence instead of
repeating an unrelated clip. Unsplash remains a final photo source after Pexels/Pixabay photos for
each query. Set any of `PEXELS_API_KEY`, `PIXABAY_API_KEY`, `COVERR_API_KEY` or
`UNSPLASH_ACCESS_KEY`; missing or failing providers are skipped in that order. Coverr search is
opt-in, uses its free API, and applies a conservative 45-request hourly budget. Coverr's terms and
licence require the creator credit shown in Behind the footage, so review
https://coverr.co/license before enabling it.

Coverr's command-line tool and the pipeline share the same client. Set `COVERR_API_KEY` in `.env`, then
from `fast_api/`:

```powershell
..\.venv\Scripts\python.exe -m pipeline.coverr search --type video --query "office" --orientation landscape --limit 5
..\.venv\Scripts\python.exe -m pipeline.coverr download --type video --query "office" --dry-run
..\.venv\Scripts\python.exe -m pipeline.coverr download --type audio --query "corporate" --genre corporate
```

The tool returns at most 10 items per run, skips ids already saved under `assets/free-stock-video/coverr/`
or `assets/bgm/`, and writes creator/licence attribution metadata without download URLs. Video saves
require a usable stream at least `--min-short-side` (default 720) on its shorter side. It only accepts
free, non-AI, non-sponsored Coverr results; Coverr has no image endpoint, so `--type image` exits without a
request (use Pexels, Pixabay or Unsplash photos). All Coverr requests, including searches, share a
45-request hourly budget.

Unsplash needs only `UNSPLASH_ACCESS_KEY` for public search
(`UNSPLASH_SECRET_KEY` is stored and redacted but not sent). Each Unsplash photo becomes a short
silent MP4. Pexels/Pixabay photo fallbacks are retained as images and rendered with slow, alternating
Ken Burns motion at the scene's exact duration. Source records keep the photographer, public page
and licence link, but not signed download URLs. Photo licensing also requires the app to notify
Unsplash when a photo is used, which the pipeline does.

`FALLBACK_PHOTOS=true` and `FALLBACK_CARDS=true` enable the additional visual tiers. Text cards
use `CARD_BACKGROUND=#1F2433` and `CARD_TEXT_COLOR=#FFFFFF`; both colours must use `#RRGGBB`.
`FALLBACK_KEYWORD` is used only when `FALLBACK_CARDS=false`. Text cards require FFmpeg's libass
subtitle filter and the selected language font. Each source row reports video, photo or text card;
card rows have no external source or licence link.

AI scene generation is a separate opt-in fallback. Set `REPLICATE_API_TOKEN` on the server and
choose `image` or `video` in the studio's “Unmatched scene visuals” control. Stock video and photo
search still runs first; Replicate is called only when those tiers have no unused match. Defaults
are `black-forest-labs/flux-schnell` for images and `google/veo-3.1-fast` for silent video; override
them with `REPLICATE_IMAGE_MODEL` and `REPLICATE_VIDEO_MODEL`. `VISUAL_GENERATION_MODE=off` keeps
CLI jobs stock-only by default. Each job makes at most `AI_MAX_SCENES=3` generation attempts, and
failed attempts count too, because a failed prediction can still be billed (set 0 to disable
generation). A prediction that runs longer than `REPLICATE_TIMEOUT_SECONDS=900` is abandoned.
Replicate usage may incur provider charges. Outputs are copied into the local job workspace
immediately, and generation failures use the normal text-card fallback.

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

Pexels/Pixabay/Coverr results share one pool, with at most three queries and 30 candidates by
default. If that pool has no unused video and `UNSPLASH_ACCESS_KEY` is set, Unsplash photos are searched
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

Related cutaways use existing Pexels/Pixabay/Coverr credentials and one supporting-detail
query per configured video provider for scenes 1, 3, 5 and 7, at most four per video.
The renderer uses them only on scenes at least four seconds long. An unavailable or
failed secondary clip is logged and the main shot is retained. Off makes no extra
cutaway queries. Download URLs and credentials are excluded from public credits.
Changing effects or losing recorded cutaway files invalidates stale resume artifacts.

## Short footage, framing and quality checks

**No looping.** A stock clip shorter than its scene is never restarted mid-scene. The
render fills the scene in this order:

1. Slow the clip down, to no less than 0.75× speed.
2. Play a **fill clip**: one extra unused Pexels/Pixabay/Coverr clip for the same scene,
   downloaded during B-roll when the main clip looks short for the scene's estimated
   length (narration words ÷ speaking rate, or target duration ÷ scenes without
   narration). It is credited in Behind the footage as "Fill clip".
3. Hold the last frame for whatever time remains.

Scene lengths never change, so narration and subtitles stay in sync. Photo and text-card
scenes are still pictures and need no fill. The plan per scene is saved in
`render/fill_plan.json`.

**Framing (`FRAME_FIT`).** How footage whose shape differs from the canvas is framed:

| Value | Behaviour |
|---|---|
| `auto` (default) | Crop, unless cropping would discard more than 25% of the clip's width or height; then blur-fill. |
| `crop` | Always scale to fill and crop (the look before this option). |
| `blur` | Show the whole clip, centred on a blurred, darkened copy of itself. |

Set it per job with CLI `--frame-fit` or API `frame_fit`; jobs store their choice.
Changing it re-renders only the render step. `FRAME_FIT=crop` keeps existing renders
valid.

**Quality report.** After the final MP4 is written, the render step measures it with one
FFmpeg analysis pass and saves `qa.json` in the run workspace. Every finding is a
**warning**; quality checks never fail a job, and if the analysis itself fails the report
says `unavailable`.

| Check | Warns when |
|---|---|
| Length | The video differs from the narration (or scene total) by more than 0.25 s |
| Black picture | 0.5 s or more of black |
| Frozen picture | 3 s or more frozen, excluding planned holds, photos and text cards |
| Silence | 2 s or more of silence during narration |
| Loudness | Integrated loudness outside −18 to −10 LUFS |
| Audio peaks | True peak above −1 dBTP |
| Caption timing | A caption ends after the video or overlaps the next one |
| Short footage | A scene needed a last-frame hold |

The report is served by `GET /api/jobs/{job_id}/qa` (`404 "Quality report not available"`
for unfinished jobs and videos rendered before this feature) and shown in the studio's
**Quality checks** panel. Thresholds are starting values for the human viewing review.

## Timeline manifest, repeated footage, licences and credits

**Timeline manifest (`timeline.json`).** Before rendering, the render step writes
`timeline.json` in the run workspace: every scene's media file, in/out points, speed,
framing, held frame, cutaway and key text, plus the voiceover, clip-sound bed, music,
volume, ducking and captions. The final video is made from this file only.

- **Reuse or rebuild.** The manifest records a hash of the inputs it was built from
  (script, sources, durations, fill plan, captions, audio and the media files). On the
  next render it is reused when that hash matches, and rebuilt, with a log line, when it
  doesn't or a recorded file is gone.
- **Editing.** You can edit `timeline.json` by hand, for example to point a scene at another
  file under `clips/`, then resume. The render fingerprint includes the manifest's
  hash, so an edit re-renders only the render step and earlier steps are reused.
- **Caveat.** A change to any input (new footage, new voiceover, a script change) rebuilds
  the manifest and discards manual edits.
- **Legacy runs.** A run rendered before manifests existed renders once to build one.

**Repeated footage.** Every downloaded clip and photo gets a visual signature: three
frames, 64-bit dHash each. Two clips match when at least 2 of their 3 frames differ by
10 bits or fewer, with a ±1 frame shift allowed.

- **Within a job.** A clip that matches one already used is rejected and the next
  candidate is tried.
- **Across jobs.** API jobs also avoid footage used by other jobs of the same workspace in
  the last `DEDUPE_HISTORY_DAYS` days (default `30`; `0` turns it off). The runner writes
  `history.json` (the newest 2,000 uses) and passes `--history history.json`. A missing
  history file is ignored, and an invalid one logs a warning; the run continues either
  way. CLI runs without `--history` apply the within-job rules only.
- **Low-detail frames.** Fog, night and fade frames hash alike whatever they show, so
  they are skipped when comparing. A frame is low-detail when its grey levels span 12 or
  fewer, when at least 32 of its 64 neighbour pairs are near-equal (a dark frame with one
  street light), or when its hash has 4 or fewer set or unset bits. A clip with fewer than
  2 detailed frames is judged by provider and ID only. Signatures list these frames in an
  optional `"low"` field.
- **Last resort.** When every candidate is a repeat, the least recently used one is
  chosen and its source record is marked `"repeated": true`.
- **History is written on success only.** After a job succeeds, its main, fill and
  cutaway clips are stored as `media_usage` rows.

**Licence registry (`pipeline/licences.py`).** Each provider has one entry: name, URL,
commercial use, attribution (`required`/`requested`/`none`) and obligations. It covers
Pexels, Pixabay, Unsplash, Coverr, Wikimedia Commons, Internet Archive, Mixkit, the local
library, your own media, generated media and the YouTube Audio Library.

- **Selection.** Only providers whose entry allows commercial use are searched.
- **Local library.** Files from your local library are always allowed. An unknown
  licence is flagged in credits instead of blocking the file.
- **Internet Archive.** Only CC0 and Public Domain items are used, because uploaders
  declare their own licences and Archive does not check them. CC BY and CC BY-SA still
  come from Wikimedia Commons. Credits add "verify its public-domain status before
  publishing" to each Archive item.
- **Obligations.** The Unsplash download ping runs from the registry's obligations.
- **Source records.** Each record carries `license_id`, `license_version`,
  `license_name`, `license_url` and `attribution`, and `/api/jobs/{id}/sources` returns
  them.
- **Version.** `REGISTRY_VERSION` is the date the entries were last checked against the
  providers' pages. The registry is a snapshot, not legal advice.

**Credits.** The render step writes `output/<video>.credits.txt` next to the MP4, for
CLI and API runs alike. It contains:

- each scene's footage credit, including fill clips and cutaways;
- the music title and its attribution, taken from the track's `assets/bgm/<file>.json`
  sidecar (there is no music section when the video has no music);
- a closing review notice.

Unknown-licence local files say "Licence unknown — check before publishing". The API
serves the file at `GET /api/jobs/{id}/credits` (`text/plain`; `404 Credits not
available` when there is none), and the studio's job page has a **Copy credits** button.

## Sign in with Google (OIDC)

The studio can sign people in through one OIDC provider. Google works out of the box.

1. In Google Cloud Console, create an OAuth client of type **Web application**.
   - Authorized JavaScript origin: `http://localhost:3000`
   - Authorized redirect URI: `http://localhost:3000/api/auth/google/callback`
2. Set these in the root `.env` (never commit the values or the downloaded JSON file):
   ```
   OIDC_ISSUER=https://accounts.google.com
   OIDC_CLIENT_ID=<client id>
   OIDC_CLIENT_SECRET=<client secret>
   OIDC_REDIRECT_URI=http://localhost:3000/api/auth/google/callback
   ```
3. While the consent screen is in **Testing**, add your Google account as a test user.
4. Restart `.\run.ps1`. The sign-in page shows **Continue with Google**.

How it behaves:

- **All or nothing.** If all four settings are empty, provider sign-in is off. If only some
  are set, or the redirect URI doesn't end with `/api/auth/google/callback`, the server
  stops with an error. Outside localhost the redirect URI must use https.
- **The flow.** `GET /api/auth/oidc/login` starts an authorization-code flow with PKCE. Its
  state is single-use and expires after 10 minutes. The callback checks the ID token's
  signature, issuer, audience, expiry and nonce, then creates the account and a personal
  workspace on first sign-in.
- **Identity.** An account is identified by issuer and subject. A matching email never
  links two accounts. Email is stored only when Google says it is verified.
- **Tokens.** Provider tokens are thrown away after the check. Codes and tokens are never
  logged, and the access log hides the callback's query string.
- **Limits.** A client address can start 20 sign-ins per 15 minutes; after that it gets `429`.
- **Failures.** A failed or cancelled sign-in returns to `/?signin=failed` or
  `/?signin=cancelled` with no session.
- **Quick login.** Local quick login still works next to it when
  `AUTH_DEV_QUICKLOGIN_ENABLED=true`.


## Studio assistant

Open **Assistant** in the signed-in header (Ctrl+/); Escape closes it. The right
panel helps with hooks, topics and 5–20 second scripts in English or standard
Bangladeshi Bangla. **Use as topic** fills Generate Video; **Use as my script** on
script fences opens Your own media. Split the pasted narration into scenes before
creating the video. Handoffs respect the form's topic and 8,000-character script
limits and show a notice if text is cut. No handoff text enters the URL.

The existing DEEPSEEK_API_KEY enables the assistant; optional ASSISTANT_MODEL uses
DEEPSEEK_MODEL when empty. No additional credentials or dependencies are required.
GET /api/assistant/config is signed-in only. POST /api/assistant/chat requires the
same session/CSRF protection as video creation and streams delta, done and error
SSE events. Stop closes the stream. Early provider failures are generic HTTP 502;
failures after streaming starts are generic error events. An unconfigured key is 503.

Limits: 20 messages, 4,000 characters each, 24,000 total, and 30 chat requests per
user per ten minutes (429 with Retry-After). A FastAPI migration stores only hashed
user request timestamps. Chat content is never persisted or logged by the server.
The browser retains scoped conversation in sessionStorage and visibility in
localStorage, both with memory fallback. New chat clears that session history.
The current form's topic, duration and canvas are sent as bounded context.
