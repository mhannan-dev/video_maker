import asyncio

import pytest

from pipeline import custom_media
from app import uploads
from app.uploads import UploadError, UploadStore, public

WS = "ws-1"


def metadata(video=True, audio=True, duration="12.5", width=1280, height=720):
    streams = []
    if video:
        streams.append({"codec_type": "video", "width": width, "height": height})
    if audio:
        streams.append({"codec_type": "audio"})
    return {"streams": streams, "format": {"duration": duration}}


async def chunks(*parts):
    for part in parts:
        yield part


def receive(store, kind, filename, *parts, workspace=WS):
    return asyncio.run(store.receive(workspace, kind, filename, chunks(*parts)))


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(custom_media, "probe", lambda path: metadata())
    return UploadStore(tmp_path)


def files(store):
    folder = store.base / WS
    return sorted(path.name for path in folder.iterdir()) if folder.exists() else []


def test_valid_clip_is_recorded_without_server_paths(store):
    record = receive(store, "clip", "product.mp4", b"abc", b"def")
    shown = public(record)
    assert shown["kind"] == "clip" and shown["filename"] == "product.mp4"
    assert shown["size_bytes"] == 6 and shown["duration"] == 12.5
    assert (shown["width"], shown["height"], shown["has_audio"]) == (1280, 720, True)
    assert shown["used_by_job"] is None and len(shown["id"]) == 32
    assert "file" not in shown
    assert files(store) == sorted([f"{record['id']}.mp4", f"{record['id']}.json"])
    assert store.get(WS, record["id"])["id"] == record["id"]


def test_valid_voice_upload(store, monkeypatch):
    monkeypatch.setattr(custom_media, "probe", lambda path: metadata(video=False))
    record = receive(store, "voice", "take-1.m4a", b"voice")
    assert record["kind"] == "voice" and record["width"] is None and record["has_audio"]


@pytest.mark.parametrize("kind,name,probed,message", [
    ("clip", "a.mp4", metadata(video=False), "no video picture"),
    ("voice", "a.wav", metadata(audio=False), "no sound"),
    ("clip", "a.mp4", metadata(duration="601"), "no longer than 10 minutes"),
    ("voice", "a.mp3", metadata(video=False, duration="901"), "no longer than 15 minutes"),
    ("clip", "a.mp4", metadata(duration=None), "length could not be read"),
])
def test_unusable_media_is_rejected_and_not_kept(store, monkeypatch, kind, name, probed, message):
    monkeypatch.setattr(custom_media, "probe", lambda path: probed)
    with pytest.raises(UploadError, match=message) as error:
        receive(store, kind, name, b"x")
    assert error.value.status == 422 and error.value.loc == ("body", "file")
    assert files(store) == []


def test_unreadable_media_is_rejected(store, monkeypatch):
    def broken(path):
        raise RuntimeError("ffprobe failed on C:/secret/path")
    monkeypatch.setattr(custom_media, "probe", broken)
    with pytest.raises(UploadError, match="could not be read as media"):
        receive(store, "clip", "a.mp4", b"x")
    assert files(store) == []


@pytest.mark.parametrize("kind,name,loc", [
    ("photo", "a.mp4", ("query", "kind")),
    ("clip", "a.mp3", ("query", "filename")),
    ("voice", "a.mp4", ("query", "filename")),
    ("clip", "", ("query", "filename")),
    ("clip", "../a.mp4", ("query", "filename")),
    ("clip", "dir\\a.mp4", ("query", "filename")),
])
def test_wrong_kind_or_name_is_rejected_before_reading(store, kind, name, loc):
    with pytest.raises(UploadError) as error:
        receive(store, kind, name, b"x")
    assert error.value.loc == loc and files(store) == []


def test_oversized_upload_leaves_no_partial_file(store, monkeypatch):
    monkeypatch.setitem(uploads.LIMITS, "voice", (5, 900.0, (".mp3",), "audio"))
    with pytest.raises(UploadError) as error:
        receive(store, "voice", "a.mp3", b"abc", b"def")
    assert error.value.status == 413
    assert files(store) == []


def test_workspace_scoping_and_path_escape(store):
    record = receive(store, "clip", "a.mp4", b"x")
    assert store.get("other-ws", record["id"]) is None
    assert store.get(WS, "../" + record["id"]) is None
    assert store.get(WS, "not-an-id") is None
    with pytest.raises(UploadError):
        store.folder("../escape")
    tampered = dict(record, file="../../outside.mp4")
    assert store.path(WS, tampered) is None


def test_delete_unused_and_refuse_used(store, tmp_path):
    first = receive(store, "clip", "a.mp4", b"x")
    assert store.delete(WS, first["id"]) is True and files(store) == []
    assert store.delete(WS, first["id"]) is False
    second = receive(store, "clip", "b.mp4", b"y")
    job = tmp_path / "job"
    job.mkdir()
    relative = store.copy_into(WS, second, job)
    assert (job / relative).read_bytes() == b"y"
    store.mark_used(WS, second["id"], "job-1")
    with pytest.raises(UploadError) as error:
        store.delete(WS, second["id"])
    assert error.value.status == 409
    assert store.get(WS, second["id"])["used_by_job"] == "job-1"


@pytest.mark.integration
def test_real_ffmpeg_clip_and_voice_are_probed(tmp_path):
    from pipeline.media import run_ffmpeg
    clip = tmp_path / "clip.mp4"
    run_ffmpeg(["-y", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=25", "-f", "lavfi",
                "-i", "sine=frequency=440:sample_rate=48000", "-t", "2", "-shortest",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)])
    voice = tmp_path / "voice.wav"
    run_ffmpeg(["-y", "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000", "-t", "1", str(voice)])
    store = UploadStore(tmp_path / "root")
    record = receive(store, "clip", "clip.mp4", clip.read_bytes())
    assert (record["width"], record["height"], record["has_audio"]) == (320, 180, True)
    assert 1.5 < record["duration"] < 2.5
    sound = receive(store, "voice", "voice.wav", voice.read_bytes())
    assert sound["width"] is None and 0.5 < sound["duration"] < 1.5
    with pytest.raises(UploadError, match="no video picture"):
        receive(store, "clip", "voice.mp4", voice.read_bytes())


def test_an_upload_pruned_before_the_job_copies_it_is_a_field_error(store, tmp_path):
    record = receive(store, "clip", "clip.mp4", b"clip")
    store.path(WS, record).unlink()   # retention removed it after the request was checked
    workspace = tmp_path / "job"
    workspace.mkdir()
    with pytest.raises(UploadError, match="expired") as caught:
        store.copy_into(WS, record, workspace)
    assert caught.value.status == 422 and caught.value.loc == ("body", "scene_clips")
