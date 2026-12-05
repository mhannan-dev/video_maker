# Proposal

## Why

Review, documentary and storytelling videos need media the studio cannot generate: the creator's own script, their own voice, and real footage of the product or place being discussed. Today everything comes from the topic (AI script, TTS voice, stock or AI footage). That caps quality, and it makes review videos impossible because stock libraries do not have the reviewed product.

## What Changes

- **Own script.** The creator can paste their full narration instead of a topic. The studio splits it into scenes and suggests a visual keyword for each one, but never changes a word of the narration. The creator sees the scenes before creating the job and can edit the title and each scene's keyword.
- **Own voice.** With an own script, the creator can upload one recording of the whole script (MP3, WAV or M4A). Text-to-speech is skipped. The studio transcribes the recording to find where each scene starts and ends, and to make subtitles. The video length follows the recording.
- **Own clips.** With an own script, the creator can upload a video clip (MP4, MOV or WebM) for any scene. Scenes without a clip get stock, photo, card or AI footage exactly as today. For each clip the creator chooses whether to keep its sound; kept sound plays under the narration.
- New HTTP routes: upload media, delete an uploaded file, and split a script into scenes. `POST /api/jobs` gains optional `script`, `voice_upload_id` and `scene_clips` fields. Jobs without them behave exactly as today.
- New CLI options `--script-file`, `--voice-recording` and `--scene-clip` give the CLI the same abilities.
- The job page credits user clips as "Your clip" with the licence "Provided by you".
- Uploaded files that no job uses are removed by the existing temp retention.
- The video guide page is updated to explain these options (it currently says uploads are not available).

## Capabilities

### New Capabilities
- `custom-media`: Creator-provided script, voice recording and scene clips: upload, validation, scene splitting, job options, and how the pipeline uses them in place of generated script, TTS and stock footage.

### Modified Capabilities
None. No capability has been archived to `openspec/specs/` yet. Where this change touches behaviour planned in other unarchived changes, it says so in design.md:
- `add-bilingual-video-creation-guide`: its "no custom script or video-clip upload" requirement is replaced, so tasks.md updates that change's spec and the guide page together.
- `add-clip-review`: complementary. That change reviews clips after sourcing. This one sets clips when the job is created.

## Impact

- **Folders:** `fast_api/` and `web/` only (Phase 1). No changes to `rust_api/` or `laravel_rust_api/`.
- **API:**
  - new: `POST /api/uploads`, `DELETE /api/uploads/{upload_id}`, `POST /api/scripts/split`
  - `POST /api/jobs` gains optional fields
  - job `options` gain read-only summary fields
  - all additive; no breaking change
- **Pipeline:**
  - `script_gen` (splitting)
  - `tts` (recorded voice path with alignment)
  - `broll` (user clips per scene)
  - `render` (optional clip-sound bed)
  - `cli` (new flags, preflight)
  - `retention` (unused uploads)
- **Storage:** uploads in `assets/uploads/<workspace_id>/`. Copies go into the job workspace when the job is created. No database migration: options are stored in the existing job JSON.
- **Web:**
  - an "Your own media" section in `NewVideoForm`
  - an upload helper in `web/lib/api.ts`
  - source labels on the job page
  - guide copy
- **Dependencies:** none new. Uses FFmpeg/ffprobe, Whisper and DeepSeek, which are already required.
