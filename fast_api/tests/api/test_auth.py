from datetime import datetime, timezone
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AuthSettings, token_hash
from app.db import (
    SessionRecord,
    UserRecord,
    WorkspaceMemberRecord,
    WorkspaceRecord,
)
from app.main import create_app
from app.seeders import DEV_EMAIL, DEV_ISSUER, DEV_SUBJECT, DevQuickLoginSeeder


def test_quick_login_is_idempotent_and_issues_revocable_session(
    tmp_path, database_engine, quick_login
):
    with TestClient(create_app(tmp_path, engine=database_engine)) as client:
        quick_login(client)
        account = client.get("/api/auth/me")
        assert account.status_code == 200
        assert account.json()["user"]["email"] == DEV_EMAIL
        assert account.json()["workspace"]["name"] == "My workspace"
        assert account.json()["csrf_token"] == client.cookies.get("vm_csrf")

        with Session(database_engine) as session:
            assert session.scalar(select(UserRecord.id)) is not None
            assert session.query(WorkspaceRecord).count() == 1
            assert session.query(WorkspaceMemberRecord).count() == 1
            auth_session = session.scalar(select(SessionRecord))
            assert auth_session.token_hash == token_hash(client.cookies.get("vm_session"))
            assert auth_session.token_hash != client.cookies.get("vm_session")

        DevQuickLoginSeeder().seed(database_engine)
        DevQuickLoginSeeder().seed(database_engine)
        with Session(database_engine) as session:
            assert session.query(UserRecord).filter_by(
                issuer=DEV_ISSUER, subject=DEV_SUBJECT
            ).count() == 1
            assert session.query(WorkspaceRecord).count() == 1
            assert session.query(WorkspaceMemberRecord).count() == 1

        signed_out = client.post("/api/auth/logout")
        assert signed_out.status_code == 200
        assert client.get("/api/auth/me").status_code == 401


def test_quick_login_requires_origin_and_unsafe_routes_require_csrf(
    tmp_path, database_engine, quick_login
):
    with TestClient(create_app(tmp_path, engine=database_engine)) as client:
        response = client.post("/api/auth/dev/quick-login")
        assert response.status_code == 403
        quick_login(client)

        missing_csrf = client.post(
            "/api/jobs",
            json={"topic": "No CSRF"},
            headers={"Origin": "http://localhost:3000", "X-CSRF-Token": ""},
        )
        wrong_origin = client.post(
            "/api/jobs",
            json={"topic": "Wrong origin"},
            headers={"Origin": "https://attacker.example"},
        )
        assert missing_csrf.status_code == 403
        assert wrong_origin.status_code == 403
        assert client.get("/api/jobs").json() == []


def test_authentication_is_required_for_studio_apis(
    tmp_path, database_engine, quick_login, monkeypatch
):
    monkeypatch.setenv("AUTH_DEV_QUICKLOGIN_ENABLED", "false")
    with TestClient(create_app(tmp_path, engine=database_engine)) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/auth/me").status_code == 401
        for route in ("/api/options", "/api/status", "/api/jobs"):
            assert client.get(route).status_code == 401
        assert client.post("/api/jobs", json={"topic": "Anonymous"}).status_code == 401
        assert client.post("/api/auth/dev/quick-login").status_code == 404
        with Session(database_engine) as session:
            assert session.query(UserRecord).count() == 0


@pytest.mark.parametrize(
    ("app_env", "bind_host"),
    [("production", "127.0.0.1"), ("development", "0.0.0.0")],
)
def test_unsafe_quick_login_configuration_fails_closed(
    tmp_path, monkeypatch, quick_login, app_env, bind_host
):
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("WEB_HOST", bind_host)
    with pytest.raises(ValueError, match="AUTH_DEV_QUICKLOGIN_ENABLED"):
        AuthSettings.load(tmp_path)


def test_insecure_cookies_require_explicit_loopback_development(
    tmp_path, monkeypatch, quick_login
):
    monkeypatch.setenv("AUTH_DEV_QUICKLOGIN_ENABLED", "false")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    monkeypatch.setenv("AUTH_ALLOW_INSECURE_COOKIE", "false")
    with pytest.raises(ValueError, match="Insecure auth cookies"):
        AuthSettings.load(tmp_path)


def test_quick_login_cannot_access_another_workspace_job(
    tmp_path, database_engine, quick_login
):
    with TestClient(create_app(tmp_path, engine=database_engine)) as client:
        quick_login(client)
        other_workspace_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        with Session(database_engine) as session, session.begin():
            other_user_id = str(uuid.uuid4())
            session.add(UserRecord(
                id=other_user_id,
                issuer="urn:video-maker:test",
                subject="other-account",
                email="other@example.test",
                display_name="Other account",
                created_at=now,
                updated_at=now,
            ))
            session.add(WorkspaceRecord(
                id=other_workspace_id,
                name="Other workspace",
                created_at=now,
            ))
            session.add(WorkspaceMemberRecord(
                workspace_id=other_workspace_id,
                user_id=other_user_id,
                role="owner",
                created_at=now,
            ))

        other_job = client.app.state.store.create(
            "Private job",
            {"duration": 15, "format": "landscape", "voice": "aria", "bgm": "none"},
            workspace_id=other_workspace_id,
        )
        assert client.get("/api/jobs").json() == []
        for suffix in ("", "/sources", "/video"):
            assert client.get(f"/api/jobs/{other_job.id}{suffix}").status_code == 404
        for action in ("cancel", "resume"):
            response = client.post(f"/api/jobs/{other_job.id}/{action}")
            assert response.status_code == 404
        assert client.app.state.store.get(other_job.id).status == "queued"
