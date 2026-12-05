# Spec Delta

## Purpose

Lets video jobs recover from a failed primary voice provider by using compatible local Coqui or Piper models, while keeping one consistent voice engine for the complete narration.

## ADDED Requirements

### Requirement: Ordered local fallback
When voiceover is enabled and the selected primary provider fails, the system SHALL try configured local fallback providers in order and report which provider produced the narration.

#### Scenario: Primary TTS fails
- **WHEN** synthesis with the selected primary provider fails and local fallbacks are configured
- **THEN** the system tries each ready, language-compatible fallback in configured order until one succeeds

#### Scenario: No fallback succeeds
- **WHEN** the primary provider and all configured fallbacks fail or are unavailable
- **THEN** the voiceover step fails with a safe, actionable error that identifies providers without exposing secrets

#### Scenario: Voiceover is disabled
- **WHEN** a job disables voiceover
- **THEN** the system skips the primary and fallback TTS providers

### Requirement: Consistent provider for a narration
The system SHALL use one provider for every scene in a job's narration and SHALL discard partial audio from a failed provider before retrying the complete narration with a fallback.

#### Scenario: A provider fails after producing some scenes
- **WHEN** the selected provider fails while synthesizing any scene
- **THEN** partial audio and timing artifacts from that attempt are removed before a fallback regenerates all scenes

### Requirement: Optional provider readiness
Coqui and Piper SHALL remain optional local engines; a fallback SHALL be considered ready only when its runtime and configured voice model are installed and compatible with the job language.

#### Scenario: Optional engine is not installed
- **WHEN** Coqui or Piper is absent from the environment or its configured model is missing
- **THEN** that engine is skipped with an actionable readiness hint and the application remains usable

#### Scenario: Configured model does not support the requested language
- **WHEN** a fallback model does not support the job's language
- **THEN** that model is skipped and the next configured fallback is considered

### Requirement: Bengali fallback support
For Bengali jobs, the system SHALL use Piper's default `bn_BD-google-medium` voice when Piper is installed, downloading and caching that voice on first fallback use unless automatic downloads are disabled. The system SHALL use Coqui only when its configured model explicitly supports Bengali.

#### Scenario: Bengali Piper voice is already cached
- **WHEN** the job language is Bengali and the Piper runtime is installed with its default voice cached
- **THEN** Piper synthesizes the narration locally without a network request

#### Scenario: Bengali Piper voice is missing
- **WHEN** the job language is Bengali, Piper is installed, the default voice is not cached, and automatic downloads are enabled
- **THEN** the system downloads the fixed `bn_BD-google-medium` voice from the official Piper voice catalog, caches it, and synthesizes the narration locally

#### Scenario: Bengali Piper voice auto-download is disabled
- **WHEN** the job language is Bengali and automatic voice downloads are disabled while the model is missing
- **THEN** Piper is skipped with a setup hint and the fallback chain continues

#### Scenario: Coqui model lacks Bengali support
- **WHEN** a Coqui model does not declare Bengali support
- **THEN** Coqui is skipped for the Bengali job and the fallback chain continues

### Requirement: Local model privacy and installation
The system SHALL run local fallback inference without sending narration text to a remote TTS service. Only the fixed configured voice model may be downloaded, and only through the Piper voice downloader with a bounded timeout and cache location.

#### Scenario: Local provider synthesizes speech
- **WHEN** Coqui or Piper is used
- **THEN** narration text is processed locally using an already-installed model

#### Scenario: Coqui model is missing
- **WHEN** a configured Coqui model is absent
- **THEN** generation reports the missing model and does not start a model download

#### Scenario: Piper voice download fails
- **WHEN** the fixed Bengali Piper voice download times out or fails
- **THEN** partial model files are removed, the error is safely reported, and the next fallback is tried
