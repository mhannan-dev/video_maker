# Tasks

## 1. Configuration and local providers

- [x] 1.1 Add validated `TTS_FALLBACK_PROVIDERS`, local model paths, and language settings; verify defaults, precedence, and invalid-provider tests in `tests/test_config.py`.
- [x] 1.2 Add separate optional dependency files for Coqui and Piper and document local model setup without bundling weights; verify Piper runtime setup plus first-use Bengali voice auto-download are documented in `fast_api/README.md`.
- [x] 1.3 Implement lazy Coqui and Piper adapters that emit audio compatible with the existing pipeline; verify unit tests mock model loading, synthesis output, unsupported language, missing package/model, and provider errors.
- [x] 1.4 Download and cache the fixed Bengali Piper voice on first fallback use with a timeout, temp-file cleanup, and `PIPER_AUTO_DOWNLOAD` opt-out; verify cached, downloaded, disabled, corrupt/partial and network-failure cases using mocked downloader calls.

## 2. Voiceover fallback behavior

- [x] 2.1 Implement configured fallback ordering after primary TTS failure; verify tests cover primary success, ordered fallback success, exhausted fallbacks, and disabled voiceover.
- [x] 2.2 Ensure one provider handles the complete narration and clear partial artifacts before fallback retries; verify a simulated later-scene failure regenerates all scenes with one provider.
- [x] 2.3 Preserve existing audio normalization, duration, subtitle, resume, and error behavior; verify existing voiceover and pipeline tests pass.

## 3. Readiness and web feedback

- [x] 3.1 Report Coqui/Piper installation and model/language readiness through the existing options/status contract; verify API tests expose safe actionable hints without secrets.
- [x] 3.2 Update the studio readiness UI to show configured local fallback availability without making optional fallback dependencies block job submission; verify provider/form component tests pass.

## 4. Integration and review

- [x] 4.1 Document Bengali Piper setup (`bn_BD-google-medium`), first-use download size/cache/opt-out, Coqui Bengali model requirements, model licensing, CPU/GPU setup, and privacy behavior; verify docs match the advertised readiness behavior.
- [x] 4.2 Run focused config, provider, voiceover, API, and web tests plus `openspec validate add-coqui-piper-tts-fallbacks --strict`; verify all automated checks pass.
- [ ] 4.3 Human review with locally installed compatible Coqui and Piper models: force primary TTS failure and confirm the complete Bengali narration uses a single local fallback provider and renders successfully. (Pending: neither runtime/model is installed in this environment.)
