"""Validated public request schema; API keys are never request fields."""
import math
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator
from pipeline.config import MAX_VIDEO_DURATION_SECONDS, MIN_VIDEO_DURATION_SECONDS

MAX_TOPIC_LENGTH = 5000


def topic_limit(duration):
    """Maximum topic length shared with the web form: 40 code points per second, capped."""
    return min(MAX_TOPIC_LENGTH, math.floor(float(duration) * 40))


class QuickLogin(BaseModel):
    """Selects one predefined synthetic seed account; carries no identity fields."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    account: str | None = Field(default=None, min_length=1, max_length=40)


UPLOAD_ID_PATTERN = r"^[0-9a-f]{32}$"


class ScriptScene(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    narration: str = Field(min_length=1, max_length=2000)
    visual_keyword: str = Field(min_length=1, max_length=60)


class CreatorScript(BaseModel):
    """A creator's own script: the narration is used exactly as given."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    scenes: list[ScriptScene] = Field(min_length=1, max_length=40)


class SceneClip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scene: StrictInt = Field(ge=1, le=40)
    upload_id: str = Field(pattern=UPLOAD_ID_PATTERN)
    keep_audio: StrictBool = False


class CreateJob(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    duration: float = Field(default=15, ge=MIN_VIDEO_DURATION_SECONDS, le=MAX_VIDEO_DURATION_SECONDS)
    topic: str | None = Field(default=None, min_length=1, max_length=MAX_TOPIC_LENGTH)
    format: Literal["landscape", "vertical", "square", "portrait", "cinema"] = "landscape"
    resolution: Literal["720p", "1080p", "1440p"] = "1080p"
    frame_rate: Literal[24, 25, 30, 60] = 30
    language: Literal["bn", "en"] | None = None
    voice: str | None = Field(default=None, min_length=1, max_length=100)
    voiceover_enabled: StrictBool | None = None
    subtitles_enabled: StrictBool = False
    subtitle_style: Literal["outline", "box", "highlight"] | None = None
    subtitle_position: Literal["bottom", "middle", "top"] | None = None
    subtitle_size: Literal["small", "medium", "large"] | None = None
    subtitle_color: Literal["white", "yellow"] | None = None
    subtitle_highlight_color: Literal["yellow", "green", "cyan"] | None = None
    subtitle_words: StrictInt | None = Field(default=None, ge=1, le=8)
    burn_subtitles: StrictBool | None = None
    bgm: str = Field(default="random", min_length=1, max_length=255)
    tts_provider: Literal["edge", "elevenlabs"] | None = None
    stock_search_mode: Literal["standard", "intelligent"] | None = None
    visual_generation_mode: Literal["off", "image", "video"] | None = None
    effects_mode: Literal["off", "subtle"] | None = None
    frame_fit: Literal["auto", "crop", "blur"] | None = None
    script: "CreatorScript | None" = None
    voice_upload_id: str | None = Field(default=None, pattern=UPLOAD_ID_PATTERN)
    scene_clips: list["SceneClip"] = Field(default_factory=list, max_length=40)

    @field_validator("topic")
    @classmethod
    def topic_fits_duration(cls, value, info):
        duration = info.data.get("duration", 15)
        limit = topic_limit(duration)
        if value is not None and len(value) > limit:
            raise ValueError(f"Keep the topic within {limit} characters for a {duration:g}-second video")
        return value

    @field_validator("bgm")
    @classmethod
    def filename_only(cls, value):
        if any(character in value for character in ("/", "\\", ":")) or value in {".", ".."}:
            raise ValueError("Choose random, none, or a listed music file name")
        return value


class SplitScript(BaseModel):
    """A creator script to split into scenes; the narration is never rewritten."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    text: str = Field(min_length=1, max_length=8000)
    language: Literal["bn", "en"] | None = None
    duration: float | None = Field(default=None, ge=MIN_VIDEO_DURATION_SECONDS, le=MAX_VIDEO_DURATION_SECONDS)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("Write or paste your script")
        return value


class DraftScript(BaseModel):
    """A topic to draft a script for, so the creator can review it before the video is made."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    duration: float = Field(default=15, ge=MIN_VIDEO_DURATION_SECONDS, le=MAX_VIDEO_DURATION_SECONDS)
    topic: str = Field(min_length=1, max_length=MAX_TOPIC_LENGTH)
    language: Literal["bn", "en"] | None = None

    @field_validator("topic")
    @classmethod
    def topic_fits_duration(cls, value, info):
        duration = info.data.get("duration", 15)
        limit = topic_limit(duration)
        if len(value) > limit:
            raise ValueError(f"Keep the topic within {limit} characters for a {duration:g}-second video")
        return value


class ScriptQualityCheck(CreatorScript):
    """An edited script and the selected render settings for advisory evaluation."""
    duration: float = Field(ge=MIN_VIDEO_DURATION_SECONDS, le=MAX_VIDEO_DURATION_SECONDS, allow_inf_nan=False)
    language: Literal["bn", "en"]


PublishPlatform = Literal["youtube", "facebook", "instagram"]
PublishVideoType = Literal["reel", "short", "long"]
VoiceoverProvider = Literal["elevenlabs", "edge", "own_recording"]
_PLATFORM_ALIASES = {"yt": "youtube", "fb": "facebook", "ig": "instagram", "insta": "instagram"}
_VIDEO_TYPE_ALIASES = {"reels": "reel", "shorts": "short", "long video": "long", "long-form": "long",
                       "long form": "long", "longform": "long", "long-video": "long"}
_VOICEOVER_ALIASES = {"eleven labs": "elevenlabs", "eleven_labs": "elevenlabs", "11labs": "elevenlabs",
                      "11 labs": "elevenlabs", "edge tts": "edge", "microsoft edge": "edge",
                      "my voice": "own_recording", "own voice": "own_recording",
                      "own recording": "own_recording", "recording": "own_recording"}
META_TAGS_TOTAL_LIMIT = 500  # YouTube's limit for all tags joined by commas


def _code(value, aliases):
    """Lower-case a friendly word and map it to its code; other values pass through for validation."""
    if not isinstance(value, str):
        return value
    word = " ".join(value.strip().casefold().split())
    return aliases.get(word, word)


def _unique(values, key=lambda item: item):
    seen, result = set(), []
    for item in values:
        if key(item) not in seen:
            seen.add(key(item))
            result.append(item)
    return result


class ProductionSheet(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title_options: list[str] = Field(min_length=1, max_length=10)
    hook: str = Field(min_length=1, max_length=2000)
    script_outline: list[str] | str = Field(min_length=1, max_length=80)
    visual_editing_notes: list[str] | str = Field(default_factory=list, max_length=80)
    thumbnail_idea: str = Field(min_length=1, max_length=2000)
    description: str = Field(default="", max_length=5000)
    hashtags: list[str] | str = Field(default_factory=list, max_length=30)
    cta: str = Field(default="", max_length=1000)
    # Publishing plan (extend-production-sheet-publishing); all optional so older sheets stay valid.
    publish_title: str | None = Field(default=None, min_length=1, max_length=100)
    platforms: list[PublishPlatform] = Field(default_factory=lambda: ["youtube"], min_length=1, max_length=3)
    video_type: PublishVideoType = "short"
    voiceover_provider: VoiceoverProvider | None = None
    voiceover_script: str = Field(default="", max_length=8000)
    meta_tags: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("publish_title", mode="before")
    @classmethod
    def empty_title_is_none(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("platforms", mode="before")
    @classmethod
    def normalize_platforms(cls, value):
        if isinstance(value, str):
            value = [item for item in value.replace(";", ",").split(",") if item.strip()]
        if isinstance(value, list):
            return _unique([_code(item, _PLATFORM_ALIASES) for item in value])
        return value

    @field_validator("video_type", mode="before")
    @classmethod
    def normalize_video_type(cls, value):
        return _code(value, _VIDEO_TYPE_ALIASES)

    @field_validator("voiceover_provider", mode="before")
    @classmethod
    def normalize_provider(cls, value):
        if isinstance(value, str):
            return _code(value, _VOICEOVER_ALIASES) if value.strip() else None
        return value

    @field_validator("meta_tags", mode="before")
    @classmethod
    def split_meta_tags(cls, value):
        # Tags may contain spaces ("supply chain"), so a string splits on commas only.
        if isinstance(value, str):
            return [item for item in value.split(",") if item.strip()]
        return value

    @field_validator("meta_tags")
    @classmethod
    def check_meta_tags(cls, values):
        cleaned = _unique([" ".join(item.split()) for item in values], key=str.casefold)
        if any(not item or len(item) > 100 for item in cleaned):
            raise ValueError("Each meta tag must be 1–100 characters")
        if len(",".join(cleaned)) > META_TAGS_TOTAL_LIMIT:
            raise ValueError(f"Meta tags must total at most {META_TAGS_TOTAL_LIMIT} characters")
        return cleaned

    @field_validator("title_options")
    @classmethod
    def clean_titles(cls, values):
        cleaned = [item.strip() for item in values if item.strip()]
        if not cleaned or any(len(item) > 200 for item in cleaned):
            raise ValueError("Provide 1–10 non-empty titles of at most 200 characters")
        return cleaned

    @field_validator("script_outline", "visual_editing_notes", mode="before")
    @classmethod
    def normalize_lines(cls, value):
        if isinstance(value, str):
            return [line.strip(" -\t") for line in value.splitlines() if line.strip(" -\t")]
        return value

    @field_validator("hashtags", mode="before")
    @classmethod
    def normalize_hashtags(cls, value):
        if isinstance(value, str):
            return [item.strip().lstrip("#") for item in value.replace(",", " ").split() if item.strip("#")]
        return value

    @field_validator("script_outline", "visual_editing_notes", "hashtags")
    @classmethod
    def clean_text_list(cls, values):
        if any(not item.strip() or len(item) > 1000 for item in values):
            raise ValueError("List values must be non-empty and at most 1000 characters")
        return [item.strip() for item in values]


class ProductionProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_title: str | None = Field(default=None, min_length=1, max_length=200)
    checked_items: list[StrictInt] | None = Field(default=None, max_length=80)


CreateJob.model_rebuild()
