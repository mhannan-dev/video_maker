"""Real FFmpeg, generated media only; never downloads or uses API keys."""
import pytest
from pipeline.config import Settings
from pipeline.media import ffmpeg_available, ffprobe_available, has_subtitles_filter, probe, probe_duration, run_ffmpeg
from pipeline.render import render_video
from pipeline.workspace import Workspace, write_json

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("narration,music", [(True, True), (False, True), (False, False)])
def test_real_audio_modes(tmp_path, narration, music):
    """Probe actual outputs, with stale speech and audible source clips present."""
    from pipeline.timing import write_non_narrated_durations

    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")
    ws = Workspace.create(tmp_path / "temp", "audio-modes")
    script = {"title": "Audio modes", "scenes": [{}, {}, {}]}
    write_json(ws.script, script)
    settings = Settings(target_duration=2, frame_rate=25, output_resolution="720p",
                        voiceover_enabled=narration, subtitles_enabled=False,
                        bgm_disabled=not music)
    for index in range(1, 4):
        run_ffmpeg(["-f", "lavfi", "-i", "color=c=blue:size=160x90:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000",
                    "-t", "0.4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(ws.clip(index))])
    if narration:
        write_json(ws.durations, [0.68, 0.68, 0.64])
        run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", "2", str(ws.voiceover)])
    else:
        # Invalid stale files make accidental reads/probes fail rather than go unnoticed.
        ws.voiceover.write_bytes(b"obsolete speech")
        ws.subtitles.write_bytes(b"obsolete captions")
        write_non_narrated_durations(script, settings, ws)
    bgm = tmp_path / "bgm"
    bgm.mkdir()
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000",
                "-t", "0.4", str(bgm / "music.wav")])
    output = render_video(script, settings, ws, tmp_path / "out", bgm, tmp_path / "fonts")
    metadata = probe(output)
    video = next(s for s in metadata["streams"] if s["codec_type"] == "video")
    audio = [s for s in metadata["streams"] if s["codec_type"] == "audio"]
    assert video["codec_name"] == "h264" and video["avg_frame_rate"] == "25/1"
    assert abs(float(video["duration"]) - 2) <= 1 / 25 + 1e-6
    assert abs(float(metadata["format"]["duration"]) - 2) <= 1 / 25 + 1e-6
    assert len(audio) == int(narration or music)
    if audio:
        assert audio[0]["codec_name"] == "aac"


@pytest.mark.parametrize("format,quality,resolution", [
    ("landscape", "720p", (1280,720)),
    ("vertical", "720p", (720,1280)),
    ("landscape", "1080p", (1920,1080)),
    ("vertical", "1080p", (1080,1920)),
    ("landscape", "1440p", (2560,1440)),
    ("vertical", "1440p", (1440,2560)),
])
def test_real_render_both_formats_and_resolutions(tmp_path, format, quality, resolution):
    if not (ffmpeg_available() and ffprobe_available() and has_subtitles_filter()):
        pytest.skip("FFmpeg + ffprobe with libass required")
    ws = Workspace.create(tmp_path / "temp", "test")
    script = {"title":"Integration Test", "scenes":[{},{}]}
    write_json(ws.script, script)
    write_json(ws.durations, [1.0, 1.0])
    # Half-second inputs must loop to fill each one-second scene.
    for index in (1, 2):
        run_ffmpeg(["-f", "lavfi", "-i", f"testsrc=size=320x180:rate=30", "-t", "0.5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(ws.clip(index))])
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "2", str(ws.voiceover)])
    bgm = tmp_path / "bgm"
    bgm.mkdir()
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000", "-t", "0.5", str(bgm / "music.wav")])
    ws.subtitles.write_text("1\n00:00:00,000 --> 00:00:00,900\nFirst cue\n\n2\n00:00:01,000 --> 00:00:01,900\nSecond cue\n", encoding="utf-8")
    output = render_video(script, Settings(video_format=format, output_resolution=quality),
                          ws, tmp_path / "out", bgm, tmp_path / "fonts")
    metadata = probe(output)
    video = next(s for s in metadata["streams"] if s["codec_type"] == "video")
    audio = next(s for s in metadata["streams"] if s["codec_type"] == "audio")
    assert (video["width"], video["height"]) == resolution
    assert video["codec_name"] == "h264" and audio["codec_name"] == "aac"
    assert video["avg_frame_rate"] == "30/1"
    assert abs(float(metadata["format"]["duration"]) - probe_duration(ws.voiceover)) <= 0.5


