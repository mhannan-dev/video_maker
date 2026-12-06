"""Workspace-scoped YouTube OAuth, encrypted credentials, and Data/Analytics clients."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import secrets
from urllib.parse import urlparse
import uuid

from cryptography.fernet import Fernet, InvalidToken
from dotenv import dotenv_values
from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from pipeline.config import register_secrets
from .db import YouTubeConnectionRecord, YouTubeOAuthTransactionRecord

logger = logging.getLogger(__name__)
SCOPES = (
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)
CALLBACK_PATH = "/auth/youtube/callback"
STATE_COOKIE = "vm_youtube_oauth"
STATE_TTL = timedelta(minutes=10)
UPLOAD_CHUNK_SIZE = 8 * 1024 * 1024


class YouTubeConfigError(ValueError):
    """The YouTube integration is partly or incorrectly configured."""


class YouTubeError(Exception):
    """Safe, user-facing error from the YouTube integration."""


@dataclass(frozen=True)
class YouTubeSettings:
    client_id: str
    client_secret: str
    redirect_uri: str
    token_encryption_key: str

    @classmethod
    def load(cls, project_root: Path | str) -> "YouTubeSettings | None":
        values = {**dotenv_values(Path(project_root) / ".env"), **os.environ}
        names = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REDIRECT_URI",
                 "YOUTUBE_TOKEN_ENCRYPTION_KEY")
        fields = {name: str(values.get(name) or "").strip() for name in names}
        if not any(fields.values()):
            return None
        missing = [name for name, value in fields.items() if not value]
        if missing:
            raise YouTubeConfigError("YouTube integration is partly configured; set " + ", ".join(missing))
        redirect = urlparse(fields["YOUTUBE_REDIRECT_URI"])
        if redirect.scheme not in {"http", "https"} or not redirect.netloc \
                or redirect.path != "/api" + CALLBACK_PATH or redirect.query or redirect.fragment:
            raise YouTubeConfigError("YOUTUBE_REDIRECT_URI must be an absolute URL ending in /api/auth/youtube/callback")
        if redirect.scheme == "http" and redirect.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise YouTubeConfigError("YOUTUBE_REDIRECT_URI must use https outside localhost")
        try:
            Fernet(fields["YOUTUBE_TOKEN_ENCRYPTION_KEY"].encode("ascii"))
        except (ValueError, TypeError, UnicodeEncodeError):
            raise YouTubeConfigError("YOUTUBE_TOKEN_ENCRYPTION_KEY must be a valid Fernet key") from None
        register_secrets((fields["YOUTUBE_CLIENT_SECRET"], fields["YOUTUBE_TOKEN_ENCRYPTION_KEY"]))
        return cls(**{
            "client_id": fields["YOUTUBE_CLIENT_ID"],
            "client_secret": fields["YOUTUBE_CLIENT_SECRET"],
            "redirect_uri": fields["YOUTUBE_REDIRECT_URI"],
            "token_encryption_key": fields["YOUTUBE_TOKEN_ENCRYPTION_KEY"],
        })

    @property
    def backend_redirect_uri(self) -> str:
        return self.redirect_uri

    def client_config(self) -> dict:
        return {"web": {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [self.backend_redirect_uri],
        }}

    def fernet(self) -> Fernet:
        return Fernet(self.token_encryption_key.encode("ascii"))


def oauth_flow(settings: YouTubeSettings, state: str):
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_config(settings.client_config(), scopes=SCOPES, state=state)
    flow.redirect_uri = settings.backend_redirect_uri
    return flow


class CallbackQueryFilter(logging.Filter):
    """Hide OAuth authorization codes and state values from server access logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) \
                and args[2].startswith(CALLBACK_PATH + "?"):
            record.args = (*args[:2], CALLBACK_PATH + "?[REDACTED]", *args[3:])
        return True


