import pytest

from pipeline import custom_media
from app import uploads
from tests.api.test_api import client, wait_job  # noqa: F401  (pytest fixture and helper)


def probed(kind="clip"):
    streams = [{"codec_type": "audio"}]
    if kind == "clip":
        streams.insert(0, {"codec_type": "video", "width": 1920, "height": 1080})
    return {"streams": streams, "format": {"duration": "8.0"}}


@pytest.fixture(autouse=True)
def fake_probe(monkeypatch):
    monkeypatch.setattr(custom_media, "probe", lambda path: probed("voice" if str(path).endswith("voice") else "clip"))


def upload(client, kind="clip", filename="product.mp4", body=b"media-bytes", **kwargs):
    return client.post("/api/uploads", params={"kind": kind, "filename": filename}, content=body, **kwargs)


def test_upload_returns_public_record(client):
    response = upload(client)
    assert response.status_code == 201, response.text
    record = response.json()
    assert set(record) == {"id", "kind", "filename", "size_bytes", "duration", "width", "height",
                           "has_audio", "created_at", "used_by_job"}
    assert (record["kind"], record["filename"], record["size_bytes"]) == ("clip", "product.mp4", 11)
    assert (record["width"], record["height"], record["duration"]) == (1920, 1080, 8.0)


def test_upload_validation_locations(client, monkeypatch):
    wrong_kind = upload(client, kind="photo")
    assert wrong_kind.status_code == 422 and wrong_kind.json()["detail"][0]["loc"] == ["query", "kind"]
    wrong_name = upload(client, filename="notes.txt")
    assert wrong_name.status_code == 422 and wrong_name.json()["detail"][0]["loc"] == ["query", "filename"]
    monkeypatch.setattr(custom_media, "probe", lambda path: {"streams": [{"codec_type": "audio"}],
                                                        "format": {"duration": "3"}})
    silent_picture = upload(client)
    assert silent_picture.status_code == 422
    assert silent_picture.json()["detail"][0]["loc"] == ["body", "file"]
    assert "no video picture" in silent_picture.json()["detail"][0]["msg"]


def test_oversized_upload_is_413(client, monkeypatch):
    monkeypatch.setitem(uploads.LIMITS, "clip", (4, 600.0, (".mp4",), "video"))
    response = upload(client, body=b"0123456789")
    assert response.status_code == 413
    assert list((client.app.state.uploads.base).rglob("*.part")) == []


def test_auth_and_csrf_rules(client):
    assert upload(client, headers={"X-CSRF-Token": "invalid"}).status_code == 403
    client.cookies.clear()
    assert upload(client).status_code == 401


def test_delete_own_unused_upload_and_hide_other_workspaces(client):
    record = upload(client).json()
    store = client.app.state.uploads
    other = store.base / "someone-else"
    other.mkdir(parents=True)
    foreign = {**record, "id": "f" * 32, "file": "f" * 32 + ".mp4"}
    uploads.write_json(other / f"{'f' * 32}.json", foreign)
    (other / foreign["file"]).write_bytes(b"x")
    assert client.delete(f"/api/uploads/{'f' * 32}").status_code == 404
    assert (other / foreign["file"]).exists()
    assert client.delete(f"/api/uploads/{record['id']}").status_code == 204
    assert client.delete(f"/api/uploads/{record['id']}").status_code == 404


def test_delete_used_upload_is_409(client):
    record = upload(client).json()
    store = client.app.state.uploads
    workspace = next(path.name for path in store.base.iterdir())
    store.mark_used(workspace, record["id"], "job-1")
    response = client.delete(f"/api/uploads/{record['id']}")
    assert response.status_code == 409
    assert response.json()["detail"] == "This upload is already used by a job"
