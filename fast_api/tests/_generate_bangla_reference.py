from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "fast_api"))

from pipeline.config import Settings
from pipeline.media import run_ffmpeg
from pipeline.render import render_video
from pipeline.workspace import Workspace, write_json

font_dir = root / "assets" / "fonts"
destination = Path(__file__).parent / "fixtures" / "bangla-subtitle-reference.png"
with tempfile.TemporaryDirectory(prefix="bangla-reference-") as temporary:
    temp = Path(temporary)
    workspace = Workspace.create(temp / "temp", "bangla-subtitle-reference")
    script = {"title": "Bangla subtitle reference", "scenes": [
        {"narration": "ক্ষমতা ও স্বাস্থ্য", "visual_keyword": "sample"}]}
    write_json(workspace.script, script)
    write_json(workspace.sources, [{"scene_index": 1, "kind": "video", "provider": "fixture",
                                    "video_id": "solid", "file": "clips/scene_01.mp4"}])
    write_json(workspace.durations, [1.0])
    run_ffmpeg(["-f", "lavfi", "-i", "color=c=#203040:size=1280x720:rate=25", "-t", "1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(workspace.clip(1))])
    run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "1",
                "-c:a", "pcm_s16le", str(workspace.voiceover)])
    workspace.subtitles.write_text("1\n00:00:00,000 --> 00:00:00,900\nক্ষমতা ও স্বাস্থ্য\n", encoding="utf-8")
    settings = Settings(language="bn", video_format="landscape", output_resolution="720p",
                        frame_rate=25, bgm_disabled=True, subtitles_enabled=True,
                        burn_subtitles=True, sub_font_bn="Noto Sans Bengali")
    output = render_video(script, settings, workspace, temp / "out", temp / "bgm", font_dir)
    subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.45", "-i", str(output), "-frames:v", "1",
                    "-s", "320x180", "-y", str(destination)], check=True)
    print(destination)
