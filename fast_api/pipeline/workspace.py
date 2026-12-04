"""Per-run workspace paths, atomic writes, and step completion checks."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
from typing import Any, Iterator
import unicodedata
import uuid


_BENGALI_CONSONANTS = {
    "ক": "k", "খ": "kh", "গ": "g", "ঘ": "gh", "ঙ": "ng", "চ": "ch", "ছ": "chh",
    "জ": "j", "ঝ": "jh", "ঞ": "ny", "ট": "t", "ঠ": "th", "ড": "d", "ঢ": "dh",
    "ণ": "n", "ত": "t", "থ": "th", "দ": "d", "ধ": "dh", "ন": "n", "প": "p",
    "ফ": "ph", "ব": "b", "ভ": "bh", "ম": "m", "য": "j", "র": "r", "ল": "l",
    "শ": "sh", "ষ": "sh", "স": "s", "হ": "h", "ড়": "r", "ঢ়": "rh", "য়": "y",
}
_BENGALI_VOWELS = {
    "অ": "o", "আ": "a", "ই": "i", "ঈ": "i", "উ": "u", "ঊ": "u", "ঋ": "ri",
    "এ": "e", "ঐ": "oi", "ও": "o", "ঔ": "ou",
}
_BENGALI_SIGNS = {
    "া": "a", "ি": "i", "ী": "i", "ু": "u", "ূ": "u", "ৃ": "ri", "ে": "e",
    "ৈ": "oi", "ো": "o", "ৌ": "ou",
}
_BENGALI_OTHER = {"ং": "ng", "ঃ": "h", "ঁ": "n", "ৎ": "t"}


def _transliterate_bengali(text: str) -> str:
    output = []
    for character in unicodedata.normalize("NFC", text):
        if character in _BENGALI_CONSONANTS:
            output.append(_BENGALI_CONSONANTS[character] + "a")
        elif character in _BENGALI_VOWELS:
            output.append(_BENGALI_VOWELS[character])
        elif character in _BENGALI_SIGNS:
            if output and output[-1].endswith("a"):
                output[-1] = output[-1][:-1]
            output.append(_BENGALI_SIGNS[character])
        elif character == "্":
            if output and output[-1].endswith("a"):
                output[-1] = output[-1][:-1]
        else:
            output.append(_BENGALI_OTHER.get(character, character))
    return "".join(output)


def slugify(text: str, max_length: int = 60) -> str:
    """Convert text into a filesystem-safe lowercase slug."""
    transliterated = _transliterate_bengali(str(text)).translate(
        str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
    )
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", transliterated.strip().lower()).strip("-")
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip("-")
    return cleaned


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
        slug = slugify(topic) or f"run-{uuid.uuid4().hex[:8]}"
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

    @property
    def words(self) -> Path:
        return self.root / "words.json"

    @property
    def voice_check(self) -> Path:
        return self.root / "voice_check.json"

    def clip(self, index: int) -> Path:
        return self.root / f"clips/scene_{index:02d}.mp4"

    def photo(self, index: int) -> Path:
        return self.root / f"clips/scene_{index:02d}.jpg"

    def visual(self, index: int):
        """Resolve a scene's stored visual kind and local path; old records are videos."""
        try:
            records = read_json(self.sources)
            record = next(item for item in records if item.get("scene_index") == index)
        except (OSError, ValueError, TypeError, StopIteration, AttributeError):
            raise ValueError(f"No valid source record for scene {index}") from None
        kind = record.get("kind", "video")
        relative = record.get("file")
        if kind == "card":
            return kind, None
        if kind not in {"video", "photo"}:
            raise ValueError(f"Invalid visual record for scene {index}")
        if relative is None:
            path = self.photo(index) if kind == "photo" else self.clip(index)
        elif isinstance(relative, str):
            path = self.path(relative)
        else:
            raise ValueError(f"Invalid visual path for scene {index}")
        clips_dir = (self.root / "clips").resolve()
        path = path.resolve()
        expected_suffix = ".jpg" if kind == "photo" else ".mp4"
        if path.parent != clips_dir or path.suffix.lower() != expected_suffix:
            raise ValueError(f"Invalid visual path for scene {index}")
        return kind, path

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
        if expected.get("subtitles_enabled") and not self.output_srt(output_dir).is_file():
            return False
        if not self.render_fingerprint_path.exists():
            return expected.get("voiceover_enabled") is True and expected.get("effects_mode", "off") == "off"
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
        """Return a job-unique MP4 output path with a readable title suffix."""
        title_text = self.root.name.split("_", 1)[-1]
        if self.script.is_file():
            try:
                data = read_json(self.script)
                if isinstance(data, dict) and isinstance(data.get("title"), str) and data["title"].strip():
                    title_text = data["title"]
            except (OSError, json.JSONDecodeError):
                pass
        # The full job identifier distinguishes different topics created in the
        # same second, even when their generated titles (or title slugs) match.
        title_slug = slugify(title_text) or self.root.name.split("_", 1)[-1]
        path = Path(output_dir) / f"{self.root.name}_{title_slug}.mp4"
        if not path.is_file():
            # Runs rendered before job-unique names keep finding their video.
            prefix = self._run_prefix()
            stamp, _, collision = prefix.partition("_")
            legacy = f"{stamp}_{title_slug}" + (f"_{collision}" if collision else "") + ".mp4"
            if (Path(output_dir) / legacy).is_file():
                return Path(output_dir) / legacy
        return path

    def output_srt(self, output_dir: Path | str) -> Path:
        """Return the caption deliverable beside the job's MP4."""
        return self.output_path(output_dir).with_suffix(".srt")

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
            if output_dir is not None and render_options is not None:
                return self.render_matches(output_dir, render_options)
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
            if render_options and render_options.get("stock_search"):
                search = render_options["stock_search"]
                expected = {"script":script, "format":render_options["video_format"],
                            "resolution":render_options["output_resolution"], "search":search}
                # Mirror stock_search.broll_inputs so a stored record can actually match.
                fallbacks = render_options.get("visual_fallbacks")
                if isinstance(fallbacks, dict):
                    expected["providers"] = fallbacks.get("providers")
                    expected["visual_fallbacks"] = {key: fallbacks.get(key)
                                                    for key in ("photos", "cards", "keyword")}
                    expected["ai_generation"] = render_options.get("ai_generation")
                effects = render_options.get("effects_mode", "off")
                if effects == "subtle":
                    expected["effects"] = "subtle"
                stored = self.path("broll_inputs.json")
                if stored.exists() or search["mode"] == "intelligent" or effects == "subtle":
                    if not self.inputs_match("broll_inputs.json",expected):
                        return False
            if not isinstance(sources, list) or len(sources) != count:
                return False
            if render_options and render_options.get("effects_mode") == "subtle":
                from .effects import cutaway_path, public_cutaway
                for item in sources:
                    if isinstance(item, dict) and "cutaway" in item:
                        index = item.get("scene_index")
                        if (not isinstance(index, int) or not 1 <= index <= count
                                or not public_cutaway(item["cutaway"])
                                or not cutaway_path(self, index).is_file()):
                            return False
            # A recorded fill clip must still exist; records made before fill clips have none.
            for item in sources:
                if isinstance(item, dict) and item.get("fill"):
                    index = item.get("scene_index")
                    if (not isinstance(index, int) or not 1 <= index <= count
                            or not self.path(f"clips/fill_{index:02d}.mp4").is_file()):
                        return False
            try:
                return all(kind == "card" or (path is not None and path.is_file())
                           for kind, path in (self.visual(i) for i in range(1, count + 1)))
            except ValueError:
                return False

        if step == "voiceover":
            script = self._read_valid_script()
            if script is None or not self.durations.is_file() or not self.voiceover.is_file():
                return False
            if not self.has_measured_timing():
                return False
            if render_options and render_options.get("narration") is not None:
                from .fingerprints import speech_inputs
                if not self.inputs_match("speech_inputs.json", speech_inputs(self, render_options["narration"])):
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
            if render_options and render_options.get("captions") is not None:
                from .fingerprints import caption_inputs
                if not self.inputs_match("caption_inputs.json", caption_inputs(self, render_options["captions"])):
                    return False
            return self.subtitles.is_file()

        if step == "render":
            if output_dir is None:
                return False
            if render_options is not None:
                return self.render_matches(output_dir, render_options)
            return self.output_path(output_dir).is_file()

        raise ValueError(f"Unknown pipeline step: {step}")

    def inputs_match(self, filename, expected):
        try:
            return read_json(self.path(filename)) == expected
        except (OSError, ValueError, UnicodeError):
            return False
