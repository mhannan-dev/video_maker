"""Unit tests for pipeline.config."""

from __future__ import annotations

from dataclasses import fields
import logging
from pathlib import Path
import pytest

from pipeline.config import SecretFilter, Settings, redact
from pipeline.paths import PROJECT_ROOT


@pytest.mark.parametrize("value,expected", [("true", True), ("1", True), ("false", False), ("0", False)])
def test_bgm_disabled_environment(value, expected):
    assert Settings.load(None, environ={"BGM_DISABLED": value}).bgm_disabled is expected


@pytest.mark.parametrize("value,expected", [("true", True), ("false", False), ("0", False), ("yes", True)])
def test_voiceover_enabled_environment(value, expected):
    settings = Settings.load(None, environ={"VOICEOVER_ENABLED": value})
    assert settings.voiceover_enabled is expected


def test_voiceover_disabled_normalizes_subtitles_off():
    settings = Settings.load(
        None,
        environ={"VOICEOVER_ENABLED": "false", "SUBTITLES_ENABLED": "true"},
    )
    assert settings.voiceover_enabled is False
    assert settings.subtitles_enabled is False


def test_invalid_voiceover_enabled_raises():
    with pytest.raises(ValueError, match="VOICEOVER_ENABLED must be true or false"):
        Settings.load(None, environ={"VOICEOVER_ENABLED": "sometimes"})


def test_caption_defaults_reproduce_previous_look():
    settings = Settings()
    assert settings.sub_style == "outline"
    assert settings.sub_position == "bottom"
    assert settings.sub_size == ""
    assert settings.sub_text_color == ""
    assert settings.sub_highlight_color == "yellow"
    assert settings.burn_subtitles is True
    assert settings.sub_max_words == 6


@pytest.mark.parametrize("style", ["outline", "box", "highlight"])
@pytest.mark.parametrize("position", ["bottom", "middle", "top"])
@pytest.mark.parametrize("size", ["", "small", "medium", "large"])
@pytest.mark.parametrize("color", ["", "white", "yellow"])
@pytest.mark.parametrize("highlight", ["yellow", "green", "cyan"])
def test_all_caption_options_are_accepted(style, position, size, color, highlight):
    settings = Settings(
        sub_style=style,
        sub_position=position,
        sub_size=size,
        sub_text_color=color,
        sub_highlight_color=highlight,
    )
    assert settings.sub_style == style
    assert settings.sub_position == position
    assert settings.sub_size == size
    assert settings.sub_text_color == color
    assert settings.sub_highlight_color == highlight


@pytest.mark.parametrize(
    "field,value,name",
    [
        ("sub_style", "neon", "SUB_STYLE"),
        ("sub_position", "left", "SUB_POSITION"),
        ("sub_size", "huge", "SUB_SIZE"),
        ("sub_text_color", "red", "SUB_TEXT_COLOR"),
        ("sub_highlight_color", "pink", "SUB_HIGHLIGHT_COLOR"),
        ("sub_max_words", 9, "SUB_MAX_WORDS"),
        ("sub_max_words", 0, "SUB_MAX_WORDS"),
    ],
)
def test_invalid_caption_options_name_the_setting(field, value, name):
    with pytest.raises(ValueError, match=name):
        Settings(**{field: value})


def test_burn_subtitles_environment_and_cli_override():
    assert Settings.load(None, environ={"BURN_SUBTITLES": "false"}).burn_subtitles is False
    assert Settings.load(None, {"burn_subtitles": True}, {"BURN_SUBTITLES": "false"}).burn_subtitles is True
    with pytest.raises(ValueError, match="BURN_SUBTITLES must be true or false"):
        Settings.load(None, environ={"BURN_SUBTITLES": "sometimes"})


def test_defaults_and_resolution(tmp_path):
    settings = Settings.load(tmp_path / "missing.env", {}, {})
    assert settings == Settings()
    assert settings.language == "bn"
    assert settings.tts_voice == "bn-BD-NabanitaNeural"
    assert settings.subtitle_font == "Noto Sans Bengali"
    assert settings.voiceover_enabled is True
    assert settings.video_format == "landscape"
    assert settings.resolution == (1920, 1080)
    assert settings.visual_generation_mode == "off"
    assert settings.replicate_image_model == "black-forest-labs/flux-schnell"
    assert settings.replicate_video_model == "google/veo-3.1-fast"
    assert settings.ai_max_scenes == 3


