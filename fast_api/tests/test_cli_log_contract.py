"""Pin the existing CLI messages consumed by the web runner."""
import logging
from unittest.mock import Mock

from pipeline import cli
from pipeline.config import Settings
from pipeline.workspace import Workspace, write_json


def test_success_skips_and_failure_messages(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    ws = Workspace.create(tmp_path / "assets/temp", "contract")
    write_json(ws.script, {"title":"Contract", "scenes":[{}]})
    output = ws.output_path(tmp_path / "output")
    output.parent.mkdir()
    stages = {step: Mock() for step in cli.STEPS}
    stages["render"].side_effect = output.touch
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
