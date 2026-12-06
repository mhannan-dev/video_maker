# Proposal

## Why

Subtitles are a single fixed look today: white outlined text, bottom-centre, six words per cue, set only in `.env`. The working tree adds a per-job on/off switch, but creators still can't choose how captions look, where they sit, or how much text appears at once. They also can't get the subtitle file for uploading to YouTube as closed captions. Short-form videos in particular need larger, highlighted, centre-placed captions, while long-form explainers need small bottom captions or none burned in at all.

## What Changes

- Formalise the in-progress **subtitles on/off** job option (`subtitles_enabled`, CLI `--no-subtitles`, `SUBTITLES_ENABLED`). When it is off, transcription is skipped and no captions are burned.
- Add per-job **caption options**, each also settable as a `.env` default and a CLI flag:
  - **Style:** `outline` (current look), `box` (text on a semi-opaque box), or `highlight` (the word being spoken changes colour)
  - **Position:** `bottom` (default), `middle` or `top`
  - **Size:** `small`, `medium` (default, the current size) or `large`
  - **Colour:** `white` (default) or `yellow` for the text, plus a highlight colour preset for the `highlight` style
  - **Words per caption:** 1–8 (default from `SUB_MAX_WORDS`, 6)
- Add **delivery**: `burn_subtitles` (default `true`). When `false`, the video is rendered clean, and the captions are delivered only as a file.
- Whenever subtitles are enabled, save `output/<video name>.srt` next to the MP4, and offer it as **Download SRT** in the web UI via `GET /api/jobs/{id}/subtitles`.
- The subtitles step saves Whisper's **word timestamps** to `words.json`, so captions can be built at render time with the job's words-per-caption and highlight timing, without transcribing again.
- Add a "Subtitles" section on the Generate Video form: on/off, style, position, size, colour, words per caption, and "Burn into video", with a small live preview on the existing poster.
- The job detail page shows the chosen caption settings.

Assumptions (recommended defaults; confirm before apply if wrong):

- Captions are in the narration language. Translation into another language is out of scope.
- Editing caption text or re-styling an already finished video is out of scope. Options apply when the video is created, or when a failed or cancelled job is resumed. A caption editor can follow with `add-clip-review`'s pause-before-render.
- Colours are presets, not free-form colour pickers, so the UI stays simple and the values are always valid ASS colours. The free-form `SUB_COLOR` in `.env` still works as the install default.
- Size presets map to ASS font sizes 18/24/32, in the subtitle renderer's reference resolution, so they scale with the video resolution as today.
- A workspace created before this change has no `words.json`. If it is resumed with the `highlight` style or a different words-per-caption setting, it falls back to its existing `subtitles.srt` and logs a warning; it does not re-run Whisper.

## Capabilities

### New Capabilities

- `caption-options`: Per-job caption settings (on/off, style, position, size, colour, words per caption, burn-in), their defaults and validation, and the SRT deliverable.

### Modified Capabilities

- None under `openspec/specs/` (the directory is empty). The ADDED requirements in this change's `subtitles`, `video-rendering`, `video-jobs` and `web-ui` delta specs extend capabilities from the in-flight changes `build-faceless-video-pipeline` and `add-web-ui`.

## Impact

- Pipeline:
  - `pipeline/config.py`: new settings and validation
  - `pipeline/cli.py`: new flags
  - `pipeline/subtitles.py`: saves `words.json`, plus a reusable cue builder
  - `pipeline/render.py`: caption ASS generation with style, position and highlight; burn-in switch; SRT copy to `output/`
  - `pipeline/workspace.py`: `words` path; `done("render")` also expects the SRT when subtitles are enabled
- Backend:
  - `CreateJob` gains `subtitle_style`, `subtitle_position`, `subtitle_size`, `subtitle_color`, `subtitle_words` and `burn_subtitles`, all optional with defaults
  - `runner.command_for` passes them as flags
  - new `GET /api/jobs/{id}/subtitles` (SRT download)
  - `/api/options` returns the presets and defaults
- Frontend: Subtitles section on the Generate Video form, caption preview, Download SRT on job detail, settings on job detail.
- Dependencies: none.
- Tests: config validation, CLI and runner flag mapping, ASS generation for each style and position, highlight timing from word timestamps, the fallback for old workspaces, SRT copy and download, API validation, and UI tests. All tests are offline.
- Coordination:
  - `add-data-graphics` computes overlay zones from the caption position; this change supplies `bottom`, `middle` or `top` to that layout function.
  - `add-saas-auth-tenancy` must scope `GET /api/jobs/{id}/subtitles` to the active workspace.
  - The in-progress `subtitles_enabled` work in the working tree is built on, not replaced.
