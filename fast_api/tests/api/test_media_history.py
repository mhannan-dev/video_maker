"""Cross-job media history (timeline task 2.5) and licence fields on sources (task 3.3)."""
from datetime import datetime, timedelta, timezone
import sys

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, select
from sqlalchemy.orm import Session

from app.db import JobRecord, MediaUsageRecord, WorkspaceRecord, upgrade_to_head
from app.jobs import JobStore, usage_items
from app.main import create_app
from app.runner import JobRunner
from pipeline.workspace import read_json, write_json
from tests.api.test_api import FAKE, client  # noqa: F401  (pytest fixture)
from tests.api.test_jobs import wait_for

SIG = {"v": 1, "hashes": ["0123456789abcdef", "fedcba9876543210", "00ff00ff00ff00ff"]}
OTHER_SIG = {"v": 1, "hashes": ["1111111111111111", "2222222222222222", "3333333333333333"]}
OPTIONS = {"duration": 15, "format": "vertical", "voice": "en-US-AriaNeural", "bgm": "none"}


def add_workspace(engine, identifier):
    with Session(engine) as session:
        session.add(WorkspaceRecord(id=identifier, name=identifier, created_at=datetime.now(timezone.utc)))
        session.commit()


def records(provider="pexels", video_id="1", signature=SIG):
    return [{"scene_index": 1, "provider": provider, "video_id": video_id, "page_url": "", "author": "A",
             "keyword": "sea", "signature": signature, "license_id": "pexels", "license_version": "2026-12-06",
             "license_name": "Pexels License", "attribution": "requested",
             "license_url": "https://www.pexels.com/license/",
             "fill": {"provider": "pixabay", "video_id": "9", "signature": OTHER_SIG},
             "cutaway": {"provider": "coverr", "video_id": "c", "signature": None}}]


def test_usage_items_cover_main_fill_and_signed_cutaways_only():
    items = usage_items(records())
    assert [(item["role"], item["provider"], item["video_id"]) for item in items] == [
        ("main", "pexels", "1"), ("fill", "pixabay", "9")]
    assert usage_items([{"scene_index": 1, "provider": "pexels", "video_id": "2"}]) == []


