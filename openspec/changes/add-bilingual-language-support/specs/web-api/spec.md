# Spec Delta

## ADDED Requirements

### Requirement: Language on job creation
`POST /api/jobs` SHALL accept an optional `language` (`bn` or `en`). It SHALL return `422` naming `language` for any other value; `422` naming `voice` when the voice does not speak the language (an Edge voice from another locale, or an ElevenLabs voice whose verified languages exclude it and that is not multilingual); and `422` naming `tts_provider` when the ElevenLabs model is known not to support the language. No job SHALL be created when any check fails.

#### Scenario: Matching Bangla voice
- **WHEN** a client posts `{"topic": "ঢাকার যানজট", "language": "bn", "tts_provider": "edge", "voice": "bn-BD-PradeepNeural"}`
- **THEN** the response is `201` and the job's options contain language `bn`

#### Scenario: Mismatched voice
- **WHEN** a client posts language `bn` with the Edge voice `en-US-AriaNeural`
- **THEN** the response is `422` naming `voice` and no job is created

#### Scenario: Default voice for language
- **WHEN** a client posts language `bn` with provider `edge` and no voice
- **THEN** the job uses `bn-BD-NabanitaNeural`

### Requirement: Language-aware options
`GET /api/options` SHALL return the supported languages with names, the default language, and for each TTS provider its voices in one shape (`provider`, `voice_id`, `label`, `locale`, `languages`, `gender`), plus the ElevenLabs models with their supported languages when known. Edge voices whose language is not supported SHALL be omitted. If a provider's voice list cannot be fetched, the response SHALL still succeed and include the default voice for each language.

#### Scenario: Options include languages
- **WHEN** the options are requested
- **THEN** the response lists `bn` and `en` and every listed Edge voice has `languages` containing one of them

#### Scenario: Voice service unreachable
- **WHEN** the Edge voice list cannot be fetched
- **THEN** the response still succeeds and lists `bn-BD-NabanitaNeural` and `en-US-AriaNeural`