def test_replicate_settings_override_and_validate():
    settings = Settings.load(None, environ={"VISUAL_GENERATION_MODE": "image",
        "REPLICATE_IMAGE_MODEL": "org/image-v2", "AI_MAX_SCENES": "5"})
    assert (settings.visual_generation_mode, settings.replicate_image_model,
            settings.ai_max_scenes) == ("image", "org/image-v2", 5)
    with pytest.raises(ValueError, match="VISUAL_GENERATION_MODE"):
        Settings(visual_generation_mode="audio")
    with pytest.raises(ValueError, match="REPLICATE_VIDEO_MODEL"):
        Settings(replicate_video_model="https://example.com/model")
    with pytest.raises(ValueError, match="REPLICATE_TIMEOUT_SECONDS"):
        Settings(replicate_timeout_seconds=29)
    with pytest.raises(ValueError, match="AI_MAX_SCENES"):
        Settings(ai_max_scenes=31)


@pytest.mark.parametrize("video_format", ["landscape", "vertical", "square", "portrait", "cinema"])
def test_all_canvas_formats_are_accepted(video_format):
    assert Settings(video_format=video_format).video_format == video_format


@pytest.mark.parametrize(
    "video_format,resolution,expected",
    [
        (video_format, resolution, expected)
        for video_format, by_resolution in {
            "landscape": {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440)},
            "vertical": {"720p": (720, 1280), "1080p": (1080, 1920), "1440p": (1440, 2560)},
            "square": {"720p": (720, 720), "1080p": (1080, 1080), "1440p": (1440, 1440)},
            "portrait": {"720p": (720, 900), "1080p": (1080, 1350), "1440p": (1440, 1800)},
            "cinema": {"720p": (1680, 720), "1080p": (2520, 1080), "1440p": (3360, 1440)},
        }.items()
        for resolution, expected in by_resolution.items()
    ],
)
def test_canvas_dimensions_use_short_edge_and_even_long_edge(video_format, resolution, expected):
    assert Settings(video_format=video_format, output_resolution=resolution).resolution == expected


def test_language_and_voice_defaults_follow_language_and_locale(tmp_path):
    assert Settings(language="English").tts_voice == "en-US-AriaNeural"
    assert Settings(language="en", tts_voice="en-GB-RyanNeural").tts_voice == "en-GB-RyanNeural"
    # A configured TTS_VOICE is only the default for its own language.
    configured = Settings.load(None, {"language": "bn"}, {"TTS_VOICE": "en-US-AriaNeural"})
    assert configured.tts_voice == "bn-BD-NabanitaNeural"
    assert Settings.load(None, {"language": "en"}, {"TTS_VOICE": "en-GB-RyanNeural"}).tts_voice == "en-GB-RyanNeural"
    # An explicitly requested voice is kept, so preflight can reject the mismatch.
    explicit = Settings.load(None, {"language": "bn", "tts_voice": "en-US-AriaNeural"}, {})
    assert explicit.tts_voice == "en-US-AriaNeural"
    assert Settings(language="bn", sub_font="Custom Font").subtitle_font == "Custom Font"
    assert Settings(language="bn", sub_font_bn="Bangla Font").subtitle_font == "Bangla Font"


def test_language_configuration_resolves_aliases_and_rejects_unknown():
    assert Settings.load(None, {}, {"LANGUAGE": " Bengali "}).language == "bn"
    with pytest.raises(ValueError, match="bn and en"):
        Settings.load(None, {}, {"LANGUAGE": "Spanish"})


@pytest.mark.parametrize("value,expected", [("true", True), ("false", False), ("0", False)])
def test_verify_tts_language_environment(value, expected):
    assert Settings.load(None, environ={"VERIFY_TTS_LANGUAGE": value}).verify_tts_language is expected


