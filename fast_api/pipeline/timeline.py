"""Versioned render manifest validation and canonical input fingerprinting."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path, PurePosixPath
from typing import Any

from .workspace import atomic_write


VERSION = 1
_TOP_KEYS = {"version", "inputs", "canvas", "duration", "scenes", "audio", "captions"}
_CANVAS_KEYS = {"width", "height", "fps", "format"}
_SCENE_KEYS = {"index", "start", "duration", "layers", "hold", "effects"}
_LAYER_KEYS = {"kind", "file", "source", "in", "out", "speed", "fit"}
_EFFECT_KEYS = {"motion", "fade_in", "fade_out", "cutaway", "key_text"}
_CUTAWAY_KEYS = {"file", "start", "duration"}
_SOURCE_KEYS = {"scene_index", "role"}
_AUDIO_KEYS = {"voiceover", "clip_bed", "music"}
_CLIP_BED_KEYS = {"file", "volume"}
_MUSIC_KEYS = {"track", "volume", "ducking"}
_CAPTION_KEYS = {"file", "style", "burn"}


class TimelineError(ValueError):
    """Raised when a render manifest is malformed or references unsafe files."""


logger = logging.getLogger(__name__)


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def media_sha256(path: Path, cache_path: Path | None = None) -> str:
    """Hash media bytes, caching results by path, size and nanosecond mtime."""
    key = str(path.resolve())
    cache: dict[str, Any] = {}
    if cache_path and cache_path.is_file():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            cache = {}
    stat = path.stat()
    cached = cache.get(key)
    if isinstance(cached, dict) and cached.get("size") == stat.st_size and cached.get("mtime_ns") == stat.st_mtime_ns:
        digest = cached.get("sha256")
        if isinstance(digest, str) and len(digest) == 64:
            return digest
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    value = digest.hexdigest()
    if cache_path:
        cache[key] = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns, "sha256": value}
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache_path.with_suffix(cache_path.suffix + ".tmp")
        temporary.write_text(json.dumps(cache, sort_keys=True), encoding="utf-8")
        temporary.replace(cache_path)
    return value


def inputs_sha256(inputs: Any, media_paths: list[Path | str] = (), cache_path: Path | None = None) -> str:
    """Hash canonical render inputs and content hashes for referenced media."""
    files = []
    for item in sorted((Path(path) for path in media_paths), key=lambda path: str(path)):
        files.append({"path": str(item), "sha256": media_sha256(item, cache_path)})
    return canonical_sha256({"inputs": inputs, "media": files})


def build_or_reuse(
    manifest_path: Path | str,
    inputs: Any,
    builder,
    workspace: Path | str,
    bgm_dir: Path | str,
    media_paths: list[Path | str] = (),
    cache_path: Path | None = None,
) -> tuple[dict, bool]:
    """Reuse a valid matching manifest, otherwise build and atomically save it."""
    target = Path(manifest_path)
    root = Path(workspace)
    expected = inputs_sha256(inputs, media_paths, cache_path)
    if target.is_file():
        try:
            previous = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(previous, dict) and previous.get("inputs") == expected:
                validate(previous, root, bgm_dir)
                logger.info("Reusing timeline manifest %s", target)
                return previous, True
        except (OSError, UnicodeError, json.JSONDecodeError, TimelineError):
            pass
        logger.info("Timeline inputs changed or recorded media is missing; rebuilding manifest")
    manifest = builder()
    if not isinstance(manifest, dict):
        raise TimelineError("timeline builder must return an object")
    manifest = {**manifest, "version": VERSION, "inputs": expected}
    validate(manifest, root, bgm_dir)
    atomic_write(target, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest, False


def expected_sha256(workspace, settings) -> str | None:
    """Return the manifest hash when its builder inputs still match this workspace."""
    target = Path(workspace.timeline)
    if not target.is_file():
        return None
    try:
        manifest = json.loads(target.read_text(encoding="utf-8"))
        root = Path(workspace.root).resolve()
        music = manifest.get("audio", {}).get("music") if isinstance(manifest, dict) else None
        track = music.get("track") if isinstance(music, dict) else None
        candidates = [root.parents[2] / "assets" / "bgm", root.parent / "assets" / "bgm",
                      root.parents[1] / "bgm", root.parent / "bgm"]
        bgm_dir = next((path for path in candidates if path.is_dir()
                        and (track is None or (path / track).is_file())), candidates[0])
        validate(manifest, root, bgm_dir)
        from .render import _timeline_inputs_for_workspace
        inputs, media_paths = _timeline_inputs_for_workspace(workspace, settings, manifest)
        digest = inputs_sha256(inputs, media_paths, workspace.path("render/media_hashes.json"))
        if digest != manifest["inputs"]:
            return None
        return canonical_sha256(manifest)
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, IndexError):
        return None


def _keys(value: dict, expected: set[str], label: str) -> None:
    unknown = set(value) - expected
    missing = expected - set(value)
    if unknown:
        raise TimelineError(f"{label} has unknown keys: {', '.join(sorted(unknown))}")
    if missing:
        raise TimelineError(f"{label} is missing keys: {', '.join(sorted(missing))}")


def _number(value: Any, label: str, *, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TimelineError(f"{label} must be a number")
    result = float(value)
    if result != result or result in {float("inf"), float("-inf")} or (minimum is not None and result < minimum):
        raise TimelineError(f"{label} is out of range")
    return result


def _resolve_file(value: Any, workspace: Path, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise TimelineError(f"{label} must be a relative path")
    pure = PurePosixPath(value.replace("\\", "/"))
    if pure.is_absolute() or ".." in pure.parts or ":" in value:
        raise TimelineError(f"{label} must stay inside the run workspace")
    root = workspace.resolve()
    path = (root / Path(*pure.parts)).resolve()
    if path != root and root not in path.parents:
        raise TimelineError(f"{label} escapes the run workspace")
    if not path.is_file():
        raise TimelineError(f"{label} does not exist")
    return path


def validate(manifest: Any, workspace: Path | str, bgm_dir: Path | str) -> dict:
    """Validate the v1 timeline, including every path and scene's duration sum."""
    if not isinstance(manifest, dict):
        raise TimelineError("timeline must be an object")
    _keys(manifest, _TOP_KEYS, "timeline")
    if manifest["version"] != VERSION:
        raise TimelineError("unsupported timeline version")
    _number(manifest["duration"], "duration", minimum=0.001)
    canvas = manifest["canvas"]
    if not isinstance(canvas, dict):
        raise TimelineError("canvas must be an object")
    _keys(canvas, _CANVAS_KEYS, "canvas")
    for key in ("width", "height", "fps"):
        value = canvas[key]
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise TimelineError(f"canvas.{key} must be a positive integer")
    if canvas["format"] not in {"vertical", "landscape", "square", "portrait", "cinema"}:
        raise TimelineError("canvas.format is invalid")
    scenes = manifest["scenes"]
    if not isinstance(scenes, list) or not scenes:
        raise TimelineError("scenes must be a non-empty list")
    root, music_root = Path(workspace).resolve(), Path(bgm_dir).resolve()
    previous_end = 0.0
    for ordinal, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            raise TimelineError(f"scene {ordinal} must be an object")
        _keys(scene, _SCENE_KEYS, f"scene {ordinal}")
        if scene["index"] != ordinal:
            raise TimelineError("scene indexes must be consecutive starting at 1")
        start = _number(scene["start"], f"scene {ordinal} start", minimum=0)
        duration = _number(scene["duration"], f"scene {ordinal} duration", minimum=0.001)
        hold = _number(scene["hold"], f"scene {ordinal} hold", minimum=0)
        if abs(start - previous_end) > 0.001:
            raise TimelineError(f"scene {ordinal} does not follow the preceding scene")
        previous_end = start + duration
        layers = scene["layers"]
        if not isinstance(layers, list) or not layers:
            raise TimelineError(f"scene {ordinal} layers must be a non-empty list")
        total = hold
        for layer in layers:
            if not isinstance(layer, dict):
                raise TimelineError("layer must be an object")
            _keys(layer, _LAYER_KEYS, "layer")
            if layer["kind"] not in {"video", "photo", "card"}:
                raise TimelineError("layer.kind is invalid")
            if layer["kind"] != "card":
                _resolve_file(layer["file"], root, "layer.file")
            elif layer["file"] is not None:
                _resolve_file(layer["file"], root, "layer.file")
            source = layer["source"]
            if not isinstance(source, dict):
                raise TimelineError("layer.source must be an object")
            _keys(source, _SOURCE_KEYS, "layer.source")
            if source["scene_index"] != ordinal or source["role"] not in {"main", "fill"}:
                raise TimelineError("layer.source is invalid")
            clip_in = _number(layer["in"], "layer.in", minimum=0)
            clip_out = _number(layer["out"], "layer.out", minimum=0)
            speed = _number(layer["speed"], "layer.speed", minimum=0.001)
            _number(layer["fit"], "layer.fit") if isinstance(layer["fit"], (int, float)) else None
            if not isinstance(layer["fit"], str):
                raise TimelineError("layer.fit must be a string")
            if clip_out <= clip_in:
                raise TimelineError("layer.out must be greater than layer.in")
            total += (clip_out - clip_in) / speed
        if abs(total - duration) > 0.001:
            raise TimelineError(f"scene {ordinal} layer timing does not sum to its duration")
        effects = scene["effects"]
        if not isinstance(effects, dict):
            raise TimelineError("scene.effects must be an object")
        _keys(effects, _EFFECT_KEYS, "scene.effects")
        for key in ("fade_in", "fade_out"):
            _number(effects[key], f"scene.effects.{key}", minimum=0)
        if effects["cutaway"] is not None:
            cutaway = effects["cutaway"]
            if not isinstance(cutaway, dict):
                raise TimelineError("cutaway must be an object")
            _keys(cutaway, _CUTAWAY_KEYS, "cutaway")
            _resolve_file(cutaway["file"], root, "cutaway.file")
            _number(cutaway["start"], "cutaway.start", minimum=0)
            _number(cutaway["duration"], "cutaway.duration", minimum=0.001)
        if effects["key_text"] is not None:
            _resolve_file(effects["key_text"], root, "key_text")
    if abs(previous_end - float(manifest["duration"])) > 0.001:
        raise TimelineError("scene durations do not sum to timeline duration")
    audio = manifest["audio"]
    if not isinstance(audio, dict):
        raise TimelineError("audio must be an object")
    _keys(audio, _AUDIO_KEYS, "audio")
    if audio["voiceover"] is not None:
        _resolve_file(audio["voiceover"], root, "audio.voiceover")
    clip_bed = audio["clip_bed"]
    if clip_bed is not None:
        if not isinstance(clip_bed, dict):
            raise TimelineError("audio.clip_bed must be an object")
        _keys(clip_bed, _CLIP_BED_KEYS, "audio.clip_bed")
        _resolve_file(clip_bed["file"], root, "audio.clip_bed.file")
        _number(clip_bed["volume"], "audio.clip_bed.volume", minimum=0)
    music = audio["music"]
    if music is not None:
        if not isinstance(music, dict):
            raise TimelineError("audio.music must be an object")
        _keys(music, _MUSIC_KEYS, "audio.music")
        track = music["track"]
        if not isinstance(track, str) or Path(track).name != track or track in {".", ".."}:
            raise TimelineError("music.track must be a plain file name")
        candidate = (music_root / track).resolve()
        if candidate.parent != music_root or not candidate.is_file():
            raise TimelineError("music.track must exist in assets/bgm")
        _number(music["volume"], "music.volume", minimum=0)
        if not isinstance(music["ducking"], bool):
            raise TimelineError("music.ducking must be a boolean")
    captions = manifest["captions"]
    if captions is not None:
        if not isinstance(captions, dict):
            raise TimelineError("captions must be an object")
        _keys(captions, _CAPTION_KEYS, "captions")
        _resolve_file(captions["file"], root, "captions.file")
        if captions["style"] not in {"outline", "box", "highlight"} or not isinstance(captions["burn"], bool):
            raise TimelineError("captions style or burn value is invalid")
    if (not isinstance(manifest["inputs"], str) or len(manifest["inputs"]) != 64
            or any(character not in "0123456789abcdef" for character in manifest["inputs"])):
        raise TimelineError("inputs must be a sha256 hex digest")
    return manifest
