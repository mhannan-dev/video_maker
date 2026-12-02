"""Validated public request schema; API keys are never request fields."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreateJob(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    topic: str = Field(min_length=1, max_length=200)
    duration: float = Field(default=15, ge=5, le=300)
    format: Literal["landscape", "vertical"] = "landscape"
    resolution: Literal["720p", "1440p"] = "720p"
    voice: str | None = Field(default=None, min_length=1, max_length=100)
    subtitles_enabled: bool = True
    bgm: str = Field(default="random", min_length=1, max_length=255)
    tts_provider: Literal["edge", "elevenlabs"] | None = None

    @field_validator("bgm")
    @classmethod
    def filename_only(cls, value):
        if any(character in value for character in ("/", "\\", ":")) or value in {".", ".."}:
            raise ValueError("Choose random, none, or a listed music file name")
        return value