def test_history_is_tenant_scoped_windowed_and_excludes_the_job(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    add_workspace(database_engine, "ws-a")
    add_workspace(database_engine, "ws-b")
    first = store.create("First", OPTIONS, workspace_id="ws-a")
    other = store.create("Other", OPTIONS, workspace_id="ws-b")
    current = store.create("Current", OPTIONS, workspace_id="ws-a")
    store.replace_sources(first.id, records("pexels", "1"), record_usage=True)
    store.replace_sources(other.id, records("pexels", "2"), record_usage=True)
    store.replace_sources(current.id, records("pexels", "3"), record_usage=True)

    history = store.media_history(current.id, 30)
    assert history["v"] == 1
    assert {(item["provider"], item["video_id"]) for item in history["items"]} == {("pexels", "1"), ("pixabay", "9")}
    assert all(item["signature"] in (SIG, OTHER_SIG) and item["used_at"] for item in history["items"])
    assert store.media_history(current.id, 0) is None

    with Session(database_engine) as session:
        old = datetime.now(timezone.utc) - timedelta(days=40)
        for row in session.scalars(select(MediaUsageRecord).where(MediaUsageRecord.job_id == first.id)):
            row.used_at = old
        session.commit()
    assert store.media_history(current.id, 30) is None


def test_plain_source_refresh_never_records_usage(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    add_workspace(database_engine, "ws-a")
    job = store.create("Job", OPTIONS, workspace_id="ws-a")
    store.replace_sources(job.id, records())
    with Session(database_engine) as session:
        assert session.scalars(select(MediaUsageRecord)).all() == []


def test_history_is_capped_at_the_newest_2000(tmp_path, database_engine, monkeypatch):
    from app import jobs as jobs_module
    monkeypatch.setattr(jobs_module, "HISTORY_LIMIT", 3)
    store = JobStore(tmp_path, database_engine)
    add_workspace(database_engine, "ws-a")
    earlier = store.create("Earlier", OPTIONS, workspace_id="ws-a")
    current = store.create("Current", OPTIONS, workspace_id="ws-a")
    now = datetime.now(timezone.utc)
    with Session(database_engine) as session:
        for number in range(5):
            session.add(MediaUsageRecord(workspace_id="ws-a", job_id=earlier.id, provider="pexels",
                                         video_id=str(number), role="main", signature=SIG,
                                         used_at=now - timedelta(minutes=number)))
        session.commit()
    items = store.media_history(current.id, 30)["items"]
    assert [item["video_id"] for item in items] == ["0", "1", "2"]


def test_job_deletion_cascades_usage(tmp_path):
    engine = create_engine("sqlite:///" + (tmp_path / "fk.sqlite3").as_posix(),
                           connect_args={"check_same_thread": False})
    event.listen(engine, "connect", lambda connection, _record: connection.execute("PRAGMA foreign_keys=ON"))
    upgrade_to_head(engine)
    store = JobStore(tmp_path, engine)
    add_workspace(engine, "ws-a")
    job = store.create("Job", OPTIONS, workspace_id="ws-a")
    store.replace_sources(job.id, records(), record_usage=True)
    with engine.begin() as connection:
        assert connection.execute(select(MediaUsageRecord.id)).all()
        connection.execute(delete(JobRecord).where(JobRecord.id == job.id))
        assert connection.execute(select(MediaUsageRecord.id)).all() == []
    engine.dispose()


def test_runner_passes_history_and_records_usage_only_after_success(tmp_path, database_engine, monkeypatch):
    monkeypatch.setenv("FAKE_STEP_DELAY", "0")
    store = JobStore(tmp_path, database_engine)
    add_workspace(database_engine, "ws-a")
    previous = store.create("Previous", OPTIONS, workspace_id="ws-a")
    store.replace_sources(previous.id, records("pexels", "old"), record_usage=True)
    job = store.create("Next", OPTIONS, workspace_id="ws-a")
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    seen = {}
    import subprocess
    real_popen = subprocess.Popen

    def spy(command, *args, **kwargs):
        seen["command"] = list(command)
        return real_popen(command, *args, **kwargs)
    monkeypatch.setattr("app.runner.subprocess.Popen", spy)
    runner.enqueue(job)
    runner.start()
    try:
        wait_for(lambda: store.get(job.id).status in {"succeeded", "failed"})
    finally:
        runner.close()
    assert store.get(job.id).status == "succeeded"
    command = seen["command"]
    history_path = command[command.index("--history") + 1]
    assert {item["video_id"] for item in read_json(history_path)["items"]} == {"old", "9"}
    assert store.workspace(job.id).path("history.json").is_file()


def test_runner_without_history_passes_no_flag(tmp_path, database_engine, monkeypatch):
    monkeypatch.setenv("FAKE_STEP_DELAY", "0")
    (tmp_path / ".env").write_text("DEDUPE_HISTORY_DAYS=0\n", encoding="utf-8")
    store = JobStore(tmp_path, database_engine)
    add_workspace(database_engine, "ws-a")
    previous = store.create("Previous", OPTIONS, workspace_id="ws-a")
    store.replace_sources(previous.id, records("pexels", "old"), record_usage=True)
    job = store.create("Next", OPTIONS, workspace_id="ws-a")
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    seen = {}
    import subprocess
    real_popen = subprocess.Popen

    def spy(command, *args, **kwargs):
        seen["command"] = list(command)
        return real_popen(command, *args, **kwargs)
    monkeypatch.setattr("app.runner.subprocess.Popen", spy)
    runner.enqueue(job)
    runner.start()
    try:
        wait_for(lambda: store.get(job.id).status in {"succeeded", "failed"})
    finally:
        runner.close()
    assert "--history" not in seen["command"]


def test_sources_and_credits_routes(client, tmp_path):
    from tests.api.test_api import wait_job
    created = client.post("/api/jobs", json={"topic": "Credits topic", "duration": 15, "bgm": "none"})
    assert created.status_code in (200, 201), created.text
    job = wait_job(client, created.json()["id"], "succeeded")
    credits = client.get(f"/api/jobs/{job['id']}/credits")
    assert credits.status_code == 200
    assert credits.headers["content-type"] == "text/plain; charset=utf-8"
    assert credits.text.rstrip().endswith("Review the video before publishing.")
    assert "\nMusic\n" not in credits.text
    assert client.get("/api/jobs/20990101-000000_missing/credits").status_code == 404
    client.cookies.clear()
    assert client.get(f"/api/jobs/{job['id']}/credits").status_code == 401


def test_credits_404_when_file_missing_or_job_not_finished(client, tmp_path):
    from tests.api.test_api import wait_job
    created = client.post("/api/jobs", json={"topic": "No credits", "duration": 15, "bgm": "none"}).json()
    job = wait_job(client, created["id"], "succeeded")
    output = tmp_path / "output" / job["output_file"]
    output.with_suffix(".credits.txt").unlink()
    response = client.get(f"/api/jobs/{job['id']}/credits")
    assert response.status_code == 404 and response.json()["detail"] == "Credits not available"


def test_sources_return_licence_fields_from_file_and_database(client, tmp_path):
    from tests.api.test_api import wait_job
    created = client.post("/api/jobs", json={"topic": "Licence fields", "duration": 15, "bgm": "none"}).json()
    job = wait_job(client, created["id"], "succeeded")
    workspace = tmp_path / "assets" / "temp" / job["id"]
    saved = read_json(workspace / "sources.json")
    saved[0].update(license_id="pexels", license_version="2026-12-06", license_name="Pexels License",
                    attribution="requested")
    write_json(workspace / "sources.json", saved)
    # The DB rows were stored at success; refresh them from the edited file.
    client.app.state.store.replace_sources(job["id"], saved)
    body = client.get(f"/api/jobs/{job['id']}/sources").json()
    assert body[0]["license_name"] == "Pexels License"
    assert body[0]["attribution"] == "requested"
    assert body[0]["license_id"] == "pexels" and body[0]["license_version"] == "2026-12-06"
