"""Three-pass FFmpeg render: fit scenes, concatenate, mix and caption."""
import logging
from pathlib import Path
import random
import re
import shutil
import unicodedata

from .config import SUB_HIGHLIGHT_COLORS, SUB_SIZES, SUB_TEXT_COLORS
from .media import ffmpeg_available, probe_duration, run_ffmpeg
from .subtitles import chunk_words, write_srt
from .workspace import atomic_output, atomic_write, read_json, write_json
from .fingerprints import narration_options, caption_options
from .scene_fill import choose_fit, clip_info, hold_plan, scene_fill_plan, scene_graph
from .timeline import build_or_reuse

logger = logging.getLogger(__name__)
# Starting values; task 7.5 requires a listening/viewing review before these are tuned.
DUCK_THRESHOLD = 0.03
DUCK_RATIO = 8
DUCK_ATTACK_MS = 20
DUCK_RELEASE_MS = 300
SUB_OUTLINE = 2
SUB_MARGIN_V = 20
DEFAULT_SUB_FONT = "Arial"
DEFAULT_SUB_FONT_SIZE = 24
DEFAULT_SUB_COLOR = "&H00FFFFFF"


def normalise_command(source, destination, duration, resolution, frame_rate=30,
                      plan=None, fill=None, fits=None):
    """Fit one scene's footage to its duration: slow, then fill clip, then hold; never loop."""
    plan = plan or scene_fill_plan(duration)
    inputs = ["-i", str(source)]
    fill_input = None
    if fill is not None and plan["fill_seconds"] > 0:
        inputs += ["-i", str(fill)]
        fill_input = 1
    # Conform every scene to one rate here so the concat pass can copy streams.
    graph = scene_graph(plan, fits or {}, resolution, frame_rate, fill_input, target="video")
    return inputs + ["-filter_complex", graph, "-map", "[video]", "-t", str(duration),
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(destination)]


def photo_command(source, destination, duration, resolution, frame_rate, index):
    width, height = resolution
    wide, tall = width * 3 // 2, height * 3 // 2
    motion = index % 4
    # Linear in on/(R·D), so the whole motion spans the scene whatever its length.
    progress = f"min(on/({frame_rate}*{duration}),1)"
    if motion == 1:
        zoom, x = f"1+0.12*{progress}", "iw/2-(iw/zoom/2)"
    elif motion == 2:
        zoom, x = f"1.12-0.12*{progress}", "iw/2-(iw/zoom/2)"
    elif motion == 3:
        zoom, x = "1.12", f"(iw-iw/zoom)*{progress}"
    else:
        zoom, x = "1.12", f"(iw-iw/zoom)*(1-{progress})"
    y = "ih/2-(ih/zoom/2)"
    filters = (f"scale={wide}:{tall}:force_original_aspect_ratio=increase,crop={wide}:{tall},"
               f"zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s={width}x{height}:fps={frame_rate},setsar=1")
    return ["-loop", "1", "-framerate", str(frame_rate), "-i", str(source), "-t", str(duration),
        "-vf", filters, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", str(destination)]


def card_text(narration):
    text = unicodedata.normalize("NFC", str(narration))
    text = re.sub(r"[{}\\]", "", text).replace("\n", " ")
    text = re.split(r"(?<=[.!?।])\s*", text.strip(), maxsplit=1)[0]
    if len(text) <= 60:
        return text
    prefix = text[:57]
    if " " in prefix:
        prefix = prefix.rsplit(" ", 1)[0]
    return prefix.rstrip() + "…"


def _ass_colour(hex_colour):
    value = hex_colour.lstrip("#")
    return f"&H00{value[4:6]}{value[2:4]}{value[0:2]}"


def write_card_ass(path, narration, settings):
    width, height = settings.resolution
    text = _ass_escape(card_text(narration))
    font_size = max(1, round(height * 0.055))
    alignment, margin_v = ((8, round(height * 0.2)) if
        settings.subtitles_enabled and settings.sub_position == "middle" else (5, 0))
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {width}\nPlayResY: {height}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{caption_font(settings)},{font_size},{_ass_colour(settings.card_text_color)},"
        "&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,0,0,"
        f"{alignment},{round(width * 0.1)},{round(width * 0.1)},{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        f"Dialogue: 0,0:00:00.00,99:59:59.00,Default,,0,0,0,,{{\\fad(400,0)}}{text}\n"
    )
    atomic_write(path, header)


