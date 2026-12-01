Continue the OpenSpec change `build-faceless-video-pipeline` in this repo. Most of it is built: tasks 1.1–8.3, 7.4 and 9.3 are ticked in `openspec/changes/build-faceless-video-pipeline/tasks.md`, and `pytest` reports 67 passed, 3 deselected. Your job is the remaining open tasks: **8.4, 7.5, 9.1** (in that order). Task 9.2 is a manual human review — do not tick it.

Re-read `tasks.md`, `design.md` and the specs under `openspec/changes/build-faceless-video-pipeline/specs/` before starting. They are the source of truth.

## Environment facts

- Use the existing venv: `.venv\Scripts\python.exe` (Windows dev machine; PowerShell).
- FFmpeg is NOT on PATH. A local build is at `.tools\ffmpeg\ffmpeg-9.1-essentials_build\bin\`. For this session, prepend it to PATH:
  `$env:PATH = "$PWD\.tools\ffmpeg\ffmpeg-9.1-essentials_build\bin;$env:PATH"`
  Do not hard-code this path into the pipeline code. Mention it in README as one install option.
- `.env` does not exist yet and `assets/bgm/` is empty. Real API keys must come from the user.

## Task 8.4 — README verification

`README.md` already exists. Do not rewrite it from scratch; check it against task 8.4:
- Covers prerequisites (Python 3.10+, FFmpeg with libass/`subtitles` filter), install, `.env` setup (pointing to `.env.example`), usage examples for landscape, `--format vertical`, `--resume`, `--cleanup`, what each run's workspace contains, and the licensing/monetisation caveats in design.md (Risks section).
- Actually run every command it documents that does not need API keys (venv creation, `pip install`, `python main.py --help`, `pytest`, `pytest -m integration tests/test_render_integration.py`). Fix any command or flag that doesn't match the real CLI in `pipeline/cli.py`.
- Add a short "Troubleshooting" section: FFmpeg not found, `subtitles` filter missing, Whisper first-run model download, missing API keys.
- Tick 8.4 only when every documented offline command runs as written.

## Task 7.5 — Tune ducking and subtitle style

This needs real speech and music, but not API keys:
- If `assets/bgm/` has no audio file, stop this task and ask the user to add a royalty-free track (YouTube Audio Library or Pixabay Music). Do not download music yourself.
- Generate real speech with `edge-tts` (no key needed) for 2–3 sentences, make a matching SRT through the pipeline's own subtitles step, and render a ~15 s sample with `testsrc` or any local clip, in both landscape and vertical.
- Use ffmpeg `volumedetect`/`ebur128` on the output to check that music is at least ~10 dB quieter during speech than in gaps, and that speech peaks don't clip. Adjust the sidechain constants (threshold, ratio, attack, release, BGM base volume) in `render.py` until it does.
- Pick default subtitle styling: bold sans font, white text, black outline ~2–3, bottom-centre, size readable on phone in vertical (larger than landscape). Keep values as named constants at the top of `render.py`.
- Save the sample renders to `output/samples/` and list their paths in your report so a human can watch them. Leave 7.5 unticked; a human confirms by ear/eye and ticks it.
- All existing tests must still pass after constant changes; update unit tests that assert exact filter strings.

## Task 9.1 — End-to-end test

`tests/test_pipeline_integration.py` already exists and skips without `RUN_PIPELINE_E2E=1`, credentials, and FFmpeg. Review it against task 9.1: it must run `python main.py "<topic>" --duration 20`, then assert an MP4 appears in `output/`, resolution is 1920×1080, codecs are H.264/AAC, and duration matches `audio/voiceover.wav` within 0.5 s.
- If `.env` with real keys is not present, do not fake it. Make sure the test is correct and skips cleanly, document in README how to run it (`$env:RUN_PIPELINE_E2E=1; pytest -m integration tests/test_pipeline_integration.py`), and leave 9.1 unticked with a note that it needs the user's keys.
- If keys are present, run it, and tick 9.1 only if it passes.

## Rules

- Do not edit anything under `openspec/` except ticking checkboxes in `tasks.md`.
- Never print or commit API keys. Never create `.env` with made-up values.
- Run the full `pytest` suite at the end; it must stay green.
- If a spec scenario can't be met, don't silently change behaviour — report it with a suggested spec change.

## Final report

- Which of 8.4 / 7.5 / 9.1 are ticked, and why any are not
- Final `pytest` and `pytest -m integration` output (last lines)
- Chosen ducking and subtitle constants, with measured dB values
- Paths to the sample renders for human review
- What the user must do next (add `.env` keys, add BGM, run the e2e test, watch samples, then run `openspec archive build-faceless-video-pipeline`)
