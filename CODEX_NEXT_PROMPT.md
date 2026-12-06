# Codex Prompt (next round, after 2026-12-06): open loose ends, then clip review on the app side

**Start this only after you have finished `CODEX_TODAY_PROMPT.md` and given its final report.** If anything from that prompt is still open (`add-timeline-manifest` 1.4, 1.5, 2.5, 3.3, 4.1–4.4, 5.1, `add-custom-media-uploads` 9.1, the release check), finish it first.

You are working in parallel with **OpenCode**, which has `OPENCODE_NEXT_PROMPT.md`. Goal of this round:

- close the small non-human tasks that are still open;
- build the jobs, API and web side of clip review (`openspec/changes/add-clip-review/`), so the creator can swap a bad clip before the final render.

## New code since your last prompt (build on it, don't revert)

Claude added `openspec/changes/add-studio-presets-and-script-review/`, tasks 1.1–4.1 done. Read its design.md. It changed these files:

- **`fast_api/pipeline/script_gen.py`:** `compose_script` was split out of `generate_script`, with the same behaviour.
- **`fast_api/app/schemas.py`:** new `DraftScript`.
- **`fast_api/app/main.py`:** new route `POST /api/scripts/draft`, plus `public_draft` and `sample_draft`.
- **`web/components/studio.tsx`:**
  - presets;
  - an "Advanced settings" `<details>` holding resolution, frame rate, stock search and unmatched visuals;
  - the "Review script first" flow.
- **New files:** `web/components/script-review.tsx`, `web/lib/presets.ts` and CSS in `web/app/controls.css`.
- **Tests:** `tests/api/test_scripts_api.py` and `web/tests/studio.test.tsx`.
- **`web/e2e/studio.spec.ts`:** it now opens "Advanced settings" before using those controls. New Playwright tests that touch frame rate, resolution or stock search must do the same.

## File ownership (avoid edit conflicts)

| You (Codex) may edit | OpenCode may edit | Neither, without asking the user |
|---|---|---|
| `fast_api/pipeline/render.py`, `fingerprints.py`, `workspace.py`, `media_credits.py`, `timeline.py`, `script_gen.py`, `fast_api/app/**`, `tests/fixtures/fake_pipeline.py`, Alembic migrations, `web/**`, `run.ps1`, `README.md`, `fast_api/README.md`, their tests | `fast_api/pipeline/broll.py`, `stock_search.py`, `scene_fill.py`, `effects.py`, `local_library.py`, `coverr.py`, `dedupe.py`, `licences.py`, `cli.py`, `run_pipeline`'s `--stop-before`, provider fixtures, their tests | `rust_api/`, `laravel_rust_api/`, `.env` |

`fast_api/pipeline/config.py` and `.env.example` are shared. Make small, additive edits only, and re-read the file right before editing. If you need a change in an OpenCode-owned file, don't make it; list it under "Needs from OpenCode".

## Rules (from AGENTS.md)

- Phase 1 only. `web/` talks to FastAPI only through `web/lib/api.ts` and the `/api` proxy. Business rules live in the specs and `fast_api/`.
- Start with `git status --short` and read the current diff of each file before editing it. Never revert or reformat unrelated code.
- Tick a task only after its stated verification passes, and add the evidence. If a task can't be met as written, leave it unticked and say why.
- Never read, print, log or commit secrets. Don't commit, don't archive, and don't run git reset or clean.

## Commands (Windows)

