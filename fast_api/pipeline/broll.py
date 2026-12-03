"""Stock provider clients, fallback search, and provenance records."""
from dataclasses import asdict, dataclass
import logging
from urllib.parse import urlparse, unquote
import re
from pathlib import Path

import requests

from .config import redact
from .workspace import atomic_output, write_json
from .media import probe

logger = logging.getLogger(__name__)
TIMEOUT = (10, 60)


@dataclass
class Clip:
    provider: str
    video_id: str
    page_url: str
    author: str
    keyword: str
    download_url: str
    width: int
    height: int
    description: str = ""
    fps: float = 0
    duration: float = 0
    ranking: dict | None = None


def page_description(url):
    words = re.sub(r"[\d_-]+", " ", unquote(urlparse(str(url)).path)).split("/")
    return " ".join(word.strip() for word in words if word.strip() not in {"video","videos","id",""})[:2000]


def _choose_file(files, resolution):
    files = [f for f in files if f.get("url") and f.get("width", 0) > 0 and f.get("height", 0) > 0]
    if not files:
        return None
    width, height = resolution
    adequate = [f for f in files if f["width"] >= width and f["height"] >= height]
    return min(adequate, key=lambda f: f["width"] * f["height"]) if adequate else max(files, key=lambda f: f["width"] * f["height"])


def _rank(clips, resolution):
    width, height = resolution
    return sorted(clips, key=lambda c: (
        (c.width >= c.height) != (width >= height),
        not (c.width >= width and c.height >= height),
        c.width * c.height if c.width >= width and c.height >= height else -(c.width * c.height)))


def search_pexels(keyword, key, settings):
    response = requests.get("https://api.pexels.com/videos/search",
        headers={"Authorization": key}, params={"query": keyword, "orientation":
        "portrait" if settings.video_format == "vertical" else "landscape", "per_page": 10}, timeout=TIMEOUT)
    response.raise_for_status()
    clips = []
    for video in response.json().get("videos", []):
        files = [{"url": f.get("link"), "width": f.get("width", 0), "height": f.get("height", 0), "fps":f.get("fps",0)}
                 for f in video.get("video_files", []) if f.get("file_type", "video/mp4") == "video/mp4"]
        chosen = _choose_file(files, settings.resolution)
        if chosen:
            clips.append(Clip("pexels", str(video["id"]), video.get("url", ""),
                video.get("user", {}).get("name", ""), keyword, chosen["url"], chosen["width"], chosen["height"],
                str(video.get("description") or page_description(video.get("url","")))[:2000],
                chosen.get("fps",0),video.get("duration",0)))
    return _rank(clips, settings.resolution)


def search_pixabay(keyword, key, settings):
    response = requests.get("https://pixabay.com/api/videos/",
        params={"key": key, "q": keyword, "per_page": 10}, timeout=TIMEOUT)
    response.raise_for_status()
    clips = []
    for video in response.json().get("hits", []):
        chosen = _choose_file(list(video.get("videos", {}).values()), settings.resolution)
        if chosen:
            clips.append(Clip("pixabay", str(video["id"]), video.get("pageURL", ""),
                video.get("user", ""), keyword, chosen["url"], chosen["width"], chosen["height"],
                str(video.get("tags") or page_description(video.get("pageURL","")))[:2000],
                chosen.get("fps",0),video.get("duration",0)))
    return _rank(clips, settings.resolution)


def download(url, path):
    for attempt in range(2):
        try:
            with requests.get(url, stream=True, timeout=TIMEOUT) as response:
                response.raise_for_status()
                size = 0
                with atomic_output(path) as temporary:
                    with temporary.open("wb") as file:
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if chunk:
                                file.write(chunk)
                                size += len(chunk)
                    expected = response.headers.get("Content-Length")
                    if not size or (expected and not response.headers.get("Content-Encoding") and size != int(expected)):
                        raise IOError("Empty or truncated stock video download")
            return
        except (requests.RequestException, OSError, ValueError):
            if attempt == 1:
                raise