@pytest.mark.parametrize("rate", [24, 60])
def test_real_render_conforms_mixed_source_rates(tmp_path, rate):
    if not (ffmpeg_available() and ffprobe_available() and has_subtitles_filter()):
        pytest.skip("FFmpeg + ffprobe with libass required")
    ws = Workspace.create(tmp_path / "temp", "fps")
    script = {"title":"Frame Rate Test", "scenes":[{},{}]}
    write_json(ws.script, script)
    write_json(ws.durations, [1.0, 1.0])
    # Scene clips at two different source rates, neither equal to the target.
    for index, source_rate in ((1, 25), (2, 60)):
        run_ffmpeg(["-f", "lavfi", "-i", f"testsrc=size=320x180:rate={source_rate}", "-t", "1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(ws.clip(index))])
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "2", str(ws.voiceover)])
    output = render_video(script, Settings(output_resolution="720p", frame_rate=rate, bgm_disabled=True,
                                           subtitles_enabled=False),
                          ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    video = next(s for s in probe(output)["streams"] if s["codec_type"] == "video")
    assert video["r_frame_rate"] == f"{rate}/1"
    assert video["avg_frame_rate"] == f"{rate}/1"
    assert abs(float(video["duration"]) - probe_duration(ws.voiceover)) <= 1 / rate + 1e-6


def _gray_frame(path, at, size="16x9"):
    import subprocess
    result = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at}", "-i", str(path), "-frames:v", "1",
                             "-vf", f"scale={size.replace('x', ':')},format=gray", "-f", "rawvideo", "-"],
                            capture_output=True, check=True)
    return result.stdout


def test_short_clip_is_slowed_and_held_never_looped(tmp_path):
    from pipeline.render import normalise_command, plan_scene
    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")
    ws = Workspace.create(tmp_path / "temp", "no-loop")
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25", "-t", "2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(ws.clip(1))])
    settings = Settings(output_resolution="720p", frame_rate=25, frame_fit="crop")
    plan, fill = plan_scene(ws, 1, 4, {"scene_index": 1, "provider": "pexels"}, settings)
    assert plan["speed"] == 0.75 and plan["hold_seconds"] > 1
    scene = ws.path("render/scene_01.mp4")
    scene.parent.mkdir(exist_ok=True)
    run_ffmpeg(normalise_command(ws.clip(1), scene, 4, settings.resolution, 25, plan=plan, fill=fill,
                                 fits=plan["fits"]), cwd=ws.root)
    assert probe_duration(scene) == pytest.approx(4, abs=0.04)
    held_a, held_b = _gray_frame(scene, 3.0), _gray_frame(scene, 3.9)
    assert held_a == held_b, "the tail must be a held frame"
    assert held_a != _gray_frame(scene, 0.0), "the clip must not restart"


def test_auto_framing_keeps_the_whole_width_on_a_vertical_canvas(tmp_path):
    from pipeline.render import normalise_command, plan_scene
    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")
    ws = Workspace.create(tmp_path / "temp", "blur-fill")
    # Red landscape clip with a green stripe on its left edge.
    run_ffmpeg(["-f", "lavfi", "-i", "color=c=red:size=160x90:rate=25", "-t", "1",
                "-vf", "drawbox=x=0:y=0:w=12:h=90:color=green:t=fill",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(ws.clip(1))])
    settings = Settings(video_format="vertical", output_resolution="720p", frame_rate=25)
    plan, fill = plan_scene(ws, 1, 1, {"scene_index": 1, "provider": "pexels"}, settings)
    assert plan["fits"]["main"] == "blur"
    scene = ws.path("render/scene_01.mp4")
    scene.parent.mkdir(exist_ok=True)
    run_ffmpeg(normalise_command(ws.clip(1), scene, 1, settings.resolution, 25, plan=plan, fill=fill,
                                 fits=plan["fits"]), cwd=ws.root)
    import subprocess
    width, height = settings.resolution
    frame = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.5", "-i", str(scene), "-frames:v", "1",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    red, green, blue = frame[(height // 2 * width + 10) * 3:(height // 2 * width + 10) * 3 + 3]
    assert green > 100 and red < 100, "the clip's left edge must stay visible"


def test_render_writes_a_quality_report(tmp_path):
    from pipeline.timing import write_non_narrated_durations
    from pipeline.workspace import read_json
    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")
    ws = Workspace.create(tmp_path / "temp", "qa-report")
    script = {"title": "QA report", "scenes": [{}, {}]}
    write_json(ws.script, script)
    settings = Settings(target_duration=4, frame_rate=25, output_resolution="720p", voiceover_enabled=False,
                        subtitles_enabled=False, bgm_disabled=True, frame_fit="crop")
    for index in (1, 2):
        # 1 s clips for 2 s scenes: slowed to 0.75x, then held.
        run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25", "-t", "1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(ws.clip(index))])
    write_json(ws.sources, [{"scene_index": i, "provider": "pexels", "video_id": str(i)} for i in (1, 2)])
    write_non_narrated_durations(script, settings, ws)
    output = render_video(script, settings, ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    report = read_json(ws.path("qa.json"))
    assert output.is_file() and report["version"] == 1 and report["status"] == "warnings"
    assert {check["id"] for check in report["checks"]} >= {"duration", "black_frames", "frozen_frames", "held_scene"}
    assert next(c for c in report["checks"] if c["id"] == "duration")["ok"]
    assert not any(c["id"] == "frozen_frames" and not c["ok"] for c in report["checks"])
