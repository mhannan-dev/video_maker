"""CLI, aggregated preflight diagnostics, and sequential stage orchestration."""
import argparse
import logging
from pathlib import Path
import shutil
import sys

from .broll import source_broll
from .config import (
    CANVAS_FORMATS,
    FRAME_FITS,
    FRAME_RATES,
    SUB_HIGHLIGHT_COLORS,
    SUB_POSITIONS,
    SUB_SIZES,
    SUB_STYLES,
    SUB_TEXT_COLORS,
    SecretFilter,
    Settings,
    redact,
)
from .dedupe import HistoryError, read_history
from .custom_media import load_script_file, parse_scene_clip, prepare_cli_workspace
from .daily_logging import configure_daily_logging
from .media import ffmpeg_available, ffprobe_available, has_subtitles_filter
from .paths import PROJECT_ROOT
from .render import render_fingerprint, render_video, workspace_fingerprint
from .stock_search import broll_settings
from .retention import prune_workspaces
from .script_gen import generate_script
from .subtitles import transcribe
from .timing import write_non_narrated_durations
from .tts import voiceover
from .workspace import Workspace, read_json
from .workspace import write_json
from .fingerprints import narration_options, caption_options, speech_inputs, caption_inputs
from .languages import resolve
from .fonts import has_bengali_glyph

logger = logging.getLogger(__name__)
STEPS = ("script", "broll", "voiceover", "subtitles", "render")


