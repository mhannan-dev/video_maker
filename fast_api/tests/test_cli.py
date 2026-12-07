from pathlib import Path
from datetime import datetime, timedelta, timezone
import os
from unittest.mock import Mock
import wave
import pytest
from pipeline import cli
from pipeline.config import Settings
from pipeline.workspace import Workspace, read_json, write_json
from pipeline.fingerprints import narration_options, caption_options, speech_inputs, caption_inputs


def test_no_bgm_flag_and_mutual_exclusion():
    args = cli.parser().parse_args(["topic", "--no-bgm"])
    assert cli.settings_overrides(args)["bgm_disabled"] is True
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["topic", "--no-bgm", "--bgm", "track.mp3"])


def test_voiceover_flags_override_settings_and_conflicts_are_rejected(tmp_path):
    disabled = cli.parser().parse_args(["topic", "--no-voiceover"])
    overrides = cli.settings_overrides(disabled)
    assert overrides["voiceover_enabled"] is False
    settings = Settings.load(
        tmp_path / "missing.env",
        overrides,
        {"VOICEOVER_ENABLED": "true", "SUBTITLES_ENABLED": "true"},
    )
    assert settings.voiceover_enabled is False
    assert settings.subtitles_enabled is False

    enabled = cli.parser().parse_args(["topic", "--voiceover"])
    assert Settings.load(
        tmp_path / "missing.env",
        cli.settings_overrides(enabled),
        {"VOICEOVER_ENABLED": "false"},
    ).voiceover_enabled is True
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["topic", "--voiceover", "--no-voiceover"])


def test_arguments_override_settings(tmp_path):
    args = cli.parser().parse_args(["black holes", "--duration", "20", "--format", "vertical",
                                  "--tts-provider", "elevenlabs", "--elevenlabs-voice", "voice-abc",
                                  "--voice", "en-GB-RyanNeural", "--language", "Bangla", "--bgm", "song.wav",
                                  "--resolution", "1440p"])
    settings = Settings.load(tmp_path / "none", cli.settings_overrides(args), {})
    assert settings.target_duration == 20 and settings.resolution == (1440,2560)
    assert settings.tts_provider == "elevenlabs" and settings.elevenlabs_voice_id == "voice-abc"
    assert settings.tts_voice == "en-GB-RyanNeural" and settings.language == "bn"
    assert Path(settings.bgm_file).is_absolute()


def test_cli_duration_cannot_exceed_twenty_seconds(tmp_path):
    args = cli.parser().parse_args(["topic", "--duration", "21"])
    with pytest.raises(ValueError, match="between 5 and 20 seconds"):
        Settings.load(tmp_path / "none", cli.settings_overrides(args), {})


@pytest.mark.parametrize("argv", [
    ["how volcanoes form"],
    ["black holes", "--format", "vertical", "--duration", "15"],
    ["ocean currents", "--voice", "en-GB-RyanNeural", "--language", "English", "--bgm", "assets/bgm/music.wav"],
    ["black holes", "--resolution", "720p"],
    ["ocean currents", "--format", "cinema", "--resolution", "1080p"],
    ["--resume", "assets/temp/20261201-153000_how-volcanoes-form"],
    ["--resume", "assets/temp/20261201-153000_black-holes", "--format", "vertical", "--duration", "15"],
    ["how volcanoes form", "--cleanup"],
])
def test_documented_usage_parses(argv):
    assert cli.parser().parse_args(argv)


@pytest.mark.parametrize("video_format", ["landscape", "vertical", "square", "portrait", "cinema"])
def test_format_accepts_every_canvas(video_format):
    args = cli.parser().parse_args(["topic", "--format", video_format])
    assert cli.settings_overrides(args)["video_format"] == video_format


def test_format_rejects_unknown_canvas():
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["topic", "--format", "wide"])


def test_caption_flags_override_settings(tmp_path):
    args = cli.parser().parse_args([
        "topic", "--subtitle-style", "highlight", "--subtitle-position", "middle",
        "--subtitle-size", "large", "--subtitle-color", "yellow",
        "--subtitle-highlight-color", "cyan", "--subtitle-words", "2",
        "--no-burn-subtitles",
    ])
    settings = Settings.load(tmp_path / "missing.env", cli.settings_overrides(args), {})
    assert settings.sub_style == "highlight"
    assert settings.sub_position == "middle"
    assert settings.sub_size == "large"
    assert settings.sub_text_color == "yellow"
    assert settings.sub_highlight_color == "cyan"
    assert settings.sub_max_words == 2
    assert settings.burn_subtitles is False


