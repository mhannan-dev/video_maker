# ai-video-maker

A Python command-line tool that turns a topic into a narrated MP4 with stock footage,
music ducking and burned-in captions. It uses DeepSeek for scripts, Pexels with
Pixabay fallback for footage, Edge TTS for narration, local Whisper for captions,
and FFmpeg for editing. Videos remain local; this tool does not upload or publish.
When no matching video is available, the pipeline can use licensed stock photos with
slow motion or a generated text card instead of repeating unrelated footage. The studio can
also opt into Replicate image/video generation for scenes without a usable stock visual; provider
configuration and usage limits are documented in [fast_api/README.md](fast_api/README.md).

## Project layout

```text
ai-video-maker/
├── fast_api/            Python: pipeline CLI + FastAPI backend
│   ├── pipeline/        script, B-roll, TTS, subtitles, render stages (CLI: main.py)
│   ├── app/             FastAPI app (uvicorn app.main:app)
│   ├── tests/           pytest suite (run from fast_api/)
│   ├── main.py          CLI entry point
│   └── requirements*.txt, pytest.ini
├── web/                 Next.js frontend
├── rust_api/            reserved for a future Rust backend (empty)
├── assets/              bgm/, fonts/, temp/ (per-run workspaces) — shared data
├── output/              finished MP4s — shared data
├── openspec/            specs and change plans
├── .env / .env.example  configuration (repo root)
└── run.ps1             Windows launcher (web studio; `cli` for terminal)
```

Code lives in `fast_api/`; run data (`.env`, `assets/`, `output/`) stays at the
repository root so any backend can share it. Set `VIDEO_MAKER_ROOT` to use a
different data root. Run CLI commands from the repository root (or use
`.\run.ps1 cli`) so relative paths such as `assets/temp/<run>` resolve.

## Web UI → API

### Start the studio

