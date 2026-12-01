"""Offline checks for the opt-in test's gating and acceptance criteria."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pipeline.config import Settings
from pipeline.workspace import Workspace, write_json


@pytest.fixture
def e2e():
    spec = importlib.util.spec_from_file_location(
        "pipeline_e2e_contract", Path(__file__).with_name("test_pipeline_integration.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_no_opt_in_skips_before_services(monkeypatch, e2e):
    monkeypatch.delenv("RUN_PIPELINE_E2E", raising=False)
    run = Mock()
    monkeypatch.setattr(e2e.subprocess, "run", run)
    with pytest.raises(pytest.skip.Exception, match="RUN_PIPELINE_E2E"):
        e2e.test_real_pipeline_cli()
    run.assert_not_called()


def test_missing_credentials_skips_before_services(monkeypatch, e2e):
    monkeypatch.setenv("RUN_PIPELINE_E2E", "1")
    monkeypatch.setattr(e2e.Settings, "load", Mock(return_value=Settings()))
    run = Mock()
    monkeypatch.setattr(e2e.subprocess, "run", run)
    with pytest.raises(pytest.skip.Exception, match="credentials"):
        e2e.test_real_pipeline_cli()
    run.assert_not_called()


def test_e2e_requires_landscape_and_compares_saved_voiceover(monkeypatch, tmp_path, e2e):
    monkeypatch.setenv("RUN_PIPELINE_E2E", "1")
    monkeypatch.setenv("VIDEO_FORMAT", "vertical")
    monkeypatch.delenv("VIDEO_MAKER_ROOT", raising=False)
    monkeypatch.setattr(e2e, "__file__", str(tmp_path / "fast_api/tests/test_pipeline_integration.py"))
    monkeypatch.setattr(e2e.Settings, "load", Mock(return_value=Settings(
        deepseek_api_key="mock-deepseek-key", pexels_api_key="mock-stock-key", video_format="vertical")))
    for name in ("ffmpeg_available", "ffprobe_available", "has_subtitles_filter"):
        monkeypatch.setattr(e2e, name, lambda: True)
    ws = Workspace.create(tmp_path / "assets/temp", "topic")
    write_json(ws.script, {"title": "Test title", "scenes": [{}]})
    ws.voiceover.touch()
    output = ws.output_path(tmp_path / "output")
    output.parent.mkdir()
    output.touch()
    run = Mock(return_value=SimpleNamespace(returncode=0, stdout=str(output) + "\n", stderr=""))
    monkeypatch.setattr(e2e.subprocess, "run", run)
    monkeypatch.setattr(e2e, "probe", lambda _: {"streams": [
        {"codec_type": "video", "width": 1920, "height": 1080, "codec_name": "h264"},
        {"codec_type": "audio", "codec_name": "aac"}]})
    durations = Mock(side_effect=lambda path: 20.1 if path == output else 20.0)
    monkeypatch.setattr(e2e, "probe_duration", durations)
    e2e.test_real_pipeline_cli()
    assert run.call_args.args[0][-2:] == ["--duration", "20"]
    assert run.call_args.args[0][1] == str(tmp_path / "fast_api" / "main.py")
    assert run.call_args.kwargs["cwd"] == tmp_path
    assert run.call_args.kwargs["env"]["VIDEO_FORMAT"] == "landscape"
    assert {call.args[0] for call in durations.call_args_list} == {output, ws.voiceover}
