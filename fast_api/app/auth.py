"""Local development auth settings and server-side session helpers."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import os
from pathlib import Path
import secrets

from dotenv import dotenv_values
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .db import SessionRecord, UserRecord, WorkspaceMemberRecord, WorkspaceRecord

SESSION_COOKIE = "vm_session"
CSRF_COOKIE = "vm_csrf"
DEV_ISSUER = "urn:video-maker:dev"
DEV_SUBJECT = "quick-login"


def _as_bool(value, name):
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError(f"{name} must be a boolean")


def is_loopback_host(host):
    if not host:
        return False
    if str(host).strip().lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(str(host).strip("[]")).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class AuthSettings:
    app_env: str
    bind_host: str | None
    dev_quicklogin_enabled: bool
    cookie_secure: bool
    allow_insecure_cookie: bool
    session_ttl_seconds: int
    web_origins: tuple[str, ...]

    @classmethod
    def load(cls, project_root: Path | str) -> "AuthSettings":
        root = Path(project_root)
        values = {**dotenv_values(root / ".env"), **os.environ}
        app_env = str(values.get("APP_ENV") or "development").strip().lower()
        # Same default as app.main and run.ps1: an unset WEB_HOST binds to loopback.
        bind_host = values.get("WEB_HOST") or "127.0.0.1"
        quicklogin = _as_bool(values.get("AUTH_DEV_QUICKLOGIN_ENABLED", "false"),
                               "AUTH_DEV_QUICKLOGIN_ENABLED")
        secure = _as_bool(values.get("AUTH_COOKIE_SECURE", "true"), "AUTH_COOKIE_SECURE")
        allow_insecure = _as_bool(
            values.get("AUTH_ALLOW_INSECURE_COOKIE", "false"), "AUTH_ALLOW_INSECURE_COOKIE"
        )
        try:
            ttl = int(values.get("AUTH_SESSION_TTL_SECONDS") or 604800)
        except (TypeError, ValueError):
            raise ValueError("AUTH_SESSION_TTL_SECONDS must be an integer") from None
        if ttl < 60:
            raise ValueError("AUTH_SESSION_TTL_SECONDS must be at least 60")
        origins = tuple(
            origin.strip().rstrip("/")
            for origin in str(values.get("WEB_ORIGINS") or
                              "http://localhost:3000,http://127.0.0.1:3000").split(",")
            if origin.strip()
        )
        if not origins:
            raise ValueError("WEB_ORIGINS must contain at least one origin")

        if quicklogin and app_env not in {"development", "test"}:
            raise ValueError("AUTH_DEV_QUICKLOGIN_ENABLED is allowed only in development or test")
        if quicklogin and not is_loopback_host(bind_host):
            raise ValueError("AUTH_DEV_QUICKLOGIN_ENABLED requires WEB_HOST to be loopback")
        if not secure and (
            not allow_insecure or app_env not in {"development", "test"}
            or not is_loopback_host(bind_host)
        ):
            raise ValueError(
                "Insecure auth cookies require explicit allowance in development/test on loopback"
            )
        return cls(app_env, bind_host, quicklogin, secure, allow_insecure, ttl, origins)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(engine: Engine, user_id: str, workspace_id: str, ttl_seconds: int):
    now = datetime.now(timezone.utc)
    session_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    record = SessionRecord(
        id=secrets.token_urlsafe(18),
        user_id=user_id,
        workspace_id=workspace_id,
        token_hash=token_hash(session_token),
        csrf_token_hash=token_hash(csrf_token),
        created_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
        last_seen_at=now,
    )
    with Session(engine) as session, session.begin():
        session.add(record)
    return session_token, csrf_token


@dataclass(frozen=True)
class AuthContext:
    session_id: str
    user_id: str
    workspace_id: str
    workspace_name: str
    email: str | None
    display_name: str | None
    csrf_token_hash: str


def resolve_session(engine: Engine, raw_token: str | None) -> AuthContext | None:
    if not raw_token:
        return None
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        result = session.execute(
            select(SessionRecord, UserRecord, WorkspaceRecord)
            .join(UserRecord, UserRecord.id == SessionRecord.user_id)
            .join(WorkspaceRecord, WorkspaceRecord.id == SessionRecord.workspace_id)
            .join(
                WorkspaceMemberRecord,
                (WorkspaceMemberRecord.workspace_id == SessionRecord.workspace_id)
                & (WorkspaceMemberRecord.user_id == SessionRecord.user_id),
            )
            .where(SessionRecord.token_hash == token_hash(raw_token))
        ).first()
        if result is None:
            return None
        stored_session, user, workspace = result
        expiry = stored_session.expires_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if stored_session.revoked_at is not None or expiry <= now:
            return None
        last_seen = stored_session.last_seen_at
        if last_seen is None or (
            now - (last_seen.replace(tzinfo=timezone.utc) if last_seen.tzinfo is None else last_seen)
            >= timedelta(minutes=5)
        ):
            stored_session.last_seen_at = now
            session.commit()
        return AuthContext(
            session_id=stored_session.id,
            user_id=user.id,
            workspace_id=workspace.id,
            workspace_name=workspace.name,
            email=user.email,
            display_name=user.display_name,
            csrf_token_hash=stored_session.csrf_token_hash,
        )


def csrf_matches(context: AuthContext, cookie_token: str | None, header_token: str | None) -> bool:
    if not cookie_token or not header_token:
        return False
    if not hmac.compare_digest(cookie_token, header_token):
        return False
    return hmac.compare_digest(token_hash(cookie_token), context.csrf_token_hash)


def rotate_csrf_token(engine: Engine, session_id: str) -> str:
    token = secrets.token_urlsafe(32)
    with Session(engine) as session, session.begin():
        record = session.get(SessionRecord, session_id)
        if record is None or record.revoked_at is not None:
            raise ValueError("Session is no longer active")
        record.csrf_token_hash = token_hash(token)
    return token


def revoke_session(engine: Engine, session_id: str) -> None:
    with Session(engine) as session, session.begin():
        record = session.get(SessionRecord, session_id)
        if record is not None and record.revoked_at is None:
            record.revoked_at = datetime.now(timezone.utc)


def origin_is_allowed(request: Request, settings: AuthSettings) -> bool:
    origin = request.headers.get("origin", "").rstrip("/")
    return bool(origin) and origin in settings.web_origins


def request_is_loopback(request: Request, app_env: str) -> bool:
    host = request.client.host if request.client else ""
    if app_env == "test" and host == "testclient":
        return True
    return is_loopback_host(host)
