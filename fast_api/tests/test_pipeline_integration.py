"""Explicitly opt-in full CLI test: real services, real costs, local artifacts."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from pipeline.config import Settings, redact
from pipeline.media import ffmpeg_available, ffprobe_available, has_subtitles_filter, probe, probe_duration
from pipeline.workspace import Workspace

pytestmark = pytest.mark.integration


def test_real_pipeline_cli():
    if os.environ.get("RUN_PIPELINE_E2E") != "1":
        pytest.skip("Set RUN_PIPELINE_E2E=1 to allow real API calls and billed generation")
    code_root = Path(__file__).resolve().parents[1]  # fast_api/
    root = Path(os.environ.get("VIDEO_MAKER_ROOT") or code_root.parent).resolve()  # data: .env, assets/, output/
    settings = Settings.load(root / ".env")
    if not settings.deepseek_api_key or not (settings.pexels_api_key or settings.pixabay_api_key):
        pytest.skip("Real DeepSeek and stock provider credentials required")
    if not (ffmpeg_available() and ffprobe_available() and has_subtitles_filter()):
        pytest.skip("FFmpeg + ffprobe with libass required")
    # This acceptance test specifically verifies the default landscape output,
    # even when the developer's .env selects vertical videos for normal use.
    child_env = {**os.environ, "VIDEO_FORMAT": "landscape"}
    result = subprocess.run([sys.executable, str(code_root / "main.py"), "how volcanoes form", "--duration", "20"],
        cwd=root, env=child_env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    if result.returncode:
        pytest.fail("Real CLI failed: " + redact(result.stderr), pytrace=False)
    output = Path(result.stdout.strip().splitlines()[-1]).resolve()
    assert output.parent == root / "output" and output.is_file()
    metadata = probe(output)
    video = next(s for s in metadata["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1920, 1080)
    assert video["codec_name"] == "h264"
    assert any(s.get("codec_name") == "aac" for s in metadata["streams"])
    workspaces = [Workspace(path) for path in (root / "assets/temp").iterdir() if path.is_dir()]
    matching = [ws for ws in workspaces if ws.script.is_file() and ws.output_path(root / "output") == output]
    assert len(matching) == 1
    assert abs(probe_duration(output) - probe_duration(matching[0].voiceover)) <= 0.5
