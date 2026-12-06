import json
import copy
from pathlib import Path

import pytest

from pipeline.timeline import TimelineError, build_or_reuse, media_sha256, validate


@pytest.fixture
def timeline_files(tmp_path):
    workspace = tmp_path / "run"
    (workspace / "clips").mkdir(parents=True)
    (workspace / "audio").mkdir()
    (workspace / "render").mkdir()
    (workspace / "clips/scene_01.mp4").write_bytes(b"video")
    (workspace / "audio/voiceover.wav").write_bytes(b"voice")
    (workspace / "render/subs.srt").write_text("1\n", encoding="utf-8")
    bgm = tmp_path / "assets/bgm"
    bgm.mkdir(parents=True)
    (bgm / "music.mp3").write_bytes(b"music")
    manifest = {
        "version": 1,
        "inputs": "a" * 64,
        "canvas": {"width": 1080, "height": 1920, "fps": 30, "format": "vertical"},
        "duration": 2.0,
        "scenes": [{
            "index": 1, "start": 0.0, "duration": 2.0,
            "layers": [{"kind": "video", "file": "clips/scene_01.mp4",
                        "source": {"scene_index": 1, "role": "main"},
                        "in": 0.0, "out": 2.0, "speed": 1.0, "fit": "crop"}],
            "hold": 0.0,
            "effects": {"motion": "none", "fade_in": 0.0, "fade_out": 0.0,
                         "cutaway": None, "key_text": None},
        }],
        "audio": {"voiceover": "audio/voiceover.wav", "clip_bed": None,
                  "music": {"track": "music.mp3", "volume": 0.12, "ducking": True}},
        "captions": {"file": "render/subs.srt", "style": "outline", "burn": True},
    }
    return manifest, workspace, bgm


def test_validate_accepts_complete_manifest(timeline_files):
    manifest, workspace, bgm = timeline_files
    assert validate(manifest, workspace, bgm) is manifest


def test_validate_accepts_creator_clip_audio_bed(timeline_files):
    manifest, workspace, bgm = timeline_files
    (workspace / "audio/clip_bed.wav").write_bytes(b"clip bed")
    manifest["audio"]["clip_bed"] = {"file": "audio/clip_bed.wav", "volume": 0.35}
    assert validate(manifest, workspace, bgm) is manifest


def test_validate_rejects_invalid_creator_clip_audio_bed(timeline_files):
    manifest, workspace, bgm = timeline_files
    (workspace / "audio/clip_bed.wav").write_bytes(b"clip bed")
    manifest["audio"]["clip_bed"] = {"file": "audio/clip_bed.wav", "volume": -0.1}
    with pytest.raises(TimelineError, match="out of range"):
        validate(manifest, workspace, bgm)


@pytest.mark.parametrize("location", ["../secret.mp4", "C:/secret.mp4", "/secret.mp4"])
def test_validate_rejects_traversal_and_absolute_layer_paths(timeline_files, location):
    manifest, workspace, bgm = timeline_files
    manifest["scenes"][0]["layers"][0]["file"] = location
    with pytest.raises(TimelineError, match="inside the run workspace"):
        validate(manifest, workspace, bgm)


def test_validate_rejects_unknown_keys_at_nested_levels(timeline_files):
    manifest, workspace, bgm = timeline_files
    manifest["scenes"][0]["effects"]["surprise"] = True
    with pytest.raises(TimelineError, match="unknown keys"):
        validate(manifest, workspace, bgm)


def test_validate_rejects_missing_layer_file(timeline_files):
    manifest, workspace, bgm = timeline_files
    manifest["scenes"][0]["layers"][0]["file"] = "clips/missing.mp4"
    with pytest.raises(TimelineError, match="does not exist"):
        validate(manifest, workspace, bgm)


def test_validate_rejects_symlink_that_escapes_workspace(timeline_files, tmp_path):
    manifest, workspace, bgm = timeline_files
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"private")
    link = workspace / "clips/linked.mp4"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("filesystem does not allow creating symlinks")
    manifest["scenes"][0]["layers"][0]["file"] = "clips/linked.mp4"
    with pytest.raises(TimelineError, match="escapes the run workspace"):
        validate(manifest, workspace, bgm)


def test_validate_rejects_layer_timing_mismatch(timeline_files):
    manifest, workspace, bgm = timeline_files
    manifest["scenes"][0]["layers"][0]["out"] = 1.0
    with pytest.raises(TimelineError, match="does not sum"):
        validate(manifest, workspace, bgm)


def test_validate_rejects_music_outside_assets_bgm(timeline_files):
    manifest, workspace, bgm = timeline_files
    manifest["audio"]["music"]["track"] = "../outside.mp3"
    with pytest.raises(TimelineError, match="plain file name"):
        validate(manifest, workspace, bgm)


