from unittest.mock import Mock

import pytest

from pipeline import broll, custom_media
from pipeline.config import Settings
from pipeline.render import render_fingerprint
from pipeline.stock_search import broll_settings
from pipeline.workspace import Workspace, read_json, write_json

SCRIPT = {"title": "Review", "scenes": [
    {"narration": "The phone is fast.", "visual_keyword": "phone"},
    {"narration": "The battery lasts two days.", "visual_keyword": "battery"},
    {"narration": "The camera is great.", "visual_keyword": "camera"},
    {"narration": "Buy it.", "visual_keyword": "shopping"}]}


def stock(index, provider="pixabay"):
    return broll.Visual(provider, str(index), f"https://{provider}.test/{index}", "Creator", "kw",
                        f"https://cdn.test/{index}", 1280, 720)


def fake_ffmpeg(calls):
    def run(args, cwd=None):
        calls.append(args)
        open(args[-1], "wb").write(b"media")
    return run


def creator_workspace(tmp_path, clips, voice=False):
    workspace = Workspace.create(tmp_path, "review")
    write_json(workspace.script, SCRIPT)
    uploads = workspace.path("uploads")
    uploads.mkdir()
    manifest = {"version": 1, "voice": None, "clips": []}
    for scene, keep in clips:
        name = f"{scene:032x}.mov"
        (uploads / name).write_bytes(b"clip")
        manifest["clips"].append({"scene": scene, "file": f"uploads/{name}", "keep_audio": keep,
                                  "upload_id": f"{scene:032x}"})
    if voice:
        (uploads / ("f" * 32 + ".wav")).write_bytes(b"voice")
        manifest["voice"] = {"file": "uploads/" + "f" * 32 + ".wav", "upload_id": "f" * 32}
    write_json(workspace.path("custom_media.json"), manifest)
    return workspace


@pytest.fixture
def media(monkeypatch):
    calls = []
    monkeypatch.setattr(custom_media, "run_ffmpeg", fake_ffmpeg(calls))
    monkeypatch.setattr(custom_media, "probe", lambda path: {"streams": [{"codec_type": "video"},
                                                                         {"codec_type": "audio"}]})
    return calls


def test_mixed_job_searches_stock_only_for_unassigned_scenes(tmp_path, monkeypatch, media):
    workspace = creator_workspace(tmp_path, [(1, False), (3, True)])
    search = Mock(side_effect=lambda keyword, key, settings: [stock(len(search.call_args_list), "pixabay")])
    monkeypatch.setattr(broll, "search_pixabay", search)
    monkeypatch.setattr(broll, "download", lambda url, path: path.write_bytes(b"video"))
    settings = Settings(pixabay_api_key="q")
    records = broll.source_broll(SCRIPT, settings, workspace)
    assert [call.args[0] for call in search.call_args_list] == ["battery", "shopping"]
    assert [record["provider"] for record in records] == ["user", "pixabay", "user", "pixabay"]
    first, third = records[0], records[2]
    assert first == {"scene_index": 1, "kind": "video", "provider": "user", "video_id": f"{1:032x}",
                     "author": "You", "page_url": "", "license_url": None, "keyword": "phone",
                     "file": "clips/scene_01.mp4", "keep_audio": False}
    assert third["keep_audio"] is True
    assert workspace.clip(1).is_file() and workspace.clip(3).is_file()
    assert custom_media.clip_audio_path(workspace, 3).is_file()
    assert not custom_media.clip_audio_path(workspace, 1).exists()
    assert all("-an" in call for call in media if str(call[-1]).endswith(".mp4"))
    inputs = read_json(workspace.path("broll_inputs.json"))
    assert inputs["custom_clips"] == [{"scene": 1, "upload_id": f"{1:032x}", "keep_audio": False},
                                      {"scene": 3, "upload_id": f"{3:032x}", "keep_audio": True}]
    # Resume: unchanged settings and manifest reuse the B-roll.
    assert workspace.done("broll", render_options=render_fingerprint(settings),
                          broll_options=broll_settings(settings))


def test_changed_assignment_rebuilds_broll(tmp_path, monkeypatch, media):
    workspace = creator_workspace(tmp_path, [(1, False), (2, False), (3, False), (4, False)])
    settings = Settings()
    broll.source_broll(SCRIPT, settings, workspace)
    options = dict(render_options=render_fingerprint(settings), broll_options=broll_settings(settings))
    assert workspace.done("broll", **options)
    manifest = read_json(workspace.path("custom_media.json"))
    manifest["clips"][0]["keep_audio"] = True
    write_json(workspace.path("custom_media.json"), manifest)
    assert not workspace.done("broll", **options)


