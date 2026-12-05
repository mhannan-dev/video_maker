# Spec Delta

## Purpose

Lets creators supply their own narration script, voice recording and per-scene video clips, so a video can use real media in place of the generated script, text-to-speech and stock footage.

## ADDED Requirements

### Requirement: Upload media files
The system SHALL accept creator uploads of voice recordings (MP3, WAV, M4A) and video clips (MP4, MOV, WebM) for the signed-in workspace, validate each file by probing its streams, and return an upload record. A voice upload SHALL be at most 100 MB and 15 minutes long and SHALL contain an audio stream. A clip upload SHALL be at most 300 MB and 10 minutes long and SHALL contain a video stream. Uploads SHALL be private to the workspace that made them.

#### Scenario: Upload a valid clip
- **WHEN** a signed-in creator uploads a 40 MB MP4 with a video and an audio stream as a clip
- **THEN** the system responds 201 with an upload id, the original file name, `kind: clip`, the duration in seconds, the width and height, and `has_audio: true`

#### Scenario: Reject an unusable file
- **WHEN** a creator uploads a file whose content has no video stream as a clip, or no audio stream as a voice recording
- **THEN** the system responds 422 with a field error on `file` and keeps no copy of the file

#### Scenario: Reject an oversized file
- **WHEN** an upload body exceeds the size limit for its kind
- **THEN** the system responds 413 and keeps no partial file

#### Scenario: Another workspace cannot use an upload
- **WHEN** a creator references or deletes an upload id that belongs to a different workspace
- **THEN** the system treats it as unknown (422 when referenced in a job, 404 when deleted)

#### Scenario: Delete an upload
- **WHEN** a creator deletes their own upload that no job has used yet
- **THEN** the system responds 204 and the file is removed

### Requirement: Split a creator script into scenes
The system SHALL split a pasted script of up to 8,000 characters into 1 to 40 scenes, each with narration and a suggested visual keyword. The scene narrations, joined in order, SHALL equal the submitted text apart from whitespace. The system SHALL NOT add, remove, reword or translate narration.

#### Scenario: Split keeps the creator's words
- **WHEN** a creator submits a 300-word Bangla script for splitting
- **THEN** the response lists scenes whose narration, joined with spaces and whitespace-normalised, equals the submitted text, and each scene has a non-empty English visual keyword

#### Scenario: Splitting without the AI provider
- **WHEN** the script-splitting AI is not configured, fails, or returns narration that differs from the submitted text
- **THEN** the system still returns scenes by splitting on sentence boundaries, and gives each scene a keyword derived from its narration, marked as a fallback

### Requirement: Create a job from a creator script
`POST /api/jobs` SHALL accept an optional creator script (a title and 1 to 40 scenes, each with narration and a visual keyword). When a script is given, the job SHALL use it as its script without generating one, and the topic SHALL default to the script title.

#### Scenario: Job uses the creator script verbatim
- **WHEN** a creator creates a job with a three-scene script
- **THEN** the finished video's narration and subtitles use exactly that script's three narrations, in order, and no script-generation request is made

#### Scenario: Topic not required with a script
- **WHEN** a job request has a script and no topic
- **THEN** the job is created and its topic is the script title

### Requirement: Use a creator voice recording
A job with a creator script MAY reference one voice-recording upload. When it does, the system SHALL use the recording as the narration instead of text-to-speech, SHALL derive each scene's duration from where that scene's words are spoken in the recording, and SHALL make subtitles from the recording. The video length SHALL equal the recording length. A voice recording without a creator script SHALL be rejected.

#### Scenario: Scene timing follows the recording
- **WHEN** a creator records a two-scene script where the second scene starts 12 seconds into a 20-second recording
- **THEN** the first scene lasts about 12 seconds and the second about 8 seconds (each within 0.75 seconds), and the video is 20 seconds long

#### Scenario: No text-to-speech for a recorded job
- **WHEN** a job with a voice recording runs
- **THEN** no text-to-speech provider is called, and the job details show the narration as "Your recording"

