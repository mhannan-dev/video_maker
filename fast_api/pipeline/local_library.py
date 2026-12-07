"""Read-only index and text matching for the project's downloaded footage library."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path, PureWindowsPath
from urllib.parse import urlparse

from .paths import PROJECT_ROOT
from .workspace import atomic_write, read_json

logger = logging.getLogger(__name__)
_SCAN_CACHE: dict[tuple, list] = {}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".ogv", ".ogg", ".avi", ".mpeg", ".mpg"}
NOISE_WORDS = {"pexels", "mixkit", "video", "stock", "hd", "full", "1080p", "720p", "4k",
               "a", "an", "the", "and", "or", "with", "in", "at", "of", "on", "from", "to", "near"}


def library_dir(settings) -> Path | None:
    configured = str(settings.local_footage_dir or "").strip()
    if not configured:
        return None
    path = Path(configured).expanduser()
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def _load_dimensions_cache() -> dict:
    path = PROJECT_ROOT / "assets" / "temp" / "local-footage-index.json"
    try:
        value = read_json(path)
        return value.get("dimensions", {}) if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _save_dimensions_cache(cache: dict) -> None:
    path = PROJECT_ROOT / "assets" / "temp" / "local-footage-index.json"
    atomic_write(path, json.dumps({"version": 1, "dimensions": cache}, indent=2))


def _probe_dimensions(path: Path, cache: dict) -> tuple[int, int]:
    stat = path.stat()
    key = f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}"
    cached = cache.get(key)
    if isinstance(cached, dict):
        try:
            width, height = int(cached["width"]), int(cached["height"])
            if width > 0 and height > 0:
                return width, height
        except (KeyError, TypeError, ValueError):
            pass
    from .media import probe
    result = probe(path)
    streams = result.get("streams", []) if isinstance(result, dict) else []
    for stream in streams if isinstance(streams, list) else []:
        if not isinstance(stream, dict) or stream.get("codec_type") != "video":
            continue
        try:
            width, height = int(stream.get("width", 0)), int(stream.get("height", 0))
        except (TypeError, ValueError):
            continue
        if width > 0 and height > 0:
            cache[key] = {"width": width, "height": height}
            return width, height
    return 0, 0


def _license_fields(name, url):
    label = re.sub(r"\s+", " ", str(name or "").strip())
    normalized = label.casefold()
    if normalized == "pexels license":
        supplied = urlparse(str(url or ""))
        license_url = (str(url) if supplied.scheme == "https" and supplied.hostname
                       and supplied.hostname.endswith("pexels.com") else "https://www.pexels.com/license/")
        return "pexels-license", "Pexels License", license_url, "requested"
    if normalized == "coverr license":
        supplied = urlparse(str(url or ""))
        license_url = (str(url) if supplied.scheme == "https" and supplied.hostname
                       and supplied.hostname.endswith("coverr.co") else "https://coverr.co/license")
        return "coverr-license", "Coverr License", license_url, "required"
    if normalized in {"mixkit stock video free license", "mixkit free license"}:
        supplied = urlparse(str(url or ""))
        license_url = (str(url) if supplied.scheme == "https" and supplied.hostname
                       and supplied.hostname.endswith("mixkit.co") else "https://mixkit.co/license/")
        return ("mixkit-free-license", "Mixkit Stock Video Free License",
                license_url, "requested")
    # Reuse the open-provider allowlist for explicit Public Domain and Creative Commons terms.
    from .broll import _open_license_fields
    return _open_license_fields(label, url) or (
        "unknown", label or "Unknown licence", str(url or ""), "check")


def _source_fields(record: dict) -> tuple[str, str, str, str]:
    source_url = str(record.get("source_url") or record.get("url") or record.get("page_url") or "")
    parsed = urlparse(source_url)
    provider = str(record.get("provider") or "").strip().casefold()
    if not provider:
        host = (parsed.hostname or "").casefold()
        provider = "pexels" if host.endswith("pexels.com") else "mixkit" if host.endswith("mixkit.co") else "local"
    identifier = str(record.get("id") or record.get("video_id") or "").strip()
    if not identifier:
        tail_ids = re.findall(r"\d+", parsed.path)
        identifier = tail_ids[-1] if tail_ids else ""
    author = str(record.get("author") or record.get("photographer") or "").strip()
    return provider, identifier, source_url, author


def _record_completeness(record: dict) -> int:
    return sum(bool(record.get(key)) for key in
               ("title", "category", "group", "query", "provider", "id", "source_url", "author", "license_url"))


def _metadata_records(path: Path):
    data = read_json(path)
    if isinstance(data, list):
        return [(row, {}) for row in data if isinstance(row, dict)]
    if isinstance(data, dict) and isinstance(data.get("videos"), list):
        inherited = {"license": data.get("license"), "license_url": data.get("license_url")}
        return [(row, inherited) for row in data["videos"] if isinstance(row, dict)]
    raise ValueError("Unsupported local footage metadata shape")


def _safe_file(folder: Path, raw_name: object) -> Path | None:
    if not isinstance(raw_name, str) or not raw_name.strip():
        return None
    name = raw_name.strip()
    if Path(name).is_absolute() or PureWindowsPath(name).is_absolute() or "/" in name or "\\" in name:
        return None
    candidate = folder / name
    if candidate.is_symlink():
        return None
    try:
        if candidate.resolve().parent != folder.resolve() or not candidate.is_file():
            return None
    except OSError:
        return None
    return candidate


def _tree_files(folder: Path):
    excluded = {"temp", "uploads", "bgm", "fonts"}
    for current, dirs, files in os.walk(folder, followlinks=False):
        base = Path(current)
        dirs[:] = sorted((name for name in dirs if name.casefold() not in excluded
                          and not name.startswith(".") and not (base / name).is_symlink()),
                         key=str.casefold)
        for name in sorted(files, key=str.casefold):
            path = base / name
            if path.is_symlink():
                continue
            yield path


def _tree_signature(folder: Path):
    result = []
    for path in _tree_files(folder):
        try:
            stat = path.stat()
            result.append((path.relative_to(folder).as_posix(), stat.st_size, stat.st_mtime_ns))
        except OSError:
            continue
    return tuple(result)


def load_library(settings):
    """Load eligible video entries; never modify files in the library folder."""
    from .broll import Visual

    folder = library_dir(settings)
    if folder is None:
        return []
    if not folder.is_dir():
        logger.warning("Local footage library folder is missing; online sourcing will continue")
        return []
    signature = _tree_signature(folder)
    cache_key = (str(folder), settings.stock_min_short_side, signature)
    if cache_key in _SCAN_CACHE:
        return list(_SCAN_CACHE[cache_key])

    records_by_file: dict[str, dict] = {}
    for metadata_path in (folder / item[0] for item in signature
                          if item[0].casefold().endswith(".json")):
        try:
            for row, inherited in _metadata_records(metadata_path):
                record = {**inherited, **row}
                filename = record.get("filename") or record.get("file")
                safe = _safe_file(metadata_path.parent, filename)
                if safe is None:
                    continue
                relative = safe.relative_to(folder).as_posix()
                previous = records_by_file.get(relative)
                if previous is None or _record_completeness(record) > _record_completeness(previous):
                    records_by_file[relative] = record
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError, TypeError):
            logger.warning("Skipping unreadable local footage metadata file %s", metadata_path.name)

    dimensions_cache = _load_dimensions_cache()
    cache_changed = False
    visuals, unknown_count, files_without_records = [], 0, []
    paths = {path.relative_to(folder).as_posix(): path for path in _tree_files(folder)}
    for relative, path in sorted(paths.items(), key=lambda item: item[0].casefold()):
        if path.suffix.casefold() not in VIDEO_EXTENSIONS or not path.is_file():
            continue
        record = records_by_file.get(relative)
        if record is None:
            files_without_records.append(relative)
            record = {}
        if record.get("status") not in (None, "", "downloaded"):
            continue
        try:
            width, height = int(record.get("width", 0) or 0), int(record.get("height", 0) or 0)
        except (TypeError, ValueError):
            width = height = 0
        if width <= 0 or height <= 0:
            stat = path.stat()
            dimension_key = f"{relative}|{stat.st_size}|{stat.st_mtime_ns}"
            if dimension_key in dimensions_cache:
                cached = dimensions_cache[dimension_key]
                width, height = int(cached.get("width", 0)), int(cached.get("height", 0))
            else:
                try:
                    width, height = _probe_dimensions(path, dimensions_cache)
                except Exception as error:
                    logger.warning("Skipping unreadable local video %s", relative)
                    logger.debug("Local video probe failed: %s", error)
                    width = height = 0
                dimensions_cache[dimension_key] = {"width": width, "height": height}
                cache_changed = True
        if min(width, height) < settings.stock_min_short_side:
            continue
        license_name = record.get("license") or record.get("license_name")
        license_url = record.get("license_url")
        license_id, canonical_name, canonical_url, attribution = _license_fields(license_name, license_url)
        if license_id == "unknown":
            unknown_count += 1
        provider, identifier, page_url, author = _source_fields(record)
        if not record:
            provider, identifier, page_url, author = "local", Path(relative).stem, "", ""
        title = str(record.get("title") or Path(relative).stem).strip()
        category = str(record.get("category") or record.get("group") or "").strip()
        query = str(record.get("query") or "").strip()
        description = " ".join(part for part in (title, category, query) if part)[:2000]
        visuals.append(Visual(provider, identifier or Path(relative).stem, page_url, author,
            query or category or title, str(path.resolve()), width, height, description,
            kind="video", license_name=canonical_name, license_id=license_id,
            license_url=canonical_url, attribution=attribution, library_file=relative))

    if cache_changed:
        _save_dimensions_cache(dimensions_cache)
    if unknown_count:
        logger.warning("%s local footage file(s) have unknown licences; check before publishing", unknown_count)
    if files_without_records:
        logger.info("Using %s local footage file(s) without metadata, marked with unknown licence", len(files_without_records))
    _SCAN_CACHE.clear()
    _SCAN_CACHE[cache_key] = visuals
    return list(visuals)


def _tokens(text: str) -> set[str]:
    values = set()
    for word in re.findall(r"[^\W_]+", str(text).casefold(), flags=re.UNICODE):
        if len(word) < 2 or word in NOISE_WORDS or word.isdigit():
            continue
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
        elif word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            word = word[:-1]
        values.add(word)
    return values


def query_match(query: str, text: str) -> float:
    """Share (0..1) of the query's words that appear in text, using the library tokenizer."""
    query_tokens = _tokens(query)
    if not query_tokens:
        return 0.0
    return len(query_tokens & _tokens(text)) / len(query_tokens)