def caption_words(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("subtitle words must be an integer from 1 to 8") from None
    if not 1 <= number <= 8:
        raise argparse.ArgumentTypeError("subtitle words must be between 1 and 8")
    return number


def parser():
    result = argparse.ArgumentParser(description="Turn a topic into a narrated, captioned faceless video.")
    result.add_argument("topic", nargs="?")
    result.add_argument("--duration", type=float, help="Target narration duration in seconds")
    result.add_argument("--format", choices=tuple(CANVAS_FORMATS))
    result.add_argument("--resolution", choices=("720p", "1080p", "1440p"),
                        help="Output resolution (default: 1080p)")
    result.add_argument("--fps", type=int, choices=FRAME_RATES, dest="frame_rate",
                        help="Output frame rate (default: FRAME_RATE or 30)")
    result.add_argument("--tts-provider", choices=("edge", "elevenlabs"), help="Voiceover engine")
    result.add_argument("--voice")
    result.add_argument("--elevenlabs-voice", help="ElevenLabs voice ID")
    result.add_argument("--language")
    result.add_argument("--effects", choices=("off", "subtle"), dest="effects_mode",
                        help="Automatic editorial effects (default: EFFECTS_MODE or off)")
    result.add_argument("--frame-fit", choices=FRAME_FITS, dest="frame_fit",
                        help="Framing for footage that doesn't match the canvas (default: FRAME_FIT or auto)")
    result.add_argument("--stock-search-mode", choices=("standard","intelligent"))
    result.add_argument("--stock-search-model")
    result.add_argument("--stock-max-queries", type=int)
    result.add_argument("--stock-max-candidates", type=int)
    result.add_argument("--stock-min-short-side", type=int)
    result.add_argument("--visual-generation-mode", choices=("off", "image", "video"))
    narration = result.add_mutually_exclusive_group()
    narration.add_argument("--voiceover", action="store_true", dest="voiceover_enabled", default=None,
                           help="Render with narration")
    narration.add_argument("--no-voiceover", action="store_false", dest="voiceover_enabled",
                           help="Render without narration")
    music = result.add_mutually_exclusive_group()
    music.add_argument("--bgm", type=Path, help="Specific licensed music file")
    music.add_argument("--no-bgm", action="store_true", default=None, help="Render without background music")
    music.add_argument("--random-bgm", action="store_true", default=None, help="Choose music from the library, overriding installation music settings")
    captions = result.add_mutually_exclusive_group()
    captions.add_argument("--subtitles", action="store_true", dest="subtitles_enabled", default=None)
    captions.add_argument("--no-subtitles", action="store_false", dest="subtitles_enabled", default=None, help="Skip transcription and render without subtitles")
    result.add_argument("--subtitle-style", choices=tuple(SUB_STYLES),
                        help="Caption style (default: SUB_STYLE or outline)")
    result.add_argument("--subtitle-position", choices=tuple(SUB_POSITIONS),
                        help="Caption position (default: SUB_POSITION or bottom)")
    result.add_argument("--subtitle-size", choices=tuple(SUB_SIZES),
                        help="Caption size preset (overrides SUB_FONT_SIZE)")
    result.add_argument("--subtitle-color", choices=tuple(SUB_TEXT_COLORS),
                        dest="sub_text_color", help="Caption text colour preset")
    result.add_argument("--subtitle-highlight-color", choices=tuple(SUB_HIGHLIGHT_COLORS),
                        help="Highlight colour for the highlight style")
    result.add_argument("--subtitle-words", type=caption_words,
                        help="Words per caption from 1 to 8 (overrides SUB_MAX_WORDS)")
    result.add_argument("--no-burn-subtitles", action="store_false", dest="burn_subtitles",
                        default=None, help="Deliver captions as an SRT without burning them into the video")
    own = result.add_argument_group("your own media")
    own.add_argument("--script-file", type=Path,
                     help="Your own script: a .json file {title, scenes:[{narration, visual_keyword}]} "
                          "or a text file that is split into scenes without changing its words")
    own.add_argument("--voice-recording", type=Path,
                     help="One recording of the whole script (.mp3, .wav, .m4a); replaces text-to-speech")
    own.add_argument("--scene-clip", action="append", default=[], metavar="N=PATH[:sound]",
                     help="Your clip for scene N (.mp4, .mov, .webm); add :sound to keep its sound. Repeatable")
    result.add_argument("--resume", type=Path, help="Reuse a previous run workspace")
    result.add_argument("--history", type=Path,
                        help="Recent workspace history JSON used to avoid repeated footage")
    result.add_argument("--cleanup", action="store_true", help="Remove intermediates after success")
    return result


def settings_overrides(args):
    return {"target_duration": args.duration, "video_format": args.format,
            "effects_mode": args.effects_mode, "frame_fit": args.frame_fit,
            "stock_search_mode":args.stock_search_mode, "stock_search_model":args.stock_search_model,
            "stock_max_queries":args.stock_max_queries, "stock_max_candidates":args.stock_max_candidates,
            "stock_min_short_side":args.stock_min_short_side,
            "visual_generation_mode":args.visual_generation_mode,
            "output_resolution": args.resolution, "frame_rate": args.frame_rate,
            "tts_provider": args.tts_provider,
            "tts_voice": args.voice, "elevenlabs_voice_id": args.elevenlabs_voice,
            "language": args.language,
            "voiceover_enabled": args.voiceover_enabled,
            "bgm_file": str(args.bgm.resolve()) if args.bgm else ("" if args.random_bgm else None),
            "bgm_disabled": False if args.bgm or args.random_bgm else args.no_bgm,
            "subtitles_enabled": args.subtitles_enabled,
            "sub_style": args.subtitle_style,
            "sub_position": args.subtitle_position,
            "sub_size": args.subtitle_size,
            "sub_text_color": args.sub_text_color,
            "sub_highlight_color": args.subtitle_highlight_color,
            "sub_max_words": args.subtitle_words,
            "burn_subtitles": args.burn_subtitles}


def preflight(settings, workspace=None, resume=False, output_dir=None, project_root=None):
    problems = []
    def needed(step):
        return not (
            resume
            and workspace is not None
            and workspace.done(step, output_dir, render_options=workspace_fingerprint(settings, workspace),
                                broll_options=broll_settings(settings))
        )
    if needed("script") and not settings.deepseek_api_key:
        problems.append("DEEPSEEK_API_KEY is required")
    # Commons and Internet Archive are public providers and require no API key.
    has_stock_provider = True
    generation_available = (settings.visual_generation_mode != "off" and bool(settings.replicate_api_token))
    from .custom_media import creator_status
    clips_cover_script, recorded_voice = creator_status(workspace)
    if (needed("broll") and not has_stock_provider and not settings.fallback_cards and not generation_available
            and not clips_cover_script):
        problems.append("PEXELS_API_KEY, PIXABAY_API_KEY or UNSPLASH_ACCESS_KEY is required")
    if needed("broll") and settings.stock_search_mode == "intelligent" and has_stock_provider:
        from .stock_embeddings import embedding_ready
        if not settings.deepseek_api_key:
            problems.append("DEEPSEEK_API_KEY is required for intelligent stock search")
        if not embedding_ready(PROJECT_ROOT):
            problems.append("Intelligent search needs local embeddings: install fast_api/requirements-search.txt "
                            "and run python -m pipeline.stock_embeddings --prepare from fast_api/")
    from .local_tts import fallback_status
    local_tts_available = any(item["ready"] for item in fallback_status(settings))
    if (
        settings.voiceover_enabled
        and not recorded_voice
        and needed("voiceover")
        and settings.tts_provider == "elevenlabs"
        and not settings.elevenlabs_api_key
        and not local_tts_available
    ):
        problems.append("ELEVENLABS_API_KEY is required when TTS_PROVIDER=elevenlabs")
    if (settings.voiceover_enabled and not recorded_voice and needed("voiceover")
            and settings.tts_provider == "edge" and not local_tts_available):
        language = resolve(settings.language)
        voice_locale = settings.tts_voice.split("-", 1)[0].casefold()
        if voice_locale != language.code:
            problems.append(
                f"TTS_VOICE {settings.tts_voice!r} does not match language {language.code}"
            )
    if not ffmpeg_available():
        problems.append("FFmpeg must be installed and available on PATH")
    elif (settings.subtitles_enabled or settings.effects_mode == "subtle" or settings.fallback_cards) and not has_subtitles_filter():
        problems.append("FFmpeg must include the subtitles filter (libass) for captions, text cards, or subtle effects")
    if settings.language == "bn" and (settings.subtitles_enabled or settings.effects_mode == "subtle" or settings.fallback_cards):
        root = Path(project_root) if project_root is not None else (
            workspace.root.parents[2] if workspace is not None else PROJECT_ROOT
        )
        if not has_bengali_glyph(root / "assets/fonts"):
            problems.append(
                "Bangla subtitles require a font containing Bengali glyph U+0995 (ক) "
                "in assets/fonts/"
            )
    if not ffprobe_available():
        problems.append("ffprobe must be installed and available on PATH")
    if not settings.bgm_disabled and settings.bgm_file and not Path(settings.bgm_file).is_file():
        problems.append(f"BGM file does not exist: {settings.bgm_file}")
    elif (not settings.bgm_disabled and settings.bgm_file and project_root is not None
          and Path(settings.bgm_file).resolve().parent != (Path(project_root) / "assets/bgm").resolve()):
        # The render timeline records music by name inside the library.
        problems.append(f"Put the music file in assets/bgm first: {settings.bgm_file}")
    if problems:
        raise RuntimeError("Preflight failed:\n- " + "\n- ".join(problems))


def cleanup_workspace(workspace, temp_base):
    # Resolve and verify the exact target before recursively deleting intermediates.
    target, base = workspace.root.resolve(), Path(temp_base).resolve()
    if target == base or target.parent != base:
        raise ValueError("Cleanup is restricted to a run directly inside this project's assets/temp/")
    shutil.rmtree(target)


def run_pipeline(topic, settings, workspace, project_root, resume=False, cleanup=False, stages=None,
                 history=None):
    project_root = Path(project_root).resolve()
    output_dir = project_root / "output"
    render_options = workspace_fingerprint(settings, workspace)
    if stages is None:
        broll_stage = (lambda: source_broll(read_json(workspace.script), settings, workspace)
                       if history is None else
                       lambda: source_broll(read_json(workspace.script), settings, workspace, history=history))
        stages = {
            "script": lambda: generate_script(topic, settings, workspace),
            "broll": broll_stage,
            "voiceover": lambda: voiceover(read_json(workspace.script), settings, workspace),
            "subtitles": lambda: transcribe(settings, workspace),
            "render": lambda: render_video(read_json(workspace.script), settings, workspace,
                output_dir, project_root / "assets/bgm", project_root / "assets/fonts"),
        }
    step = "preflight"
    try:
        if cleanup and workspace.root.parent != (project_root / "assets/temp").resolve():
            raise ValueError("Cleanup is restricted to this project's assets/temp/ run directories")
        workspace.ensure_dirs()
        if workspace.path("pruned.json").is_file() and not workspace.render_matches(output_dir, render_options):
            # Retained script/metadata remain useful. Recreate only missing or stale
            # stages; do not regenerate a script from the absent resume topic.
            workspace.path("pruned.json").unlink()
        preflight(settings, workspace, resume, output_dir, project_root)
        for step in STEPS:
            if step == "voiceover" and not settings.voiceover_enabled:
                write_non_narrated_durations(read_json(workspace.script), settings, workspace)
                logger.info("Skipping completed step voiceover (disabled by job options)")
                continue
            if step == "subtitles" and not settings.subtitles_enabled:
                logger.info("Skipping completed step subtitles (disabled by job options)")
                continue
            if resume and workspace.done(
                step, output_dir, render_options=render_options,
                broll_options=broll_settings(settings),
            ):
                logger.info("Skipping completed step %s", step)
                continue
            logger.info("Starting step %s", step)
            if step in {"broll", "voiceover", "subtitles"}:
                # An old output must not appear current if regeneration fails midway.
                workspace.set_render_fingerprint({})
            if step == "voiceover":
                workspace.subtitles.unlink(missing_ok=True)
                workspace.path("caption_inputs.json").unlink(missing_ok=True)
                workspace.path("speech_inputs.json").unlink(missing_ok=True)
            stages[step]()
            if step == "voiceover":
                write_json(workspace.path("speech_inputs.json"), speech_inputs(workspace, render_options["narration"]))
            elif step == "subtitles":
                write_json(workspace.path("caption_inputs.json"), caption_inputs(workspace, caption_options(settings)))
            elif step == "render":
                workspace.path("pruned.json").unlink(missing_ok=True)
            logger.info("Finished step %s", step)
        output = workspace.output_path(output_dir)
        if not output.is_file():
            raise RuntimeError("Render did not produce the expected MP4")
        if cleanup:
            step = "cleanup"
            cleanup_workspace(workspace, project_root / "assets/temp")
        print(redact(output))
        return 0
    except Exception as error:
        logger.error("Step %s failed in workspace %s: %s", step, workspace.root, redact(error))
        return 1


def main(argv=None, project_root=None):
    arg_parser = parser()
    args = arg_parser.parse_args(argv)
    if (args.voice_recording or args.scene_clip) and not args.script_file:
        arg_parser.error("--voice-recording and --scene-clip need --script-file")
    if not args.topic and not args.resume and not args.script_file:
        arg_parser.error("a topic, --script-file or --resume workspace is required")
    if args.resume and (args.script_file or args.voice_recording or args.scene_clip):
        arg_parser.error("--script-file, --voice-recording and --scene-clip start a new run; "
                         "they cannot be used with --resume")
    try:
        scene_clips = [parse_scene_clip(value) for value in args.scene_clip]
    except ValueError as error:
        arg_parser.error(str(error))
    root = Path(project_root or PROJECT_ROOT).resolve()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    handler.addFilter(SecretFilter())
    root_logger = logging.getLogger()
    previous_level = root_logger.level
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)
    workspace = None
    try:
        settings = Settings.load(root / ".env", settings_overrides(args))
        configure_daily_logging("pipeline", settings)
        history = None
        if args.history:
            try:
                history = read_history(args.history)
            except (OSError, HistoryError) as error:
                logger.warning("Ignoring media history file: %s", error)
        root_logger.setLevel(getattr(logging, settings.log_level))
        resume_path = args.resume.resolve() if args.resume else None
        try:
            prune_workspaces(
                root / "assets/temp",
                root / "output",
                settings.temp_retention_days,
                skip_workspace=resume_path,
            )
        except Exception as error:
            logger.warning("Temporary workspace cleanup failed: %s", redact(error))
        if args.resume:
            # Resolve now: render runs FFmpeg with cwd=workspace, so a relative path would double up.
            workspace = Workspace(args.resume.resolve())
            if not workspace.root.is_dir():
                raise ValueError(f"Resume workspace does not exist: {workspace.root}")
        elif args.script_file:
            script = load_script_file(args.script_file, settings)
            workspace = Workspace.create(root / "assets/temp", args.topic or script["title"])
            try:
                prepare_cli_workspace(workspace, script, args.voice_recording, scene_clips)
            except Exception:
                shutil.rmtree(workspace.root, ignore_errors=True)
                workspace = None
                raise
            if args.voice_recording and not settings.voiceover_enabled:
                logger.info("Using your voice recording, so voiceover is on")
                settings = Settings.load(root / ".env", {**settings_overrides(args), "voiceover_enabled": True})
            # script.json already exists, so the script stage counts as done on resume.
            if history is None:
                return run_pipeline(script["title"], settings, workspace, root, True, args.cleanup)
            return run_pipeline(script["title"], settings, workspace, root, True, args.cleanup,
                                history=history)
        else:
            workspace = Workspace.create(root / "assets/temp", args.topic)
        if history is None:
            return run_pipeline(args.topic, settings, workspace, root, bool(args.resume), args.cleanup)
        return run_pipeline(args.topic, settings, workspace, root, bool(args.resume), args.cleanup,
                            history=history)
    except Exception as error:
        logger.error("Configuration failed (workspace %s): %s", workspace.root if workspace else "not created", redact(error))
        return 1
    finally:
        root_logger.removeHandler(handler)
        root_logger.setLevel(previous_level)


if __name__ == "__main__":
    raise SystemExit(main())
