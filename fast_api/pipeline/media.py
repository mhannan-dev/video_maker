"""FFmpeg and FFprobe subprocess helpers."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any


def ffmpeg_available() -> bool:
    """Return True if ffmpeg is available on PATH."""
    return shutil.which("ffmpeg") is not None


def ffprobe_available() -> bool:
    """Return True if ffprobe is available on PATH."""
    return shutil.which("ffprobe") is not None


def _stderr_tail(stderr: str | None, max_lines: int = 20) -> str:
    if not stderr:
        return ""
    lines = [line for line in stderr.strip().splitlines() if line.strip()]
    return "\n".join(lines[-max_lines:])


def has_subtitles_filter() -> bool:
    """Return True if FFmpeg supports the libass subtitles filter."""
    if not ffmpeg_available():
        return False
    try:
        proc = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError:
        return False
    if proc.returncode != 0:
        return False
    return bool(re.search(r"\bsubtitles\b", proc.stdout))


def run_ffmpeg(args: list[str], cwd: Path | str | None = None) -> subprocess.CompletedProcess[str]:
    """Execute FFmpeg with argument list (no shell), raising RuntimeError on failure."""
    cmd = list(args) if args and args[0] == "ffmpeg" else ["ffmpeg", "-y", *args]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("FFmpeg must be installed and available on PATH") from exc
    except OSError as exc:
        raise RuntimeError(f"Failed to run FFmpeg: {exc}") from exc

    if proc.returncode != 0:
        tail = _stderr_tail(proc.stderr)
        detail = f":\n{tail}" if tail else ""
        raise RuntimeError(f"FFmpeg exited with code {proc.returncode}{detail}")
    return proc


def probe(path: Path | str) -> dict[str, Any]:
    """Return parsed ffprobe JSON metadata (format and streams) for a media file."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("ffprobe must be installed and available on PATH") from exc
    except OSError as exc:
        raise RuntimeError(f"Failed to run ffprobe: {exc}") from exc

    if proc.returncode != 0:
        tail = _stderr_tail(proc.stderr)
        raise RuntimeError(f"ffprobe failed for {path}: {tail or 'unknown error'}")

    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON from ffprobe for {path}") from exc


def probe_duration(path: Path | str) -> float:
    """Return media duration in seconds via ffprobe."""
    metadata = probe(path)
    raw = metadata.get("format", {}).get("duration")
    if raw is None:
        raise RuntimeError(f"ffprobe did not report duration for {path}")
    try:
        duration = float(raw)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Invalid duration from ffprobe for {path}: {raw!r}") from exc
    if duration <= 0:
        raise RuntimeError(f"Non-positive duration ({duration}) reported for {path}")
    return duration


def probe_size(path: Path | str) -> tuple[int, int]:
    """Return (width, height) of the first video stream via ffprobe."""
    metadata = probe(path)
    for stream in metadata.get("streams", []):
        if stream.get("codec_type") == "video":
            width = stream.get("width")
            height = stream.get("height")
            if isinstance(width, int) and isinstance(height, int):
                return width, height
    raise RuntimeError(f"No video stream dimensions found for {path}")
