# Codex Prompt (2026-12-06): render, credits, API/web and release verification

You are working on this repository today, in parallel with **OpenCode**, which has its own prompt (`OPENCODE_TODAY_PROMPT.md`). The goal for today: by tomorrow the creator can make professional videos. That means:

- an edited timeline re-renders correctly;
- every video ships with a correct, paste-ready credits file that is visible in the studio;
- the whole project passes its checks.

You own **render, API, database, web and final verification**. OpenCode owns footage sourcing, de-duplication and the licence registry.

## File ownership (avoid edit conflicts)

| You (Codex) may edit | OpenCode may edit | Neither, without asking the user |
|---|---|---|
| `fast_api/pipeline/render.py`, `fingerprints.py`, `workspace.py`, `media_credits.py`, `timeline.py`, `fast_api/app/**`, Alembic migrations, `web/**`, their tests, `README.md`, `fast_api/README.md` | `fast_api/pipeline/broll.py`, `stock_search.py`, `scene_fill.py`, `effects.py`, `local_library.py`, `coverr.py`, `dedupe.py`, `licences.py`, `cli.py`, their tests | `rust_api/`, `laravel_rust_api/`, `.env` |

`fast_api/pipeline/config.py` and `.env.example` are shared. Make small, additive edits only, and re-read the file right before editing. If you need a change in an OpenCode-owned file, don't make it; list it under "Needs from OpenCode" in your report.

## Rules (from AGENTS.md)

- Phase 1: only `fast_api/` and `web/`. `rust_api/` and `laravel_rust_api/` are frozen.
- `web/` talks only to the FastAPI backend, through `web/lib/api.ts` and the `/api` proxy. Business rules live in the specs and `fast_api/`, not only in the frontend.
- Start with `git status --short` and read the current diff of every file before you edit it. There is a lot of uncommitted work from other agents (local library, Coverr, open media, timeline manifest). Build on it. Never revert or reformat unrelated code.
- OpenSpec is the source of truth. Before working on a change, read its `proposal.md`, `design.md`, `specs/**` and `tasks.md`. Tick a task only after its stated verification passes, and add the evidence. If a task can't be met as written, leave it unticked and say why.
- Never read, print, log or commit secrets. Don't commit, don't archive, and don't run git reset or clean.

## Commands (Windows)

- From `fast_api/`: `../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`. For integration tests, add FFmpeg to PATH (`.tools/ffmpeg/ffmpeg-9.1-essentials_build/bin`) and pass `-m "integration or not integration"`.
- From `web/`: `npm test`, `npm run lint`, `npx tsc --noEmit -p .`, `npm run build`, `npx playwright test`.
  - Run vitest from PowerShell with the **uppercase** drive (`E:\DockerProjects\video_maker\web`). Lowercase `e:` gives "failed to find the current suite".
- From the repo root: `openspec validate <change> --strict` and `openspec validate --all --strict`.
- Tests that need Docker (PostgreSQL) need Docker Desktop running. If `docker info` times out, report it as an environment issue; don't skip the test silently.

## Your work, in this order

### A. `add-timeline-manifest`: tasks 1.4 and 1.5 (render fingerprint)

- **1.4:** `timeline_sha256` in the render fingerprint and `timeline.expected_sha256`. An edited manifest re-renders only the render step, unchanged inputs reuse everything, and a legacy run builds a manifest once. (This is the "timeline edits don't trigger a re-render" gap found in an earlier audit.)
- **1.5:** the FFmpeg integration test: swap scene 2's clip in `timeline.json`, resume, and check that only scene 2 changes.

### B. `add-timeline-manifest`: task 2.5 (history, app side)

- Add `DEDUPE_HISTORY_DAYS` (default 30; `0` disables).
- The runner writes a tenant-scoped `history.json` (window, newest 2,000, excluding the current job) and passes `--history` to the CLI. OpenCode implements the `--history` flag (task 2.3); use exactly the format the spec and design define.
- After a successful job, store `media_usage` rows in the `replace_sources` transaction. Migration `0005` already exists (task 2.4 is ticked).
- History must include local library files (`library_file`), so a library clip used in one video is avoided in the next.

### C. `add-timeline-manifest`: tasks 3.3, 4.1–4.4, 5.1 (licences and credits)

- **3.3:** `/api/jobs/{id}/sources` returns `license_id`, `license_version`, `license_name`, `license_url` and `attribution` (file and DB paths; legacy records unchanged). OpenCode adds these fields to source records in task 3.2. If they aren't there yet, build the endpoint so it passes through whatever the record has, and finish the verification once OpenCode reports 3.2 done.
- **4.1:** check each licence registry entry (in OpenCode's `pipeline/licences.py`) against the provider's current licence page and API terms: Pexels, Pixabay, Unsplash, Wikimedia Commons, Internet Archive, Coverr, Mixkit. Record the check date and any differences in the task. Report a needed registry change to OpenCode instead of editing `licences.py` yourself. Known facts:
  - Coverr's licence page (updated 2026-11-04) allows commercial use on every API tier; Demo keys require attribution. The user confirmed this reading on 2026-12-06.
  - User-supplied local files with an unknown licence are allowed but flagged in credits (user decision, 2026-12-05).
- **4.2:** write `output/<stem>.credits.txt` from the render step. Today `app/runner.py` writes it after the job succeeds, through `media_credits.write_media_credits`. Move or unify this so there is exactly one writer and the CLI also produces credits. Keep every existing branch in `media_credits.py`:
  - Coverr: "Video by … on Coverr" or "Video on Coverr";
  - unknown local licence: "Licence unknown — check before publishing" plus the file name;
  - CC attribution;
  - music title and attribution from the `assets/bgm` sidecar;
  - the review notice.
- **4.3:** `GET /api/jobs/{job_id}/credits`. Status codes, tenant checks and the error text must be exactly as the spec says.
- **4.4:** in the studio, add a "Copy credits" button with a "Copied" confirmation (hidden on 404), and show the licence name in the sources table. The fake pipeline writes a credits file. Add component tests and the Playwright test.
- **5.1:** document the manifest, duplicate rules, `DEDUPE_HISTORY_DAYS`, the licence registry and credits in both READMEs, and check that the keys match `.env.example`.

### D. `add-custom-media-uploads` task 9.1

Run the full checks the task lists (pytest with FFmpeg and integration, `npm test`, `npm run lint`, `npx tsc --noEmit -p .`, `npm run build`). Fix real failures in your files; report failures in OpenCode's files to OpenCode.

### E. Final release check (last, after OpenCode reports done)

1. Full `pytest` (integration included, Docker running), `npm test`, `npm run lint`, `npm run build`, `npx playwright test`, `openspec validate --all --strict`.
2. Tick `add-timeline-manifest` 5.3 only if everything passes.
3. One smoke run with the fake/demo pipeline in the studio (`.\run.ps1`, http://localhost:3000): create a job, let it finish, play the video, download it, and copy the credits. Report what you saw.

## Do NOT do

- The human-review tasks: `add-local-footage-library` 4.2, `add-coverr-stock-provider` 5.2, `add-timeline-manifest` 5.2, `add-custom-media-uploads` 9.3. The user does these.
- Archiving or committing anything. Phase 2 work. Changes in OpenCode-owned files.

## Final report (plain English)

- tasks ticked per change, with evidence;
- tasks left open and why;
- results of every check in step E (counts; environment-only failures listed separately);
- **Needs from OpenCode:** anything you needed in OpenCode-owned files;
- any spec conflict and how you handled it;
- a short "ready for tomorrow?" verdict and anything the user must do first.