def test_caption_flags_fall_back_to_dotenv(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "SUB_STYLE=box\nSUB_POSITION=top\nSUB_SIZE=small\nSUB_TEXT_COLOR=yellow\n"
        "SUB_HIGHLIGHT_COLOR=green\nSUB_MAX_WORDS=4\nBURN_SUBTITLES=false\n",
        encoding="utf-8",
    )
    args = cli.parser().parse_args(["topic"])
    settings = Settings.load(env_file, cli.settings_overrides(args), {})
    assert settings.sub_style == "box"
    assert settings.sub_position == "top"
    assert settings.sub_size == "small"
    assert settings.sub_text_color == "yellow"
    assert settings.sub_highlight_color == "green"
    assert settings.sub_max_words == 4
    assert settings.burn_subtitles is False


@pytest.mark.parametrize("words", ["0", "9", "many"])
def test_caption_words_flag_rejects_out_of_range_values(words):
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["topic", "--subtitle-words", words])


def test_preflight_collects_all_problems(monkeypatch):
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: False)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: False)
    with pytest.raises(RuntimeError) as error:
        cli.preflight(Settings(fallback_cards=False))
    message = str(error.value)
    assert all(word in message for word in ("DEEPSEEK_API_KEY", "FFmpeg", "ffprobe"))
    assert "PEXELS_API_KEY" not in message and "PIXABAY_API_KEY" not in message
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: False)
    with pytest.raises(RuntimeError, match="libass"):
        cli.preflight(Settings(deepseek_api_key="fake", pexels_api_key="fake"))
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: True)
    with pytest.raises(RuntimeError, match="ELEVENLABS_API_KEY"):
        cli.preflight(Settings(deepseek_api_key="fake", pexels_api_key="fake", tts_provider="elevenlabs"))


def test_preflight_accepts_unsplash_as_the_only_stock_provider(monkeypatch):
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: True)
    monkeypatch.setattr(cli, "has_bengali_glyph", lambda *_: True)
    cli.preflight(Settings(deepseek_api_key="fake", unsplash_access_key="unsplash-test-access"))


def test_preflight_allows_missing_primary_key_when_local_fallback_is_ready(monkeypatch):
    from pipeline import local_tts

    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: True)
    monkeypatch.setattr(cli, "has_bengali_glyph", lambda *_: True)
    monkeypatch.setattr(local_tts, "_module_available", lambda name: name == "piper")
    settings = Settings(
        deepseek_api_key="fake", pexels_api_key="fake", tts_provider="elevenlabs",
        tts_fallback_providers=("piper",), language="bn",
    )
    cli.preflight(settings)


def test_fallback_configuration_is_part_of_narration_inputs():
    primary_only = narration_options(Settings(tts_fallback_providers=()))
    with_piper = narration_options(Settings(tts_fallback_providers=("piper",)))
    assert primary_only["fallback_providers"] == []
    assert with_piper["fallback_providers"] == ["piper"]
    assert primary_only != with_piper


def test_default_fallback_chain_preserves_legacy_narration_fingerprint_shape():
    options = narration_options(Settings())
    assert set(options) == {"provider", "voice", "model", "rate", "pitch", "language", "scene_gap"}


def ready_workspace(root):
    ws = Workspace.create(root / "assets/temp", "topic")
    write_json(ws.script, {"title":"Test", "scenes":[{"narration":"One", "visual_keyword":"ocean"}]})
    write_json(ws.sources, [{"scene_index": 1}])
    write_json(ws.durations, [1])
    for path in (ws.clip(1), ws.audio(1), ws.voiceover, ws.subtitles):
        path.touch()
    write_json(ws.path("speech_inputs.json"), speech_inputs(ws, narration_options(Settings())))
    write_json(ws.path("caption_inputs.json"), caption_inputs(ws, caption_options(Settings())))
    return ws


