"""Offline child CLI: deterministic stage artifacts, real log contract, tiny video."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.workspace import Workspace, atomic_write, read_json, write_json

STEPS = ("script", "broll", "voiceover", "subtitles", "render")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("topic")
    parser.add_argument("--resume", required=True, type=Path)
    parser.add_argument("--duration", type=float, default=15)
    parser.add_argument("--format", default="landscape")
    parser.add_argument("--resolution", default="1080p")
    parser.add_argument("--fps", type=int, choices=(24, 25, 30, 60), default=30)
    parser.add_argument("--voice")
    parser.add_argument("--tts-provider")
    parser.add_argument("--elevenlabs-voice")
    parser.add_argument("--language")
    parser.add_argument("--stock-search-mode", default="standard")
    parser.add_argument("--effects", choices=("off", "subtle"), default="off")
    parser.add_argument("--frame-fit", choices=("auto", "crop", "blur"))
    parser.add_argument("--visual-generation-mode", choices=("off", "image", "video"))
    parser.add_argument("--stock-search-model")
    parser.add_argument("--stock-max-queries")
    parser.add_argument("--stock-max-candidates")
    parser.add_argument("--stock-min-short-side")
    parser.add_argument("--bgm")
    narration = parser.add_mutually_exclusive_group()
    narration.add_argument("--voiceover", action="store_true", dest="voiceover_enabled")
    narration.add_argument("--no-voiceover", action="store_false", dest="voiceover_enabled")
    parser.set_defaults(voiceover_enabled=True)
    parser.add_argument("--no-subtitles", action="store_true")
    parser.add_argument("--subtitles", action="store_true")
    parser.add_argument("--subtitle-style", choices=("outline", "box", "highlight"))
    parser.add_argument("--subtitle-position", choices=("bottom", "middle", "top"))
    parser.add_argument("--subtitle-size", choices=("small", "medium", "large"))
    parser.add_argument("--subtitle-color", choices=("white", "yellow"))
    parser.add_argument("--subtitle-highlight-color", choices=("yellow", "green", "cyan"))
    parser.add_argument("--subtitle-words", type=int, choices=range(1, 9))
    parser.add_argument("--no-burn-subtitles", action="store_false", dest="burn_subtitles", default=True)
    parser.add_argument("--random-bgm", action="store_true")
    parser.add_argument("--no-bgm", action="store_true")
    parser.add_argument("--history", type=Path)
    args = parser.parse_args()
    workspace = Workspace(args.resume)
    workspace.ensure_dirs()
    output_dir = Path.cwd() / "output"
    delay = float(os.environ.get("FAKE_STEP_DELAY", "0.12"))
    child = None
    if os.environ.get("FAKE_SPAWN_CHILD") == "1":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
        atomic_write(workspace.path("grandchild.pid"), str(child.pid))
    try:
        for step in STEPS:
            if step == "voiceover" and not args.voiceover_enabled:
                workspace.set_timing_mode("generated")
                write_json(workspace.durations, [args.duration])
                print("INFO Skipping completed step voiceover (disabled by job options)", file=sys.stderr, flush=True)
                continue
            if step == "subtitles" and (args.no_subtitles or not args.voiceover_enabled):
                print("INFO Skipping completed step subtitles (disabled by job options)", file=sys.stderr, flush=True)
                continue
            if workspace.done(step, output_dir):
                print(f"INFO Skipping completed step {step}", file=sys.stderr, flush=True)
                continue
            print(f"INFO Starting step {step}", file=sys.stderr, flush=True)
            time.sleep(delay)
            if os.environ.get("FAKE_FAIL_STEP") == step:
                error = os.environ.get("FAKE_ERROR_TEXT", "Requested fake failure")
                print(f"ERROR Step {step} failed in workspace {workspace.root}: {error}", file=sys.stderr, flush=True)
                return 1
            if step == "script":
                narration = ("এটি আপনার ভিডিওর অফলাইন প্রিভিউ।" if args.language == "bn"
                             else "This is an offline preview of your video.")
                write_json(workspace.script, {"title": args.topic, "scenes": [
                    {"narration": narration, "visual_keyword": "ocean waves"}]})
            elif step == "broll":
                if os.environ.get("FAKE_SOURCE_KIND") == "card":
                    # A text-card scene: no footage file, no licence.
                    write_json(workspace.sources, [{"scene_index": 1, "kind": "card", "provider": "generated",
                        "video_id": "", "page_url": "", "author": "", "keyword": "ocean waves"}])
                    print(f"INFO Finished step {step}", file=sys.stderr, flush=True)
                    continue
                if workspace.path("custom_media.json").is_file():
                    # Creator media: the creator's clips fill their scenes, demo footage the rest.
                    manifest = read_json(workspace.path("custom_media.json"))
                    assigned = {clip["scene"]: clip for clip in manifest.get("clips", [])}
                    records = []
                    for index, scene in enumerate(read_json(workspace.script)["scenes"], 1):
                        shutil.copyfile(Path(__file__).with_name("fake_video.mp4"), workspace.clip(index))
                        clip = assigned.get(index)
                        records.append({"scene_index": index, "kind": "video", "keyword": scene["visual_keyword"],
                            **({"provider": "user", "video_id": clip["upload_id"], "author": "You", "page_url": "",
                                "license_url": None, "keep_audio": clip["keep_audio"]} if clip else
                               {"provider": "demo", "video_id": f"local-{index}", "author": "Local test pattern",
                                "page_url": "https://www.pexels.com/license/",
                                "license_url": "https://www.pexels.com/license/"})})
                    write_json(workspace.sources, records)
                    print(f"INFO Finished step {step}", file=sys.stderr, flush=True)
                    continue
                shutil.copyfile(Path(__file__).with_name("fake_video.mp4"), workspace.clip(1))
                from pipeline.stock_search import WEIGHTS
                ranking = {"total":.8,"components":dict.fromkeys(WEIGHTS,.8),"weights":WEIGHTS,
                           "reason":"Offline demo ranking; no live search", "basis":"Synthetic demo scores"}
                write_json(workspace.sources, [{"scene_index": 1, "provider": "demo", "video_id": "local",
                    **({"ranking":ranking} if args.stock_search_mode == "intelligent" else {}),
                    "page_url": "https://www.pexels.com/license/", "author": "Local test pattern", "keyword": "ocean waves",
                    "license_url": "https://www.pexels.com/license/"}])
            elif step == "voiceover":
                workspace.durations.unlink(missing_ok=True)
                workspace.set_timing_mode("measured")
                scene_count = len(read_json(workspace.script)["scenes"])
                for index in range(1, scene_count + 1):
                    atomic_write(workspace.audio(index), b"offline scene placeholder")
                with wave.open(str(workspace.voiceover), "wb") as audio:
                    audio.setnchannels(1)
                    audio.setsampwidth(2)
                    audio.setframerate(8000)
                    audio.writeframes(b"\0\0" * 8000)
                write_json(workspace.durations, [1.0 / scene_count] * scene_count)
            elif step == "subtitles":
                caption = "অফলাইন প্রিভিউ" if args.language == "bn" else "Offline preview"
                atomic_write(workspace.subtitles, f"1\n00:00:00,000 --> 00:00:00,900\n{caption}\n")
            elif step == "render":
                output_dir.mkdir(parents=True, exist_ok=True)
                output = workspace.output_path(output_dir)
                shutil.copyfile(Path(__file__).with_name("fake_video.mp4"), output)
                # Like the real render step: credits are written next to the video.
                from pipeline.media_credits import music_credit, write_media_credits
                root = Path(os.environ.get("VIDEO_MAKER_ROOT", "."))
                track = "" if args.no_bgm or args.random_bgm else (args.bgm or "")
                title, attribution = music_credit(root / "assets/bgm", track)
                records = read_json(workspace.sources) if workspace.sources.is_file() else []
                write_media_credits(records, output.with_suffix(".credits.txt"), title, attribution)
                if not args.no_subtitles and args.voiceover_enabled:
                    atomic_write(workspace.output_srt(output_dir), workspace.subtitles.read_text(encoding="utf-8"))
                # A sample quality report so the studio and e2e tests have a warning to show.
                write_json(workspace.path("qa.json"), {
                    "version": 1, "status": "warnings", "created_at": "2026-12-04T10:00:00+00:00",
                    "checks": [
                        {"id": "duration", "ok": True, "message": "Length matches the narration and scenes."},
                        {"id": "held_scene", "ok": False,
                         "message": "Scene 1 footage was too short; its last frame is held for 0.5s.",
                         "details": {"scene": 1, "value": 0.5}},
                    ]})
            print(f"INFO Finished step {step}", file=sys.stderr, flush=True)
        print(workspace.output_path(output_dir), flush=True)
        return 0
    finally:
        if child is not None:
            child.terminate()
            child.wait()


if __name__ == "__main__":
    raise SystemExit(main())