The browser studio requires Node.js **20 or newer** with npm and the existing
Python venv. From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r fast_api/requirements-web.txt
.\run.ps1
```

Open [http://localhost:3000](http://localhost:3000). The launcher runs FastAPI and
Next.js together, installs frontend packages with `npm ci` on first use, and
starts PostgreSQL in Docker before the servers and stops both process trees when
you press Ctrl+C. Docker Desktop must be running; PostgreSQL is the only container.
The database binds to `127.0.0.1:55432` by default (override with `DB_PORT`).
The launcher waits up to 60 seconds for its health check. It can find a portable FFmpeg
build in `.tools/ffmpeg/`; pipeline code never depends on that location.
Server logs are written to `.tools/web-*.log`.
Before starting, the launcher checks that the backend and frontend ports (defaults
8000 and 3000) are free. If one is taken — usually by a studio that is still
running — it stops and prints the process ID and command holding it, with the
`Stop-Process` command to free it. To run on other ports instead, set `WEB_PORT`
(backend) and `WEB_UI_PORT` (frontend):

```powershell
$env:WEB_PORT = 8010; $env:WEB_UI_PORT = 3010; .\run.ps1
```

`.\run.ps1 --help` lists both modes (web studio and `cli`).

The default is development mode with live reload. For an optimized build:

```powershell
.\run.ps1 --prod
```

To explore without making provider requests, enable the offline demo before
starting the launcher (stop an existing launcher first):

```powershell
$env:VIDEO_UI_FAKE_PIPELINE = '1'
.\run.ps1
```

Demo jobs use the bundled tiny MP4 and simulated steps. Clear the flag with
`Remove-Item Env:VIDEO_UI_FAKE_PIPELINE` before starting a real pipeline session.
Resume each job in the mode it was created in: demo mode cannot resume real
workspaces, and real mode cannot resume demo workspaces.

Choose **Voice provider** on the new-video form to switch between **Microsoft
Edge TTS** and **ElevenLabs**. The voice picker changes to that provider's voices.
ElevenLabs requires `ELEVENLABS_API_KEY` in the server's `.env`; the key is never
sent to the browser. The account voice list follows the
[ElevenLabs voices API](https://elevenlabs.io/docs/api-reference/voices/search).
If the service is unreachable, the configured `ELEVENLABS_VOICE_ID` remains
available. Each job saves its provider, voice and ElevenLabs model for resume.
The existing CLI remains available independently of the web servers.

The web backend stores job records and clip sources in PostgreSQL. Media, logs,
and per-run artifacts remain in `assets/` and `output/`. On first startup, old
`job.json` records are imported without changing or removing the files; CLI runs
are discovered and refreshed in the database when history is listed or opened.
The manual import command is `cd fast_api; ..\.venv\Scripts\python.exe -m app.db import-files`.
The backend requires a reachable database and does not fall back to file records.

Copy the database keys from `.env.example` into the existing root `.env` (do not
replace existing provider keys). The local development defaults are
`video_maker` / `video_maker`; change `POSTGRES_PASSWORD` before exposing the DB
outside this machine. `DATABASE_URL`, when uncommented and set, overrides the
individual connection fields.

The web API requires a signed-in session. For an explicitly opted-in local
development session, set `AUTH_DEV_QUICKLOGIN_ENABLED=true` in `.env` and restart
`.\run.ps1`; the launcher shows the quick-login button only for that setting.
The signed-out landing page then offers "Continue with local quick login" (the
default `Local demo user`) and a list of seeded test accounts, each with its own
workspace: `Local demo user` (`dev@example.test`), `Bangla creator`
(`bangla.creator@example.test`, workspace "বাংলা স্টুডিও") and `Second tenant`
(`tenant.b@example.test`), which is useful for checking that workspaces can't see
each other's jobs. They are created on first sign-in and have no password.
Quick login creates only these synthetic test identities, is restricted to development or
test mode on loopback, and is forcibly disabled by `.\run.ps1 --prod`. Leave it
disabled outside local development. Existing jobs remain stored but are not
visible in a workspace until explicitly assigned.

Manage the database from the repository root:

```powershell
docker compose up -d db
docker compose down
```

`docker compose down` preserves the named `pgdata` volume. **Only run
`docker compose down -v` when you intend to delete the database and all
imported/new job records.** Media files remain on disk. Before the database
switch, old `job.json` files remain untouched and the previous backend can read
them; jobs created only in PostgreSQL will not appear after rolling back to that
backend.

Older CLI workspaces lack saved option metadata, so their displayed
duration/voice/format use the current configuration; managed web jobs retain
their original options.

### Framing and quality checks

`FRAME_FIT` (`auto`, `crop` or `blur`, default `auto`) controls how footage whose shape
differs from the canvas is framed; `auto` uses blur-fill only when cropping would lose
more than 25%. Short clips are slowed (to 0.75× at most), followed by a fill clip, then
a held last frame; footage never loops. Every render writes a quality report shown in
the job's **Quality checks** panel. See `fast_api/README.md` for the details.

### Temporary workspace retention

`TEMP_RETENTION_DAYS` controls automatic cleanup of completed runs and defaults
to `20`; set it to `0` to disable cleanup. A run is eligible when its final MP4
is older than the configured number of days and, if it has a `job.json`, that
file reports a succeeded status. Older CLI runs without `job.json` can also be
cleaned.
Cleanup removes only the run's `clips/`, `audio/` and `render/` intermediates.
It keeps the workspace, job history, logs, scripts, subtitles and source/licence
records, and never deletes files from `output/`.

Cleanup runs before every CLI run and once when the web backend starts, then
every 24 hours. Starting any CLI run triggers cleanup; the web backend also
cleans automatically. If you manually delete an old run's final MP4, its
workspace no longer counts as completed; resuming it may need to regenerate
the deleted intermediates.

Frontend checks, from `web/`:

```powershell
npm test
npm run build
npx playwright test
```

On first use, install Chromium into the project's tools directory:

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = (Join-Path (Split-Path $PWD -Parent) '.tools/playwright')
npx playwright install chromium
npx playwright test
```

