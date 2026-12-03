# Spec Delta

## Purpose

Defines the languages the studio produces videos in (Bangla and English), how a language is named and resolved, and how voices, TTS models and the generated speech are checked against the chosen language.

## ADDED Requirements

### Requirement: Supported languages and codes
The system SHALL support exactly the languages `bn` (Bangla) and `en` (English), identified by ISO 639-1 code. It SHALL also accept the aliases `Bangla`, `Bengali`, `বাংলা` for `bn` and `English` for `en`, case-insensitively, wherever a language is configured or passed on the command line. Any other value SHALL be rejected with a message listing the accepted codes.

#### Scenario: Legacy name in configuration
- **WHEN** `.env` contains `LANGUAGE=English`
- **THEN** the configured language resolves to `en`

#### Scenario: Bangla alias
- **WHEN** the CLI is run with `--language Bengali`
- **THEN** the run uses language `bn`

#### Scenario: Unsupported language
- **WHEN** the CLI is run with `--language fr`
- **THEN** configuration fails with a message naming `bn` and `en` as the accepted values

### Requirement: Bangla is the default language
When no language is configured or requested, the system SHALL use `bn`, with narration in standard Bangladeshi Bangla. A configured `LANGUAGE` SHALL override this default, and a job's own language SHALL override both. A configured `TTS_VOICE` SHALL be used as the default voice only for jobs in the language of its locale; jobs in the other language SHALL use that language's registry default voice.

#### Scenario: Fresh install
- **WHEN** a job is created with no `language` and `.env` has no `LANGUAGE`
- **THEN** the job language is `bn` and the narration is standard Bangladeshi Bangla

#### Scenario: English on request
- **WHEN** a job is created with `language: "en"` on a Bangla-default install
- **THEN** the job runs in English with the English default voice

#### Scenario: English voice configured on a Bangla job
- **WHEN** `.env` has `TTS_VOICE=en-US-AriaNeural` and a `bn` job is created without a voice
- **THEN** the job uses `bn-BD-NabanitaNeural` and is not rejected

### Requirement: Voice language resolution
The system SHALL determine the languages each voice can speak: for Edge TTS from the voice locale's language part (`bn-BD` → `bn`); for ElevenLabs from the voice's verified languages when the provider reports them, and otherwise SHALL mark the voice as `multilingual`.

#### Scenario: Edge Bangla voice
- **WHEN** the voice list contains `bn-BD-NabanitaNeural` with locale `bn-BD`
- **THEN** that voice is listed with languages `["bn"]`

#### Scenario: ElevenLabs voice without language data
- **WHEN** an ElevenLabs voice has no verified languages
- **THEN** it is listed with languages `["multilingual"]`

### Requirement: Model language support
When ElevenLabs is configured, the system SHALL fetch the provider's model list, record which languages each text-to-speech model supports, and cache it for 24 hours. When model data cannot be fetched, the model's language support SHALL be treated as unknown rather than unsupported.

#### Scenario: Model list cached
- **WHEN** the options are requested twice within 24 hours
- **THEN** the ElevenLabs model list is fetched at most once

### Requirement: Bangla text preparation for speech
For `bn` narration, the system SHALL convert numbers in the text sent to the TTS engine into Bangla words, using the lakh/crore system, including Bangla and ASCII digits, decimals, percentages, the `৳` sign and standalone years from 1000 to 2100. The stored script SHALL NOT be changed. For `en` the text SHALL be sent unchanged.

#### Scenario: Lakh grouping
- **WHEN** a Bangla scene's narration contains `১,২৫,০০০`
- **THEN** the TTS engine receives `এক লাখ পঁচিশ হাজার` in its place

#### Scenario: Taka amount
- **WHEN** a Bangla scene's narration contains `৳৫০০`
- **THEN** the TTS engine receives `পাঁচশো টাকা` in its place

#### Scenario: English unchanged
- **WHEN** an English scene's narration contains `125,000`
- **THEN** the TTS engine receives `125,000`

### Requirement: Spoken-language check
After the voiceover is produced, and unless disabled with `VERIFY_TTS_LANGUAGE=false`, the system SHALL detect the spoken language of the first 30 seconds locally. If another language is detected with probability 0.6 or higher, the voiceover step SHALL fail with a message naming the expected and detected languages. If the detector is not installed, the system SHALL log a warning and continue.

#### Scenario: Wrong language detected
- **WHEN** a `bn` job's voiceover is detected as `en` with probability 0.92
- **THEN** the voiceover step fails with `expected bn, detected en` and rendering does not start

#### Scenario: Check disabled
- **WHEN** `VERIFY_TTS_LANGUAGE=false`
- **THEN** no language detection runs
