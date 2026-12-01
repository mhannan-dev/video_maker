# Proposal

## Why

Producing faceless explainer videos by hand (writing, sourcing footage, recording voice, captioning, editing) takes hours per video. The blueprint in `automated_faceless_video_pipeline_blueprint.md` describes a low-cost, fully automated Python pipeline that turns a topic into a finished, monetization-safe video using only original AI-written scripts, royalty-free stock footage, synthetic voice and copyright-free music. Nothing is built yet; this change builds the first working version.

## What Changes

- New Python 3.10+ project with the blueprint's layout: `main.py`, `requirements.txt`, `.env` (plus a committed `.env.example`), `assets/bgm/`, `assets/fonts/`, `assets/temp/`, `output/`.
- A command-line entry point that takes a topic and produces one rendered MP4 in `output/`.
- Script generation: DeepSeek (`deepseek-chat`) returns a structured JSON script — title plus ordered scenes, each with narration text and a visual search keyword.
- B-roll sourcing: per-scene footage search and download from Pexels, falling back to Pixabay, restricted to their commercial-use licences.
- Voiceover: narration synthesised with `edge-tts` (free, no API key), with a configurable voice.
- Subtitles: local Whisper transcription of the voiceover to a timed `.srt`.
- Rendering: FFmpeg stitches and fits clips to the narration length, lays the voiceover over them, mixes a background track with ducking under speech, and burns in styled subtitles.
- Run artefacts (script JSON, clips, audio, `.srt`, licence/source log) kept per run for review and safe re-runs.

Assumptions recorded here (adjust before apply if wrong):
- Output defaults to 1920×1080 landscape; a 1080×1920 vertical (Shorts/Reels) format is selectable by flag.
- Secondary cloud TTS engines (Google, Azure, ElevenLabs) from the blueprint are out of scope for this change; the TTS step is designed so one can be added later.
- No upload/publishing to YouTube; the pipeline ends at a local MP4.

## Capabilities

### New Capabilities
- `script-generation`: Turning a topic into a structured, original video script with per-scene narration and visual keywords.
- `broll-sourcing`: Finding and downloading royalty-free stock footage for each scene, with provider fallback and licence/source records.
- `voiceover`: Synthesising narration audio from the script text.
- `subtitles`: Producing time-aligned subtitle files from the narration audio.
- `video-rendering`: Assembling footage, voiceover, background music and subtitles into the final video file.
- `pipeline-orchestration`: The command-line entry point, configuration and secrets loading, run workspace, step ordering, and error reporting that tie the stages together.

### Modified Capabilities
_None — no existing specs._

## Impact

- New code only; no existing code is affected.
- External services: DeepSeek API (paid, key required), Pexels API and Pixabay API (free, keys required), Microsoft Edge TTS endpoint (via `edge-tts`, no key).
- Local system requirements: FFmpeg on `PATH`; Whisper model download on first run (PyTorch dependency; CPU works, GPU optional).
- Python dependencies: `requests`, `python-dotenv`, `edge-tts`, `openai-whisper` (plus `openai` SDK for DeepSeek's OpenAI-compatible API, and `pytest` for tests).
- User-supplied assets: royalty-free BGM tracks in `assets/bgm/`, optional font in `assets/fonts/`.
