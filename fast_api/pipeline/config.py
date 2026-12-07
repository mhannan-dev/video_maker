"""Configuration loading, precedence resolution, and secret redaction."""

from __future__ import annotations

from dataclasses import dataclass, fields
import logging
import math
import os
import re
import traceback
from pathlib import Path
from typing import Any, Iterable, Mapping

from dotenv import dotenv_values

from .languages import resolve
from .paths import PROJECT_ROOT

_secrets: set[str] = set()

_INT_FIELDS = {"sub_font_size", "script_attempts", "sub_max_words", "temp_retention_days",
               "stock_max_queries", "stock_max_candidates", "stock_min_short_side",
               "replicate_timeout_seconds", "ai_max_scenes", "piper_download_timeout_seconds",
               "log_retention_days", "dedupe_history_days"}
_FLOAT_FIELDS = {"target_duration", "bgm_volume", "scene_gap", "clip_audio_volume",
                "local_footage_min_match"}
MIN_VIDEO_DURATION_SECONDS = 5
MAX_VIDEO_DURATION_SECONDS = 20
_SECRET_FIELDS = ("deepseek_api_key", "pexels_api_key", "pixabay_api_key", "coverr_api_key",
                  "unsplash_access_key", "unsplash_secret_key", "elevenlabs_api_key",
                  "replicate_api_token")
_OUTPUT_RESOLUTIONS = {"720p": 720, "1080p": 1080, "1440p": 1440}
CANVAS_FORMATS = {
    "landscape": {"label": "Landscape", "ratio": "16:9", "hint": "YouTube & more",
                  "orientation": "landscape", "short_side": 9, "long_side": 16, "long_edge": "width"},
    "vertical": {"label": "Vertical", "ratio": "9:16", "hint": "Shorts & Reels",
                 "orientation": "portrait", "short_side": 9, "long_side": 16, "long_edge": "height"},
    "square": {"label": "Square", "ratio": "1:1", "hint": "Social square",
               "orientation": "square", "short_side": 1, "long_side": 1, "long_edge": "width"},
    "portrait": {"label": "Portrait", "ratio": "4:5", "hint": "Feed portrait",
                 "orientation": "portrait", "short_side": 4, "long_side": 5, "long_edge": "height"},
    "cinema": {"label": "Cinema", "ratio": "21:9", "hint": "Cinematic widescreen",
               "orientation": "landscape", "short_side": 9, "long_side": 21, "long_edge": "width"},
}
FRAME_RATES = (24, 25, 30, 60)
EFFECTS_MODES = {"off": "Off", "subtle": "Subtle"}
FRAME_FITS = ("auto", "crop", "blur")
SUB_STYLES = {"outline": "Outline", "box": "Box", "highlight": "Highlight"}
SUB_POSITIONS = {"bottom": "Bottom", "middle": "Middle", "top": "Top"}
SUB_SIZES = {"small": 18, "medium": 24, "large": 32}
SUB_TEXT_COLORS = {"white": "&H00FFFFFF", "yellow": "&H0000FFFF"}
SUB_HIGHLIGHT_COLORS = {
    "yellow": "&H0000FFFF",
    "green": "&H0000FF00",
    "cyan": "&H00FFFF00",
}


def _even(value: float) -> int:
    return int(round(value / 2.0)) * 2


def canvas_resolution(video_format: str, output_resolution: str) -> tuple[int, int]:
    spec = CANVAS_FORMATS[video_format]
    short = _OUTPUT_RESOLUTIONS[output_resolution]
    long = _even(short * spec["long_side"] / spec["short_side"])
    return (long, short) if spec["long_edge"] == "width" else (short, long)


def format_presets() -> list[dict[str, str]]:
    return [{"value": value, "label": spec["label"], "ratio": spec["ratio"], "hint": spec["hint"]}
            for value, spec in CANVAS_FORMATS.items()]
_FRAME_RATE_ERROR = "FRAME_RATE must be one of 24, 25, 30, 60, got {!r}"


def register_secrets(secrets: Iterable[str]) -> None:
    """Register secret strings to be masked by redact() and SecretFilter."""
    for value in secrets:
        if value:
            _secrets.add(str(value))


