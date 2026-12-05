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
    with pytest.raises(ValueError, match="PEXELS_API_KEY"):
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
