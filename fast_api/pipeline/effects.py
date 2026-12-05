"""Deterministic, bounded editorial effects and optional related footage."""
from dataclasses import asdict
import logging
import math
import re
import textwrap
from urllib.parse import urlsplit

from .config import redact
from .media import probe
from .workspace import atomic_write, read_json

logger = logging.getLogger(__name__)


def cutaway_path(workspace, index):
    return workspace.path(f"clips/cutaway_{index:02d}.mp4")


def public_cutaway(value):
    """Public credit whitelist; never return paths, signed links or provider payloads."""
    if not isinstance(value, dict) or value.get("provider") not in {"pexels", "pixabay"}:
        return None
    result = {}
    for key in ("provider", "video_id", "author", "keyword"):
        text = value.get(key)
        if not isinstance(text, str) or len(text) > 200:
            return None
        result[key] = text
    for key in ("page_url", "license_url"):
        link = value.get(key)
        if not isinstance(link, str) or len(link) > 1000:
            return None
        try:
            parsed = urlsplit(link)
        except ValueError:
            return None
        if parsed.scheme != "https" or not parsed.hostname or parsed.query or parsed.username or parsed.password:
            return None
        result[key] = link
    return result


def source_cutaways(script, settings, workspace, records, used):
    """One bounded query per video provider, every other scene, maximum four inserts."""
    from .broll import stock_providers, download, LICENSE_URLS
    if settings.effects_mode != "subtle":
        return
    if settings.target_duration / len(script["scenes"]) < 4:
        return
    for index in range(1, min(len(records), 7) + 1, 2):
        if records[index - 1].get("kind", "video") != "video" or records[index - 1].get("provider") == "user":
            continue
        scene = script["scenes"][index - 1]
        query = (scene.get("cutaway_keyword") or scene["visual_keyword"])[:60]
        target = cutaway_path(workspace, index)
        target.unlink(missing_ok=True)
        selected = None
        for key, search in stock_providers(settings)[:2]:
            if not key:
                continue
            try:
                candidates = search(query, key, settings)[:5]
            except Exception as error:
                logger.warning("Cutaway search unavailable for scene %s: %s", index, redact(error))
                continue
            for clip in candidates:
                if (clip.provider, clip.video_id) in used:
                    continue
                try:
                    download(clip.download_url, target)
                    streams = probe(target).get("streams", [])
                    if not any(s.get("codec_type") == "video" and min(s.get("width", 0), s.get("height", 0)) >= 90
                               for s in streams):
                        raise ValueError("Cutaway has no usable video stream")
                    credit = asdict(clip)
                    credit.update(keyword=query, license_url=LICENSE_URLS[clip.provider])
                    selected = public_cutaway(credit)
                    if selected is None:
                        raise ValueError("Cutaway has no public credit")
                    used.add((clip.provider, clip.video_id))
                    break
                except Exception as error:
                    target.unlink(missing_ok=True)
                    logger.warning("Cutaway download unavailable for scene %s: %s", index, redact(error))
            if selected is not None:
                break
        if selected:
            records[index - 1]["cutaway"] = selected
        else:
            logger.info("No related cutaway for scene %s; keeping main footage", index)


def selected_cutaway(workspace, index):
    try:
        records = read_json(workspace.sources)
        record = next(item for item in records if item.get("scene_index") == index)
        if public_cutaway(record.get("cutaway")) and cutaway_path(workspace, index).is_file():
            return cutaway_path(workspace, index)
    except (OSError, ValueError, TypeError, AttributeError, StopIteration):
        pass
    return None


def motion_zoom(resolution, rate, duration, index):
    """Slow zoom or pan on an already framed canvas-sized stream."""
    width, height = resolution
    frames = max(1, math.ceil(duration * rate) - 1)
    progress = f"min(on/{frames},1)"
    mode = (index - 1) % 4
    zoom = f"1+0.04*{progress}" if mode == 0 else f"1.04-0.04*{progress}" if mode == 1 else "1.05"
    x = "(iw-iw/zoom)/2"
    if mode >= 2:
        x = f"(iw-iw/zoom)*{'('+progress+')' if mode == 2 else '(1-'+progress+')'}"
    return (f"zoompan=z='{zoom}':x='{x}':y='(ih-ih/zoom)/2':"
            f"d=1:s={width}x{height}:fps={rate},setpts=PTS-STARTPTS")