def redact(value: Any, extra_secrets: Iterable[str] = ()) -> str:
    """Replace any configured secret occurrences in value with '[REDACTED]'."""
    text = "" if value is None else str(value)
    if not text:
        return text
    combined = set(_secrets)
    for item in extra_secrets:
        if item:
            combined.add(str(item))
    for secret in sorted(combined, key=len, reverse=True):
        text = text.replace(secret, "[REDACTED]")
    return text


class SecretFilter(logging.Filter):
    """Logging filter that redacts configured secrets from log records."""

    @staticmethod
    def _redact_argument(value):
        if isinstance(value, str):
            return redact(value)
        if isinstance(value, tuple):
            return tuple(SecretFilter._redact_argument(item) for item in value)
        if isinstance(value, list):
            return [SecretFilter._redact_argument(item) for item in value]
        if isinstance(value, dict):
            return {key: SecretFilter._redact_argument(item) for key, item in value.items()}
        return value

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            # Render the message so secrets inside any argument (exceptions, objects) are masked too.
            message = record.getMessage()
            record.msg = redact(message)
            record.args = None
            if record.exc_info:
                record.exc_text = redact(
                    "".join(traceback.format_exception(*record.exc_info))
                )
                record.exc_info = None
            elif record.exc_text:
                record.exc_text = redact(record.exc_text)
        except Exception:
            record.msg = redact(record.msg)
        return True


def _coerce_value(field_name: str, raw: Any) -> Any:
    if raw is None:
        return None
    if field_name in {
        "bgm_disabled",
        "subtitles_enabled",
        "burn_subtitles",
        "voiceover_enabled",
        "verify_tts_language",
        "fallback_photos",
        "fallback_cards",
        "piper_auto_download",
    }:
        if isinstance(raw, bool):
            return raw
        value = str(raw).strip().lower()
        if value in {"1", "true", "yes", "on"}:
            return True
        if value in {"0", "false", "no", "off", ""}:
            return False
        raise ValueError(f"{field_name.upper()} must be true or false")
    if field_name == "frame_rate":
        if isinstance(raw, bool):
            raise ValueError(_FRAME_RATE_ERROR.format(raw))
        if isinstance(raw, int):
            return raw
        text = str(raw).strip()
        if text == "":
            return None
        if not text.isdigit():
            raise ValueError(_FRAME_RATE_ERROR.format(raw))
        return int(text)
    if field_name in _INT_FIELDS:
        if isinstance(raw, bool):
            raise ValueError(f"{field_name.upper()} must be an integer")
        if isinstance(raw, int):
            return raw
        text = str(raw).strip()
        if text == "":
            return None
        try:
            return int(text)
        except ValueError as exc:
            raise ValueError(f"{field_name.upper()} must be an integer, got {raw!r}") from exc

    if field_name == "tts_fallback_providers":
        if isinstance(raw, (tuple, list)):
            return tuple(str(value).strip().lower() for value in raw if str(value).strip())
        return tuple(value.strip().lower() for value in str(raw).split(",") if value.strip())

    if field_name in _FLOAT_FIELDS:
        if isinstance(raw, bool):
            raise ValueError(f"{field_name.upper()} must be a number")
        if isinstance(raw, (int, float)):
            return int(raw) if isinstance(raw, int) else raw
        text = str(raw).strip()
        if text == "":
            return None
        try:
            num = float(text)
            return int(num) if field_name == "target_duration" and num.is_integer() else num
        except ValueError as exc:
            raise ValueError(f"{field_name.upper()} must be a number, got {raw!r}") from exc

    return str(raw)