def test_precedence_defaults_dotenv_environ_cli(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "DEEPSEEK_API_KEY=from-dotenv",
                "PEXELS_API_KEY=pexels-dotenv",
                "TARGET_DURATION=16",
                "BGM_VOLUME=0.25",
                "VIDEO_FORMAT=vertical",
            ]
        ),
        encoding="utf-8",
    )
    environ = {
        "PEXELS_API_KEY": "pexels-environ",
        "TARGET_DURATION": "17",
        "LANGUAGE": "Bengali",
    }
    overrides = {"target_duration": 18, "video_format": None}
    settings = Settings.load(env_file, overrides, environ)
    assert settings.deepseek_api_key == "from-dotenv"
    assert settings.pexels_api_key == "pexels-environ"
    assert settings.target_duration == 18
    assert settings.bgm_volume == pytest.approx(0.25)
    assert settings.video_format == "vertical"
    assert settings.language == "bn"


def test_env_example_matches_all_settings_fields():
    env_example = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    keys = {
        line.split("=", 1)[0].strip()
        for line in env_example.splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    database_keys = {"POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "DB_PORT"}
    auth_keys = {
        "OIDC_ISSUER",
        "OIDC_CLIENT_ID",
        "OIDC_CLIENT_SECRET",
        "OIDC_REDIRECT_URI",
        "OIDC_PROVIDER_NAME",
        "APP_ENV",
        "WEB_HOST",
        "AUTH_DEV_QUICKLOGIN_ENABLED",
        "AUTH_COOKIE_SECURE",
        "AUTH_ALLOW_INSECURE_COOKIE",
        "AUTH_SESSION_TTL_SECONDS",
        "WEB_ORIGINS",
    }
    integration_keys = {
        "YOUTUBE_CLIENT_ID",
        "YOUTUBE_CLIENT_SECRET",
        "YOUTUBE_REDIRECT_URI",
        "YOUTUBE_TOKEN_ENCRYPTION_KEY",
    }
    assert keys - database_keys - auth_keys - integration_keys == {f.name.upper() for f in fields(Settings)}
    assert database_keys <= keys
    assert auth_keys <= keys
    assert integration_keys <= keys
    assert "AUTH_DEV_QUICKLOGIN_ENABLED=false" in env_example
    assert "ASSISTANT_MODEL=" in env_example
    assert any(line.strip().startswith("# DATABASE_URL=") for line in env_example.splitlines())


def test_temp_retention_days_defaults_can_be_disabled_and_reject_invalid_values():
    assert Settings().temp_retention_days == 20
    assert Settings.load(None, environ={"TEMP_RETENTION_DAYS": "0"}).temp_retention_days == 0
    for value in ("-3", "abc"):
        with pytest.raises(ValueError, match="TEMP_RETENTION_DAYS"):
            Settings.load(None, environ={"TEMP_RETENTION_DAYS": value})


def test_daily_log_settings_defaults_environment_and_validation():
    assert Settings().log_level == "INFO"
    assert Settings().log_retention_days == 14
    loaded = Settings.load(None, environ={
        "LOG_LEVEL": "debug",
        "LOG_RETENTION_DAYS": "30",
    })
    assert loaded.log_level == "DEBUG"
    assert loaded.log_retention_days == 30
    with pytest.raises(ValueError, match="LOG_LEVEL"):
        Settings.load(None, environ={"LOG_LEVEL": "TRACE"})
    for value in ("0", "3651", "abc"):
        with pytest.raises(ValueError, match="LOG_RETENTION_DAYS"):
            Settings.load(None, environ={"LOG_RETENTION_DAYS": value})


def test_invalid_values_raise():
    with pytest.raises(ValueError, match="TARGET_DURATION"):
        Settings.load(None, None, {"TARGET_DURATION": "bad"})
    for duration in (4, 20.1, 21):
        with pytest.raises(ValueError, match="between 5 and 20 seconds"):
            Settings(target_duration=duration)
    assert Settings(target_duration=5).target_duration == 5
    assert Settings(target_duration=20).target_duration == 20
    assert Settings.load(None, environ={"TARGET_DURATION": "60"}).target_duration == 15
    with pytest.raises(ValueError, match="between 5 and 20 seconds"):
        Settings.load(None, {"target_duration": 21}, {})
    with pytest.raises(ValueError, match="VIDEO_FORMAT"):
        Settings(video_format="wide")
    with pytest.raises(ValueError, match="OUTPUT_RESOLUTION"):
        Settings(output_resolution="4k")
    with pytest.raises(ValueError, match="TTS_PROVIDER"):
        Settings(tts_provider="polly")


def test_local_tts_fallback_settings_and_validation():
    assert Settings().tts_fallback_providers == ("coqui", "piper")
    assert Settings().piper_auto_download is True
    settings = Settings.load(None, environ={
        "TTS_FALLBACK_PROVIDERS":"piper, coqui",
        "PIPER_AUTO_DOWNLOAD":"false",
        "PIPER_DOWNLOAD_TIMEOUT_SECONDS":"90",
        "COQUI_TTS_LANGUAGE":"bn",
    })
    assert settings.tts_fallback_providers == ("piper", "coqui")
    assert settings.piper_auto_download is False
    assert settings.piper_download_timeout_seconds == 90
    assert settings.coqui_tts_language == "bn"
    for value in ("coqui,unknown", "piper,piper"):
        with pytest.raises(ValueError, match="TTS_FALLBACK_PROVIDERS"):
            Settings.load(None, environ={"TTS_FALLBACK_PROVIDERS":value})
    with pytest.raises(ValueError, match="PIPER_DOWNLOAD_TIMEOUT_SECONDS"):
        Settings(piper_download_timeout_seconds=10)


def test_unsplash_keys_load_and_are_redacted(tmp_path):
    assert Settings().unsplash_access_key == ""
    assert Settings().unsplash_secret_key == ""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "UNSPLASH_ACCESS_KEY=unsplash-access-dotenv-123456\n"
        "UNSPLASH_SECRET_KEY=unsplash-secret-dotenv-654321\n",
        encoding="utf-8",
    )
    settings = Settings.load(env_file, {}, {"UNSPLASH_ACCESS_KEY": "unsplash-access-environ-abcdef"})
    assert settings.unsplash_access_key == "unsplash-access-environ-abcdef"
    assert settings.unsplash_secret_key == "unsplash-secret-dotenv-654321"
    assert redact(
        "request unsplash-access-environ-abcdef and unsplash-secret-dotenv-654321"
    ) == "request [REDACTED] and [REDACTED]"


def test_elevenlabs_alias_and_redaction(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("ELEVELLABS_API_KEY=el-alias-secret\nTTS_PROVIDER=elevenlabs\n", encoding="utf-8")
    settings = Settings.load(env_file, {}, {})
    assert settings.tts_provider == "elevenlabs"
    assert settings.elevenlabs_api_key == "el-alias-secret"
    assert redact("Header el-alias-secret leaked") == "Header [REDACTED] leaked"


def test_secret_redaction_in_text_and_logs():
    Settings(deepseek_api_key="sk-secret-value-123", pexels_api_key="px-secret-456")
    assert redact("Error with sk-secret-value-123 and px-secret-456") == (
        "Error with [REDACTED] and [REDACTED]"
    )

    records: list[str] = []

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))

    logger = logging.getLogger("test_config_redaction")
    logger.handlers.clear()
    logger.propagate = False
    handler = CaptureHandler()
    handler.addFilter(SecretFilter())
    logger.addHandler(handler)
    logger.error("Auth failed using %s", "sk-secret-value-123")

    assert records
    assert "sk-secret-value-123" not in records[0]
    assert "[REDACTED]" in records[0]


