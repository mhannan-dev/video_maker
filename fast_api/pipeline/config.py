"""Configuration loading, precedence resolution, and secret redaction."""

from __future__ import annotations

from dataclasses import dataclass, fields
import logging
import os
from pathlib import Path
from typing import Any, Iterable, Mapping

from dotenv import dotenv_values

from .languages import resolve

_secrets: set[str] = set()

_INT_FIELDS = {"sub_font_size", "script_attempts", "sub_max_words", "temp_retention_days",
               "stock_max_queries", "stock_max_candidates", "stock_min_short_side"}
_FLOAT_FIELDS = {"target_duration", "bgm_volume", "scene_gap"}
_SECRET_FIELDS = ("deepseek_api_key", "pexels_api_key", "pixabay_api_key", "elevenlabs_api_key")
_OUTPUT_RESOLUTIONS = {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440)}
FRAME_RATES = (24, 25, 30, 60)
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

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            record.msg = redact(rendered)
            record.args = ()
        except Exception:
            record.msg = redact(record.msg)
        return True


def _coerce_value(field_name: str, raw: Any) -> Any:
    if raw is None:
        return None
    if field_name in {
        "bgm_disabled",
        "subtitles_enabled",
        "voiceover_enabled",
        "verify_tts_language",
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
    elevenlabs_api_key: str = ""
    deepseek_model: str = "deepseek-chat"
    tts_provider: str = "edge"
    tts_voice: str = ""
    tts_rate: str = "+0%"
    tts_pitch: str = "+0Hz"
    elevenlabs_voice_id: str = "JBFqnCBsd6RMkjVDRZzb"
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    elevenlabs_model_id_bn: str = ""
    whisper_model: str = "base"
    language: str = "bn"
    target_duration: float = 60
    video_format: str = "landscape"
    output_resolution: str = "1080p"
    frame_rate: int = 30
    bgm_volume: float = 0.15
    sub_font: str = ""
    sub_font_bn: str = ""
    sub_font_size: int = 24
    sub_color: str = "&H00FFFFFF"
    fallback_keyword: str = "nature"
    stock_search_mode: str = "standard"
    stock_search_model: str = "deepseek-flash"
    stock_max_queries: int = 3
    stock_max_candidates: int = 30
    stock_min_short_side: int = 360
    script_attempts: int = 3
    sub_max_words: int = 6
    scene_gap: float = 0.25
    bgm_file: str = ""
    bgm_disabled: bool = False
    subtitles_enabled: bool = True
    voiceover_enabled: bool = True
    verify_tts_language: bool = True
    temp_retention_days: int = 20

    def __post_init__(self) -> None:
        language = resolve(self.language)
        object.__setattr__(self, "language", language.code)
        voice = self.tts_voice.strip()
        if not voice or voice.split("-", 1)[0].casefold() != language.code:
            object.__setattr__(self, "tts_voice", language.edge_default)
        if self.stock_search_mode not in {"standard", "intelligent"}:
            raise ValueError("STOCK_SEARCH_MODE must be standard or intelligent")
        if not self.stock_search_model.strip():
            raise ValueError("STOCK_SEARCH_MODEL must not be empty")
        for field, low, high in (("stock_max_queries",1,3),("stock_max_candidates",1,60),
                                 ("stock_min_short_side",90,2160)):
            value = getattr(self, field)
            if isinstance(value,bool) or not isinstance(value,int) or not low<=value<=high:
                raise ValueError(f"{field.upper()} must be an integer between {low} and {high}")
        if not self.voiceover_enabled and self.subtitles_enabled:
            object.__setattr__(self, "subtitles_enabled", False)
        if self.tts_provider not in ("edge", "elevenlabs"):
            raise ValueError(
                f"TTS_PROVIDER must be 'edge' or 'elevenlabs', got {self.tts_provider!r}"
            )
        if self.video_format not in ("landscape", "vertical"):
            raise ValueError(
                f"VIDEO_FORMAT must be 'landscape' or 'vertical', got {self.video_format!r}"
            )
        if self.output_resolution not in _OUTPUT_RESOLUTIONS:
            raise ValueError(
                "OUTPUT_RESOLUTION must be '720p', '1080p', or '1440p', "
                f"got {self.output_resolution!r}"
            )
        if isinstance(self.frame_rate, bool) or self.frame_rate not in FRAME_RATES:
            raise ValueError(_FRAME_RATE_ERROR.format(self.frame_rate))
        if self.target_duration <= 0:
            raise ValueError(f"TARGET_DURATION must be positive, got {self.target_duration}")
        if self.script_attempts < 1:
            raise ValueError(f"SCRIPT_ATTEMPTS must be >= 1, got {self.script_attempts}")
        if self.sub_max_words < 1:
            raise ValueError(f"SUB_MAX_WORDS must be >= 1, got {self.sub_max_words}")
        if self.sub_font_size < 1:
            raise ValueError(f"SUB_FONT_SIZE must be >= 1, got {self.sub_font_size}")
        if self.temp_retention_days < 0:
            raise ValueError(
                f"TEMP_RETENTION_DAYS must be >= 0, got {self.temp_retention_days}"
            )
        if self.bgm_volume < 0:
            raise ValueError(f"BGM_VOLUME must be >= 0, got {self.bgm_volume}")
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
        width, height = _OUTPUT_RESOLUTIONS[self.output_resolution]
        return (height, width) if self.video_format == "vertical" else (width, height)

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

        return cls(**values)
