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
