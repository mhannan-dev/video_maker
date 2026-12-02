from pathlib import Path
from unittest.mock import AsyncMock, Mock
import pytest
from pipeline import tts
from pipeline.config import Settings
from pipeline.workspace import Workspace, read_json


def mock_engine(monkeypatch, failures=0):
    monkeypatch.setattr(tts.edge_tts, "list_voices", AsyncMock(return_value=[{"ShortName":"en-GB-RyanNeural"}]))
    calls = []
    async def save(path):
        calls.append(path)
        Path(path).write_bytes(b"partial" if len(calls) <= failures else b"audio")
        if len(calls) <= failures:
            raise ConnectionError("transient")
    communicator = Mock(return_value=Mock(save=AsyncMock(side_effect=save)))
    monkeypatch.setattr(tts.edge_tts, "Communicate", communicator)
    return communicator, calls


def test_synthesize_retry_and_custom_voice(monkeypatch, tmp_path):
    communicator, calls = mock_engine(monkeypatch, failures=1)
    output = tmp_path / "scene.mp3"
    tts.synthesize("Hello", output, "en-GB-RyanNeural", "+5%", "+2Hz")
    assert output.read_bytes() == b"audio"
    assert len(calls) == 2
    communicator.assert_called_with("Hello", "en-GB-RyanNeural", rate="+5%", pitch="+2Hz")
    assert not list(tmp_path.glob("*.tmp*"))


def test_unknown_voice_and_exhausted_retries(monkeypatch, tmp_path):
    communicator, calls = mock_engine(monkeypatch, failures=10)
    with pytest.raises(ValueError, match="invalid-voice"):
        tts.synthesize("Hello", tmp_path / "a.mp3", "invalid-voice")
    communicator.assert_not_called()
    with pytest.raises(ConnectionError):
        tts.synthesize("Hello", tmp_path / "a.mp3", "en-GB-RyanNeural")
    assert len(calls) == 4  # First attempt plus three retries.
    assert not (tmp_path / "a.mp3").exists()


def test_scene_assembly_gap_durations_and_concat(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "x")
    def synth(text, path, *args):
        path.write_bytes(text.encode())
    monkeypatch.setattr(tts, "synthesize", Mock(side_effect=synth))
    commands = []
    def run(args, **kwargs):
        commands.append(args)
        Path(args[-1]).write_bytes(b"wav")
    monkeypatch.setattr(tts, "run_ffmpeg", run)
    monkeypatch.setattr(tts, "probe_duration", Mock(side_effect=[1.25, 2.25, 3.5]))
    durations = tts.voiceover({"scenes":[{"narration":"one"},{"narration":"two"}]}, Settings(), ws)
    assert durations == read_json(ws.durations) == [1.25, 2.25]
    assert ws.timing_mode_path.read_text(encoding="utf-8").strip() == "measured"
    assert "apad=pad_dur=0.25" in commands[0]
    assert commands[-1][0:4] == ["-f", "concat", "-safe", "0"]
    assert ws.path("audio/concat.txt").read_text() == "file 'scene_01.wav'\nfile 'scene_02.wav'\n"
    assert ws.voiceover.exists() and ws.audio(1).exists() and ws.audio(2).exists()
    assert ws.done("voiceover") is False  # Script is also needed to determine expected scene count.


def test_mismatched_audio_fails_without_durations(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "x")
    ws.durations.write_text("[1]")
    monkeypatch.setattr(tts, "synthesize", lambda *a: None)
    monkeypatch.setattr(tts, "run_ffmpeg", lambda args, **kwargs: Path(args[-1]).touch())
    monkeypatch.setattr(tts, "probe_duration", Mock(side_effect=[1, 9]))
    with pytest.raises(RuntimeError, match="durations"):
        tts.voiceover({"scenes":[{"narration":"one"}]}, Settings(), ws)
    assert not ws.durations.exists()


def test_elevenlabs_synthesis_retry_and_dispatch(monkeypatch, tmp_path):
    from unittest.mock import MagicMock
    import requests

    fail_resp = MagicMock()
    fail_resp.__enter__.return_value = fail_resp
    fail_resp.status_code = 500
    fail_resp.raise_for_status.side_effect = requests.HTTPError("server error", response=fail_resp)

    ok_resp = MagicMock()
    ok_resp.__enter__.return_value = ok_resp
    ok_resp.status_code = 200
    ok_resp.raise_for_status.return_value = None
    ok_resp.iter_content.return_value = iter([b"mp3", b"data"])

    post = Mock(side_effect=[fail_resp, ok_resp])
    monkeypatch.setattr(tts.requests, "post", post)

    ws = Workspace.create(tmp_path, "el")
    monkeypatch.setattr(tts, "run_ffmpeg", lambda args, **kwargs: Path(args[-1]).write_bytes(b"wav"))
    monkeypatch.setattr(tts, "probe_duration", Mock(side_effect=[1.5, 1.5]))

    settings = Settings(
        tts_provider="elevenlabs",
        elevenlabs_api_key="el-key",
        elevenlabs_voice_id="voice-123",
        elevenlabs_model_id="eleven_multilingual_v2",
    )
    durations = tts.voiceover({"scenes": [{"narration": "hello"}]}, settings, ws)
    assert durations == [1.5]
    assert ws.audio(1).read_bytes() == b"mp3data"
    assert post.call_count == 2
    assert post.call_args.args[0].endswith("/voice-123")
    assert post.call_args.kwargs["headers"]["xi-api-key"] == "el-key"


def test_elevenlabs_missing_key_and_auth_error(monkeypatch, tmp_path):
    from unittest.mock import MagicMock
    import requests

    ws = Workspace.create(tmp_path, "el-err")
    with pytest.raises(ValueError, match="ELEVENLABS_API_KEY"):
        tts.voiceover({"scenes": [{"narration": "hello"}]}, Settings(tts_provider="elevenlabs"), ws)

    unauth_resp = MagicMock()
    unauth_resp.__enter__.return_value = unauth_resp
    unauth_resp.status_code = 401
    unauth_resp.raise_for_status.side_effect = requests.HTTPError("unauthorized", response=unauth_resp)
    post = Mock(return_value=unauth_resp)
    monkeypatch.setattr(tts.requests, "post", post)

    with pytest.raises(requests.HTTPError):
        tts.synthesize_elevenlabs("hello", tmp_path / "out.mp3", "bad-key")
    assert post.call_count == 1