def test_frame_rate_default_dotenv_and_environment(tmp_path):
    assert Settings().frame_rate == 30
    env_file = tmp_path / ".env"
    env_file.write_text("FRAME_RATE=25\n", encoding="utf-8")
    assert Settings.load(env_file, {}, {}).frame_rate == 25
    assert Settings.load(env_file, {}, {"FRAME_RATE": "60"}).frame_rate == 60
    assert Settings.load(env_file, {"frame_rate": 24}, {"FRAME_RATE": "60"}).frame_rate == 24


@pytest.mark.parametrize("value", ["29.97", "50", "abc", "-30"])
def test_frame_rate_rejects_unknown_values(value):
    with pytest.raises(ValueError, match=r"FRAME_RATE must be one of 24, 25, 30, 60"):
        Settings.load(None, {}, {"FRAME_RATE": value})


def test_frame_rate_rejects_direct_construction():
    with pytest.raises(ValueError, match="FRAME_RATE"):
        Settings(frame_rate=48)


def test_frame_fit_default_values_and_rejection():
    assert Settings().frame_fit == "auto"
    for value in ("auto", "crop", "blur"):
        assert Settings.load(None, environ={"FRAME_FIT": value}).frame_fit == value
    with pytest.raises(ValueError, match="FRAME_FIT"):
        Settings.load(None, environ={"FRAME_FIT": "stretch"})


