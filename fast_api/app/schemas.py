"""Validated public request schema; API keys are never request fields."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator


class QuickLogin(BaseModel):
    """Selects one predefined synthetic seed account; carries no identity fields."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    account: str | None = Field(default=None, min_length=1, max_length=40)


class CreateJob(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    topic: str = Field(min_length=1, max_length=5000)
    duration: float = Field(default=15, ge=5, le=300)
    format: Literal["landscape", "vertical"] = "landscape"
    resolution: Literal["720p", "1080p", "1440p"] = "720p"
    frame_rate: Literal[24, 25, 30, 60] = 30
    voice: str | None = Field(default=None, min_length=1, max_length=100)
    voiceover_enabled: StrictBool | None = None
    subtitles_enabled: bool = False
    bgm: str = Field(default="random", min_length=1, max_length=255)
    tts_provider: Literal["edge", "elevenlabs"] | None = None
    stock_search_mode: Literal["standard", "intelligent"] | None = None

    @field_validator("bgm")
    @classmethod
    def filename_only(cls, value):
        if any(character in value for character in ("/", "\\", ":")) or value in {".", ".."}:
            raise ValueError("Choose random, none, or a listed music file name")
        return value