@dataclass(frozen=True)
class Settings:
    """Pipeline settings resolved from defaults, .env, environment, and CLI."""

    deepseek_api_key: str = ""
    pexels_api_key: str = ""
    pixabay_api_key: str = ""
    coverr_api_key: str = ""
    unsplash_access_key: str = ""
    unsplash_secret_key: str = ""
    elevenlabs_api_key: str = ""
    coqui_tts_model_path: str = ""
    coqui_tts_config_path: str = ""
    coqui_tts_language: str = ""
    coqui_tts_speaker: str = ""
    piper_data_dir: str = ""
    piper_auto_download: bool = True
    piper_download_timeout_seconds: int = 300
    replicate_api_token: str = ""
    replicate_image_model: str = "black-forest-labs/flux-schnell"
    replicate_video_model: str = "google/veo-3.1-fast"
    visual_generation_mode: str = "off"
    replicate_timeout_seconds: int = 900
    ai_max_scenes: int = 3
    deepseek_model: str = "deepseek-chat"
    assistant_model: str = ""
    tts_provider: str = "edge"
    tts_fallback_providers: tuple[str, ...] = ("coqui", "piper")
    tts_voice: str = ""
    tts_rate: str = "+0%"
    tts_pitch: str = "+0Hz"
    elevenlabs_voice_id: str = "JBFqnCBsd6RMkjVDRZzb"
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    elevenlabs_model_id_bn: str = ""
    whisper_model: str = "base"
    language: str = "bn"
    target_duration: float = 15
    video_format: str = "landscape"
    output_resolution: str = "1080p"
    frame_rate: int = 30
    effects_mode: str = "off"
    frame_fit: str = "auto"
    bgm_volume: float = 0.15
    clip_audio_volume: float = 0.35
    sub_font: str = ""
    sub_font_bn: str = ""
    sub_font_size: int = 24
    sub_color: str = "&H00FFFFFF"
    sub_style: str = "outline"
    sub_position: str = "bottom"
    sub_size: str = ""
    sub_text_color: str = ""
    sub_highlight_color: str = "yellow"
    burn_subtitles: bool = True
    fallback_keyword: str = "nature"
    fallback_photos: bool = True
    fallback_cards: bool = True
    card_background: str = "#1F2433"
    card_text_color: str = "#FFFFFF"
    stock_search_mode: str = "standard"
    stock_search_model: str = "deepseek-flash"
    stock_max_queries: int = 3
    stock_max_candidates: int = 30
    stock_min_short_side: int = 360
    local_footage_dir: str = "assets"
    local_footage_min_match: float = 0.5
    script_attempts: int = 3
    sub_max_words: int = 6
    scene_gap: float = 0.25
    bgm_file: str = ""
    bgm_disabled: bool = False
    subtitles_enabled: bool = True
    voiceover_enabled: bool = True
    verify_tts_language: bool = True
    temp_retention_days: int = 20
    dedupe_history_days: int = 30
    log_level: str = "INFO"
    log_retention_days: int = 14

    def __post_init__(self) -> None:
        normalized_log_level = self.log_level.strip().upper()
        if normalized_log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL")
        object.__setattr__(self, "log_level", normalized_log_level)
        if isinstance(self.log_retention_days, bool) or not 1 <= self.log_retention_days <= 3650:
            raise ValueError("LOG_RETENTION_DAYS must be an integer between 1 and 3650")
        language = resolve(self.language)
        object.__setattr__(self, "language", language.code)
        # An explicit voice is kept even when it belongs to another language, so
        # preflight and synthesis can reject the mismatch instead of silently
        # speaking with a different voice. Configured defaults are filtered in load().
        if not self.tts_voice.strip():
            object.__setattr__(self, "tts_voice", language.edge_default)
        if self.stock_search_mode not in {"standard", "intelligent"}:
            raise ValueError("STOCK_SEARCH_MODE must be standard or intelligent")
        if self.visual_generation_mode not in {"off", "image", "video"}:
            raise ValueError("VISUAL_GENERATION_MODE must be off, image or video")
        model_pattern = r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*"
        for name in ("replicate_image_model", "replicate_video_model"):
            if not re.fullmatch(model_pattern, getattr(self, name)):
                raise ValueError(f"{name.upper()} must be an owner/model identifier")
        if not 30 <= self.replicate_timeout_seconds <= 3600:
            raise ValueError("REPLICATE_TIMEOUT_SECONDS must be between 30 and 3600")
        if not 0 <= self.ai_max_scenes <= 30:
            raise ValueError("AI_MAX_SCENES must be between 0 and 30")
        if self.effects_mode not in EFFECTS_MODES:
            raise ValueError("EFFECTS_MODE must be off or subtle")
        for name in ("card_background", "card_text_color"):
            value = getattr(self, name)
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
                raise ValueError(f"{name.upper()} must be a #RRGGBB colour, got {value!r}")
        if self.frame_fit not in FRAME_FITS:
            raise ValueError("FRAME_FIT must be auto, crop or blur")
        if not self.stock_search_model.strip():
            raise ValueError("STOCK_SEARCH_MODEL must not be empty")
        for field, low, high in (("stock_max_queries",1,3),("stock_max_candidates",1,60),
                                 ("stock_min_short_side",90,2160)):
            value = getattr(self, field)
            if isinstance(value,bool) or not isinstance(value,int) or not low<=value<=high:
                raise ValueError(f"{field.upper()} must be an integer between {low} and {high}")
        if not isinstance(self.local_footage_dir, str):
            raise ValueError("LOCAL_FOOTAGE_DIR must be a path inside the project's assets directory")
        if self.local_footage_dir.strip():
            configured_library = Path(self.local_footage_dir).expanduser()
            if not configured_library.is_absolute():
                configured_library = PROJECT_ROOT / configured_library
            assets_root = (PROJECT_ROOT / "assets").resolve()
            resolved_library = configured_library.resolve()
            try:
                resolved_library.relative_to(assets_root)
            except ValueError as exc:
                raise ValueError("LOCAL_FOOTAGE_DIR must resolve inside the project's assets directory") from exc
        match = self.local_footage_min_match
        if (isinstance(match, bool) or not isinstance(match, (int, float))
                or not math.isfinite(match) or not 0.1 <= match <= 1.0):
            raise ValueError("LOCAL_FOOTAGE_MIN_MATCH must be a number between 0.1 and 1.0")
        if not self.voiceover_enabled and self.subtitles_enabled:
            object.__setattr__(self, "subtitles_enabled", False)
        if self.tts_provider not in ("edge", "elevenlabs"):
            raise ValueError(
                f"TTS_PROVIDER must be 'edge' or 'elevenlabs', got {self.tts_provider!r}"
            )
        raw_fallbacks = self.tts_fallback_providers
        if isinstance(raw_fallbacks, str):
            raw_fallbacks = raw_fallbacks.split(",")
        fallbacks = tuple(str(value).strip().lower() for value in raw_fallbacks if str(value).strip())
        if len(fallbacks) != len(set(fallbacks)) or any(value not in {"coqui", "piper"} for value in fallbacks):
            raise ValueError("TTS_FALLBACK_PROVIDERS must be a comma-separated list of coqui and/or piper")
        object.__setattr__(self, "tts_fallback_providers", fallbacks)
        if not 30 <= self.piper_download_timeout_seconds <= 1800:
            raise ValueError("PIPER_DOWNLOAD_TIMEOUT_SECONDS must be between 30 and 1800")
        if self.video_format not in CANVAS_FORMATS:
            choices = "', '".join(CANVAS_FORMATS)
            raise ValueError(
                f"VIDEO_FORMAT must be '{choices}', got {self.video_format!r}"
            )
        if self.output_resolution not in _OUTPUT_RESOLUTIONS:
            raise ValueError(
                "OUTPUT_RESOLUTION must be '720p', '1080p', or '1440p', "
                f"got {self.output_resolution!r}"
            )
        if isinstance(self.frame_rate, bool) or self.frame_rate not in FRAME_RATES:
            raise ValueError(_FRAME_RATE_ERROR.format(self.frame_rate))
        if (isinstance(self.target_duration, bool)
                or not MIN_VIDEO_DURATION_SECONDS <= self.target_duration <= MAX_VIDEO_DURATION_SECONDS):
            raise ValueError(
                f"TARGET_DURATION must be between {MIN_VIDEO_DURATION_SECONDS} and "
                f"{MAX_VIDEO_DURATION_SECONDS} seconds, got {self.target_duration}"
            )
        if self.script_attempts < 1:
            raise ValueError(f"SCRIPT_ATTEMPTS must be >= 1, got {self.script_attempts}")
        if not 1 <= self.sub_max_words <= 8:
            raise ValueError(
                f"SUB_MAX_WORDS must be between 1 and 8, got {self.sub_max_words}"
            )
        if self.sub_style not in SUB_STYLES:
            raise ValueError(
                f"SUB_STYLE must be one of {', '.join(SUB_STYLES)}, got {self.sub_style!r}"
            )
        if self.sub_position not in SUB_POSITIONS:
            raise ValueError(
                "SUB_POSITION must be one of "
                f"{', '.join(SUB_POSITIONS)}, got {self.sub_position!r}"
            )
        if self.sub_size and self.sub_size not in SUB_SIZES:
            raise ValueError(
                f"SUB_SIZE must be one of {', '.join(SUB_SIZES)} or empty, "
                f"got {self.sub_size!r}"
            )
        if self.sub_text_color and self.sub_text_color not in SUB_TEXT_COLORS:
            raise ValueError(
                "SUB_TEXT_COLOR must be one of "
                f"{', '.join(SUB_TEXT_COLORS)} or empty, got {self.sub_text_color!r}"
            )
        if self.sub_highlight_color not in SUB_HIGHLIGHT_COLORS:
            raise ValueError(
                "SUB_HIGHLIGHT_COLOR must be one of "
                f"{', '.join(SUB_HIGHLIGHT_COLORS)}, got {self.sub_highlight_color!r}"
            )
        for name in ("fallback_photos", "fallback_cards"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name.upper()} must be true or false")
        if self.sub_font_size < 1:
            raise ValueError(f"SUB_FONT_SIZE must be >= 1, got {self.sub_font_size}")
        if self.temp_retention_days < 0:
            raise ValueError(
                f"TEMP_RETENTION_DAYS must be >= 0, got {self.temp_retention_days}"
            )
        if (isinstance(self.dedupe_history_days, bool)
                or not isinstance(self.dedupe_history_days, int)
                or not 0 <= self.dedupe_history_days <= 3650):
            raise ValueError("DEDUPE_HISTORY_DAYS must be an integer between 0 and 3650")
        if self.bgm_volume < 0:
            raise ValueError(f"BGM_VOLUME must be >= 0, got {self.bgm_volume}")
        if not 0 <= self.clip_audio_volume <= 1:
            raise ValueError(f"CLIP_AUDIO_VOLUME must be between 0 and 1, got {self.clip_audio_volume}")
        if self.scene_gap < 0:
            raise ValueError(f"SCENE_GAP must be >= 0, got {self.scene_gap}")
        register_secrets(getattr(self, name) for name in _SECRET_FIELDS)

    @property
    def subtitle_font(self) -> str:
        language = resolve(self.language)
        if language.code == "bn" and self.sub_font_bn.strip():
            return self.sub_font_bn
        return self.sub_font.strip() or language.font

    @property
    def resolution(self) -> tuple[int, int]:
        return canvas_resolution(self.video_format, self.output_resolution)

    @property
    def stock_orientation(self) -> str:
        return CANVAS_FORMATS[self.video_format]["orientation"]

    @classmethod
    def load(
        cls,
        env_file: Path | str | None = Path(".env"),
        overrides: Mapping[str, Any] | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> "Settings":
        """Load Settings with precedence: defaults < .env < environment < CLI overrides."""
        defaults = cls()
        values: dict[str, Any] = {f.name: getattr(defaults, f.name) for f in fields(cls)}

        dotenv_map: dict[str, str | None] = {}
        if env_file is not None:
            env_path = Path(env_file)
            if env_path.is_file():
                dotenv_map = dotenv_values(env_path)

        env_map = os.environ if environ is None else environ

        for f in fields(cls):
            env_key = f.name.upper()
            aliases = (env_key, "ELEVELLABS_API_KEY") if env_key == "ELEVENLABS_API_KEY" else (env_key,)
            for source in (dotenv_map, env_map):
                for key_name in reversed(aliases):
                    if key_name in source and source[key_name] is not None:
                        parsed = _coerce_value(f.name, source[key_name])
                        if parsed is not None and (parsed != "" or key_name == env_key):
                            values[f.name] = parsed

            if overrides and f.name in overrides and overrides[f.name] is not None:
                parsed = _coerce_value(f.name, overrides[f.name])
                if parsed is not None:
                    values[f.name] = parsed

        # A configured TTS_VOICE is only the default for the language of its locale;
        # jobs in the other language fall back to that language's registry default.
        if not (overrides and overrides.get("tts_voice") is not None):
            voice = str(values["tts_voice"]).strip()
            if voice and voice.split("-", 1)[0].casefold() != resolve(values["language"]).code:
                values["tts_voice"] = ""

        # Older local configurations may still request 30 or 60 seconds. Keep
        # the service bootable while enforcing the new product limit by falling
        # back to the documented 15-second default. Explicit CLI overrides are
        # kept intact and rejected by Settings.__post_init__ below.
        if values["target_duration"] > MAX_VIDEO_DURATION_SECONDS and not (
            overrides and overrides.get("target_duration") is not None
        ):
            logging.getLogger(__name__).warning(
                "Configured TARGET_DURATION exceeds the 20-second product limit; using 15 seconds"
            )
            values["target_duration"] = 15

        return cls(**values)