def test_resume_only_renders_and_prints_output(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "preflight", lambda *a: None)
    ws = ready_workspace(tmp_path)
    stages = {name: Mock() for name in cli.STEPS}
    def render():
        output = ws.output_path(tmp_path / "output")
        output.parent.mkdir()
        output.touch()
    stages["render"].side_effect = render
    assert cli.run_pipeline(None, Settings(), ws, tmp_path, resume=True, stages=stages) == 0
    for name in cli.STEPS[:-1]:
        stages[name].assert_not_called()
    stages["render"].assert_called_once()
    assert str(ws.output_path(tmp_path / "output")) in capsys.readouterr().out
    assert ws.root.exists()


def test_failure_names_step_workspace_and_keeps_artifacts(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(cli, "preflight", lambda *a: None)
    ws = ready_workspace(tmp_path)
    stages = {name: Mock() for name in cli.STEPS}
    stages["broll"].side_effect = RuntimeError("download failed")
    assert cli.run_pipeline("topic", Settings(), ws, tmp_path, cleanup=True, stages=stages) == 1
    assert "broll" in caplog.text and str(ws.root) in caplog.text
    assert ws.root.exists()
    stages["voiceover"].assert_not_called()


def test_cleanup_only_after_success_and_within_temp_base(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "preflight", lambda *a: None)
    ws = ready_workspace(tmp_path)
    output = ws.output_path(tmp_path / "output")
    output.parent.mkdir()
    output.touch()
    ws.output_srt(tmp_path / "output").touch()
    assert cli.run_pipeline(None, Settings(), ws, tmp_path, resume=True, cleanup=True) == 0
    assert not ws.root.exists() and output.exists()
    external = Workspace.create(tmp_path / "external", "topic")
    with pytest.raises(ValueError, match="Cleanup"):
        cli.cleanup_workspace(external, tmp_path / "assets/temp")
    assert external.root.exists()


def test_main_configuration_failure_redacts_secrets(monkeypatch, tmp_path, capsys):
    secret = "private-test-token"
    (tmp_path / ".env").write_text(f"DEEPSEEK_API_KEY={secret}\nPEXELS_API_KEY=fake\n")
    monkeypatch.setattr(cli, "preflight", Mock(side_effect=RuntimeError(f"HTTP error {secret}")))
    assert cli.main(["topic"], project_root=tmp_path) == 1
    error = capsys.readouterr().err
    assert secret not in error and "[REDACTED]" in error and "preflight" in error


def test_resume_preflight_does_not_require_unused_provider_credentials(monkeypatch, tmp_path):
    ws = ready_workspace(tmp_path)
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: True)
    cli.preflight(Settings(language="en"), ws, True, tmp_path / "output")


def test_preflight_requires_bengali_font_for_bangla_subtitles(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: True)
    monkeypatch.setattr(cli, "has_bengali_glyph", lambda _: False)
    settings = Settings(deepseek_api_key="fake", pexels_api_key="fake")

    with pytest.raises(RuntimeError, match="assets/fonts"):
        cli.preflight(settings, project_root=tmp_path)

    monkeypatch.setattr(cli, "has_bengali_glyph", lambda _: True)
    cli.preflight(settings, project_root=tmp_path)


def test_preflight_without_voiceover_skips_tts_and_subtitle_requirements(monkeypatch):
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    monkeypatch.setattr(
        cli,
        "has_subtitles_filter",
        Mock(side_effect=AssertionError("subtitle support must not be checked")),
    )
    settings = Settings(
        deepseek_api_key="fake",
        pexels_api_key="fake",
        tts_provider="elevenlabs",
        voiceover_enabled=False,
        subtitles_enabled=True,
        fallback_cards=False,
    )

    assert settings.subtitles_enabled is False
    cli.preflight(settings)


def test_preflight_without_voiceover_still_requires_general_dependencies(monkeypatch):
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: False)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: False)
    with pytest.raises(RuntimeError) as error:
        cli.preflight(Settings(voiceover_enabled=False, fallback_cards=False))

    message = str(error.value)
    assert all(
        value in message
            for value in ("DEEPSEEK_API_KEY", "FFmpeg", "ffprobe")
    )
    assert "ELEVENLABS_API_KEY" not in message