def card_command(destination, duration, settings, index):
    width, height = settings.resolution
    colour = "0x" + settings.card_background[1:]
    return ["-f", "lavfi", "-i", f"color=c={colour}:s={width}x{height}:r={settings.frame_rate}:d={duration}",
        "-vf", f"subtitles=render/card_{index:02d}.ass:fontsdir=render/fonts", "-an", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(destination)]


def plan_scene(workspace, index, duration, record, settings):
    """Decide fill and framing for one scene from the measured footage."""
    main = workspace.clip(index)
    length, width, height = clip_info(main)
    fill_path = workspace.path(f"clips/fill_{index:02d}.mp4")
    fill = fill_path if isinstance(record, dict) and record.get("fill") and fill_path.is_file() else None
    fill_length, fill_width, fill_height = clip_info(fill) if fill is not None else (None, None, None)
    still = isinstance(record, dict) and record.get("provider") == "unsplash"
    if isinstance(record, dict) and record.get("provider") == "user":
        # The creator's own clip is never slowed or filled with stock footage.
        plan, fill = hold_plan(duration, length), None
    else:
        plan = scene_fill_plan(duration, length, fill_length, still=still)
    canvas = settings.resolution
    fits = {"main": choose_fit(settings.frame_fit, width, height, *canvas)}
    if fill is not None and plan["fill_seconds"] > 0:
        fits["fill"] = choose_fit(settings.frame_fit, fill_width, fill_height, *canvas)
    else:
        fill = None
    return {**plan, "scene": index, "fits": fits}, fill


def concat_command(list_path, destination):
    return ["-f", "concat", "-safe", "0", "-i", str(list_path), "-c", "copy", str(destination)]


def concat_scenes(workspace, paths, destination):
    listing = workspace.path("render/scenes.txt")
    # All files are in render/ and names are generated, so no user path enters the demuxer syntax.
    atomic_write(listing, "".join(f"file '{Path(p).name}'\n" for p in paths))
    with atomic_output(destination) as temporary:
        run_ffmpeg(concat_command("render/scenes.txt", temporary), cwd=workspace.root)


def select_bgm(directory, specified=None, disabled=False):
    if disabled:
        return None
    if specified:
        path = Path(specified).resolve()
        if not path.is_file():
            raise ValueError(f"BGM file does not exist: {path}")
        return path
    tracks = [p.resolve() for p in Path(directory).glob("*")
              if p.is_file() and p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}]
    if not tracks:
        logger.warning("No BGM available; rendering without background music")
        return None
    return random.choice(tracks)


def caption_font(settings):
    font = settings.subtitle_font
    if not re.fullmatch(r"[\w .-]+", font, flags=re.UNICODE):
        raise ValueError("SUB_FONT contains unsupported filter characters; use the font's family name")
    return font


def caption_font_size(settings):
    return SUB_SIZES.get(settings.sub_size, settings.sub_font_size)


def caption_text_color(settings):
    if settings.sub_text_color:
        return SUB_TEXT_COLORS[settings.sub_text_color]
    if not re.fullmatch(r"&H[0-9a-fA-F]{6,8}&?", settings.sub_color):
        raise ValueError("SUB_COLOR must be an ASS colour such as &H00FFFFFF")
    return settings.sub_color


def caption_alignment(settings):
    return {"bottom": (2, SUB_MARGIN_V), "middle": (5, 0), "top": (8, SUB_MARGIN_V)}[
        settings.sub_position
    ]


def caption_force_style(settings, style=None):
    """Build the libass force_style shared by API, CLI and .env settings."""
    selected = style or settings.sub_style
    parts = [
        f"FontName={caption_font(settings)}",
        f"FontSize={caption_font_size(settings)}",
        f"PrimaryColour={caption_text_color(settings)}",
    ]
    if selected == "box":
        parts += ["BorderStyle=3", "Outline=6", "BackColour=&H80000000"]
    else:
        parts += [f"Outline={SUB_OUTLINE}"]
    alignment, margin = caption_alignment(settings)
    parts += [f"Alignment={alignment}", f"MarginV={margin}"]
    return ",".join(parts)


def subtitle_filter(settings, style=None):
    selected = style or settings.sub_style
    caption_font(settings)
    if selected == "highlight":
        return "ass=render/subs.ass:fontsdir=render/fonts"
    return (
        f"subtitles=render/subs.srt:force_style='{caption_force_style(settings, selected)}'"
        ":fontsdir=render/fonts"
    )


