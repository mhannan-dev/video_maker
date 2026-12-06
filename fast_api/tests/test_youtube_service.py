from datetime import date, datetime, timedelta, timezone
import json

from cryptography.fernet import Fernet
from google.oauth2.credentials import Credentials
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base, YouTubeConnectionRecord
from app.youtube_service import (
    SCOPES,
    YouTubeConfigError,
    YouTubeSettings,
    analytics_summary,
    consume_transaction,
    create_transaction,
    decrypt_credentials,
    encrypt_credentials,
    get_credentials,
    new_state,
    recent_videos,
    save_connection,
    upload_video,
)


def settings(tmp_path, monkeypatch, *, redirect="http://localhost:3000/api/auth/youtube/callback"):
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "client-id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "client-secret-test")
    monkeypatch.setenv("YOUTUBE_REDIRECT_URI", redirect)
    monkeypatch.setenv("YOUTUBE_TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    return YouTubeSettings.load(tmp_path)


def test_youtube_settings_validate_redirect_and_encryption_key(tmp_path, monkeypatch):
    result = settings(tmp_path, monkeypatch)
    assert result.backend_redirect_uri == "http://localhost:3000/api/auth/youtube/callback"
    assert result.client_config()["web"]["client_id"] == "client-id"

    monkeypatch.setenv("YOUTUBE_REDIRECT_URI", "http://example.com/api/auth/youtube/callback")
    import pytest
    with pytest.raises(YouTubeConfigError, match="https outside localhost"):
        YouTubeSettings.load(tmp_path)

    monkeypatch.setenv("YOUTUBE_REDIRECT_URI", "http://localhost:3000/api/auth/youtube/callback")
    monkeypatch.setenv("YOUTUBE_TOKEN_ENCRYPTION_KEY", "not-a-fernet-key")
    with pytest.raises(YouTubeConfigError, match="valid Fernet key"):
        YouTubeSettings.load(tmp_path)


def test_oauth_state_is_random_and_transaction_is_one_use(tmp_path):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    first, second = new_state(), new_state()
    assert first != second
    create_transaction(engine, first, "workspace", "session")
    assert consume_transaction(engine, first) == ("workspace", "session")
    assert consume_transaction(engine, first) is None
    engine.dispose()


def test_credentials_are_encrypted_and_can_be_restored(tmp_path, monkeypatch):
    config = settings(tmp_path, monkeypatch)
    credentials = Credentials(
        token="access-secret", refresh_token="refresh-secret",
        token_uri="https://oauth2.googleapis.com/token", client_id="client-id",
        client_secret="client-secret-test", scopes=list(SCOPES),
    )
    encrypted = encrypt_credentials(config, credentials)
    assert "access-secret" not in encrypted and "refresh-secret" not in encrypted
    restored = decrypt_credentials(config, encrypted)
    assert restored.token == "access-secret"
    assert restored.refresh_token == "refresh-secret"
    assert json.loads(credentials.to_json())["refresh_token"] == restored.refresh_token


def test_analytics_uses_last_28_complete_days_and_reports_hours():
    class Query:
        def query(self, **kwargs):
            self.arguments = kwargs
            return self

        def execute(self):
            return {"rows": [[150, 60, 8, 3]]}

    class Service:
        def __init__(self):
            self.reports_api = Query()

        def reports(self):
            return self.reports_api

    service = Service()
    result = analytics_summary(service, today=date(2026, 6, 2))
    assert service.reports_api.arguments["startDate"] == "2026-05-05"
    assert service.reports_api.arguments["endDate"] == "2026-06-01"
    assert service.reports_api.arguments["metrics"] == "views,estimatedMinutesWatched,subscribersGained,subscribersLost"
    assert result["watchTimeHours"] == 1.0
    assert result["subscriberChange"] == 5
    assert result["views"] == 150


def test_recent_videos_returns_latest_playlist_items_in_order():
    class Request:
        def __init__(self, result):
            self.result = result

        def execute(self):
            return self.result

    class Channels:
        def list(self, **_):
            return Request({"items": [{"id": "channel", "snippet": {"title": "Studio"},
                                       "contentDetails": {"relatedPlaylists": {"uploads": "uploads"}}}]})

    class PlaylistItems:
        def list(self, **_):
            return Request({"items": [
                {"contentDetails": {"videoId": "new"}}, {"contentDetails": {"videoId": "old"}},
            ]})

    class Videos:
        def list(self, **_):
            return Request({"items": [
                {"id": "old", "snippet": {"title": "Older", "publishedAt": "2026-05-01",
                                              "thumbnails": {"default": {"url": "old.jpg"}}},
                 "statistics": {"viewCount": "3"}},
                {"id": "new", "snippet": {"title": "Newest", "publishedAt": "2026-06-01",
                                              "thumbnails": {"medium": {"url": "new.jpg"}}},
                 "statistics": {"viewCount": "12"}},
            ]})

    class Service:
        channels = Channels
        playlistItems = PlaylistItems
        videos = Videos

    items = recent_videos(Service(), limit=2)
    assert [item["id"] for item in items] == ["new", "old"]
    assert items[0]["view_count"] == 12
    assert items[0]["thumbnail"] == "new.jpg"


def test_expired_access_token_refresh_is_persisted(tmp_path, monkeypatch):
    config = settings(tmp_path, monkeypatch)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    credentials = Credentials(
        token="old-access", refresh_token="refresh-secret",
        token_uri="https://oauth2.googleapis.com/token", client_id="client-id",
        client_secret="client-secret-test", scopes=list(SCOPES),
        expiry=datetime.now(timezone.utc) - timedelta(minutes=2),
    )
    save_connection(engine, config, "workspace", "channel", "Channel", credentials)

    def refresh(self, _request):
        self.token = "new-access"
        self.expiry = datetime.now(timezone.utc) + timedelta(hours=1)

    monkeypatch.setattr(Credentials, "refresh", refresh)
    refreshed = get_credentials(engine, config, "workspace")
    assert refreshed.token == "new-access"
    with Session(engine) as session:
        row = session.get(YouTubeConnectionRecord, "workspace")
        assert row.last_refreshed_at is not None
        assert decrypt_credentials(config, row.encrypted_credentials).token == "new-access"
    engine.dispose()


def test_upload_video_uses_resumable_media_upload(tmp_path, monkeypatch):
    import googleapiclient.http

    path = tmp_path / "render.mp4"
    path.write_bytes(b"rendered video")
    media = {}

    def fake_media(filepath, *, mimetype, resumable, chunksize):
        media.update(filepath=filepath, mimetype=mimetype, resumable=resumable, chunksize=chunksize)
        return "media-body"

    monkeypatch.setattr(googleapiclient.http, "MediaFileUpload", fake_media)

    class Request:
        def __init__(self):
            self.calls = 0

        def next_chunk(self, *, num_retries):
            self.calls += 1
            assert num_retries == 5
            if self.calls == 1:
                return ("progress", None)
            return (None, {"id": "uploaded", "status": {
                "privacyStatus": "unlisted", "uploadStatus": "uploaded",
            }})

    class Videos:
        def insert(self, **kwargs):
            self.arguments = kwargs
            self.request = Request()
            return self.request

    class Service:
        def __init__(self):
            self.api = Videos()

        def videos(self):
            return self.api

    service = Service()
    result = upload_video(service, path, title="Title", description="Description", tags=["tag"],
                          privacy_status="unlisted", mimetype="video/mp4")
    assert media == {"filepath": str(path), "mimetype": "video/mp4", "resumable": True,
                     "chunksize": 8 * 1024 * 1024}
    assert service.api.arguments["part"] == "snippet,status"
    assert service.api.arguments["body"]["status"]["privacyStatus"] == "unlisted"
    assert service.api.arguments["media_body"] == "media-body"
    assert service.api.request.calls == 2
    assert result["url"] == "https://www.youtube.com/watch?v=uploaded"