def test_preflight_without_voiceover_still_validates_selected_bgm(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    settings = Settings(
        deepseek_api_key="fake",
        pexels_api_key="fake",
        voiceover_enabled=False,
        bgm_file=str(tmp_path / "missing.mp3"),
    )

    with pytest.raises(RuntimeError, match="BGM file does not exist"):
        cli.preflight(settings)


def test_non_narrated_pipeline_skips_speech_stages_and_generates_timing(monkeypatch, tmp_path, caplog):
    ws = Workspace.create(tmp_path / "assets/temp", "topic")
    stages = {name: Mock() for name in cli.STEPS}
    stages["script"].side_effect = lambda: write_json(
        ws.script, {"title": "Timing", "scenes": [{}, {}, {}]}
    )

    def render():
        assert read_json(ws.durations) == [84 / 25, 83 / 25, 83 / 25]
        output = ws.output_path(tmp_path / "output")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.touch()

    stages["render"].side_effect = render
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    caplog.set_level("INFO")
    settings = Settings(target_duration=10, frame_rate=25, voiceover_enabled=False, fallback_cards=False)

    assert cli.run_pipeline("topic", settings, ws, tmp_path, stages=stages) == 0

    stages["voiceover"].assert_not_called()
    stages["subtitles"].assert_not_called()
    assert "Skipping completed step voiceover (disabled by job options)" in caplog.messages
    assert "Skipping completed step subtitles (disabled by job options)" in caplog.messages


def test_resume_invalidates_render_on_mode_changes_and_reuses_media(monkeypatch, tmp_path):
    ws = ready_workspace(tmp_path)
    output = ws.output_path(tmp_path / "output")
    output.parent.mkdir(parents=True)
    output.touch()
    ws.output_srt(tmp_path / "output").touch()
    narrated_settings = Settings()
    silent_settings = Settings(voiceover_enabled=False)
    ws.set_render_fingerprint(cli.render_fingerprint(narrated_settings))
    monkeypatch.setattr(cli, "preflight", lambda *args: None)

    interrupted = {name: Mock() for name in cli.STEPS}
    interrupted["render"].side_effect = RuntimeError("simulated render interruption")
    assert cli.run_pipeline(
        None, silent_settings, ws, tmp_path, resume=True, stages=interrupted
    ) == 1
    assert ws.timing_mode_path.read_text(encoding="utf-8").strip() == "generated"
    assert ws.render_matches(tmp_path / "output", cli.render_fingerprint(narrated_settings))
    interrupted["script"].assert_not_called()
    interrupted["broll"].assert_not_called()
    interrupted["voiceover"].assert_not_called()

    silent = {name: Mock() for name in cli.STEPS}
    def publish_silent():
        output.touch()
        ws.set_render_fingerprint(cli.render_fingerprint(silent_settings))
    silent["render"].side_effect = publish_silent
    assert cli.run_pipeline(None, silent_settings, ws, tmp_path, resume=True, stages=silent) == 0
    silent["script"].assert_not_called()
    silent["broll"].assert_not_called()
    silent["voiceover"].assert_not_called()
    silent["render"].assert_called_once()

    narrated = {name: Mock() for name in cli.STEPS}
    def synthesize_again():
        ws.set_timing_mode("measured")
        write_json(ws.durations, [1])
    narrated["voiceover"].side_effect = synthesize_again
    narrated["render"].side_effect = lambda: (
        output.touch(), ws.set_render_fingerprint(cli.render_fingerprint(narrated_settings))
    )
    assert cli.run_pipeline(None, narrated_settings, ws, tmp_path, resume=True, stages=narrated) == 0
    narrated["script"].assert_not_called()
    narrated["broll"].assert_not_called()
    narrated["voiceover"].assert_called_once()
    narrated["render"].assert_called_once()
    assert ws.timing_mode_path.read_text(encoding="utf-8").strip() == "measured"


def test_new_run_stage_order_and_main_shim(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "preflight", lambda *a: None)
    order = []
    script = {"title":"Title", "scenes":[{"narration":"one", "visual_keyword":"ocean"}]}
    def generate(topic, settings, ws):
        order.append("script")
        write_json(ws.script, script)
    def render(script, settings, ws, output_dir, *args):
        order.append("render")
        output_dir.mkdir()
        ws.output_path(output_dir).touch()
    monkeypatch.setattr(cli, "generate_script", generate)
    monkeypatch.setattr(cli, "source_broll", lambda *a, **k: order.append("broll"))
    monkeypatch.setattr(cli, "voiceover", lambda *a: order.append("voiceover"))
    monkeypatch.setattr(cli, "transcribe", lambda *a: order.append("subtitles"))
    monkeypatch.setattr(cli, "render_video", render)
    assert cli.main(["topic"], project_root=tmp_path) == 0
    assert order == list(cli.STEPS)
    assert "_title.mp4" in capsys.readouterr().out


def test_broll_runs_and_gets_the_history_when_history_is_given(monkeypatch, tmp_path):
    """Regression: with --history (every API job after the first) the broll stage once
    returned a lambda instead of calling source_broll, so no footage was sourced and the
    render failed with "No valid source record for scene 1"."""
    monkeypatch.setattr(cli, "preflight", lambda *a: None)
    script = {"title": "Title", "scenes": [{"narration": "one", "visual_keyword": "ocean"}]}
    monkeypatch.setattr(cli, "generate_script", lambda topic, settings, ws: write_json(ws.script, script))
    seen = {}

    def broll(script, settings, ws, history=None):
        seen["history"] = history
        write_json(ws.sources, [{"scene_index": 1, "provider": "pexels", "video_id": "1"}])
    monkeypatch.setattr(cli, "source_broll", broll)
    monkeypatch.setattr(cli, "voiceover", lambda *a: None)
    monkeypatch.setattr(cli, "transcribe", lambda *a: None)

    def render(script, settings, ws, output_dir, *args):
        output_dir.mkdir()
        ws.output_path(output_dir).touch()
    monkeypatch.setattr(cli, "render_video", render)
    history = tmp_path / "history.json"
    write_json(history, {"v": 1, "items": [{"provider": "pexels", "video_id": "old",
                                            "signature": None, "used_at": 1}]})

    assert cli.main(["topic", "--history", str(history)], project_root=tmp_path) == 0
    assert "history" in seen, "source_broll was never called"
    assert [item["video_id"] for item in seen["history"].items] == ["old"]


def _old_finished_workspace(root, topic="Old run"):
    workspace = Workspace.create(
        root / "assets/temp",
        topic,
        now=datetime(2020, 1, 1, 12, 0, 0),
    )
    write_json(workspace.script, {"title": topic, "scenes": [{"narration": "Hi"}]})
    for folder in ("clips", "audio", "render"):
        (workspace.path(folder) / "intermediate.bin").write_bytes(b"intermediate")
    output_dir = root / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    video = workspace.output_path(output_dir)
    video.touch()
    workspace.output_srt(output_dir).touch()
    old_mtime = (datetime.now(timezone.utc) - timedelta(days=30)).timestamp()
    os.utime(video, (old_mtime, old_mtime))
    return workspace


def test_main_prunes_old_runs_before_starting_a_new_workspace(monkeypatch, tmp_path):
    old_workspace = _old_finished_workspace(tmp_path)
    run = Mock(return_value=0)
    monkeypatch.setattr(cli, "run_pipeline", run)

    assert cli.main(["New topic"], project_root=tmp_path) == 0

    assert old_workspace.path("pruned.json").is_file()
    assert all(not old_workspace.path(folder).exists() for folder in ("clips", "audio", "render"))
    assert run.call_args.args[2].root.parent == (tmp_path / "assets/temp")


def test_main_cleanup_failure_does_not_block_the_run(monkeypatch, tmp_path, caplog):
    run = Mock(return_value=0)
    monkeypatch.setattr(cli, "prune_workspaces", Mock(side_effect=RuntimeError("cleanup busy")))
    monkeypatch.setattr(cli, "run_pipeline", run)

    assert cli.main(["New topic"], project_root=tmp_path) == 0

    assert run.called
    assert "Temporary workspace cleanup failed: cleanup busy" in caplog.text


def test_main_skips_the_workspace_being_resumed(monkeypatch, tmp_path):
    workspace = _old_finished_workspace(tmp_path, "Resume this run")
    run = Mock(return_value=0)
    monkeypatch.setattr(cli, "run_pipeline", run)

    assert cli.main(["--resume", str(workspace.root)], project_root=tmp_path) == 0

    assert workspace.path("clips").is_dir()
    assert not workspace.path("pruned.json").exists()
    assert run.call_args.args[2].root == workspace.root


def test_resume_of_pruned_workspace_skips_all_stages(monkeypatch, tmp_path):
    workspace = _old_finished_workspace(tmp_path)
    write_json(workspace.path("pruned.json"), {"bytes_freed": 10})
    stages = {name: Mock() for name in cli.STEPS}
    monkeypatch.setattr(cli, "preflight", lambda *args: None)

    assert cli.run_pipeline(
        None, Settings(), workspace, tmp_path, resume=True, stages=stages
    ) == 0

    for stage in stages.values():
        stage.assert_not_called()


def test_fps_flag_overrides_dotenv(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("FRAME_RATE=25\n", encoding="utf-8")
    args = cli.parser().parse_args(["topic", "--fps", "60"])
    assert cli.settings_overrides(args)["frame_rate"] == 60
    assert Settings.load(env_file, cli.settings_overrides(args), {}).frame_rate == 60
    omitted = cli.parser().parse_args(["topic"])
    assert cli.settings_overrides(omitted)["frame_rate"] is None
    assert Settings.load(env_file, cli.settings_overrides(omitted), {}).frame_rate == 25


def test_fps_flag_rejects_unknown_rate():
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["topic", "--fps", "50"])


def test_documented_audio_modes_parse_with_synthetic_local_music(monkeypatch, tmp_path):
    music = tmp_path / "assets" / "bgm" / "synthetic.wav"
    music.parent.mkdir(parents=True)
    with wave.open(str(music), "wb") as track:
        track.setnchannels(1)
        track.setsampwidth(2)
        track.setframerate(8000)
        track.writeframes(b"\0\0" * 800)

    music_args = cli.parser().parse_args([
        "A short forest scene", "--duration", "10", "--no-voiceover", "--bgm", str(music)
    ])
    music_settings = Settings.load(
        tmp_path / "missing.env",
        cli.settings_overrides(music_args),
        {"DEEPSEEK_API_KEY": "fake", "PEXELS_API_KEY": "fake", "FALLBACK_CARDS": "false"},
    )
    silent_args = cli.parser().parse_args([
        "A short forest scene", "--duration", "10", "--no-voiceover", "--no-bgm"
    ])
    silent_settings = Settings.load(
        tmp_path / "missing.env",
        cli.settings_overrides(silent_args),
        {"DEEPSEEK_API_KEY": "fake", "PEXELS_API_KEY": "fake", "FALLBACK_CARDS": "false"},
    )

    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    monkeypatch.setattr(
        cli,
        "has_subtitles_filter",
        Mock(side_effect=AssertionError("non-narrated examples must not require libass")),
    )
    cli.preflight(music_settings)
    cli.preflight(silent_settings)

    assert music_settings.bgm_file == str(music.resolve())
    assert music_settings.voiceover_enabled is False and music_settings.subtitles_enabled is False
    assert silent_settings.bgm_disabled is True and silent_settings.voiceover_enabled is False


def test_frame_fit_flag_overrides_environment():
    args = cli.parser().parse_args(["topic", "--frame-fit", "crop"])
    assert Settings.load(None, cli.settings_overrides(args), {"FRAME_FIT": "blur"}).frame_fit == "crop"
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["topic", "--frame-fit", "stretch"])


def test_text_cards_require_libass_even_without_captions(monkeypatch):
    for name in ("ffmpeg_available", "ffprobe_available"):
        monkeypatch.setattr(cli, name, lambda: True)
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: False)
    keys = dict(deepseek_api_key="fake", pexels_api_key="fake", subtitles_enabled=False)
    with pytest.raises(RuntimeError, match="libass"):
        cli.preflight(Settings(**keys, fallback_cards=True))
    cli.preflight(Settings(**keys, fallback_cards=False))


def test_preflight_rejects_music_outside_the_library(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: True)
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    outside = tmp_path / "elsewhere.mp3"
    outside.write_bytes(b"music")
    library = tmp_path / "assets/bgm"
    library.mkdir(parents=True)
    inside = library / "track.mp3"
    inside.write_bytes(b"music")
    base = dict(deepseek_api_key="fake", pexels_api_key="fake", voiceover_enabled=False,
                subtitles_enabled=False, language="en", effects_mode="off")
    with pytest.raises(RuntimeError, match="Put the music file in assets/bgm"):
        cli.preflight(Settings(**base, bgm_file=str(outside)), project_root=tmp_path)
    cli.preflight(Settings(**base, bgm_file=str(inside)), project_root=tmp_path)
