"""Safe option lists for the local studio."""
from pathlib import Path
import asyncio
import time
import edge_tts
import httpx
import hashlib
from pipeline.config import (
    SUB_HIGHLIGHT_COLORS,
    SUB_POSITIONS,
    SUB_SIZES,
    SUB_STYLES,
    SUB_TEXT_COLORS,
    Settings,
    format_presets,
)
from pipeline import media
from pipeline.local_tts import fallback_status
from pipeline.languages import LANGUAGES
from .audio_library import track_info
from .voices import default_edge_voices, default_elevenlabs_voice, edge_voices, elevenlabs_models, elevenlabs_voices

AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}


def bgm_files(root):
    base = (Path(root) / "assets/bgm").resolve()
    return sorted(p.name for p in base.glob("*") if p.is_file()
        and p.suffix.lower() in AUDIO_EXTENSIONS and p.resolve().parent == base)


class OptionService:
    def __init__(self, root, fake=False):
        self.root, self.fake = Path(root), fake
        self.cached_voices, self.expires_at = None, 0
        self.eleven_voices, self.eleven_models = [], []
        self.eleven_voices_loaded = False
        self.eleven_expires, self.eleven_key = 0, None

    async def elevenlabs_catalog(self, settings):
        digest = hashlib.sha256(settings.elevenlabs_api_key.encode()).hexdigest()
        if self.eleven_key != digest or time.monotonic() >= self.eleven_expires:
            self.eleven_key = digest
            self.eleven_voices = []
            self.eleven_models = []
            self.eleven_voices_loaded = False
            voices_loaded = models_loaded = False
            if settings.elevenlabs_api_key and not self.fake:
                async with httpx.AsyncClient(timeout=5) as client:
                    try:
                        result = await client.get("https://api.elevenlabs.io/v2/voices",
                            headers={"xi-api-key":settings.elevenlabs_api_key}, params={"page_size":100})
                        result.raise_for_status()
                        payload = result.json()
                        voice_items = payload.get("voices", []) if isinstance(payload, dict) else payload
                        self.eleven_voices = elevenlabs_voices(voice_items)
                        self.eleven_voices_loaded = True
                        voices_loaded = True
                    except Exception:
                        pass  # Never return provider exception details that may contain credentials.
                    try:
                        result = await client.get("https://api.elevenlabs.io/v1/models",
                            headers={"xi-api-key":settings.elevenlabs_api_key})
                        result.raise_for_status()
                        payload = result.json()
                        self.eleven_models = elevenlabs_models(
                            payload.get("models", []) if isinstance(payload, dict) else payload
                        )
                        models_loaded = True
                    except Exception:
                        pass
            self.eleven_expires = time.monotonic() + (86400 if voices_loaded and models_loaded else 30)
        voices = self.eleven_voices if self.eleven_voices_loaded else [default_elevenlabs_voice(settings)]
        return voices, self.eleven_models

    async def elevenlabs_voice_list(self, settings):
        return (await self.elevenlabs_catalog(settings))[0]

    async def voice_catalog(self, settings=None):
        settings = settings or self.settings()
        if self.cached_voices is None or time.monotonic() >= self.expires_at:
            try:
                if self.fake:
                    raise ConnectionError("Offline demo mode")
                result = await asyncio.wait_for(edge_tts.list_voices(), timeout=5)
                self.cached_voices = edge_voices(result)
                if not self.cached_voices:
                    raise ValueError("Empty voice list")
            except Exception:
                self.cached_voices = []
            defaults = default_edge_voices(settings)
            for voice in defaults:
                if not any(current["voice_id"] == voice["voice_id"] for current in self.cached_voices):
                    self.cached_voices.append(voice)
            self.expires_at = time.monotonic() + 86400
        eleven, models = await self.elevenlabs_catalog(settings)
        return {"edge": self.cached_voices, "elevenlabs": eleven, "elevenlabs_models": models}

    def settings(self):
        return Settings.load(self.root / ".env")

    async def options(self):
        settings = self.settings()
        catalogs = await self.voice_catalog(settings)
        files = bgm_files(self.root)
        from pipeline.stock_embeddings import embedding_ready
        from pipeline.stock_search import WEIGHTS
        local_ready = embedding_ready(self.root)
        preferred_edge = {voice["languages"][0]: voice["voice_id"] for voice in default_edge_voices(settings)}
        edge_defaults = {code: (preferred_edge[code] if any(v["voice_id"] == preferred_edge[code] for v in catalogs["edge"])
                                else next((v["voice_id"] for v in catalogs["edge"] if code in (v["languages"] or [])), preferred_edge[code]))
                         for code in LANGUAGES}
        eleven_defaults = {}
        for code in LANGUAGES:
            configured = next((voice for voice in catalogs["elevenlabs"]
                               if voice["voice_id"] == settings.elevenlabs_voice_id), None)
            candidate = next((voice for voice in catalogs["elevenlabs"]
                              if voice["languages"] is None or "multilingual" in (voice["languages"] or [])
                              or code in (voice["languages"] or [])), None)
            eleven_defaults[code] = (configured or candidate or {"voice_id":settings.elevenlabs_voice_id})["voice_id"]
        default_voice = (edge_defaults if settings.tts_provider == "edge" else eleven_defaults)[settings.language]
        music = Path(settings.bgm_file).name if settings.bgm_file and Path(settings.bgm_file).name in files else "random"
        return {"languages":[{"code":code,"name":language.name} for code,language in LANGUAGES.items()],
            "default_language":settings.language, "bgm_files":files,
            "bgm_metadata":[info for name in files if (info := track_info(self.root, name))], "duration_presets":[10,15,20],
            "stock_search":{"available":local_ready and bool(settings.deepseek_api_key),
                            "embedding_ready":local_ready,"weights":WEIGHTS},
            "visual_generation":{"modes":["off","image","video"],"default":"off",
                                 "configured":bool(settings.replicate_api_token) and not self.fake,
                                 "image_model":settings.replicate_image_model,
                                 "video_model":settings.replicate_video_model,
                                 "max_scenes":settings.ai_max_scenes},
            "resolution_presets":[{"value":"720p","label":"HD · 720p"},
                                  {"value":"1080p","label":"Full HD · 1080p"},
                                  {"value":"1440p","label":"2K · 1440p"}],
            "effects_presets":[{"value":"off","label":"Off"},{"value":"subtle","label":"Subtle"}],
            "frame_rate_presets":[{"value":24,"label":"24 fps · Cinematic"},
                                  {"value":25,"label":"25 fps · Broadcast (PAL)"},
                                  {"value":30,"label":"30 fps · Standard"},
                                  {"value":60,"label":"60 fps · Smooth motion"}],
            "format_presets":format_presets(),
            "captions":{
                "styles":[{"value":value, "label":label} for value, label in SUB_STYLES.items()],
                "positions":[{"value":value, "label":label} for value, label in SUB_POSITIONS.items()],
                "sizes":[{"value":value, "label":value.title()} for value in SUB_SIZES],
                "text_colors":[{"value":value, "label":value.title()} for value in SUB_TEXT_COLORS],
                "highlight_colors":[{"value":value, "label":value.title()} for value in SUB_HIGHLIGHT_COLORS],
                "words_range":{"min":1, "max":8},
                "defaults":{
                    "style":settings.sub_style,
                    "position":settings.sub_position,
                    "size":settings.sub_size or "medium",
                    "text_color":settings.sub_text_color or "white",
                    "highlight_color":settings.sub_highlight_color,
                    "words":settings.sub_max_words,
                    "burn":settings.burn_subtitles,
                }},
            "elevenlabs_models":catalogs["elevenlabs_models"],
            "elevenlabs_model_defaults":{"bn":settings.elevenlabs_model_id_bn or settings.elevenlabs_model_id,
                                         "en":settings.elevenlabs_model_id},
            "defaults":{"duration":settings.target_duration, "format":settings.video_format,
                        "effects_mode":settings.effects_mode,
                        "frame_fit":settings.frame_fit,
                        "stock_search_mode":settings.stock_search_mode,
                        "visual_generation_mode":"off",
                        "language":settings.language, "voice":default_voice,
                        "tts_provider":settings.tts_provider, "bgm":"none" if settings.bgm_disabled else music,
                        "resolution":"1080p", "frame_rate":settings.frame_rate,
                        "voiceover_enabled":settings.voiceover_enabled},
            "tts_providers":[
                {"id":"edge", "label":"Microsoft Edge TTS", "configured":True,
                 "default_voice":edge_defaults[settings.language], "default_voices":edge_defaults,
                 "voices":catalogs["edge"]},
                {"id":"elevenlabs", "label":"ElevenLabs", "configured":bool(settings.elevenlabs_api_key),
                 "default_voice":settings.elevenlabs_voice_id, "default_voices":eleven_defaults,
                 "voices":catalogs["elevenlabs"]}],
            "tts_fallbacks":fallback_status(settings),
            "fake_mode":self.fake}

    def status(self):
        settings = self.settings()
        from pipeline.stock_embeddings import embedding_ready
        ffmpeg = media.ffmpeg_available()
        status_items = [
            {"name":"Intelligent stock search", "ok":embedding_ready(self.root) and bool(settings.deepseek_api_key),
             "hint":"Optional: install fast_api/requirements-search.txt, then run python -m pipeline.stock_embeddings --prepare from fast_api/; needs DEEPSEEK_API_KEY",
             "required":False},
            {"name":"DeepSeek", "ok":bool(settings.deepseek_api_key), "hint":"Set DEEPSEEK_API_KEY in .env", "required":True},
            {"name":"Stock footage", "ok":bool(settings.pexels_api_key or settings.pixabay_api_key
                                              or settings.coverr_api_key or settings.unsplash_access_key
                                              or settings.fallback_cards),
             "hint":"Set PEXELS_API_KEY, PIXABAY_API_KEY, COVERR_API_KEY or UNSPLASH_ACCESS_KEY, or keep FALLBACK_CARDS enabled",
             "required":not settings.fallback_cards},
            {"name":"FFmpeg", "ok":ffmpeg, "hint":"Install FFmpeg and add its bin directory to PATH", "required":True},
            {"name":"FFmpeg subtitles", "ok":ffmpeg and media.has_subtitles_filter(),
             "hint":"Install FFmpeg with the subtitles filter (libass) and add its bin directory to PATH",
             "required":False, "required_for":["subtitles"]},
            {"name":"ffprobe", "ok":media.ffprobe_available(), "hint":"Add ffprobe to PATH alongside FFmpeg", "required":True},
            {"name":"Background music", "ok":bool(bgm_files(self.root)),
             "hint":"Add licensed audio to assets/bgm/ or choose no music", "required":False},
            {"name":"ElevenLabs", "ok":bool(settings.elevenlabs_api_key),
             "hint":"Set ELEVENLABS_API_KEY in .env to use ElevenLabs voices",
             "required":False, "required_for":["voiceover"]},
        ]
        status_items.extend({"name":f"{item['label']} TTS fallback", "ok":item["ready"],
                            "hint":item["hint"], "required":False}
                           for item in fallback_status(settings))
        return status_items
