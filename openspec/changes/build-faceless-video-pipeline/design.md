# Design

## Context

Greenfield project; the only input is `automated_faceless_video_pipeline_blueprint.md` (see proposal.md — Why). Development machine is Windows 11; the code must also run on Linux/macOS (and later in Docker) without changes. Requirements are in `specs/*/spec.md`; this document covers only how they are met.

## Goals / Non-Goals

**Goals:**
- Small, testable stage modules with a thin orchestrator, so each stage can be unit-tested with mocked I/O and re-run independently (resume).
- Deterministic file contract between stages via the run workspace, so stages communicate only through files.
- Unit tests run offline with no API keys, FFmpeg, or Whisper model.

**Non-Goals:**
- Parallel/batch rendering of many topics, scheduling, or a web UI.
- GPU-specific tuning; Whisper uses CUDA automatically if PyTorch sees it, CPU otherwise.
- Dockerfile (can follow in a later change).

## Decisions

### Package layout
```
main.py                     # thin CLI shim -> pipeline.cli:main
pipeline/
  config.py                 # Settings dataclass; .env + env + CLI merge; secret redaction
  workspace.py              # run dir creation, file names, step-done checks
  script_gen.py             # DeepSeek call + JSON validation + retry
  broll.py                  # Pexels/Pixabay clients, selection, download, sources.json
  tts.py                    # edge-tts synthesis, durations, concat
  subtitles.py              # Whisper transcription, word-level cue chunking, SRT writer
  render.py                 # FFmpeg command builders + runner
  media.py                  # ffprobe helpers (duration, dimensions)
  cli.py                    # argparse, preflight, step runner, logging
tests/                      # pytest, one module per stage
```
*Alternative:* single `main.py` as in the blueprint — rejected; untestable and blocks resume.

### Workspace file contract
Each run gets `assets/temp/<YYYYMMDD-HHMMSS>_<slug>/` containing `script.json`, `clips/scene_NN.mp4`, `sources.json`, `audio/scene_NN.mp3`, `audio/voiceover.wav`, `durations.json`, `subtitles.srt`, `render/` (intermediates). A step is "done" when its declared output files exist; `--resume` uses exactly this check. Files are written to a temp name and renamed on completion so a crash never leaves a half-written file that looks done.

### DeepSeek via the OpenAI SDK
DeepSeek exposes an OpenAI-compatible API (`base_url=https://api.deepseek.com`). Use the `openai` package with `response_format={"type": "json_object"}` and a system prompt that includes the exact JSON shape and target word count. Validation is a small hand-written checker (no pydantic dependency) returning field-level errors used both for retries and the final error message. *Alternative:* raw `requests` — viable, but the SDK handles retries/timeouts.

### B-roll selection
Pexels `/videos/search` with `orientation` matching the output format, choose the smallest `video_files` entry whose height ≥ output short side (else the largest). Pixabay `/api/videos/` as fallback, picking `large`→`medium` similarly. Keep a per-run set of used `(provider, id)` to avoid duplicates; request `per_page=10` so alternatives exist. Downloads are streamed in chunks with a timeout and one retry.

### TTS per scene, then concat
Synthesising per scene (rather than the whole script once) gives exact scene durations from `ffprobe`, which drive footage timing — simpler and more reliable than aligning Whisper output back to scenes. `edge-tts` is async; wrap with `asyncio.run`. Scene MP3s are concatenated with FFmpeg's concat demuxer into a single 48 kHz WAV (lossless intermediate for mixing). A short fixed gap (default 0.25 s) is appended to each scene to avoid clipped breaths; durations include it.

### Subtitles from word timestamps
Run Whisper on the combined voiceover with `word_timestamps=True`, then group words into cues by max words (6) / max duration (3 s) / sentence punctuation. Since we already know the script text, transcription errors only affect spelling, which is acceptable for v1. SRT writing is our own ~30-line function. Chunking logic is pure and unit-tested on fixture word lists.

