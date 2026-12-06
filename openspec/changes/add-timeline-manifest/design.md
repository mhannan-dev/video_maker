# Design

## Context

- **How render works today.** `render.render_video` reads several inputs: `durations.json`, the clip paths `clips/scene_NN.mp4`, cutaways (`effects.selected_cutaway`), key text (`effects.write_key_text`), the BGM (`select_bgm`, chosen at render time), captions (`prepare_captions`) and settings. After `add-render-quality-checks`, it also reads the fill plan and framing. Nothing records the combined result.
- **Duplicate checks today.** These live in `broll.source_broll` and `source_scene`, and only compare `(provider, video_id)` through the `used` set within a single run. Cutaways have their own loop in `effects.source_cutaways`.
- **Licences today.** Only `broll.LICENSE_URLS` exists. The Unsplash download ping already exists (`broll`, `download_location`) but is not tied to any licence record.
- **Database.** Jobs carry `workspace_id`, which is nullable for imported CLI runs. `job_sources` holds one row per scene, with `ondelete=CASCADE` from `jobs`. Migrations live in `fast_api/app/migrations/versions`; `add-visual-fallbacks` owns `0003_add_source_kind`, and `0004_add_ai_source_metadata` is already in use. This change adds `0005_media_usage_and_licences` with `down_revision = "0004_add_ai_source_metadata"`.
- **Runner.** The runner launches the CLI per job with `VIDEO_MAKER_ROOT`. The CLI never connects to the database, and that must stay true (AGENTS.md Phase 2 rule 4).

## Goals / Non-Goals

**Goals**
- One manifest that alone determines the render.
- Near-duplicate rejection with no new dependencies.
- Per-workspace history without giving the CLI database access.
- Licence facts recorded per source, and credits text ready to paste.

**Non-Goals**
- Editing the timeline over HTTP, or a timeline UI.
- Detecting people, logos or watermarks.
- Content ID lookups.
- Deduplicating music.

## Decisions

### 1. Manifest schema (`timeline.json`, version 1)

```json
{"version":1,
 "inputs":"sha256 of canonical JSON of the builder inputs",
 "canvas":{"width":1080,"height":1920,"fps":30,"format":"vertical"},
 "duration":31.42,
 "scenes":[{"index":1,"start":0.0,"duration":6.1,
   "layers":[{"kind":"video","file":"clips/scene_01.mp4","source":{"scene_index":1,"role":"main"},
              "in":0.0,"out":4.575,"speed":0.75,"fit":"blur"},
             {"kind":"video","file":"clips/fill_01.mp4","source":{"scene_index":1,"role":"fill"},
              "in":0.0,"out":1.5,"speed":1.0,"fit":"crop"}],
   "hold":0.0,
   "effects":{"motion":"zoom-in|pan-left|...|none","fade_in":0.18,"fade_out":0.18,
              "cutaway":{"file":"clips/cutaway_01.mp4","start":3.05,"duration":1.6}|null,
              "key_text":"render/key_01.ass"|null}}],
 "audio":{"voiceover":"audio/voiceover.wav"|null,
          "clip_bed":{"file":"audio/clip_bed.wav","volume":0.35}|null,
          "music":{"track":"file name in assets/bgm","volume":0.12,"ducking":true}|null},
 "captions":{"file":"render/subs.srt"|"render/subs.ass","style":"outline|box|highlight","burn":true}|null}
```

**Field rules**
- `in` and `out` are seconds in the source clip, before speed is applied.
- Each layer's on-screen length is `(out − in) / speed`.
- For each scene, the sum of its layers' on-screen lengths plus `hold` must equal `duration`, within 1 ms.

**Choosing music at manifest time**
- Music is chosen when the manifest is built, not at mix time. That makes a random track reproducible.
- A manifest that is reused keeps its track.
- If the recorded track no longer exists, the manifest is invalid and is rebuilt (logged).

**Paths**
- All files must resolve inside the run workspace. Music must be a plain file name that exists in `assets/bgm`.
- The validator rejects absolute paths, `..`, symlinks that escape the workspace, and unknown keys at every level.

**Inputs fingerprint**
`inputs` hashes:
- `render_fingerprint(settings)`
- `sources.json`
- `durations.json`
- the sha256 of each clip file (cached by size+mtime in `render/media_hashes.json`, so large files are not rehashed)
- the caption inputs
- the fill plan inputs

A manual edit changes only the manifest body, not `inputs`, so the edit is kept.

### 2. Render from the manifest