def _ass_time(seconds):
    centis = max(0, int(seconds * 100 + 0.5))
    hours, centis = divmod(centis, 360_000)
    minutes, centis = divmod(centis, 6_000)
    seconds, centis = divmod(centis, 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centis:02d}"


def _ass_escape(text):
    return str(text).replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _highlight_events(cue, color):
    tokens = [token for token in cue.tokens if token[2] > token[1]]
    if not tokens:
        return [(cue.start, cue.end, _ass_escape(cue.text))]
    words = [_ass_escape(token[0]) for token in tokens]
    plain = " ".join(words)
    events = []
    cursor = max(0.0, cue.start)
    for index, (_, start, end) in enumerate(tokens):
        start, end = max(start, cue.start), min(end, cue.end)
        if start > cursor:
            events.append((cursor, start, plain))
        if end > start:
            marked = list(words)
            marked[index] = f"{{\\c{color}&}}{marked[index]}{{\\c}}"
            events.append((start, end, " ".join(marked)))
        cursor = max(cursor, end)
    if cursor < cue.end:
        events.append((cursor, cue.end, plain))
    return events


def write_highlight_ass(path, cues, settings):
    """Write an ASS file whose active word changes to the highlight colour."""
    width, height = settings.resolution
    play_res_y = 288
    play_res_x = max(1, round(play_res_y * width / height))
    alignment, margin = caption_alignment(settings)
    color = SUB_HIGHLIGHT_COLORS[settings.sub_highlight_color]
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_res_x}\n"
        f"PlayResY: {play_res_y}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{caption_font(settings)},{caption_font_size(settings)},"
        f"{caption_text_color(settings)},&H000000FF,&H00000000,&H80000000,"
        f"0,0,0,0,100,100,0,0,1,{SUB_OUTLINE},0,{alignment},10,10,{margin},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = []
    for cue in cues:
        for start, end, text in _highlight_events(cue, color):
            if end > start:
                lines.append(
                    f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{text}"
                )
    atomic_write(path, header + "\n".join(lines) + ("\n" if lines else ""))


def mix_command(video, voiceover, bgm, destination, duration, settings, subtitle_style=None, clip_bed=None):
    narration = settings.voiceover_enabled
    if narration and voiceover is None:
        raise ValueError("Voiceover input is required when voiceover is enabled")

    args = ["-i", str(video)]
    next_input = 1
    voice = None
    if narration:
        args += ["-i", str(voiceover)]
        voice, next_input = "1:a", 2
    music = None
    if bgm:
        args += ["-stream_loop", "-1", "-i", str(bgm)]
        music, next_input = f"{next_input}:a", next_input + 1
    graph = ""
    if clip_bed:
        # The creator's kept clip sound plays under the narration, ducked like music.
        args += ["-i", str(clip_bed)]
        bed = f"{next_input}:a"
        if voice:
            from .custom_media import clip_bed_graph
            graph, voice = clip_bed_graph(voice, bed, settings.clip_audio_volume), "voicebed"
        else:
            graph, voice = f"[{bed}]volume={settings.clip_audio_volume}[bedonly];", "bedonly"

    if voice and music:
        graph += (f"[{voice}]asplit=2[voice][side];[{music}]volume={settings.bgm_volume}[music];"
                  f"[music][side]sidechaincompress=threshold={DUCK_THRESHOLD}:ratio={DUCK_RATIO}:"
                  f"attack={DUCK_ATTACK_MS}:release={DUCK_RELEASE_MS}[ducked];"
                  "[voice][ducked]amix=inputs=2:duration=first:normalize=0[audio];")
    elif voice:
        graph += f"[{voice}]anull[audio];"
    elif music:
        graph += f"[{music}]volume={settings.bgm_volume}[audio];"
    has_audio = bool(voice or music)

    burn = settings.subtitles_enabled and settings.burn_subtitles
    graph += f"[0:v]{subtitle_filter(settings, subtitle_style) if burn else 'null'}[video]"
    args += ["-filter_complex", graph, "-map", "[video]"]
    if has_audio:
        args += ["-map", "[audio]"]
    args += ["-t", str(duration), "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(settings.frame_rate)]
    if has_audio:
        args += ["-c:a", "aac", "-b:a", "192k"]
    else:
        args += ["-an"]
    return args + ["-movflags", "+faststart", str(destination)]


def workspace_fingerprint(settings, workspace):
    """The render fingerprint plus this workspace's creator media; equal to render_fingerprint without it."""
    from .custom_media import creator_fingerprint
    return {**render_fingerprint(settings), **creator_fingerprint(workspace, settings)}


def render_fingerprint(settings):
    from .stock_search import broll_settings
    broll = broll_settings(settings)
    return {
        **({"effects_mode": "subtle", "effects_version": 1, "effects_font": settings.subtitle_font}
           if settings.effects_mode == "subtle" else {}),
        # Omitted for crop so renders made before framing options still match.
        **({"frame_fit": settings.frame_fit, "fill_version": 1} if settings.frame_fit != "crop" else {}),
        # Same values and shape as before the shared definition, so finished renders still match.
        "stock_search":broll["search"],
        "visual_fallbacks":{
            **broll["visual_fallbacks"],
            "card_background":settings.card_background,
            "card_text_color":settings.card_text_color,
            "providers":broll["providers"],
        },
        "ai_generation":broll["ai_generation"],
        "voiceover_enabled": settings.voiceover_enabled,
        "narration": narration_options(settings) if settings.voiceover_enabled else None,
        "captions": caption_options(settings) if settings.subtitles_enabled else None,
        "subtitles_enabled": settings.subtitles_enabled,
        "target_duration": None if settings.voiceover_enabled else settings.target_duration,
        "video_format": settings.video_format,
        "output_resolution": settings.output_resolution,
        "frame_rate": settings.frame_rate,
        "bgm_disabled": settings.bgm_disabled,
        "bgm_file": settings.bgm_file or None,
        "bgm_volume": settings.bgm_volume,
        "subtitle_style": {
            "font": settings.subtitle_font,
            "font_size": settings.sub_font_size,
            "color": settings.sub_color,
            "style": settings.sub_style,
            "position": settings.sub_position,
            "size": settings.sub_size or None,
            "text_color": settings.sub_text_color or None,
            "highlight_color": settings.sub_highlight_color,
            "words": settings.sub_max_words,
            "burn": settings.burn_subtitles,
        } if settings.subtitles_enabled else None,
    }


def saved_words(workspace):
    try:
        payload = read_json(workspace.words)
    except (OSError, ValueError, UnicodeError):
        return None
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("max_words"), int)
        or not isinstance(payload.get("words"), list)
    ):
        return None
    return payload


