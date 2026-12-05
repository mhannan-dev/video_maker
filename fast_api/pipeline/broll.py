"""Stock provider clients, fallback search, and provenance records."""
from dataclasses import asdict, dataclass
import logging
from urllib.parse import urlparse, unquote, urlencode, urlunparse, parse_qsl
import re
from pathlib import Path

import requests

from .config import redact
from .workspace import atomic_output, write_json
from .media import probe, run_ffmpeg

logger = logging.getLogger(__name__)
TIMEOUT = (10, 60)
UNSPLASH_SEARCH = "https://api.unsplash.com/search/photos"
UNSPLASH_LICENSE = "https://unsplash.com/license"
LICENSE_URLS = {
    "pexels": "https://www.pexels.com/license/",
    "pixabay": "https://pixabay.com/service/license-summary/",
    "unsplash": UNSPLASH_LICENSE,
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


def download(url, path, expected_type=None):
    for attempt in range(2):
        try:
            with requests.get(url, stream=True, timeout=TIMEOUT) as response:
                response.raise_for_status()
                if expected_type:
                    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                    if not content_type.startswith(expected_type.lower()):
                        raise IOError(f"Expected {expected_type} response, got {content_type or 'no content type'}")
                size = 0
                with atomic_output(path) as temporary:
                    with temporary.open("wb") as file:
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if chunk:
                                file.write(chunk)
                                size += len(chunk)
                    expected = response.headers.get("Content-Length")
                    if not size or (expected and not response.headers.get("Content-Encoding") and size != int(expected)):
                        raise IOError("Empty or truncated stock media download")
            return
        except (requests.RequestException, OSError, ValueError):
            if attempt == 1:
                raise


def stock_providers(settings):
    return ((settings.pexels_api_key, search_pexels),
            (settings.pixabay_api_key, search_pixabay),
            (settings.unsplash_access_key, search_unsplash))


def source_scene(scene, index, settings, used, unusable=frozenset(), include_card=True):
    keyword = scene["visual_keyword"].strip()
    first_word = keyword.split()[0] if keyword.split() else keyword
    tiers = [("video", keyword)]
    if settings.fallback_photos:
        tiers.append(("photo", keyword))
    tiers.append(("video", first_word))
    if settings.fallback_photos:
        tiers.append(("photo", first_word))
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
        providers = stock_providers(settings)[:2] if kind == "video" else stock_providers(settings)
        for credential, video_search in providers:
            if not credential:
                continue
            if kind == "video":
                search = video_search
            elif video_search is search_pexels:
                search = search_pexels_photos
            elif video_search is search_pixabay:
                search = search_pixabay_photos
            else:
                search = search_unsplash
            try:
                candidates = search(query, credential, settings)
            except (requests.RequestException, ValueError, KeyError, TypeError) as error:
                logger.warning("Stock %s search failed for scene %s: %s", kind, index, redact(error))
                continue
            for visual in candidates:
                if visual.kind == "video" and kind == "photo" and visual.provider != "unsplash":
                    visual.kind = "photo"
                identity = (visual.provider, visual.video_id)
                if identity not in used and identity not in unusable:
                    if visual.provider == "unsplash":
                        logger.info("Scene %s: no Pexels/Pixabay video or photo for %r; using an Unsplash photo",
                                    index, keyword)
                    return visual

    if include_card and settings.fallback_cards:
        names = ", ".join(f'"{query}"' for query in dict.fromkeys(tried))
        logger.info("Scene %s: no video or photo for %s; using a text card", index, names or f'"{keyword}"')
        return Visual("generated", "", "", "", keyword, "", 0, 0,
                      str(scene.get("narration", "")), kind="card")
    raise RuntimeError(f"No footage for scene {index}; keywords tried: {', '.join(tried)}")


def source_broll(script, settings, workspace):
    from .custom_media import broll_record, load_manifest, scene_clips, source_user_clip
    manifest = load_manifest(workspace)
    user_clips = scene_clips(manifest)
    every_scene_assigned = all(index in user_clips for index in range(1, len(script["scenes"]) + 1))
    has_provider = any((settings.pexels_api_key, settings.pixabay_api_key, settings.unsplash_access_key))
    generation_available = settings.visual_generation_mode != "off" and bool(settings.replicate_api_token)
    if (not has_provider and not settings.fallback_cards and not generation_available
            and not every_scene_assigned):
        raise ValueError("PEXELS_API_KEY, PIXABAY_API_KEY or UNSPLASH_ACCESS_KEY is required")
    # A previous manifest must not make a partially rebuilt stage look complete.
    workspace.sources.unlink(missing_ok=True)
    workspace.path("broll_inputs.json").unlink(missing_ok=True)
    used, records = set(), []
    previous = None
    # Counts provider attempts, not successes: a failed prediction can still be billed.
    generation = {"attempts": 0}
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
        candidates = []
        if settings.stock_search_mode == "intelligent" and has_provider:
            from .stock_search import intelligent_candidates
            try:
                candidates = intelligent_candidates(scene,index,settings,workspace,used,previous,embedder)
            except RuntimeError:
                # No ranked video: the photo/card tiers below still apply.
                candidates = []
            for clip in candidates:
                try:
                    download_visual(clip,index,settings,workspace)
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
                logger.info("Scene %s: intelligent video candidates unavailable; using configured visual fallback", index)
                clip = _source_standard_scene(scene, index, settings, workspace, used, unusable,
                                              generation)
        else:
            clip = _source_standard_scene(scene,index,settings,workspace,used,unusable,
                                          generation)
        previous = clip
        if clip.kind != "card":
            used.add((clip.provider, clip.video_id))
        record = asdict(clip)
        record.pop("download_url")
        record.pop("download_location", None)
        if not record.get("model"):
            record.pop("model", None)
        if not record.get("generation_mode"):
            record.pop("generation_mode", None)
        if record.get("ranking") is None:
            record.pop("ranking",None)
        file = f"clips/scene_{index:02d}.mp4" if clip.kind == "video" else f"clips/scene_{index:02d}.jpg"
        record.update(scene_index=index)
        if clip.kind != "card":
            record.update(file=file)
            if clip.provider in LICENSE_URLS:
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
        attach_fill(record, clip, scene, script, index, settings, workspace, used, ranked)
        records.append(record)
    from .effects import source_cutaways
    source_cutaways(script, settings, workspace, records, used)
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
        download(clip.download_url, workspace.photo(index), expected_type="image/")
        return
    if clip.provider != "unsplash":
        download(clip.download_url, workspace.clip(index))
        return
    trigger_unsplash_download(clip, settings.unsplash_access_key)
    photo = workspace.path(f"clips/scene_{index:02d}.photo.jpg")
    try:
        download(clip.download_url, photo, expected_type="image/")
        photo_clip(photo, workspace.clip(index), settings)
    finally:
        photo.unlink(missing_ok=True)


def _source_standard_scene(scene,index,settings,workspace,used,unusable,generation=None):
    # Expired/failed download links are unusable results too. Search the
    # remaining candidates/providers instead of repeatedly selecting them.
    for attempt in range(60):
        try:
            clip = source_scene(scene, index, settings, used, unusable, include_card=False)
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
            break
        except (requests.RequestException, OSError, ValueError, RuntimeError) as error:
            logger.warning("Stock download failed for scene %s: %s", index, redact(error))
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
