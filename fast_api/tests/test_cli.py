from pathlib import Path
from datetime import datetime, timedelta, timezone
import os
from unittest.mock import Mock
import pytest
from pipeline import cli
from pipeline.config import Settings
from pipeline.workspace import Workspace, write_json


def test_no_bgm_flag_and_mutual_exclusion():
    args = cli.parser().parse_args(["topic", "--no-bgm"])
    assert cli.settings_overrides(args)["bgm_disabled"] is True
    with pytest.raises(SystemExit):
        cli.parser().parse_args(["topic", "--no-bgm", "--bgm", "track.mp3"])


def test_arguments_override_settings(tmp_path):
    args = cli.parser().parse_args(["black holes", "--duration", "45", "--format", "vertical",
                                  "--tts-provider", "elevenlabs", "--elevenlabs-voice", "voice-abc",
                                  "--voice", "en-GB-RyanNeural", "--language", "Bangla", "--bgm", "song.wav",
                                  "--resolution", "1440p"])
    settings = Settings.load(tmp_path / "none", cli.settings_overrides(args), {})
    assert settings.target_duration == 45 and settings.resolution == (1440,2560)
    assert settings.tts_provider == "elevenlabs" and settings.elevenlabs_voice_id == "voice-abc"
    assert settings.tts_voice == "en-GB-RyanNeural" and settings.language == "Bangla"
    assert Path(settings.bgm_file).is_absolute()


@pytest.mark.parametrize("argv", [
    ["how volcanoes form"],
    ["black holes", "--format", "vertical", "--duration", "45"],
    ["ocean currents", "--voice", "en-GB-RyanNeural", "--language", "English", "--bgm", "assets/bgm/music.wav"],
    ["black holes", "--resolution", "720p"],
    ["--resume", "assets/temp/20261201-153000_how-volcanoes-form"],
    ["--resume", "assets/temp/20261201-153000_black-holes", "--format", "vertical", "--duration", "45"],
    ["how volcanoes form", "--cleanup"],
])
def test_documented_usage_parses(argv):
    assert cli.parser().parse_args(argv)


def test_preflight_collects_all_problems(monkeypatch):
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: False)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: False)
    with pytest.raises(RuntimeError) as error:
        cli.preflight(Settings())
    message = str(error.value)
    assert all(word in message for word in ("DEEPSEEK_API_KEY", "PEXELS_API_KEY", "PIXABAY_API_KEY", "FFmpeg", "ffprobe"))
    monkeypatch.setattr(cli, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(cli, "ffprobe_available", lambda: True)
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: False)
    with pytest.raises(RuntimeError, match="libass"):
        cli.preflight(Settings(deepseek_api_key="fake", pexels_api_key="fake"))
    monkeypatch.setattr(cli, "has_subtitles_filter", lambda: True)
    with pytest.raises(RuntimeError, match="ELEVENLABS_API_KEY"):
        cli.preflight(Settings(deepseek_api_key="fake", pexels_api_key="fake", tts_provider="elevenlabs"))


def ready_workspace(root):
    ws = Workspace.create(root / "assets/temp", "topic")
    write_json(ws.script, {"title":"Test", "scenes":[{"narration":"One", "visual_keyword":"ocean"}]})
    write_json(ws.sources, [{}])
    write_json(ws.durations, [1])
    for path in (ws.clip(1), ws.audio(1), ws.voiceover, ws.subtitles):
        path.touch()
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
    cli.preflight(Settings(), ws, True, tmp_path / "output")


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
    monkeypatch.setattr(cli, "source_broll", lambda *a: order.append("broll"))
    monkeypatch.setattr(cli, "voiceover", lambda *a: order.append("voiceover"))
    monkeypatch.setattr(cli, "transcribe", lambda *a: order.append("subtitles"))
    monkeypatch.setattr(cli, "render_video", render)
    assert cli.main(["topic"], project_root=tmp_path) == 0
    assert order == list(cli.STEPS)
    assert "_title.mp4" in capsys.readouterr().out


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
