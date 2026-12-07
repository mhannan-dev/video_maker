"""Stock provider clients, fallback search, and provenance records."""
from dataclasses import asdict, dataclass
import html
import logging
import re
import shutil
from urllib.parse import urlparse, unquote, urlencode, urlunparse, parse_qsl, quote
import re
from pathlib import Path

import requests

from . import dedupe as dedupe_module
from . import licences
from .config import redact
from .coverr import CoverrClient, CoverrError, LICENSE_URL as COVERR_LICENSE, MAX_BYTES as COVERR_MAX_DOWNLOAD_BYTES
from .workspace import atomic_output, write_json
from .media import probe, run_ffmpeg

logger = logging.getLogger(__name__)
TIMEOUT = (10, 60)
UNSPLASH_SEARCH = "https://api.unsplash.com/search/photos"
UNSPLASH_LICENSE = "https://unsplash.com/license"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
COMMONS_LICENSE = "https://commons.wikimedia.org/wiki/Commons:Licensing"
ARCHIVE_SEARCH = "https://archive.org/advancedsearch.php"
ARCHIVE_METADATA = "https://archive.org/metadata/"
OPEN_MEDIA_USER_AGENT = "VideoMaker/1.0 (stock media search; contact: support@videomaker.local)"
LICENSE_URLS = {
    "pexels": "https://www.pexels.com/license/",
    "pixabay": "https://pixabay.com/service/license-summary/",
    "coverr": COVERR_LICENSE,
    "unsplash": UNSPLASH_LICENSE,
    "wikimedia": COMMONS_LICENSE,
    "archive": "https://archive.org/about/terms.php",
}
LICENSE_ALLOWLIST = {
    "public-domain": ("Public Domain", "https://creativecommons.org/publicdomain/mark/1.0/", "requested"),
    "cc0-1.0": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/", "requested"),
    "cc-by-2.0": ("CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/", "required"),
    "cc-by-2.5": ("CC BY 2.5", "https://creativecommons.org/licenses/by/2.5/", "required"),
    "cc-by-3.0": ("CC BY 3.0", "https://creativecommons.org/licenses/by/3.0/", "required"),
    "cc-by-4.0": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/", "required"),
    "cc-by-sa-2.0": ("CC BY-SA 2.0", "https://creativecommons.org/licenses/by-sa/2.0/", "required"),
    "cc-by-sa-2.5": ("CC BY-SA 2.5", "https://creativecommons.org/licenses/by-sa/2.5/", "required"),
    "cc-by-sa-3.0": ("CC BY-SA 3.0", "https://creativecommons.org/licenses/by-sa/3.0/", "required"),
    "cc-by-sa-4.0": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/", "required"),
}


@dataclass
class Visual:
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
    download_location: str = ""
    kind: str = "video"
    model: str = ""
    generation_mode: str = ""
    license_name: str = ""
    license_id: str = ""
    attribution: str = ""
    license_url: str = ""
    library_file: str = ""
    signature: dict | None = None
    repeated: bool = False
    license_version: str = ""


# Existing stock-search and effect helpers import Clip. Keep the alias while the
# pipeline moves to the more accurate Visual name.
Clip = Visual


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
    target = width / height
    def key(clip):
        adequate = clip.width >= width and clip.height >= height
        ratio = clip.width / clip.height if clip.height else 0
        return (abs(ratio - target), not adequate,
                clip.width * clip.height if adequate else -(clip.width * clip.height))
    return sorted(clips, key=key)


def safe_error_text(error):
    """Redact secrets and query strings from a provider error before logging it."""
    text = redact(str(error))
    text = re.sub(r"https?://[^\s'\"<>]+",
                  lambda match: match.group(0).split("?", 1)[0].split("#", 1)[0], text)
    text = re.sub(r"[?&](?:token|api_key|key)=[^&\s]+", "", text)
    return text[:500]


def search_coverr(keyword, key, settings):
    """Search Coverr's free videos, returning no results when unavailable."""
    if not key or not str(key).strip():
        return []
    orientation = settings.stock_orientation
    if orientation not in {"portrait", "landscape"}:
        orientation = "any"
    try:
        videos = CoverrClient(key).search_videos(keyword, orientation, 10,
                                                 settings.stock_min_short_side)
    except CoverrError:
        logger.warning("Coverr search unavailable; continuing with other providers")
        return []
    clips = []
    for video in videos:
        description = " ".join(part for part in
                               (video.title, video.description, video.tags) if part)[:2000]
        clips.append(Visual("coverr", video.id, "", video.creator, keyword,
            video.download_url, video.width, video.height, description, 0, video.duration,
            license_name="Coverr License", license_id="coverr-license",
            attribution="required", license_url=COVERR_LICENSE))
    return _rank(clips, settings.resolution)


def search_pexels(keyword, key, settings):
    response = requests.get("https://api.pexels.com/videos/search",
        headers={"Authorization": key}, params={"query": keyword, "orientation":
        settings.stock_orientation, "per_page": 10}, timeout=TIMEOUT)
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


