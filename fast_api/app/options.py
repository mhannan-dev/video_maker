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
from .audio_library import track_info

AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}


def bgm_files(root):
    base = (Path(root) / "assets/bgm").resolve()
    return sorted(p.name for p in base.glob("*") if p.is_file()
        and p.suffix.lower() in AUDIO_EXTENSIONS and p.resolve().parent == base)


class OptionService:
    def __init__(self, root, fake=False):
        self.root, self.fake = Path(root), fake
        self.cached_voices, self.expires_at = None, 0
        self.eleven_voices, self.eleven_expires, self.eleven_key = [], 0, None

    async def elevenlabs_voices(self, settings):
        digest = hashlib.sha256(settings.elevenlabs_api_key.encode()).hexdigest()
        if self.eleven_key != digest or time.monotonic() >= self.eleven_expires:
            self.eleven_key = digest
            self.eleven_voices = []
            if settings.elevenlabs_api_key and not self.fake:
                try:
                    async with httpx.AsyncClient(timeout=5) as client:
                        result = await client.get("https://api.elevenlabs.io/v2/voices",
                            headers={"xi-api-key":settings.elevenlabs_api_key}, params={"page_size":100})
                        result.raise_for_status()
                        self.eleven_voices = [{"name":voice["voice_id"], "label":voice["name"],
                            "locale":voice.get("labels",{}).get("language","Multilingual"),
                            "gender":voice.get("labels",{}).get("gender","Unknown")}
                            for voice in result.json().get("voices",[])]
                except Exception:
                    pass  # Never return provider exception details that may contain credentials.
            self.eleven_expires = time.monotonic() + (86400 if self.eleven_voices else 30)
        return self.eleven_voices or [{"name":settings.elevenlabs_voice_id,
            "label":"Configured ElevenLabs voice", "locale":"Multilingual", "gender":"Unknown"}]

    def settings(self):
        return Settings.load(self.root / ".env")

    async def options(self):
        settings = self.settings()
        if self.cached_voices is None or time.monotonic() >= self.expires_at:
            try:
                if self.fake:
                    raise ConnectionError("Offline demo mode")
                result = await asyncio.wait_for(edge_tts.list_voices(), timeout=5)
                self.cached_voices = [{"name": voice["ShortName"], "locale": voice["Locale"],
                                       "gender": voice["Gender"]} for voice in result]
                if not self.cached_voices:
                    raise ValueError("Empty voice list")
            except Exception:
                self.cached_voices = [{"name":settings.tts_voice,
                    "locale":"-".join(settings.tts_voice.split("-")[:2]), "gender":"Unknown"}]
            self.expires_at = time.monotonic() + 86400
        files = bgm_files(self.root)
        from pipeline.stock_embeddings import embedding_ready
        from pipeline.stock_search import WEIGHTS
        local_ready = embedding_ready(self.root)
        eleven_voices = await self.elevenlabs_voices(settings)
        music = Path(settings.bgm_file).name if settings.bgm_file and Path(settings.bgm_file).name in files else "random"
        return {"voices":self.cached_voices, "bgm_files":files, "bgm_metadata":[info for name in files if (info := track_info(self.root, name))], "duration_presets":[10,15,20,30,60],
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
            "defaults":{"duration":settings.target_duration, "format":settings.video_format,
                        "effects_mode":settings.effects_mode,
                        "stock_search_mode":settings.stock_search_mode,
                        "visual_generation_mode":"off",
                        "voice":settings.elevenlabs_voice_id if settings.tts_provider=="elevenlabs" else settings.tts_voice,
                        "tts_provider":settings.tts_provider, "bgm":"none" if settings.bgm_disabled else music,
                        "resolution":"720p", "frame_rate":settings.frame_rate,
                        "voiceover_enabled":settings.voiceover_enabled},
            "tts_providers":[
                {"id":"edge", "label":"Microsoft Edge TTS", "configured":True,
                 "default_voice":settings.tts_voice, "voices":self.cached_voices},
                {"id":"elevenlabs", "label":"ElevenLabs", "configured":bool(settings.elevenlabs_api_key),
                 "default_voice":settings.elevenlabs_voice_id, "voices":eleven_voices}],
            "fake_mode":self.fake}

    def status(self):
        settings = self.settings()
        from pipeline.stock_embeddings import embedding_ready
        ffmpeg = media.ffmpeg_available()
        return [
            {"name":"Intelligent stock search", "ok":embedding_ready(self.root) and bool(settings.deepseek_api_key),
             "hint":"Optional: install fast_api/requirements-search.txt, then run python -m pipeline.stock_embeddings --prepare from fast_api/; needs DEEPSEEK_API_KEY",
             "required":False},
            {"name":"DeepSeek", "ok":bool(settings.deepseek_api_key), "hint":"Set DEEPSEEK_API_KEY in .env", "required":True},
            {"name":"Stock footage", "ok":bool(settings.pexels_api_key or settings.pixabay_api_key
                                              or settings.unsplash_access_key or settings.fallback_cards),
             "hint":"Set PEXELS_API_KEY, PIXABAY_API_KEY or UNSPLASH_ACCESS_KEY, or keep FALLBACK_CARDS enabled",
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