The Playwright test servers use demo mode and verify playback, download, and
`206` range responses through the Next.js proxy. If servers are already running,
they must also be in demo mode; the tests refuse to create jobs against a real
pipeline session. UI job actions cancel and resume whole attempts; there is no
job deletion, music upload, or automatic publishing.

The local API uses FastAPI. Install its separate dependencies and start it:

```powershell
.\.venv\Scripts\python.exe -m pip install -r fast_api/requirements-web.txt
cd fast_api
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

From another terminal, the health check is public; studio endpoints require a
valid session and CSRF token:

```powershell
curl.exe http://127.0.0.1:8000/api/health
```

| Endpoint | Result |
| --- | --- |
| `GET /api/health` | Server and database health |
| `GET /api/options` | Voices, music files, duration presets, defaults |
| `GET /api/status` | Prerequisite readiness and setup hints |
| `POST /api/jobs` | Queue a video: topic, duration, format, optional voice, BGM |
| `GET /api/jobs` | History, newest first, including CLI runs |
| `GET /api/jobs/{id}` | Job progress, attempts, queue position, last 200 log lines |
| `POST /api/jobs/{id}/cancel` | Stop a queued or running job and its process tree |
| `POST /api/jobs/{id}/resume` | Requeue failed, cancelled or interrupted jobs |
| `GET /api/jobs/{id}/sources` | Clip provenance records |
| `GET /api/jobs/{id}/video` | MP4 with range requests for seeking |
| `GET /api/jobs/{id}/video?download=1` | MP4 attachment |

The API binds to `127.0.0.1:8000` by default. `GET /api/health` is public;
options, status, jobs, sources, and media require a valid session, and state
changes require a session-bound CSRF token. `run.ps1` reads `WEB_HOST` and
`WEB_PORT` when starting the backend; changing `WEB_HOST` is an explicit choice
to change its listening address. No CORS is enabled: the frontend proxies `/api`
requests to the backend on the same origin.

## Prerequisites

- Python 3.10 or newer. This implementation was tested with Python 3.13 on Windows.
- Docker Desktop for the web studio (the CLI remains usable without Docker).
- FFmpeg **and ffprobe** on `PATH`, with the `subtitles` filter (libass), `libx264`
  and AAC encoding. Check with `ffmpeg -version`, `ffprobe -version`, and
  `ffmpeg -hide_banner -filters` (look for `subtitles`).
- A DeepSeek API key and at least one of a Pexels or Pixabay API key. DeepSeek
  usage is billed by that provider; no OpenAI API key is required.
- Internet access for the external services and the first Whisper model download.
  Whisper/PyTorch is a large installation; CPU inference works but can be slow.
  A compatible CUDA-enabled PyTorch installation can use a supported GPU.

## Install (PowerShell, from the repository root)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r fast_api/requirements.txt -r fast_api/requirements-dev.txt
Copy-Item .env.example .env
notepad .env
```

If `python` opens the Microsoft Store or cannot run, use your installed interpreter
for the first command (or `uv venv --python 3.13 --seed .venv`). Activating the venv
then makes `python` refer to the project interpreter. If activation is restricted,
use `.\.venv\Scripts\python.exe` wherever the examples say `python`.

For this development workspace, a working interpreter is available at
`C:\Users\MHannan\AppData\Roaming\uv\python\cpython-3.13.16-windows-x86_64-none\python.exe`.
A portable FFmpeg build used for verification is in the ignored `.tools/ffmpeg/`
directory. To use it in the current PowerShell session:

```powershell
$ffmpegBin = (Get-ChildItem .tools/ffmpeg -Filter ffmpeg.exe -Recurse | Select-Object -First 1).DirectoryName
$env:PATH = $ffmpegBin + ';' + $env:PATH
```