#### Scenario: Recording without a script is rejected
- **WHEN** a job request has `voice_upload_id` but no `script`
- **THEN** the system responds 422 with a field error on `voice_upload_id`

#### Scenario: Recording that does not match the script
- **WHEN** fewer than half of the script's words are recognised in the recording
- **THEN** the job still renders, and the job log records a warning that the recording may not match the script

### Requirement: Place creator clips in scenes
A job with a creator script MAY assign one clip upload to any of its scenes. Assigned scenes SHALL show the creator's clip, fitted to the canvas with the job's frame-fit setting. Unassigned scenes SHALL be sourced exactly as for jobs without clips.

#### Scenario: Mixed creator and stock scenes
- **WHEN** a four-scene job assigns creator clips to scenes 1 and 3
- **THEN** scenes 1 and 3 show the creator's clips, scenes 2 and 4 get stock or fallback visuals, and no stock search runs for scenes 1 and 3

#### Scenario: Every scene has a creator clip
- **WHEN** every scene has a creator clip and no stock provider key is configured
- **THEN** the job runs without requiring a stock provider key

#### Scenario: Clip length differs from the scene
- **WHEN** a creator clip is shorter than its scene, or longer than it
- **THEN** a shorter clip holds its last frame until the scene ends, and a longer clip is trimmed from its start

### Requirement: Creator clip sound
Each clip assignment SHALL carry a "keep clip sound" choice. Clip sound SHALL be muted unless the creator chose to keep it, and kept sound SHALL play under the narration at a lower level.

#### Scenario: Keep the sound of one clip
- **WHEN** scene 2's clip is assigned with keep sound on and scene 1's with keep sound off
- **THEN** during scene 2 the clip's sound is audible under the narration, and during scene 1 no clip sound is heard

#### Scenario: Invalid clip assignment
- **WHEN** a job request assigns a clip to a scene number outside the script, assigns two clips to one scene, references a voice upload as a clip, or assigns clips without a script
- **THEN** the system responds 422 with a field error on `scene_clips`

#### Scenario: Credit the creator's clip
- **WHEN** a creator opens the sources of a job with creator clips
- **THEN** each creator clip is listed for its scene as "Your clip" with the licence "Provided by you", and stock clips keep their usual credits

### Requirement: Creator media in the studio form
The new-video form SHALL offer an optional "Your own media" section. In it, the creator can write or paste a script, split it into scenes, edit the title and each scene's keyword, upload a voice recording, and upload a clip with a keep-sound choice for each scene. Each upload SHALL show its progress and any error before the job is created. Without this section in use, the form SHALL behave as today.

#### Scenario: Build a job from own media
- **WHEN** a creator pastes a script, chooses `Split into scenes`, uploads a clip for scene 1, uploads a voice recording, and chooses `Create video`
- **THEN** one job is created with the script, the scene-1 clip and the recording, and the job page opens

#### Scenario: Changing the script clears scene assignments
- **WHEN** a creator edits the script text after splitting it
- **THEN** the scene list and its clip assignments are cleared until the creator splits again

### Requirement: Remove unused uploads
Uploads that no job has used SHALL be deleted by the existing temp retention after the configured retention period. Files already copied into a job SHALL follow that job's retention.

#### Scenario: Stale upload is removed
- **WHEN** retention runs and an upload unused by any job is older than the retention period
- **THEN** the upload and its record are deleted

### Requirement: CLI creator media
The CLI SHALL accept `--script-file PATH` (plain-text narration to split, or a JSON script), `--voice-recording PATH` (requires a script file), and repeatable `--scene-clip N=PATH` or `--scene-clip N=PATH:sound`, with the same validation and behaviour as the studio.

#### Scenario: CLI run with own media
- **WHEN** the CLI runs with a JSON script file, a voice recording and `--scene-clip 2=product.mp4:sound`
- **THEN** it produces a video using that script, recording and clip, with scene 2's clip sound kept
