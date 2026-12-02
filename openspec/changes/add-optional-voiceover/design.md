# Design

## Context

See `proposal.md` for motivation and `specs/audio-modes/spec.md` for behavior. Inspection found
that `pipeline.tts.voiceover` writes measured `durations.json`, while `render_video` always probes
`audio/voiceover.wav` and `mix_command` always includes a narration input. Skipping just the TTS
function would leave rendering without timings or an audio source.

The owner confirmed that subtitles must also be off when narration is off. New web/API videos
already default subtitles off; the pipeline/CLI installation setting may still enable them.
The worker persists public job options and maps them to CLI arguments. Its progress parser already
recognizes skipped-stage messages. Workspace completion currently does not distinguish audio modes.

## Goals / Non-Goals

**Goals:** one consistent choice across UI/API/CLI, three valid audio modes, independent music,
correct timings without voiceover artifacts, truthful setup/progress, and predictable resume.

**Non-Goals:** script-timed subtitles without speech, recorded-voice uploads, new TTS providers,
original source-clip audio, removal of storyboarding, changes to tenancy/auth, or new dependencies.

## Decisions

### Resolve and persist effective options at creation

Add `Settings.voiceover_enabled=true`, the `VOICEOVER_ENABLED` configuration key, and mutually
exclusive CLI `--voiceover`/`--no-voiceover` flags with an unset parser default. Explicit CLI choices
override environment/defaults. Normalize effective subtitles to false whenever voiceover is false
at every execution entry point, including CLI runs with an installation subtitle default of true.
Do not mutate old `.env` files; add a placeholder/example in `.env.example` when implementing.

Add optional `voiceover_enabled: boolean|null` to CreateJob. Omitted/null uses the installation
default; explicit booleans override it. Persist a resolved boolean plus normalized subtitles in
job options. An invalid non-boolean value follows existing `422` field-validation behavior.
For persisted legacy jobs only, a missing mode is interpreted as true. The worker passes an
explicit narration flag for both true and false so later installation changes cannot alter a
saved job. Skip voice/provider compatibility and credential checks when narration is disabled;
continue validating unrelated job fields and BGM paths normally.

Alternative rejected: implementing the switch only in the form or relying on whichever environment
settings happen to be present when the worker starts.

### Keep one pipeline and normalize disabled stages

Keep script and b-roll stages and their existing artifact contracts. Before resume-completion
checks, resolve mode and generate/validate the non-narrated timing data when appropriate.
Skip both voiceover and subtitles for narration-disabled runs, using existing recognized
`Skipping completed step ... (disabled by job options)` log messages. The fake pipeline and
progress tests must mirror those state transitions, including cancel/resume.

TTS provider keys, selected-voice checks, language/voice compatibility checks, Whisper imports
and subtitle-filter checks must not gate disabled stages. General FFmpeg/ffprobe and storyboard/
stock-provider requirements remain. Voice/provider-specific setup warnings must not suggest those
dependencies are required for the selected non-narrated mode.

### Generate timing without placeholder audio

At the configured output frame rate (`settings.frame_rate`), let total frames be
`round(target_duration * settings.frame_rate)`. Validate a nonempty script and at least one frame
per scene. Divide total frames by the scene count; assign the remainder one frame at a time to
the first scenes. Convert each allocation to seconds for the existing `durations.json` interface
and write atomically only after validating the complete list. Use total frames /
`settings.frame_rate` as non-narrated output duration. No timing measurement reads old narration.

This produces positive scene lengths with at most a frame difference and avoids requesting TTS
just to determine length. Narrated mode retains measured speech/padding timings and its current
validation. Alternative rejected: synthesizing a silent WAV or assigning timings from an unrelated
old voiceover file.

### Branch mixing by actual audio inputs

Preserve the existing voice-only and voice-plus-BGM FFmpeg branches. Add:

- BGM-only: video plus a looped music input; apply the existing music volume, map the music to AAC,
  and trim at the generated video duration. Do not use `sidechaincompress` or `amix` with speech.
- Silent: video input only, no audio mapping or audio encoder options, with `-an`. Never import
  source-clip audio; the existing normalization pass already removes it.

