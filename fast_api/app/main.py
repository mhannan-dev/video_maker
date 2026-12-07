"""FastAPI application factory; the CLI remains the video execution boundary."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import json
import sys
import random
import secrets
import uuid
from typing import Literal
from urllib.parse import urlparse
import tempfile
from threading import Event, Thread

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from .jobs import JobStore, public_licence, scrub
from .runner import JobRunner
from .options import OptionService, bgm_files
from dataclasses import replace
from .schemas import (CreateJob, CreatorScript, DraftScript, ProductionProjectUpdate, ProductionSheet,
                      QuickLogin, ScriptQualityCheck, SplitScript)
from pipeline.script_gen import compose_script, scene_count_range, split_script
from pipeline.script_hints import evaluate_script
from .audio_library import ImportTrack, import_track, track_info, MAX_REQUEST_BYTES
from .uploads import (UploadError, UploadStore, creator_media, media_options, prepare_workspace,
                      public as public_upload)
from pipeline.custom_media import load_manifest
from pydantic import ValidationError
from .db import ProductionProjectRecord, make_engine, upgrade_to_head, wait_for_database
from .auth import (
    AuthContext,
    AuthSettings,
    CSRF_COOKIE,
    SESSION_COOKIE,
    create_session,
    csrf_matches,
    origin_is_allowed,
    request_is_loopback,
    resolve_session,
    revoke_session,
    rotate_csrf_token,
)
from .youtube_service import (
    CALLBACK_PATH as YOUTUBE_CALLBACK_PATH,
    STATE_COOKIE as YOUTUBE_STATE_COOKIE,
    YouTubeError,
    YouTubeSettings,
    analytics_summary,
    consume_transaction,
    create_transaction,
    decrypt_credentials,
    disconnect as disconnect_youtube,
    fetch_channel,
    get_credentials as youtube_credentials,
    install_log_filter as install_youtube_log_filter,
    new_state as new_youtube_state,
    oauth_flow as youtube_oauth_flow,
    public_connection,
    recent_videos,
    save_connection,
    upload_video as upload_youtube_video,
    youtube_analytics_service,
    youtube_data_service,
)
from .db import YouTubeConnectionRecord
from .seeders import DevQuickLoginSeeder
from .oidc import (CALLBACK_PATH, TRANSACTION_COOKIE, OIDCClient, OIDCError, OIDCSettings,
                   TooManyLoginStarts, finish_login, install_log_filter, start_login)
from sqlalchemy import desc, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from pipeline.config import Settings, redact
from pipeline.languages import LANGUAGES
from pipeline.daily_logging import configure_daily_logging
from pipeline.paths import CODE_ROOT, PROJECT_ROOT
from pipeline.retention import prune_uploads, prune_workspaces
from pipeline.workspace import read_json


class PublicJSONResponse(JSONResponse):
    def render(self, content):
        return super().render(scrub(content))


def public_draft(script):
    """Only the fields a creator script accepts, trimmed to its limits."""
    return {"title": str(script.get("title", "")).strip()[:200] or "My video",
            "scenes": [{"narration": str(scene["narration"]).strip()[:2000],
                        "visual_keyword": str(scene["visual_keyword"]).strip()[:60]}
                       for scene in script["scenes"][:40]]}


def sample_draft(topic, duration):
    """Deterministic draft for the fake pipeline: one scene per allowed minimum, no network."""
    count, _ = scene_count_range(duration)
    subject = " ".join(topic.split())[:80]
    return {"title": subject[:200] or "My video",
            "scenes": [{"narration": f"Scene {number} about {subject}.", "visual_keyword": f"sample scene {number}"}
                       for number in range(1, count + 1)]}

WEB_HOST = os.environ.get("WEB_HOST", "127.0.0.1")
WEB_PORT = int(os.environ.get("WEB_PORT", "8000"))
logger = logging.getLogger(__name__)
LOG_DIR = CODE_ROOT / "logs"

def configure_api_logging(project_root: Path, log_dir: Path | None = None):
    logging_settings = Settings.load(Path(project_root) / ".env")
    configure_daily_logging("api", logging_settings, log_dir or LOG_DIR)
    logging.getLogger().setLevel(getattr(logging, logging_settings.log_level))


def create_app(project_root=None, runner_cmd=None, engine=None, retention_interval_seconds=86400, assistant_client=None):
    root = Path(project_root or PROJECT_ROOT).resolve()
    auth_settings = AuthSettings.load(root)
    oidc_settings = OIDCSettings.load(root)
    youtube_settings = YouTubeSettings.load(root)
    retention_days = Settings.load(root / ".env").temp_retention_days
    if retention_interval_seconds <= 0:
        raise ValueError("retention_interval_seconds must be greater than zero")
    owns_engine = engine is None
    if engine is None:
        engine = make_engine(project_root=root)
    fake = os.environ.get("VIDEO_UI_FAKE_PIPELINE") == "1"
    if runner_cmd is None and fake:
        runner_cmd = [sys.executable, str(CODE_ROOT / "tests/fixtures/fake_pipeline.py")]

    retention_stop = Event()

    def retention_loop():
        while not retention_stop.is_set():
            try:
                with store.retention_candidates() as candidates:
                    prune_workspaces(root / "assets/temp", root / "output", retention_days,
                                     managed_candidates=candidates)
            except Exception as error:
                logger.warning("Temporary workspace cleanup failed: %s", redact(error))
            try:
                # Staged creator uploads no job used, and abandoned partial uploads.
                prune_uploads(root / "assets/uploads", retention_days)
            except Exception as error:
                logger.warning("Staged upload cleanup failed: %s", redact(error))
            if retention_stop.wait(retention_interval_seconds):
                break

    retention_thread = Thread(
        target=retention_loop,
        name="temp-retention",
        daemon=True,
    )

    @asynccontextmanager
    async def lifespan(application):
        try:
            configure_api_logging(root, LOG_DIR)
            wait_for_database(engine, timeout=30)
            upgrade_to_head(engine)
            store.import_files()
            store.recover()
            runner.start()
            retention_thread.start()
            yield
        finally:
            retention_stop.set()
            if retention_thread.ident is not None:
                retention_thread.join()
            application.state.runner.close()
            if owns_engine:
                engine.dispose()

    application = FastAPI(title="AI Video Maker", lifespan=lifespan, default_response_class=PublicJSONResponse)
    application.state.project_root = root
    application.state.runner_cmd = runner_cmd
    application.state.engine = engine
    application.state.auth_settings = auth_settings
    application.state.retention_stop = retention_stop
    application.state.retention_thread = retention_thread
    application.state.dev_quicklogin_seeder = DevQuickLoginSeeder()
    application.state.oidc = OIDCClient(oidc_settings) if oidc_settings else None
    application.state.youtube_settings = youtube_settings
    if oidc_settings:
        install_log_filter()
    if youtube_settings:
        install_youtube_log_filter()
    application.state.store = JobStore(root, engine)
    application.state.uploads = UploadStore(root)
    application.state.runner = JobRunner(application.state.store, runner_cmd)
    application.state.options = OptionService(root, fake)
    store, runner, options = application.state.store, application.state.runner, application.state.options
    upload_store = application.state.uploads

    @application.exception_handler(RequestValidationError)
    async def safe_validation(request, error):
        response = await request_validation_exception_handler(request, error)
        return PublicJSONResponse(json.loads(response.body), status_code=422)

    def current_auth(request: Request) -> AuthContext:
        context = resolve_session(engine, request.cookies.get(SESSION_COOKIE))
        if context is None:
            raise HTTPException(401, "Authentication required")
        return context

    def require_csrf(request: Request, context: AuthContext = Depends(current_auth)):
        if (
            not origin_is_allowed(request, auth_settings)
            or not csrf_matches(
                context,
                request.cookies.get(CSRF_COOKIE),
                request.headers.get("x-csrf-token"),
            )
        ):
            raise HTTPException(403, "CSRF validation failed")
        return context

    from .assistant import install_assistant
    install_assistant(application, current_auth, require_csrf, lambda: options.settings(), assistant_client)

    def youtube_enabled():
        if youtube_settings is None:
            raise HTTPException(503, "YouTube integration is not configured")
        return youtube_settings

    def youtube_dashboard_redirect(status: str):
        if youtube_settings is None:
            return RedirectResponse("/youtube?youtube=error", status_code=303)
        origin = urlparse(youtube_settings.redirect_uri)
        return RedirectResponse(f"{origin.scheme}://{origin.netloc}/youtube?youtube={status}", status_code=303)

    @application.get("/auth/youtube/login")
    def youtube_login(request: Request, context: AuthContext = Depends(current_auth)):
        settings = youtube_enabled()
        if request.headers.get("origin") and not origin_is_allowed(request, auth_settings):
            raise HTTPException(403, "Request origin is not allowed")
        state = new_youtube_state()
        create_transaction(engine, state, context.workspace_id, context.session_id)
        flow = youtube_oauth_flow(settings, state)
        authorization_url, _ = flow.authorization_url(
            access_type="offline", include_granted_scopes="true", prompt="consent"
        )
        response = RedirectResponse(authorization_url, status_code=303)
        response.set_cookie(
            YOUTUBE_STATE_COOKIE, state, max_age=600, httponly=True, secure=auth_settings.cookie_secure,
            samesite="lax", path="/api/auth/youtube",
        )
        return response

    @application.get(YOUTUBE_CALLBACK_PATH)
    def youtube_callback(
        request: Request,
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
    ):
        settings = youtube_settings
        if settings is None or not state or not request.cookies.get(YOUTUBE_STATE_COOKIE) \
                or not secrets.compare_digest(state, request.cookies.get(YOUTUBE_STATE_COOKIE, "")):
            response = youtube_dashboard_redirect("error")
            response.delete_cookie(YOUTUBE_STATE_COOKIE, path="/api/auth/youtube")
            return response
        transaction = consume_transaction(engine, state)
        context = resolve_session(engine, request.cookies.get(SESSION_COOKIE))
        if transaction is None or context is None or (transaction != (context.workspace_id, context.session_id)):
            response = youtube_dashboard_redirect("error")
            response.delete_cookie(YOUTUBE_STATE_COOKIE, path="/api/auth/youtube")
            return response
        if error or not code:
            response = youtube_dashboard_redirect("denied" if error == "access_denied" else "error")
            response.delete_cookie(YOUTUBE_STATE_COOKIE, path="/api/auth/youtube")
            return response
        try:
            flow = youtube_oauth_flow(settings, state)
            flow.fetch_token(code=code)
            credentials = flow.credentials
            channel_id, channel_title, _ = fetch_channel(youtube_data_service(credentials))
            if not credentials.refresh_token:
                with Session(engine) as session:
                    existing = session.get(YouTubeConnectionRecord, context.workspace_id)
                    if existing:
                        prior = decrypt_credentials(settings, existing.encrypted_credentials)
                        credentials.refresh_token = prior.refresh_token
            if not credentials.refresh_token:
                raise YouTubeError("Google did not return offline access; reconnect and approve access")
            save_connection(engine, settings, context.workspace_id, channel_id, channel_title, credentials)
            result = youtube_dashboard_redirect("connected")
        except Exception:
            logger.warning("YouTube OAuth callback failed for workspace %s", context.workspace_id)
            result = youtube_dashboard_redirect("error")
        result.delete_cookie(YOUTUBE_STATE_COOKIE, path="/api/auth/youtube")
        return result

    @application.get("/api/youtube/connection")
    def youtube_connection(context: AuthContext = Depends(current_auth)):
        return public_connection(engine, context.workspace_id) or {"connected": False}

    @application.delete("/api/youtube/connection", status_code=204)
    def youtube_disconnect(context: AuthContext = Depends(current_auth), _csrf=Depends(require_csrf)):
        disconnect_youtube(engine, context.workspace_id)
        return Response(status_code=204)

    @application.get("/api/youtube/stats")
    def youtube_stats(context: AuthContext = Depends(current_auth)):
        settings = youtube_enabled()
        try:
            credentials = youtube_credentials(engine, settings, context.workspace_id)
            return analytics_summary(youtube_analytics_service(credentials))
        except YouTubeError as error:
            raise HTTPException(409, str(error)) from None
        except Exception:
            logger.warning("YouTube analytics request failed for workspace %s", context.workspace_id)
            raise HTTPException(502, "YouTube analytics are temporarily unavailable") from None

    @application.get("/api/youtube/videos/recent")
    def youtube_recent_videos(context: AuthContext = Depends(current_auth)):
        settings = youtube_enabled()
        try:
            credentials = youtube_credentials(engine, settings, context.workspace_id)
            return {"videos": recent_videos(youtube_data_service(credentials), limit=10)}
        except YouTubeError as error:
            raise HTTPException(409, str(error)) from None
        except Exception:
            logger.warning("YouTube recent-video request failed for workspace %s", context.workspace_id)
            raise HTTPException(502, "YouTube videos are temporarily unavailable") from None

    @application.post("/api/youtube/upload")
    def youtube_upload(
        file: UploadFile = File(...),
        title: str = Form(...),
        description: str = Form(""),
        tags: str = Form("[]"),
        privacy_status: Literal["private", "unlisted", "public"] = Form("private"),
        context: AuthContext = Depends(current_auth),
        _csrf=Depends(require_csrf),
    ):
        settings = youtube_enabled()
        try:
            credentials = youtube_credentials(engine, settings, context.workspace_id)
        except YouTubeError as error:
            raise HTTPException(409, str(error)) from None
        safe_title = title.strip()
        if not safe_title or len(safe_title) > 100:
            raise RequestValidationError([{"loc": ("body", "title"), "msg": "Title must contain 1–100 characters", "type": "value_error"}])
        if len(description) > 5000:
            raise RequestValidationError([{"loc": ("body", "description"), "msg": "Description must be at most 5000 characters", "type": "value_error"}])
        try:
            parsed_tags = json.loads(tags)
        except (ValueError, TypeError):
            parsed_tags = None
        if not isinstance(parsed_tags, list) or len(parsed_tags) > 50 \
                or any(not isinstance(tag, str) or not tag.strip() or len(tag) > 100 for tag in parsed_tags) \
                or sum(len(tag) for tag in parsed_tags) + max(0, len(parsed_tags) - 1) > 500:
            raise RequestValidationError([{"loc": ("body", "tags"), "msg": "Tags must be a JSON list of up to 50 short strings (500 characters total)", "type": "value_error"}])
        filename = file.filename or ""
        extension = Path(filename).suffix.lower()
        video_types = {
            ".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/mp4",
            ".webm": "video/webm", ".avi": "video/x-msvideo", ".mkv": "video/x-matroska",
            ".mpeg": "video/mpeg", ".mpg": "video/mpeg", ".3gp": "video/3gpp",
        }
        if extension not in video_types:
            raise RequestValidationError([{"loc": ("body", "file"), "msg": "Choose an MP4, MOV, M4V, WebM, AVI, MKV, MPEG or 3GP video", "type": "value_error"}])
        if file.content_type and file.content_type not in {video_types[extension], "application/octet-stream"}:
            raise RequestValidationError([{"loc": ("body", "file"), "msg": "Video file type does not match its extension", "type": "value_error"}])
        temp_root = root / "assets" / "temp" / "youtube-upload" / context.workspace_id
        temp_root.mkdir(parents=True, exist_ok=True)
        path = temp_root / f"{uuid.uuid4().hex}{extension}"
        byte_count = 0
        max_bytes = 300 * 1024 * 1024
        try:
            with path.open("xb") as destination:
                while chunk := file.file.read(1024 * 1024):
                    byte_count += len(chunk)
                    if byte_count > max_bytes:
                        raise HTTPException(413, "Choose a video smaller than 300 MB")
                    destination.write(chunk)
            if byte_count == 0:
                raise RequestValidationError([{"loc": ("body", "file"), "msg": "Choose a non-empty rendered video", "type": "value_error"}])
            service = youtube_data_service(credentials)
            return upload_youtube_video(
                service, path, title=safe_title, description=description,
                tags=[tag.strip() for tag in parsed_tags], privacy_status=privacy_status,
                mimetype=video_types[extension],
            )
        except HTTPException:
            raise
        except RequestValidationError:
            raise
        except YouTubeError as error:
            raise HTTPException(502, str(error)) from None
        except Exception:
            logger.warning("YouTube upload failed for workspace %s", context.workspace_id)
            raise HTTPException(502, "YouTube upload failed; check the connection and try again") from None
        finally:
            file.file.close()
            path.unlink(missing_ok=True)
        return context

    def project_json(record: ProductionProjectRecord):
        return {
            "id": record.id,
            "sheet": record.sheet,
            "selected_title": record.selected_title,
            "checked_items": record.checked_items,
            "created_at": record.created_at.isoformat(),
            "updated_at": record.updated_at.isoformat(),
        }

    @application.post("/api/projects", status_code=201)
    def create_production_project(
        body: ProductionSheet,
        context: AuthContext = Depends(current_auth),
        _csrf=Depends(require_csrf),
    ):
        timestamp = datetime.now(timezone.utc)
        record = ProductionProjectRecord(
            id=str(uuid.uuid4()),
            workspace_id=context.workspace_id,
            sheet=body.model_dump(),
            selected_title=body.title_options[0],
            checked_items=[],
            created_at=timestamp,
            updated_at=timestamp,
        )
        with Session(engine) as session:
            session.add(record)
            session.commit()
            session.refresh(record)
            return project_json(record)

    @application.get("/api/projects")
    def list_production_projects(context: AuthContext = Depends(current_auth)):
        with Session(engine) as session:
            records = session.scalars(
                select(ProductionProjectRecord)
                .where(ProductionProjectRecord.workspace_id == context.workspace_id)
                .order_by(desc(ProductionProjectRecord.updated_at))
            ).all()
            return {"projects": [project_json(record) for record in records]}

    @application.patch("/api/projects/{project_id}")
    def update_production_project(
        project_id: str,
        body: ProductionProjectUpdate,
        context: AuthContext = Depends(current_auth),
        _csrf=Depends(require_csrf),
    ):
        if not body.model_fields_set:
            raise RequestValidationError([{"loc": ("body",), "msg": "Provide a project update", "type": "value_error"}])
        with Session(engine) as session:
            record = session.scalar(
                select(ProductionProjectRecord).where(
                    ProductionProjectRecord.id == project_id,
                    ProductionProjectRecord.workspace_id == context.workspace_id,
                )
            )
            if record is None:
                raise HTTPException(404, "Project not found")
            if "selected_title" in body.model_fields_set:
                if body.selected_title not in record.sheet["title_options"]:
                    raise RequestValidationError([{
                        "loc": ("body", "selected_title"),
                        "msg": "Choose one of this project's title options",
                        "type": "value_error",
                    }])
                record.selected_title = body.selected_title
            if body.checked_items is not None:
                notes = record.sheet["visual_editing_notes"]
                if len(set(body.checked_items)) != len(body.checked_items) or any(
                    index < 0 or index >= len(notes) for index in body.checked_items
                ):
                    raise RequestValidationError([{
                        "loc": ("body", "checked_items"),
                        "msg": "Checklist items must be unique valid note indexes",
                        "type": "value_error",
                    }])
                record.checked_items = body.checked_items
            record.updated_at = datetime.now(timezone.utc)
            session.commit()
            session.refresh(record)
            return project_json(record)
        return context

    def job_or_404(job_id, workspace_id):
        try:
            return store.get_for_workspace(job_id, workspace_id)
        except (KeyError, ValueError, OSError):
            raise HTTPException(404, "Job not found") from None

    def public(job, with_log=False):
        result = job.public()
        # Web jobs stored before frame rates were selectable always rendered at 30 fps.
        if isinstance(result.get("options"), dict):
            result["options"].setdefault("frame_rate", 30)
            result["options"].setdefault("effects_mode", "off")
        result["queue_position"] = runner.queue_position(job.id) if job.status == "queued" else None
        if with_log:
            try:
                path = store.workspace(job.id).path("job.log")
                result["log"] = path.read_text(encoding="utf-8", errors="replace").splitlines()[-200:] if path.is_file() else []
            except KeyError:
                result["log"] = []
        return scrub(result)

    @application.get("/api/health")
    def health():
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse(
                {"status":"degraded", "database":"unavailable"},
                status_code=503,
            )
        return {"status":"ok", "database":"ok"}

    def require_dev_quicklogin(request: Request):
        if (
            not auth_settings.dev_quicklogin_enabled
            or not request_is_loopback(request, auth_settings.app_env)
        ):
            raise HTTPException(404, "Not found")

    @application.get("/api/auth/dev/accounts")
    def dev_seed_accounts(request: Request):
        require_dev_quicklogin(request)
        return {"accounts": application.state.dev_quicklogin_seeder.accounts()}

    @application.post("/api/auth/dev/quick-login")
    def dev_quick_login(request: Request, body: QuickLogin | None = None):
        require_dev_quicklogin(request)
        if not origin_is_allowed(request, auth_settings):
            raise HTTPException(403, "Request origin is not allowed")
        seeder = application.state.dev_quicklogin_seeder
        try:
            user, workspace = (seeder.seed(engine, body.account)
                               if body and body.account else seeder.seed(engine))
        except KeyError:
            raise HTTPException(404, "Unknown seed account") from None
        response = JSONResponse({
            "user": {
                "email": user.email,
                "display_name": user.display_name,
            },
            "workspace": {"id": workspace.id, "name": workspace.name},
        })
        start_session(response, user.id, workspace.id)
        return response

    def start_session(response, user_id, workspace_id):
        """Create an application session and set its HttpOnly session and CSRF cookies."""
        session_token, csrf_token = create_session(
            engine, user_id, workspace_id, auth_settings.session_ttl_seconds)
        response.set_cookie(
            SESSION_COOKIE,
            session_token,
            max_age=auth_settings.session_ttl_seconds,
            httponly=True,
            secure=auth_settings.cookie_secure,
            samesite="lax",
            path="/",
        )
        response.set_cookie(
            CSRF_COOKIE,
            csrf_token,
            max_age=auth_settings.session_ttl_seconds,
            httponly=False,
            secure=auth_settings.cookie_secure,
            samesite="lax",
            path="/",
        )

    def clear_transaction_cookie(response):
        response.delete_cookie(TRANSACTION_COOKIE, path="/api/auth", secure=auth_settings.cookie_secure,
                               httponly=True, samesite="lax")

    @application.get("/api/auth/config")
    def auth_config():
        """Public: which sign-in methods this server offers (no secrets)."""
        client = application.state.oidc
        return {"oidc_enabled": client is not None,
                "provider_name": client.settings.provider_name if client else None}

    @application.get("/api/auth/oidc/login")
    def oidc_login(request: Request, return_to: str | None = None):
        client = application.state.oidc
        if client is None:
            raise HTTPException(404, "Not found")
        if request.headers.get("origin") and not origin_is_allowed(request, auth_settings):
            raise HTTPException(403, "Request origin is not allowed")
        try:
            transaction, url = start_login(
                engine, client, request.client.host if request.client else "", return_to)
        except TooManyLoginStarts:
            raise HTTPException(429, "Too many sign-in attempts. Try again in a few minutes.") from None
        except OIDCError as error:
            logging.getLogger(__name__).warning("OIDC sign-in could not start: %s", error)
            return RedirectResponse("/?signin=unavailable", status_code=303)
        response = RedirectResponse(url, status_code=303)
        response.set_cookie(TRANSACTION_COOKIE, transaction, max_age=600, httponly=True,
                            secure=auth_settings.cookie_secure, samesite="lax", path="/api/auth")
        return response

    @application.get(CALLBACK_PATH)
    def oidc_callback(request: Request, state: str | None = None, code: str | None = None,
                      error: str | None = None):
        client = application.state.oidc
        if client is None:
            raise HTTPException(404, "Not found")
        cookie = request.cookies.get(TRANSACTION_COOKIE)
        try:
            if error:
                # Use up the transaction so this state can never be replayed.
                try:
                    finish_login(engine, client, cookie, state, None)
                except OIDCError:
                    pass
                raise OIDCError("The provider returned an error")
            user_id, workspace_id, return_to = finish_login(engine, client, cookie, state, code)
        except OIDCError as failure:
            logging.getLogger(__name__).warning("OIDC sign-in failed: %s", failure)
            outcome = "cancelled" if error == "access_denied" else "failed"
            response = RedirectResponse(f"/?signin={outcome}", status_code=303)
            clear_transaction_cookie(response)
            return response
        response = RedirectResponse(return_to, status_code=303)
        clear_transaction_cookie(response)
        start_session(response, user_id, workspace_id)
        return response

    @application.get("/api/auth/me")
    def get_current_account(request: Request, context: AuthContext = Depends(current_auth)):
        csrf_token = request.cookies.get(CSRF_COOKIE)
        if not csrf_matches(context, csrf_token, csrf_token):
            csrf_token = rotate_csrf_token(engine, context.session_id)
            response = JSONResponse({
                "user": {
                    "email": context.email,
                    "display_name": context.display_name,
                },
                "workspace": {
                    "id": context.workspace_id,
                    "name": context.workspace_name,
                },
                "csrf_token": csrf_token,
            })
            response.set_cookie(
                CSRF_COOKIE,
                csrf_token,
                max_age=auth_settings.session_ttl_seconds,
                httponly=False,
                secure=auth_settings.cookie_secure,
                samesite="lax",
                path="/",
            )
            return response
        return {
            "user": {
                "email": context.email,
                "display_name": context.display_name,
            },
            "workspace": {
                "id": context.workspace_id,
                "name": context.workspace_name,
            },
            "csrf_token": csrf_token,
        }

    @application.post("/api/auth/logout")
    def logout(context: AuthContext = Depends(require_csrf)):
        revoke_session(engine, context.session_id)
        response = JSONResponse({"status": "signed_out"})
        response.delete_cookie(
            SESSION_COOKIE, path="/", secure=auth_settings.cookie_secure,
            httponly=True, samesite="lax",
        )
        response.delete_cookie(
            CSRF_COOKIE, path="/", secure=auth_settings.cookie_secure,
            httponly=False, samesite="lax",
        )
        return response

    @application.get("/api/options")
    async def get_options(_context: AuthContext = Depends(current_auth)):
        return await options.options()

    @application.get("/api/status")
    def get_status(_context: AuthContext = Depends(current_auth)):
        return options.status()

    @application.post("/api/music/youtube/import", status_code=201)
    async def import_youtube_music(request: Request, _context: AuthContext = Depends(require_csrf)):
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > MAX_REQUEST_BYTES:
                raise HTTPException(413, "Choose an MP3 smaller than 20 MB")
            content.extend(chunk)
        try:
            body = ImportTrack.model_validate_json(content)
        except ValidationError as error:
            raise RequestValidationError([{"loc":("body",*item["loc"]),"msg":item["msg"],"type":item["type"]} for item in error.errors()]) from None
        try:
            return import_track(root, body)
        except ValueError as error:
            raise RequestValidationError([{"loc":("body","file"),"msg":redact(error),"type":"value_error"}]) from None

    @application.post("/api/scripts/split")
    def split_creator_script(body: SplitScript, _context: AuthContext = Depends(require_csrf)):
        settings = options.settings()
        try:
            result = split_script(body.text, settings, language=body.language, use_ai=not fake)
            result["hints"] = evaluate_script(
                result, body.duration or settings.target_duration, body.language or settings.language, settings
            )
            return result
        except ValueError as error:
            raise RequestValidationError([{"loc":("body","text"),"msg":str(error),"type":"value_error"}]) from None

    @application.post("/api/scripts/draft")
    def draft_creator_script(body: DraftScript, _context: AuthContext = Depends(require_csrf)):
        """Draft a script for a topic so the creator can review and edit it before rendering."""
        base = options.settings()
        language = body.language or base.language
        if fake:
            script = sample_draft(body.topic, body.duration)
            return {**script, "hints": evaluate_script(script, body.duration, language, base)}
        settings = replace(base, target_duration=body.duration, language=language,
                           effects_mode="off")
        if not settings.deepseek_api_key:
            raise HTTPException(409, "Script drafting needs DEEPSEEK_API_KEY. Write your own script instead.")
        try:
            script = compose_script(body.topic, settings)
        except Exception as error:  # noqa: BLE001 - provider failures become one friendly action error
            logger.warning("Script draft failed: %s", redact(error))
            raise HTTPException(409, "The script could not be drafted. Try again or write your own script.") from None
        result = public_draft(script)
        result["hints"] = evaluate_script(result, body.duration, language, settings)
        return result

    @application.post("/api/scripts/check")
    def check_creator_script(body: ScriptQualityCheck, _context: AuthContext = Depends(require_csrf)):
        settings = options.settings()
        script = {"title": body.title, "scenes": [
            {"narration": scene.narration, "visual_keyword": scene.visual_keyword}
            for scene in body.scenes
        ]}
        return {"hints": evaluate_script(script, body.duration, body.language, settings)}

    @application.post("/api/uploads", status_code=201)
    async def upload_media(request: Request, kind: str = "", filename: str = "",
                           context: AuthContext = Depends(require_csrf)):
        try:
            record = await upload_store.receive(context.workspace_id, kind, filename, request.stream())
        except UploadError as error:
            if error.status == 413:
                raise HTTPException(413, str(error)) from None
            raise RequestValidationError([{"loc":error.loc,"msg":str(error),"type":"value_error"}]) from None
        return public_upload(record)

    @application.delete("/api/uploads/{upload_id}", status_code=204)
    def delete_upload(upload_id: str, context: AuthContext = Depends(require_csrf)):
        try:
            deleted = upload_store.delete(context.workspace_id, upload_id)
        except UploadError as error:
            raise HTTPException(409, str(error)) from None
        if not deleted:
            raise HTTPException(404, "Upload not found")
        return Response(status_code=204)

    @application.post("/api/jobs", status_code=201)
    async def create_job(body: CreateJob, context: AuthContext = Depends(require_csrf)):
        if body.bgm not in {"random", "none"} and body.bgm not in bgm_files(root):
            raise RequestValidationError([{"type":"value_error", "loc":("body","bgm"),
                "msg":"Choose a music file from the available list", "input":body.bgm}])
        try:
            creator_voice, creator_clips = creator_media(upload_store, context.workspace_id, body)
        except UploadError as error:
            raise RequestValidationError([{"type":"value_error","loc":error.loc,"msg":str(error)}]) from None
        settings = options.settings()
        stock_mode = body.stock_search_mode or settings.stock_search_mode
        effects_mode = body.effects_mode or settings.effects_mode
        if stock_mode == "intelligent" and not fake:
            from pipeline.stock_embeddings import embedding_ready
            if not settings.deepseek_api_key or not embedding_ready(root):
                raise RequestValidationError([{"type":"value_error","loc":("body","stock_search_mode"),
                    "msg":"Intelligent search needs DEEPSEEK_API_KEY and the prepared local embedding model; see setup"}])
        provider = body.tts_provider or settings.tts_provider
        language = body.language or settings.language
        voiceover_enabled = (
            settings.voiceover_enabled
            if body.voiceover_enabled is None
            else body.voiceover_enabled
        )
        if creator_voice is not None:
            # The creator's recording is the narration; no text-to-speech voice is needed.
            voiceover_enabled = True
        subtitles_enabled = body.subtitles_enabled and voiceover_enabled
        if provider == "edge":
            configured = settings.tts_voice
            voice = body.voice or (
                configured if configured.split("-", 1)[0].casefold() == language
                else LANGUAGES[language].edge_default
            )
            model_id = None
        else:
            voice = body.voice or settings.elevenlabs_voice_id
            model_id = (settings.elevenlabs_model_id_bn or settings.elevenlabs_model_id
                        if language == "bn" else settings.elevenlabs_model_id)
        if voiceover_enabled and not fake and creator_voice is None:
            catalog = await options.voice_catalog(settings)
            voice_record = next((item for item in catalog[provider]
                                 if item["voice_id"] == voice), None)
            if voice_record is None:
                raise RequestValidationError([{"type":"value_error","loc":("body","voice"),
                    "msg":"Choose a voice available for the selected TTS provider"}])
            supported_languages = voice_record.get("languages")
            if (supported_languages is not None and "multilingual" not in supported_languages
                    and language not in supported_languages):
                raise RequestValidationError([{"type":"value_error","loc":("body","voice"),
                    "msg":f"The selected voice does not support {language}"}])
            if provider == "elevenlabs":
                model_record = next((item for item in catalog["elevenlabs_models"]
                                     if item["model_id"] == model_id), None)
                if model_record and (
                    model_record.get("can_do_text_to_speech") is False
                    or (model_record.get("languages") is not None
                        and language not in model_record["languages"])
                ):
                    raise RequestValidationError([{"type":"value_error","loc":("body","tts_provider"),
                        "msg":f"ElevenLabs model {model_id} does not support {language}"}])
        selected_bgm = body.bgm
        available_music = bgm_files(root)
        if selected_bgm == "random" and available_music:
            selected_bgm = random.choice(available_music)
        elif selected_bgm == "random":
            selected_bgm = "none"
        music_info = track_info(root, selected_bgm) or {}
        caption_options = {
            key: value
            for key in (
                "subtitle_style", "subtitle_position", "subtitle_size", "subtitle_color",
                "subtitle_highlight_color", "subtitle_words", "burn_subtitles",
            )
            if (value := getattr(body, key)) is not None
        }
        topic = body.topic or body.script.title
        try:
            job = store.create(topic, {"duration":body.duration, "format":body.format,
                **media_options(body, creator_voice, creator_clips),
                "effects_mode":effects_mode, "frame_fit":body.frame_fit or settings.frame_fit,
                "stock_search_mode":stock_mode,"stock_search_model":settings.stock_search_model,
                "stock_max_queries":settings.stock_max_queries,"stock_max_candidates":settings.stock_max_candidates,
                "stock_min_short_side":settings.stock_min_short_side,
                "visual_generation_mode":body.visual_generation_mode or "off",
                "resolution":body.resolution, "frame_rate":body.frame_rate,
                "voiceover_enabled":voiceover_enabled, "subtitles_enabled":subtitles_enabled,
                **caption_options,
                "voice":voice,
                "tts_provider":provider, "elevenlabs_model_id":model_id or settings.elevenlabs_model_id,
                "language":language, "bgm":selected_bgm, "bgm_attribution":music_info.get("attribution", ""), "bgm_title":music_info.get("title", ""), "demo_mode":fake},
                workspace_id=context.workspace_id,
                prepare=(lambda workspace: prepare_workspace(upload_store, context.workspace_id, body,
                                                              creator_voice, creator_clips, workspace))
                        if body.script is not None else None)
        except UploadError as error:
            raise RequestValidationError([{"type":"value_error","loc":error.loc,"msg":str(error)}]) from None
        for record in ([creator_voice] if creator_voice else []) + [pair[1] for pair in creator_clips]:
            upload_store.mark_used(context.workspace_id, record["id"], job.id)
        runner.enqueue(job)
        return public(job)

    @application.get("/api/jobs")
    def list_jobs(context: AuthContext = Depends(current_auth)):
        return [public(job) for job in store.list_for_workspace(context.workspace_id)]

    @application.get("/api/jobs/{job_id}")
    def get_job(job_id: str, context: AuthContext = Depends(current_auth)):
        return public(job_or_404(job_id, context.workspace_id), with_log=True)

    @application.get("/api/jobs/{job_id}/regeneration")
    def get_regeneration_draft(job_id: str, context: AuthContext = Depends(current_auth)):
        job = job_or_404(job_id, context.workspace_id)
        if job.status in {"queued", "running"}:
            raise HTTPException(409, "Wait for this video job to finish or stop before editing it")
        try:
            workspace = store.workspace(job_id)
        except (KeyError, OSError):
            raise HTTPException(404, "Job not found") from None

        script = None
        try:
            stored_script = read_json(workspace.script)
            if isinstance(stored_script, dict):
                clean_script = {
                    "title": stored_script.get("title"),
                    "scenes": [
                        {"narration": scene.get("narration"), "visual_keyword": scene.get("visual_keyword")}
                        for scene in stored_script.get("scenes", [])
                        if isinstance(scene, dict)
                    ],
                }
                script = CreatorScript.model_validate(clean_script).model_dump()
        except (OSError, ValueError, TypeError, AttributeError):
            if job.options.get("custom_script"):
                raise HTTPException(409, "This project's saved script is unavailable; create a new video instead") from None
            script = None
        if job.options.get("custom_script") and script is None:
            raise HTTPException(409, "This project's saved script is unavailable; create a new video instead")

        try:
            manifest = load_manifest(workspace)
        except (OSError, ValueError, TypeError, AttributeError):
            if job.options.get("voice_recording") or job.options.get("user_clip_count"):
                raise HTTPException(409, "This project's saved creator media is unavailable") from None
            manifest = None
        creator_media_summary = {
            "voice_recording": bool((manifest or {}).get("voice")) or bool(job.options.get("voice_recording")),
            "scene_clips": sorted(clip["scene"] for clip in (manifest or {}).get("clips", [])
                                  if isinstance(clip, dict) and isinstance(clip.get("scene"), int)),
            "scene_clip_count": len((manifest or {}).get("clips", [])) or int(job.options.get("user_clip_count", 0) or 0),
        }

        editable_options = (
            "duration", "format", "resolution", "frame_rate", "language", "voice",
            "voiceover_enabled", "subtitles_enabled", "subtitle_style", "subtitle_position",
            "subtitle_size", "subtitle_color", "subtitle_highlight_color", "subtitle_words",
            "burn_subtitles", "bgm", "tts_provider", "stock_search_mode",
            "visual_generation_mode", "effects_mode", "frame_fit",
        )
        options_draft = {key: job.options[key] for key in editable_options if key in job.options}
        return {
            "source_job_id": job.id,
            "topic": job.topic,
            "options": scrub(options_draft),
            "script": scrub(script),
            "script_mode": "creator" if job.options.get("custom_script") else "review" if script else "none",
            "custom_media": creator_media_summary,
        }

    @application.delete("/api/jobs/{job_id}", status_code=204)
    def delete_job(job_id: str, context: AuthContext = Depends(require_csrf)):
        try:
            store.delete_for_workspace(job_id, context.workspace_id)
        except KeyError:
            raise HTTPException(404, "Job not found") from None
        except ValueError as error:
            raise HTTPException(409, redact(error)) from None
        return Response(status_code=204)

    @application.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, context: AuthContext = Depends(require_csrf)):
        job_or_404(job_id, context.workspace_id)
        try:
            return public(runner.cancel(job_id), with_log=True)
        except ValueError as error:
            raise HTTPException(409, redact(error)) from None

    @application.post("/api/jobs/{job_id}/resume")
    def resume_job(job_id: str, context: AuthContext = Depends(require_csrf)):
        job = job_or_404(job_id, context.workspace_id)
        if bool(job.options.get("demo_mode", False)) != fake:
            raise HTTPException(409, "Restart the studio in the job's original demo or real mode before resuming it")
        try:
            return public(runner.resume(job_id), with_log=True)
        except ValueError as error:
            raise HTTPException(409, redact(error)) from None

    @application.get("/api/jobs/{job_id}/sources")
    def get_sources(job_id: str, context: AuthContext = Depends(current_auth)):
        job_or_404(job_id, context.workspace_id)
        records = store.sources_for_workspace(job_id, context.workspace_id)
        if records:
            return records
        try:
            path = store.workspace(job_id).sources
        except KeyError:
            return []
        if not path.is_file():
            return []
        from pipeline.stock_search import public_ranking
        from pipeline.effects import public_cutaway
        fields = {"scene_index","provider","video_id","page_url","author","keyword","file","license_url","kind","model","generation_mode"}
        saved = read_json(path)
        result = []
        for item in saved if isinstance(saved,list) else []:
            if not isinstance(item,dict):
                continue
            source = {key:value for key,value in item.items() if key in fields}
            source.update(public_licence(item))
            # Records written before visual fallbacks have no kind; they are videos.
            source.setdefault("kind", "video")
            ranking = public_ranking(item.get("ranking"))
            if ranking is not None:
                source["ranking"] = ranking
            cutaway = public_cutaway(item.get("cutaway"))
            if cutaway is not None:
                source["cutaway"] = cutaway
            fill = public_cutaway(item.get("fill"))
            if fill is not None:
                source["fill"] = fill
            result.append(source)
        return result

    @application.get("/api/jobs/{job_id}/qa")
    def quality_report(job_id: str, context: AuthContext = Depends(current_auth)):
        job = job_or_404(job_id, context.workspace_id)
        from pipeline.qa import public_report
        missing = HTTPException(404, "Quality report not available")
        if job.status != "succeeded":
            raise missing
        try:
            path = store.workspace(job.id).path("qa.json")
            report = public_report(read_json(path)) if path.is_file() else None
        except (KeyError, OSError, ValueError):
            report = None
        if report is None:
            raise missing
        return report

    @application.get("/api/jobs/{job_id}/video")
    def video(job_id: str, download: bool = False, context: AuthContext = Depends(current_auth)):
        job = job_or_404(job_id, context.workspace_id)
        try:
            store.workspace(job.id)
        except KeyError:
            raise HTTPException(404, "Video not available") from None
        filename = job.output_file
        if job.status != "succeeded" or not filename or Path(filename).name != filename:
            raise HTTPException(404, "Video not available")
        if not store.output_is_unique(job.id, filename):
            raise HTTPException(404, "Video not available")
        base = (root / "output").resolve()
        path = (base / filename).resolve()
        if path.parent != base or not path.is_file():
            raise HTTPException(404, "Video not available")
        return FileResponse(path, media_type="video/mp4", filename=path.name,
            content_disposition_type="attachment" if download else "inline")

    @application.get("/api/jobs/{job_id}/credits")
    def credits(job_id: str, context: AuthContext = Depends(current_auth)):
        """Paste-ready media credits for a finished video, under the same rules as /video."""
        job = job_or_404(job_id, context.workspace_id)
        filename = job.output_file
        if job.status != "succeeded" or not filename or Path(filename).name != filename:
            raise HTTPException(404, "Credits not available")
        if not store.output_is_unique(job.id, filename):
            raise HTTPException(404, "Credits not available")
        base = (root / "output").resolve()
        path = (base / filename).with_suffix(".credits.txt").resolve()
        if path.parent != base or not path.is_file():
            raise HTTPException(404, "Credits not available")
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            raise HTTPException(404, "Credits not available") from None
        return Response(text, media_type="text/plain; charset=utf-8")

    @application.get("/api/jobs/{job_id}/subtitles")
    def subtitles(job_id: str, context: AuthContext = Depends(current_auth)):
        job = job_or_404(job_id, context.workspace_id)
        filename = job.output_file
        if (
            job.status != "succeeded"
            or not job.options.get("subtitles_enabled", False)
            or not filename
            or Path(filename).name != filename
        ):
            raise HTTPException(404, "Subtitles not available")
        if not store.output_is_unique(job.id, filename):
            raise HTTPException(404, "Subtitles not available")
        base = (root / "output").resolve()
        path = (base / Path(filename).with_suffix(".srt").name).resolve()
        if path.parent != base or not path.is_file():
            raise HTTPException(404, "Subtitles not available")
        return FileResponse(
            path,
            media_type="text/plain; charset=utf-8",
            filename=path.name,
            content_disposition_type="attachment",
        )

    return application


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=WEB_HOST, port=WEB_PORT)
