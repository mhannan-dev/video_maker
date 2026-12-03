"""Offline regressions for the seven video-generation audit findings."""
from datetime import datetime
import base64
import os
import sys
import time
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.jobs import JobStore
from app.main import create_app
from app.runner import JobRunner
from app.audio_library import ImportTrack, import_track
from pipeline.retention import prune_workspaces
from pipeline.workspace import Workspace, atomic_write, write_json

FAKE = Path(__file__).resolve().parents[1] / "fixtures/fake_pipeline.py"
OPTIONS = {"duration":15,"format":"landscape","voice":"en-US-AriaNeural","bgm":"none"}


@pytest.fixture
def studio(tmp_path, database_engine, quick_login, monkeypatch):
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)) as client:
        quick_login(client)
        monkeypatch.setattr(client.app.state.runner, "enqueue", lambda job: None)
        yield client


def login(client, account):
    response = client.post("/api/auth/dev/quick-login", json={"account":account},
                           headers={"Origin":"http://localhost:3000"})
    assert response.status_code == 200
    client.headers["X-CSRF-Token"] = client.cookies.get("vm_csrf")


def test_same_second_same_title_outputs_are_isolated(studio, tmp_path, monkeypatch):
    original = Workspace.create
    monkeypatch.setattr(Workspace, "create", lambda base, topic: original(
        base, topic, now=datetime(2026,12,3,10,0,0)))
    store = studio.app.state.store
    jobs = []
    for account, topic in (("demo","ocean"),("tenant-b","forest")):
        login(studio, account)
        response = studio.post("/api/jobs", json={"topic":topic,"bgm":"none"})
        assert response.status_code == 201
        job = store.get(response.json()["id"])
        ws = store.workspace(job.id)
        write_json(ws.script, {"title":"Shared title","scenes":[{}]})
        output = ws.output_path(tmp_path/"output")
        atomic_write(output, account.encode())
        job.status, job.output_file = "succeeded", output.name
        store.save(job)
        jobs.append(job)
    assert jobs[0].output_file != jobs[1].output_file
    login(studio, "demo")
    assert studio.get(f"/api/jobs/{jobs[0].id}/video").content == b"demo"
    assert studio.get(f"/api/jobs/{jobs[1].id}/video").status_code == 404
    login(studio, "tenant-b")
    assert studio.get(f"/api/jobs/{jobs[1].id}/video").content == b"tenant-b"


def test_legacy_unique_video_works_but_ambiguous_video_is_withheld(studio, tmp_path):
    store = studio.app.state.store
    first = studio.post("/api/jobs", json={"topic":"First"}).json()
    a = store.get(first["id"])
    a.status, a.output_file = "succeeded", "legacy.mp4"
    store.save(a)
    atomic_write(tmp_path/"output/legacy.mp4", b"legacy")
    assert studio.get(f"/api/jobs/{a.id}/video").content == b"legacy"
    login(studio, "tenant-b")
    b = store.get(studio.post("/api/jobs", json={"topic":"Second"}).json()["id"])
    b.status, b.output_file = "succeeded", a.output_file
    store.save(b)
    assert studio.get(f"/api/jobs/{b.id}/video").status_code == 404
    login(studio, "demo")
    assert studio.get(f"/api/jobs/{a.id}/video").status_code == 404


@pytest.mark.parametrize("status", ["queued","running","failed","cancelled","interrupted","succeeded"])
def test_managed_retention_obeys_database_state(tmp_path, database_engine, status):
    store = JobStore(tmp_path, database_engine)
    job = store.create("Retention", OPTIONS)
    ws = store.workspace(job.id)
    write_json(ws.script, {"title":"Retention","scenes":[{}]})
    atomic_write(ws.clip(1), b"needed media")
    output = ws.output_path(tmp_path/"output")
    atomic_write(output, b"old final output")
    os.utime(output, (time.time()-30*86400,)*2)
    job.status = status
    store.save(job)
    # Standalone CLI cannot know the authoritative DB state and must fail closed.
    assert not prune_workspaces(store.base, tmp_path/"output", 20).cleaned
    assert ws.clip(1).exists()
    with store.retention_candidates() as candidates:
        result = prune_workspaces(store.base, tmp_path/"output", 20, managed_candidates=candidates)
    assert (job.id in result.cleaned) == (status == "succeeded")
    assert ws.clip(1).exists() == (status != "succeeded")


def test_random_empty_library_stays_silent_after_credited_import(studio):
    job = studio.post("/api/jobs", json={"topic":"Empty music library","bgm":"random"}).json()
    assert job["options"]["bgm"] == "none"
    response = studio.post("/api/music/youtube/import", json={
        "filename":"licensed.mp3","audio_base64":base64.b64encode(b"ID3fixture").decode(),
        "attribution_required":True,"attribution":"Required fixture credits",
    })
    assert response.status_code == 201
    saved = studio.get(f"/api/jobs/{job['id']}").json()
    assert saved["options"]["bgm"] == "none"
    created = studio.post("/api/jobs", json={"topic":"Now with music","bgm":"random"}).json()
    assert created["options"]["bgm"] == response.json()["filename"]
    assert created["options"]["bgm_attribution"] == "Required fixture credits"


def test_retention_backfills_legacy_managed_marker_and_excludes_transitions(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    job = store.create("Legacy managed", OPTIONS)
    marker = store.workspace(job.id).path("managed.json")
    marker.unlink()
    acquired = []
    def try_transition():
        locked = store.lock.acquire(blocking=False)
        acquired.append(locked)
        if locked:
            store.lock.release()
    with store.retention_candidates() as candidates:
        assert job.id not in candidates
        assert marker.is_file()
        thread = threading.Thread(target=try_transition)
        thread.start()
        thread.join(timeout=2)
        assert not thread.is_alive()
        assert acquired == [False]


def test_legacy_random_worker_saves_track_and_credits_before_execution(tmp_path, database_engine, monkeypatch):
    monkeypatch.setenv("FAKE_STEP_DELAY", "0.01")
    track = import_track(tmp_path, ImportTrack(filename="credited.mp3",
        audio_base64=base64.b64encode(b"ID3fixture").decode(),
        attribution_required=True, attribution="Required credits"))
    store = JobStore(tmp_path, database_engine)
    job = store.create("Legacy random", {**OPTIONS,"bgm":"random"})
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    runner._execute(job.id, job.queue_generation)
    done = store.get(job.id)
    assert done.status == "succeeded"
    assert done.options["bgm"] == track["filename"]
    assert done.options["bgm_attribution"] == "Required credits"
