"""OIDC sign-in (add-saas-auth-tenancy tasks 3.1, 3.2, 3.5, 3.6, 4.1) against a mocked provider."""
import logging
import sys
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import oidc
from app.db import LoginAttemptRecord, OIDCTransactionRecord, UserRecord, WorkspaceMemberRecord, WorkspaceRecord
from app.main import create_app
from tests.api.test_api import FAKE

ISSUER = "https://accounts.google.com"
CLIENT_ID = "client-123.apps.googleusercontent.com"
SECRET = "test-client-secret-value"
REDIRECT = "http://localhost:3000/api/auth/google/callback"
CODE = "auth-code-from-provider"


class Provider:
    """A mocked OIDC provider: discovery, JWKS and a token endpoint that mints ID tokens."""

    def __init__(self):
        self.key = RSAKey.generate_key(2048, parameters={"kid": "key-1"})
        self.signing_key = self.key
        self.claims = {}
        self.nonce = None
        self.token_requests = []

    def id_token(self):
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": CLIENT_ID, "sub": "google-sub-1", "iat": now,
                  "exp": now + 3600, "nonce": self.nonce, "email": "creator@example.com",
                  "email_verified": True, "name": "Creator One"}
        claims.update(self.claims)
        claims = {name: value for name, value in claims.items() if value is not ...}
        return jwt.encode({"alg": "RS256", "kid": self.signing_key.kid}, claims, self.signing_key)

    def handler(self, request: httpx.Request):
        url = str(request.url)
        if url == ISSUER + "/.well-known/openid-configuration":
            return httpx.Response(200, json={
                "issuer": ISSUER,
                "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
                "token_endpoint": "https://oauth2.googleapis.com/token",
                "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs"})
        if url == "https://www.googleapis.com/oauth2/v3/certs":
            return httpx.Response(200, json=KeySet([self.key]).as_dict(private=False))
        if url == "https://oauth2.googleapis.com/token":
            form = parse_qs(request.content.decode())
            self.token_requests.append(form)
            if form.get("code") != [CODE]:
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"id_token": self.id_token(), "access_token": "provider-access"})
        return httpx.Response(404)


@pytest.fixture
def provider():
    return Provider()


@pytest.fixture
def app_client(tmp_path, monkeypatch, database_engine, provider):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    monkeypatch.setenv("AUTH_ALLOW_INSECURE_COOKIE", "true")
    monkeypatch.setenv("WEB_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("OIDC_CLIENT_SECRET", SECRET)
    monkeypatch.setenv("OIDC_REDIRECT_URI", REDIRECT)
    app = create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)
    app.state.oidc.http = httpx.Client(transport=httpx.MockTransport(provider.handler))
    with TestClient(app, follow_redirects=False) as client:
        yield client


def start(client, provider, return_to="/jobs"):
    response = client.get("/api/auth/oidc/login", params={"return_to": return_to})
    assert response.status_code == 303, response.text
    query = parse_qs(urlparse(response.headers["location"]).query)
    provider.nonce = query["nonce"][0]
    return query["state"][0], query


def count(engine, model):
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(model))


def test_config_reports_provider_without_secrets(app_client):
    body = app_client.get("/api/auth/config").json()
    assert body == {"oidc_enabled": True, "provider_name": "Google"}


def test_config_and_routes_when_sign_in_is_off(tmp_path, database_engine, monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine),
                    follow_redirects=False) as client:
        assert client.get("/api/auth/config").json() == {"oidc_enabled": False, "provider_name": None}
        assert client.get("/api/auth/oidc/login").status_code == 404
        assert client.get("/api/auth/google/callback").status_code == 404


