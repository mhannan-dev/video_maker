# Tasks

## 1. Upload storage and routes

- [x] 1.1 Add `fast_api/app/uploads.py`. It streams a raw body to `assets/uploads/<workspace_id>/<id>.part` with per-kind caps (clip 300 MB, voice 100 MB), probes the file with ffprobe, checks the extension, streams and duration limits, then renames the file and writes the record JSON. Lookups are scoped by workspace and paths are checked to stay in the workspace's upload folder. Verify with unit tests in `tests/test_uploads.py`: a valid clip, a valid voice file, no video stream, no audio stream, a wrong extension, oversize (no partial file left), too long, and a path-escape attempt.
- [x] 1.2 Add `POST /api/uploads` and `DELETE /api/uploads/{upload_id}` to `app/main.py`, with the auth and CSRF rules and the status codes and body shapes in design.md decision 1. Verify with API tests in `tests/api/test_uploads_api.py`: 201 record shape (no server path), 413, 422 `loc` values, 401 without a session, 403 without CSRF, 404 for another workspace's id, 204 delete, and 409 delete after use.

## 2. Script splitting

- [x] 2.1 Add `split_script(text, settings, client=None)` to `pipeline/script_gen.py`. DeepSeek returns sentence-index boundaries and keywords. The function verifies the indices, and on any failure (or with no key, or in fake mode) falls back to sentence grouping with keywords taken from content words. Sentence splitting handles `.`, `!`, `?` and `।`. Verify with `tests/test_script_split.py`: joined narration equals the input after whitespace normalisation for Bangla and English, invalid model output triggers the fallback, the fallback flag is set, and scene count stays within 1–40.
- [x] 2.2 Add `POST /api/scripts/split`, with the request and response shapes from design.md decision 2. Verify with API tests: a 200 response shape, 422 for empty or over-8,000-character text, 401/403 rules, and fallback in fake mode.

## 3. Job creation with creator media

- [x] 3.1 Extend `CreateJob` with `script`, `voice_upload_id` and `scene_clips`, and make `topic` optional when `script` is given. Add the cross-field validation from design.md decision 3 (requires script, kind, workspace ownership, scene range, duplicates). Verify with API tests for each 422 case, each with the expected `loc`.
- [x] 3.2 In `create_job`, after `store.create()`:
  - write `script.json`
  - copy (hard-link when possible) the uploads into `uploads/`
  - write `custom_media.json`
  - set the uploads' `used_by_job`
  - add the `custom_script`, `voice_recording` and `user_clip_count` options
  - delete the job if any step fails

  Skip the TTS voice and provider checks when a recording is used. Verify with API tests: workspace files exist, options are set, a failure leaves no job, and topic defaults to the script title.
- [x] 3.3 Teach `tests/fixtures/fake_pipeline.py` to honour `custom_media.json`: no script generation, and user clip source records. Make the `/sources` response include user clips as `provider: "user"`. Verify with API tests that a fake job with creator media finishes and lists "Your clip" sources.

## 4. Pipeline: creator clips

- [x] 4.1 In `pipeline/broll.py`, read and validate `custom_media.json`. For each assigned scene:
  - transcode the clip to `clips/scene_NN.mp4`
  - extract `audio/clip_NN.wav` when `keep_audio` is set
  - write the user source record
  - skip search, fill and cutaway

  Add `custom_clips` to `broll_inputs.json` when clips exist. Verify with `tests/test_custom_media.py`: a mixed job calls stock search only for unassigned scenes, the records are correct, and resume reuses the B-roll.
- [x] 4.2 Update `preflight` so it doesn't require a stock provider when every scene has a creator clip. Verify with a CLI test.
- [x] 4.3 In `pipeline/render.py`:
  - hold the last frame when a creator clip is shorter than its scene, and trim longer ones
  - build `audio/clip_bed.wav` when any scene keeps its sound, and mix it under the voice, ducked, at `CLIP_AUDIO_VOLUME`
  - add `clip_audio_volume` to the fingerprint only when a bed is used

  Add `CLIP_AUDIO_VOLUME` to `pipeline/config.py` and `.env.example`. Verify with unit tests for the filter graph, a test that existing fingerprints are unchanged without a bed, and an integration test (FFmpeg) that the kept-sound scene has non-silent clip audio and the muted scene has none.

## 5. Pipeline: creator voice recording

