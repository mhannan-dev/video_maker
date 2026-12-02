from pathlib import Path
import json
import shutil
import sys
import time
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from pipeline.config import Settings
from app import options as option_module
from app.db import JobRecord
from app.main import create_app

FAKE = Path(__file__).resolve().parents[1] / "fixtures/fake_pipeline.py"


@pytest.fixture
def client(tmp_path, monkeypatch, database_engine, quick_login):
    monkeypatch.setenv("FAKE_STEP_DELAY", "0.03")
    monkeypatch.setattr(option_module.edge_tts, "list_voices", AsyncMock(side_effect=ConnectionError()))
    monkeypatch.setattr(option_module.media, "ffmpeg_available", lambda: False)
    monkeypatch.setattr(option_module.media, "ffprobe_available", lambda: False)
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)) as session:
        quick_login(session)
        yield session


def wait_job(client, identifier, status):
    until = time.monotonic() + 10
    while time.monotonic() < until:
        result = client.get(f"/api/jobs/{identifier}").json()
        if result["status"] == status:
            return result
        time.sleep(0.03)
    raise AssertionError(f"Job did not become {status}: {result}")


@pytest.mark.parametrize("field,value", [("topic"," "),("topic","x"*201),("duration",1000),
    ("duration",4),("format","square"),("resolution","4k"),("bgm","../secret.mp3"),
    ("bgm","C:\\secret.mp3"),("bgm","missing.mp3")])
def test_invalid_requests_create_nothing(client, field, value):
    result = client.post("/api/jobs", json={"topic":"Topic", field:value})
    assert result.status_code == 422
    assert any(field in error["loc"] for error in result.json()["detail"])
    assert client.get("/api/jobs").json() == []


def test_create_read_sources_video_ranges_and_actions(client):
    result = client.post("/api/jobs", json={"topic":"  black holes  ","duration":15,"format":"vertical","bgm":"none"})
    assert result.status_code == 201
    job = result.json()
    assert job["status"] == "queued" and job["topic"] == "black holes"
    assert job["options"]["resolution"] == "720p"
    assert client.get(f"/api/jobs/{job['id']}/video").status_code == 404
    done = wait_job(client, job["id"], "succeeded")
    assert set(done["steps"].values()) == {"done"} and done["log"]
    prefix = f"/api/jobs/{job['id']}"
    client.app.state.store.workspace(job["id"]).sources.unlink()
    sources = client.get(prefix + "/sources").json()
    assert len(sources) == 1 and sources[0]["page_url"]
    full = client.get(prefix + "/video")
    partial = client.get(prefix + "/video", headers={"Range":"bytes=100-199"})
    assert full.status_code == 200 and partial.status_code == 206
    assert partial.content == full.content[100:200]
    assert "attachment" in client.get(prefix + "/video?download=1").headers["content-disposition"]
    assert client.post(prefix + "/resume").status_code == 409
    assert client.post(prefix + "/cancel").status_code == 409


def test_sources_fall_back_to_workspace_file_before_database_copy(client):
    workspace_id = client.get("/api/auth/me").json()["workspace"]["id"]
    job = client.app.state.store.create(
        "Sources fallback", {"duration":15, "format":"landscape", "voice":"aria", "bgm":"none"},
        workspace_id=workspace_id,
    )
    records = [{"scene_index":1, "provider":"pexels", "video_id":"file-only",
                "page_url":"https://example.test/clip", "author":"Creator", "keyword":"forest"}]
    client.app.state.store.workspace(job.id).sources.write_text(
        json.dumps(records), encoding="utf-8"
    )
    response = client.get(f"/api/jobs/{job.id}/sources")
    assert response.status_code == 200 and response.json() == records


@pytest.mark.parametrize("suffix", ["", "/sources", "/video", "/cancel", "/resume"])
def test_unknown_and_traversal_ids_are_404(client, suffix):
    method = client.post if suffix in {"/cancel","/resume"} else client.get
    for identifier in ("does-not-exist", "..%2F..%2Fsecret", "20261201-000000_not-found"):
        assert method(f"/api/jobs/{identifier}{suffix}").status_code == 404


def test_options_fallback_cache_and_status(client):
    a, b = client.get("/api/options").json(), client.get("/api/options").json()
    assert a == b
    assert a["voices"][0]["name"] == "en-US-AriaNeural"
    assert a["duration_presets"] == [10,15,20,30,60]
    assert a["resolution_presets"] == [
        {"value":"720p","label":"HD · 720p"},
        {"value":"1440p","label":"2K · 1440p"},
    ]
    assert option_module.edge_tts.list_voices.call_count == 1
    status = client.get("/api/status").json()
    assert next(item for item in status if item["name"] == "DeepSeek")["ok"] is False


def test_secrets_never_in_responses_records_or_logs(client, monkeypatch):
    secret = "api-private-key-xyz-123456789"
    Settings(deepseek_api_key=secret)
    monkeypatch.setenv("FAKE_FAIL_STEP", "render")
    monkeypatch.setenv("FAKE_ERROR_TEXT", secret)
    job = client.post("/api/jobs", json={"topic":"Security test"}).json()
    wait_job(client, job["id"], "failed")
    for route in ("/api/health", "/api/status", "/api/options", "/api/jobs", f"/api/jobs/{job['id']}", f"/api/jobs/{job['id']}/sources"):
        assert secret not in client.get(route).text
    invalid = client.post("/api/jobs", json={"topic":"x","bgm":secret})
    assert invalid.status_code == 422 and secret not in invalid.text
    workspace = client.app.state.store.workspace(job["id"])
    with Session(client.app.state.engine) as session:
        stored = session.get(JobRecord, job["id"])
        assert stored is not None and secret not in str(stored.error)
    assert secret not in workspace.path("job.log").read_text()
    assert "[REDACTED]" in workspace.path("job.log").read_text()


