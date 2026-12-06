import json
from urllib.parse import parse_qs, urlparse
import sys

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials
from sqlalchemy.orm import Session

from app import main as main_module
from app.db import YouTubeConnectionRecord
from app.main import create_app
from app.youtube_service import STATE_COOKIE
from tests.api.test_api import FAKE


def configure_youtube(monkeypatch):
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "youtube-test-client")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "youtube-test-secret")
    monkeypatch.setenv("YOUTUBE_REDIRECT_URI", "http://localhost:3000/api/auth/youtube/callback")
    monkeypatch.setenv("YOUTUBE_TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())


def setup_api(tmp_path, database_engine, quick_login):
    client = TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine))
    quick_login(client)
    return client


def test_youtube_oauth_uses_scopes_and_stores_encrypted_credentials(
    tmp_path, monkeypatch, database_engine, quick_login
):
    configure_youtube(monkeypatch)
    with setup_api(tmp_path, database_engine, quick_login) as client:
        start = client.get("/auth/youtube/login", follow_redirects=False)
        assert start.status_code == 303
        location = start.headers["location"]
        query = parse_qs(urlparse(location).query)
        assert query["access_type"] == ["offline"]
        scopes = set(query["scope"][0].split())
        assert scopes == {
            "https://www.googleapis.com/auth/youtube.readonly",
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube.force-ssl",
            "https://www.googleapis.com/auth/yt-analytics.readonly",
        }
        assert start.headers["set-cookie"].startswith(f"{STATE_COOKIE}=")
        assert "httponly" in start.headers["set-cookie"].lower()
        state = query["state"][0]

        credentials = Credentials(
            token="access-secret-test", refresh_token="refresh-secret-test",
            token_uri="https://oauth2.googleapis.com/token", client_id="youtube-test-client",
            client_secret="youtube-test-secret",
        )

        class Flow:
            def __init__(self):
                self.credentials = credentials

            def fetch_token(self, *, code):
                assert code == "auth-code-test"

        monkeypatch.setattr(main_module, "youtube_oauth_flow", lambda _settings, _state: Flow())
        monkeypatch.setattr(main_module, "youtube_data_service", lambda _credentials: object())
        monkeypatch.setattr(main_module, "fetch_channel", lambda _service: ("channel-1", "Creator Channel", "uploads-1"))
        callback = client.get(
            "/auth/youtube/callback", params={"code": "auth-code-test", "state": state},
            cookies={STATE_COOKIE: state}, follow_redirects=False,
        )
        assert callback.status_code == 303
        assert callback.headers["location"] == "http://localhost:3000/youtube?youtube=connected"

        connection = client.get("/api/youtube/connection").json()
        assert connection == {
            "connected": True, "channel_id": "channel-1", "channel_title": "Creator Channel",
            "connected_at": connection["connected_at"],
        }
        assert "refresh-secret-test" not in json.dumps(connection)
        with Session(database_engine) as session:
            record = session.get(YouTubeConnectionRecord, connection["channel_id"])
            assert record is None
            stored = session.query(YouTubeConnectionRecord).one()
            assert "refresh-secret-test" not in stored.encrypted_credentials


def test_youtube_callback_rejects_state_replay_and_login_requires_auth(
    tmp_path, monkeypatch, database_engine, quick_login
):
    configure_youtube(monkeypatch)
    with setup_api(tmp_path, database_engine, quick_login) as client:
        start = client.get("/auth/youtube/login", follow_redirects=False)
        state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
        first = client.get("/auth/youtube/callback", params={"error": "access_denied", "state": state},
                           cookies={STATE_COOKIE: state}, follow_redirects=False)
        assert first.headers["location"].endswith("/youtube?youtube=denied")
        replay = client.get("/auth/youtube/callback", params={"error": "access_denied", "state": state},
                            cookies={STATE_COOKIE: state}, follow_redirects=False)
        assert replay.headers["location"].endswith("/youtube?youtube=error")

        client.cookies.clear()
        assert client.get("/auth/youtube/login").status_code == 401
        assert client.get("/api/youtube/connection").status_code == 401
        assert client.get("/api/youtube/stats").status_code == 401


