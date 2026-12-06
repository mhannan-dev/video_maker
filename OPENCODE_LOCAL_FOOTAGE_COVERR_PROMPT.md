# OpenCode Prompt: Local Footage Library + Coverr Provider

You are implementing two planned OpenSpec changes in this repository, in this order:

1. `openspec/changes/add-local-footage-library/`: search the creator's own footage under `assets/` before the internet.
2. `openspec/changes/add-coverr-stock-provider/`: add Coverr as an extra online video provider.

The goal: when a video is made, every scene first looks for a matching file anywhere in `assets/`. If nothing matches, it searches the internet. One video can mix local and internet clips.

Each change's `proposal.md`, `specs/**/spec.md`, `design.md` and `tasks.md` define what to build. Read all four files of a change before touching its code. If a spec and the code disagree, the spec wins. If a spec seems wrong, stop and ask; don't silently change behaviour.

## Rules (from AGENTS.md; they are not optional)

- **Phase 1:** edit only `fast_api/` (and `web/` only if a task says so; none does here). Never touch `rust_api/` or `laravel_rust_api/`.
- **Start by protecting existing work.** Run `git status --short` and read the current diffs of the files you'll edit:
  - `fast_api/pipeline/broll.py`, `local_library.py`, `stock_search.py`, `scene_fill.py`, `effects.py`, `config.py` and `media_credits.py`;
  - `fast_api/app/options.py`.

  Another agent's `add-open-media-search-providers` work (Wikimedia Commons / Internet Archive) is also in these files. Build on top of it: keep its providers and their order, and don't revert or reformat unrelated code.
- **Tick a task** (`- [ ]` → `- [x]`) only after its stated verification passes. Add the evidence, for example `(tests/test_local_library.py: 14 passed)`. If a task can't be met as written, leave it unticked and report why.
- **Never** read, print, log or commit secrets from `.env`. New settings go in `.env.example` only.
- Don't commit, don't archive any change, and don't run git reset or clean. The user decides those.
- Keep changes minimal and focused. Each task group lands its own tests and docs.

## How to run tests (Windows, Git Bash)

From `fast_api/`:

```
../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_local_library.py
../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider          # full suite
```

Integration tests need FFmpeg on PATH and the marker flag:

```
PATH="/e/DockerProjects/video_maker/.tools/ffmpeg/ffmpeg-9.1-essentials_build/bin:$PATH" \
  ../.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -m "integration or not integration" <test file>
```

A Docker `docker info` timeout in the full suite is an environment issue, not a code failure. Report it separately.

Validate the changes from the repo root: `openspec validate add-local-footage-library --strict` and `openspec validate add-coverr-stock-provider --strict`.

---

## Part 1: `add-local-footage-library`

Task 1.1 is done: the settings `LOCAL_FOOTAGE_DIR` and `LOCAL_FOOTAGE_MIN_MATCH` exist in `config.py`. A first version of `fast_api/pipeline/local_library.py` exists, but it was written against an older plan. The plan has since changed (user decision, 2026-12-05):

- **The library is the whole `assets/` tree.** The default `LOCAL_FOOTAGE_DIR` is `assets` (task 1.2). The tree is scanned recursively. Skip `assets/temp`, `assets/uploads`, `assets/bgm`, `assets/fonts` and dot-folders, and do not follow symlinks.
- **Every usable video file is eligible**, including files with no JSON record or no licence. Such a file:
  - is matched by its file name;
  - gets `license_id="unknown"`, `attribution="check"` and `license_name` set to the recorded name or "Unknown licence";
  - is credited as "Licence unknown — check before publishing" plus the file name.

  Records with status `pending`, `downloading`, `failed` or `skipped` are still excluded.
- **JSON metadata files** are read in every scanned folder. A record's `filename`/`file` refers to a file in the same folder as its JSON.
- **`library_file`** is the file's path relative to the library root, for example `free-stock-video/x.mp4`.
- **Order on equal match scores:** known licence first, then relative path.

### Fix these bugs in the existing `local_library.py` (an audit found them)

