from pathlib import Path
from unittest.mock import Mock
import pytest
from pipeline import render
from pipeline.config import Settings
from pipeline.workspace import Workspace, write_json


def test_disabled_music_ignores_even_missing_explicit_track(tmp_path):
    assert render.select_bgm(tmp_path, tmp_path / "missing.mp3", disabled=True) is None


@pytest.mark.parametrize("format,resolution", [("landscape", (1920,1080)), ("vertical", (1080,1920))])
def test_normalise_loop_crop_and_audio_removal(format, resolution):
    args = render.normalise_command("clip.mp4", "out.mp4", 9, Settings(video_format=format).resolution)
    assert args[:4] == ["-stream_loop", "-1", "-i", "clip.mp4"]
    assert args[args.index("-t")+1] == "9"
    graph = args[args.index("-vf")+1]
    assert f"crop={resolution[0]}:{resolution[1]}" in graph
    assert "force_original_aspect_ratio=increase" in graph
    assert "fps=30,setsar=1" in graph and "-an" in args


def test_concat_listing_and_command(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "x")
    calls = []
    def run(args, cwd):
        calls.append((args, cwd))
        Path(args[-1]).touch()
    monkeypatch.setattr(render, "run_ffmpeg", run)
    render.concat_scenes(ws, [ws.path("render/scene_01.mp4"), ws.path("render/scene_02.mp4")], ws.path("render/video.mp4"))
    assert ws.path("render/scenes.txt").read_text() == "file 'scene_01.mp4'\nfile 'scene_02.mp4'\n"
    assert calls[0][0][:4] == ["-f", "concat", "-safe", "0"]
    assert calls[0][1] == ws.root


@pytest.mark.parametrize("music", [None, "bgm.wav"])
def test_mix_graph_and_relative_subtitle_paths(music):
    args = render.mix_command("video.mp4", "voice.wav", music, "out.mp4", 62, Settings())
    graph = args[args.index("-filter_complex")+1]
    assert "subtitles=render/subs.srt" in graph and "fontsdir=render/fonts" in graph
    assert "FontName=Arial,FontSize=24" in graph and "Outline=2,Alignment=2" in graph
    assert ("sidechaincompress" in graph) == bool(music)
    if music:
        assert "volume=0.15" in graph and "normalize=0" in graph and "asplit=2" in graph
    assert args[args.index("-t")+1] == "62"
    assert "libx264" in args and "aac" in args and "+faststart" in args


def test_bgm_selection_and_warning(tmp_path, caplog):
    assert render.select_bgm(tmp_path) is None
    assert "No BGM" in caplog.text
    (tmp_path / "ignore.txt").touch()
    track = tmp_path / "music.mp3"
    track.touch()
    assert render.select_bgm(tmp_path) == track.resolve()
    assert render.select_bgm(tmp_path, track) == track.resolve()
    with pytest.raises(ValueError, match="BGM"):
        render.select_bgm(tmp_path, tmp_path / "missing.mp3")


def test_render_assembly_and_missing_ffmpeg(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path / "temp", "topic")
    script = {"title":"My Video", "scenes":[{}]}
    write_json(ws.script, script)
    write_json(ws.durations, [2])
    ws.subtitles.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
    monkeypatch.setattr(render, "ffmpeg_available", lambda: False)
    with pytest.raises(RuntimeError, match="FFmpeg must be installed"):
        render.render_video(script, Settings(), ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(render, "probe_duration", lambda _: 2)
    run = Mock(side_effect=lambda args, cwd: Path(args[-1]).touch())
    monkeypatch.setattr(render, "run_ffmpeg", run)
    output = render.render_video(script, Settings(), ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    assert output.exists() and output.name.endswith("_my-video.mp4")
    assert run.call_count == 3
    assert all(call.kwargs["cwd"] == ws.root for call in run.call_args_list)
