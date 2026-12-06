# OpenCode Prompt (next round, after 2026-12-06): clip review, pipeline side

**Start this only after you have finished `OPENCODE_TODAY_PROMPT.md` and given its final report.** If anything from that prompt is still open (`add-timeline-manifest` 2.1–2.3, 3.1–3.2, `refactor-broll-inputs-fingerprint` 4.2), finish it first. This round builds on the dedupe signatures and the licence registry.

You are working in parallel with **Codex**, which has `CODEX_NEXT_PROMPT.md`. Goal of this round: the creator can check each scene's clip and swap a bad one **before** the final render (`openspec/changes/add-clip-review/`). You own the pipeline side; Codex owns jobs, API and web.

## Gate: wait for the revised plan

`add-clip-review` was written before the local footage library, Coverr/Commons/Archive, the timeline manifest, dedupe and the licence registry existed. It is being revised. **Don't start group 1 until the first line of `openspec/changes/add-clip-review/tasks.md` reads `<!-- Revised 2026-12-… -->`.** Until then, re-read `proposal.md`, `design.md`, `specs/**` and `tasks.md` so you are ready. If the gate never opens, report that and stop. Don't revise the plan yourself.

The revision is expected to change at least these things (check the final text, which wins):

- **Library:** "My library" uses the local footage library (`pipeline/local_library.py`, the whole `assets/` tree). There is no separate `assets/library/` folder.
- **Candidates:** they come from every video provider in the current order (local → pexels → pixabay → coverr → commons → archive), not only Pexels/Pixabay. Local candidates have no remote thumbnail.
- **Swapped clips** pass the same licence gate (`licences.allowed()`) and dedupe signature checks as sourced clips. They update `timeline.json`, so the render fingerprint (timeline task 1.4) re-renders correctly.
- **Creator clips:** scenes with a creator clip (`custom_media.json`) are shown but not swappable.

## File ownership (avoid edit conflicts)

| You (OpenCode) may edit | Codex may edit | Neither, without asking the user |
|---|---|---|
| `fast_api/pipeline/broll.py`, `stock_search.py`, `scene_fill.py`, `effects.py`, `local_library.py`, `coverr.py`, `dedupe.py`, `licences.py`, `cli.py`, `pipeline/__init__`/`run_pipeline` (`--stop-before`), their tests, `tests/fixtures/*.json` provider fixtures | `fast_api/pipeline/render.py`, `fingerprints.py`, `workspace.py`, `media_credits.py`, `timeline.py`, `script_gen.py`, `fast_api/app/**`, `tests/fixtures/fake_pipeline.py`, Alembic migrations, `web/**`, READMEs, their tests | `rust_api/`, `laravel_rust_api/`, `.env` |

- `workspace.py` belongs to Codex. If you need `Workspace.candidates`, ask for it under "Needs from Codex" in your report, or use the exact name the revised design gives, after Codex has added it.
- `fast_api/pipeline/config.py` and `.env.example` are shared. Make small, additive edits only, and re-read the file right before editing.

## Rules (from AGENTS.md)

- Phase 1 only (`fast_api/`, `web/`). `rust_api/` and `laravel_rust_api/` are frozen.
- Start with `git status --short` and read the current diff of each file before editing it. Other agents' uncommitted work is in the tree. Build on it; never revert or reformat unrelated code.
- OpenSpec is the source of truth. Tick a task only after its stated verification passes, and add the evidence, for example `(tests/test_broll.py: 85 passed)`. If a task can't be met as written, leave it unticked and say why.
- Mock all HTTP in tests. No live API calls.
- Never read, print, log or commit secrets. Don't commit, don't archive, and don't run git reset or clean.

## Commands (Windows, Git Bash)

From `fast_api/`:
```
../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <test files>
PATH="/e/DockerProjects/video_maker/.tools/ffmpeg/ffmpeg-9.1-essentials_build/bin:$PATH" \
  ../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -m "integration or not integration" <test files>
```
From the repo root: `openspec validate add-clip-review --strict`.

## Your work: `add-clip-review` group 1 (pipeline)

Use the task numbers and text from the revised `tasks.md`. In the current numbering, that is:

1. **1.1 `--stop-before render`:** add it to the CLI and `run_pipeline`.
   - Print the exact pause line in the log contract test.
   - The paused run exits 0 with no video.
   - A later run without the flag renders only.
   - Codex's runner parses this line, so don't change its text after you report it.
2. **1.2 Candidate fields:** add `thumbnail_url`, `preview_url` and `duration` on `Visual` for every video provider that returns them. Local entries leave them empty, or use the revised design's local preview rule. Update the fixtures and add a variant without these fields.
3. **1.3 `candidates.json`:** `source_scene` returns the chosen clip plus its ranked alternatives, and `source_broll` writes `candidates.json` atomically.
   - At most 6 per scene, chosen clip first.
   - **No extra provider calls:** reuse the results already fetched.
   - Candidates that fail the licence gate, or that duplicate a clip in the job or the history, are left out.
4. **Search helper for the review API:** a pure function Codex can call from `POST …/scenes/{n}/search`. It runs one keyword across the provider order with the job's format and resolution, applies licence and dedupe, and returns ≤ 12 candidates. Give it a stable signature and docstring, and list it in your report.
   - **If the revised tasks don't list this helper:** don't build it. Ask under "Needs from Codex / plan".
5. **Swap check helper:** a function that validates a replacement clip file (probe, minimum resolution, dedupe signature against the other scenes) and returns the new source record with licence fields. Codex's swap route calls it. The same caveat as step 4 applies.

## Do NOT do

- Any human-review task:
  - `add-clip-review` 5.2
  - `add-local-footage-library` 4.2
  - `add-coverr-stock-provider` 5.2
  - `add-timeline-manifest` 5.2
  - `add-custom-media-uploads` 9.3
  - `add-studio-presets-and-script-review` 4.2
- Files Codex owns, archiving or committing anything.

## Final report (plain English)

- tasks ticked, with test evidence;
- tasks left open and why;
- full `pytest` pass/fail counts, with environment-only failures listed separately;
- **The exact pause line, helper names and signatures** Codex must use;
- **Needs from Codex:** anything you needed in a Codex-owned file;
- any spec conflict and how you handled it.
