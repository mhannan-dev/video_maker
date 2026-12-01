"""Unit tests for pipeline.media."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
import pytest

from pipeline import media


def test_availability_and_subtitles_filter(monkeypatch):
    monkeypatch.setattr(media.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert media.ffmpeg_available() is True
    assert media.ffprobe_available() is True

    monkeypatch.setattr(
        media.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            a[0], 0, stdout=" .. subtitles V->V Render text subtitles\n", stderr=""
        ),
    )
    assert media.has_subtitles_filter() is True

    monkeypatch.setattr(
        media.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, stdout=" .. scale V->V\n", stderr=""),
    )
    assert media.has_subtitles_filter() is False


def test_probe_duration_and_size(monkeypatch):
    payload = {
        "format": {"duration": "12.5"},
        "streams": [{"codec_type": "video", "width": 1920, "height": 1080, "codec_name": "h264"}],
    }
    monkeypatch.setattr(
        media.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, stdout=json.dumps(payload), stderr=""),
    )
    assert media.probe_duration(Path("clip.mp4")) == pytest.approx(12.5)
    assert media.probe_size(Path("clip.mp4")) == (1920, 1080)


def test_run_ffmpeg_raises_with_stderr_tail(monkeypatch):
    lines = "\n".join(f"err line {i}" for i in range(30))
    monkeypatch.setattr(
        media.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 1, stdout="", stderr=lines),
    )
    with pytest.raises(RuntimeError) as exc_info:
        media.run_ffmpeg(["-i", "in.mp4", "out.mp4"])
    msg = str(exc_info.value)
    assert "err line 29" in msg
    assert "err line 0" not in msg