On Linux/macOS, the equivalent setup is:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r fast_api/requirements.txt -r fast_api/requirements-dev.txt
cp .env.example .env
```

Fill the empty API keys in `.env`. Configure either footage provider or both;
Pexels is tried first when configured. `.env` is ignored by version control.
Never paste keys into issues or command-line arguments.

Put licensed music files (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.aac`) in
`assets/bgm/`. An empty folder is supported: the tool warns and uses voiceover only.
Optionally put `.ttf`, `.otf`, or `.ttc` fonts in `assets/fonts/` and set `SUB_FONT`
to the font family name. Use a font containing the glyphs needed by your language.

## Usage

On Windows the simplest way is the launcher, which sets up the venv Python and
FFmpeg for you and passes everything after `cli` to the CLI:

```powershell
.\run.ps1 cli "how volcanoes form" --duration 15
.\run.ps1 cli --resume assets\temp\20261201-153000_how-volcanoes-form
.\run.ps1 cli          # asks for a topic interactively
```

Or call the CLI directly from the repository root:

```powershell
python fast_api/main.py "how volcanoes form"
python fast_api/main.py "black holes" --format vertical --duration 15
python fast_api/main.py "ocean currents" --format cinema --resolution 1080p
python fast_api/main.py "ocean currents" --voice en-GB-RyanNeural --language English --bgm assets/bgm/music.wav
python fast_api/main.py --resume "assets/temp/20261201-153000_how-volcanoes-form"
python fast_api/main.py --resume "assets/temp/20261201-153000_black-holes" --format vertical --duration 15
python fast_api/main.py "how volcanoes form" --cleanup
python fast_api/main.py "how volcanoes form" --no-bgm
python fast_api/main.py "how volcanoes form" --tts-provider elevenlabs
python fast_api/main.py --help
```

The music-file and resume examples require you to substitute an existing file or
workspace. Topic is optional only with `--resume`. Keep the original format,
language, voice and other relevant options when resuming: completed stages are
reused by file existence, rather than regenerated when options change.

The web studio offers five canvases: **landscape** (16:9), **vertical** (9:16),
**square** (1:1), **portrait** (4:5) and **cinema** (21:9). The resolution preset
is the short edge, so 1080p means 1920×1080, 1080×1920, 1080×1080, 1080×1350 or
2520×1080 respectively; the long edge is rounded to an even pixel count. Higher
resolution takes longer to render and creates a larger file. Set `VIDEO_FORMAT`,
pass `--format landscape|vertical|square|portrait|cinema`, or pick a canvas on the
Generate Video form. Landscape keeps the 1920×1080 CLI default. Set
`OUTPUT_RESOLUTION=720p` or `OUTPUT_RESOLUTION=1440p` in `.env`, or pass
`--resolution 720p`, `--resolution 1080p`, or `--resolution 1440p`.

**Frame rate.** Choose **24**, **25**, **30** (default) or **60** fps: set `FRAME_RATE=25` in
`.env`, pass `--fps 60` to the CLI, or pick "Frame rate" on the Generate Video form. Every
scene is conformed to that rate by dropping or duplicating frames (no motion
interpolation). Use 25 for PAL broadcast. 60 fps roughly doubles render time and
file size, and stock footage shot at 24–30 fps does not look smoother at 60.
Use `--no-bgm` to disable music, including a configured `BGM_FILE`; it cannot be combined with `--bgm`.
Generated videos are limited to **5–20 seconds**. The new-video form offers 10,
15 and 20-second targets (15 seconds by default); the final render is hard-capped
at 20 seconds, including legacy workspaces with longer audio or scene plans.

The number of scenes scales with the duration so each clip carries roughly 5–8
seconds of narration (1 scene under 8 seconds, otherwise at least 2). A script
with a scene count outside the range is rejected and regenerated:

| `--duration` | 5 | 10 | 15 | 20 |
| --- | --- | --- | --- | --- |
| Scenes | 1 | 2 | 2–3 | 2–4 |

The per-scene limits are `MIN_SECONDS_PER_SCENE` and `MAX_SECONDS_PER_SCENE` in
`fast_api/pipeline/script_gen.py`.

