"""HTTP contract for frame_fit and the post-render quality report."""
from pathlib import Path
import sys
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app import options as option_module
from pipeline.config import Settings

FAKE = Path(__file__).resolve().parents[1] / "fixtures/fake_pipeline.py"


@pytest.fixture
def client(tmp_path, database_engine, quick_login, monkeypatch):
    monkeypatch.setattr(option_module.edge_tts, "list_voices", AsyncMock(side_effect=ConnectionError()))
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)) as session:
        quick_login(session)
        monkeypatch.setattr(session.app.state.runner, "enqueue", lambda job: None)
        yield session


def test_frame_fit_is_stored_and_passed_to_the_worker(client, monkeypatch):
    assert client.post("/api/jobs", json={"topic": "Ocean", "frame_fit": "stretch"}).status_code == 422
    for value in ("auto", "crop", "blur"):
        job = client.post("/api/jobs", json={"topic": "Ocean", "frame_fit": value}).json()
        assert job["options"]["frame_fit"] == value
        stored = client.app.state.store.get(job["id"])
        command = client.app.state.runner.command_for(stored)
        assert command[command.index("--frame-fit") + 1] == value
    # Legacy jobs have no stored choice and use the installation default.
    stored.options.pop("frame_fit")
    assert "--frame-fit" not in client.app.state.runner.command_for(stored)
    monkeypatch.setattr(client.app.state.options, "settings", lambda: Settings(frame_fit="blur"))
    assert client.post("/api/jobs", json={"topic": "Ocean"}).json()["options"]["frame_fit"] == "blur"


def test_fill_credits_roundtrip_without_private_data(client):
    from pipeline.workspace import write_json
    store = client.app.state.store
    job = client.post("/api/jobs", json={"topic": "Ocean"}).json()
    credit = dict(provider="pixabay", video_id="9", page_url="https://pixabay.com/videos/9/", author="Creator",
                  keyword="ocean", license_url="https://pixabay.com/service/license-summary/")
    source = dict(scene_index=1, provider="pexels", video_id="1", page_url="https://www.pexels.com/video/1/",
                  author="Creator", keyword="ocean", fill={**credit, "download_url": "PRIVATE"})
    write_json(store.workspace(job["id"]).sources, [source])
    response = client.get(f"/api/jobs/{job['id']}/sources")
    assert response.json()[0]["fill"] == credit and "PRIVATE" not in response.text
    store.replace_sources(job["id"], [source])
    assert client.get(f"/api/jobs/{job['id']}/sources").json()[0]["fill"] == credit
    write_json(store.workspace(job["id"]).sources, [{**source, "fill": {"provider": "evil"}}])
    assert "fill" not in client.get(f"/api/jobs/{job['id']}/sources").json()[0]


def test_quality_report_route(client):
    from pipeline.workspace import write_json
    store = client.app.state.store
    job = client.post("/api/jobs", json={"topic": "Ocean"}).json()
    report = {"version": 1, "status": "warnings", "created_at": "2026-12-04T10:00:00+00:00",
              "checks": [{"id": "black_frames", "ok": False, "message": "Black picture from 0:12.0 to 0:13.2.",
                          "details": {"start": 12.0, "end": 13.2, "path": "C:\private", "scene": "x"}}],
              "command": "ffmpeg -i C:\private"}
    path = store.workspace(job["id"]).path("qa.json")
    write_json(path, report)
    # Not succeeded yet: no report even though the file exists.
    assert client.get(f"/api/jobs/{job['id']}/qa").json() == {"detail": "Quality report not available"}
    stored = store.get(job["id"])
    stored.status = "succeeded"
    store.save(stored)
    response = client.get(f"/api/jobs/{job['id']}/qa")
    assert response.status_code == 200
    assert response.json() == {"version": 1, "status": "warnings", "created_at": "2026-12-04T10:00:00+00:00",
                               "checks": [{"id": "black_frames", "ok": False,
                                           "message": "Black picture from 0:12.0 to 0:13.2.",
                                           "details": {"start": 12.0, "end": 13.2}}]}
    assert "private" not in response.text
    path.unlink()
    missing = client.get(f"/api/jobs/{job['id']}/qa")
    assert missing.status_code == 404 and missing.json() == {"detail": "Quality report not available"}
    write_json(path, {"version": 9})
    assert client.get(f"/api/jobs/{job['id']}/qa").status_code == 404
    write_json(path, report)
    assert client.post("/api/auth/dev/quick-login", json={"account": "tenant-b"},
                       headers={"Origin": "http://localhost:3000"}).status_code == 200
    other = client.get(f"/api/jobs/{job['id']}/qa")
    assert other.status_code == 404 and other.json() == {"detail": "Job not found"}


def test_quality_report_requires_sign_in(tmp_path, database_engine, monkeypatch):
    monkeypatch.setattr(option_module.edge_tts, "list_voices", AsyncMock(side_effect=ConnectionError()))
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)) as session:
        assert session.get("/api/jobs/anything/qa").status_code == 401
