You are implementing a new Python project in this repository: an automated faceless video pipeline. The plan has already been written and reviewed using OpenSpec (spec-driven development). Your job is to build exactly what the plan describes.

## Read these first (source of truth)

1. `openspec/changes/build-faceless-video-pipeline/proposal.md` — scope, assumptions, what is out of scope
2. `openspec/changes/build-faceless-video-pipeline/specs/*/spec.md` — 6 capability specs; every `#### Scenario` is an acceptance test
3. `openspec/changes/build-faceless-video-pipeline/design.md` — package layout, workspace file contract, FFmpeg passes, config keys
4. `openspec/changes/build-faceless-video-pipeline/tasks.md` — the ordered checklist you will execute
5. `automated_faceless_video_pipeline_blueprint.md` — original background only; where it conflicts with the files above, the OpenSpec files win

## How to work

- Work through `tasks.md` in order, group by group. Do not skip ahead.
- After finishing each task, change its `- [ ]` to `- [x]` in `tasks.md`. Only tick a task once its stated verification passes.
- Each task names how to verify it (usually a pytest file). Run it. Write the tests in the same group as the code, not at the end.
- After each numbered group, run the full `pytest` suite and make sure it is green before starting the next group.
- Follow the design's module layout (`pipeline/config.py`, `workspace.py`, `script_gen.py`, `broll.py`, `tts.py`, `subtitles.py`, `render.py`, `media.py`, `cli.py`, plus a thin `main.py`).

## Constraints

- Python 3.10+. Must run on Windows 11 (the dev machine) and on Linux/macOS without changes: use `pathlib`, pass subprocess args as lists, never `shell=True`.
- Unit tests must run offline: no API keys, no network, no FFmpeg, no Whisper model. Mock `requests`, the OpenAI client, `edge_tts`, `whisper`, and `subprocess.run`.
- Tests that need real FFmpeg or real API keys must be marked `@pytest.mark.integration` and are excluded by default.
- DeepSeek is called through the `openai` SDK with `base_url="https://api.deepseek.com"`, model `deepseek-chat`, JSON mode.
- Never print, log, or commit secrets. Only `.env.example` (with empty keys) goes in the repo; `.env` is gitignored. Implement the redaction described in design.md.
- For the FFmpeg `subtitles` filter, use the relative-path approach from design.md (run FFmpeg with `cwd` set to the workspace) to avoid Windows drive-letter escaping problems.
- Do not add dependencies beyond those in design.md without stating why in your final report.
- Do not edit anything under `openspec/` except ticking checkboxes in `tasks.md`.

## When the plan is wrong or unclear

If a spec scenario cannot be met as written, or the design conflicts with a spec, do not silently change the behavior. Implement the closest faithful version, leave the task unticked, and list the conflict in your final report with a suggested spec change.

## Tasks you cannot finish here

Tasks 7.5, 9.1 and 9.2 need real API keys, real audio listening, or human viewing. If you cannot run them, leave them unticked and say so. Do everything else.

## Final report

When done, report:
- Which tasks are ticked and which are not, and why
- Output of the final `pytest` run (and `pytest -m integration` if FFmpeg was available)
- Any spec/design conflicts you hit, and any added dependencies
- Exact commands the user should run next: create venv, install requirements, fill `.env`, add BGM to `assets/bgm/`, run `python main.py "how volcanoes form"`
