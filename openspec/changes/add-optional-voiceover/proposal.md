# Proposal

## Why

Creators need to generate videos without narration when appropriate. The current pipeline always
produces voiceover, derives scene timings from that audio, and requires it as an FFmpeg input.

## What Changes

- Add a Voiceover on/off control to new-video creation. Voiceover stays enabled by default;
  subtitles retain the recently requested default of off.
- With voiceover off, automatically turn subtitles off, skip TTS and transcription, and generate
  scene timings from the requested video duration without synthesizing placeholder audio.
- Keep background music independent: support narrated videos, music-only videos, and silent videos.
- Add `voiceover_enabled` across settings, API/job options and CLI, with `--no-voiceover` support.
- Preserve legacy narrated jobs and make resume/re-render sensitive to audio-mode changes.
- Update setup hints, progress display and audio-related copy to describe the selected mode.

## Capabilities

### New Capabilities

- `audio-modes`: Optional narration, independent background music, silent output, subtitle
  dependency, non-narrated timing, and mode-aware creation and resume behavior.

### Modified Capabilities

None under `openspec/specs/`, which currently has no archived specifications. This change extends
the in-flight pipeline, web UI, subtitle-options and bilingual-language changes without replacing
their narrated-mode behavior. Their future contracts must preserve these audio-mode rules.

## Impact

- Feature code and tests: `fast_api/` and `web/` only. Configuration documentation may add a
  non-secret `VOICEOVER_ENABLED=true` example to `.env.example`; do not edit an existing `.env`.
- Pipeline settings/CLI, orchestration, workspace completion, timing, render mixing, worker options,
  API validation/options/status, UI form/details and fake-pipeline fixtures change together.
- Existing job JSON gains an optional boolean; missing values retain narrated behavior.
- No new routes, providers, dependencies or database columns are required.
- `rust_api/` and `laravel_rust_api/` remain frozen. No live provider calls, commits or archives
  are part of preparing this plan.
