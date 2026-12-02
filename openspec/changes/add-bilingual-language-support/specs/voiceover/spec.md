# Spec Delta

## MODIFIED Requirements

### Requirement: Configurable voice, rate and pitch
The system SHALL use the job's voice, or the default voice for the job language when none is given (`bn-BD-NabanitaNeural` for `bn`, `en-US-AriaNeural` for `en` with Edge TTS), and SHALL accept optional speaking-rate and pitch adjustments. An Edge TTS voice whose locale is not a locale of the job language SHALL be rejected before synthesis.

#### Scenario: Custom voice
- **WHEN** the voice is configured as `en-GB-RyanNeural` for an `en` job
- **THEN** the narration is synthesised with that voice

#### Scenario: Unknown voice
- **WHEN** the voice is configured as a name the TTS engine does not offer
- **THEN** the step fails with an error naming the invalid voice

#### Scenario: Voice in the wrong language
- **WHEN** a `bn` job uses the Edge voice `en-US-AriaNeural`
- **THEN** the step fails before synthesis with an error naming the voice's locale and the job language

## ADDED Requirements

### Requirement: ElevenLabs language handling
For ElevenLabs, the system SHALL use a model that supports the job language (the configured model, or a per-language override such as `ELEVENLABS_MODEL_ID_BN`), SHALL send the job language as `language_code` when the model supports language enforcement, and SHALL fail before synthesis when the model is known not to support the language.

#### Scenario: Model without Bangla
- **WHEN** a `bn` job uses an ElevenLabs model whose language list does not include Bangla
- **THEN** the step fails before any synthesis request with a message naming the model

#### Scenario: Language enforced
- **WHEN** a `bn` job uses a model that supports language enforcement
- **THEN** each synthesis request includes `language_code` `bn`

### Requirement: Voice list fetched once per run
The system SHALL fetch the Edge TTS voice list at most once per voiceover step, not once per scene.

#### Scenario: Ten scenes
- **WHEN** a script with 10 scenes is voiced with Edge TTS
- **THEN** the voice list is requested once