def install_log_filter() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, CallbackQueryFilter) for item in access.filters):
        access.addFilter(CallbackQueryFilter())


def new_state() -> str:
    return secrets.token_urlsafe(32)


def state_hash(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def create_transaction(engine: Engine, state: str, workspace_id: str, session_id: str) -> None:
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        session.add(YouTubeOAuthTransactionRecord(
            id=str(uuid.uuid4()), state_hash=state_hash(state), workspace_id=workspace_id,
            session_id=session_id, created_at=now, expires_at=now + STATE_TTL,
        ))
        session.execute(delete(YouTubeOAuthTransactionRecord).where(
            YouTubeOAuthTransactionRecord.expires_at < now
        ))
        session.commit()


def consume_transaction(engine: Engine, state: str):
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        row = session.scalar(select(YouTubeOAuthTransactionRecord).where(
            YouTubeOAuthTransactionRecord.state_hash == state_hash(state)
        ).with_for_update())
        if row is None:
            return None
        expires_at = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
        result = (row.workspace_id, row.session_id) if expires_at > now else None
        session.delete(row)
        session.commit()
        return result


def encrypt_credentials(settings: YouTubeSettings, credentials) -> str:
    return settings.fernet().encrypt(credentials.to_json().encode("utf-8")).decode("ascii")


def decrypt_credentials(settings: YouTubeSettings, encrypted: str):
    from google.oauth2.credentials import Credentials

    try:
        raw = settings.fernet().decrypt(encrypted.encode("ascii"))
        info = json.loads(raw)
    except (InvalidToken, ValueError, UnicodeDecodeError):
        raise YouTubeError("Stored YouTube credentials could not be decrypted; reconnect the channel") from None
    try:
        return Credentials.from_authorized_user_info(info, scopes=SCOPES)
    except (ValueError, KeyError, TypeError):
        raise YouTubeError("Stored YouTube credentials are invalid; reconnect the channel") from None


def save_connection(engine: Engine, settings: YouTubeSettings, workspace_id: str,
                    channel_id: str, channel_title: str, credentials) -> None:
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        row = session.get(YouTubeConnectionRecord, workspace_id)
        if row is None:
            row = YouTubeConnectionRecord(
                workspace_id=workspace_id, channel_id=channel_id, channel_title=channel_title,
                encrypted_credentials=encrypt_credentials(settings, credentials),
                connected_at=now, updated_at=now, last_refreshed_at=None,
            )
            session.add(row)
        else:
            row.channel_id = channel_id
            row.channel_title = channel_title
            row.encrypted_credentials = encrypt_credentials(settings, credentials)
            row.updated_at = now
        session.commit()


def public_connection(engine: Engine, workspace_id: str) -> dict | None:
    with Session(engine) as session:
        row = session.get(YouTubeConnectionRecord, workspace_id)
        if row is None:
            return None
        return {"connected": True, "channel_id": row.channel_id, "channel_title": row.channel_title,
                "connected_at": row.connected_at.isoformat()}


def disconnect(engine: Engine, workspace_id: str) -> bool:
    with Session(engine) as session:
        row = session.get(YouTubeConnectionRecord, workspace_id)
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


def get_credentials(engine: Engine, settings: YouTubeSettings, workspace_id: str):
    from google.auth.transport.requests import Request

    with Session(engine) as session:
        row = session.get(YouTubeConnectionRecord, workspace_id)
        if row is None:
            raise YouTubeError("Connect a YouTube channel to continue")
        connection = row
        credentials = decrypt_credentials(settings, connection.encrypted_credentials)
        if credentials.expired or not credentials.valid:
            if not credentials.refresh_token:
                raise YouTubeError("The YouTube connection expired; reconnect the channel")
            try:
                credentials.refresh(Request())
            except Exception:
                logger.warning("YouTube access token refresh failed for workspace %s", workspace_id)
                raise YouTubeError("YouTube authorization expired; reconnect the channel") from None
            connection.encrypted_credentials = encrypt_credentials(settings, credentials)
            connection.updated_at = datetime.now(timezone.utc)
            connection.last_refreshed_at = connection.updated_at
            session.commit()
        return credentials


def youtube_data_service(credentials):
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def youtube_analytics_service(credentials):
    from googleapiclient.discovery import build
    return build("youtubeAnalytics", "v2", credentials=credentials, cache_discovery=False)


def upload_video(data_service, filepath: Path, *, title: str, description: str,
                 tags: list[str], privacy_status: str, mimetype: str):
    from googleapiclient.http import MediaFileUpload

    request = data_service.videos().insert(
        part="snippet,status",
        body={"snippet": {"title": title, "description": description, "tags": tags},
              "status": {"privacyStatus": privacy_status}},
        media_body=MediaFileUpload(str(filepath), mimetype=mimetype, resumable=True,
                                   chunksize=UPLOAD_CHUNK_SIZE),
    )
    result = None
    while result is None:
        _, result = request.next_chunk(num_retries=5)
    video_id = result.get("id")
    if not video_id:
        raise YouTubeError("YouTube did not return an uploaded video id")
    return {"id": video_id, "url": f"https://www.youtube.com/watch?v={video_id}",
            "privacy_status": result.get("status", {}).get("privacyStatus", privacy_status),
            "upload_status": result.get("status", {}).get("uploadStatus", "uploaded")}


def fetch_channel(data_service) -> tuple[str, str, str]:
    response = data_service.channels().list(part="id,snippet,contentDetails", mine=True, maxResults=1).execute()
    items = response.get("items") or []
    if not items:
        raise YouTubeError("The connected Google account has no YouTube channel")
    item = items[0]
    return (item["id"], item.get("snippet", {}).get("title", "YouTube channel"),
            item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", ""))


def analytics_summary(analytics_service, *, today: date | None = None) -> dict:
    current = today or datetime.now(timezone.utc).date()
    end = current - timedelta(days=1)
    start = end - timedelta(days=27)
    result = analytics_service.reports().query(
        ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat(),
        metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost",
    ).execute()
    values = (result.get("rows") or [[0, 0, 0, 0]])[0]
    views, minutes, gained, lost = (int(float(value or 0)) for value in values[:4])
    return {
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "views": views, "estimatedMinutesWatched": minutes,
        "watchTimeHours": round(minutes / 60, 2),
        "subscribersGained": gained, "subscribersLost": lost,
        "subscriberChange": gained - lost,
    }


def recent_videos(data_service, *, limit: int = 10) -> list[dict]:
    channel_id, _, uploads_id = fetch_channel(data_service)
    if not uploads_id:
        return []
    playlist = data_service.playlistItems().list(
        part="snippet,contentDetails", playlistId=uploads_id, maxResults=min(max(limit, 1), 10),
    ).execute()
    entries = playlist.get("items") or []
    video_ids = [entry.get("contentDetails", {}).get("videoId") for entry in entries]
    video_ids = [item for item in video_ids if item]
    if not video_ids:
        return []
    details = data_service.videos().list(part="snippet,statistics", id=",".join(video_ids)).execute()
    by_id = {item["id"]: item for item in details.get("items", [])}
    videos = []
    for entry in entries:
        video_id = entry.get("contentDetails", {}).get("videoId")
        item = by_id.get(video_id)
        if item is None:
            continue
        snippet = item.get("snippet", {})
        thumbnails = snippet.get("thumbnails", {})
        thumbnail = thumbnails.get("medium") or thumbnails.get("default") or thumbnails.get("high") or {}
        videos.append({
            "id": video_id, "title": snippet.get("title", "Untitled video"),
            "thumbnail": thumbnail.get("url"), "published_at": snippet.get("publishedAt"),
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "view_count": int(item.get("statistics", {}).get("viewCount", 0)),
        })
    return videos[:limit]