def visual_text(visual) -> str:
    """Searchable text of a candidate: description, page name and library file name.

    The candidate's own keyword is left out because providers echo the query there."""
    from .broll import page_description
    library_file = getattr(visual, "library_file", "") or ""
    return " ".join(part for part in (
        str(getattr(visual, "description", "") or ""),
        page_description(getattr(visual, "page_url", "") or ""),
        Path(library_file).stem if library_file else "") if part)


def search_local(query, key, settings):
    query_tokens = _tokens(query)
    if not query_tokens:
        return []
    minimum = settings.local_footage_min_match
    ranked = []
    for visual in load_library(settings):
        description = f"{visual.description} {Path(visual.library_file).stem}"
        score = query_match(query, description)
        if score >= minimum:
            known_license = visual.license_id != "unknown"
            ranked.append((score, known_license, visual.library_file.casefold(), visual))
    return [item[3] for item in sorted(ranked,
        key=lambda item: (-item[0], not item[1], item[2]))[:10]]


def library_fingerprint(settings) -> dict:
    """Identify eligible library file contents and matching settings for resume."""
    from hashlib import sha256

    folder = library_dir(settings)
    entries = []
    if folder is not None and folder.is_dir():
        for visual in load_library(settings):
            path = folder / visual.library_file
            try:
                stat = path.stat()
                entries.append((visual.library_file, stat.st_size, stat.st_mtime_ns))
            except OSError:
                continue
    digest = sha256(json.dumps(sorted(entries), separators=(",", ":")).encode("utf-8")).hexdigest()
    return {"enabled": folder is not None, "dir": str(folder) if folder else "",
            "min_match": settings.local_footage_min_match, "entries_sha256": digest}
