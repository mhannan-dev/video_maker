# OpenCode Prompt (2026-12-06): sourcing, de-duplication and licence gating

You are working on this repository today, in parallel with **Codex**, which has its own prompt (`CODEX_TODAY_PROMPT.md`). The goal for today: by tomorrow the creator can make professional videos. That means:

- footage is never repeated across videos;
- every clip has a correct, permitted licence;
- the full test suite is green.

You own the **footage sourcing** side. Codex owns render, API, database, web and final verification.

## File ownership (avoid edit conflicts)

| You (OpenCode) may edit | Codex may edit | Neither, without asking the user |
|---|---|---|
| `fast_api/pipeline/broll.py`, `stock_search.py`, `scene_fill.py`, `effects.py`, `local_library.py`, `coverr.py`, new `dedupe.py`, new `licences.py`, `cli.py` (only the `--history` flag), their tests | `fast_api/pipeline/render.py`, `fingerprints.py`, `workspace.py`, `media_credits.py`, `timeline.py`, `fast_api/app/**`, Alembic migrations, `web/**`, their tests | `rust_api/`, `laravel_rust_api/`, `.env` |

`fast_api/pipeline/config.py` and `.env.example` are shared. Make small, additive edits only, and re-read the file right before editing. If you need a change in a Codex-owned file, don't make it. Write it down under "Needs from Codex" in your final report.

## Rules (from AGENTS.md)

- Phase 1: only `fast_api/` (and `web/`, but that is Codex's today). `rust_api/` and `laravel_rust_api/` are frozen.
- Start with `git status --short` and read the current diff of every file before you edit it. Other agents' uncommitted work is in these files: local library, Coverr, open-media. Build on it. Never revert or reformat unrelated code.
- OpenSpec is the source of truth. Before working on a change, read its `proposal.md`, `design.md`, `specs/**` and `tasks.md`. Tick a task only after its stated verification passes, and add the evidence (for example `(tests/test_dedupe.py: 12 passed)`). If a task can't be met as written, leave it unticked and say why.
- Never read, print, log or commit secrets. Don't commit, don't archive, and don't run git reset or clean.
- Mock all HTTP in tests. No live API calls, except where a task explicitly says otherwise.

## Commands (Windows, Git Bash)

From `fast_api/`:
```
../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider <test files>
PATH="/e/DockerProjects/video_maker/.tools/ffmpeg/ffmpeg-9.1-essentials_build/bin:$PATH" \
  ../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -m "integration or not integration" <test files>
```
From the repo root: `openspec validate <change> --strict`.

## Your work, in this order

### A. Finish `add-open-media-search-providers` (tasks 2.1–2.4, 3.1)

The Commons and Archive providers are already wired into the provider lists. The video order is local → pexels → pixabay → coverr → commons → archive. Most of what these tasks need is verification:

- add or extend tests for standard-mode order and photo-after-video;
- intelligent pooling with minimum resolution and failed-download fallback;
- source records and credits fields for each provider, plus legacy records (credits rendering itself is in `media_credits.py`, which belongs to Codex; only test it, and report anything missing);
- safe continuation on API failure with no URLs in logs.

Fix gaps only in the files you own. For 3.1, run the full pytest suite and record the counts.

### B. `add-timeline-manifest`: group 2 (near-duplicate detection) — tasks 2.1, 2.2, 2.3

- **2.1:** new `pipeline/dedupe.py`: three-frame dHash signatures, with the matching rules in the spec.
- **2.2:** use the signatures in standard, intelligent, fill and cutaway sourcing:
  - reject in-job duplicates;
  - prefilter by provider id against job + history;
  - least-recently-used reuse marked `repeated` as a last resort;
  - an unreadable clip counts as unusable.

  **Local library files** (`library_file` set) must be de-duplicated too. The same library file used in a recent video counts as history. This matters: the library is searched first, so without it the same clips would repeat in every video.
- **2.3:** CLI `--history <file>` (missing → continue; invalid → warning and continue).
- **2.5 belongs to Codex.** The runner writes `history.json` and passes `--history`. Agree on the history file format exactly as the spec and design define it, and don't invent fields.

### C. `add-timeline-manifest`: group 3 (licence registry) — tasks 3.1, 3.2

- **3.1:** new `pipeline/licences.py` with `REGISTRY`, `REGISTRY_VERSION` and `allowed()`. Include an entry for **every provider that can appear in a source record today**: `pexels`, `pixabay`, `unsplash`, `wikimedia`, `archive`, `coverr`, `mixkit`, `local`, `user`, `generated`, `replicate`. Take each provider's obligations from the existing code and change docs:
  - Coverr: attribution required;
  - Commons/Archive: the per-item CC/PD allowlist;
  - Unsplash: download ping.
- **Important (user decision, 2026-12-05):** local library files with no licence record or an unrecognised licence **are allowed**. Their source record says the licence is unknown, and credits say "Licence unknown — check before publishing" (see `openspec/changes/add-local-footage-library/`). The registry must allow them with that obligation. It must not block them. "Unknown providers are not allowed" in the timeline spec means provider names missing from the registry, not local files with an unknown licence. If you read the spec differently, stop and report the conflict; don't silently drop local files.
- **3.2:** gate provider and cutaway selection on `allowed()`, move the Unsplash ping behind the registry obligations (behaviour unchanged), and put the licence fields on every source record. The existing Unsplash, Coverr and local-library tests must keep passing.
- Task 4.1 (checking each registry entry against the live licence pages) belongs to Codex.

### D. `refactor-broll-inputs-fingerprint` task 4.2 (manual resume check)

Follow the task text exactly. Copy one finished workspace from `assets/temp/` to a scratch folder first, and **never modify the original**. Record the result in the task.

## Do NOT do

- The human-review tasks: `add-local-footage-library` 4.2, `add-coverr-stock-provider` 5.2, `add-timeline-manifest` 5.2, `add-custom-media-uploads` 9.3. The user does these.
- Archiving or committing anything.

## Final report (plain English)

- tasks ticked per change, with test evidence;
- tasks left open and why;
- full-suite pass/fail counts, with environment-only failures (for example a Docker `docker info` timeout) listed separately;
- **Needs from Codex:** anything you needed in a Codex-owned file;
- any spec conflict you found and how you handled it.
