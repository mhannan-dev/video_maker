"""OIDC sign-in (authorization code + PKCE) for one operator-configured provider, e.g. Google.

Flow: `start_login` stores a short-lived transaction (hashed state, nonce, PKCE verifier,
safe return path) and returns the provider URL. `finish_login` consumes that transaction
once, exchanges the code, validates the ID token (signature from the provider's JWKS, issuer,
audience, expiry, nonce) and provisions the account by (issuer, subject). Provider tokens are
discarded after validation; nothing here is logged or returned.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import logging
import os
from pathlib import Path
import secrets
import threading
import time
from urllib.parse import urlencode, urlparse
import uuid

from dotenv import dotenv_values
import httpx
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet
from sqlalchemy import delete, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from pipeline.config import register_secrets
from .db import LoginAttemptRecord, OIDCTransactionRecord, UserRecord, WorkspaceMemberRecord, WorkspaceRecord

CALLBACK_PATH = "/api/auth/google/callback"
TRANSACTION_COOKIE = "vm_oidc"
TRANSACTION_TTL_SECONDS = 600
LOGIN_START_LIMIT = 20
LOGIN_START_WINDOW = timedelta(minutes=15)
DEFAULT_RETURN_TO = "/generate/video"
CLOCK_SKEW_SECONDS = 60
METADATA_TTL_SECONDS = 3600
HTTP_TIMEOUT_SECONDS = 10
ALLOWED_ALGORITHMS = ["RS256", "ES256"]


class OIDCConfigError(ValueError):
    """The OIDC settings are incomplete or inconsistent."""


class OIDCError(Exception):
    """A sign-in attempt failed; the message is safe to log and never holds token material."""


class TooManyLoginStarts(Exception):
    """The client address started too many sign-ins in the current window."""


@dataclass(frozen=True)
class OIDCSettings:
    issuer: str
    client_id: str
    client_secret: str
    redirect_uri: str
    provider_name: str

    @classmethod
    def load(cls, project_root: Path | str) -> "OIDCSettings | None":
        """Settings from .env and the environment; None when sign-in is not configured."""
        values = {**dotenv_values(Path(project_root) / ".env"), **os.environ}
        fields = {name: str(values.get(name) or "").strip() for name in
                  ("OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET", "OIDC_REDIRECT_URI")}
        if not any(fields.values()):
            return None
        missing = [name for name, value in fields.items() if not value]
        if missing:
            raise OIDCConfigError("OIDC sign-in is partly configured; set " + ", ".join(missing))
        issuer = fields["OIDC_ISSUER"].rstrip("/")
        if urlparse(issuer).scheme != "https":
            raise OIDCConfigError("OIDC_ISSUER must be an https URL")
        redirect = urlparse(fields["OIDC_REDIRECT_URI"])
        if redirect.scheme not in {"http", "https"} or not redirect.netloc:
            raise OIDCConfigError("OIDC_REDIRECT_URI must be an absolute URL")
        if redirect.path != CALLBACK_PATH:
            raise OIDCConfigError(f"OIDC_REDIRECT_URI must end with {CALLBACK_PATH}")
        if redirect.scheme == "http" and redirect.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise OIDCConfigError("OIDC_REDIRECT_URI must use https outside localhost")
        name = str(values.get("OIDC_PROVIDER_NAME") or "").strip()
        if not name:
            name = "Google" if urlparse(issuer).hostname == "accounts.google.com" else "your account provider"
        register_secrets([fields["OIDC_CLIENT_SECRET"]])
        return cls(issuer, fields["OIDC_CLIENT_ID"], fields["OIDC_CLIENT_SECRET"],
                   fields["OIDC_REDIRECT_URI"], name[:60])


class CallbackQueryFilter(logging.Filter):
    """Masks the callback's query string (code, state) in uvicorn access-log lines."""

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


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def safe_return_path(value) -> str:
    """A same-site relative path to land on after sign-in; anything else gets the default."""
    if not isinstance(value, str) or not value or len(value) > 2048:
        return DEFAULT_RETURN_TO
    if (not value.startswith("/") or value.startswith("//") or "\\" in value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        return DEFAULT_RETURN_TO
    parsed = urlparse(value)
    if parsed.scheme or parsed.netloc or parsed.path.startswith("/api/"):
        return DEFAULT_RETURN_TO
    return value


def code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


class OIDCClient:
    """Discovery, token exchange and ID-token validation with cached provider metadata."""

    def __init__(self, settings: OIDCSettings, http: httpx.Client | None = None):
        self.settings = settings
        self.http = http or httpx.Client(timeout=HTTP_TIMEOUT_SECONDS, follow_redirects=False)
        self._lock = threading.Lock()
        self._metadata: dict | None = None
        self._metadata_at = 0.0
        self._keys: KeySet | None = None

    def _get_json(self, url: str) -> dict:
        if urlparse(url).scheme != "https":
            raise OIDCError("Provider metadata must use https")
        try:
            response = self.http.get(url)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            raise OIDCError("The sign-in provider could not be reached") from None
        if not isinstance(payload, dict):
            raise OIDCError("The sign-in provider returned unexpected metadata")
        return payload

    def metadata(self) -> dict:
        with self._lock:
            if self._metadata is None or time.monotonic() - self._metadata_at > METADATA_TTL_SECONDS:
                payload = self._get_json(self.settings.issuer + "/.well-known/openid-configuration")
                if str(payload.get("issuer", "")).rstrip("/") != self.settings.issuer:
                    raise OIDCError("Provider metadata names a different issuer")
                for field in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
                    if urlparse(str(payload.get(field, ""))).scheme != "https":
                        raise OIDCError("Provider metadata is incomplete")
                self._metadata, self._metadata_at, self._keys = payload, time.monotonic(), None
            return self._metadata

    def _key_set(self, refresh=False) -> KeySet:
        metadata = self.metadata()
        with self._lock:
            if self._keys is None or refresh:
                try:
                    self._keys = KeySet.import_key_set(self._get_json(metadata["jwks_uri"]))
                except (JoseError, ValueError, TypeError, KeyError):
                    raise OIDCError("The provider's signing keys could not be read") from None
            return self._keys

    def authorization_url(self, state: str, nonce: str, verifier: str) -> str:
        query = urlencode({
            "response_type": "code",
            "client_id": self.settings.client_id,
            "redirect_uri": self.settings.redirect_uri,
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge(verifier),
            "code_challenge_method": "S256",
            "prompt": "select_account",
        })
        return f"{self.metadata()['authorization_endpoint']}?{query}"

    def exchange_code(self, code: str, verifier: str) -> str:
        """Return the raw ID token; the access token is dropped here and never stored."""
        try:
            response = self.http.post(self.metadata()["token_endpoint"], data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.settings.redirect_uri,
                "client_id": self.settings.client_id,
                "client_secret": self.settings.client_secret,
                "code_verifier": verifier,
            }, headers={"Accept": "application/json"})
            payload = response.json() if response.content else {}
        except (httpx.HTTPError, ValueError):
            raise OIDCError("The sign-in provider could not be reached") from None
        if response.status_code != 200 or not isinstance(payload, dict):
            raise OIDCError("The sign-in provider rejected the code")
        token = payload.get("id_token")
        if not isinstance(token, str) or not token:
            raise OIDCError("The sign-in provider returned no ID token")
        return token

    def _decode(self, token: str, refresh: bool):
        return jwt.decode(token, self._key_set(refresh=refresh), algorithms=ALLOWED_ALGORITHMS)

    def validate_id_token(self, token: str, nonce: str) -> dict:
        try:
            try:
                decoded = self._decode(token, refresh=False)
            except (JoseError, ValueError) as error:
                # A key rotation shows up as an unknown key id: refetch the keys once.
                if "key" not in str(error).lower():
                    raise
                decoded = self._decode(token, refresh=True)
        except (JoseError, ValueError, TypeError):
            raise OIDCError("The ID token signature is not valid") from None
        claims = decoded.claims
        if not isinstance(claims, dict):
            raise OIDCError("The ID token has no claims")
        issuer = str(claims.get("iss", "")).rstrip("/")
        # Google documents both "https://accounts.google.com" and "accounts.google.com".
        if issuer != self.settings.issuer and "https://" + issuer != self.settings.issuer:
            raise OIDCError("The ID token comes from a different issuer")
        audience = claims.get("aud")
        audiences = audience if isinstance(audience, list) else [audience]
        if self.settings.client_id not in audiences:
            raise OIDCError("The ID token is for a different client")
        if len(audiences) > 1 and claims.get("azp") != self.settings.client_id:
            raise OIDCError("The ID token is for a different client")
        now = time.time()
        expiry, issued = claims.get("exp"), claims.get("iat")
        if not isinstance(expiry, (int, float)) or expiry + CLOCK_SKEW_SECONDS < now:
            raise OIDCError("The ID token has expired")
        if not isinstance(issued, (int, float)) or issued - CLOCK_SKEW_SECONDS > now:
            raise OIDCError("The ID token is not valid yet")
        if not isinstance(claims.get("nonce"), str) or not secrets.compare_digest(claims["nonce"], nonce):
            raise OIDCError("The ID token nonce does not match")
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
            raise OIDCError("The ID token has no subject")
        return claims