def motion_filter(resolution, rate, duration, index):
    width, height = resolution
    return (f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
            f"fps={rate},setsar=1," + motion_zoom(resolution, rate, duration, index))


def key_phrase(scene):
    text = scene.get("key_text") or " ".join(str(scene.get("narration", "")).split()[:6])
    # ASS override syntax and control characters never reach the subtitle parser.
    return " ".join(re.sub(r"[\\{}\x00-\x1f\x7f]", " ", str(text)).split())[:60].strip()


def write_key_text(scene, index, duration, settings, workspace):
    from .render import _ass_time, caption_font
    phrase = key_phrase(scene)
    if not phrase or duration < 0.7:
        return None
    width, height = settings.resolution
    y = round(height * (0.70 if settings.subtitles_enabled and settings.burn_subtitles
                        and settings.sub_position == "top" else 0.10))
    size = max(20, round(min(width, height) * 0.045))
    # Leave horizontal margins for tall canvases and long Bengali words.
    line_width = 24 if width < height else 40
    lines = textwrap.wrap(phrase, width=line_width, break_long_words=False, break_on_hyphens=False)
    if max(map(len, lines), default=0) > line_width:
        size = max(14, round(size * line_width / max(map(len, lines))))
    text = r"\N".join(lines[:3])
    position = f"{{\\an8\\fad(150,200)\\move({width//2},{y+12},{width//2},{y},0,250)}}"
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {width}\nPlayResY: {height}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
        "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Key,{caption_font(settings)},{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,2,1,8,{round(width*.08)},{round(width*.08)},0,1\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        f"Dialogue: 0,0:00:00.25,{_ass_time(min(3.0,duration-.2))},Key,,0,0,0,,{position}{text}\n"
    )
    name = f"render/key_{index:02d}.ass"
    atomic_write(workspace.path(name), header)
    return name


def scene_command(source, cutaway, destination, duration, settings, index, text_file=None,
                  plan=None, fill=None, fits=None):
    """Effects render of one scene; footage is filled (slow, fill clip, hold), never looped."""
    from .scene_fill import fit_graph, scene_fill_plan, scene_graph
    rate = settings.frame_rate
    plan = plan or scene_fill_plan(duration)
    fits = fits or {}
    args = ["-i", str(source)]
    fill_input = None
    if fill is not None and plan["fill_seconds"] > 0:
        args += ["-i", str(fill)]
        fill_input = 1
    graph = scene_graph(plan, fits, settings.resolution, rate, fill_input, target="filled") + ";"
    graph += f"[filled]{motion_zoom(settings.resolution, rate, duration, index)}[main];"
    base = "main"
    if cutaway is not None and duration >= 4:
        start = duration * 0.5
        span = min(1.6, duration * 0.3)
        cut_input = len(args) // 2
        args += ["-i", str(cutaway)]
        # A short cutaway simply ends early (eof_action=pass); it is never restarted.
        graph += (f"[{cut_input}:v]trim=duration={span:.6f},setpts=PTS-STARTPTS[cut_raw];"
                  + fit_graph("cut_raw", "cut_fit", fits.get("cutaway", "crop"), settings.resolution, rate)
                  + f";[cut_fit]setpts=PTS-STARTPTS+{start:.6f}/TB[cut];"
                  f"[main][cut]overlay=eof_action=pass:repeatlast=0:"
                  f"enable='gte(t,{start:.6f})*lt(t,{start+span:.6f})'[combined];")
        base = "combined"
    fade = min(0.18, duration / 4)
    filters = [f"ass={text_file}:fontsdir=render/fonts"] if text_file else []
    filters += [f"fade=t=in:st=0:d={fade:.6f}",
                f"fade=t=out:st={max(0,duration-fade):.6f}:d={fade:.6f}", "format=yuv420p"]
    graph += f"[{base}]{','.join(filters)}[video]"
    return args + ["-filter_complex", graph, "-map", "[video]", "-t", str(duration), "-an",
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                   "-r", str(rate), str(destination)]
