# Tasks

## 1. Project scaffolding

- [x] 1.1 Create the directory layout (`pipeline/`, `tests/`, `assets/bgm/`, `assets/fonts/`, `assets/temp/`, `output/`) with `.gitkeep` files and a `.gitignore` excluding `.env`, `assets/temp/*`, `output/*`, `__pycache__`; verify the tree matches design.md
- [x] 1.2 Write `requirements.txt` (`requests`, `python-dotenv`, `edge-tts`, `openai-whisper`, `openai`) and `requirements-dev.txt` (`pytest`); verify `pip install -r requirements.txt -r requirements-dev.txt` succeeds in a fresh venv
- [x] 1.3 Add `.env.example` listing every setting from design.md (keys empty, defaults filled); verify every `Settings` field has an entry
- [x] 1.4 Add `pytest.ini` registering the `integration` marker and excluding it by default; verify `pytest` runs and collects zero tests without error

## 2. Configuration, workspace and media helpers

- [x] 2.1 Implement `pipeline/config.py` (`Settings`, defaults → `.env` → env → CLI precedence) and tests covering precedence and type parsing; verify `pytest tests/test_config.py` passes
- [x] 2.2 Implement secret redaction (logging filter + `redact(text)` helper) with a test proving a configured key never appears in a formatted error; verify test passes
- [x] 2.3 Implement `pipeline/workspace.py` (run dir naming with timestamp + slug, file path accessors, atomic write helper, per-step "done" checks) with tests using `tmp_path`; verify tests pass
- [x] 2.4 Implement `pipeline/media.py` (`ffmpeg_available()`, `has_subtitles_filter()`, `probe_duration()`, `probe_size()`, `run_ffmpeg()` raising with stderr tail) with tests mocking `subprocess.run`; verify tests pass

## 3. Script generation

- [x] 3.1 Implement the script validator (title, non-empty scenes, narration, visual_keyword) returning field-level errors, with tests for valid, missing-field and wrong-type inputs; verify tests pass
- [x] 3.2 Implement the DeepSeek client call (prompt with JSON shape, ~150 wpm word target, language; JSON mode) with retry-on-invalid up to N attempts and missing-key error; test with a mocked client for success, retry-then-success, all-fail and no-key cases; verify tests pass
- [x] 3.3 Save validated output to `script.json` atomically and test the file contents; verify test passes
- [x] 3.4 Scale scene count to duration (5–8 s of narration per scene; 1 scene under 8 s, else at least 2): state the range in the prompt and reject/retry out-of-range responses; test the range table (5/10/15/20/30/60/120 s), prompt wording and retry; verify `pytest tests/test_script_gen.py` passes

## 4. B-roll sourcing

- [x] 4.1 Implement Pexels search + best-file selection by orientation/resolution with tests against recorded JSON fixtures; verify tests pass
- [x] 4.2 Implement Pixabay search + selection with fixture tests; verify tests pass
- [x] 4.3 Implement scene sourcing: provider fallback, keyword fallback chain, duplicate avoidance, no-keys error; test each spec scenario with mocked providers; verify tests pass
- [x] 4.4 Implement streamed download with timeout/retry and write `clips/scene_NN.mp4` + `sources.json`; test with a mocked HTTP response; verify tests pass

## 5. Voiceover

- [x] 5.1 Implement `synthesize()` wrapping edge-tts (voice, rate, pitch) with 3 retries and an unknown-voice error (check against `edge_tts.list_voices()`); test retry and invalid-voice paths with a mocked communicator; verify tests pass
- [x] 5.2 Implement per-scene synthesis, trailing gap, duration probing to `durations.json`, and concat to `audio/voiceover.wav`; test command construction and durations file with mocks; verify tests pass

## 6. Subtitles

- [x] 6.1 Implement word-to-cue chunking (max words, max 3 s, sentence breaks, no overlaps) with tests on fixture word lists including an 18-word sentence; verify tests pass
- [x] 6.2 Implement the SRT writer (timestamp formatting `HH:MM:SS,mmm`) with tests round-tripping a parse; verify tests pass
- [x] 6.3 Implement Whisper transcription (configurable model, language, `word_timestamps=True`) producing `subtitles.srt`; test with a mocked model returning fixture segments; verify tests pass

## 7. Rendering

- [x] 7.1 Implement the per-scene normalise command builder (loop, trim, scale+crop, fps, no audio) for landscape and vertical; unit-test argument contents; verify tests pass
- [x] 7.2 Implement the concat step via the concat demuxer; unit-test list file and command; verify tests pass
- [x] 7.3 Implement BGM selection (specified, random, or none with warning) and the final mix/subtitle command (sidechain ducking, `subtitles` filter with relative path + force_style + fontsdir, H.264/AAC, faststart, `-t` voiceover duration) and output naming; unit-test the filter graph string and no-BGM variant; verify tests pass
- [x] 7.4 Add an integration test (`-m integration`, needs only FFmpeg) that generates tiny `testsrc` clips, a `sine` voiceover and BGM, and a 2-cue SRT, renders both formats, and asserts resolution, codecs, and duration within 0.5 s via ffprobe; verify `pytest -m integration tests/test_render_integration.py` passes
- [ ] 7.5 Render a sample with real speech + music and tune ducking constants and default subtitle style by ear/eye; record the chosen values in `render.py` constants

## 8. Orchestration and CLI

- [x] 8.1 Implement `pipeline/cli.py` argparse (topic, `--duration`, `--format`, `--voice`, `--language`, `--bgm`, `--resume`, `--cleanup`) and `main.py` shim; test argument parsing and override of settings; verify tests pass
- [x] 8.2 Implement preflight (keys, FFmpeg, subtitles filter) reporting all problems at once; test with multiple missing prerequisites; verify tests pass
- [x] 8.3 Implement the step runner with per-step logging, skip-if-done for `--resume`, non-zero exit naming failed step and workspace, `--cleanup`, and final path print; test resume-skips-done-steps and failure exit code with stubbed stages; verify tests pass
- [x] 8.4 Write `README.md`: prerequisites (Python 3.10+, FFmpeg with libass), install, `.env` setup, usage examples (landscape, vertical, resume), workspace contents, licensing/monetisation caveats from design.md; verify each documented command runs as written

## 9. End-to-end verification

- [x] 9.1 Add an opt-in integration test running `python main.py "<topic>" --duration 20` with real keys, asserting an MP4 in `output/` with expected size and duration ≈ voiceover; verify it passes locally
- [ ] 9.2 Manually watch one landscape and one vertical output and confirm footage relevance, audible ducking, readable subtitles in sync; note issues as follow-up changes
- [x] 9.3 Run `openspec validate build-faceless-video-pipeline --strict` and the full `pytest` suite; verify both pass

## Workflow follow-up

- Archive the change with `openspec archive build-faceless-video-pipeline` once review is done, which creates the main specs under `openspec/specs/`.
