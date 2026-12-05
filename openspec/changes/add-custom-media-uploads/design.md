# Design

## Context

See proposal.md for motivation and `specs/custom-media/spec.md` for the behaviour contract. Current facts that shape the approach:

- **Jobs resume from the workspace.** `POST /api/jobs` calls `store.create()`, which makes `assets/temp/<job_id>/`. The runner then always starts the CLI with `--resume <workspace>`, and each step is skipped when `Workspace.done(step)` is true. A valid `script.json` already in the workspace therefore makes the script step "done".
- **Per-scene audio and durations.** Text-to-speech writes `audio/scene_NN.mp3` and `.wav`, `audio/voiceover.wav` and `durations.json`. `done("voiceover")` requires all of them. Subtitles come from Whisper run on `voiceover.wav`.
- **Silent visual segments.** B-roll and render normalise visuals with `-an`. The final mix has three inputs: concatenated video, `voiceover.wav`, and optional music ducked under the voice.
- **Uploads today.** The only upload is the YouTube music import: a base64 JSON body, streamed with a size cap, at most 20 MB. That doesn't scale to video clips.
- **The web proxy.** The web app calls the API only through `web/lib/api.ts` and the Next.js `/api/:path*` rewrite. There is no Next middleware or proxy file.
- **Unarchived capabilities.** No capability is archived in `openspec/specs/`, so this change adds one new capability, `custom-media`, rather than deltas.

## Goals / Non-Goals

**Goals:**
- Creator media replaces generated media scene by scene. Everything not supplied keeps today's behaviour.
- Uploaded bytes never pass through base64 or the job JSON, and uploads are tenant-scoped.
- The web app, the HTTP contract and the CLI all reach the same workspace files, so later backends can run the CLI unchanged.

**Non-Goals:**
- Choosing a start point inside a clip, trimming, reordering scenes, or editing narration after splitting.
- Per-scene voice recordings, or mixing a recording with text-to-speech.
- Changing creator media after a job is created. Assignments are fixed for the life of a job; resume reuses them.
- Automatic matching of uploaded clips to scenes.
- Content moderation or rights checks. The creator is responsible for their media, and the credit says "Provided by you".

## Decisions

### 1. Raw streamed uploads to a staging area, copied into the job at creation

`POST /api/uploads?kind=clip|voice&filename=<name>`
- **Request:** the body is the raw file bytes. Requires the auth session and the CSRF header (`X-CSRF-Token`), like every other mutating route. `Content-Type` is ignored, and the type is decided by probing.
- **Storage:** the server streams the body to `assets/uploads/<workspace_id>/<upload_id>.part` and aborts above the kind's limit (clip 300 MB, voice 100 MB). It then probes the file with ffprobe, checks the streams and duration, renames the file to `<upload_id><ext>`, and writes `<upload_id>.json`.
- **Upload record fields:** `id` (32-character hex), `kind`, `filename`, `size_bytes`, `duration`, `width`, `height`, `has_audio`, `created_at`, `used_by_job` (null until a job uses it).
- **Responses:**
  - `201` with the public upload record: everything except the server path.
  - `413` with `{"detail": "..."}` when the body is too large.
  - `422` with field errors at `loc: ["body","file"]`, or at `["query","kind"]` and `["query","filename"]`.
  - `401` and `403` per the existing auth and CSRF rules.
- **Allowed types:** the filename extension must be `.mp4`, `.mov` or `.webm` for clips, and `.mp3`, `.wav` or `.m4a` for voice. The probe must find a video stream for clips and an audio stream for voice.

`DELETE /api/uploads/{upload_id}`
- `204` when the upload is deleted.
- `404` when the upload is unknown or belongs to another workspace.
- `409` with `{"detail": "This upload is already used by a job"}` when a job has used it.

At job creation, the referenced uploads are **copied** (hard-linked when possible) into the job workspace under `uploads/`, and the staging record's `used_by_job` is set. The job never depends on the staging area again, so retention can treat the two independently.

**Alternatives considered:**
- **Base64 JSON, as in the music import.** Rejected: base64 adds about a third to the size, and both the browser and the server would hold 300 MB strings in memory.
- **Multipart form data.** Rejected: it needs the `python-multipart` dependency, and buys nothing over a raw body for one file per request.
- **Upload directly into the job.** Rejected: the job does not exist until the form is submitted, and the creator needs to see validation errors per file before that.

### 2. Script splitting: an AI suggestion, verified, with a deterministic fallback

`POST /api/scripts/split`
- **Request body:** `{"text": str (1–8000 chars), "language": "bn"|"en"|null, "duration": number|null}`.
- **Response:** `200` with `{"title": str, "scenes": [{"narration": str, "visual_keyword": str}], "fallback": bool}`.
- **Errors:** `422` field errors on `text`; `401`/`403` per the existing rules.

