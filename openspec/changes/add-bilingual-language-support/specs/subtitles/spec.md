# Spec Delta

## MODIFIED Requirements

### Requirement: Configurable transcription model
The system SHALL use a configurable Whisper model size (default `base`) and SHALL pass the Whisper code of the job language from the language registry as the transcription language.

#### Scenario: Larger model selected
- **WHEN** the model size is configured as `small`
- **THEN** transcription uses the `small` model

#### Scenario: Bangla job
- **WHEN** the job language is `bn`, whether configured as `bn`, `Bangla` or `Bengali`
- **THEN** transcription runs with language `bn`