Precedence is defaults → `.env` → environment variables → CLI options. Every
setting is listed in `.env.example`, including voice/rate/pitch, Whisper model,
subtitle font/size/ASS colour, search fallback keyword, generation attempts, cue
word limit, scene gap, and music volume/file. `SCRIPT_ATTEMPTS=3` means three total
generation attempts; TTS uses an initial attempt plus up to three retries.
Use the configured language's matching TTS voice. Switch between Edge TTS
(`TTS_PROVIDER=edge`, default) and ElevenLabs (`TTS_PROVIDER=elevenlabs` with
`ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID`, or
`--tts-provider` / `--elevenlabs-voice` on the CLI). Edge TTS uses an unofficial
endpoint that can change or rate-limit; it is not a guaranteed commercial service.

## Run artifacts and failures

Each run creates `assets/temp/<timestamp>_<topic-slug>/`:

```text
script.json                validated title and scenes
clips/scene_NN.mp4         one downloaded clip per scene
sources.json               scene/provider/ID/page/author/keyword/licence reference
audio/scene_NN.mp3         synthesized scene narration
audio/scene_NN.wav         normalized narration plus trailing silence
audio/voiceover.wav        ordered combined narration, 48 kHz mono
audio/concat.txt           WAV assembly list
durations.json             ordered scene lengths in seconds, including gaps
subtitles.srt              timed cues, at most 6 words and 3 seconds by default
render/                    fitted scenes, concat list, subtitles and font copies
clips/fill_NN.mp4          optional extra clip for a scene whose footage is short
render/fill_plan.json      per-scene speed, fill clip, last-frame hold and framing
qa.json                    post-render quality report (warnings only)
```

Outputs are H.264/AAC MP4s in `output/`, named from the run timestamp and a safe
script-title slug. Concurrent names receive a collision suffix. Each stage logs
start/finish. Failures return exit status 1, name the stage and workspace, and keep
intermediates for `--resume`. Files are committed with atomic renames so partial
writes do not count as completed outputs. Resume skips a stage only when all its
declared outputs exist. `--cleanup` removes the run workspace only after success;
the finished MP4 stays in `output/`. Cleanup is limited to run directories directly
inside this project's `assets/temp/`.

## Verification

```powershell
cd fast_api
python -m pytest
python -m pytest -m integration tests/test_render_integration.py
cd ..\web
npm test
npm run build
npx playwright test      # needs ports 8000/3000 free; starts its own servers in demo mode
cd ..
openspec validate build-faceless-video-pipeline --strict
openspec validate add-web-ui --strict
```

Playwright reuses servers already listening on 8000/3000. If an older studio is
still running there, the smoke tests talk to it instead of the current code; stop
it first (see Troubleshooting).

Unit tests run offline, with external APIs, speech engines, and media subprocesses
mocked. The FFmpeg integration tests generate test patterns and sine waves, render
both output formats, and check resolution, codecs, frame rate and timing. They
skip if the required FFmpeg tools/filter are unavailable. In the Codex Windows
sandbox, Python's event loop may require running the mocked TTS tests outside the
sandbox because Windows creates a local socket pair when initializing asyncio.

The separate end-to-end test requires explicit opt-in, real keys, internet access,
FFmpeg, and a Whisper model. It makes billed DeepSeek requests and downloads stock
footage.

This test explicitly selects landscape output and checks 1920×1080, H.264/AAC,
and duration within 0.5 seconds of the saved voiceover, even if `.env` normally
selects vertical videos. Without credentials it skips; a skip does not complete
the real-service acceptance check.

After filling `.env` and preparing the prerequisites, run:

```powershell
$env:RUN_PIPELINE_E2E = '1'
cd fast_api; python -m pytest -m integration tests/test_pipeline_integration.py; cd ..
Remove-Item Env:RUN_PIPELINE_E2E
```

Before production use, listen to narration with music and watch both formats to
check footage relevance, caption readability/synchronization, and ducking. The
constants in `fast_api/pipeline/render.py` are initial values pending this human review.

## Troubleshooting

