from pathlib import Path
from unittest.mock import Mock
import pytest
from pipeline import render
from pipeline.config import Settings
from pipeline.workspace import Workspace, read_json, write_json


def test_disabled_music_ignores_even_missing_explicit_track(tmp_path):
    assert render.select_bgm(tmp_path, tmp_path / "missing.mp3", disabled=True) is None


@pytest.mark.parametrize("format,resolution", [
    ("landscape", (1920,1080)), ("vertical", (1080,1920)), ("square", (1080,1080)),
    ("portrait", (1080,1350)), ("cinema", (2520,1080)),
])
def test_normalise_crop_without_loop_and_audio_removal(format, resolution):
    args = render.normalise_command("clip.mp4", "out.mp4", 9, Settings(video_format=format).resolution)
    assert args[:2] == ["-i", "clip.mp4"] and "-stream_loop" not in args
    assert args[args.index("-t")+1] == "9"
    graph = args[args.index("-filter_complex")+1]
    assert f"crop={resolution[0]}:{resolution[1]}" in graph
    assert "force_original_aspect_ratio=increase" in graph
    assert "fps=30,setsar=1" in graph and "-an" in args
    assert "tpad=stop_mode=clone" in graph


def test_normalise_uses_fill_clip_and_blur_framing():
    from pipeline.scene_fill import scene_fill_plan
    plan = scene_fill_plan(10, 3, fill_length=2)
    args = render.normalise_command("clip.mp4", "out.mp4", 10, (1080, 1920), 30, plan=plan,
                                    fill="fill.mp4", fits={"main": "blur", "fill": "crop"})
    assert args[:4] == ["-i", "clip.mp4", "-i", "fill.mp4"] and "-stream_loop" not in args
    graph = args[args.index("-filter_complex")+1]
    assert "boxblur" in graph and "[1:v]trim=end=2.000000" in graph and "concat=n=2" in graph
    assert "stop_duration=5.000000" in graph  # 4 s planned hold + 1 s safety; -t keeps 10 s
    unused_fill = render.normalise_command("clip.mp4", "out.mp4", 4, (1920, 1080), 30,
                                           plan=scene_fill_plan(4, 9), fill="fill.mp4")
    assert "fill.mp4" not in unused_fill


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
    args = render.mix_command("video.mp4", "voice.wav", music, "out.mp4", 62, Settings(language="en"))
    graph = args[args.index("-filter_complex")+1]
    assert "subtitles=render/subs.srt" in graph and "fontsdir=render/fonts" in graph
    assert "FontName=Arial,FontSize=24" in graph and "Outline=2,Alignment=2" in graph
    assert ("sidechaincompress" in graph) == bool(music)
    if music:
        assert "volume=0.15" in graph and "normalize=0" in graph and "asplit=2" in graph
    assert args[args.index("-t")+1] == "20"


def test_mix_command_hard_caps_output_at_twenty_seconds():
    args = render.mix_command("video.mp4", "voice.wav", None, "out.mp4", 24, Settings(language="en"))
    assert args[args.index("-t") + 1] == "20"
    assert "libx264" in args and "aac" in args and "+faststart" in args


def test_mix_command_music_only_uses_video_and_music_without_ducking():
    settings = Settings(voiceover_enabled=False, subtitles_enabled=False, bgm_volume=0.3)
    args = render.mix_command("video.mp4", "stale-voice.wav", "music.mp3", "out.mp4", 12, settings)
    graph = args[args.index("-filter_complex")+1]
    inputs = [args[index + 1] for index, value in enumerate(args) if value == "-i"]

    assert inputs == ["video.mp4", "music.mp3"]
    assert "[1:a]volume=0.3[audio]" in graph
    assert "sidechaincompress" not in graph and "amix=" not in graph
    maps = [args[index + 1] for index, value in enumerate(args) if value == "-map"]
    assert maps == ["[video]", "[audio]"]
    assert args[args.index("-t")+1] == "12"
    assert "aac" in args and "-an" not in args