### Rendering in three FFmpeg passes
1. **Per-scene normalise:** `-stream_loop -1 -i clip -t <dur> -vf scale=W:H:force_original_aspect_ratio=increase,crop=W:H,fps=30,setsar=1 -an -c:v libx264 -preset veryfast -crf 20`. Uniform codec/size makes step 2 a lossless concat.
2. **Concat:** concat demuxer with `-c copy` into `render/video_noaudio.mp4`.
3. **Mix + subtitles:** inputs = video, voiceover, BGM (`-stream_loop -1`). Filter graph: BGM `volume=<base>` → `sidechaincompress` keyed by the voiceover (split with `asplit`) → `amix` with voiceover → `-t <voiceover duration>`; video `subtitles=<srt>:force_style='FontName=…,FontSize=…,PrimaryColour=…,Outline=2,Alignment=2,MarginV=…':fontsdir=assets/fonts`. Output `libx264 -crf 20 -c:a aac -b:a 192k -movflags +faststart`.

Commands are built as argument lists by pure functions (unit-tested for content) and executed by one `run_ffmpeg()` that captures stderr and raises with its tail on failure. *Alternative:* MoviePy — rejected: slower, heavier, and still shells out to FFmpeg; ducking is awkward.

**Windows path escaping:** the `subtitles` filter parses `:` and `\` in paths. The SRT is copied to `render/subs.srt` and FFmpeg is run with `cwd=workspace` using the relative path `render/subs.srt`, avoiding drive-letter escaping entirely.

### Configuration
`Settings` dataclass built from: defaults → `.env` (`python-dotenv`, `override=False` so real env wins) → CLI flags. Keys: `DEEPSEEK_API_KEY`, `PEXELS_API_KEY`, `PIXABAY_API_KEY`, `DEEPSEEK_MODEL` (default `deepseek-chat`), `TTS_VOICE`, `TTS_RATE`, `TTS_PITCH`, `WHISPER_MODEL`, `LANGUAGE`, `TARGET_DURATION`, `VIDEO_FORMAT`, `BGM_VOLUME` (default 0.15), `SUB_FONT`, `SUB_FONT_SIZE`, `SUB_COLOR`, `FALLBACK_KEYWORD`. A logging filter redacts any configured key value from all log records and exception messages surfaced by the CLI.

### Testing
`pytest` with network and subprocess mocked (`requests` via `responses`-style monkeypatching, `subprocess.run` patched). One opt-in integration test (`pytest -m integration`) runs the real pipeline when keys + FFmpeg are present, and a render-only integration test uses tiny generated clips (`ffmpeg -f lavfi testsrc`/`sine`) so FFmpeg graphs are verified without APIs.

## Risks / Trade-offs

- [edge-tts uses an unofficial Microsoft endpoint that can change or rate-limit] → isolate in `tts.py` behind a `synthesize(text, out_path, voice, rate, pitch)` function so a cloud TTS can replace it; retries per spec.
- [Whisper + PyTorch is a large install (~2 GB) and slow on CPU] → default `base` model; document `small`/`medium` trade-off; subtitles step is resumable.
- [Stock footage relevance depends on LLM keywords] → prompt asks for concrete, filmable 1–3 word keywords; keyword fallback chain per spec.
- [Licence terms of Pexels/Pixabay can change; "100% copyright-free" is not guaranteed] → `sources.json` records provenance for every clip; README states the user must verify current terms and BGM licences.
- [YouTube "reused/inauthentic content" monetisation policy may reject mass-produced videos regardless of copyright] → out of scope technically; noted in README.
- [FFmpeg builds without libass cannot burn subtitles] → preflight checks `ffmpeg -filters` for `subtitles` and reports clearly.
- [Sidechain ducking parameters may sound pumping] → expose threshold/ratio/release defaults as constants, tuned once against a sample render.

## Migration Plan

Not applicable (new project). Rollback = delete the generated files.

## Open Questions

- Exact default subtitle styling (font, colour, size) — tuned visually during implementation; does not affect specs or tasks.