def prepare_captions(workspace, settings, audio_duration):
    """Prepare the render captions and return the effective style."""
    target = workspace.path("render/subs.srt")
    payload = saved_words(workspace)
    rebuild = settings.sub_style == "highlight"
    if payload is not None:
        rebuild = rebuild or settings.sub_max_words != payload["max_words"]
    elif settings.sub_max_words != 6:
        # A custom density needs word timings that this workspace does not have.
        rebuild = True

    style = settings.sub_style
    if rebuild and payload is None:
        logger.warning(
            "Word timestamps are missing in %s; using outline captions from subtitles.srt",
            workspace.words,
        )
        style = "outline"
        atomic_write(target, workspace.subtitles.read_text(encoding="utf-8"))
    elif rebuild:
        cues = chunk_words(
            payload["words"], max_words=settings.sub_max_words, audio_duration=audio_duration
        )
        if not cues:
            raise ValueError("Saved word timestamps produced no usable captions")
        write_srt(target, cues)
        if style == "highlight":
            write_highlight_ass(workspace.path("render/subs.ass"), cues, settings)
    else:
        atomic_write(target, workspace.subtitles.read_text(encoding="utf-8"))
    return style


def build_render_timeline(script, settings, workspace, bgm_dir, records, durations, plans,
                          voiceover, bgm, caption_style):
    """Persist the render's selected media, fill plan, audio and caption inputs."""
    from .effects import selected_cutaway, write_key_text

    sources = read_json(workspace.sources)
    scenes, media = [], []
    start = 0.0
    for index, duration in enumerate(durations, 1):
        record = next((item for item in records
                       if isinstance(item, dict) and item.get("scene_index") == index), {})
        kind, visual_path = workspace.visual(index)
        plan = plans[index - 1]
        if kind == "video":
            media.append(visual_path)
            layers = [{"kind": "video", "file": visual_path.relative_to(workspace.root).as_posix(),
                       "source": {"scene_index": index, "role": "main"}, "in": 0.0,
                       "out": round(plan["main_seconds"] * plan["speed"], 6),
                       "speed": plan["speed"], "fit": plan.get("fits", {}).get("main", "crop")}]
            fill = workspace.path(f"clips/fill_{index:02d}.mp4")
            if plan["fill_seconds"] > 0 and fill.is_file():
                media.append(fill)
                layers.append({"kind": "video", "file": fill.relative_to(workspace.root).as_posix(),
                               "source": {"scene_index": index, "role": "fill"}, "in": 0.0,
                               "out": plan["fill_seconds"], "speed": 1.0,
                               "fit": plan.get("fits", {}).get("fill", "crop")})
        elif kind == "photo":
            media.append(visual_path)
            layers = [{"kind": "photo", "file": visual_path.relative_to(workspace.root).as_posix(),
                       "source": {"scene_index": index, "role": "main"}, "in": 0.0,
                       "out": float(duration), "speed": 1.0, "fit": "crop"}]
        else:
            layers = [{"kind": "card", "file": None,
                       "source": {"scene_index": index, "role": "main"}, "in": 0.0,
                       "out": float(duration), "speed": 1.0, "fit": "crop"}]
        cutaway = None
        key_text = None
        motion, fade_in, fade_out = "none", 0.0, 0.0
        if settings.effects_mode == "subtle" and kind == "video":
            cutaway_path_value = selected_cutaway(workspace, index)
            if cutaway_path_value is not None and duration >= 4:
                media.append(cutaway_path_value)
                cutaway = {"file": cutaway_path_value.relative_to(workspace.root).as_posix(),
                           "start": round(duration * .5, 6), "duration": round(min(1.6, duration * .3), 6)}
            key_text = write_key_text(script["scenes"][index - 1], index, duration, settings, workspace)
            if key_text:
                media.append(workspace.path(key_text))
            motion = ("zoom-in", "zoom-out", "pan-left", "pan-right")[(index - 1) % 4]
            fade_in = fade_out = round(min(.18, duration / 4), 6)
        scenes.append({"index": index, "start": round(start, 6), "duration": float(duration),
                       "layers": layers, "hold": plan["hold_seconds"],
                       "effects": {"motion": motion, "fade_in": fade_in, "fade_out": fade_out,
                                   "cutaway": cutaway, "key_text": key_text}})
        start += float(duration)
    voice_path = None
    if settings.voiceover_enabled:
        voice_path = voiceover.relative_to(workspace.root).as_posix()
        media.append(voiceover)
    music = {"track": Path(bgm).name, "volume": settings.bgm_volume,
             "ducking": bool(settings.voiceover_enabled)} if bgm else None
    captions = None
    if settings.subtitles_enabled:
        caption_file = workspace.path("render/subs.ass" if caption_style == "highlight" else "render/subs.srt")
        captions = {"file": caption_file.relative_to(workspace.root).as_posix(),
                    "style": caption_style or "outline", "burn": bool(settings.burn_subtitles)}
        media.append(caption_file)
    if bgm:
        media.append(bgm)
    inputs = {"render": workspace_fingerprint(settings, workspace),
              "sources": sources, "durations": durations}
    selected = {}

    def builder():
        selected["manifest"] = {
            "version": 1, "inputs": "0" * 64,
            "canvas": {"width": settings.resolution[0], "height": settings.resolution[1],
                       "fps": settings.frame_rate, "format": settings.video_format},
            "duration": round(start, 6), "scenes": scenes,
            "audio": {"voiceover": voice_path, "music": music}, "captions": captions,
        }
        return selected["manifest"]

    manifest, _ = build_or_reuse(workspace.timeline, inputs, builder, workspace.root, bgm_dir,
                                 media, workspace.path("render/media_hashes.json"))
    write_json(workspace.path("render/fill_plan.json"), plans)
    return manifest