def test_login_start_redirects_with_pkce_state_and_nonce(app_client, provider, database_engine):
    response = app_client.get("/api/auth/oidc/login", params={"return_to": "/jobs?tab=1"})
    location = urlparse(response.headers["location"])
    query = parse_qs(location.query)
    assert location.netloc == "accounts.google.com"
    assert query["client_id"] == [CLIENT_ID] and query["redirect_uri"] == [REDIRECT]
    assert query["response_type"] == ["code"] and query["code_challenge_method"] == ["S256"]
    assert query["scope"] == ["openid email profile"]
    assert len(query["state"][0]) >= 32 and len(query["nonce"][0]) >= 32
    cookie = response.headers["set-cookie"]
    assert "vm_oidc=" in cookie and "HttpOnly" in cookie and "Path=/api/auth" in cookie
    assert "samesite=lax" in cookie.lower()
    with Session(database_engine) as session:
        record = session.scalar(select(OIDCTransactionRecord))
    assert record.safe_return_to == "/jobs?tab=1"
    assert record.state_hash != query["state"][0], "only a hash of the state is stored"
    assert oidc.code_challenge(record.code_verifier) == query["code_challenge"][0]


def test_first_sign_in_provisions_once_and_returns_to_the_page(app_client, provider, database_engine):
    state, _ = start(app_client, provider)
    response = app_client.get("/api/auth/google/callback", params={"state": state, "code": CODE})
    assert response.status_code == 303 and response.headers["location"] == "/jobs"
    assert app_client.cookies.get("vm_session") and app_client.cookies.get("vm_csrf")
    me = app_client.get("/api/auth/me").json()
    assert me["user"] == {"email": "creator@example.com", "display_name": "Creator One"}
    assert me["workspace"]["name"] == "Creator One's workspace"
    token_form = provider.token_requests[0]
    assert token_form["code_verifier"][0] and token_form["redirect_uri"] == [REDIRECT]

    app_client.cookies.clear()
    state, _ = start(app_client, provider)
    provider.claims = {"name": "Creator Renamed"}
    assert app_client.get("/api/auth/google/callback",
                          params={"state": state, "code": CODE}).status_code == 303
    assert app_client.get("/api/auth/me").json()["workspace"]["id"] == me["workspace"]["id"]
    assert (count(database_engine, UserRecord), count(database_engine, WorkspaceRecord),
            count(database_engine, WorkspaceMemberRecord)) == (1, 1, 1)
    with Session(database_engine) as session:
        user = session.scalar(select(UserRecord))
        assert (user.issuer, user.subject, user.display_name) == (ISSUER, "google-sub-1", "Creator Renamed")
        assert session.scalar(select(WorkspaceMemberRecord)).role == "owner"


def failed(response, outcome="failed"):
    return response.status_code == 303 and response.headers["location"] == f"/?signin={outcome}"


def test_callback_replay_is_rejected(app_client, provider, database_engine):
    state, _ = start(app_client, provider)
    transaction_cookie = app_client.cookies.get("vm_oidc")
    assert app_client.get("/api/auth/google/callback", params={"state": state, "code": CODE}).status_code == 303
    app_client.cookies.clear()
    app_client.cookies.set("vm_oidc", transaction_cookie, path="/api/auth")
    assert failed(app_client.get("/api/auth/google/callback", params={"state": state, "code": CODE}))
    assert app_client.cookies.get("vm_session") is None


@pytest.mark.parametrize("case", ["missing_cookie", "other_cookie", "missing_state", "unknown_state", "expired"])
def test_bad_transactions_create_no_session(app_client, provider, database_engine, case):
    state, _ = start(app_client, provider)
    params = {"state": state, "code": CODE}
    if case == "missing_cookie":
        app_client.cookies.clear()
    elif case == "other_cookie":
        app_client.cookies.clear()
        app_client.cookies.set("vm_oidc", "someone-elses-transaction", path="/api/auth")
    elif case == "missing_state":
        params.pop("state")
    elif case == "unknown_state":
        params["state"] = "not-the-state"
    elif case == "expired":
        with Session(database_engine) as session, session.begin():
            session.execute(update(OIDCTransactionRecord).values(expires_at=oidc._now().replace(year=2000)))
    assert failed(app_client.get("/api/auth/google/callback", params=params))
    assert app_client.cookies.get("vm_session") is None
    assert count(database_engine, UserRecord) == 0
    if case in {"missing_cookie", "other_cookie", "expired"}:
        assert count(database_engine, OIDCTransactionRecord) == 0, "a failed callback still uses up the state"