def _photo_rendition(url, resolution):
    width, height = resolution
    params = dict(parse_qsl(urlparse(url).query, keep_blank_values=True))
    params.update(auto="compress", cs="tinysrgb", q="85")
    params["h" if height > width else "w"] = str(round(max(width, height) * 1.5))
    parsed = urlparse(url)
    return urlunparse(parsed._replace(query=urlencode(params)))


def search_pexels_photos(keyword, key, settings):
    response = requests.get("https://api.pexels.com/v1/search",
        headers={"Authorization": key}, params={"query": keyword,
        "orientation": settings.stock_orientation, "per_page": 10}, timeout=TIMEOUT)
    response.raise_for_status()
    photos = []
    for photo in response.json().get("photos", []):
        if not isinstance(photo, dict) or not photo.get("id"):
            continue
        src = photo.get("src") or {}
        url, width, height = src.get("original"), photo.get("width"), photo.get("height")
        if (not isinstance(url, str) or not url.startswith(("https://", "http://"))
                or not isinstance(width, int) or not isinstance(height, int)
                or width <= 0 or height <= 0):
            continue
        photos.append(Visual("pexels", str(photo["id"]), photo.get("url", ""),
            photo.get("photographer", ""), keyword, _photo_rendition(url, settings.resolution),
            width, height, str(photo.get("alt") or "")[:2000],
            kind="photo"))
    return _rank(photos, settings.resolution)


def search_pixabay_photos(keyword, key, settings):
    response = requests.get("https://pixabay.com/api/",
        params={"key": key, "q": keyword, "image_type": "photo",
        "orientation": {"landscape":"horizontal", "portrait":"vertical"}.get(
            settings.stock_orientation, "horizontal"), "safesearch":"true", "per_page":10},
        timeout=TIMEOUT)
    response.raise_for_status()
    photos = []
    for photo in response.json().get("hits", []):
        if not isinstance(photo, dict) or not photo.get("id"):
            continue
        url, width, height = photo.get("largeImageURL"), photo.get("imageWidth"), photo.get("imageHeight")
        if (not isinstance(url, str) or not url.startswith(("https://", "http://"))
                or not isinstance(width, int) or not isinstance(height, int)
                or width <= 0 or height <= 0):
            continue
        photos.append(Visual("pixabay", str(photo["id"]), photo.get("pageURL", ""),
            photo.get("user", ""), keyword, url, width, height,
            str(photo.get("tags") or "")[:2000], kind="photo"))
    return _rank(photos, settings.resolution)


def _unsplash_headers(key):
    return {"Authorization": f"Client-ID {key}"}


def _unsplash_rendition(url, resolution):
    long_edge = min(max(resolution) * 3 // 2, 5120)
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}w={long_edge}&fit=max&fm=jpg&q=85"


def search_unsplash(keyword, key, settings):
    response = requests.get(UNSPLASH_SEARCH, headers=_unsplash_headers(key),
        params={"query": keyword, "per_page": 10, "content_filter": "high",
                "orientation": settings.stock_orientation},
        timeout=TIMEOUT)
    response.raise_for_status()
    clips = []
    for photo in response.json().get("results", []):
        if not isinstance(photo, dict) or not photo.get("id"):
            continue
        urls, links, user = photo.get("urls") or {}, photo.get("links") or {}, photo.get("user") or {}
        raw, width, height = urls.get("raw"), photo.get("width"), photo.get("height")
        if not raw or not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
            continue
        description = photo.get("alt_description") or photo.get("description") or ""
        clips.append(Clip("unsplash", str(photo["id"]), links.get("html", ""), user.get("name", ""),
            keyword, _unsplash_rendition(raw, settings.resolution), width, height,
            str(description)[:2000], 0, 0, download_location=links.get("download_location", "")))
    return _rank(clips, settings.resolution)


def _clean_metadata(value):
    """Strip API-provided HTML from attribution/license strings."""
    return html.unescape(re.sub(r"<[^>]*>", " ", str(value or ""))).strip()[:500]


def _commons_field(metadata, name):
    value = metadata.get(name, "") if isinstance(metadata, dict) else ""
    return _clean_metadata(value.get("value", "") if isinstance(value, dict) else value)


def normalize_open_license(name, url=""):
    """Return a conservative allowlisted license record; unknown terms never pass."""
    raw_name = re.sub(r"\s+", " ", str(name or "").strip().casefold())
    raw_url = str(url or "").strip().casefold().split("?", 1)[0].rstrip("/")
    text = (raw_name + " " + raw_url).replace(" ", "")
    if any(term in text for term in ("-nc", "/nc", "noncommercial", "-nd", "/nd", "noderivatives")):
        return None
    if raw_url.endswith("creativecommons.org/publicdomain/zero/1.0") or re.fullmatch(r"cc0(?:\s+1\.0)?", raw_name):
        return "cc0-1.0"
    if (raw_url.endswith("creativecommons.org/publicdomain/mark/1.0")
            or raw_name in {"public domain", "public-domain", "public domain mark"}):
        return "public-domain"
    license_url_match = re.search(
        r"creativecommons\.org/licenses/(by(?:-sa)?)/(2\.0|2\.5|3\.0|4\.0)$", raw_url)
    label_match = re.fullmatch(r"(?:creative commons )?cc?\s*(by(?:-sa)?)\s*(2\.0|2\.5|3\.0|4\.0)", raw_name)
    match = license_url_match or label_match
    if match:
        suffix = "-sa" if "sa" in match.group(1) else ""
        return f"cc-by{suffix}-{match.group(2)}"
    return None


