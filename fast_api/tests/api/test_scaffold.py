from pathlib import Path
import subprocess
import sys
import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy import create_engine
from pipeline.workspace import Workspace
from app.main import create_app

FAKE = Path(__file__).resolve().parents[1] / "fixtures/fake_pipeline.py"


def test_health(tmp_path, database_engine):
    with TestClient(create_app(tmp_path, engine=database_engine)) as client:
        assert client.get("/api/health").json() == {"status":"ok", "database":"ok"}


def test_database_startup_order(tmp_path, database_engine, monkeypatch):
    import app.main as main_module

    events = []
    application = create_app(tmp_path, engine=database_engine)
    monkeypatch.setattr(main_module, "wait_for_database", lambda engine, timeout: events.append("wait"))
    monkeypatch.setattr(main_module, "upgrade_to_head", lambda engine: events.append("migrate"))
    monkeypatch.setattr(application.state.store, "import_files", lambda: events.append("import"))
    monkeypatch.setattr(application.state.store, "recover", lambda: events.append("recover"))
    monkeypatch.setattr(application.state.runner, "start", lambda: events.append("worker"))
    with TestClient(application):
        assert events == ["wait", "migrate", "import", "recover", "worker"]


def test_retention_thread_runs_on_startup_repeats_and_stops(
    tmp_path, database_engine, monkeypatch
):
    import app.main as main_module

    monkeypatch.delenv("TEMP_RETENTION_DAYS", raising=False)
    calls = []
    first_run, second_run = threading.Event(), threading.Event()

    def prune(*args, **kwargs):
        calls.append(args)
        (first_run if len(calls) == 1 else second_run).set()

    monkeypatch.setattr(main_module, "prune_workspaces", prune)
    application = create_app(
        tmp_path,
        engine=database_engine,
        retention_interval_seconds=0.02,
    )
    thread = application.state.retention_thread
    with TestClient(application):
        assert first_run.wait(1)
        assert second_run.wait(1)
        assert calls[0] == (
            tmp_path / "assets/temp",
            tmp_path / "output",
            20,
        )
    assert not thread.is_alive()


def test_retention_thread_prunes_staged_uploads_even_if_workspace_cleanup_fails(
    tmp_path, database_engine, monkeypatch, caplog
):
    import app.main as main_module

    monkeypatch.delenv("TEMP_RETENTION_DAYS", raising=False)
    pruned = threading.Event()
    calls = []

    def fail_workspaces(*args, **kwargs):
        raise OSError("simulated cleanup failure")

    def prune_uploads(*args, **kwargs):
        calls.append(args)
        pruned.set()

    monkeypatch.setattr(main_module, "prune_workspaces", fail_workspaces)
    monkeypatch.setattr(main_module, "prune_uploads", prune_uploads)
    application = create_app(tmp_path, engine=database_engine)
    with TestClient(application):
        assert pruned.wait(1)
    assert calls[0] == (tmp_path / "assets/uploads", 20)


def test_retention_thread_logs_cleanup_errors_without_failing_startup(
    tmp_path, database_engine, monkeypatch, caplog
):
    import app.main as main_module

    attempted = threading.Event()

    def fail_cleanup(*args, **kwargs):
        attempted.set()
        raise OSError("simulated cleanup failure")

    monkeypatch.setattr(main_module, "prune_workspaces", fail_cleanup)
    application = create_app(tmp_path, engine=database_engine)
    with TestClient(application):
        assert attempted.wait(1)
    assert "Temporary workspace cleanup failed: simulated cleanup failure" in caplog.text


def test_database_startup_failure_is_safe_and_actionable(tmp_path, monkeypatch):
    import app.main as main_module
    from app.db import wait_for_database

    secret = "db-password-must-not-leak"
    engine = create_engine(
        f"postgresql+psycopg://writer:{secret}@127.0.0.1:1/studio",
        connect_args={"connect_timeout":1},
    )
    application = create_app(tmp_path, engine=engine)
    monkeypatch.setattr(
        main_module, "wait_for_database",
        lambda target, timeout: wait_for_database(target, timeout=0),
    )
    try:
        with pytest.raises(RuntimeError) as error:
            with TestClient(application):
                pass
        message = str(error.value)
        assert "127.0.0.1:1/studio" in message
        assert "docker compose up -d db" in message
        assert secret not in message
    finally:
        engine.dispose()


def test_health_reports_database_failure_without_details(tmp_path, database_engine, monkeypatch):
    secret = "do-not-return-this"
    def broken_connect():
        raise OperationalError("SELECT 1", {}, RuntimeError(secret))
    with TestClient(create_app(tmp_path, engine=database_engine)) as client:
        monkeypatch.setattr(database_engine, "connect", broken_connect)
        response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json() == {"status":"degraded", "database":"unavailable"}
    assert secret not in response.text


def test_fake_pipeline_runs_and_resumes(tmp_path):
    ws = Workspace.create(tmp_path / "assets/temp", "Fake test")
    cmd = [sys.executable, str(FAKE), "Fake test", "--resume", str(ws.root)]
    result = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert "INFO Starting step script" in result.stderr
    assert "INFO Finished step render" in result.stderr
    assert ws.output_path(tmp_path / "output").is_file()
    result = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0
    assert "INFO Skipping completed step render" in result.stderr
