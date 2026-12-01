# Spec Delta

## Purpose

Synthesises spoken narration audio from a script and reports how long each scene's narration lasts, so footage can be timed to the voice.

## ADDED Requirements

### Requirement: Synthesise narration per scene
The system SHALL synthesise each scene's narration to a separate audio file and SHALL produce one combined voiceover audio file for the whole script, with scenes in script order.

#### Scenario: Voiceover produced
- **WHEN** a script with 4 scenes is voiced
- **THEN** 4 scene audio files and one combined voiceover file exist in the run workspace

### Requirement: Report scene durations
The system SHALL record the measured duration of each scene's narration audio in the run workspace, so that rendering can match each scene's footage to its narration.

#### Scenario: Durations recorded
- **WHEN** voiceover completes
- **THEN** the run workspace contains each scene's duration in seconds, and the durations sum to the combined voiceover duration (within 0.1 s per scene)

### Requirement: Configurable voice, rate and pitch
The system SHALL use a configurable voice name (default `en-US-AriaNeural`) and SHALL accept optional speaking-rate and pitch adjustments.

#### Scenario: Custom voice
- **WHEN** the voice is configured as `en-GB-RyanNeural`
- **THEN** the narration is synthesised with that voice

#### Scenario: Unknown voice
- **WHEN** the voice is configured as a name the TTS engine does not offer
- **THEN** the step fails with an error naming the invalid voice

### Requirement: Retry transient synthesis failures
The system SHALL retry a failed scene synthesis up to 3 times before failing the step.

#### Scenario: Transient network error
- **WHEN** synthesis of scene 2 fails once with a network error and then succeeds
- **THEN** the voiceover step completes successfully