def test_youtube_analytics_and_recent_video_routes_are_safe_and_workspace_scoped(
    tmp_path, monkeypatch, database_engine, quick_login
):
    configure_youtube(monkeypatch)
    with setup_api(tmp_path, database_engine, quick_login) as client:
        monkeypatch.setattr(main_module, "youtube_credentials", lambda *_: object())
        monkeypatch.setattr(main_module, "youtube_analytics_service", lambda *_: object())
        monkeypatch.setattr(main_module, "analytics_summary", lambda *_: {
            "views": 31, "estimatedMinutesWatched": 90, "watchTimeHours": 1.5,
            "subscribersGained": 4, "subscribersLost": 1, "subscriberChange": 3,
            "start_date": "2026-05-05", "end_date": "2026-06-01",
        })
        stats = client.get("/api/youtube/stats")
        assert stats.status_code == 200
        assert stats.json()["subscriberChange"] == 3

        monkeypatch.setattr(main_module, "youtube_data_service", lambda *_: object())
        monkeypatch.setattr(main_module, "recent_videos", lambda *_args, **_kwargs: [{
            "id": "video-1", "title": "Video", "thumbnail": None,
            "published_at": "2026-06-01T00:00:00Z", "url": "https://www.youtube.com/watch?v=video-1",
            "view_count": 7,
        }])
        recent = client.get("/api/youtube/videos/recent")
        assert recent.status_code == 200
        assert recent.json()["videos"][0]["view_count"] == 7

        client.headers.pop("X-CSRF-Token", None)
        assert client.delete("/api/youtube/connection").status_code == 403
        client.headers["X-CSRF-Token"] = client.cookies.get("vm_csrf")
        assert client.delete("/api/youtube/connection").status_code == 204


def test_youtube_service_errors_do_not_reveal_provider_details(
    tmp_path, monkeypatch, database_engine, quick_login
):
    configure_youtube(monkeypatch)
    with setup_api(tmp_path, database_engine, quick_login) as client:
        monkeypatch.setattr(main_module, "youtube_credentials", lambda *_: object())
        monkeypatch.setattr(main_module, "youtube_analytics_service", lambda *_: object())
        monkeypatch.setattr(main_module, "analytics_summary", lambda *_: (_ for _ in ()).throw(
            RuntimeError("access_token=secret-response-body")))
        response = client.get("/api/youtube/stats")
        assert response.status_code == 502
        assert response.json() == {"detail": "YouTube analytics are temporarily unavailable"}
        assert "secret-response-body" not in response.text


def test_resumable_upload_defaults_private_validates_and_cleans_temp_file(
    tmp_path, monkeypatch, database_engine, quick_login
):
    configure_youtube(monkeypatch)
    with setup_api(tmp_path, database_engine, quick_login) as client:
        monkeypatch.setattr(main_module, "youtube_credentials", lambda *_: object())
        monkeypatch.setattr(main_module, "youtube_data_service", lambda *_: object())
        captured = {}

        def upload(_service, path, **kwargs):
            captured.update(kwargs)
            captured["path"] = path
            captured["exists_during_upload"] = path.exists()
            return {"id": "uploaded-1", "url": "https://www.youtube.com/watch?v=uploaded-1",
                    "privacy_status": kwargs["privacy_status"], "upload_status": "uploaded"}

        monkeypatch.setattr(main_module, "upload_youtube_video", upload)
        result = client.post("/api/youtube/upload", files={
            "file": ("render.mp4", b"rendered video bytes", "video/mp4"),
        }, data={"title": "A private draft", "description": "Review this first", "tags": '["review"]'})
        assert result.status_code == 200, result.text
        assert captured["privacy_status"] == "private"
        assert captured["mimetype"] == "video/mp4"
        assert captured["exists_during_upload"] is True
        assert not captured["path"].exists()

        invalid = client.post("/api/youtube/upload", files={
            "file": ("render.mp4", b"rendered video bytes", "video/mp4"),
        }, data={"title": "Draft", "tags": "invalid"})
        assert invalid.status_code == 422
        client.headers.pop("X-CSRF-Token", None)
        blocked = client.post("/api/youtube/upload", files={
            "file": ("render.mp4", b"rendered video bytes", "video/mp4"),
        }, data={"title": "Draft"})
        assert blocked.status_code == 403
