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
    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")
    ws = Workspace.create(tmp_path / "temp", "audio-modes")
    script = {"title": "Audio modes", "scenes": [{}, {}, {}]}
    write_json(ws.script, script)
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
    settings = Settings(target_duration=5, frame_rate=25, output_resolution="720p",
                        voiceover_enabled=narration, subtitles_enabled=False,
                        bgm_disabled=not music)
    write_json(ws.durations, [0.68, 0.68, 0.64])
    for index in range(1, 4):
        run_ffmpeg(["-f", "lavfi", "-i", "color=c=blue:size=160x90:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000",
                    "-t", "0.4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(ws.clip(index))])
    if narration:
        run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", "2", str(ws.voiceover)])
    else:
        # Invalid stale files make accidental reads/probes fail rather than go unnoticed.
        ws.voiceover.write_bytes(b"obsolete speech")
        ws.subtitles.write_bytes(b"obsolete captions")
        # Preserve the 2-second test fixture without setting an unsupported
        # sub-minimum generation target.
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
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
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
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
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
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
    settings = Settings(target_duration=5, frame_rate=25, output_resolution="720p", voiceover_enabled=False,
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


def _frame_bytes(path, at, size):
    import subprocess
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                           "-s", size, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                          capture_output=True, check=True).stdout


def _frame_rgb(path, at, size="320x180"):
    import subprocess
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                           "-s", size, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          capture_output=True, check=True).stdout


def test_bangla_subtitle_render_matches_reference(tmp_path):
    """Burn Bangla conjuncts through the real render path and compare the shaped glyphs."""
    from pathlib import Path

    if not (ffmpeg_available() and ffprobe_available() and has_subtitles_filter()):
        pytest.skip("FFmpeg + ffprobe with the libass subtitles filter required")
    project_root = Path(__file__).resolve().parents[2]
    font_dir = project_root / "assets" / "fonts"
    if not (font_dir / "NotoSansBengali-Regular.ttf").is_file():
        pytest.skip("Bundled Noto Sans Bengali font required")

    workspace = Workspace.create(tmp_path / "temp", "bangla-subtitle-reference")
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
    workspace.subtitles.write_text(
        "1\n00:00:00,000 --> 00:00:00,900\nক্ষমতা ও স্বাস্থ্য\n", encoding="utf-8")
    settings = Settings(language="bn", video_format="landscape", output_resolution="720p",
                        frame_rate=25, bgm_disabled=True, subtitles_enabled=True,
                        burn_subtitles=True, sub_font_bn="Noto Sans Bengali")
    output = render_video(script, settings, workspace, tmp_path / "out", tmp_path / "bgm", font_dir)

    reference = Path(__file__).parent / "fixtures" / "bangla-subtitle-reference.png"
    actual = _frame_rgb(output, 0.45)
    expected = _frame_rgb(reference, 0)
    assert len(actual) == len(expected) == 320 * 180 * 3
    mean_absolute_error = sum(abs(a - b) for a, b in zip(actual, expected)) / len(actual)
    assert mean_absolute_error <= 6.0, f"Bangla subtitle frame differs from reference (MAE={mean_absolute_error:.2f})"


def test_real_render_mixes_video_photo_and_bangla_card(tmp_path):
    """A vertical 720p job: one video scene, one landscape photo and one Bangla text card."""
    import hashlib
    from pathlib import Path
    from pipeline import render as render_module
    if not (ffmpeg_available() and ffprobe_available() and has_subtitles_filter()):
        pytest.skip("FFmpeg + ffprobe with libass required")
    fonts = Path(__file__).resolve().parents[2] / "assets/fonts"
    if not (fonts / "NotoSansBengali-Regular.ttf").is_file():
        pytest.skip("Bangla font required")
    ws = Workspace.create(tmp_path / "temp", "mixed-visuals")
    script = {"title": "Mixed", "scenes": [
        {"narration": "Video scene.", "visual_keyword": "a"},
        {"narration": "Photo scene.", "visual_keyword": "b"},
        {"narration": "কেমিক্যাল দেওয়া আম চেনার সবচেয়ে সহজ উপায় হলো রং আর গন্ধ খেয়াল করা।", "visual_keyword": "c"}]}
    write_json(ws.script, script)
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25", "-t", "2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(ws.clip(1))])
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=1600x900", "-frames:v", "1", str(ws.photo(2))])
    write_json(ws.sources, [
        {"scene_index": 1, "kind": "video", "provider": "pexels", "video_id": "1", "file": "clips/scene_01.mp4"},
        {"scene_index": 2, "kind": "photo", "provider": "pexels", "video_id": "2", "file": "clips/scene_02.jpg"},
        {"scene_index": 3, "kind": "card", "provider": "generated"}])
    write_json(ws.durations, [1.5, 2.0, 2.0])
    settings = Settings(video_format="vertical", output_resolution="720p", frame_rate=25,
                        voiceover_enabled=False, subtitles_enabled=False, bgm_disabled=True,
                        sub_font="Noto Sans Bengali", target_duration=5.5)
    calls = []
    original = render_module.run_ffmpeg
    def recording(args, cwd):
        calls.append(list(map(str, args)))
        return original(args, cwd=cwd)
    render_module.run_ffmpeg = recording
    try:
        output = render_video(script, settings, ws, tmp_path / "out", tmp_path / "bgm", fonts)
    finally:
        render_module.run_ffmpeg = original
    for index, expected in ((1, 1.5), (2, 2.0), (3, 2.0)):
        scene = ws.path(f"render/scene_{index:02d}.mp4")
        stream = probe(scene)["streams"][0]
        assert (stream["width"], stream["height"]) == (720, 1280)
        assert stream["r_frame_rate"] == "25/1"
        assert probe_duration(scene) == pytest.approx(expected, abs=0.08)
    stream = probe(output)["streams"][0]
    assert (stream["width"], stream["height"]) == (720, 1280)
    assert probe_duration(output) == pytest.approx(5.5, abs=0.1)
    photo = ws.path("render/scene_02.mp4")
    first, last = _frame_bytes(photo, 0, "72x128"), _frame_bytes(photo, 1.9, "72x128")
    assert hashlib.sha256(first).digest() != hashlib.sha256(last).digest(), "the photo must move"
    card = _frame_bytes(ws.path("render/scene_03.mp4"), 1.5, "180x320")
    assert len(set(card)) > 1, "the card must show text, not only its background"
    assert any(call[call.index("-c") + 1] == "copy" for call in calls if "concat" in call)


