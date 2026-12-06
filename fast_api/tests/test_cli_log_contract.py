"""Pin the existing CLI messages consumed by the web runner."""
import logging
import threading
from types import SimpleNamespace
from unittest.mock import Mock

from app.runner import JobRunner
from pipeline import cli
from pipeline.config import Settings
from pipeline.workspace import Workspace, write_json
from pipeline.render import render_fingerprint, workspace_fingerprint


def test_success_skips_and_failure_messages(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    ws = Workspace.create(tmp_path / "assets/temp", "contract")
    write_json(ws.script, {"title":"Contract", "scenes":[{}]})
    output = ws.output_path(tmp_path / "output")
    output.parent.mkdir()
    stages = {step: Mock() for step in cli.STEPS}
    def broll():
        write_json(ws.sources, [{"scene_index": 1}])
        ws.clip(1).touch()
    def speech():
        ws.set_timing_mode("measured")
        write_json(ws.durations, [1])
        ws.audio(1).touch()
        ws.voiceover.touch()
    def render():
        output.touch()
        ws.output_srt(tmp_path / "output").touch()  # the real render writes the sidecar SRT
        ws.set_render_fingerprint(workspace_fingerprint(Settings(), ws))
    stages["broll"].side_effect = broll
    stages["voiceover"].side_effect = speech
    stages["subtitles"].side_effect = ws.subtitles.touch
    stages["render"].side_effect = render
    with caplog.at_level(logging.INFO):
        assert cli.run_pipeline("contract", Settings(), ws, tmp_path, stages=stages) == 0
    messages = [r.getMessage() for r in caplog.records]
    assert messages == [text for step in cli.STEPS for text in (f"Starting step {step}", f"Finished step {step}")]
    caplog.clear()
    with caplog.at_level(logging.INFO):
        assert cli.run_pipeline("contract", Settings(), ws, tmp_path, resume=True, stages=stages) == 0
    assert "Skipping completed step script" in caplog.messages
    assert "Skipping completed step render" in caplog.messages
    caplog.clear()
    stages["voiceover"].side_effect = RuntimeError("synthetic failure")
    with caplog.at_level(logging.INFO):
        assert cli.run_pipeline("contract", Settings(), ws, tmp_path, stages=stages) == 1
    assert caplog.messages[-1] == f"Step voiceover failed in workspace {ws.root}: synthetic failure"


def test_runner_marks_disabled_speech_stages_as_skipped(tmp_path):
    ws = Workspace.create(tmp_path, "audio mode")
    job = SimpleNamespace(
        status="running",
        steps={"voiceover": "pending", "subtitles": "pending"},
        updated_at=None,
        failed_step=None,
        error=None,
    )
    store = Mock()
    store.lock = threading.RLock()
    store.workspace.return_value = ws
    store.get.return_value = job
    runner = object.__new__(JobRunner)
    runner.store = store

    runner._line("job-id", "INFO Skipping completed step voiceover (disabled by job options)")
    runner._line("job-id", "INFO Skipping completed step subtitles (disabled by job options)")

    assert job.steps == {"voiceover": "skipped", "subtitles": "skipped"}
