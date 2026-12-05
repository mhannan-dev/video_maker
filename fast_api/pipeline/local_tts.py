"""Optional local TTS providers and the fixed Bengali Piper voice cache."""

from __future__ import annotations

from functools import lru_cache
import importlib.util
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from .config import Settings

logger = logging.getLogger(__name__)
PIPER_BENGALI_VOICE = "bn_BD-google-medium"
_piper_download_lock = threading.Lock()


class LocalTTSUnavailable(RuntimeError):
    """A local provider is not installed or cannot serve this language."""


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _piper_data_dir(settings: Settings) -> Path:
    if settings.piper_data_dir.strip():
        return Path(settings.piper_data_dir).expanduser().resolve()
    return (Path.home() / ".cache" / "video_maker" / "piper").resolve()


def piper_voice_paths(settings: Settings) -> tuple[Path, Path]:
    base = _piper_data_dir(settings)
    return base / f"{PIPER_BENGALI_VOICE}.onnx", base / f"{PIPER_BENGALI_VOICE}.onnx.json"


def piper_voice_cached(settings: Settings) -> bool:
    model, config = piper_voice_paths(settings)
    return _valid_piper_voice(model, config)


def _valid_piper_voice(model: Path, config: Path) -> bool:
    try:
        if not model.is_file() or not 1_000_000 <= model.stat().st_size <= 120_000_000:
            return False
        if not config.is_file() or config.stat().st_size > 1_000_000:
            return False
        metadata = json.loads(config.read_text(encoding="utf-8"))
        return str(metadata.get("language", {}).get("code", "")).lower() in {"bn", "bn_bd"}
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def fallback_status(settings: Settings, language: str | None = None) -> list[dict[str, str | bool]]:
    """Return safe provider setup state without loading models or accessing network."""
    language = (language or settings.language).split("-", 1)[0].lower()
    enabled = settings.tts_fallback_providers
    result: list[dict[str, str | bool]] = []
    if "coqui" in enabled:
        runtime = _module_available("TTS")
        model_ready = bool(
            settings.coqui_tts_model_path
            and settings.coqui_tts_config_path
            and Path(settings.coqui_tts_model_path).is_file()
            and Path(settings.coqui_tts_config_path).is_file()
            and settings.coqui_tts_language.lower() == language
        )
        ready = runtime and model_ready
        hint = "Coqui fallback is ready" if ready else (
            "Install fast_api/requirements-tts-coqui.txt, configure a local model/config, "
            "and set COQUI_TTS_LANGUAGE to the job language"
        )
        result.append({"id": "coqui", "label": "Coqui", "ready": ready, "hint": hint})
    if "piper" in enabled:
        runtime = _module_available("piper")
        cached = piper_voice_cached(settings)
        compatible = language == "bn"
        ready = runtime and compatible and (cached or settings.piper_auto_download)
        if not runtime:
            hint = "Install fast_api/requirements-tts-piper.txt to enable Piper"
        elif not compatible:
            hint = "The automatic Piper voice currently supports Bengali (bn) only"
        elif cached:
            hint = f"Piper {PIPER_BENGALI_VOICE} is cached and ready"
        elif settings.piper_auto_download:
            hint = "Piper will download its Bengali voice (about 77 MB) on first fallback use"
        else:
            hint = "Enable PIPER_AUTO_DOWNLOAD or install the bn_BD-google-medium voice manually"
        result.append({"id": "piper", "label": "Piper", "ready": ready, "hint": hint})
    return result