# Internet Archive's terms limit use to "scholarship and research" unless an item's declared
# licence can be trusted, and uploader declarations are not verified. Only public-domain
# dedications are accepted from Archive (user decision, 2026-12-06); Commons keeps CC BY/BY-SA.
ARCHIVE_LICENSES = frozenset({"cc0-1.0", "public-domain"})


def _open_license_fields(name, url):
    license_id = normalize_open_license(name, url)
    if not license_id:
        return None
    canonical_name, canonical_url, attribution = LICENSE_ALLOWLIST[license_id]
    supplied_name = _clean_metadata(name)
    if supplied_name.startswith(("https://", "http://")):
        supplied_name = ""
    parsed_url = urlparse(str(url or ""))
    trusted_license_url = (parsed_url.scheme == "https"
        and parsed_url.hostname in {"creativecommons.org", "www.creativecommons.org"}
        and ("/licenses/" in parsed_url.path or "/publicdomain/" in parsed_url.path))
    return license_id, supplied_name or canonical_name, str(url if trusted_license_url else canonical_url), attribution


def _open_visual(provider, identifier, page, author, keyword, url, width, height, description,
                 license_name, license_url, kind):
    license_fields = _open_license_fields(license_name, license_url)
    if provider == "archive" and license_fields and license_fields[0] not in ARCHIVE_LICENSES:
        return None
    if (not license_fields or not isinstance(url, str) or not url.startswith("https://")
            or not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0
            or min(width, height) < 90 or not page.startswith("https://")):
        return None
    license_id, clean_name, clean_url, attribution = license_fields
    clean_author = _clean_metadata(author)
    if attribution == "required" and not clean_author:
        return None
    return Visual(provider, str(identifier), page, clean_author, keyword, url, width, height,
                  _clean_metadata(description), kind=kind, license_name=clean_name,
                  license_id=license_id, attribution=attribution, license_url=clean_url)


