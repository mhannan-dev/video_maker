"""Per-run workspace paths, atomic writes, and step completion checks."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
from typing import Any, Iterator
import uuid


def slugify(text: str, max_length: int = 60) -> str:
    """Convert text into a filesystem-safe lowercase slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", str(text).strip().lower()).strip("-")
    if not cleaned:
        return "video"
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip("-")
    return cleaned or "video"


def read_json(path: Path | str) -> Any:
    """Read and parse a UTF-8 JSON file."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


@contextmanager
def atomic_output(path: Path | str) -> Iterator[Path]:
    """Yield a sibling temporary Path and atomically replace target on success."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.parent / f".{target.stem}.{uuid.uuid4().hex}.tmp{target.suffix}"
    try:
        yield temporary
        if not temporary.exists():
            raise IOError(f"Expected temporary output file was not written: {temporary}")
        os.replace(temporary, target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def atomic_write(path: Path | str, data: str | bytes, encoding: str = "utf-8") -> Path:
    """Atomically write string or bytes data to path."""
    target = Path(path)
    payload = data.encode(encoding) if isinstance(data, str) else data
    with atomic_output(target) as temporary:
        with temporary.open("wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    return target


def write_json(path: Path | str, payload: Any) -> Path:
    """Serialize JSON and write it atomically."""
    return atomic_write(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


class Workspace:
    """Deterministic file contract for a single video generation run."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    @classmethod
    def create(
        cls,
        base_dir: Path | str,
        topic: str,
        now: datetime | None = None,
    ) -> "Workspace":
        """Create a timestamped run directory and standard subdirectories."""
        stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
        slug = slugify(topic)
        base = Path(base_dir)
        root = base / f"{stamp}_{slug}"
        suffix = 1
        while root.exists():
            suffix += 1
            root = base / f"{stamp}_{slug}_{suffix}"
        ws = cls(root)
        ws.ensure_dirs()
        return ws

    def ensure_dirs(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "clips").mkdir(exist_ok=True)
        (self.root / "audio").mkdir(exist_ok=True)
        (self.root / "render").mkdir(exist_ok=True)

    def path(self, relative: str | Path) -> Path:
        return self.root / relative

    @property
    def script(self) -> Path:
        return self.root / "script.json"

    @property
    def sources(self) -> Path:
        return self.root / "sources.json"

    @property
    def durations(self) -> Path:
        return self.root / "durations.json"

    @property
    def timing_mode_path(self) -> Path:
        return self.root / "timing_mode"

    @property
    def render_fingerprint_path(self) -> Path:
        return self.root / "render_fingerprint.json"

    @property
    def voiceover(self) -> Path:
        return self.root / "audio/voiceover.wav"

    @property
    def subtitles(self) -> Path:
        return self.root / "subtitles.srt"

    def clip(self, index: int) -> Path:
        return self.root / f"clips/scene_{index:02d}.mp4"

    def audio(self, index: int) -> Path:
        return self.root / f"audio/scene_{index:02d}.mp3"

    def set_timing_mode(self, mode: str) -> None:
        if mode not in {"measured", "generated"}:
            raise ValueError(f"Unknown timing mode: {mode}")
        atomic_write(self.timing_mode_path, mode + "\n")

    def set_render_fingerprint(self, fingerprint: dict[str, Any]) -> None:
        write_json(self.render_fingerprint_path, fingerprint)

    def has_measured_timing(self) -> bool:
        if not self.timing_mode_path.exists():
            return True
        try:
            return self.timing_mode_path.read_text(encoding="utf-8").strip() == "measured"
        except (OSError, UnicodeError):
            return False

    def render_matches(self, output_dir: Path | str, expected: dict[str, Any]) -> bool:
        if not self.output_path(output_dir).is_file():
            return False
        if not self.render_fingerprint_path.exists():
            return expected.get("voiceover_enabled") is True
        try:
            return read_json(self.render_fingerprint_path) == expected
        except (OSError, json.JSONDecodeError, UnicodeError):
            return False

    def _run_prefix(self) -> str:
        name = self.root.name
        match = re.match(r"^(\d{8}-\d{6})(?:_.*)?$", name)
        stamp = match.group(1) if match else datetime.now().strftime("%Y%m%d-%H%M%S")
        suffix_match = re.search(r"_(\d+)$", name)
        if suffix_match:
            return f"{stamp}_{suffix_match.group(1)}"
        return stamp

    def output_path(self, output_dir: Path | str) -> Path:
        """Return deterministic MP4 output path in output_dir from run timestamp and title slug."""
        title_text = self.root.name.split("_", 1)[-1]
        if self.script.is_file():
            try:
                data = read_json(self.script)
                if isinstance(data, dict) and isinstance(data.get("title"), str) and data["title"].strip():
                    title_text = data["title"]
            except (OSError, json.JSONDecodeError):
                pass
        prefix = self._run_prefix()
        if "_" in prefix:
            stamp, collision = prefix.split("_", 1)
            filename = f"{stamp}_{slugify(title_text)}_{collision}.mp4"
        else:
            filename = f"{prefix}_{slugify(title_text)}.mp4"
        return Path(output_dir) / filename

    def _read_valid_script(self) -> dict[str, Any] | None:
        if not self.script.is_file():
            return None
        try:
            data = read_json(self.script)
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        scenes = data.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            return None
        return data

    def done(
        self,
        step: str,
        output_dir: Path | str | None = None,
        render_options: dict[str, Any] | None = None,
    ) -> bool:
        """Return True when all declared outputs for step exist and are valid."""
        if step not in {"script", "broll", "voiceover", "subtitles", "render"}:
            raise ValueError(f"Unknown pipeline step: {step}")
        if self.path("pruned.json").is_file():
            if output_dir is None:
                if step == "voiceover" and not self.has_measured_timing():
                    return False
                return step != "render"
            if step == "render" and render_options is not None:
                return self.render_matches(output_dir, render_options)
            if step == "voiceover" and not self.has_measured_timing():
                return False
            return self.output_path(output_dir).is_file()

        if step == "script":
            return self._read_valid_script() is not None

        if step == "broll":
            script = self._read_valid_script()
            if script is None or not self.sources.is_file():
                return False
            try:
                sources = read_json(self.sources)
            except (OSError, json.JSONDecodeError):
                return False
            count = len(script["scenes"])
            if not isinstance(sources, list) or len(sources) != count:
                return False
            return all(self.clip(i).is_file() for i in range(1, count + 1))

        if step == "voiceover":
            script = self._read_valid_script()
            if script is None or not self.durations.is_file() or not self.voiceover.is_file():
                return False
            if not self.has_measured_timing():
                return False
            try:
                durations = read_json(self.durations)
            except (OSError, json.JSONDecodeError):
                return False
            count = len(script["scenes"])
            if not isinstance(durations, list) or len(durations) != count:
                return False
            return all(self.audio(i).is_file() for i in range(1, count + 1))

        if step == "subtitles":
            return self.subtitles.is_file()

        if step == "render":
            if output_dir is None:
                return False
            if render_options is not None:
                return self.render_matches(output_dir, render_options)
            return self.output_path(output_dir).is_file()

        raise ValueError(f"Unknown pipeline step: {step}")
