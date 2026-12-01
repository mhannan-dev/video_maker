# Spec Delta

## Purpose

Produces accurately timed subtitles for the narration by transcribing the voiceover locally, in a format that can be burned into the video.

## ADDED Requirements

### Requirement: Generate SRT from voiceover
The system SHALL transcribe the combined voiceover audio locally (no cloud transcription) and SHALL write a valid SubRip `subtitles.srt` file in the run workspace whose cues are in chronological order and do not overlap.

#### Scenario: Subtitles generated
- **WHEN** the subtitles step runs on a 60-second voiceover
- **THEN** `subtitles.srt` exists, parses as valid SRT, and its last cue ends no later than the end of the audio

### Requirement: Short, readable cues
The system SHALL split cues so that each holds at most a configurable number of words (default 6) and lasts no longer than 3 seconds, using word-level timestamps.

#### Scenario: Long sentence is split
- **WHEN** a single spoken sentence contains 18 words
- **THEN** it appears as at least 3 cues, each with 6 words or fewer

### Requirement: Configurable transcription model
The system SHALL use a configurable Whisper model size (default `base`) and the script language as the transcription language.

#### Scenario: Larger model selected
- **WHEN** the model size is configured as `small`
- **THEN** transcription uses the `small` model