- **FFmpeg or ffprobe not found**: Ensure both `ffmpeg` and `ffprobe` are on
  `PATH` (on Windows, open a new terminal after installing or prepend the binary
  directory—such as `.tools/ffmpeg/.../bin`—to `$env:PATH`).
- **Missing `subtitles` filter (libass)**: If preflight reports `FFmpeg must
  include the subtitles filter (libass)`, install a full/essentials FFmpeg build
  compiled with `libass` and verify `ffmpeg -hide_banner -filters` lists
  `subtitles`.
- **Whisper first-run model download**: The first run of the subtitles stage
  downloads the configured Whisper weights (for example `base`), which requires
  internet access and may take a minute; subsequent runs reuse the cached model
  and `--resume` skips completed earlier steps.
- **"These ports are already in use" / "A server stopped"**: another process,
  often an older studio, holds port 8000 or 3000. The launcher prints its PID;
  stop it with `Stop-Process -Id <pid> -Force` (run the terminal as
  Administrator if access is denied), or use other ports with `WEB_PORT` and
  `WEB_UI_PORT`. Server output is in `.tools/web-backend.error.log` and
  `.tools/web-frontend.error.log`.
- **Studio shows jobs failing at `preflight` with "can't open file …
  fake_pipeline.py" or similar old paths**: a backend started before the
  `fast_api/` reorganisation is still running. Stop it as above and start
  `.\run.ps1` again.
- **Missing API keys**: Copy `.env.example` to `.env` and fill
  `DEEPSEEK_API_KEY` plus at least one of `PEXELS_API_KEY` or `PIXABAY_API_KEY`.
  For `--resume` runs where `script` and `broll` already completed, unused
  provider keys are not required.

## Licensing and monetization

Royalty-free media is not a guarantee of copyright clearance or monetization.
Review the current provider terms and the rights applicable to each asset,
including recognizable people, trademarks, artwork, redistribution restrictions,
and voice-service usage rights. `sources.json` records provenance and licence
reference URLs; it is not legal clearance or a snapshot of licence terms.

Every finished video also gets `output/<video>.credits.txt`, with each scene's footage
credit, the music credit and a review notice. In the studio, press **Copy credits** on the
job page and paste the text into your video description. The licence names come from a
versioned registry (`fast_api/pipeline/licences.py`), checked against the providers' pages
on the date in `REGISTRY_VERSION`.

Footage is not repeated within a video, and API jobs avoid clips the same workspace used
in the last `DEDUPE_HISTORY_DAYS` days (default `30`, `0` turns it off). Each render
writes a `timeline.json` manifest you can edit before resuming. See
[fast_api/README.md](fast_api/README.md#timeline-manifest-repeated-footage-licences-and-credits)
for details.

Check each music track's licence and attribution requirements. Audio-library
tracks can have different terms, and Content ID claims are still possible.
AI-written text also needs factual and editorial review. YouTube may reject
reused, repetitive or mass-produced content for monetization even if you have
permission to use every component. Add original editorial value and review the
platform's current policies before publishing.

### Subtitle generation

When creating a video, choose **Subtitles → Generate subtitles** (default) or
**No subtitles**. The choice is saved with the job and reused on resume.
Disabling subtitles skips transcription and renders without burned-in captions.
CLI runs can use `--no-subtitles`; `SUBTITLES_ENABLED=false` sets the CLI default.

### YouTube Audio Library music

In the video form, expand **Use YouTube Audio Library music** under Background music.
Open the official library, download an MP3 in YouTube Studio, then import it here
(up to 20 MB). Supply the track title, artist and any required attribution copied
from YouTube. Imported tracks are immediately selectable and remain in the local
music list. Credits are saved with the job and shown for copying into the video
description; publishing or inserting credits into YouTube is not automatic.
This is a user-upload workflow, not a live YouTube catalogue or automatic downloader.
Licence details are supplied by the user; check the original track terms.
Required credits are saved for imported tracks chosen randomly as well as explicitly.