def test_mix_command_silent_has_video_stream_only():
    settings = Settings(voiceover_enabled=False, subtitles_enabled=False, bgm_disabled=True)
    args = render.mix_command("video.mp4", None, None, "out.mp4", 8, settings)

    assert [args[index + 1] for index, value in enumerate(args) if value == "-i"] == ["video.mp4"]
    assert args[args.index("-map")+1] == "[video]"
    assert "[audio]" not in args and "-c:a" not in args and "aac" not in args
    assert "-an" in args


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
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
    write_json(ws.durations, [2])
    ws.clip(1).touch()
    ws.voiceover.touch()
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
    initial_fingerprint = read_json(ws.render_fingerprint_path)
    assert initial_fingerprint == render.workspace_fingerprint(Settings(), ws)
    assert initial_fingerprint["timeline_sha256"]
    assert run.call_count == 3
    assert all(call.kwargs["cwd"] == ws.root for call in run.call_args_list)
    assert ws.timeline.is_file()
    reviewed = ws.path("clips/reviewed.mp4")
    reviewed.write_bytes(b"reviewed clip")
    original_timeline_hash = initial_fingerprint["timeline_sha256"]
    manifest = read_json(ws.timeline)
    reviewed_layer = manifest["scenes"][0]["layers"][0]
    reviewed_layer["file"] = "clips/reviewed.mp4"
    reviewed_layer["in"] = 0.25
    reviewed_layer["out"] = 2.25
    write_json(ws.timeline, manifest)
    edited_timeline_hash = render.workspace_fingerprint(Settings(), ws)["timeline_sha256"]
    assert edited_timeline_hash and edited_timeline_hash != original_timeline_hash
    render.render_video(script, Settings(), ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    assert read_json(ws.timeline)["scenes"][0]["layers"][0]["file"] == "clips/reviewed.mp4"
    assert run.call_count == 6
    assert str(reviewed) in run.call_args_list[3].args[0]
    command_graph = run.call_args_list[3].args[0][run.call_args_list[3].args[0].index("-filter_complex") + 1]
    assert "trim=start=0.250000:duration=2.000000" in command_graph


def test_render_without_voiceover_uses_scene_timing_without_speech_artifacts(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path / "temp", "topic")
    script = {"title": "My Video", "scenes": [{}, {}]}
    write_json(ws.script, script)
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
    write_json(ws.durations, [2, 3])
    for index in range(1, 3):
        ws.clip(index).touch()
    ws.voiceover.write_bytes(b"stale narration")
    ws.subtitles.write_text("stale captions", encoding="utf-8")
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(render, "probe_duration", lambda _: pytest.fail("must not probe voiceover"))
    calls = []

    def run(args, cwd):
        calls.append(args)
        Path(args[-1]).touch()

    monkeypatch.setattr(render, "run_ffmpeg", run)
    settings = Settings(voiceover_enabled=False, bgm_disabled=True)
    output = render.render_video(script, settings, ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")

    final_args = calls[-1]
    assert output.exists()
    assert not ws.output_srt(tmp_path / "out").exists()
    assert len(calls) == 4
    assert read_json(ws.timeline)["audio"]["clip_bed"] is None
    assert final_args[final_args.index("-t")+1] == "5.0"
    assert "-an" in final_args and "-c:a" not in final_args
    assert str(ws.voiceover) not in [str(arg) for arg in final_args]
    assert "subtitles=" not in final_args[final_args.index("-filter_complex")+1]
    assert [final_args[index + 1] for index, value in enumerate(final_args) if value == "-i"] == [
        str(ws.path("render/video_noaudio.mp4"))
    ]


def test_failed_final_mix_does_not_record_render_fingerprint(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path / "temp", "unfinished")
    script = {"title": "Unfinished", "scenes": [{}, {}]}
    write_json(ws.script, script)
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
    write_json(ws.durations, [1, 1])
    for index in range(1, 3):
        ws.clip(index).touch()
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    calls = []

    def run(args, cwd):
        calls.append(args)
        if len(calls) == 4:
            raise RuntimeError("synthetic final-mix failure")
        Path(args[-1]).touch()

    monkeypatch.setattr(render, "run_ffmpeg", run)
    settings = Settings(voiceover_enabled=False, bgm_disabled=True)

    with pytest.raises(RuntimeError, match="synthetic final-mix failure"):
        render.render_video(script, settings, ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")

    assert not ws.output_path(tmp_path / "out").exists()
    assert not ws.render_fingerprint_path.exists()


@pytest.mark.parametrize("rate", [24, 25, 30, 60])
def test_frame_rate_reaches_both_ffmpeg_passes(rate):
    settings = Settings(frame_rate=rate)
    normalise = render.normalise_command("clip.mp4", "out.mp4", 3, settings.resolution, settings.frame_rate)
    assert f"fps={rate},setsar=1" in normalise[normalise.index("-filter_complex")+1]
    mix = render.mix_command("video.mp4", "voice.wav", None, "out.mp4", 3, settings)
    assert mix[mix.index("-r")+1] == str(rate)


def test_default_frame_rate_keeps_existing_arguments():
    settings = Settings()
    normalise = render.normalise_command("clip.mp4", "out.mp4", 3, settings.resolution, settings.frame_rate)
    assert normalise == ["-i", "clip.mp4", "-filter_complex",
        "[0:v]trim=end=3.000000,setpts=(PTS-STARTPTS)/1.000000[main_raw];"
        "[main_raw]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1[main_fit];"
        "[main_fit]tpad=stop_mode=clone:stop_duration=1.000000[video]",
        "-map", "[video]", "-t", "3",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "out.mp4"]
    mix = render.mix_command("video.mp4", "voice.wav", None, "out.mp4", 3, settings)
    assert mix[mix.index("-pix_fmt"):mix.index("-pix_fmt")+4] == ["-pix_fmt", "yuv420p", "-r", "30"]


def test_render_plans_fill_and_framing_per_scene(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path / "temp", "topic")
    script = {"title": "Plan", "scenes": [{}, {}, {}]}
    write_json(ws.script, script)
    write_json(ws.sources, [{"scene_index": i} for i in range(1, len(script["scenes"]) + 1)])
    write_json(ws.durations, [4, 10, 6])
    write_json(ws.sources, [
        {"scene_index": 1, "provider": "pexels"},
        {"scene_index": 2, "provider": "pexels", "fill": {"provider": "pixabay"}},
        {"scene_index": 3, "provider": "unsplash"},
    ])
    for index in range(1, 4):
        ws.clip(index).touch()
    ws.path("clips/fill_02.mp4").touch()
    info = {"scene_01.mp4": (9, 1920, 1080), "scene_02.mp4": (3, 1920, 1080),
            "fill_02.mp4": (2, 1080, 1920), "scene_03.mp4": (2, 1080, 1920)}
    monkeypatch.setattr(render, "clip_info", lambda path: info[Path(path).name])
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    calls = []
    monkeypatch.setattr(render, "run_ffmpeg", lambda args, cwd: (calls.append(args), Path(args[-1]).touch()))
    settings = Settings(video_format="vertical", voiceover_enabled=False, bgm_disabled=True)
    render.render_video(script, settings, ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    plans = read_json(ws.path("render/fill_plan.json"))
    assert [plan["scene"] for plan in plans] == [1, 2, 3]
    assert plans[0]["fits"] == {"main": "blur"} and plans[0]["hold_seconds"] == 0
    assert plans[1]["fill_seconds"] == 2 and plans[1]["hold_seconds"] == pytest.approx(4)
    assert plans[1]["fits"] == {"main": "blur", "fill": "crop"}
    assert plans[2]["still"] and plans[2]["hold_seconds"] == 4
    assert all("-stream_loop" not in args for args in calls)
    assert "fill_02.mp4" in " ".join(map(str, calls[1]))


def _rendered_workspace(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path / "temp", "topic")
    script = {"title": "My Video", "scenes": [{}]}
    write_json(ws.script, script)
    write_json(ws.sources, [{"scene_index": 1}])
    write_json(ws.durations, [2])
    ws.clip(1).write_bytes(b"clip one")
    ws.voiceover.touch()
    ws.subtitles.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(render, "probe_duration", lambda _: 2)
    run = Mock(side_effect=lambda args, cwd: Path(args[-1]).touch())
    monkeypatch.setattr(render, "run_ffmpeg", run)
    render.render_video(script, Settings(), ws, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    return ws, script, run


def test_edited_manifest_makes_only_the_render_step_stale(monkeypatch, tmp_path):
    ws, _script, _run = _rendered_workspace(monkeypatch, tmp_path)
    out = tmp_path / "out"
    assert ws.done("render", out, render_options=render.workspace_fingerprint(Settings(), ws))
    manifest = read_json(ws.timeline)
    manifest["scenes"][0]["layers"][0]["in"] = 0.5
    manifest["scenes"][0]["layers"][0]["out"] = 2.5
    write_json(ws.timeline, manifest)
    assert not ws.done("render", out, render_options=render.workspace_fingerprint(Settings(), ws))
    assert ws.done("script") and ws.done("broll")


def test_unchanged_inputs_keep_the_render_done(monkeypatch, tmp_path):
    ws, _script, run = _rendered_workspace(monkeypatch, tmp_path)
    calls = run.call_count
    fingerprint = render.workspace_fingerprint(Settings(), ws)
    assert fingerprint["timeline_sha256"] and ws.done("render", tmp_path / "out", render_options=fingerprint)
    assert run.call_count == calls


def test_legacy_run_without_manifest_renders_once_then_is_done(monkeypatch, tmp_path):
    ws, script, run = _rendered_workspace(monkeypatch, tmp_path)
    out = tmp_path / "out"
    legacy = read_json(ws.render_fingerprint_path)
    legacy.pop("timeline_sha256")
    write_json(ws.render_fingerprint_path, legacy)
    ws.timeline.unlink()
    fingerprint = render.workspace_fingerprint(Settings(), ws)
    assert fingerprint["timeline_sha256"] is None
    assert not ws.done("render", out, render_options=fingerprint)
    render.render_video(script, Settings(), ws, out, tmp_path / "bgm", tmp_path / "fonts")
    assert ws.timeline.is_file()
    assert ws.done("render", out, render_options=render.workspace_fingerprint(Settings(), ws))


def test_pruned_legacy_run_stays_done_without_a_manifest(monkeypatch, tmp_path):
    ws, _script, _run = _rendered_workspace(monkeypatch, tmp_path)
    legacy = read_json(ws.render_fingerprint_path)
    legacy.pop("timeline_sha256")
    write_json(ws.render_fingerprint_path, legacy)
    ws.timeline.unlink()
    write_json(ws.path("pruned.json"), {"pruned": True})
    assert "timeline_sha256" not in render.workspace_fingerprint(Settings(), ws)