The server asks DeepSeek for scene boundaries and English keywords. It returns sentence indices, never rewritten text, and the server builds the narration from the creator's own sentences. If the provider is not configured, fails, or returns invalid indices, the server groups sentences into scenes of roughly 5–8 seconds of speech, using the language's words-per-minute rate. Each fallback keyword comes from the scene's longest content words (a small stop-word list for each of `bn` and `en`), and the response sets `"fallback": true`. Fake mode always uses the fallback. Sentence splitting handles `.`, `!`, `?` and the Bangla danda `।`.

**Alternative considered:** let the model rewrite the narration into scenes. Rejected: the spec forbids changing the creator's words, and a "compare and reject" loop wastes calls.

### 3. Job request fields and workspace manifest

`CreateJob` gains three optional fields:

- `script`: `{"title": str (1–200), "scenes": [{"narration": str (1–2000), "visual_keyword": str (1–60)}] (1–40 items)}`
- `voice_upload_id`: str | null
- `scene_clips`: `[{"scene": int (1-based), "upload_id": str, "keep_audio": bool}]`, at most one entry per scene

Validation, each failure returned as a field error under `body.<field>`:
- `voice_upload_id` and `scene_clips` both require `script`.
- Upload ids must exist in the caller's workspace and be of the right kind.
- Scene numbers must be in range, with no duplicates.
- `topic` becomes optional when `script` is present, and defaults to `script.title`. The topic length check still applies when a topic is given.
- With `voice_upload_id`, `voiceover_enabled` is forced to true and the TTS voice and provider checks are skipped.

After `store.create()`, the endpoint does the following, then enqueues the job:
1. Writes `script.json`, using the same validation the generator uses.
2. Copies the uploads into the workspace.
3. Writes `custom_media.json`: `{"version": 1, "voice": {"file": "uploads/<id><ext>"} | null, "clips": [{"scene": n, "file": "uploads/<id><ext>", "keep_audio": bool, "upload_id": id}]}`.

If any of these steps fail, the job is deleted and the request fails, so no half-created job exists.

Stored job `options` gain read-only summary fields, which the UI uses for labels:
- `custom_script` (bool)
- `voice_recording` (bool)
- `user_clip_count` (int)

Every `Workspace` path read from the manifest is resolved and checked to stay inside the workspace, the same way `Workspace.visual` checks paths.

**Alternative considered:** pass the media as CLI flags from the runner. Rejected: the runner contract (AGENTS.md Phase 2 rule 4) is easier to port when the workspace already holds everything, and resume then needs no extra flags.

### 4. Pipeline use of the manifest

- **Script step:** unchanged. `script.json` exists, so the step is skipped.
- **Preflight:**
  - Don't require `DEEPSEEK_API_KEY` when the script exists (already true on resume).
  - Don't require a stock provider when every scene has a creator clip.
  - Don't require a TTS provider or key when a recording is used.
- **B-roll** (`source_broll`), for each scene with a creator clip:
  1. Transcode the clip to the standard intermediate, written to `clips/scene_NN.mp4`. This is the same command stock clips get, which includes `-an`.
  2. When `keep_audio` is set, also extract `audio/clip_NN.wav` (48 kHz mono).
  3. Write a source record: `{"scene_index", "kind": "video", "provider": "user", "video_id": upload_id, "author": "You", "page_url": "", "license_url": null, "keyword", "file", "keep_audio"}`.
  4. Skip search, fill clips and cutaway search for that scene.

  Other scenes go through `source_scene` unchanged. `broll_inputs.json` gains `"custom_clips": [...]` (scene, upload id, keep_audio) when clips exist, so resume can tell the inputs apart. This field comes from the manifest, not from settings, so `broll_settings()` stays settings-only.
- **Voiceover with a recording:** the `voiceover` stage calls a new `recorded_voiceover()` instead of the TTS providers:
  1. Convert the recording to `audio/voiceover.wav` (48 kHz mono PCM).
  2. Run Whisper with word timestamps (already a dependency, used for subtitles).
  3. Align scenes:
     - Normalise the script and the recognised words: casefold, strip punctuation, map Bangla digits.
     - Walk both lists and greedily match each script word to the next matching recognised word within a small window.
     - Each scene boundary falls midway between the last matched word of one scene and the first matched word of the next.
     - Where a boundary has no match, interpolate by the scene's share of script characters.
     - The first scene starts at 0, and the last ends at the end of the recording.
  4. Write `audio/scene_NN.wav` and `.mp3` with `atrim` so `done("voiceover")` keeps its contract.
  5. Write `durations.json` and set the timing mode to `measured`.
  6. Save the Whisper words to `words.json`, so the subtitle step reuses them instead of transcribing twice.
  7. If under half of the script words matched, log a warning.

  The spoken-language check for TTS is skipped. The `narration` fingerprint for these jobs is `{"source": "recording", "upload_id": ..., "language": ...}`, so it can never match a TTS fingerprint.