def test_every_scene_assigned_needs_no_stock_provider(tmp_path, media):
    workspace = creator_workspace(tmp_path, [(1, False), (2, False), (3, False), (4, False)])
    records = broll.source_broll(SCRIPT, Settings(fallback_cards=False), workspace)
    assert {record["provider"] for record in records} == {"user"}


def test_some_scenes_unassigned_still_need_a_visual_source(tmp_path, media):
    workspace = creator_workspace(tmp_path, [(1, False)])
    with pytest.raises(RuntimeError, match="No footage for scene"):
        broll.source_broll(SCRIPT, Settings(fallback_cards=False), workspace)


def test_kept_sound_without_an_audio_stream_is_dropped(tmp_path, monkeypatch, media):
    monkeypatch.setattr(custom_media, "probe", lambda path: {"streams": [{"codec_type": "video"}]})
    workspace = creator_workspace(tmp_path, [(1, True), (2, False), (3, False), (4, False)])
    records = broll.source_broll(SCRIPT, Settings(), workspace)
    assert records[0]["keep_audio"] is False
    assert not custom_media.clip_audio_path(workspace, 1).exists()


@pytest.mark.parametrize("change", [
    lambda m: m["clips"][0].update(file="../outside.mov"),
    lambda m: m["clips"][0].update(file="uploads/missing.mov"),
    lambda m: m["clips"][0].update(scene=0),
    lambda m: m["clips"].append(dict(m["clips"][0])),
    lambda m: m.update(version=2),
])
def test_tampered_manifest_is_rejected(tmp_path, change):
    workspace = creator_workspace(tmp_path, [(1, False)])
    manifest = read_json(workspace.path("custom_media.json"))
    change(manifest)
    write_json(workspace.path("custom_media.json"), manifest)
    with pytest.raises(ValueError):
        custom_media.load_manifest(workspace)
    assert not workspace.done("broll", render_options=render_fingerprint(Settings()),
                              broll_options=broll_settings(Settings()))


def test_jobs_without_a_manifest_are_unchanged(tmp_path):
    workspace = Workspace.create(tmp_path, "plain")
    assert custom_media.load_manifest(workspace) is None
    assert custom_media.broll_record(None) == []
    assert custom_media.narration_fingerprint(None, Settings()) is None


@pytest.fixture
def tools(monkeypatch):
    from pipeline import cli
    for name in ("ffmpeg_available", "ffprobe_available", "has_subtitles_filter"):
        monkeypatch.setattr(cli, name, lambda: True)
    monkeypatch.setattr(cli, "has_bengali_glyph", lambda *_: True)
    return cli


def test_preflight_needs_no_stock_key_with_public_sources_or_creator_clips(tmp_path, tools):
    covered = creator_workspace(tmp_path / "a", [(1, False), (2, False), (3, False), (4, False)])
    tools.preflight(Settings(fallback_cards=False), covered, resume=True)
    partial = creator_workspace(tmp_path / "b", [(1, False)])
    tools.preflight(Settings(fallback_cards=False), partial, resume=True)


def test_preflight_needs_no_tts_key_for_a_recording(tmp_path, tools):
    recorded = creator_workspace(tmp_path / "a", [], voice=True)
    tools.preflight(Settings(pexels_api_key="p", tts_provider="elevenlabs"), recorded, resume=True)
    spoken = creator_workspace(tmp_path / "b", [])
    with pytest.raises(RuntimeError, match="ELEVENLABS_API_KEY"):
        tools.preflight(Settings(pexels_api_key="p", tts_provider="elevenlabs"), spoken, resume=True)


# --- Render: hold plan, clip-sound bed, fingerprint (task 4.3) ---

def test_creator_clips_are_held_not_slowed():
    from pipeline.scene_fill import hold_plan
    short = hold_plan(5.0, 3.0)
    assert (short["speed"], short["main_seconds"], short["fill_seconds"], short["hold_seconds"]) == (1.0, 3.0, 0.0, 2.0)
    long = hold_plan(5.0, 9.0)
    assert (long["speed"], long["main_seconds"], long["hold_seconds"]) == (1.0, 5.0, 0.0)


