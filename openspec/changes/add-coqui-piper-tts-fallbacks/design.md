# Design

## Context

The current voiceover pipeline synthesizes each scene in `fast_api/pipeline/tts.py` using the selected Edge or ElevenLabs provider, then normalizes audio through FFmpeg. `Settings.tts_provider` and CLI choices are restricted to those providers. The existing options response already exposes provider readiness, while the web form displays those options.

Coqui and Piper are large optional local runtimes with separately installed voice models. The `coqui-tts` fork documents Python 3.10–3.14 support and asks users to install PyTorch separately. Its XTTS-v2 model supports 17 languages but does not list Bengali. Piper's official voice catalog includes a Bengali Bangladesh `bn_BD` model. These constraints mean readiness must be model- and language-aware rather than based only on whether a Python package imports.

## Goals / Non-Goals

**Goals:**
- Use Coqui and Piper as ordered, opt-in fallbacks after Edge or ElevenLabs fails.
- Keep the selected primary provider and existing UI selection behavior unchanged.
- Keep every scene in one narration on the same provider.
- Allow locally installed, user-selected models and expose safe setup/readiness hints.
- Keep Coqui optional and make the default Bengali Piper voice download automatically on first fallback use, with a disable switch and bounded cache.

**Non-Goals:**
- Train models, bundle model weights, provide voice cloning, or add remote TTS services.
- Guarantee Coqui Bengali synthesis without a configured Bengali-capable model.
- Change routes, database schema, job payloads, or frozen backend folders.

## Decisions

- Add an ordered `TTS_FALLBACK_PROVIDERS` setting, accepting `coqui` and `piper`; default order is `coqui,piper`. The selected `TTS_PROVIDER` remains the primary. Unrecognized values fail configuration validation.
- Configure Coqui by local model/config paths and language metadata. Configure Piper with a model cache directory and the fixed default Bengali voice `bn_BD-google-medium`; when missing, use Piper's supported downloader to fetch the model and config into a temporary directory, then move them into the cache only after both files are complete. No model artifacts are committed.
- Enable first-use Bengali voice download by default when Piper fallback is attempted; `PIPER_AUTO_DOWNLOAD=false` disables it. Downloads are only for the fixed voice identifier, time out after a configurable bound, and never include narration text. Piper's official catalog lists the model at about 77 MB.
- Keep `coqui-tts`/PyTorch and `piper-tts` in separate optional requirements files, leaving base `requirements.txt` unchanged. Provider adapters import dependencies lazily and cache loaded models per worker.
- Before synthesis, determine which configured fallbacks have an importable runtime and language support. A missing Bengali Piper voice is a downloadable state when auto-download is enabled; status/options must distinguish it from a ready cached voice and from disabled downloads. Add readiness hints to existing provider/status shapes rather than introducing routes or new response structures.
- Run the primary provider for the complete voiceover first. If any scene fails, remove all audio, normalized WAV, durations, concat, and language-check artifacts from that attempt, then retry every scene with the next ready fallback. Do not catch cancellation or process-shutdown signals as provider failures.
- Normalize local-provider output through the existing FFmpeg path so downstream duration measurement, subtitles, and rendering stay unchanged.
- Include clear model license and source fields in documentation and readiness hints when possible; users remain responsible for selecting a model they are allowed to use.

## Risks / Trade-offs

- [Coqui can require substantial PyTorch/model storage] → Keep it optional and explain CPU/GPU installation and model setup separately from the base requirements.
- [A Coqui checkpoint may not declare supported language metadata consistently] → Require an explicit configured language for Coqui and skip ambiguous configurations rather than risk wrong-language speech.
- [Local inference can be slow or run out of memory] → Reuse one model instance per worker and return a safe provider failure so the next fallback is attempted.
- [A primary failure after producing audio may leave mixed-provider artifacts] → Retry the whole narration and clear all intermediates before each fallback attempt.
- [First Bengali voice use requires network access and about 77 MB of storage] → Bound the download, expose the cache location and opt-out, and fall through safely on failure.
- [Some Piper voices have different licenses or quality levels] → Download only the documented default voice; do not bundle weights, and document its model card/license source.

## Migration Plan

Existing installations keep Edge/ElevenLabs behavior when local provider runtimes are absent. After installing the optional Piper runtime, the first Bengali fallback downloads and caches the default voice unless opted out; Coqui models remain user-installed. Removing the optional settings or dependencies returns to current provider behavior without schema migration.

## References

- Coqui installation and optional PyTorch guidance: https://coqui-tts.readthedocs.io/en/latest/installation.html
- Coqui XTTS language list: https://coqui-tts.readthedocs.io/en/latest/models/xtts.html
- Piper voices and model catalog: https://github.com/rhasspy/piper/blob/master/VOICES.md
- Piper Python inference API: https://github.com/rhasspy/piper/blob/master/docs/API_PYTHON.md