Only probe/map `workspace.voiceover` when effective narration is on, and only read caption/font
artifacts when effective subtitles are on. Existing atomic output, H.264 pixel format/frame rate,
resolution, playback/download and music licensing rules remain. Update no-music logging so it
does not claim there is voiceover when the result is silent.

### Make completion depend on the render mode

Persist a small atomic render-input fingerprint covering effective narration/subtitle mode,
non-narrated target duration and relevant render options. Reuse completed output only when that
fingerprint matches. Treat a legacy output with no fingerprint as narrated for compatibility;
do not reuse it for a new non-narrated mode. Record a matching fingerprint only after the final
output is atomically published. Reuse script and b-roll when changing modes, but recompute the
required timing/render stages. Switching back to narration requires valid measured TTS outputs;
an evenly timed `durations.json` must not be mistaken for completed speech generation.

Keep enough timing-mode metadata to distinguish measured and generated timing. Failed/interrupted
attempts never mark a new render mode complete. Stale speech/subtitle files may remain available
for another resume but are never read, probed or mapped in disabled mode. This avoids unnecessary
deletion of a user's intermediate files.

### HTTP and frontend contracts

- `POST /api/jobs`: add optional `voiceover_enabled` to the existing JSON body. Preserve topic,
  duration, resolution, music validation, CSRF and workspace ownership. Success remains `201`
  with the existing Job shape, whose options contain concrete `voiceover_enabled` and normalized
  `subtitles_enabled` booleans. Unknown/invalid input remains `422`; no new route is added.
- `GET /api/jobs`, `GET /api/jobs/{id}` and successful resume/cancel responses retain their status
  and envelopes and return the saved options. Legacy missing modes display as narration on.
- `GET /api/options`: add `defaults.voiceover_enabled`, resolved from installation settings.
  Other voices, provider data and music options retain their existing contracts.
- `GET /api/status`: retain existing `name`, `ok`, `hint`, `required`; add optional
  `required_for: ["voiceover"|"subtitles"]` on conditional dependencies. Omitted/empty means
  always applicable. Include general FFmpeg readiness independently of its subtitle-filter
  capability. The form applies conditional warnings to its current choices; `/setup` can show
  configured availability without claiming every optional capability is required.

Add optional booleans/conditional dependency metadata to TypeScript interfaces. Initialize the
Voiceover switch from options with true as the compatibility fallback. Turning it off immediately
clears subtitles and makes narration controls unavailable; turning it on restores narration controls
but never automatically re-enables subtitles. Submit the concrete mode. Keep BGM selection and
attribution independent, with mode-aware text such as `No music` instead of an unconditional
`Voiceover only`. Hide caption-preview text when captions are off and show saved mode on details.

No changes are required to the `/api` proxy or job ownership. Test direct API callers as well as
UI flows so neither subtitles nor narration-dependent validation can bypass effective mode rules.

## Risks / Trade-offs

- [Old rendered output contains narration] -> Mode-aware completion and transition tests in both
  directions; never equate output existence with correct audio settings.
- [Unintended TTS calls or missing-key failures] -> Mock synthesis/probing to fail if invoked in
  disabled mode, test a missing ElevenLabs key, and keep optional dependency checks conditional.
- [Different soundtrack duration] -> Frame-based scene allocation and FFmpeg output-duration
  checks using short synthetic local fixtures, without paid provider calls.
- [Concurrent caption/language work] -> Keep effective-subtitle normalization ahead of caption
  options and apply voice-language compatibility only when speech will be generated.

## Migration Plan

Deploy additive settings/API options and all render branches before exposing the form control.
No database migration is necessary because job options are JSON. Old jobs without the new field
remain narrated; new jobs persist the effective choice. Never rewrite existing job options or
an operator's `.env` as a migration. Downgrading requires draining non-narrated queued jobs first,
because an older worker would assume narration inputs exist.

## Coordination: frame rate

`add-frame-rate-option` made the output rate selectable (24/25/30/60, default 30). Compute the frame budget as `round(target_duration * settings.frame_rate)` instead of assuming 30 fps.
