# Spec Delta

## Purpose

Assembles scene footage, voiceover, background music and subtitles into a single finished video file ready for upload.

## ADDED Requirements

### Requirement: Fit footage to narration
The system SHALL scale and crop each scene's clip to fill the output resolution without letterboxing, SHALL trim it to that scene's narration duration, and SHALL loop it when the clip is shorter than the narration.

#### Scenario: Clip shorter than narration
- **WHEN** a scene's clip is 4 seconds long and its narration is 9 seconds
- **THEN** the scene in the output video lasts 9 seconds with the clip looped

#### Scenario: Clip has a different aspect ratio
- **WHEN** a landscape clip is used for a vertical 1080×1920 output
- **THEN** the clip is centre-cropped to fill the frame with no black bars

### Requirement: Concatenate scenes in order with voiceover
The system SHALL join the fitted scenes in script order, strip the clips' original audio, and use the voiceover as the primary audio track, so the output duration equals the voiceover duration (within 0.5 seconds).

#### Scenario: Scene order and duration
- **WHEN** a 4-scene video with a 62-second voiceover is rendered
- **THEN** the output is 62 ± 0.5 seconds long and contains no audio from the stock clips

### Requirement: Background music with ducking
The system SHALL, when at least one audio file exists in `assets/bgm/`, pick a track (random unless one is specified), loop or trim it to the video length, mix it under the voiceover at a configurable base volume, and duck it automatically while narration is speaking.

#### Scenario: BGM ducked under speech
- **WHEN** a BGM track is available
- **THEN** the music is audibly quieter during narration than during pauses, and the voiceover stays intelligible

#### Scenario: No BGM available
- **WHEN** `assets/bgm/` contains no audio files
- **THEN** the video renders with voiceover only and a warning is reported

### Requirement: Burn styled subtitles
The system SHALL burn the subtitle cues into the video using a configurable font (from `assets/fonts/` when provided), font size, colour and outline, positioned in the lower part of the frame.

#### Scenario: Subtitles visible
- **WHEN** the video is rendered
- **THEN** each subtitle cue appears on screen during its time range

### Requirement: Output format
The system SHALL write an H.264/AAC MP4 at 30 fps to `output/`, at 1920×1080 by default or 1080×1920 when the vertical format is selected, named from the run timestamp and a filesystem-safe slug of the script title.

#### Scenario: Default landscape output
- **WHEN** a run for "How Volcanoes Form" completes with default settings
- **THEN** `output/` contains an MP4 named like `20261201-153000_how-volcanoes-form.mp4` at 1920×1080, H.264 video and AAC audio

### Requirement: Report FFmpeg failures
The system SHALL fail the step with FFmpeg's error output when an FFmpeg command exits with a non-zero status, and SHALL fail before rendering when FFmpeg is not available.

#### Scenario: FFmpeg missing
- **WHEN** FFmpeg is not on `PATH`
- **THEN** the pipeline fails with a message stating that FFmpeg must be installed