def test_swapping_a_clip_in_the_manifest_rerenders_only_that_scene(tmp_path):
    """Timeline task 1.5: edit timeline.json, resume, and only scene 2 changes."""
    from pipeline.render import workspace_fingerprint
    from pipeline.workspace import read_json
    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")
    ws = Workspace.create(tmp_path / "temp", "swap")
    script = {"title": "Swap Test", "scenes": [{}, {}]}
    write_json(ws.script, script)
    write_json(ws.sources, [{"scene_index": 1}, {"scene_index": 2}])
    write_json(ws.durations, [1.0, 1.0])
    for path, colour in ((ws.clip(1), "red"), (ws.clip(2), "blue"), (ws.path("clips/swap.mp4"), "lime")):
        run_ffmpeg(["-f", "lavfi", "-i", f"color=c={colour}:size=320x180:rate=25", "-t", "1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)])
    run_ffmpeg(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "2", str(ws.voiceover)])
    settings = Settings(output_resolution="720p", frame_rate=25, bgm_disabled=True, subtitles_enabled=False)
    out = tmp_path / "out"
    first = render_video(script, settings, ws, out, tmp_path / "bgm", tmp_path / "fonts")
    before = (_frame_rgb(first, 0.5, "32x18"), _frame_rgb(first, 1.5, "32x18"))
    assert ws.done("render", out, render_options=workspace_fingerprint(settings, ws))

    manifest = read_json(ws.timeline)
    manifest["scenes"][1]["layers"][0]["file"] = "clips/swap.mp4"
    write_json(ws.timeline, manifest)
    assert not ws.done("render", out, render_options=workspace_fingerprint(settings, ws))
    assert ws.done("script") and ws.done("broll")

    second = render_video(script, settings, ws, out, tmp_path / "bgm", tmp_path / "fonts")
    after = (_frame_rgb(second, 0.5, "32x18"), _frame_rgb(second, 1.5, "32x18"))
    assert read_json(ws.timeline)["scenes"][1]["layers"][0]["file"] == "clips/swap.mp4"
    assert max(abs(a - b) for a, b in zip(before[0], after[0])) <= 3, "scene 1 must be unchanged"
    centre = (9 * 32 + 16) * 3
    pixel = after[1][centre:centre + 3]
    assert pixel[1] > 200 and pixel[0] < 60 and pixel[2] < 60, "scene 2 must show the swapped green clip"
    assert ws.done("render", out, render_options=workspace_fingerprint(settings, ws))