def _client_hash(client_address: str) -> str:
    return _hash("login-start:" + (client_address or "unknown"))


def start_login(engine: Engine, client: OIDCClient, client_address: str, return_to) -> tuple[str, str]:
    """Create a one-use transaction; return (transaction cookie value, provider URL)."""
    now = _now()
    ip_hash = _client_hash(client_address)
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    transaction_id = secrets.token_urlsafe(32)
    url = client.authorization_url(state, nonce, verifier)
    with Session(engine) as session, session.begin():
        session.execute(delete(LoginAttemptRecord).where(
            LoginAttemptRecord.attempted_at < now - LOGIN_START_WINDOW))
        session.execute(delete(OIDCTransactionRecord).where(OIDCTransactionRecord.expires_at < now))
        recent = session.scalar(select(func.count()).select_from(LoginAttemptRecord).where(
            LoginAttemptRecord.ip_hash == ip_hash,
            LoginAttemptRecord.attempted_at >= now - LOGIN_START_WINDOW))
        if recent >= LOGIN_START_LIMIT:
            raise TooManyLoginStarts()
        session.add(LoginAttemptRecord(ip_hash=ip_hash, attempted_at=now))
        session.add(OIDCTransactionRecord(
            id=_hash(transaction_id), state_hash=_hash(state), nonce=nonce, code_verifier=verifier,
            safe_return_to=safe_return_path(return_to), created_at=now,
            expires_at=now + timedelta(seconds=TRANSACTION_TTL_SECONDS)))
    return transaction_id, url