def test_media_hash_cache_uses_size_and_mtime(tmp_path):
    media = tmp_path / "clip.mp4"
    cache = tmp_path / "render/media_hashes.json"
    media.write_bytes(b"clip")
    expected = media_sha256(media, cache)
    assert json.loads(cache.read_text(encoding="utf-8"))[str(media.resolve())]["sha256"] == expected
    assert media_sha256(media, cache) == expected
    media.write_bytes(b"new clip")
    assert media_sha256(media, cache) != expected


def test_build_or_reuse_preserves_manual_clip_swap_and_music_choice(timeline_files, tmp_path):
    manifest, workspace, bgm = timeline_files
    second_clip = workspace / "clips/scene_02.mp4"
    second_clip.write_bytes(b"reviewed clip")
    manifest_path = workspace / "timeline.json"
    calls = []

    def builder():
        calls.append(True)
        return copy.deepcopy(manifest)

    built, reused = build_or_reuse(manifest_path, {"topic": "ocean"}, builder,
                                   workspace, bgm, cache_path=workspace / "render/media_hashes.json")
    assert not reused and built["audio"]["music"]["track"] == "music.mp3"
    edited = json.loads(manifest_path.read_text(encoding="utf-8"))
    edited["scenes"][0]["layers"][0]["file"] = "clips/scene_02.mp4"
    manifest_path.write_text(json.dumps(edited), encoding="utf-8")
    reused_manifest, reused = build_or_reuse(manifest_path, {"topic": "ocean"}, builder,
                                              workspace, bgm, cache_path=workspace / "render/media_hashes.json")
    assert reused
    assert reused_manifest["scenes"][0]["layers"][0]["file"] == "clips/scene_02.mp4"
    assert reused_manifest["audio"]["music"]["track"] == "music.mp3"
    assert len(calls) == 1


def test_build_or_reuse_rebuilds_and_logs_changed_inputs(timeline_files, caplog):
    caplog.set_level("INFO")
    manifest, workspace, bgm = timeline_files
    manifest_path = workspace / "timeline.json"
    calls = []

    def builder():
        calls.append(True)
        return copy.deepcopy(manifest)

    build_or_reuse(manifest_path, {"topic": "first"}, builder, workspace, bgm)
    result, reused = build_or_reuse(manifest_path, {"topic": "second"}, builder, workspace, bgm)
    assert not reused and result["inputs"] != "a" * 64
    assert len(calls) == 2
    assert "rebuilding manifest" in caplog.text


def test_build_or_reuse_rebuilds_if_recorded_track_is_missing(timeline_files, caplog):
    caplog.set_level("INFO")
    manifest, workspace, bgm = timeline_files
    manifest_path = workspace / "timeline.json"
    calls = []

    def builder():
        calls.append(True)
        built = copy.deepcopy(manifest)
        if not (bgm / "music.mp3").is_file():
            built["audio"]["music"] = None
        return built

    build_or_reuse(manifest_path, {"topic": "same"}, builder, workspace, bgm)
    (bgm / "music.mp3").unlink()
    result, reused = build_or_reuse(manifest_path, {"topic": "same"}, builder, workspace, bgm)
    assert not reused and result["audio"]["music"] is None
    assert "recorded media is missing" in caplog.text


def test_random_music_stays_the_same_across_re_renders(tmp_path, monkeypatch):
    from pipeline import render
    from pipeline.config import Settings
    from pipeline.workspace import Workspace, read_json, write_json

    ws = Workspace.create(tmp_path / "temp", "topic")
    script = {"title": "Music", "scenes": [{"narration": "Hello.", "visual_keyword": "sea"}]}
    write_json(ws.script, script)
    write_json(ws.sources, [{"scene_index": 1}])
    write_json(ws.durations, [2])
    ws.voiceover.write_bytes(b"voice")
    ws.clip(1).parent.mkdir(parents=True, exist_ok=True)
    ws.clip(1).write_bytes(b"clip")
    bgm = tmp_path / "bgm"
    bgm.mkdir()
    for name in ("a.mp3", "b.mp3", "c.mp3"):
        (bgm / name).write_bytes(name.encode())
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(render, "probe_duration", lambda _: 2)
    monkeypatch.setattr(render, "run_ffmpeg", lambda args, cwd=None: Path(args[-1]).touch())
    wanted = {"name": "a.mp3"}
    monkeypatch.setattr(render.random, "choice",
                        lambda tracks: next(path for path in tracks if path.name == wanted["name"]))

    def track(**overrides):
        settings = Settings(subtitles_enabled=False, **overrides)
        render.render_video(script, settings, ws, tmp_path / "out", bgm, tmp_path / "fonts")
        return read_json(ws.timeline)["audio"]["music"]["track"]

    assert track() == "a.mp3"
    wanted["name"] = "b.mp3"   # a fresh random pick would now differ
    assert track(effects_mode="subtle") == "a.mp3"      # inputs changed: rebuilt, same music
    inputs = read_json(ws.timeline)["inputs"]
    assert track(effects_mode="subtle") == "a.mp3"      # unchanged: reused, not rebuilt again
    assert read_json(ws.timeline)["inputs"] == inputs
    assert track(bgm_file=str(bgm / "c.mp3")) == "c.mp3"  # a named track always wins
