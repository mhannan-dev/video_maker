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

New workspaces record their timing mode and a render-options fingerprint. A mode or relevant
render-option change invalidates the previous render while allowing valid script and footage
stages to be reused. Generated non-narrated timings are not treated as measured speech if the
workspace is later resumed with narration enabled. Older workspaces without a render fingerprint
are treated as narrated for compatibility; explicitly disabling voiceover forces a new render.

## API mode fields

`POST /api/jobs` accepts the optional `voiceover_enabled` boolean. If omitted or `null`, the
installation's `VOICEOVER_ENABLED` default is used; the saved job always contains the resolved
boolean. Disabling voiceover also saves `subtitles_enabled: false`, while the BGM choice remains
independent. `GET /api/options` exposes the installation value as `defaults.voiceover_enabled`.

`GET /api/status` reports general FFmpeg readiness separately from the optional subtitle filter.
Conditional dependencies include `required_for` metadata (for example `["voiceover"]` or
`["subtitles"]`) so clients can decide whether to surface a warning for the current selections.