def consume_transaction(engine: Engine, cookie_value: str | None, state: str | None) -> tuple[str, str, str]:
    """Take the transaction for this state and cookie, deleting it so it works only once.

    Returns (nonce, PKCE verifier, return path)."""
    if not isinstance(state, str) or not state:
        raise OIDCError("The sign-in session is missing; start again")
    # Delete and commit first, so a failed check below still uses the state up.
    with Session(engine, expire_on_commit=False) as session, session.begin():
        record = session.scalar(select(OIDCTransactionRecord).where(
            OIDCTransactionRecord.state_hash == _hash(state)))
        if record is not None:
            session.delete(record)
    if record is None:
        raise OIDCError("The sign-in session is unknown or was already used")
    if not cookie_value or not secrets.compare_digest(record.id, _hash(cookie_value)):
        raise OIDCError("The sign-in session does not belong to this browser")
    if _aware(record.expires_at) <= _now():
        raise OIDCError("The sign-in session expired; start again")
    return record.nonce, record.code_verifier, record.safe_return_to


def provision_account(engine: Engine, issuer: str, claims: dict) -> tuple[str, str]:
    """Find or create the user, personal workspace and owner membership in one transaction.

    Identity is (issuer, subject) only; an email never links accounts."""
    subject = claims["sub"]
    email = claims.get("email") if claims.get("email_verified") is True else None
    email = email[:320] if isinstance(email, str) and email else None
    name = claims.get("name") if isinstance(claims.get("name"), str) else None
    name = (name or "").strip()[:255] or None
    now = _now()
    with Session(engine) as session, session.begin():
        user = session.scalar(select(UserRecord).where(
            UserRecord.issuer == issuer, UserRecord.subject == subject))
        if user is not None:
            membership = session.scalar(select(WorkspaceMemberRecord).where(
                WorkspaceMemberRecord.user_id == user.id).order_by(WorkspaceMemberRecord.created_at))
            if membership is None:
                raise OIDCError("This account has no workspace")
            if email:
                user.email = email
            if name:
                user.display_name = name
            user.updated_at = now
            return user.id, membership.workspace_id
        user = UserRecord(id=str(uuid.uuid4()), issuer=issuer, subject=subject, email=email,
                          display_name=name, created_at=now, updated_at=now)
        workspace = WorkspaceRecord(id=str(uuid.uuid4()),
                                    name=f"{name}'s workspace" if name else "My workspace",
                                    created_at=now)
        session.add_all([user, workspace])
        session.flush()
        session.add(WorkspaceMemberRecord(workspace_id=workspace.id, user_id=user.id,
                                          role="owner", created_at=now))
        return user.id, workspace.id


def finish_login(engine: Engine, client: OIDCClient, cookie_value, state, code) -> tuple[str, str, str]:
    """Validate the callback; return (user id, workspace id, return path)."""
    nonce, verifier, return_to = consume_transaction(engine, cookie_value, state)
    if not isinstance(code, str) or not code or len(code) > 2048:
        raise OIDCError("The provider returned no code")
    claims = client.validate_id_token(client.exchange_code(code, verifier), nonce)
    user_id, workspace_id = provision_account(engine, client.settings.issuer, claims)
    return user_id, workspace_id, return_to