1. **One bad file crashes the whole job.** `_probe_dimensions` calls `media.probe()`, which raises `RuntimeError` on a corrupt or half-downloaded file. That error escapes `load_library` → `search_local` → `broll.source_scene`, which only catches `RequestException`, `ValueError`, `KeyError` and `TypeError`. Catch probe and `OSError` failures per file, skip that file with a warning, and add a test that uses a corrupt file.
2. **The library is reloaded on every search.** `search_local` calls `load_library()` on every call, re-reading all JSON files and the folder for each scene and each keyword tier, and repeating the "Skipped …" warnings. Memoise the scan per process, keyed by `(resolved dir, stock_min_short_side)` and a cheap tree signature, so it rescans only when files change. Log the summary warnings once per scan. `library_fingerprint` must use the same scan.
3. **Old scope:** flat scan only, unlicensed files skipped, default `assets/free-stock-video`. Change these as described above.
4. **Matching on equal scores** doesn't prefer a known licence yet.

Then do the remaining tasks in `add-local-footage-library/tasks.md` in order: 1.2, 2.1–2.3, 3.1–3.6, 4.1. Key points from the design:

- **Copying:** `fetch_visual(clip, target)` copies library files with `shutil.copyfile` (never moves, links or modifies them); otherwise it downloads as before. Use it in `download_visual` and in the fill/cutaway download paths.
- **Search order:**
  - Standard mode: `search_local` comes first for video tiers in `broll._scene_providers`, and is allowed through the keyless-provider guard in `source_scene`.
  - Intelligent mode: put it first in `stock_search.intelligent_candidates`.
  - Fill clips and cutaways: library matches come first in `scene_fill._searched_candidates` and `effects.source_cutaways`.
  - `effects.public_cutaway` already allows `local` and `mixkit`. Check that the providers of library entries are allowed.
- **Fingerprint:** add `library_fingerprint(settings)` to `stock_search.broll_settings`, so resume re-sources footage after the library changes.
- **Credits:** `media_credits.credits_text` adds the unknown-licence wording.
- **Integration test (4.1):** use a temporary fixture library folder, not the real `assets/`, and no stock API keys. Check that every scene uses library footage, that one scene can be local while another is online (mock the online provider), and that the library files are byte-identical afterwards.
- Leave 4.2 (human review) unticked; the user does it.

---

## Part 2: `add-coverr-stock-provider` (the plan was REVISED on 2026-12-06; re-read all four files)

The plan grew from "a video provider in broll.py" into a modular Coverr pipeline. Read the current `proposal.md`, `spec.md`, `design.md` and `tasks.md` again before continuing. If you started from the older version, reconcile your code with it. The main differences:

- **Module:** all client code lives in the new `fast_api/pipeline/coverr.py`: `CoverrClient` with `search_videos` and `search_audios`, the shared budget, 429 handling and URL-free errors. `broll.search_coverr` is only a thin wrapper that maps `CoverrVideo` to `Visual`. Move any client logic already written in `broll.py` into the module.
- **No download ping:** the docs say downloading through `mp4_download` registers the download and "no additional action is required", and every ping costs rate-limit budget. Remove any `PATCH /videos/:id/stats/downloads` call.
- **Music:** `GET /audios` with the `is_premium:false` filter. Use `masterDownload`, else `previewDownload`. Saved tracks go to `assets/bgm` with the music-library sidecar (`source: coverr`, attribution required).
- **Images:** Coverr has **no** image endpoint. `--type image` is rejected with a clear message and makes no request.
- **Command-line tool:** `python -m pipeline.coverr search|download` with `--type`, `--query`, `--orientation`, `--genre`, `--limit` (at most 10) and `--dry-run`. Saved videos go to `assets/free-stock-video/coverr/`, with records in `coverr-videos.json` in the local-library shape, so the local library finds them.
- **Auth:** the `x-api-key` header only, never the `api_key` query parameter. Errors and logs must never contain the key, a URL or `token=`.
- **Size cap:** `broll.download(..., max_bytes=None)`; Coverr passes 500 MB for video and 200 MB for audio.
- **Task numbering changed:** follow the current `tasks.md`. Tasks 1.1 (licence) and 5.2 (live check) are the user's.

Coverr facts (api.coverr.co/docs, read 2026-12-05/06) are in the design's Context section. Don't make live API calls in tests; mock all HTTP.

---

## Final report

When you stop, report the following (short, in plain English):

- tasks ticked per change, with the test evidence;
- tasks left open and why (at least `add-local-footage-library` 4.2, and `add-coverr-stock-provider` 1.1 and 5.2);
- full-suite pass/fail counts, and any failures you believe are environmental;
- any place where you had to deviate from a spec or design, or where you found a spec problem.