- **Subtitles:** unchanged, transcribed from `voiceover.wav`. If `words.json` came from the same voiceover, it is reused.
- **Render:**
  - **Hold the last frame:** a creator clip shorter than its scene holds its last frame (`tpad=stop_mode=clone`). Fill clips are not used for creator clips.
  - **Clip-sound bed:** built when any scene keeps its sound, as `audio/clip_bed.wav`. Each scene contributes either its clip audio, trimmed or padded to the scene's duration, or silence, and the parts are concatenated.
  - **Final mix:** the bed is mixed as a fourth input at `CLIP_AUDIO_VOLUME`, a new setting defaulting to 0.35, and ducked under the voice with the same sidechain settings as the music. When no scene keeps its sound, the graph is unchanged.
  - **Fingerprint:** `render_fingerprint` gains `clip_audio_volume` only when a bed is used, so existing fingerprints are unaffected.

### 5. CLI flags

- **`--script-file PATH`:**
  - A `.json` file must pass script validation and is written to `script.json`.
  - Any other file is read as UTF-8 text and split with decision 2's function.
- **`--voice-recording PATH`:** requires `--script-file`.
- **`--scene-clip N=PATH[:sound]`:** repeatable.

The CLI copies files into `uploads/` in the new workspace and writes `custom_media.json`, so the rest of the run is the same code path. The probe limits match the HTTP limits. Without these flags, the CLI is unchanged.

### 6. Web studio

- **Placement:** `NewVideoForm` gets a collapsed `Your own media` section beside the existing options.
- **Script flow:**
  - `Write your own script` shows a textarea and a `Split into scenes` button.
  - Splitting lists the scenes, each with an editable keyword, an `Add your clip` file input and a `Keep clip sound` checkbox.
  - Editing the script text clears the scenes.
- **Voice:** `Use my voice recording` takes one file and is enabled only with a script.
- **Uploads:**
  - Each upload starts as soon as its file is chosen, through a new `uploadFile(kind, file, onProgress)` in `web/lib/api.ts`.
  - The helper uses `XMLHttpRequest` for progress, sends the same CSRF header and goes to the same `/api` base. It maps 413 and 422 to the existing `FieldErrors` and `ActionError` types.
  - Removing a file calls the delete route.
- **Topic:** when a script is present, the topic field is hidden and the duration control shows "Set by your script" (or "Set by your recording").
- **Job page:** shows "Your clip" and "Provided by you" for `provider: "user"`, and "Your recording" for the narration summary.
- **Guide:** updated to explain the new options. The guide change's spec requirement that forbade suggesting uploads is replaced in that change's spec file.

### 7. Retention

`prune_workspaces` also scans `assets/uploads/*/`. It deletes records where `used_by_job` is null and `created_at` is older than `TEMP_RETENTION_DAYS`, along with their files and stray `.part` files older than one day. Copies inside job workspaces are pruned with their workspace, as today.

## Risks / Trade-offs

- **[Next.js rewrite proxy might cap request bodies]** → A task uploads a 60 MB clip through the `/api` proxy in the production build and verifies it arrives intact. If it fails, the fix goes in `next.config.ts` (`experimental.proxyClientMaxBodySize` or equivalent) and is documented. The HTTP contract does not change.
- **[Whisper alignment is weaker for Bangla]** → Matching falls back to character-share interpolation per boundary, a warning is logged when matching is poor, and the scene timing scenario uses a tolerance. There is a test with a synthetic recording (TTS of a known script) for both languages.
- **[Large files fill the disk]** → Per-kind size and duration caps, staging cleanup by retention, and copies made only when a job is created. Hard links avoid duplicates on the same volume.
- **[Malicious media files]** → The uploaded file is only ever read by ffprobe and FFmpeg, never executed. Names are server-generated, and paths are checked to stay inside the workspace upload folder. Original filenames are only displayed.
- **[Clip sound clashes with music]** → The bed is ducked under the voice like music, at a lower default volume. The volume is a setting.
- **[Mixed provenance in credits]** → User clips get their own provider value and label, so licence and attribution lists never present them as stock.

## Migration Plan

Additive. No database migration: the new options live in the existing job options JSON and source records. Existing jobs have no `custom_media.json`, so every code path behaves as before. Rollback removes the routes and the form section. Workspaces created with creator media still hold their copies and can still be rendered by the reverted code's render step, but their B-roll would be re-sourced from stock on resume.

## Open Questions

None.
