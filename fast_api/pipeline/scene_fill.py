"""Fill a scene without looping footage, and frame footage that doesn't match the canvas."""
import logging

from .media import probe

logger = logging.getLogger(__name__)

MIN_SPEED = 0.75
BLUR_THRESHOLD = 0.25
# Below this a gap is rounding noise, not something to fill or report.
EPSILON = 0.001


def scene_fill_plan(duration, main_length=None, fill_length=None, still=False):
    """Split a scene into slowed main footage, an optional fill clip and a last-frame hold.

    ``main_length`` of None means the length is unknown; the clip is then assumed long
    enough and the render's safety padding holds its last frame if it is not.
    """
    duration = float(duration)
    if duration <= 0:
        raise ValueError("Scene duration must be positive")
    if still:
        # A photo scene is a still picture: holding it is invisible and needs no fill.
        main = duration if not main_length else min(float(main_length), duration)
        return _plan(duration, 1.0, main, 0.0, still=True)
    if main_length is None or main_length >= duration - EPSILON:
        return _plan(duration, 1.0, duration, 0.0)
    main_length = max(0.0, float(main_length))
    speed = max(MIN_SPEED, main_length / duration)
    main = main_length / speed
    remaining = duration - main
    fill = 0.0
    if fill_length and remaining > EPSILON:
        fill = min(float(fill_length), remaining)
    return _plan(duration, speed, main, fill)


def hold_plan(duration, main_length=None):
    """A creator clip plays at normal speed: trimmed when long, last frame held when short."""
    duration = float(duration)
    main = duration if main_length is None else min(max(0.0, float(main_length)), duration)
    return _plan(duration, 1.0, main, 0.0)


def _plan(duration, speed, main, fill, still=False):
    main, fill = round(min(main, duration), 6), round(fill, 6)
    hold = round(max(0.0, duration - main - fill), 6)
    if hold < EPSILON:
        hold = 0.0
    return {"duration": round(duration, 6), "speed": round(speed, 6), "main_seconds": main,
            "fill_seconds": fill, "hold_seconds": hold, "still": still}


def crop_fraction(clip_width, clip_height, width, height):
    """Share of the clip's width or height that cropping to the canvas would discard."""
    if not clip_width or not clip_height or not width or not height:
        return 0.0
    clip_ratio, canvas_ratio = clip_width / clip_height, width / height
    return 1 - min(clip_ratio / canvas_ratio, canvas_ratio / clip_ratio)


def choose_fit(mode, clip_width, clip_height, width, height):
    if mode == "crop" or not clip_width or not clip_height:
        return "crop"
    fraction = crop_fraction(clip_width, clip_height, width, height)
    if mode == "blur":
        return "blur" if fraction > 0.01 else "crop"
    return "blur" if fraction > BLUR_THRESHOLD else "crop"


def fit_graph(source, target, fit, resolution, rate):
    """Filter-graph text that frames ``[source]`` onto the canvas as ``[target]``."""
    width, height = resolution
    cover = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    if fit != "blur":
        return f"[{source}]{cover},fps={rate},setsar=1[{target}]"
    return (f"[{source}]split[{target}_a][{target}_b];"
            f"[{target}_a]{cover},boxblur=20:2,eq=brightness=-0.15[{target}_bg];"
            f"[{target}_b]scale={width}:{height}:force_original_aspect_ratio=decrease,setsar=1[{target}_fg];"
            f"[{target}_bg][{target}_fg]overlay=(W-w)/2:(H-h)/2,fps={rate},setsar=1[{target}]")


def scene_graph(plan, fits, resolution, rate, fill_input=None, target="filled"):
    """Graph for input 0 (main) and optional ``fill_input``; never restarts a clip."""
    speed = plan["speed"]
    graph = (f"[0:v]trim=end={plan['main_seconds'] * speed:.6f},"
             f"setpts=(PTS-STARTPTS)/{speed:.6f}[main_raw];"
             + fit_graph("main_raw", "main_fit", fits.get("main", "crop"), resolution, rate) + ";")
    joined = "main_fit"
    if fill_input is not None and plan["fill_seconds"] > 0:
        graph += (f"[{fill_input}:v]trim=end={plan['fill_seconds']:.6f},setpts=PTS-STARTPTS[fill_raw];"
                  + fit_graph("fill_raw", "fill_fit", fits.get("fill", "crop"), resolution, rate) + ";"
                  "[main_fit][fill_fit]concat=n=2:v=1:a=0[joined];")
        joined = "joined"
    # One extra second of padding covers a probe that slightly overstated the clip;
    # the output's -t keeps the scene exactly its planned length.
    graph += f"[{joined}]tpad=stop_mode=clone:stop_duration={plan['hold_seconds'] + 1:.6f}[{target}]"
    return graph