def source_scene(scene, index, settings, used, unusable=frozenset()):
    keyword = scene["visual_keyword"].strip()
    keywords = list(dict.fromkeys([keyword, keyword.split()[0], settings.fallback_keyword]))
    duplicate = None
    for query in keywords:
        for key, search in ((settings.pexels_api_key, search_pexels), (settings.pixabay_api_key, search_pixabay)):
            if not key:
                continue
            try:
                candidates = search(query, key, settings)
            except (requests.RequestException, ValueError, KeyError, TypeError) as error:
                logger.warning("Stock search failed for scene %s: %s", index, redact(error))
                continue
            for clip in candidates:
                if (clip.provider, clip.video_id) in unusable:
                    continue
                if (clip.provider, clip.video_id) not in used:
                    return clip
                if duplicate is None:
                    duplicate = clip
    if duplicate is not None:
        return duplicate
    raise RuntimeError(f"No footage for scene {index}; keywords tried: {', '.join(keywords)}")


def source_broll(script, settings, workspace):
    if not settings.pexels_api_key and not settings.pixabay_api_key:
        raise ValueError("PEXELS_API_KEY or PIXABAY_API_KEY is required")
    # A previous manifest must not make a partially rebuilt stage look complete.
    workspace.sources.unlink(missing_ok=True)
    workspace.path("broll_inputs.json").unlink(missing_ok=True)
    used, records = set(), []
    previous = None
    embedder = None
    if settings.stock_search_mode == "intelligent":
        from .stock_embeddings import LocalEmbedder
        from .paths import PROJECT_ROOT
        embedder = LocalEmbedder(PROJECT_ROOT)
    for index, scene in enumerate(script["scenes"], 1):
        unusable = set()
        if settings.stock_search_mode == "intelligent":
            from .stock_search import intelligent_candidates
            candidates = intelligent_candidates(scene,index,settings,workspace,used,previous,embedder)
            for clip in candidates:
                try:
                    download(clip.download_url,workspace.clip(index))
                    streams = probe(workspace.clip(index)).get("streams",[])
                    if not any(stream.get("codec_type")=="video" and
                               min(stream.get("width",0),stream.get("height",0))>=settings.stock_min_short_side
                               for stream in streams):
                        raise ValueError("Downloaded clip failed video quality validation")
                    break
                except (requests.RequestException,OSError,ValueError,RuntimeError):
                    workspace.clip(index).unlink(missing_ok=True)
                    logger.warning("Scene %s: ranked clip unusable; trying the next candidate",index)
            else:
                raise RuntimeError(f"No downloadable ranked footage for scene {index}")
        else:
            clip = _source_standard_scene(scene,index,settings,workspace,used,unusable)
        previous = clip
        used.add((clip.provider, clip.video_id))
        record = asdict(clip)
        record.pop("download_url")
        if record.get("ranking") is None:
            record.pop("ranking",None)
        record.update(scene_index=index, file=f"clips/scene_{index:02d}.mp4",
            license_url="https://www.pexels.com/license/" if clip.provider == "pexels" else "https://pixabay.com/service/license-summary/")
        records.append(record)
    write_json(workspace.sources, records)
    from .stock_search import broll_inputs
    write_json(workspace.path("broll_inputs.json"),broll_inputs(script,settings))
    return records


def _source_standard_scene(scene,index,settings,workspace,used,unusable):
    # Expired/failed download links are unusable results too. Search the
    # remaining candidates/providers instead of repeatedly selecting them.
    for attempt in range(60):
        clip = source_scene(scene, index, settings, used, unusable)
        try:
            download(clip.download_url, workspace.clip(index))
            break
        except (requests.RequestException, OSError) as error:
            logger.warning("Stock download failed for scene %s: %s", index, redact(error))
            unusable.add((clip.provider, clip.video_id))
    else:
        raise RuntimeError(f"No downloadable footage for scene {index}; keyword: {scene['visual_keyword']}")
    return clip
