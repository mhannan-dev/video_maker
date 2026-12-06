# Spec Delta

## Purpose

Gives every run one versioned timeline file that fully describes the finished video, so the render follows a single source of truth that can be inspected, reproduced and later edited.

## ADDED Requirements

### Requirement: The render writes a timeline manifest first
The render step SHALL write a timeline manifest to the run workspace before rendering any scene. The manifest records:
- the canvas: width, height, frame rate and format
- the total duration
- for each scene, in order: its start time, its duration and its media layers
- the audio: voiceover, optional creator clip-sound bed and volume, music, music volume and ducking
- the captions: file and style

#### Scenario: New render
- **WHEN** the render step starts for a run with no manifest
- **THEN** a manifest with schema version 1 exists in the workspace before the first scene is rendered

#### Scenario: Scene timing
- **WHEN** the manifest is written
- **THEN** each scene's start equals the sum of the durations of the scenes before it, and the total duration equals the expected video length

### Requirement: Scene layers describe exactly what is shown
Each scene's layers SHALL record every piece of media shown in it, with timing and treatment: the layer kind (`video` in this change), the media file relative to the run workspace, the source record it came from, the in/out points, speed, framing, any last-frame hold, any cutaway with its time span, and any key text.

#### Scenario: Slowed clip with a fill clip
- **WHEN** scene 2's main clip is slowed and followed by a fill clip
- **THEN** scene 2 has two video layers in play order, the first with its speed and the second marked as the fill clip, and their lengths plus any hold equal the scene's duration

#### Scenario: Relative paths only
- **WHEN** the manifest is written
- **THEN** no media path in it is absolute or points outside the run workspace, except the music, which is identified by its library file name

### Requirement: The render follows the manifest only
The final video SHALL be produced from the manifest alone: scene order, timing, media, effects, audio and captions all come from the manifest.

#### Scenario: Manifest drives output
- **WHEN** a scene's layer in a valid manifest names a different clip file in the workspace than the original selection
- **THEN** the rendered scene shows the clip named in the manifest

#### Scenario: Invalid manifest
- **WHEN** the manifest is not valid JSON, has an unknown version, references a missing file, or its scene durations do not add up
- **THEN** the render step fails with an error that names the manifest problem and no output video is written

### Requirement: A matching manifest is reused, a stale one is rebuilt
The manifest SHALL record a fingerprint of the inputs it was built from. On re-render it SHALL be reused when that fingerprint still matches, and rebuilt when it does not.

#### Scenario: Reuse after an edit
- **WHEN** the manifest was edited to swap a clip and the run is resumed with unchanged inputs
- **THEN** the manifest is kept and the video is re-rendered from it

#### Scenario: Rebuild after an input change
- **WHEN** the narration or footage changed since the manifest was built
- **THEN** the manifest is rebuilt and the log states that the previous timeline, including any manual edits, was replaced

### Requirement: Manifest changes invalidate the render
The completed-render check SHALL include the manifest's content, so a changed manifest makes the render step run again while unchanged earlier steps are reused.

#### Scenario: Edited manifest
- **WHEN** a finished run's manifest is edited and the run is resumed
- **THEN** only the render step runs again

#### Scenario: Legacy run
- **WHEN** a run rendered before this change is resumed with unchanged settings
- **THEN** a manifest is created and the render runs once, after which further resumes reuse it
