import pytest

from pipeline import custom_media
from app import uploads
from pipeline.workspace import read_json
from tests.api.test_api import client  # noqa: F401  (pytest fixture)

SCRIPT = {"title": "Phone review", "scenes": [
    {"narration": "The phone is fast.", "visual_keyword": "phone"},
    {"narration": "The battery lasts two days.", "visual_keyword": "battery"},
    {"narration": "The camera is great.", "visual_keyword": "camera"}]}


@pytest.fixture(autouse=True)
def fake_probe(monkeypatch):
    def probe(path):
        voice = str(path).endswith((".mp3", ".wav", ".m4a", ".part")) and "voice" in str(path)
        streams = [{"codec_type": "audio"}]
        if not str(path).endswith((".mp3", ".wav", ".m4a")):
            streams.insert(0, {"codec_type": "video", "width": 640, "height": 360})
        return {"streams": streams, "format": {"duration": "20.0"}}
    monkeypatch.setattr(custom_media, "probe", probe)


@pytest.fixture
def no_run(client, monkeypatch):
    monkeypatch.setattr(client.app.state.runner, "enqueue", lambda job: None)
    return client


def upload(client, kind, filename):
    response = client.post("/api/uploads", params={"kind": kind, "filename": filename}, content=b"bytes")
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create(client, **body):
    return client.post("/api/jobs", json={"bgm": "none", **body})


def workspace(client, job_id):
    return client.app.state.store.workspace(job_id)


def test_job_from_script_clip_and_recording(no_run):
    clip = upload(no_run, "clip", "product.mp4")
    voice = upload(no_run, "voice", "take.wav")
    response = create(no_run, script=SCRIPT, voice_upload_id=voice,
                      scene_clips=[{"scene": 3, "upload_id": clip, "keep_audio": True}])
    assert response.status_code == 201, response.text
    job = response.json()
    assert job["topic"] == "Phone review"
    options = job["options"]
    assert (options["custom_script"], options["voice_recording"], options["user_clip_count"]) == (True, True, 1)
    assert options["voiceover_enabled"] is True and options["recording_duration"] == 20.0
    ws = workspace(no_run, job["id"])
    assert read_json(ws.script) == SCRIPT
    manifest = read_json(ws.path("custom_media.json"))
    assert manifest["version"] == 1
    assert manifest["voice"]["file"].startswith("uploads/") and ws.path(manifest["voice"]["file"]).is_file()
    assert manifest["clips"] == [{"scene": 3, "file": manifest["clips"][0]["file"], "keep_audio": True,
                                  "upload_id": clip}]
    assert ws.path(manifest["clips"][0]["file"]).is_file()
    store = no_run.app.state.uploads
    owner = next(path.name for path in store.base.iterdir())
    assert store.get(owner, clip)["used_by_job"] == job["id"]
    assert no_run.delete(f"/api/uploads/{clip}").status_code == 409


def test_script_only_job_keeps_the_topic_when_given(no_run):
    response = create(no_run, topic="My own topic", script=SCRIPT)
    assert response.status_code == 201, response.text
    assert response.json()["topic"] == "My own topic"
    assert response.json()["options"]["voice_recording"] is False
    assert read_json(workspace(no_run, response.json()["id"]).path("custom_media.json"))["clips"] == []


def test_jobs_without_creator_media_are_unchanged(no_run):
    response = create(no_run, topic="Ocean")
    assert response.status_code == 201
    assert "custom_script" not in response.json()["options"]
    assert not workspace(no_run, response.json()["id"]).path("custom_media.json").exists()


def assert_422(response, field):
    assert response.status_code == 422, response.text
    assert any(error["loc"][:2] == ["body", field] for error in response.json()["detail"]), response.json()


def test_cross_field_rules(no_run):
    clip = upload(no_run, "clip", "a.mp4")
    voice = upload(no_run, "voice", "voice.mp3")
    assert_422(create(no_run), "topic")
    assert_422(create(no_run, topic="T", voice_upload_id=voice), "voice_upload_id")
    assert_422(create(no_run, topic="T", scene_clips=[{"scene": 1, "upload_id": clip}]), "scene_clips")
    assert_422(create(no_run, script=SCRIPT, voice_upload_id=clip), "voice_upload_id")
    assert_422(create(no_run, script=SCRIPT, voice_upload_id="a" * 32), "voice_upload_id")
    assert_422(create(no_run, script=SCRIPT, scene_clips=[{"scene": 4, "upload_id": clip}]), "scene_clips")
    assert_422(create(no_run, script=SCRIPT, scene_clips=[{"scene": 1, "upload_id": clip},
                                                           {"scene": 1, "upload_id": clip}]), "scene_clips")
    assert_422(create(no_run, script=SCRIPT, scene_clips=[{"scene": 1, "upload_id": voice}]), "scene_clips")
    assert_422(create(no_run, script={"title": "T", "scenes": []}), "script")
    assert_422(create(no_run, script={"title": "T", "scenes": [{"narration": " ", "visual_keyword": "k"}]}),
               "script")
    assert no_run.get("/api/jobs").json() == []


def test_failed_workspace_preparation_leaves_no_job(no_run, monkeypatch):
    clip = upload(no_run, "clip", "a.mp4")
    def broken(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(no_run.app.state.uploads, "copy_into", broken)
    with pytest.raises(OSError):
        create(no_run, script=SCRIPT, scene_clips=[{"scene": 1, "upload_id": clip}])
    assert no_run.get("/api/jobs").json() == []
    assert list(no_run.app.state.store.base.iterdir()) == []


def test_fake_job_with_creator_media_finishes_and_credits_the_clip(client):
    from tests.api.test_api import wait_job
    clip = upload(client, "clip", "product.mp4")
    response = create(client, script=SCRIPT, scene_clips=[{"scene": 2, "upload_id": clip, "keep_audio": True}])
    assert response.status_code == 201, response.text
    job = wait_job(client, response.json()["id"], "succeeded")
    assert job["steps"]["script"] in {"done", "skipped"}
    sources = client.get(f"/api/jobs/{job['id']}/sources").json()
    by_scene = {item.get("scene_index", item.get("scene")): item for item in sources}
    assert set(by_scene) == {1, 2, 3}
    assert by_scene[2]["provider"] == "user" and by_scene[2]["video_id"] == clip
    assert by_scene[1]["provider"] == "demo" and by_scene[3]["provider"] == "demo"
    assert read_json(workspace(client, job["id"]).script) == SCRIPT