@pytest.mark.parametrize("claims", [
    {"aud": "another-client"},
    {"iss": "https://evil.example.com"},
    {"exp": int(time.time()) - 3600},
    {"iat": int(time.time()) + 3600},
    {"nonce": "wrong-nonce"},
    {"sub": ...},
    {"aud": [CLIENT_ID, "another-client"], "azp": "another-client"},
])
def test_invalid_id_token_claims_are_rejected(app_client, provider, database_engine, claims):
    state, _ = start(app_client, provider)
    provider.claims = claims
    assert failed(app_client.get("/api/auth/google/callback", params={"state": state, "code": CODE}))
    assert count(database_engine, UserRecord) == 0 and app_client.cookies.get("vm_session") is None


def test_token_signed_by_an_unknown_key_is_rejected(app_client, provider, database_engine):
    state, _ = start(app_client, provider)
    provider.signing_key = RSAKey.generate_key(2048, parameters={"kid": "key-1"})
    assert failed(app_client.get("/api/auth/google/callback", params={"state": state, "code": CODE}))
    assert count(database_engine, UserRecord) == 0


def test_google_issuer_without_scheme_is_accepted(app_client, provider):
    state, _ = start(app_client, provider)
    provider.claims = {"iss": "accounts.google.com"}
    assert app_client.get("/api/auth/google/callback",
                          params={"state": state, "code": CODE}).headers["location"] == "/jobs"


def test_rejected_code_and_provider_error(app_client, provider, database_engine):
    state, _ = start(app_client, provider)
    assert failed(app_client.get("/api/auth/google/callback", params={"state": state, "code": "bad"}))
    state, _ = start(app_client, provider)
    response = app_client.get("/api/auth/google/callback", params={"state": state, "error": "access_denied"})
    assert failed(response, "cancelled")
    assert count(database_engine, OIDCTransactionRecord) == 0 and count(database_engine, UserRecord) == 0


def test_same_email_with_a_different_subject_is_a_different_account(app_client, provider, database_engine):
    for subject in ("google-sub-1", "google-sub-2"):
        app_client.cookies.clear()
        state, _ = start(app_client, provider)
        provider.claims = {"sub": subject}
        assert app_client.get("/api/auth/google/callback",
                              params={"state": state, "code": CODE}).status_code == 303
    assert count(database_engine, UserRecord) == 2 and count(database_engine, WorkspaceRecord) == 2


def test_unverified_email_is_not_stored(app_client, provider, database_engine):
    state, _ = start(app_client, provider)
    provider.claims = {"email_verified": False}
    app_client.get("/api/auth/google/callback", params={"state": state, "code": CODE})
    with Session(database_engine) as session:
        assert session.scalar(select(UserRecord)).email is None


def test_login_start_is_limited_to_20_per_15_minutes(app_client, database_engine):
    for _ in range(oidc.LOGIN_START_LIMIT):
        assert app_client.get("/api/auth/oidc/login").status_code == 303
    response = app_client.get("/api/auth/oidc/login")
    assert response.status_code == 429
    with Session(database_engine) as session, session.begin():
        session.execute(update(LoginAttemptRecord).values(attempted_at=oidc._now().replace(year=2000)))
    assert app_client.get("/api/auth/oidc/login").status_code == 303
    assert count(database_engine, LoginAttemptRecord) == 1, "old attempts are pruned"


def test_login_start_rejects_a_foreign_origin(app_client):
    response = app_client.get("/api/auth/oidc/login", headers={"Origin": "https://evil.example.com"})
    assert response.status_code == 403