def test_mix_without_bed_is_unchanged_and_with_bed_ducks_it_under_the_voice():
    from pipeline import render
    settings = Settings(language="en", subtitles_enabled=False)
    plain = render.mix_command("v.mp4", "voice.wav", "music.mp3", "out.mp4", 10, settings)
    assert plain == render.mix_command("v.mp4", "voice.wav", "music.mp3", "out.mp4", 10, settings, None, None)
    graph = plain[plain.index("-filter_complex") + 1]
    assert graph.startswith("[1:a]asplit=2[voice][side];[2:a]volume=0.15[music];")
    bedded = render.mix_command("v.mp4", "voice.wav", "music.mp3", "out.mp4", 10, settings, None, "audio/clip_bed.wav")
    inputs = [bedded[index + 1] for index, value in enumerate(bedded) if value == "-i"]
    assert inputs == ["v.mp4", "voice.wav", "music.mp3", "audio/clip_bed.wav"]
    graph = bedded[bedded.index("-filter_complex") + 1]
    assert "[3:a]volume=0.35[bedraw]" in graph and "[bedraw][bedside]sidechaincompress" in graph
    assert "[voicebed]asplit=2[voice][side];[2:a]volume=0.15[music]" in graph
    silent_voice = render.mix_command("v.mp4", None, None, "out.mp4", 10,
                                      Settings(voiceover_enabled=False, subtitles_enabled=False, bgm_disabled=True),
                                      None, "bed.wav")
    graph = silent_voice[silent_voice.index("-filter_complex") + 1]
    assert "[1:a]volume=0.35[bedonly];[bedonly]anull[audio];" in graph and "aac" in silent_voice
    assert silent_voice[silent_voice.index("-ac") + 1] == "2" and "-ac" not in plain


def test_fingerprint_is_unchanged_without_creator_media(tmp_path):
    from pipeline.render import render_fingerprint, workspace_fingerprint
    settings = Settings()
    plain = Workspace.create(tmp_path, "plain")
    # A workspace without a manifest yet records that state (legacy runs render once).
    assert workspace_fingerprint(settings, plain) == {**render_fingerprint(settings), "timeline_sha256": None}
    assert workspace_fingerprint(settings, None) == render_fingerprint(settings)
    kept = creator_workspace(tmp_path / "kept", [(1, True)], voice=True)
    fingerprint = workspace_fingerprint(settings, kept)
    assert fingerprint["clip_audio_volume"] == 0.35
    assert fingerprint["narration"] == {"source": "recording", "upload_id": "f" * 32, "language": settings.language}
    assert fingerprint["creator_clips"] == [{"scene": 1, "upload_id": f"{1:032x}", "keep_audio": True}]
    muted = creator_workspace(tmp_path / "muted", [(1, False)])
    assert "clip_audio_volume" not in workspace_fingerprint(settings, muted)


def test_clip_audio_volume_setting_is_bounded():
    assert Settings(clip_audio_volume=0.5).clip_audio_volume == 0.5
    with pytest.raises(ValueError, match="CLIP_AUDIO_VOLUME"):
        Settings(clip_audio_volume=1.5)


@pytest.mark.integration
def test_real_render_keeps_only_the_chosen_clip_sound(tmp_path):
    import re
    from pipeline.media import ffmpeg_available, ffprobe_available, probe_duration, run_ffmpeg
    from pipeline.render import render_video
    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")
    script = {"title": "Two clips", "scenes": [{"narration": "One.", "visual_keyword": "a"},
                                               {"narration": "Two.", "visual_keyword": "b"}]}
    workspace = Workspace.create(tmp_path / "temp", "two-clips")
    write_json(workspace.script, script)
    uploads = workspace.path("uploads")
    uploads.mkdir()
    for index, tone in ((1, 300), (2, 900)):
        run_ffmpeg(["-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25", "-f", "lavfi",
                    "-i", f"sine=frequency={tone}:sample_rate=48000", "-t", "1.2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(uploads / f"{index:032x}.mp4")])
    write_json(workspace.path("custom_media.json"), {"version": 1, "voice": None, "clips": [
        {"scene": 1, "file": f"uploads/{1:032x}.mp4", "keep_audio": False, "upload_id": f"{1:032x}"},
        {"scene": 2, "file": f"uploads/{2:032x}.mp4", "keep_audio": True, "upload_id": f"{2:032x}"}]})
    settings = Settings(output_resolution="720p", frame_rate=25, subtitles_enabled=False, bgm_disabled=True,
                        voiceover_enabled=True, clip_audio_volume=0.5)
    broll.source_broll(script, settings, workspace)
    run_ffmpeg(["-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "4", "-c:a", "pcm_s16le",
                str(workspace.voiceover)])
    write_json(workspace.durations, [2.0, 2.0])
    output = render_video(script, settings, workspace, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    assert abs(probe_duration(output) - 4.0) < 0.2

    def loudness(start):
        import subprocess
        result = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(start), "-t", "0.8", "-i", str(output),
                                 "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
        return float(re.search(r"mean_volume: (-?[\d.]+|-inf) dB", result.stderr).group(1).replace("-inf", "-200"))

    assert loudness(0.2) < -60      # scene 1: clip sound muted
    assert loudness(2.2) > -40      # scene 2: kept clip sound audible under the (silent) narration