`render_video` becomes three phases:
1. `timeline.build_or_reuse(...)`
2. `timeline.validate(...)`
3. `render_from_timeline(...)`

Builder and renderer:
- **Building.** The builder computes the fill plan, framing, effects choices and captions exactly as the current code does, but writes them into the manifest instead of FFmpeg arguments.
- **Rendering.** The scene command takes a manifest scene. Its FFmpeg graph is the one from `add-render-quality-checks`: segments are trimmed with `trim`, slowed with `setpts`, framed, joined with `concat`, padded with `tpad`, then get cutaway, key text and fades. The mix takes voiceover, creator clip sound, music and captions from the manifest; clip-sound volume is stored with the clip-bed entry.

There is one renderer for the plain and effects modes:
- plain mode = `motion: "none"`, no cutaway, no key text, no fades.
- Existing tests for `normalise_command` and `scene_command` are replaced by tests on manifest → command.

**Render reuse.** The render fingerprint gains `timeline_sha256`, a hash of the manifest content. `Workspace.done("render")` compares it as part of `render_matches`. This works because `done()` is called with the expected fingerprint, which is computed by building or reusing the manifest *without* rendering. Expose `timeline.expected_sha256(workspace, settings)`:
- If a manifest exists and its `inputs` match, it returns that manifest's hash.
- Otherwise it returns `None`, which means "not done".

### 3. Visual signatures (`pipeline/dedupe.py`)

**Sampling.** Three frames, at 15%, 50% and 85% of the clip's duration. One FFmpeg call per clip:
`-ss t -i clip -frames:v 1 -vf scale=9:8,format=gray -f rawvideo -` (three inputs in one call).

**Hash.** A 64-bit dHash per frame (each pixel compared with its right neighbour). The signature is `{"v":1,"hashes":["16 hex chars" ×3]}`.

**Match rule.** Two clips match when at least 2 of their 3 frame pairs have a Hamming distance of 10 or less. Comparing in both directions and taking the best alignment (frame offset 0 or ±1 position) handles different trims of the same footage.

**Low-detail frames (added 2026-12-06).** Fog, night and fade frames hash alike whatever they show. A frame is low-detail when its 9x8 grey levels span 12 or fewer, when at least 32 of its 64 neighbour pairs differ by 1 or less, or when its hash has 4 or fewer set or unset bits. Low-detail frames are left out of the pairs; a clip needs 2 detailed pairs to match on looks, otherwise only provider-ID checks apply. The signature lists them in an optional `"low": [indexes]` field (still `v:1`); older history rows fall back to the bit-count test. On 27 real fog/night clips this removed 3 false matches (for example Pexels 29725268 vs 29615708) and kept the 8 same-series matches.

**Where it runs.** After each candidate download in:
- standard sourcing
- intelligent sourcing
- fill-clip sourcing
- cutaways

**Matching against what.**
- Within the job: the signatures of clips already chosen in this run.
- Across jobs: the history file.

**Handling a match.**
- A matching candidate is deleted and added to `unusable`, and sourcing continues.
- Candidates rejected as duplicates are kept in a per-scene list ordered by their last use.
- If a scene runs out of candidates, the least recently used rejected candidate is downloaded again and accepted, marked `"repeated": true`.

**Cost.** The FFmpeg call is about 0.2–0.5 s per downloaded candidate. Search results are filtered by provider ID before download, using both the job and history IDs, so most repeats never cost a download.

### 4. Cross-job history without database access in the CLI

**Before launch.** In `_execute`, the runner writes `history.json` into the run workspace if all of these hold:
- the job has a `workspace_id`
- `DEDUPE_HISTORY_DAYS > 0`
- the history query returns rows

The file content is:
`{"v":1,"items":[{"provider","video_id","signature","used_at"}]}`
This is the newest 2,000 `media_usage` rows for that tenant workspace within the window, excluding the current job. The runner then passes `--history history.json`.

**In the CLI.** `--history` is read-only input:
- If the file is missing, the run continues with within-job rules only.
- If the file is invalid, the CLI logs a warning and continues with within-job rules only.

**After success.** The runner inserts one `media_usage` row per main, fill and cutaway clip in the job's `sources.json` that has a signature. It does this in the same transaction as `replace_sources`.

**Migration `0005_media_usage_and_licences` (`down_revision = "0004_add_ai_source_metadata"`):**
- `media_usage`
  - `id` PK
  - `workspace_id` FK workspaces (`ondelete=CASCADE`)
  - `job_id` FK jobs (`ondelete=CASCADE`)
  - `provider` varchar(32)
  - `video_id` varchar(255)
  - `role` varchar(16)
  - `signature` JSON
  - `used_at` timestamptz
  - index `(workspace_id, used_at)`
  - index `(workspace_id, provider, video_id)`
