import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.db import upgrade_to_head


@pytest.fixture
def quick_login(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("WEB_HOST", "127.0.0.1")
    monkeypatch.setenv("AUTH_DEV_QUICKLOGIN_ENABLED", "true")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    monkeypatch.setenv("AUTH_ALLOW_INSECURE_COOKIE", "true")
    monkeypatch.setenv("WEB_ORIGINS", "http://localhost:3000")

    def login(client):
        response = client.post(
            "/api/auth/dev/quick-login",
            headers={"Origin": "http://localhost:3000"},
        )
        assert response.status_code == 200, response.text
        csrf = client.cookies.get("vm_csrf")
        client.headers.update({
            "Origin": "http://localhost:3000",
            "X-CSRF-Token": csrf,
        })
        return response.json()

    return login


@pytest.fixture
def database_engine(tmp_path) -> Engine:
    # API requests and the job worker use concurrent sessions. A single StaticPool
    # connection lets one session's rollback undo another session's pending writes.
    engine = create_engine(
        "sqlite:///" + (tmp_path / "test.sqlite3").as_posix(),
        connect_args={"check_same_thread":False},
    )
    upgrade_to_head(engine)
    yield engine
    engine.dispose()
