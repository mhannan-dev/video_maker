from pathlib import Path
from unittest.mock import Mock
from pipeline.config import Settings
from pipeline import cli, render
from pipeline.workspace import Workspace, write_json
from app.schemas import CreateJob
from app.runner import JobRunner


def test_new_jobs_default_to_no_subtitles_and_allow_explicit_enable():
    assert CreateJob(topic="Ocean").subtitles_enabled is False
    assert CreateJob(topic="Ocean", subtitles_enabled=True).subtitles_enabled is True
    assert CreateJob(topic="Ocean", subtitles_enabled=False).subtitles_enabled is False


def test_cli_subtitle_override():
    args = cli.parser().parse_args(["Ocean", "--no-subtitles"])
    assert cli.settings_overrides(args)["subtitles_enabled"] is False
    assert Settings.load(None, environ={"SUBTITLES_ENABLED":"false"}).subtitles_enabled is False


def test_disabled_render_graph_does_not_burn_captions():
    args = render.mix_command("video.mp4", "audio.wav", None, "out.mp4", 10, Settings(subtitles_enabled=False))
    graph = args[args.index("-filter_complex") + 1]
    assert "subtitles=" not in graph
    assert "[0:v]null[video]" in graph


def test_runner_preserves_disabled_subtitles_in_command():
    runner = object.__new__(JobRunner)
    runner.command = ["python", "main.py"]
    runner.store = Mock()
    runner.store.workspace.return_value.root = Path("workspace")
    job = Mock(topic="Ocean", id="id", options={"duration":10,"format":"vertical","voice":"aria","bgm":"none","subtitles_enabled":False})
    assert "--no-subtitles" in runner.command_for(job)
    job.options.pop("subtitles_enabled")
    assert "--no-subtitles" not in runner.command_for(job)


def test_disabled_subtitle_stage_is_not_called(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path / "assets/temp", "topic")
    write_json(ws.script, {"title":"Ocean", "scenes":[{}]})
    output = ws.output_path(tmp_path / "output")
    output.parent.mkdir()
    stages = {step:Mock() for step in cli.STEPS}
    stages["render"].side_effect = output.touch
    monkeypatch.setattr(cli, "preflight", lambda *args:None)
    assert cli.run_pipeline("Ocean", Settings(subtitles_enabled=False), ws, tmp_path, stages=stages) == 0
    stages["subtitles"].assert_not_called()
    stages["render"].assert_called_once()
