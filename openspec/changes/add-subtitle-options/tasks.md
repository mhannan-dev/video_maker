# Tasks

## 1. Baseline

- [x] 1.1 Confirm the working tree's `subtitles_enabled` support (settings, `--no-subtitles`, `CreateJob`, runner flag, skipped step, `null` filter, form select) is committed and `fast_api/tests/test_subtitle_options.py` passes; if it isn't committed, stop and report instead of re-implementing it.

## 2. Settings and CLI

- [x] 2.1 Add `sub_style`, `sub_position`, `sub_size`, `sub_text_color`, `sub_highlight_color` and `burn_subtitles` to `Settings`, with validation that names each setting; verify config tests for defaults, every allowed value, and invalid values.
- [x] 2.2 Add the CLI flags (`--subtitle-style`, `--subtitle-position`, `--subtitle-size`, `--subtitle-color`, `--subtitle-highlight-color`, `--subtitle-words`, `--no-burn-subtitles`) with `choices`/range checks and map them in `settings_overrides`; verify CLI tests for each flag and for out-of-range words.
- [x] 2.3 Add the new keys, commented out, to `.env.example`; verify the `.env.example` fields test passes.

## 3. Word timestamps

- [x] 3.1 Make `transcribe` write `words.json` (`max_words` plus the filtered words) alongside `subtitles.srt`; verify with a stubbed Whisper result that both files are written and that `words.json` uses the same filtering as `chunk_words`.

## 4. Caption building at render

- [x] 4.1 Implement one style helper that builds `force_style` from settings (position, size, colour, outline vs box); verify the default settings produce exactly the current `subtitle_filter` string, and test each position, size, colour and the box style.
- [x] 4.2 Implement cue selection: copy `subtitles.srt` by default, re-chunk from `words.json` when the words value differs, and fall back with a warning when `words.json` is missing; verify tests for all three paths and the warning text.
- [x] 4.3 Implement the highlight ASS writer (header with matching scale, one event per word interval with the active word coloured, escaping); verify tests for event count, timing, the coloured word, escaping, and Bangla text passing through.
- [x] 4.4 Wire burn-in: use the `null` filter when `burn_subtitles=false` or subtitles are off, the SRT filter for outline/box, and the ASS filter for highlight; verify mix-command tests for each case.

## 5. SRT deliverable and resume

- [x] 5.1 Write `output/<stem>.srt` atomically whenever subtitles are enabled, add `Workspace.output_srt`, and make `done("render")` require it when subtitles are enabled; verify tests for writing, file-only mode, subtitles off (no SRT), and re-render when the SRT is missing.

## 6. API and web

- [ ] 6.1 Add the optional caption fields to `CreateJob` and pass present fields from `runner.command_for` on every attempt; verify API tests for valid values, `422` on invalid values, and runner tests that default and legacy jobs produce the current command.
- [ ] 6.2 Add `GET /api/jobs/{id}/subtitles` and the `captions` block in `/api/options`; verify API tests for download headers, `404` with no SRT, `404` for an unknown job, and the options contents.
- [ ] 6.3 Replace the form's subtitles select with the Subtitles section (conditional controls, highlight colour only for highlight, only non-default fields sent), add the poster caption preview, and add Download SRT plus a settings line on job detail; verify component tests for each `web-ui` scenario and `npm run build`.

## 7. Documentation and verification

- [ ] 7.1 Document the caption options, their `.env` keys and CLI flags, the SRT file, and the fallback for old workspaces in `README.md`; verify the documented commands run as written.
- [ ] 7.2 Run the full backend `pytest` and frontend `npm test`, `npm run lint`, `npm run build`; verify all pass.
- [ ] 7.3 Render three short real videos (landscape outline bottom, vertical highlight middle large, landscape box top with file-only delivery) and check readability, highlight timing and the SRT import into a player (human review).
- [ ] 7.4 Run `openspec validate add-subtitle-options --strict`; verify it passes.

## Workflow follow-up

- Archive after `build-faceless-video-pipeline` and `add-web-ui`.
- `add-data-graphics` must read the caption position for its overlay zones. `add-saas-auth-tenancy` must scope `GET /api/jobs/{id}/subtitles`.
