# Spec Delta

## Purpose

Provides optional AI-created scene visuals when stock search cannot find a suitable clip or photo, while keeping the video pipeline's source records, output rendering, and non-AI fallback behavior intact.

## ADDED Requirements

### Requirement: Creator can opt into scene image or video generation
The system SHALL let a creator choose stock-only visuals, AI image fallback, or AI video fallback when creating a video. Stock-only SHALL remain the default, and the selected mode SHALL be stored with the job.

#### Scenario: Default job uses stock-only visuals
- **WHEN** a creator submits a job without choosing a visual-generation mode
- **THEN** the job uses stock-only visuals and does not call an AI generation provider

#### Scenario: Creator selects AI image fallback
- **WHEN** a creator selects image generation
- **THEN** each scene may use a generated image only after stock video and photo search have no usable unique result

#### Scenario: Creator selects AI video fallback
- **WHEN** a creator selects video generation
- **THEN** each scene may use a generated video only after stock video and photo search have no usable unique result

### Requirement: Generated scene visuals match the scene and output canvas
The system SHALL generate one visual for an eligible scene from its scene description and visual keyword, using the job's canvas aspect ratio and the selected image or video model.

#### Scenario: Generation receives scene context
- **WHEN** a scene has no usable stock result and generation is enabled
- **THEN** the provider request contains that scene's description and visual keyword and the job's aspect ratio

#### Scenario: Video generation does not replace narration audio
- **WHEN** a generated video scene is added to a job
- **THEN** its source audio is removed or ignored so the configured voiceover and music remain the job's audio sources

### Requirement: Generated outputs are validated and retained with provenance
The system SHALL validate generated output type and non-empty content, store it under the job workspace, and record the scene kind, provider, model, and generation mode without storing credentials.

#### Scenario: Image output is retained
- **WHEN** a provider returns a valid image for a scene
- **THEN** the pipeline downloads it to that scene's workspace image file and records it as a generated photo source

#### Scenario: Video output is retained
- **WHEN** a provider returns a valid video for a scene
- **THEN** the pipeline downloads it to that scene's workspace video file and records it as generated video footage

#### Scenario: Invalid output is rejected
- **WHEN** a provider returns an unsupported content type, empty file, or malformed output URL
- **THEN** the output is rejected and the pipeline continues through the configured deterministic fallback path

### Requirement: Provider configuration and failures are handled safely
The system SHALL use a server-side Replicate token and configurable model identifiers, never expose credentials to the browser or logs, and continue through the existing photo and text-card fallback path when generation is unavailable or fails. Each job SHALL cap AI-generated scenes at a configurable maximum that defaults to three.

#### Scenario: Provider is not configured
- **WHEN** AI generation is selected without a Replicate token
- **THEN** the job logs a credential-safe warning and proceeds to the next configured fallback without making a provider request

#### Scenario: Provider request fails or times out
- **WHEN** a Replicate prediction fails, is canceled, or exceeds its time limit
- **THEN** the pipeline records a credential-safe warning and proceeds to the next configured fallback

#### Scenario: Per-job generation limit is reached
- **WHEN** the configured maximum number of generated scenes has already been reached
- **THEN** later unmatched scenes skip AI generation and use the next configured fallback

#### Scenario: Options report readiness without exposing secrets
- **WHEN** the studio requests generation options
- **THEN** the API reports whether generation is configured and the supported modes without returning the token

### Requirement: Studio exposes generation choices and source labels
The system SHALL expose visual-generation mode in the video-creation form and identify generated images and videos in the scene source list.

#### Scenario: Creator selects generation mode in the studio
- **WHEN** the studio loads supported job options
- **THEN** it offers stock-only, generated image fallback, and generated video fallback choices and submits the selected mode with the job

#### Scenario: Generated source appears in job provenance
- **WHEN** a generated image or video is returned by the sources API
- **THEN** the studio labels it as AI-generated and shows its model while omitting nonexistent stock license links
