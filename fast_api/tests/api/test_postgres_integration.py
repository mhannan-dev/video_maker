"""PostgreSQL Compose integration; skipped when the local database is unreachable."""
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app.db import alembic_config, make_engine, upgrade_to_head, wait_for_database
from app.jobs import JobStore
from app.main import create_app
from pipeline.paths import PROJECT_ROOT

FAKE = Path(__file__).resolve().parents[1] / "fixtures/fake_pipeline.py"
pytestmark = pytest.mark.integration


def _wait_for_job(client, job_id, status):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] == status:
            return job
        time.sleep(0.1)
    raise AssertionError(f"Job did not reach {status}")


def test_postgres_migration_lifecycle_restart_and_alembic_check(tmp_path, monkeypatch, quick_login):
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("Docker CLI is unavailable")
    docker_info = subprocess.run(
        [docker, "info"], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=10
    )
    if docker_info.returncode != 0:
        pytest.skip("Docker Desktop is unavailable")

    admin_engine = make_engine(project_root=PROJECT_ROOT)
    try:
        wait_for_database(admin_engine, timeout=1)
    except RuntimeError:
        admin_engine.dispose()
        pytest.skip("Compose PostgreSQL is unreachable")

    if admin_engine.url.host not in {"127.0.0.1", "localhost"}:
        admin_engine.dispose()
        pytest.skip("Integration lifecycle test requires the local Compose database")
    schema = f"video_maker_test_{uuid.uuid4().hex}"
    test_engine = None
    try:
        with admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        test_url = admin_engine.url
        test_engine = create_engine(
            test_url,
            pool_pre_ping=True,
            connect_args={
                "connect_timeout":2,
                "options":f"-c search_path={schema} -c statement_timeout=2000",
            },
        )
        upgrade_to_head(test_engine)
        assert {"jobs", "job_sources", "alembic_version"} <= set(inspect(test_engine).get_table_names())
        with test_engine.connect() as connection:
            command.check(alembic_config(connection))

        monkeypatch.setenv("VIDEO_UI_FAKE_PIPELINE", "1")
        monkeypatch.setenv("FAKE_STEP_DELAY", "0.01")
        monkeypatch.delenv("FAKE_FAIL_STEP", raising=False)
        application = create_app(
            tmp_path, [sys.executable, str(FAKE)], engine=test_engine
        )
        with TestClient(application) as client:
            quick_login(client)
            created = client.post("/api/jobs", json={
                "topic":"Postgres integration",
                "duration":15,
                "format":"landscape",
                "bgm":"none",
            })
            assert created.status_code == 201
            completed = _wait_for_job(client, created.json()["id"], "succeeded")
            workspace = client.app.state.store.workspace(completed["id"])
            workspace.sources.unlink()
            assert len(client.get(f"/api/jobs/{completed['id']}/sources").json()) == 1

            workspace_id = client.get("/api/auth/me").json()["workspace"]["id"]
            interrupted = client.app.state.store.create(
                "Crash recovery",
                {"duration":15, "format":"landscape", "voice":"aria", "bgm":"none"},
                workspace_id=workspace_id,
            )
            interrupted.status = "running"
            interrupted.attempts.append({"started_at":"before restart", "ended_at":None, "exit_code":None})
            client.app.state.store.save(interrupted)

        restarted_app = create_app(
            tmp_path, [sys.executable, str(FAKE)], engine=test_engine
        )
        with TestClient(restarted_app) as client:
            quick_login(client)
            assert client.get(f"/api/jobs/{interrupted.id}").json()["status"] == "interrupted"

        test_engine.dispose()
        result = subprocess.run(
            [docker, "compose", "restart", "db"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, "Compose database restart failed"
        wait_for_database(test_engine, timeout=30)
        assert JobStore(tmp_path, test_engine).get(completed["id"]).status == "succeeded"
    finally:
        if test_engine is not None:
            test_engine.dispose()
        try:
            with admin_engine.begin() as connection:
                connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        finally:
            admin_engine.dispose()