def test_cancel_resume_failure_and_log_tail(client, monkeypatch):
    monkeypatch.setenv("FAKE_FAIL_STEP", "render")
    job = client.post("/api/jobs", json={"topic":"Resume me"}).json()
    wait_job(client, job["id"], "failed")
    monkeypatch.delenv("FAKE_FAIL_STEP")
    assert client.post(f"/api/jobs/{job['id']}/resume").status_code == 200
    done = wait_job(client, job["id"], "succeeded")
    assert done["steps"]["script"] == "skipped"
    log = client.app.state.store.workspace(job["id"]).path("job.log")
    log.write_text("\n".join(str(i) for i in range(250)))
    assert client.get(f"/api/jobs/{job['id']}").json()["log"] == [str(i) for i in range(50,250)]
    monkeypatch.setenv("FAKE_STEP_DELAY", "30")
    slow = client.post("/api/jobs", json={"topic":"Cancel me"}).json()
    wait_job(client, slow["id"], "running")
    assert client.post(f"/api/jobs/{slow['id']}/cancel").json()["status"] == "cancelled"


def test_recorded_video_cannot_escape_output(client, tmp_path):
    store = client.app.state.store
    workspace_id = client.get("/api/auth/me").json()["workspace"]["id"]
    job = store.create("Unsafe record", {"duration":15,"format":"landscape","voice":"x","bgm":"none"},
                       workspace_id=workspace_id)
    job.status, job.output_file = "succeeded", "../outside.mp4"
    store.save(job)
    assert client.get(f"/api/jobs/{job.id}/video").status_code == 404


def test_missing_workspace_keeps_job_listed_but_hides_video(client, tmp_path):
    store = client.app.state.store
    workspace_id = client.get("/api/auth/me").json()["workspace"]["id"]
    job = store.create("Missing media workspace", {
        "duration":15, "format":"landscape", "voice":"aria", "bgm":"none"
    }, workspace_id=workspace_id)
    output = tmp_path / "output" / "existing.mp4"
    output.parent.mkdir(exist_ok=True)
    output.touch()
    job.status, job.output_file = "succeeded", output.name
    store.save(job)
    shutil.rmtree(store.workspace(job.id).root)

    assert any(item["id"] == job.id for item in client.get("/api/jobs").json())
    assert client.get(f"/api/jobs/{job.id}").status_code == 200
    assert client.get(f"/api/jobs/{job.id}/video").status_code == 404


def test_job_accepts_2k_resolution(client):
    job = client.post("/api/jobs", json={"topic":"2K video","resolution":"1440p","bgm":"none"}).json()
    assert job["options"]["resolution"] == "1440p"


def test_resume_cannot_mix_demo_and_real_artifacts(tmp_path, monkeypatch, database_engine, quick_login):
    monkeypatch.setenv("VIDEO_UI_FAKE_PIPELINE", "1")
    monkeypatch.setenv("FAKE_FAIL_STEP", "render")
    monkeypatch.setenv("FAKE_STEP_DELAY", "0.01")
    with TestClient(create_app(tmp_path, [sys.executable,str(FAKE)], engine=database_engine)) as demo:
        quick_login(demo)
        job = demo.post("/api/jobs", json={"topic":"Demo mode guard"}).json()
        assert job["options"]["demo_mode"] is True
        wait_job(demo, job["id"], "failed")
        workspace_id = demo.get("/api/auth/me").json()["workspace"]["id"]
        real = demo.app.state.store.create(
            "Real run", {"duration":15,"format":"landscape","voice":"aria","bgm":"none"},
            workspace_id=workspace_id,
        )
        real.status = "interrupted"
        demo.app.state.store.save(real)
        assert demo.post(f"/api/jobs/{real.id}/resume").status_code == 409
    monkeypatch.setenv("VIDEO_UI_FAKE_PIPELINE", "0")
    with TestClient(create_app(tmp_path, [sys.executable,str(FAKE)], engine=database_engine)) as real:
        quick_login(real)
        response = real.post(f"/api/jobs/{job['id']}/resume")
        assert response.status_code == 409
        assert "original demo or real mode" in response.json()["detail"]


def test_youtube_import_selection_and_required_credits(client, monkeypatch):
    import base64
    body = {"filename":"Library track.mp3", "audio_base64":base64.b64encode(b"ID3test music").decode(),
            "title":"Library track", "artist":"Artist", "attribution_required":True, "attribution":"Credit Artist"}
    response = client.post("/api/music/youtube/import", json=body)
    assert response.status_code == 201, response.text
    track = response.json()
    assert track["filename"] in client.get("/api/options").json()["bgm_files"]
    monkeypatch.setattr(client.app.state.runner, "enqueue", lambda job:None)
    for choice in (track["filename"], "random"):
        job = client.post("/api/jobs", json={"topic":"Ocean", "bgm":choice})
        assert job.status_code == 201, job.text
        assert job.json()["options"]["bgm"] == track["filename"]
        assert job.json()["options"]["bgm_attribution"] == "Credit Artist"
    invalid = client.post("/api/music/youtube/import", json={**body,"attribution":""})
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["body","file"]
    forbidden = client.post("/api/music/youtube/import", json=body, headers={"X-CSRF-Token":"invalid"})
    assert forbidden.status_code == 403
    client.cookies.clear()
    assert client.post("/api/music/youtube/import", json=body).status_code == 401
