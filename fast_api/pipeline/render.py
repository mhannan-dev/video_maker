"""Three-pass FFmpeg render: fit scenes, concatenate, mix and caption."""
import logging
from pathlib import Path
import random
import re
import shutil

from .config import SUB_HIGHLIGHT_COLORS, SUB_SIZES, SUB_TEXT_COLORS
from .media import ffmpeg_available, probe_duration, run_ffmpeg
from .subtitles import chunk_words, write_srt
from .workspace import atomic_output, atomic_write, read_json
from .fingerprints import narration_options, caption_options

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


def normalise_command(source, destination, duration, resolution, frame_rate=30):
    width, height = resolution
    # Conform every scene to one rate here so the concat pass can copy streams.
    return ["-stream_loop", "-1", "-i", str(source), "-t", str(duration), "-vf",
        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={frame_rate},setsar=1",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(destination)]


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


def mix_command(video, voiceover, bgm, destination, duration, settings, subtitle_style=None):
    narration = settings.voiceover_enabled
    if narration and voiceover is None:
        raise ValueError("Voiceover input is required when voiceover is enabled")

    args = ["-i", str(video)]
    if narration:
        args += ["-i", str(voiceover)]
    if bgm:
        args += ["-stream_loop", "-1", "-i", str(bgm)]

    if narration and bgm:
        graph = (f"[1:a]asplit=2[voice][side];[2:a]volume={settings.bgm_volume}[music];"
                 f"[music][side]sidechaincompress=threshold={DUCK_THRESHOLD}:ratio={DUCK_RATIO}:"
                 f"attack={DUCK_ATTACK_MS}:release={DUCK_RELEASE_MS}[ducked];"
                 "[voice][ducked]amix=inputs=2:duration=first:normalize=0[audio];")
    elif narration:
        graph = "[1:a]anull[audio];"
    elif bgm:
        graph = f"[1:a]volume={settings.bgm_volume}[audio];"
    else:
        graph = ""

    burn = settings.subtitles_enabled and settings.burn_subtitles
    graph += f"[0:v]{subtitle_filter(settings, subtitle_style) if burn else 'null'}[video]"
    args += ["-filter_complex", graph, "-map", "[video]"]
    if narration or bgm:
        args += ["-map", "[audio]"]
    args += ["-t", str(duration), "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(settings.frame_rate)]
    if narration or bgm:
        args += ["-c:a", "aac", "-b:a", "192k"]
    else:
        args += ["-an"]
    return args + ["-movflags", "+faststart", str(destination)]


def render_fingerprint(settings):
    from .stock_search import search_options
    return {
        **({"effects_mode": "subtle", "effects_version": 1, "effects_font": settings.subtitle_font}
           if settings.effects_mode == "subtle" else {}),
        "stock_search":search_options(settings),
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


def render_video(script, settings, workspace, output_dir, bgm_dir, fonts_dir):
    if not ffmpeg_available():
        raise RuntimeError("FFmpeg must be installed and available on PATH")
    durations = read_json(workspace.durations)
    if len(durations) != len(script["scenes"]):
        raise ValueError("Scene durations do not match script scene count")
    workspace.path("render").mkdir(exist_ok=True)
    if settings.effects_mode == "subtle":
        font_copy = workspace.path("render/fonts")
        font_copy.mkdir(exist_ok=True)
        for font in Path(fonts_dir).glob("*"):
            if font.is_file() and font.suffix.lower() in (".ttf", ".otf", ".ttc"):
                shutil.copy2(font, font_copy / font.name)
    fitted = []
    for index, duration in enumerate(durations, 1):
        if not isinstance(duration, (float, int)) or duration <= 0:
            raise ValueError(f"Invalid duration for scene {index}")
        path = workspace.path(f"render/scene_{index:02d}.mp4")
        with atomic_output(path) as temporary:
            if settings.effects_mode == "subtle":
                from .effects import scene_command, selected_cutaway, write_key_text
                text_file = write_key_text(script["scenes"][index-1], index, duration, settings, workspace)
                command = scene_command(workspace.clip(index), selected_cutaway(workspace, index),
                                        temporary, duration, settings, index, text_file)
            else:
                command = normalise_command(workspace.clip(index), temporary, duration,
                                            settings.resolution, settings.frame_rate)
            run_ffmpeg(command, cwd=workspace.root)
        fitted.append(path)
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
    output = workspace.output_path(output_dir)
    with atomic_output(output) as temporary:
        run_ffmpeg(
            mix_command(video, voiceover, bgm, temporary, duration, settings, caption_style),
            cwd=workspace.root,
        )
    if settings.subtitles_enabled:
        atomic_write(
            workspace.output_srt(output_dir),
            workspace.path("render/subs.srt").read_text(encoding="utf-8"),
        )
    workspace.set_render_fingerprint(render_fingerprint(settings))
    return output
