"""CLI, aggregated preflight diagnostics, and sequential stage orchestration."""
import argparse
import logging
from pathlib import Path
import shutil
import sys

from .broll import source_broll
from .config import FRAME_RATES, SecretFilter, Settings, redact
from .media import ffmpeg_available, ffprobe_available, has_subtitles_filter
from .paths import PROJECT_ROOT
from .render import render_fingerprint, render_video
from .retention import prune_workspaces
from .script_gen import generate_script
from .subtitles import transcribe
from .timing import write_non_narrated_durations
from .tts import voiceover
from .workspace import Workspace, read_json

logger = logging.getLogger(__name__)
STEPS = ("script", "broll", "voiceover", "subtitles", "render")


def parser():
    result = argparse.ArgumentParser(description="Turn a topic into a narrated, captioned faceless video.")
    result.add_argument("topic", nargs="?")
    result.add_argument("--duration", type=float, help="Target narration duration in seconds")
    result.add_argument("--format", choices=("landscape", "vertical"))
    result.add_argument("--resolution", choices=("720p", "1080p", "1440p"),
                        help="Output resolution (default: 1080p)")
    result.add_argument("--fps", type=int, choices=FRAME_RATES, dest="frame_rate",
                        help="Output frame rate (default: FRAME_RATE or 30)")
    result.add_argument("--tts-provider", choices=("edge", "elevenlabs"), help="Voiceover engine")
    result.add_argument("--voice")
    result.add_argument("--elevenlabs-voice", help="ElevenLabs voice ID")
    result.add_argument("--language")
    narration = result.add_mutually_exclusive_group()
    narration.add_argument("--voiceover", action="store_true", dest="voiceover_enabled", default=None,
                           help="Render with narration")
    narration.add_argument("--no-voiceover", action="store_false", dest="voiceover_enabled",
                           help="Render without narration")
    music = result.add_mutually_exclusive_group()
    music.add_argument("--bgm", type=Path, help="Specific licensed music file")
    music.add_argument("--no-bgm", action="store_true", default=None, help="Render without background music")
    result.add_argument("--no-subtitles", action="store_false", dest="subtitles_enabled", default=None, help="Skip transcription and render without subtitles")
    result.add_argument("--resume", type=Path, help="Reuse a previous run workspace")
    result.add_argument("--cleanup", action="store_true", help="Remove intermediates after success")
    return result


def settings_overrides(args):
    return {"target_duration": args.duration, "video_format": args.format,
            "output_resolution": args.resolution, "frame_rate": args.frame_rate,
            "tts_provider": args.tts_provider,
            "tts_voice": args.voice, "elevenlabs_voice_id": args.elevenlabs_voice,
            "language": args.language,
            "voiceover_enabled": args.voiceover_enabled,
            "bgm_file": str(args.bgm.resolve()) if args.bgm else None,
            "bgm_disabled": args.no_bgm, "subtitles_enabled": args.subtitles_enabled}


def preflight(settings, workspace=None, resume=False, output_dir=None):
    problems = []
    def needed(step):
        return not (
            resume
            and workspace is not None
            and workspace.done(step, output_dir, render_options=render_fingerprint(settings))
        )
    if needed("script") and not settings.deepseek_api_key:
        problems.append("DEEPSEEK_API_KEY is required")
    if needed("broll") and not settings.pexels_api_key and not settings.pixabay_api_key:
        problems.append("PEXELS_API_KEY or PIXABAY_API_KEY is required")
    if (
        settings.voiceover_enabled
        and needed("voiceover")
        and settings.tts_provider == "elevenlabs"
        and not settings.elevenlabs_api_key
    ):
        problems.append("ELEVENLABS_API_KEY is required when TTS_PROVIDER=elevenlabs")
    if not ffmpeg_available():
        problems.append("FFmpeg must be installed and available on PATH")
    elif settings.subtitles_enabled and not has_subtitles_filter():
        problems.append("FFmpeg must include the subtitles filter (libass)")
    if not ffprobe_available():
        problems.append("ffprobe must be installed and available on PATH")
    if not settings.bgm_disabled and settings.bgm_file and not Path(settings.bgm_file).is_file():
        problems.append(f"BGM file does not exist: {settings.bgm_file}")
    if problems:
        raise RuntimeError("Preflight failed:\n- " + "\n- ".join(problems))


def cleanup_workspace(workspace, temp_base):
    # Resolve and verify the exact target before recursively deleting intermediates.
    target, base = workspace.root.resolve(), Path(temp_base).resolve()
    if target == base or target.parent != base:
        raise ValueError("Cleanup is restricted to a run directly inside this project's assets/temp/")
    shutil.rmtree(target)


def run_pipeline(topic, settings, workspace, project_root, resume=False, cleanup=False, stages=None):
    project_root = Path(project_root).resolve()
    output_dir = project_root / "output"
    render_options = render_fingerprint(settings)
    if stages is None:
        stages = {
            "script": lambda: generate_script(topic, settings, workspace),
            "broll": lambda: source_broll(read_json(workspace.script), settings, workspace),
            "voiceover": lambda: voiceover(read_json(workspace.script), settings, workspace),
            "subtitles": lambda: transcribe(settings, workspace),
            "render": lambda: render_video(read_json(workspace.script), settings, workspace,
                output_dir, project_root / "assets/bgm", project_root / "assets/fonts"),
        }
    step = "preflight"
    try:
        if cleanup and workspace.root.parent != (project_root / "assets/temp").resolve():
            raise ValueError("Cleanup is restricted to this project's assets/temp/ run directories")
        preflight(settings, workspace, resume, output_dir)
        for step in STEPS:
            if step == "voiceover" and not settings.voiceover_enabled:
                write_non_narrated_durations(read_json(workspace.script), settings, workspace)
                logger.info("Skipping completed step voiceover (disabled by job options)")
                continue
            if step == "subtitles" and not settings.subtitles_enabled:
                logger.info("Skipping completed step subtitles (disabled by job options)")
                continue
            if resume and workspace.done(
                step, output_dir, render_options=render_options
            ):
                logger.info("Skipping completed step %s", step)
                continue
            logger.info("Starting step %s", step)
            stages[step]()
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
    if not args.topic and not args.resume:
        arg_parser.error("a topic or --resume workspace is required")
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
        else:
            workspace = Workspace.create(root / "assets/temp", args.topic)
        return run_pipeline(args.topic, settings, workspace, root, bool(args.resume), args.cleanup)
    except Exception as error:
        logger.error("Configuration failed (workspace %s): %s", workspace.root if workspace else "not created", redact(error))
        return 1
    finally:
        root_logger.removeHandler(handler)
        root_logger.setLevel(previous_level)


if __name__ == "__main__":
    raise SystemExit(main())
