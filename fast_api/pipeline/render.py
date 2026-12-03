"""Three-pass FFmpeg render: fit scenes, concatenate, mix and caption."""
import logging
from pathlib import Path
import random
import re
import shutil

from .media import ffmpeg_available, probe_duration, run_ffmpeg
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


def subtitle_filter(settings):
    # ASS uses commas as style separators and FFmpeg uses quotes/colons as syntax.
    font = settings.subtitle_font
    if not re.fullmatch(r"[\w .-]+", font, flags=re.UNICODE):
        raise ValueError("SUB_FONT contains unsupported filter characters; use the font's family name")
    if not re.fullmatch(r"&H[0-9a-fA-F]{6,8}&?", settings.sub_color):
        raise ValueError("SUB_COLOR must be an ASS colour such as &H00FFFFFF")
    style = (f"FontName={font},FontSize={settings.sub_font_size},"
             f"PrimaryColour={settings.sub_color},Outline={SUB_OUTLINE},Alignment=2,MarginV={SUB_MARGIN_V}")
    return f"subtitles=render/subs.srt:force_style='{style}':fontsdir=render/fonts"


def mix_command(video, voiceover, bgm, destination, duration, settings):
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

    graph += f"[0:v]{subtitle_filter(settings) if settings.subtitles_enabled else 'null'}[video]"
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
        } if settings.subtitles_enabled else None,
    }


def render_video(script, settings, workspace, output_dir, bgm_dir, fonts_dir):
    if not ffmpeg_available():
        raise RuntimeError("FFmpeg must be installed and available on PATH")
    durations = read_json(workspace.durations)
    if len(durations) != len(script["scenes"]):
        raise ValueError("Scene durations do not match script scene count")
    workspace.path("render").mkdir(exist_ok=True)
    fitted = []
    for index, duration in enumerate(durations, 1):
        if not isinstance(duration, (float, int)) or duration <= 0:
            raise ValueError(f"Invalid duration for scene {index}")
        path = workspace.path(f"render/scene_{index:02d}.mp4")
        with atomic_output(path) as temporary:
            run_ffmpeg(normalise_command(workspace.clip(index), temporary, duration, settings.resolution,
                                         settings.frame_rate), cwd=workspace.root)
        fitted.append(path)
    video = workspace.path("render/video_noaudio.mp4")
    concat_scenes(workspace, fitted, video)
    if settings.subtitles_enabled:
        atomic_write(workspace.path("render/subs.srt"), workspace.subtitles.read_text(encoding="utf-8"))
        font_copy = workspace.path("render/fonts")
        font_copy.mkdir(exist_ok=True)
        for font in Path(fonts_dir).glob("*"):
            if font.is_file() and font.suffix.lower() in (".ttf", ".otf", ".ttc"):
                shutil.copy2(font, font_copy / font.name)
    bgm = select_bgm(bgm_dir, settings.bgm_file, settings.bgm_disabled)
    output = workspace.output_path(output_dir)
    if settings.voiceover_enabled:
        voiceover, duration = workspace.voiceover, probe_duration(workspace.voiceover)
    else:
        voiceover, duration = None, sum(durations)
    with atomic_output(output) as temporary:
        run_ffmpeg(mix_command(video, voiceover, bgm, temporary, duration, settings), cwd=workspace.root)
    workspace.set_render_fingerprint(render_fingerprint(settings))
    return output
