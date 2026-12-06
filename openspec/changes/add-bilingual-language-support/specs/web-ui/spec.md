# Spec Delta

## ADDED Requirements

### Requirement: Language picker
The Generate Video form SHALL ask for the video language (Bangla or English, defaulting to the configured language) before the voice provider and voice. The voice list SHALL show only voices that speak the chosen language (and multilingual ElevenLabs voices). Changing the language SHALL select that language's default voice. The topic field SHALL accept Bangla text.

#### Scenario: Opens in Bangla
- **WHEN** the user opens the Generate Video form on an install with the default language
- **THEN** Bangla is selected, `bn-BD-NabanitaNeural` is the selected voice, and English is available as the other choice

#### Scenario: Switch to English
- **WHEN** the user selects English with Edge TTS
- **THEN** the voice list contains only English voices and the English default voice is selected

#### Scenario: Switch to Bangla
- **WHEN** the user selects Bangla with Edge TTS
- **THEN** the voice list contains only `bn-BD` and `bn-IN` voices and `bn-BD-NabanitaNeural` is selected

#### Scenario: ElevenLabs model lacks Bangla
- **WHEN** the user selects Bangla and ElevenLabs while the configured model does not support Bangla
- **THEN** the form shows a message naming the model and the submit button is disabled

#### Scenario: Language shown on the job
- **WHEN** a Bangla job's page is opened
- **THEN** the job summary shows the language as Bangla