- `job_sources` gains nullable `license_id` varchar(64) and `license_version` varchar(32).
- Downgrade drops both.

`DEDUPE_HISTORY_DAYS` is read by the API. It is an integer ≥ 0 (default 30) and is added to `.env.example`.

### 5. Licence registry (`pipeline/licences.py`)

The registry is a Python constant, `REGISTRY`, version-pinned by `REGISTRY_VERSION = "2026-12-04"`. Each entry has:
- `id`
- `version`
- `name`
- `url`
- `commercial_use: bool`
- `attribution: "required"|"requested"|"none"`
- `obligations: list[str]`

Initial entries:

| id | name | commercial | attribution | obligations |
|---|---|---|---|---|
| `pexels` | Pexels License | yes | requested | – |
| `pixabay` | Pixabay Content License | yes | none (requested) | – |
| `unsplash` | Unsplash License | yes | required by API guidelines | `unsplash-download-tracking` |
| `library` | User-provided (assets/library) | yes (user asserts) | none | – |
| `youtube-audio-library` | YouTube Audio Library | yes | per track (`attribution_required`) | – |

Licence URLs are the existing `LICENSE_URLS`. Entries and terms must be re-checked against each provider's published page during task 4.1, and the date recorded in the version.

**Eligibility.** `broll.stock_providers` and the cutaway loop ask `licences.allowed(provider)`. Any provider that fails the check is skipped with a single log line per run.

**Obligations.** The existing Unsplash `download_location` call moves behind `obligations` handling, so its behaviour stays the same.

**Source records.** Records gain `license_id`, `license_version`, `license_name`, `license_url` and `attribution`. `/sources` adds the first, second, fourth and fifth to its whitelist (`license_url` already exists), plus `license_name`. The DB path reads `license_id` and `license_version` from the new columns and the other fields from the registry.

### 6. Credits file and route

The credits file is written by the render step as `output/<video stem>.credits.txt`, after the mix. Format: UTF-8, LF line endings.

```
Footage
Scene 1 – Jane Doe on Pexels – https://www.pexels.com/video/... – Pexels License
Scene 1 (fill) – ...
Music
<title>
<attribution text as imported>
Before publishing
Recognisable people, logos, trademarks and possible Content ID claims were not checked automatically. Review the video before publishing.
```

`GET /api/jobs/{job_id}/credits`:
- Auth and tenant checks are the same as `/video`: `job_or_404`, `status == succeeded`, `output_is_unique`, path containment in `output/`.
- `200 text/plain; charset=utf-8` with the file's text.
- `404 {"detail":"Credits not available"}` when the job is not succeeded or the file is missing or not unique.
- `401` when not signed in.

Studio:
- `api.credits(jobId)` returns the text, or `null` on 404.
- `JobView` shows "Copy credits" next to Download when the text is available, using `navigator.clipboard.writeText`, and confirms with "Copied".
- The sources table shows `license_name` when it is present.

## Risks / Trade-offs

- **Manifest rebuild rules.** If the rules are too strict, manual edits are discarded; if too loose, renders go stale. Hashing the inputs (not the manifest body) is the balance; the log line makes a discard visible.
- **dHash limits.** dHash can miss heavily recoloured or mirrored versions of the same footage. This is accepted; the goal is the common case of identical uploads.
- **History file.** The history file grows with usage. It is capped at 2,000 rows, newest first.
- **Registry is a snapshot.** The registry records licence terms as published and is not legal advice. The credits notice states what is not checked.
- **Coordination.** Moving the Unsplash ping behind obligations touches code from `add-unsplash-photo-fallback`. Its tests must keep passing unchanged.

## Migration Plan

- Run Alembic `0005_media_usage_and_licences` after `0004_add_ai_source_metadata` (which follows `0003_add_source_kind`). Existing rows get `NULL` licence columns, and `media_usage` starts empty.
- Old jobs return sources without licence fields. Their credits route returns 404 until they are re-rendered.
- The first resume of a legacy run builds a manifest and renders once.
- Rollback: downgrade `0005_media_usage_and_licences`, then `0004_add_ai_source_metadata` and `0003_add_source_kind` only if rolling back those changes too. Older code ignores `timeline.json`, `history.json` and `*.credits.txt`.

## Open Questions

- Should the credits file also be bundled into the MP4 download (as a zip)? Not planned; a separate copy button is simpler.
