"""Coverr stock video and music search, downloads and command-line tool."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import argparse
import json
import logging
import re
import sys
import threading
import time
from urllib.parse import urlparse

import requests

from .config import Settings
from .paths import PROJECT_ROOT
from .workspace import atomic_write, read_json

API_BASE = "https://api.coverr.co"
SITE_URL = "https://coverr.co"
LICENSE_URL = "https://coverr.co/license"
LICENSE_NAME = "Coverr License"
HOURLY_BUDGET = 45
MAX_BYTES = 500 * 1024 * 1024
MAX_AUDIO_BYTES = 200 * 1024 * 1024
TIMEOUT = (10, 60)

logger = logging.getLogger(__name__)


class CoverrError(Exception):
    """A Coverr failure whose text never contains a key or signed URL."""


@dataclass
class CoverrVideo:
    id: str
    title: str
    description: str
    tags: str
    width: int
    height: int
    duration: float
    is_vertical: bool
    creator: str
    download_url: str


@dataclass
class CoverrTrack:
    id: str
    title: str
    genres: str
    moods: str
    duration: float
    creator: str
    download_url: str
    filename: str


class _Budget:
    """Thread-safe rolling-hour request budget shared by every client in the process."""

    def __init__(self, clock=time.monotonic, limit=HOURLY_BUDGET, window=3600):
        self._clock = clock
        self._limit = limit
        self._window = window
        self._lock = threading.Lock()
        self._start = clock()
        self._count = 0
        self._blocked_until = 0.0

    def _roll(self, now):
        if now - self._start >= self._window:
            self._start = now
            self._count = 0
            if self._blocked_until < now:
                self._blocked_until = 0.0

    def acquire(self):
        with self._lock:
            now = self._clock()
            self._roll(now)
            if now < self._blocked_until or self._count >= self._limit:
                return False
            self._count += 1
            return True

    def block(self, seconds):
        with self._lock:
            now = self._clock()
            self._blocked_until = max(self._blocked_until, now + max(0.0, float(seconds)))

    def reset(self):
        with self._lock:
            self._start = self._clock()
            self._count = 0
            self._blocked_until = 0.0


_BUDGET = _Budget()


def _retry_after(response, default=3600.0):
    try:
        value = response.headers.get("Retry-After")
    except (AttributeError, TypeError):
        value = None
    if value is None:
        return default
    try:
        return max(0.0, float(str(value).strip()))
    except (TypeError, ValueError):
        pass
    try:
        moment = parsedate_to_datetime(str(value))
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return max(0.0, (moment - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return default


def _safe_error(what, response=None, error=None):
    if response is not None:
        return CoverrError(f"Coverr {what} failed: HTTP {response.status_code}")
    name = type(error).__name__ if error is not None else "Error"
    return CoverrError(f"Coverr {what} failed: {name}")


def _creator(value):
    if isinstance(value, dict):
        value = value.get("name") or value.get("title")
    return str(value or "").strip()[:500]


def _text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return " ".join(str(item) for item in value if isinstance(item, (str, int, float)))
    return ""


def _positive_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


class CoverrClient:
    def __init__(self, key, session=None):
        self.key = str(key or "").strip()
        self.session = session or requests.Session()

    def _get(self, path, params):
        if not self.key:
            raise CoverrError("COVERR_API_KEY is required")
        if not _BUDGET.acquire():
            raise CoverrError("Coverr request budget is exhausted")
        response = None
        try:
            response = self.session.get(f"{API_BASE}{path}", params=params,
                                        headers={"x-api-key": self.key},
                                        timeout=TIMEOUT)
            if response.status_code == 429:
                _BUDGET.block(_retry_after(response))
                raise _safe_error("request", response)
            response.raise_for_status()
            payload = response.json()
        except CoverrError:
            raise
        except (requests.RequestException, ValueError, TypeError) as error:
            raise _safe_error("request", response, error) from None
        if not isinstance(payload, dict):
            raise CoverrError("Coverr request failed: malformed response")
        return payload

    def search_videos(self, query, orientation="any", limit=10, min_short_side=0):
        filters = ["is_premium:false", "-is_ai_generated:true"]
        if orientation == "portrait":
            filters.append("is_vertical:true")
        params = {"query": query, "page_size": min(max(1, int(limit)), 10),
                  "urls": "true", "filter": ",".join(filters)}
        try:
            payload = self._get("/videos", params)
        except CoverrError as error:
            logger.warning("Coverr video search unavailable: %s", error)
            return []
        hits = payload.get("hits")
        if not isinstance(hits, list):
            return []
        videos = []
        for hit in hits:
            video = self._video(hit, orientation, min_short_side)
            if video is not None:
                videos.append(video)
        return videos

    def _video(self, hit, orientation, min_short_side):
        if not isinstance(hit, dict):
            return None
        if (hit.get("is_premium") or hit.get("isPremium") or hit.get("is_ai_generated")
                or hit.get("isAiGenerated") or hit.get("sponsored") or hit.get("is_sponsored")
                or hit.get("partner")):
            return None
        identifier = str(hit.get("id") or "").strip()
        urls = hit.get("urls")
        download = urls.get("mp4_download") if isinstance(urls, dict) else None
        if not identifier or not isinstance(download, str) or not download.strip():
            return None
        download = download.strip()
        if not download.startswith(("https://", "http://")):
            return None
        is_vertical = bool(hit.get("is_vertical") or hit.get("isVertical"))
        if orientation == "portrait" and not is_vertical:
            return None
        if orientation == "landscape" and is_vertical:
            return None
        width = _positive_int(hit.get("max_width") or hit.get("width"))
        height = _positive_int(hit.get("max_height") or hit.get("height"))
        if min_short_side and min(width, height) < int(min_short_side):
            return None
        try:
            duration = float(hit.get("duration") or 0)
        except (TypeError, ValueError):
            duration = 0.0
        return CoverrVideo(identifier, _text(hit.get("title")), _text(hit.get("description")),
                           _text(hit.get("tags") or hit.get("search_keywords")), width, height,
                           duration, is_vertical,
                           _creator(hit.get("creator") or hit.get("createdBy") or hit.get("user")),
                           download)

    def search_audios(self, query, genre=None, limit=10):
        filters = ["is_premium:false"]
        if genre:
            filters.append(f"genres:{genre}")
        params = {"query": query, "page_size": min(max(1, int(limit)), 10),
                  "filter": ",".join(filters)}
        try:
            payload = self._get("/audios", params)
        except CoverrError as error:
            logger.warning("Coverr audio search unavailable: %s", error)
            return []
        hits = payload.get("hits")
        if not isinstance(hits, list):
            return []
        tracks = []
        for hit in hits:
            track = self._track(hit)
            if track is not None:
                tracks.append(track)
        return tracks

    def _track(self, hit):
        if not isinstance(hit, dict) or hit.get("isPremium") or hit.get("is_premium"):
            return None
        identifier = str(hit.get("id") or "").strip()
        urls = hit.get("urls")
        if not identifier or not isinstance(urls, dict):
            return None
        download = urls.get("masterDownload") or urls.get("previewDownload")
        if not isinstance(download, str) or not download.strip():
            return None
        download = download.strip()
        if not download.startswith(("https://", "http://")):
            return None
        path = urlparse(download).path
        suffix = Path(path).suffix.casefold()
        if suffix not in {".wav", ".mp3", ".m4a", ".ogg"}:
            suffix = ".wav"
        title = str(hit.get("title") or hit.get("name") or "").strip()
        filename = f"coverr-{_slug(title or 'track')}-{_slug(identifier)}{suffix}"
        try:
            duration = float(hit.get("duration") or 0)
        except (TypeError, ValueError):
            duration = 0.0
        return CoverrTrack(identifier, title, _text(hit.get("genres")), _text(hit.get("moods")),
                           duration, _creator(hit.get("createdBy") or hit.get("creator")),
                           download, filename)


def _slug(value):
    text = re.sub(r"[^a-z0-9]+", "-", str(value or "").casefold()).strip("-")
    return text[:80] or "item"


def _inside(folder, path):
    try:
        return path.resolve().parent == folder.resolve()
    except OSError:
        return False


def _read_records(path):
    try:
        value = read_json(path)
    except (OSError, ValueError, TypeError):
        return []
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def save_video(item, folder, query, min_short_side=720):
    from .broll import download
    from .media import probe

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"coverr-{_slug(item.title)}-{_slug(item.id)}.mp4"
    path = folder / name
    if not _inside(folder, path):
        raise ValueError("Coverr video path escapes its folder")
    download(item.download_url, path, max_bytes=MAX_BYTES)
    try:
        streams = probe(path).get("streams", [])
        if not any(stream.get("codec_type") == "video"
                   and min(_positive_int(stream.get("width")), _positive_int(stream.get("height")))
                   >= int(min_short_side) for stream in streams):
            raise ValueError("Coverr video has no usable video stream")
        record = {
            "filename": name, "file": name, "title": item.title, "query": query,
            "provider": "coverr", "id": item.id, "video_id": item.id,
            "author": item.creator, "creator": item.creator,
            "license": LICENSE_NAME, "license_name": LICENSE_NAME, "license_url": LICENSE_URL,
            "attribution": f"Video by {item.creator} on Coverr" if item.creator else "Video on Coverr",
            "width": item.width, "height": item.height, "duration": item.duration,
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
            "bytes": path.stat().st_size,
        }
        records_path = folder / "coverr-videos.json"
        records = [row for row in _read_records(records_path)
                   if str(row.get("id") or row.get("video_id")) != str(item.id)]
        records.append(record)
        atomic_write(records_path, json.dumps(records, indent=2, ensure_ascii=False))
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise


def save_track(item, bgm_dir):
    from .broll import download
    from .media import probe

    folder = Path(bgm_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / item.filename
    if not _inside(folder, path):
        raise ValueError("Coverr track path escapes its folder")
    download(item.download_url, path, max_bytes=MAX_AUDIO_BYTES)
    try:
        streams = probe(path).get("streams", [])
        if not any(stream.get("codec_type") == "audio" for stream in streams):
            raise ValueError("Coverr track has no audio stream")
        sidecar = path.with_name(path.name + ".json")
        atomic_write(sidecar, json.dumps({
            "filename": item.filename, "title": item.title, "artist": item.creator,
            "source": "coverr", "source_url": SITE_URL, "id": item.id,
            "license": LICENSE_NAME, "license_url": LICENSE_URL,
            "attribution_required": True,
            "attribution": f"Music by {item.creator} on Coverr" if item.creator else "Music on Coverr",
        }, indent=2, ensure_ascii=False))
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise


def _saved_video_ids(folder):
    return {str(row.get("id") or row.get("video_id")) for row in
            _read_records(Path(folder) / "coverr-videos.json")}


def _saved_track_ids(folder):
    values = set()
    for path in Path(folder).glob("*.json"):
        try:
            data = read_json(path)
        except (OSError, ValueError, TypeError):
            continue
        if isinstance(data, dict) and str(data.get("source", "")).casefold() == "coverr":
            identifier = str(data.get("id") or "").strip()
            if identifier:
                values.add(identifier)
    return values


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m pipeline.coverr",
                                     description="Search and download free Coverr video and music")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("search", "download"):
        command = sub.add_parser(name)
        command.add_argument("--type", choices=("video", "audio", "image"), default="video")
        command.add_argument("--query", required=True)
        command.add_argument("--orientation", choices=("landscape", "portrait", "any"),
                             default="any")
        command.add_argument("--genre")
        command.add_argument("--limit", type=int, default=10)
        command.add_argument("--min-short-side", type=int, default=720)
        command.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if args.type == "image":
        print("Coverr has no image endpoint; use Pexels, Pixabay or Unsplash photos instead.",
              file=sys.stderr)
        return 2
    if args.limit < 1 or args.limit > 10:
        print("At most 10 items can be downloaded per run.", file=sys.stderr)
        return 2
    if args.min_short_side < 90 or args.min_short_side > 2160:
        print("--min-short-side must be between 90 and 2160.", file=sys.stderr)
        return 2
    settings = Settings.load(Path(".env"))
    if not settings.coverr_api_key:
        print("COVERR_API_KEY is required.", file=sys.stderr)
        return 2

    client = CoverrClient(settings.coverr_api_key)
    video_folder = PROJECT_ROOT / "assets/free-stock-video/coverr"
    bgm_folder = PROJECT_ROOT / "assets/bgm"
    if args.type == "video":
        items = client.search_videos(args.query, args.orientation, args.limit)
        saved = _saved_video_ids(video_folder)
    else:
        items = client.search_audios(args.query, args.genre, args.limit)
        saved = _saved_track_ids(bgm_folder)
    items = [item for item in items if str(item.id) not in saved]
    if not items:
        print("No unused Coverr items found.", file=sys.stderr)
        return 1
    for item in items:
        if args.type == "video":
            print(f"{item.id}\t{item.title}\t{item.width}x{item.height}\t{item.duration:.1f}s")
        else:
            print(f"{item.id}\t{item.title}\t{item.genres}\t{item.duration:.1f}s")
    if args.command == "download" and not args.dry_run:
        for item in items[:args.limit]:
            if args.type == "video":
                path = save_video(item, video_folder, args.query, args.min_short_side)
            else:
                path = save_track(item, bgm_folder)
            print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