def clip_info(path):
    """Return (length, width, height) of a video file, with None for anything unknown."""
    try:
        data = probe(path)
    except Exception:
        return None, None, None
    stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    length = None
    for value in (stream.get("duration"), (data.get("format") or {}).get("duration")):
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            length = number
            break
    width, height = stream.get("width"), stream.get("height")
    valid = isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0
    return length, (width if valid else None), (height if valid else None)


FILL_PROVIDERS = ("pexels", "pixabay")
MAX_FILL_ATTEMPTS = 3


def fill_path(workspace, index):
    return workspace.path(f"clips/fill_{index:02d}.mp4")


def estimated_scene_seconds(scene, script, settings):
    """Scene length guess made before narration exists (B-roll runs before voiceover)."""
    if settings.voiceover_enabled:
        from .languages import resolve
        words = len(str(scene.get("narration", "")).split())
        return words / resolve(settings.language).words_per_minute * 60
    return float(settings.target_duration) / max(1, len(script["scenes"]))


def needs_fill(clip_length, estimate):
    # 1.25 absorbs the estimate's error; slowing to MIN_SPEED is tried before a fill.
    return bool(clip_length) and estimate > 0 and clip_length / MIN_SPEED < estimate * 1.25


def _searched_candidates(scene, settings):
    from .broll import search_pexels, search_pixabay
    keyword = str(scene.get("visual_keyword", "")).strip()
    queries = list(dict.fromkeys(q for q in (keyword, keyword.split()[0] if keyword.split() else "") if q))
    for query in queries:
        for credential, search in ((settings.pexels_api_key, search_pexels),
                                   (settings.pixabay_api_key, search_pixabay)):
            if not credential:
                continue
            try:
                yield from search(query, credential, settings)
            except Exception as error:
                from .config import redact
                logger.warning("Fill clip search unavailable: %s", redact(error))


def attach_fill(record, clip, scene, script, index, settings, workspace, used, ranked=None):
    """Download one unused fill clip for a scene whose main clip looks too short."""
    target = fill_path(workspace, index)
    target.unlink(missing_ok=True)
    record.pop("fill", None)
    if clip.kind != "video" or clip.provider not in FILL_PROVIDERS:
        return None
    length = clip_info(workspace.clip(index))[0] or (float(clip.duration) if clip.duration else None)
    estimate = estimated_scene_seconds(scene, script, settings)
    if not needs_fill(length, estimate):
        return None
    from .broll import LICENSE_URLS, download
    from .config import redact
    from .effects import public_cutaway
    attempts = 0
    for candidate in (ranked if ranked is not None else _searched_candidates(scene, settings)):
        identity = (candidate.provider, candidate.video_id)
        if candidate.kind != "video" or candidate.provider not in FILL_PROVIDERS or identity in used:
            continue
        attempts += 1
        if attempts > MAX_FILL_ATTEMPTS:
            break
        try:
            download(candidate.download_url, target)
            if not any(stream.get("codec_type") == "video" for stream in probe(target).get("streams", [])):
                raise ValueError("Fill clip has no video stream")
            credit = public_cutaway({"provider": candidate.provider, "video_id": candidate.video_id,
                                     "page_url": candidate.page_url, "author": candidate.author,
                                     "keyword": candidate.keyword, "license_url": LICENSE_URLS[candidate.provider]})
            if credit is None:
                raise ValueError("Fill clip has no public credit")
        except Exception as error:
            target.unlink(missing_ok=True)
            logger.warning("Fill clip unavailable for scene %s: %s", index, redact(error))
            continue
        used.add(identity)
        record["fill"] = credit
        logger.info("Scene %s footage looks short (%.1fs for ~%.1fs); added a fill clip", index, length, estimate)
        return credit
    logger.info("Scene %s footage looks short; no fill clip found, the last frame will be held", index)
    return None