- From `fast_api/`: `../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`. Integration tests need FFmpeg on PATH (`.tools/ffmpeg/ffmpeg-9.1-essentials_build/bin`) and `-m "integration or not integration"`.
- From `web/`: `npm test`, `npm run lint`, `npx tsc --noEmit -p .`, `npm run build`, `npx playwright test`.
  - Run vitest from PowerShell with the uppercase `E:\` drive.
  - **Put FFmpeg on PATH before `npx playwright test`.** Without it, `e2e/custom-media.spec.ts` fails at upload probing. That is an environment failure, not a code failure.
- From the repo root: `openspec validate <change> --strict`.

## Part A: small open tasks (do these first)

1. **`add-bilingual-language-support`:**
   - **6.4:** a Playwright demo flow with a Bangla job (make the fake pipeline honour the language if needed).
   - **7.3:** README section on language, Bangla voices, ElevenLabs model needs, `VERIFY_TTS_LANGUAGE`, `SUB_FONT_BN`, font licence.
   - **7.4:** full checks plus `openspec validate`.
   - 7.1 and 7.2 are human/real-key tasks; leave them.
2. **`add-postgres-job-store` 5.1:** `run.ps1` web mode:
   - a `docker info` check with a "Start Docker Desktop" message;
   - `docker compose up -d db`;
   - wait for healthy (≤ 60 s), then start the servers.

   Follow the task text exactly. 6.2 is human.
3. **`add-studio-presets-and-script-review`:** nothing to tick (4.2 is human). Do run its tests as part of your full checks, and report regressions.

## Part B: `add-clip-review` groups 2–4 (app side)

**Gate:** don't start until the first line of `openspec/changes/add-clip-review/tasks.md` reads `<!-- Revised 2026-12-… -->`. The plan is being revised: library = local footage library, candidates from every provider, the licence and dedupe gates, timeline update on swap, and creator-clip scenes not swappable. Re-read every artifact after the gate opens; the revised text wins over this prompt.

**Depends on OpenCode:**
- the `--stop-before render` pause line (task 1.1);
- `candidates.json` (1.3);
- the search and swap-check helpers.

Use exactly the names and the line OpenCode reports. While waiting, you can build the parts that don't depend on them: the job option, the status, the migration, approve, the UI shell, and a fake pipeline that writes `candidates.json` and honours `--stop-before`.

Expected scope, per the current numbering; follow the revised tasks:

- **2.1–2.3 Jobs:**
  - `review_clips` option;
  - the runner adds `--stop-before render` until approved;
  - the `awaiting_review` status, with an Alembic migration if the status column is constrained;
  - cancel from `awaiting_review`;
  - `POST /api/jobs/{id}/approve` (409 unless `awaiting_review`; re-queues and renders only).

  Tenant checks follow the existing job routes.
- **3.1–3.4 Review API:**
  - `GET /api/jobs/{id}/review`;
  - the per-scene clip stream with Range;
  - per-scene search, using OpenCode's helper;
  - library listing, from the local footage library;
  - per-scene swap, using OpenCode's swap check. It writes the clip atomically, keeps the old clip on failure, updates `sources.json` and `timeline.json`, and gives a duplicate error naming the other scene.

  Status codes and error texts must be exactly as the spec says, because they become part of the frozen contract.
- **4.1–4.3 Web:**
  - the "Review clips before render" option (put it near "Review script first", not inside Advanced);
  - the "Needs review" badge and history filter;
  - polling stops on `awaiting_review`;
  - the `ClipReview` panel (scene cards, current clip player, candidate strip, keyword search, library picker with the rights notice, a sticky "Approve & render");
  - component tests;
  - the Playwright demo flow.
- **5.1 README** for clip review, then **5.3** full checks.

## Do NOT do

- Human or real-key tasks:
  - `add-clip-review` 5.2
  - `add-bilingual-language-support` 7.1–7.2
  - `add-postgres-job-store` 6.2
  - `add-studio-presets-and-script-review` 4.2
  - `add-local-footage-library` 4.2
  - `add-coverr-stock-provider` 5.2
  - `add-timeline-manifest` 5.2
  - `add-custom-media-uploads` 9.3
- OpenCode-owned files, Phase 2 work, archiving or committing.

## Final report (plain English)

- tasks ticked per change, with evidence;
- tasks left open and why;
- results of the full checks: `pytest` with integration, `npm test`, `npm run lint`, `npm run build`, `npx playwright test` with FFmpeg on PATH, and `openspec validate --all --strict`. Give counts, with environment-only failures listed separately;
- **Needs from OpenCode;**
- any spec conflict and how you handled it;
- what the user must do next: the human-review list.
