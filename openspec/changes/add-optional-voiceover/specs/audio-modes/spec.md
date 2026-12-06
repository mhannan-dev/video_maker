# Spec Delta

## Purpose

Let creators choose narrated, background-music-only or silent videos while keeping scene timing,
subtitle behavior, progress reporting and resumed output consistent with that choice.

## ADDED Requirements

### Requirement: Optional narration
The system SHALL let creators enable or disable voiceover for each Generate Video. Narration SHALL
remain enabled by default unless an installation default or explicit request disables it.
Existing persisted jobs without the option SHALL retain narrated behavior. Disabling narration
SHALL skip speech synthesis and transcription and normalize subtitles to off.

#### Scenario: Create without voiceover
- **WHEN** a creator submits a video with voiceover disabled
- **THEN** the saved job records voiceover and subtitles as disabled, neither speech synthesis nor
  transcription runs, and those progress steps are reported as skipped

#### Scenario: Request conflicting subtitles
- **WHEN** a request disables voiceover but enables subtitles
- **THEN** the effective and persisted subtitle setting is false and no captions are generated

#### Scenario: Existing narrated job
- **WHEN** an existing persisted job has no voiceover option
- **THEN** it retains its narrated behavior even if installation defaults later disable narration

### Requirement: Independent background music
The system SHALL preserve the creator's background-music choice independently of voiceover.
Without narration it SHALL render the selected music at the configured music volume without
speech ducking. With both voiceover and music disabled or unavailable, it SHALL render a valid
video-only MP4 without an audio stream.

#### Scenario: Background music only
- **WHEN** voiceover is off and an available background track is selected
- **THEN** the output contains that music, no synthesized voice or source-clip audio, and no
  speech-ducking effect

#### Scenario: Silent video
- **WHEN** voiceover is off and music is disabled or no random track is available
- **THEN** generation succeeds with a playable video-only MP4 and no narration or caption dependency

#### Scenario: Existing narration and music
- **WHEN** both voiceover and music are enabled
- **THEN** existing narration mixing, measured audio timing and music-ducking behavior are preserved

### Requirement: Non-narrated scene timing
For a non-narrated video, the system SHALL derive positive scene durations from the requested
video length without creating or probing a voiceover file. Its rendered duration SHALL match
that length to within one output frame, with scenes allocated as evenly as possible. An
impossible scene count/duration combination SHALL fail clearly before replacing timing data.

#### Scenario: Render without audio timings
- **WHEN** voiceover is disabled and no voiceover or measured speech-duration files exist
- **THEN** scene timing is generated from the requested video duration and rendering succeeds

#### Scenario: Duration cannot accommodate all scenes
- **WHEN** the requested duration cannot allocate at least one output frame per scene
- **THEN** generation fails with a clear timing error without replacing valid existing timing data

### Requirement: Mode-aware dependencies
Narration-disabled jobs SHALL NOT require a TTS provider key, selected voice, speech synthesis,
Whisper or FFmpeg subtitle support. Storyboard generation, stock-media credentials and general
FFmpeg/ffprobe dependencies SHALL retain their existing requirements. Setup hints SHALL reflect
the active narration and subtitle choices.

#### Scenario: No TTS credentials
- **WHEN** voiceover is off, the configured TTS provider has no key, and other required inputs exist
- **THEN** the missing TTS key does not prevent generation

#### Scenario: No transcription installation
- **WHEN** voiceover is off and transcription/subtitle-rendering support is unavailable
- **THEN** the job can still render without subtitles

### Requirement: Persist mode across execution and resume
The API, worker and CLI SHALL use the same effective narration/subtitle options. Resuming an
unchanged job SHALL preserve its audio mode. An explicitly changed mode SHALL invalidate obsolete
timing/render completion instead of reusing media with the wrong narration, without unnecessarily
repeating script or footage generation.

#### Scenario: Resume without narration
- **WHEN** an interrupted non-narrated job is resumed
- **THEN** it continues without TTS or transcription and uses non-narrated scene timings

#### Scenario: Switch a CLI workspace from narrated to silent
- **WHEN** a previously narrated workspace is explicitly resumed with voiceover and music off
- **THEN** old voiceover/subtitle artifacts do not enter the new output and the final render is rebuilt

### Requirement: Expose the choice in studio and API
The Generate Video form SHALL expose a Voiceover on/off control. Turning it off SHALL hide or disable
voice/provider controls, switch subtitles off and prevent enabling them until voiceover is on.
Turning voiceover back on SHALL leave subtitles off until explicitly selected. Job details SHALL
show the saved audio mode. The existing API SHALL accept and return the optional boolean mode.

#### Scenario: Change controls
- **WHEN** a creator disables voiceover on the Generate Video form
- **THEN** subtitles switch off, narration-specific controls no longer apply, and the music choice
  remains available

#### Scenario: Enable narration again
- **WHEN** the creator turns voiceover back on
- **THEN** narration controls become available and subtitles remain off until explicitly enabled
