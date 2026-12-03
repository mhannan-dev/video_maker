# Tasks

## 1. Settings and effective audio options

- [x] 1.1 Add `voiceover_enabled` with a true installation default, strict-enough existing boolean
  validation and CLI `--voiceover`/`--no-voiceover` overrides; normalize subtitles off when narration
  is off. Verify settings/env/CLI precedence, contradictory subtitle input and unchanged narrated
  defaults with focused config/CLI tests; add only a non-secret `.env.example` setting.
- [x] 1.2 Make preflight conditional on effective narration/subtitle modes; verify narration-off
  runs do not require ElevenLabs credentials, voice validation, Whisper or libass, while general
  FFmpeg/ffprobe, script/media keys and selected BGM validation remain required.

## 2. Non-narrated timing and rendering

- [x] 2.1 Generate atomic, positive, frame-based scene timings from target duration in disabled mode;
  verify total duration within one frame, uneven scene counts, impossible allocations, and no reads
  or probes of speech artifacts. Document the timing rule with the focused tests.
- [x] 2.2 Add BGM-only and silent FFmpeg branches while retaining existing narrated branches; verify
  input/stream mappings, no source-clip audio, no speech ducking without narration, configured music
  volume, no audio stream for silent output, and unchanged narrated mixing using render tests.
- [x] 2.3 Skip TTS/transcription with recognized progress messages and pass generated timing to render;
  verify neither disabled stage is invoked, missing voiceover/SRT files are harmless, no old speech
  artifact enters output, and worker-visible statuses are skipped.
- [x] 2.4 Add mode-aware timing/completion fingerprints using public render options only; verify
  interrupted resumes, legacy narrated jobs, both mode transitions, stale-output invalidation,
  atomic completion and reuse of script/footage without treating generated timings as measured speech.
- [x] 2.5 Document CLI music-only and silent examples under `fast_api/`, including the subtitle
  dependency and legacy/resume behavior; verify commands with temporary synthetic local media.

## 3. API and worker integration

- [x] 3.1 Extend CreateJob and persisted job options with the resolved narration flag and normalized
  subtitles; verify explicit/default/null inputs, `422` invalid fields, saved mode in job responses,
  unchanged CSRF/tenancy, and skipped narration-specific validation only in disabled mode.
- [x] 3.2 Pass an explicit narration mode from the worker to the CLI, treating missing persisted
  values as true; update fake-pipeline fixtures and verify create/cancel/resume and old job options
  remain correct even after installation defaults change.
- [x] 3.3 Add the options default and conditional status metadata, including separate general FFmpeg
  and optional subtitle capability readiness; verify response contracts, mode-specific setup hints
  and existing options/status compatibility. Document the additive API fields under `fast_api/`.

## 4. Studio controls

- [x] 4.1 Add the Voiceover toggle and TypeScript options, hide/disable narration controls when off,
  automatically disable subtitles and leave them off on re-enable; verify default/legacy behavior,
  submitted payloads and independent BGM choice with component tests.
- [x] 4.2 Make setup hints, BGM labels, caption preview and job-detail/progress copy reflect the mode;
  verify music-only/silent/narrated UI states and legacy job display, and document the workflow
  under `web/` without changing unrelated studio behavior.

## 5. Integration verification

- [x] 5.1 Run full backend `pytest` and focused FFmpeg integration tests with short generated fixtures;
  verify narrated, BGM-only and silent MP4 stream metadata/duration, skip behavior and mode-changing
  resume without real provider calls; report unavailable FFmpeg checks instead of marking them passed.
- [x] 5.2 Run web `npm test`, `npm run lint`, `npm run build` and the relevant Playwright create/detail
  flows; verify narration-off submission, subtitle lockout, music independence and ordinary narration.
- [x] 5.3 Run `openspec validate add-optional-voiceover --strict` and `openspec validate --all --strict`;
  verify the implemented audio-mode contract remains coherent with the in-flight caption and
  bilingual plans without checking off their unrelated tasks.

## Workflow follow-up

Verification on 2026-12-03:

- Backend `pytest -q`: 253 passed, 13 integration tests deselected. API fixtures now use a
  temporary file-backed SQLite database so concurrent request/worker sessions do not share
  one transaction connection.
- `pytest tests/test_render_integration.py -m integration -k audio_modes -q`: 3 passed,
  using local FFmpeg/ffprobe and generated fixtures for narrated, music-only and silent output.
  Existing CLI tests also passed for stage skipping, interrupted resumes and both mode transitions.
- Web `npm test -- --pool=threads --maxWorkers=1`: 53 passed; `npm run lint` and
  `npm run build` passed.
- Playwright `studio.spec.ts`: 4 passed, including playback/download, ordinary narration,
  silent creation, subtitle lockout/reset and independent music selection. Because the local
  studio occupied ports 3000/8000, these ran from a temporary frontend copy with the same
  source and dependencies on ports 3101/8101, against an isolated SQLite database/data root.
  Temporary test tooling lives under ignored `.tools/`; no live providers were called.
- Targeted and all-change strict OpenSpec validation passed (19 changes).

- Keep `rust_api/` and `laravel_rust_api/` frozen; do not rewrite the pipeline or edit an existing `.env`.
- Commit or archive only after the user explicitly asks. Retain the normal workspace authorization
  and the default-off subtitle choice already requested for new web/API videos.