- [x] 5.1 Add `recorded_voiceover(script, settings, workspace)` in `pipeline/tts.py`:
  - convert the recording to `voiceover.wav`
  - run Whisper with word timestamps
  - align scene boundaries (greedy word match, character-share interpolation)
  - write per-scene `.wav` and `.mp3` files, `durations.json` and `words.json`
  - set measured timing
  - warn when fewer than half the words match

  Make `voiceover()` dispatch to it when the manifest has a voice. Verify with unit tests on the alignment function: exact match, missing words, extra words, and Bangla digits and danda.
- [x] 5.2 Set the narration fingerprint for recorded jobs to `{"source": "recording", ...}`, skip the TTS spoken-language check, reuse `words.json` in the subtitle step when it comes from the same voiceover, and relax the TTS preflight. Verify with tests showing that no TTS provider is called, the fingerprint differs from any TTS fingerprint, and resume skips the voiceover.
- [x] 5.3 Add an integration test (FFmpeg + Whisper) that synthesises a two-scene recording with a known gap. Check that scene durations are within 0.75 s, the video length equals the recording length, and subtitles exist. Run it for `en`, and for `bn` when a Bangla voice is available (skip otherwise, with the reason).

## 6. CLI

- [x] 6.1 Add `--script-file`, `--voice-recording` and repeatable `--scene-clip N=PATH[:sound]` to `pipeline/cli.py`. They copy files into the new workspace and write `script.json` and `custom_media.json`, with the same validation and limits as the API. Document them in `fast_api/README.md`. Verify with CLI parser and validation tests, and a mocked-stage run that uses the manifest.

## 7. Retention

- [x] 7.1 Extend `pipeline/retention.py` to prune unused staged uploads older than `TEMP_RETENTION_DAYS`, and `.part` files older than one day. Leave uploads already used by a job alone. Verify with `tests/test_retention.py` cases.

## 8. Web studio

- [x] 8.1 Add `uploadFile(kind, file, onProgress)` and `deleteUpload(id)` to `web/lib/api.ts`. They use the `/api` base and CSRF header, and map errors to `FieldErrors` and `ActionError`. Add the types to `web/lib/types.ts`. Verify with unit tests covering progress, 413 and 422 mapping, and the CSRF header.
- [x] 8.2 Add the collapsed `Your own media` section to `NewVideoForm` (as a new component file):
  - script textarea and `Split into scenes`
  - scene list with editable keywords, `Add your clip` with upload progress and remove, and `Keep clip sound`
  - `Use my voice recording`
  - editing the text clears the scenes
  - the topic is hidden and the duration shows "Set by your script/recording"
  - the job request includes `script`, `voice_upload_id` and `scene_clips`

  Verify with component tests for each behaviour, and that the form without this section sends the same request as before.
- [x] 8.3 Show `provider: "user"` sources as "Your clip" / "Provided by you", and the narration summary as "Your recording", on the job page. Verify with component tests.
- [x] 8.4 Update the guide page (`web/app/guide/page.tsx`) to explain own script, recording and clips. Replace the "no upload" requirement and scenario in `openspec/changes/add-bilingual-video-creation-guide/specs/video-creation-guide/spec.md` with the new behaviour. Verify with updated guide tests and `openspec validate add-bilingual-video-creation-guide --strict`.
- [x] 8.5 Add a Playwright flow in fake mode:
  - paste a script, split it
  - upload a small clip for scene 1 with sound kept, and a short voice file
  - create the job, wait for it to finish
  - check the sources show "Your clip", and the mobile form has no horizontal overflow

  Also upload a 60 MB generated clip through the `/api` proxy in the production build and verify it arrives intact. If it does not, fix `web/next.config.ts` and document why. Verify with `npx playwright test -c playwright.codex.config.ts`.

## 9. Integration verification

- [x] 9.1 Run the full `pytest` from `fast_api/` with FFmpeg on PATH (integration included), and `npm test`, `npm run lint`, `npx tsc --noEmit -p .` and `npm run build` from `web/`. Verify all pass and record the counts. (2026-12-06: full pytest with FFmpeg and integration: 1251 passed, 1 skipped (PostgreSQL Compose test: Docker Desktop not running); `npm test` 120 passed; `npm run lint` and `npx tsc --noEmit -p .` clean; `npm run build` passed as part of `npx playwright test` (16 passed, FFmpeg on PATH))
- [x] 9.2 Run `openspec validate add-custom-media-uploads --strict` and `openspec validate --all --strict`. Verify both pass.
- [ ] 9.3 Human review: make one real review-style video (own script, own recording, two own product clips, one with sound kept) and one documentary-style video (own script, TTS, one own clip, stock for the rest). Watch both, and confirm scene timing, clip framing, sound levels, subtitles and credits. Record the findings.