def ensure_piper_bengali_voice(settings: Settings) -> Path:
    """Ensure the fixed Bengali voice is cached using Piper's official downloader."""
    model_path, config_path = piper_voice_paths(settings)
    if _valid_piper_voice(model_path, config_path):
        return model_path
    if not settings.piper_auto_download:
        raise LocalTTSUnavailable("PIPER_AUTO_DOWNLOAD is disabled and the Bengali voice is not cached")
    if not _module_available("piper"):
        raise LocalTTSUnavailable("Install fast_api/requirements-tts-piper.txt to enable Piper")

    base = model_path.parent
    base.mkdir(parents=True, exist_ok=True)
    with _piper_download_lock:
        if _valid_piper_voice(model_path, config_path):
            return model_path
        model_path.unlink(missing_ok=True)
        config_path.unlink(missing_ok=True)
        with tempfile.TemporaryDirectory(prefix="piper-download-", dir=base) as temporary:
            staging = Path(temporary)
            command = [
                sys.executable, "-m", "piper.download_voices", PIPER_BENGALI_VOICE,
                "--data-dir", str(staging),
            ]
            try:
                completed = subprocess.run(
                    command, capture_output=True, text=True, timeout=settings.piper_download_timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise LocalTTSUnavailable("Piper Bengali voice download timed out") from exc
            except OSError as exc:
                raise LocalTTSUnavailable("Could not start the Piper Bengali voice downloader") from exc
            if completed.returncode != 0:
                raise LocalTTSUnavailable("Piper Bengali voice download failed")
            staged_model = staging / model_path.name
            staged_config = staging / config_path.name
            try:
                if not staged_model.is_file() or not 1_000_000 <= staged_model.stat().st_size <= 120_000_000:
                    raise LocalTTSUnavailable("Downloaded Piper Bengali model has an invalid size")
                if not staged_config.is_file() or staged_config.stat().st_size > 1_000_000:
                    raise LocalTTSUnavailable("Downloaded Piper Bengali model config is invalid")
                metadata = json.loads(staged_config.read_text(encoding="utf-8"))
                if str(metadata.get("language", {}).get("code", "")).lower() not in {"bn", "bn_bd"}:
                    raise LocalTTSUnavailable("Downloaded Piper voice is not a Bengali model")
            except (OSError, ValueError, TypeError) as exc:
                raise LocalTTSUnavailable("Downloaded Piper Bengali voice files are incomplete") from exc
            os.replace(staged_config, config_path)
            os.replace(staged_model, model_path)
    return model_path


@lru_cache(maxsize=4)
def _load_piper(model_path: str):
    from piper import PiperVoice

    return PiperVoice.load(model_path)


@lru_cache(maxsize=2)
def _load_coqui(model_path: str, config_path: str):
    from TTS.api import TTS

    return TTS(model_path=model_path, config_path=config_path, progress_bar=False, gpu=False)


def synthesize_piper(text: str, out_path: Path, settings: Settings, language: str) -> None:
    if language.split("-", 1)[0].lower() != "bn":
        raise LocalTTSUnavailable("The configured Piper fallback voice supports Bengali only")
    model = ensure_piper_bengali_voice(settings)
    voice = _load_piper(str(model))
    import wave

    with wave.open(str(out_path), "wb") as wav_file:
        voice.synthesize_wav(text, wav_file)
    if not out_path.is_file() or out_path.stat().st_size < 44:
        raise LocalTTSUnavailable("Piper returned empty audio")


def synthesize_coqui(text: str, out_path: Path, settings: Settings, language: str) -> None:
    if not settings.coqui_tts_model_path or not settings.coqui_tts_config_path:
        raise LocalTTSUnavailable("Configure COQUI_TTS_MODEL_PATH and COQUI_TTS_CONFIG_PATH")
    if settings.coqui_tts_language.lower() != language.split("-", 1)[0].lower():
        raise LocalTTSUnavailable("The configured Coqui model does not support this language")
    model_path = Path(settings.coqui_tts_model_path).expanduser().resolve()
    config_path = Path(settings.coqui_tts_config_path).expanduser().resolve()
    if not model_path.is_file() or not config_path.is_file():
        raise LocalTTSUnavailable("The configured Coqui model or config file is missing")
    model = _load_coqui(str(model_path), str(config_path))
    kwargs = {"text": text, "file_path": str(out_path), "language": settings.coqui_tts_language}
    if settings.coqui_tts_speaker:
        kwargs["speaker"] = settings.coqui_tts_speaker
    model.tts_to_file(**kwargs)
    if not out_path.is_file() or out_path.stat().st_size < 44:
        raise LocalTTSUnavailable("Coqui returned empty audio")


def synthesize_local(provider: str, text: str, out_path: Path, settings: Settings, language: str) -> None:
    if provider == "piper":
        synthesize_piper(text, out_path, settings, language)
    elif provider == "coqui":
        synthesize_coqui(text, out_path, settings, language)
    else:
        raise ValueError(f"Unknown local TTS provider: {provider}")
