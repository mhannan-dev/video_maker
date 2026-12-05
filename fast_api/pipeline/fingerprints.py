"""Public generation inputs used to validate reusable stage artifacts."""
import hashlib

from .workspace import read_json

DEFAULT_TTS_FALLBACK_PROVIDERS = ("coqui", "piper")


def narration_options(settings):
    model_id = (
        settings.elevenlabs_model_id_bn or settings.elevenlabs_model_id
        if settings.language == "bn"
        else settings.elevenlabs_model_id
    )
    options = {"provider": settings.tts_provider,
               "voice": settings.elevenlabs_voice_id if settings.tts_provider == "elevenlabs" else settings.tts_voice,
               "model": model_id if settings.tts_provider == "elevenlabs" else None,
               "rate": settings.tts_rate if settings.tts_provider == "edge" else None,
               "pitch": settings.tts_pitch if settings.tts_provider == "edge" else None,
               "language": settings.language, "scene_gap": settings.scene_gap}
    # Preserve the pre-fallback fingerprint for the default chain so existing
    # finished narrations do not all become stale after this optional feature.
    if (settings.tts_provider != "edge"
            or tuple(settings.tts_fallback_providers) != DEFAULT_TTS_FALLBACK_PROVIDERS):
        options.update({
            "fallback_providers": list(settings.tts_fallback_providers),
            "coqui_model_path": settings.coqui_tts_model_path or None,
            "coqui_config_path": settings.coqui_tts_config_path or None,
            "coqui_language": settings.coqui_tts_language or None,
            "coqui_speaker": settings.coqui_tts_speaker or None,
            "piper_data_dir": settings.piper_data_dir or None,
            "piper_auto_download": settings.piper_auto_download,
        })
    return options


def caption_options(settings):
    return {"model": settings.whisper_model, "language": settings.language,
            "max_words": settings.sub_max_words}


def speech_inputs(workspace, options):
    script = read_json(workspace.script)
    return {"settings": options, "narration": [scene.get("narration") for scene in script["scenes"]]}


def caption_inputs(workspace, options):
    digest = hashlib.sha256()
    if not workspace.voiceover.is_file():
        return {"settings": options, "audio": None}
    with workspace.voiceover.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"settings": options, "audio": digest.hexdigest()}