def test_no_secrets_or_tokens_in_logs_or_responses(app_client, provider, caplog):
    caplog.set_level(logging.DEBUG)
    state, _ = start(app_client, provider)
    provider.claims = {"aud": "another-client"}
    app_client.get("/api/auth/google/callback", params={"state": state, "code": CODE})
    state, _ = start(app_client, provider)
    provider.claims = {}
    response = app_client.get("/api/auth/google/callback", params={"state": state, "code": CODE})
    # The test client logs its own request URLs (logger "httpx2"); only the server side counts.
    server_logs = "\n".join(record.getMessage() for record in caplog.records
                            if not record.name.startswith("httpx2"))
    text = server_logs + response.text + app_client.get("/api/auth/me").text
    for value in (SECRET, CODE, "provider-access", state, provider.id_token()[:40]):
        assert value not in text


def test_access_log_masks_the_callback_query():
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:1", "GET", f"/api/auth/google/callback?state=s&code={CODE}",
                                "1.1", 303), None)
    oidc.CallbackQueryFilter().filter(record)
    assert CODE not in record.getMessage() and "callback?[REDACTED]" in record.getMessage()
    other = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "%s %s %s", ("a", "GET", "/api/jobs?x=1"), None)
    oidc.CallbackQueryFilter().filter(other)
    assert "/api/jobs?x=1" in other.getMessage()


@pytest.mark.parametrize("value,expected", [
    ("/jobs", "/jobs"),
    ("/generate/video?x=1", "/generate/video?x=1"),
    (None, oidc.DEFAULT_RETURN_TO),
    ("https://evil.example.com/", oidc.DEFAULT_RETURN_TO),
    ("//evil.example.com", oidc.DEFAULT_RETURN_TO),
    ("/\\evil.example.com", oidc.DEFAULT_RETURN_TO),
    ("jobs", oidc.DEFAULT_RETURN_TO),
    ("/api/auth/logout", oidc.DEFAULT_RETURN_TO),
    ("/jobs\r\nSet-Cookie: x=1", oidc.DEFAULT_RETURN_TO),
])
def test_safe_return_path(value, expected):
    assert oidc.safe_return_path(value) == expected


def test_settings_off_partial_and_wrong_callback(tmp_path, monkeypatch):
    assert oidc.OIDCSettings.load(tmp_path) is None
    monkeypatch.setenv("OIDC_CLIENT_ID", CLIENT_ID)
    with pytest.raises(oidc.OIDCConfigError, match="OIDC_ISSUER"):
        oidc.OIDCSettings.load(tmp_path)
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_CLIENT_SECRET", SECRET)
    monkeypatch.setenv("OIDC_REDIRECT_URI", "http://localhost:3000/callback")
    with pytest.raises(oidc.OIDCConfigError, match="/api/auth/google/callback"):
        oidc.OIDCSettings.load(tmp_path)
    monkeypatch.setenv("OIDC_REDIRECT_URI", "http://example.com/api/auth/google/callback")
    with pytest.raises(oidc.OIDCConfigError, match="https"):
        oidc.OIDCSettings.load(tmp_path)
    monkeypatch.setenv("OIDC_REDIRECT_URI", REDIRECT)
    settings = oidc.OIDCSettings.load(tmp_path)
    assert settings.provider_name == "Google" and SECRET not in repr(settings.provider_name)


def test_failed_provisioning_leaves_no_partial_rows(database_engine, monkeypatch):
    def broken_membership(**_fields):
        raise RuntimeError("membership insert failed")
    monkeypatch.setattr(oidc, "WorkspaceMemberRecord", broken_membership)
    with pytest.raises(RuntimeError):
        oidc.provision_account(database_engine, ISSUER, {"sub": "new-sub", "name": "New"})
    assert (count(database_engine, UserRecord), count(database_engine, WorkspaceRecord)) == (0, 0)