def test_visual_fallback_settings_defaults_overrides_and_colour_validation(tmp_path):
    settings = Settings()
    assert (settings.fallback_photos, settings.fallback_cards) == (True, True)
    assert (settings.card_background, settings.card_text_color) == ("#1F2433", "#FFFFFF")
    env_file = tmp_path / ".env"
    env_file.write_text("FALLBACK_PHOTOS=false\nCARD_BACKGROUND=#000000\nCARD_TEXT_COLOR=#FFEE00\n", encoding="utf-8")
    loaded = Settings.load(env_file, {}, {"FALLBACK_CARDS": "false"})
    assert (loaded.fallback_photos, loaded.fallback_cards) == (False, False)
    assert (loaded.card_background, loaded.card_text_color) == ("#000000", "#FFEE00")
    with pytest.raises(ValueError, match="CARD_BACKGROUND"):
        Settings.load(None, {}, {"CARD_BACKGROUND": "navy"})
    with pytest.raises(ValueError, match="CARD_TEXT_COLOR"):
        Settings.load(None, {}, {"CARD_TEXT_COLOR": "#FFF"})


def test_local_footage_settings_default_override_and_validation(tmp_path, monkeypatch):
    from pipeline import config

    (tmp_path / "assets").mkdir()
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    assert Settings().local_footage_dir == "assets"
    settings = Settings.load(None, environ={
        "LOCAL_FOOTAGE_DIR": "assets/my-library", "LOCAL_FOOTAGE_MIN_MATCH": "0.8"})
    assert settings.local_footage_dir == "assets/my-library"
    assert settings.local_footage_min_match == 0.8
    disabled = Settings.load(None, environ={"LOCAL_FOOTAGE_DIR": ""})
    assert disabled.local_footage_dir == ""

    with pytest.raises(ValueError, match="LOCAL_FOOTAGE_DIR"):
        Settings(local_footage_dir="../outside")
    for value in (0.09, 1.01, float("nan"), True, "not-a-number"):
        with pytest.raises(ValueError, match="LOCAL_FOOTAGE_MIN_MATCH"):
            Settings(local_footage_min_match=value)
    with pytest.raises(ValueError, match="LOCAL_FOOTAGE_MIN_MATCH"):
        Settings.load(None, environ={"LOCAL_FOOTAGE_MIN_MATCH": "bad"})

    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "assets" / "escape"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks are unavailable in this Windows environment")
    with pytest.raises(ValueError, match="LOCAL_FOOTAGE_DIR"):
        Settings(local_footage_dir="assets/escape")


def test_secret_filter_redacts_secrets_inside_non_string_arguments():
    Settings(deepseek_api_key="sk-secret-value-123")
    records = []

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            records.append(self.format(record))

    logger = logging.getLogger("test_config_redaction_objects")
    logger.handlers.clear()
    logger.propagate = False
    handler = CaptureHandler()
    handler.addFilter(SecretFilter())
    logger.addHandler(handler)
    logger.warning("Provider failed: %s", RuntimeError("bad key sk-secret-value-123"))
    logger.warning("Plain %d of %s", 3, {"token": "sk-secret-value-123"})
    assert records and all("sk-secret-value-123" not in line for line in records)
    assert records[1].startswith("Plain 3 of")

def test_coverr_key_loads_and_is_redacted(tmp_path):
    assert Settings().coverr_api_key == ""
    env_file = tmp_path / ".env"
    env_file.write_text("COVERR_API_KEY=coverr-dotenv-secret-123\n", encoding="utf-8")
    settings = Settings.load(env_file, {}, {"COVERR_API_KEY": "coverr-environ-secret-456"})
    assert settings.coverr_api_key == "coverr-environ-secret-456"
    assert redact("request coverr-environ-secret-456") == "request [REDACTED]"
