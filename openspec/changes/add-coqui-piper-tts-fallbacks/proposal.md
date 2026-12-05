# Proposal

## Why

Voiceover generation currently supports Edge TTS and ElevenLabs only, so a provider outage or missing network access can stop a video job. Adding local Coqui and Piper fallbacks will make voiceover generation more resilient and allow offline speech synthesis when compatible models are installed.

## What Changes

- Add optional Coqui and Piper local TTS adapters to the FastAPI pipeline.
- Add an ordered fallback configuration and use it only after the selected primary provider fails.
- Keep fallback attempts consistent across every scene in one voiceover so the finished narration does not switch voices mid-video.
- Report provider readiness and supported-language/model information through the existing options contract and web UI.
- Keep Coqui optional and make Bengali Piper plug-and-play: when its optional runtime is installed, download the default Bengali voice on the first required fallback and cache it for later jobs.

## Capabilities

### New Capabilities

- `local-tts-fallbacks`: Local Coqui and Piper fallback behavior, readiness, language compatibility, and voiceover consistency.

### Modified Capabilities

None.

## Impact

- Affects `fast_api/` pipeline settings, TTS synthesis, CLI preflight, API options, tests, optional dependency groups, and documentation.
- Affects `web/` TTS readiness hints and provider fallback display through the existing options response; no new route or database schema is required.
- `rust_api/` and `laravel_rust_api/` remain unchanged.