def render_video(script, settings, workspace, output_dir, bgm_dir, fonts_dir):
    if not ffmpeg_available():
        raise RuntimeError("FFmpeg must be installed and available on PATH")
    durations = read_json(workspace.durations)
    if len(durations) != len(script["scenes"]):
        raise ValueError("Scene durations do not match script scene count")
    workspace.path("render").mkdir(exist_ok=True)
    # A report always describes the current video; a failed re-render leaves none.
    workspace.path("qa.json").unlink(missing_ok=True)
    try:
        records = read_json(workspace.sources)
    except (OSError, ValueError):
        records = []
    records = records if isinstance(records, list) else []
    needs_card_font = any(isinstance(record, dict) and record.get("kind") == "card" for record in records)
    if settings.effects_mode == "subtle" or needs_card_font:
        font_copy = workspace.path("render/fonts")
        font_copy.mkdir(exist_ok=True)
        for font in Path(fonts_dir).glob("*"):
            if font.is_file() and font.suffix.lower() in (".ttf", ".otf", ".ttc"):
                shutil.copy2(font, font_copy / font.name)
    fitted, plans = [], []
    for index, duration in enumerate(durations, 1):
        if not isinstance(duration, (float, int)) or duration <= 0:
            raise ValueError(f"Invalid duration for scene {index}")
        record = next((item for item in records
                       if isinstance(item, dict) and item.get("scene_index") == index), {})
        kind, source = workspace.visual(index)
        if kind == "video":
            plan, fill = plan_scene(workspace, index, duration, record, settings)
        else:
            plan = {"scene":index, "duration":round(float(duration),6), "speed":1.0,
                    "main_seconds":round(float(duration),6), "fill_seconds":0.0,
                    "hold_seconds":0.0, "still":True, "fits":{}}
            fill = None
        plans.append(plan)
        if plan["hold_seconds"] > 0 and not plan["still"]:
            logger.info("Scene %s footage is %.2fs short; holding its last frame", index, plan["hold_seconds"])
        path = workspace.path(f"render/scene_{index:02d}.mp4")
        with atomic_output(path) as temporary:
            if kind == "card":
                if settings.effects_mode == "subtle":
                    logger.info("Scene %s text card uses its built-in fade and is not given a cutaway", index)
                write_card_ass(workspace.path(f"render/card_{index:02d}.ass"),
                               script["scenes"][index-1].get("narration", ""), settings)
                command = card_command(temporary, duration, settings, index)
            elif kind == "photo":
                if settings.effects_mode == "subtle":
                    logger.info("Scene %s photo uses its Ken Burns motion; key text/cutaways are skipped", index)
                command = photo_command(source, temporary, duration, settings.resolution,
                                        settings.frame_rate, index)
            elif settings.effects_mode == "subtle":
                from .effects import scene_command, selected_cutaway, write_key_text
                text_file = write_key_text(script["scenes"][index-1], index, duration, settings, workspace)
                command = scene_command(source, selected_cutaway(workspace, index),
                                        temporary, duration, settings, index, text_file,
                                        plan=plan, fill=fill, fits=plan["fits"])
            else:
                command = normalise_command(source, temporary, duration,
                                            settings.resolution, settings.frame_rate,
                                            plan=plan, fill=fill, fits=plan["fits"])
            run_ffmpeg(command, cwd=workspace.root)
        fitted.append(path)
    write_json(workspace.path("render/fill_plan.json"), plans)
    video = workspace.path("render/video_noaudio.mp4")
    concat_scenes(workspace, fitted, video)
    if settings.voiceover_enabled:
        voiceover, duration = workspace.voiceover, probe_duration(workspace.voiceover)
    else:
        voiceover, duration = None, sum(durations)
    caption_style = None
    if settings.subtitles_enabled:
        caption_style = prepare_captions(workspace, settings, duration)
        if settings.burn_subtitles:
            font_copy = workspace.path("render/fonts")
            font_copy.mkdir(exist_ok=True)
            for font in Path(fonts_dir).glob("*"):
                if font.is_file() and font.suffix.lower() in (".ttf", ".otf", ".ttc"):
                    shutil.copy2(font, font_copy / font.name)
    bgm = select_bgm(bgm_dir, settings.bgm_file, settings.bgm_disabled)
    manifest = build_render_timeline(script, settings, workspace, bgm_dir, records, durations,
                                     plans, voiceover, bgm, caption_style)
    if manifest["audio"]["music"] is None:
        bgm = None
    else:
        bgm = Path(bgm_dir) / manifest["audio"]["music"]["track"]
    from .custom_media import build_clip_bed, load_manifest
    clip_bed = build_clip_bed(workspace, durations, load_manifest(workspace))
    output = workspace.output_path(output_dir)
    with atomic_output(output) as temporary:
        run_ffmpeg(
            mix_command(video, voiceover, bgm, temporary, duration, settings, caption_style, clip_bed),
            cwd=workspace.root,
        )
    if settings.subtitles_enabled:
        atomic_write(
            workspace.output_srt(output_dir),
            workspace.path("render/subs.srt").read_text(encoding="utf-8"),
        )
    from .qa import run_quality_checks
    # Measurements only: run_quality_checks never raises, so QA cannot fail the render.
    run_quality_checks(workspace, output, duration, has_audio=bool(settings.voiceover_enabled or bgm),
                       narration=settings.voiceover_enabled,
                       captions_path=workspace.path("render/subs.srt") if settings.subtitles_enabled else None)
    workspace.set_render_fingerprint(workspace_fingerprint(settings, workspace))
    return output
