"""Normalize provider voice and model responses for language-aware options."""

from pipeline.languages import LANGUAGES, resolve
from pipeline.tts import LANGUAGE_CODE_MODELS


def _language_code(value):
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = value.strip()
    if candidate.casefold() in LANGUAGES:
        return candidate.casefold()
    try:
        return resolve(candidate).code
    except ValueError:
        return None


def edge_voices(items):
    """Return supported Edge voices in the public provider-neutral shape."""
    result = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        voice_id = item.get("ShortName") or item.get("voice_id") or item.get("name")
        locale = item.get("Locale") or item.get("locale")
        if not isinstance(voice_id, str) or not isinstance(locale, str):
            continue
        code = locale.split("-", 1)[0].casefold()
        if code not in LANGUAGES:
            continue
        result.append({
            "provider": "edge", "voice_id": voice_id,
            "label": voice_id.removesuffix("Neural"), "locale": locale,
            "languages": [code], "gender": item.get("Gender") or item.get("gender") or "Unknown",
            "models": [],
        })
    return result


def elevenlabs_voices(items):
    """Normalize ElevenLabs voices; missing language metadata stays unknown."""
    result = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        voice_id, name = item.get("voice_id"), item.get("name")
        if not isinstance(voice_id, str) or not voice_id:
            continue
        labels = item.get("labels") if isinstance(item.get("labels"), dict) else {}
        verified = item.get("verified_languages")
        languages = ["multilingual"] if not verified else []
        unknown = False
        models = set()
        if isinstance(verified, list):
            for entry in verified:
                if not isinstance(entry, dict):
                    unknown = True
                    continue
                code_value = entry.get("language_id") or entry.get("language")
                code = _language_code(code_value)
                if code:
                    languages.append(code)
                elif not isinstance(code_value, str) or not code_value.strip():
                    unknown = True
                model = entry.get("model_id")
                if isinstance(model, str) and model:
                    models.add(model)
        elif verified:
            unknown = True
        result.append({
            "provider": "elevenlabs", "voice_id": voice_id,
            "label": name if isinstance(name, str) and name else voice_id,
            "locale": labels.get("language") if isinstance(labels.get("language"), str) else "",
            "languages": None if unknown else sorted(set(languages)),
            "gender": labels.get("gender") if isinstance(labels.get("gender"), str) else "Unknown",
            "models": sorted(models),
        })
    return result


def elevenlabs_models(items):
    """Return TTS model metadata, preserving unknown fields as null."""
    result = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        model_id = item.get("model_id")
        if not isinstance(model_id, str) or not model_id:
            continue
        can_do = item.get("can_do_text_to_speech")
        can_do = can_do if isinstance(can_do, bool) else None
        raw_languages = item.get("languages")
        languages = None
        if isinstance(raw_languages, list):
            parsed, unknown = set(), False
            for language in raw_languages:
                if not isinstance(language, dict):
                    unknown = True
                    continue
                code_value = language.get("language_id") or language.get("language")
                code = _language_code(code_value)
                if code:
                    parsed.add(code)
                elif not isinstance(code_value, str) or not code_value.strip():
                    unknown = True
            languages = None if unknown else sorted(parsed)
        result.append({
            "model_id": model_id,
            "can_do_text_to_speech": can_do,
            "languages": languages,
            "supports_language_code": model_id in LANGUAGE_CODE_MODELS,
        })
    return result


def default_edge_voices(settings):
    result = []
    for code, language in LANGUAGES.items():
        configured = settings.tts_voice
        voice_id = configured if configured.split("-", 1)[0].casefold() == code else language.edge_default
        result.append({
            "provider": "edge", "voice_id": voice_id,
            "label": voice_id.removesuffix("Neural"),
            "locale": "-".join(voice_id.split("-")[:2]),
            "languages": [code], "gender": "Unknown", "models": [],
        })
    return result


def default_elevenlabs_voice(settings):
    return {
        "provider": "elevenlabs", "voice_id": settings.elevenlabs_voice_id,
        "label": "Configured ElevenLabs voice", "locale": "",
        "languages": ["multilingual"], "gender": "Unknown", "models": [],
    }