def search_commons(keyword, key, settings, kind="video"):
    """Search Commons' documented MediaWiki API. `key` is unused for public APIs."""
    query = f"{keyword} filetype:video" if kind == "video" else keyword
    params = {"action": "query", "generator": "search", "gsrsearch": query,
              "gsrnamespace": 6, "gsrlimit": 10, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "format": "json", "formatversion": 2}
    response = requests.get(COMMONS_API, params=params,
        headers={"User-Agent": OPEN_MEDIA_USER_AGENT}, timeout=TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    query_data = payload.get("query", {}) if isinstance(payload, dict) else {}
    pages = query_data.get("pages", []) if isinstance(query_data, dict) else []
    if not isinstance(pages, list):
        return []
    results = []
    allowed_mime = {"video/webm", "video/mp4", "video/ogg"} if kind == "video" else {
        "image/jpeg", "image/png", "image/webp"}
    for page in pages:
        if not isinstance(page, dict):
            continue
        info_list = page.get("imageinfo") or []
        info = info_list[0] if isinstance(info_list, list) and info_list else {}
        if not isinstance(info, dict):
            continue
        mime = str(info.get("mime", "")).lower()
        if mime not in allowed_mime:
            continue
        meta = info.get("extmetadata") or {}
        license_name = _commons_field(meta, "LicenseShortName")
        license_url = _commons_field(meta, "LicenseUrl")
        creator = _commons_field(meta, "Artist")
        description = _commons_field(meta, "ObjectName") or _clean_metadata(page.get("title", ""))
        title = page.get("title", "")
        file_name = title.removeprefix("File:")
        item = _open_visual("wikimedia", page.get("pageid", ""),
            "https://commons.wikimedia.org/wiki/" + quote(title.replace(" ", "_"), safe=":"),
            creator, keyword, info.get("thumburl") or info.get("url"),
            info.get("thumbwidth") or info.get("width"), info.get("thumbheight") or info.get("height"),
            description or file_name, license_name, license_url,
            "video" if kind == "video" else "photo")
        if item:
            results.append(item)
    return _rank([item for item in results if min(item.width, item.height) >= settings.stock_min_short_side],
                 settings.resolution)


def _archive_query(keyword, kind):
    # Escape Lucene metacharacters so user queries remain plain search text.
    escaped = "".join("\\" + char if char in '+-!(){}[]^"~*?:\\/' else char
                       for char in keyword.strip())[:120]
    media = "movies" if kind == "video" else "image"
    return f'mediatype:{media} AND (title:"{escaped}" OR description:"{escaped}")'


def search_archive(keyword, key, settings, kind="video"):
    """Search Archive identifiers, then fetch metadata only for a small candidate page."""
    response = requests.get(ARCHIVE_SEARCH, params={"q": _archive_query(keyword, kind),
        "fl[]": ["identifier", "title", "description", "creator", "licenseurl", "rights", "width", "height"],
        "rows": 10, "page": 1, "output": "json"},
        headers={"User-Agent": OPEN_MEDIA_USER_AGENT}, timeout=TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    response_data = payload.get("response", {}) if isinstance(payload, dict) else {}
    docs = response_data.get("docs", []) if isinstance(response_data, dict) else []
    if not isinstance(docs, list):
        return []
    extensions = {".mp4", ".webm", ".ogv", ".ogg", ".mov", ".mkv"} if kind == "video" else {
        ".jpg", ".jpeg", ".png", ".webp"}
    results = []
    for doc in docs[:10]:
        if not isinstance(doc, dict):
            continue
        identifier = str(doc.get("identifier", ""))
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", identifier):
            continue
        try:
            metadata_response = requests.get(ARCHIVE_METADATA + quote(identifier, safe=""),
                headers={"User-Agent": OPEN_MEDIA_USER_AGENT}, timeout=TIMEOUT)
            metadata_response.raise_for_status()
            record = metadata_response.json()
        except (requests.RequestException, ValueError, TypeError):
            logger.warning("Internet Archive item metadata unavailable; skipping item")
            continue
        if not isinstance(record, dict):
            continue
        meta = record.get("metadata") or {}
        if not isinstance(meta, dict):
            meta = {}
        license_name = meta.get("licenseurl") or meta.get("rights") or doc.get("rights") or ""
        license_url = meta.get("licenseurl") or ""
        if not license_url and str(license_name).startswith("https://"):
            license_url = license_name
        creator = meta.get("creator") or meta.get("contributor") or doc.get("creator") or ""
        item_title = meta.get("title") or doc.get("title") or identifier
        page = "https://archive.org/details/" + quote(identifier, safe="")
        files = record.get("files", [])
        for entry in files if isinstance(files, list) else []:
            if not isinstance(entry, dict):
                continue
            filename = str(entry.get("name", ""))
            suffix = Path(filename).suffix.lower()
            if suffix not in extensions or entry.get("source") not in (None, "original"):
                continue
            width = _positive_int(entry.get("width") or meta.get("width"))
            height = _positive_int(entry.get("height") or meta.get("height"))
            media_url = "https://archive.org/download/" + quote(identifier, safe="") + "/" + quote(filename, safe="")
            visual = _open_visual("archive", identifier, page, creator, keyword, media_url,
                width, height, item_title, license_name, license_url,
                "video" if kind == "video" else "photo")
            if visual:
                results.append(visual)
                break
    return _rank([item for item in results if min(item.width, item.height) >= settings.stock_min_short_side],
                 settings.resolution)


def _positive_int(value):
    try:
        value = int(value)
        return value if value > 0 else 0
    except (TypeError, ValueError):
        return 0


def search_commons_photos(keyword, key, settings):
    return search_commons(keyword, key, settings, "photo")


def search_archive_photos(keyword, key, settings):
    return search_archive(keyword, key, settings, "photo")


def trigger_unsplash_download(clip, key):
    if not clip.download_location:
        return
    try:
        requests.get(clip.download_location, headers=_unsplash_headers(key), timeout=TIMEOUT).raise_for_status()
    except (requests.RequestException, ValueError) as error:
        logger.warning("Unsplash download trigger failed: %s", redact(error))


def photo_clip(source, destination, settings):
    width, height = settings.resolution
    command = ["-loop", "1", "-i", str(source), "-t", "2", "-vf",
        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"fps={settings.frame_rate},setsar=1",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]
    with atomic_output(destination) as temporary:
        run_ffmpeg([*command, str(temporary)], cwd=Path(source).parent)


def download(url, path, expected_type=None, max_bytes=None):
    for attempt in range(2):
        try:
            with requests.get(url, stream=True, timeout=TIMEOUT) as response:
                response.raise_for_status()
                if expected_type:
                    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                    if not content_type.startswith(expected_type.lower()):
                        raise IOError(f"Expected {expected_type} response, got {content_type or 'no content type'}")
                expected = response.headers.get("Content-Length")
                if max_bytes and expected and int(expected) > max_bytes:
                    raise IOError("Download exceeds size limit")
                size = 0
                with atomic_output(path) as temporary:
                    with temporary.open("wb") as file:
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if chunk:
                                size += len(chunk)
                                if max_bytes and size > max_bytes:
                                    raise IOError("Download exceeds size limit")
                                file.write(chunk)
                    expected = response.headers.get("Content-Length")
                    if not size or (expected and not response.headers.get("Content-Encoding") and size != int(expected)):
                        raise IOError("Empty or truncated stock media download")
            return
        except (requests.RequestException, OSError, ValueError):
            if attempt == 1:
                raise


def fetch_visual(clip, target):
    """Copy a library source into the workspace, or download a remote visual."""
    if getattr(clip, "library_file", ""):
        from .workspace import atomic_output
        with atomic_output(target) as temporary:
            shutil.copyfile(clip.download_url, temporary)
        return
    if clip.kind == "photo":
        download(clip.download_url, target, expected_type="image/")
    elif getattr(clip, "provider", "") == "coverr":
        download(clip.download_url, target, max_bytes=COVERR_MAX_DOWNLOAD_BYTES)
    else:
        download(clip.download_url, target)


_licence_skips_logged = set()


def _licensed(named):
    """Keep (key, search) pairs whose provider has a commercial-use registry entry.

    A skipped provider is logged once per process, as design.md decision 5 asks."""
    kept = []
    for key, provider, search in named:
        if licences.allowed(provider):
            kept.append((key, search))
        elif provider not in _licence_skips_logged:
            _licence_skips_logged.add(provider)
            logger.warning("Provider %s has no commercial licence entry; skipping it", provider)
    return tuple(kept)


def stock_video_providers(settings):
    """Configured online stock *video* providers, in search order, licence-gated."""
    return _licensed(((settings.pexels_api_key, "pexels", search_pexels),
                      (settings.pixabay_api_key, "pixabay", search_pixabay),
                      (settings.coverr_api_key, "coverr", search_coverr)))


def stock_providers(settings):
    return (*stock_video_providers(settings),
            *_licensed(((settings.unsplash_access_key, "unsplash", search_unsplash),)))


def fulfil_obligations(clip, settings):
    """Carry out the registry obligations for selected media; failures only log."""
    item = licences.entry(getattr(clip, "provider", ""))
    if item and "unsplash-download-tracking" in item["obligations"]:
        trigger_unsplash_download(clip, settings.unsplash_access_key)


def _scene_providers(settings, kind):
    from .local_library import search_local
    if kind == "video":
        # Local library files are allowed whatever their recorded licence (user decision);
        # each visual is still checked with licences.allowed_clip below.
        return ((None, search_local), *stock_video_providers(settings),
                *_licensed(((None, "wikimedia", search_commons), (None, "archive", search_archive))))
    else:
        photos = ((settings.pexels_api_key, "pexels", search_pexels_photos),
                  (settings.pixabay_api_key, "pixabay", search_pixabay_photos),
                  (settings.unsplash_access_key, "unsplash", search_unsplash))
    return _licensed((*photos, (None, "wikimedia", search_commons_photos),
                      (None, "archive", search_archive_photos)))


FILLER_WORDS = frozenset({"footage", "video", "videos", "clip", "clips", "shot", "shots", "close", "up",
                          "closeup", "close-up", "slow", "motion", "slowmo", "background", "backgrounds",
                          "broll", "b-roll", "stock", "4k", "hd", "1080p", "720p", "scene", "photo", "image"})
ASPECT_FIT = 0.75


def head_word(keyword):
    """The keyword's main noun: its last word after trailing filler words are dropped.

    English visual keywords put the head noun last ("chemical ripened mango" -> "mango")."""
    words = re.findall(r"[^\W_]+(?:-[^\W_]+)*", str(keyword or ""), flags=re.UNICODE)
    while len(words) > 1 and words[-1].casefold() in FILLER_WORDS:
        words.pop()
    return words[-1] if words else str(keyword or "").strip()


def _aspect_fits(visual, settings):
    width, height = settings.resolution
    try:
        ratio = float(visual.width) / float(visual.height)
    except (TypeError, ValueError, ZeroDivisionError):
        return False
    target = width / height
    return ratio > 0 and min(ratio / target, target / ratio) >= ASPECT_FIT


def _eligible(visual, kind, used, unusable, dedupe, rejected):
    """Apply the licence, kind and reuse rules to one candidate; True when it may be chosen."""
    if not licences.allowed_clip(visual):
        return False
    if visual.kind == "video" and kind == "photo" and visual.provider != "unsplash":
        visual.kind = "photo"
    licences.ensure(visual)
    identity = (visual.provider, visual.video_id)
    if identity in unusable:
        return False
    last_used = dedupe.identity_last_used(*identity) if dedupe is not None else None
    if identity in used or last_used is not None:
        if dedupe is not None:
            dedupe_module.remember_rejected(rejected, visual, last_used)
        return False
    return True


def _best_for_step(kind, query, index, settings, used, unusable, dedupe, rejected):
    """Choose the most relevant eligible candidate for one search step, or None.

    Group 1 (local library and keyed providers) competes on query match; a full local
    match is taken without any online call. Group 2 (Commons, Archive) runs only when
    group 1 has no eligible candidate, and stops at the first of them that answers."""
    from .local_library import search_local, query_match, visual_text
    public_searches = (search_commons, search_archive, search_commons_photos, search_archive_photos)
    groups = ([], [])
    for credential, search in _scene_providers(settings, kind):
        public = search in public_searches
        if not credential and not public and not (search is search_local and kind == "video"):
            continue
        groups[1 if public else 0].append((credential, search))
    for group in groups:
        pool = []
        for order, (credential, search) in enumerate(group):
            try:
                candidates = search(query, credential, settings)
            except (requests.RequestException, ValueError, KeyError, TypeError):
                provider_name = {search_commons: "Wikimedia Commons", search_archive: "Internet Archive",
                    search_commons_photos: "Wikimedia Commons", search_archive_photos: "Internet Archive"}.get(
                        search, "configured provider")
                logger.warning("Stock %s search failed for scene %s (%s)", kind, index, provider_name)
                continue
            for position, visual in enumerate(candidates):
                if not _eligible(visual, kind, used, unusable, dedupe, rejected):
                    continue
                match = query_match(query, visual_text(visual))
                if search is search_local and match >= 1.0:
                    logger.info("Scene %s: local footage fully matches %r; using %s", index, query,
                                visual.library_file or visual.video_id)
                    return visual
                pool.append((-round(match, 3), not _aspect_fits(visual, settings), order, position, visual))
            if pool and group is groups[1]:
                # Commons and Archive stay sequential, as before: the first with an
                # eligible candidate answers, so the slow keyless archives are not all called.
                break
        if pool:
            best = min(pool, key=lambda item: item[:4])
            visual = best[4]
            logger.info("Scene %s: chose %s %s for %r (match %d%%, %d candidates)", index,
                        visual.provider, visual.video_id, query, round(-best[0] * 100), len(pool))
            return visual
    return None


def source_scene(scene, index, settings, used, unusable=frozenset(), include_card=True,
                 dedupe=None, rejected=None):
    keyword = scene["visual_keyword"].strip()
    broader = head_word(keyword)
    tiers = [("video", keyword)]
    if settings.fallback_photos:
        tiers.append(("photo", keyword))
    tiers.append(("video", broader))
    if settings.fallback_photos:
        tiers.append(("photo", broader))
    if not settings.fallback_cards:
        tiers.append(("video", settings.fallback_keyword))
        if settings.fallback_photos:
            tiers.append(("photo", settings.fallback_keyword))

    tried, seen = [], set()
    for kind, query in tiers:
        query = str(query or "").strip()
        key = (kind, query.casefold())
        if not query or key in seen:
            continue
        seen.add(key)
        tried.append(query)
        visual = _best_for_step(kind, query, index, settings, used, unusable, dedupe, rejected)
        if visual is not None:
            if visual.provider in {"unsplash", "wikimedia", "archive"} and visual.kind == "photo":
                logger.info("Scene %s: no earlier video/photo result for %r; using a %s photo",
                            index, keyword, visual.provider)
            return visual

    if dedupe is not None:
        visual = dedupe_module.last_resort(rejected, unusable)
        if visual is not None:
            licences.ensure(visual)
            visual.repeated = True
            logger.info("Scene %s: reusing least recently used footage (%s %s)",
                        index, visual.provider, visual.video_id)
            return visual
    if include_card and settings.fallback_cards:
        names = ", ".join(f'"{query}"' for query in dict.fromkeys(tried))
        logger.info("Scene %s: no video or photo for %s; using a text card", index, names or f'"{keyword}"')
        return Visual("generated", "", "", "", keyword, "", 0, 0,
                      str(scene.get("narration", "")), kind="card")
    raise RuntimeError(f"No footage for scene {index}; keywords tried: {', '.join(tried)}")

def _remember_clip_signature(clip, workspace, index, dedupe, rejected):
    """Attach a signature and reject a near-duplicate unless this is a last resort."""
    if dedupe is None:
        return
    photo = clip.kind == "photo"
    path = workspace.photo(index) if photo else workspace.clip(index)
    try:
        signature = (dedupe_module.signature_for_image(path) if photo
                     else dedupe_module.signature_for(path))
    except dedupe_module.DedupeError as error:
        raise ValueError("Clip frames cannot be read") from error
    clip.signature = signature
    last_used = dedupe.duplicate_last_used(signature)
    if last_used is not None and not getattr(clip, "repeated", False):
        dedupe_module.remember_rejected(rejected, clip, last_used)
        raise ValueError("Duplicate footage")
    dedupe.remember(clip.provider, clip.video_id, signature)


def source_broll(script, settings, workspace, history=None):
    session = dedupe_module.DedupeSession(history)

    from .custom_media import broll_record, load_manifest, scene_clips, source_user_clip
    manifest = load_manifest(workspace)
    user_clips = scene_clips(manifest)
    every_scene_assigned = all(index in user_clips for index in range(1, len(script["scenes"]) + 1))
    # Commons and Internet Archive are public providers and need no credentials.
    has_provider = True
    generation_available = settings.visual_generation_mode != "off" and bool(settings.replicate_api_token)
    if (not has_provider and not settings.fallback_cards and not generation_available
            and not every_scene_assigned):
        raise ValueError("No stock provider is available and no visual fallback is enabled")
    # A previous manifest must not make a partially rebuilt stage look complete.
    workspace.sources.unlink(missing_ok=True)
    workspace.path("broll_inputs.json").unlink(missing_ok=True)
    used, records = set(), []
    previous = None
    # Counts provider attempts, not successes: a failed prediction can still be billed.
    generation = {"attempts": 0}
    reported = set()
    embedder = None
    if settings.stock_search_mode == "intelligent":
        from .stock_embeddings import LocalEmbedder
        from .paths import PROJECT_ROOT
        embedder = LocalEmbedder(PROJECT_ROOT)
    for index, scene in enumerate(script["scenes"], 1):
        if index in user_clips:
            # The creator's own clip: no search, fill clip or AI generation for this scene.
            records.append(source_user_clip(user_clips[index], index, scene, workspace))
            continue
        unusable = set()
        rejected = []
        candidates = []
        if settings.stock_search_mode == "intelligent" and has_provider:
            from .stock_search import intelligent_candidates
            try:
                candidates = intelligent_candidates(scene,index,settings,workspace,used,previous,embedder,
                                                    dedupe=session, rejected=rejected)
            except RuntimeError:
                # No ranked video: the photo/card tiers below still apply.
                candidates = []
            for clip in candidates:
                try:
                    download_visual(clip,index,settings,workspace)
                    if clip.kind == "photo":
                        if not workspace.photo(index).is_file():
                            raise ValueError("Downloaded photo is missing")
                    else:
                        streams = probe(workspace.clip(index)).get("streams",[])
                        if not any(stream.get("codec_type")=="video" and
                                   min(stream.get("width",0),stream.get("height",0))>=settings.stock_min_short_side
                                   for stream in streams):
                            raise ValueError("Downloaded clip failed video quality validation")
                    _remember_clip_signature(clip, workspace, index, session, rejected)
                    break
                except (requests.RequestException,OSError,ValueError,RuntimeError):
                    workspace.clip(index).unlink(missing_ok=True)
                    workspace.photo(index).unlink(missing_ok=True)
                    unusable.add((clip.provider, clip.video_id))
                    logger.warning("Scene %s: ranked clip unusable; trying the next candidate",index)
            else:
                logger.info("Scene %s: intelligent video candidates unavailable; using configured visual fallback", index)
                clip = _source_standard_scene(scene, index, settings, workspace, used, unusable,
                                              generation, reported, session, rejected)
        else:
            clip = _source_standard_scene(scene,index,settings,workspace,used,unusable,
                                          generation, reported, session, rejected)
        previous = clip
        if clip.kind != "card":
            licences.ensure(clip)
            used.add((clip.provider, clip.video_id))
        record = asdict(clip)
        record.pop("download_url")
        record.pop("download_location", None)
        if not record.get("model"):
            record.pop("model", None)
        if not record.get("generation_mode"):
            record.pop("generation_mode", None)
        for field in ("license_name", "license_id", "license_version", "attribution", "license_url"):
            if not record.get(field):
                record.pop(field, None)
        if not record.get("signature"):
            record.pop("signature", None)
        if not record.get("repeated"):
            record.pop("repeated", None)
        if record.get("ranking") is None:
            record.pop("ranking",None)
        file = f"clips/scene_{index:02d}.mp4" if clip.kind == "video" else f"clips/scene_{index:02d}.jpg"
        record.update(scene_index=index)
        if clip.kind != "card":
            record.update(file=file)
            if clip.provider in LICENSE_URLS and not record.get("license_url"):
                record.update(license_url=LICENSE_URLS[clip.provider])
        else:
            for field in ("download_url", "width", "height", "fps", "duration", "ranking"):
                record.pop(field, None)
            record.pop("description", None)
            record.update(provider="generated", video_id="", page_url="", author="", keyword=scene["visual_keyword"])
        if clip.kind == "photo":
            logger.info('Scene %s: no video for "%s"; using %s photo %s', index,
                        scene["visual_keyword"], clip.provider, clip.video_id)
        from .scene_fill import attach_fill
        # Intelligent mode reuses its ranked list; standard mode searches again.
        ranked = candidates if settings.stock_search_mode == "intelligent" and has_provider else None
        attach_fill(record, clip, scene, script, index, settings, workspace, used, ranked, reported,
                    session, rejected)
        records.append(record)
    from .effects import source_cutaways
    source_cutaways(script, settings, workspace, records, used, reported, session)
    card_count = sum(record.get("kind") == "card" for record in records)
    if card_count:
        logger.warning("%s of %s scenes used text cards", card_count, len(records))
    write_json(workspace.sources, records)
    from .stock_search import broll_inputs
    inputs = broll_inputs(script, settings)
    if user_clips:
        inputs["custom_clips"] = broll_record(manifest)
    write_json(workspace.path("broll_inputs.json"), inputs)
    return records


def download_visual(clip, index, settings, workspace):
    if clip.kind == "card":
        return
    if clip.kind == "photo":
        fetch_visual(clip, workspace.photo(index))
        return
    if clip.provider != "unsplash":
        fetch_visual(clip, workspace.clip(index))
        return
    fulfil_obligations(clip, settings)
    photo = workspace.path(f"clips/scene_{index:02d}.photo.jpg")
    try:
        download(clip.download_url, photo, expected_type="image/")
        photo_clip(photo, workspace.clip(index), settings)
    finally:
        photo.unlink(missing_ok=True)


def _source_standard_scene(scene,index,settings,workspace,used,unusable,generation=None,
                           reported=None,dedupe=None,rejected=None):
    # Expired/failed download links are unusable results too. Search the
    # remaining candidates/providers instead of repeatedly selecting them.
    for attempt in range(60):
        try:
            clip = source_scene(scene, index, settings, used, unusable, include_card=False,
                                dedupe=dedupe, rejected=rejected)
        except RuntimeError as stock_error:
            clip = _generate_scene(scene, index, settings, workspace,
                                   generation if generation is not None else {"attempts": 0})
            if clip is None:
                if settings.fallback_cards:
                    logger.info('Scene %s: no stock or AI visual for "%s"; using a text card',
                                index, scene["visual_keyword"])
                    return Visual("generated", "", "", "", scene["visual_keyword"], "", 0, 0,
                                  str(scene.get("narration", "")), kind="card")
                raise stock_error
            return clip
        try:
            download_visual(clip, index, settings, workspace)
            if clip.kind == "video" and (clip.library_file or clip.provider == "coverr"):
                streams = probe(workspace.clip(index)).get("streams", [])
                if not any(stream.get("codec_type") == "video" and
                           min(stream.get("width", 0), stream.get("height", 0)) >= settings.stock_min_short_side
                           for stream in streams):
                    label = "Local footage" if clip.library_file else "Coverr clip"
                    raise ValueError(f"{label} failed video quality validation")
            _remember_clip_signature(clip, workspace, index, dedupe, rejected)
            break
        except (requests.RequestException, OSError, ValueError, RuntimeError) as error:
            logger.warning("Stock download failed for scene %s: %s", index, safe_error_text(error))
            unusable.add((clip.provider, clip.video_id))
    else:
        raise RuntimeError(f"No downloadable footage for scene {index}; keyword: {scene['visual_keyword']}")
    return clip


def _generate_scene(scene, index, settings, workspace, generation):
    mode = settings.visual_generation_mode
    if mode == "off":
        return None
    if generation["attempts"] >= settings.ai_max_scenes:
        logger.info("Scene %s: AI scene-generation limit reached", index)
        return None
    if not settings.replicate_api_token:
        logger.warning("Scene %s: AI scene generation selected but REPLICATE_API_TOKEN is not configured", index)
        return None
    from .replicate import prediction_output, download_output
    from .config import CANVAS_FORMATS
    model = settings.replicate_image_model if mode == "image" else settings.replicate_video_model
    description = scene.get("description") or scene.get("visual_description") or scene.get("narration", "")
    prompt = (f"{scene.get('visual_keyword', '')}. {description} "
              "Cinematic documentary scene, realistic natural lighting and motion, "
              "no text, no captions, no logos.")[:4000]
    aspect = CANVAS_FORMATS[settings.video_format]["ratio"]
    if mode == "image":
        inputs = {"prompt": prompt, "aspect_ratio": aspect, "num_outputs": 1,
                  "output_format": "jpg", "output_quality": 90}
        suffix, kind = "jpg", "photo"
    else:
        inputs = {"prompt": prompt, "aspect_ratio": aspect, "duration": 8,
                  "resolution": "1080p" if settings.output_resolution != "720p" else "720p",
                  "generate_audio": False}
        suffix, kind = "mp4", "video"
    target = workspace.photo(index) if kind == "photo" else workspace.clip(index)
    generation["attempts"] += 1
    try:
        output, prediction_id = prediction_output(settings.replicate_api_token, model, inputs,
                                                  settings.replicate_timeout_seconds)
        download_output(output, target, mode)
        if kind == "video":
            streams = probe(target).get("streams", [])
            if not any(stream.get("codec_type") == "video" and stream.get("width", 0) > 0
                       and stream.get("height", 0) > 0 for stream in streams):
                raise ValueError("Generated video has no valid video stream")
        logger.info("Scene %s: generated %s visual with %s", index, mode, model)
        return Visual("replicate", prediction_id, "", "", scene["visual_keyword"],
                      output, 0, 0, prompt, kind=kind, model=model, generation_mode=mode)
    except Exception as error:
        target.unlink(missing_ok=True)
        # Provider exceptions intentionally contain no response text or headers.
        logger.warning("Scene %s: AI %s generation failed: %s", index, mode, redact(error))
        return None
