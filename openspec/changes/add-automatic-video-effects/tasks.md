# Tasks

## 1. Settings and editorial inputs
- [x] 1.1 Add validated off/subtle settings, CLI flag, effects preflight and optional key-text/cutaway script fields; document defaults and verify config/CLI/script unit tests.

## 2. Related footage and safe resume
- [x] 2.1 Implement bounded distinct cutaway sourcing, public provenance and B-roll completion fingerprints; verify mocked success, missing/failed footage, missing files and mode-changing resume tests.

## 3. Rendering
- [x] 3.1 Implement subtle motion, duration-preserving fades, safe animated Bangla/English key text, timed cutaways and render fingerprints; verify command/text tests and real FFmpeg integration across fps/canvases and caption/audio modes.

## 4. API and studio
- [x] 4.1 Persist and expose effects modes, worker flags, options and owned cutaway credits; verify API validation/default/legacy/ownership tests and fake-pipeline compatibility.
- [x] 4.2 Add Off/Subtle studio control defaulting to Subtle, job mode and cutaway credits; verify component payload/default/legacy/credits tests and document the user-facing behavior.

## 5. Integrated verification
- [x] 5.1 Verify full pytest, web tests/lint/build, isolated Playwright effects creation flow and all strict OpenSpec validation pass; report environmental or external-provider limits.
- [ ] 5.2 Render an offline demonstration using retained real footage, narration and Bangla/English key phrases; inspect representative effect frames and record rates/durations/render timing in verification notes.

## Workflow follow-up
- No archive or commit unless explicitly requested. Human subjective review can happen later.
