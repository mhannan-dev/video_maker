"""FastAPI application factory; the CLI remains the video execution boundary."""
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import json
import sys
import random
from threading import Event, Thread

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import FileResponse, JSONResponse, Response
from .jobs import JobStore, public_licence, scrub
from .runner import JobRunner
from .options import OptionService, bgm_files
from dataclasses import replace
from .schemas import CreateJob, DraftScript, QuickLogin, SplitScript
from pipeline.script_gen import compose_script, scene_count_range, split_script
from .audio_library import ImportTrack, import_track, track_info, MAX_REQUEST_BYTES
from .uploads import (UploadError, UploadStore, creator_media, media_options, prepare_workspace,
                      public as public_upload)
from pydantic import ValidationError
from .db import make_engine, upgrade_to_head, wait_for_database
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
from .seeders import DevQuickLoginSeeder
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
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


def create_app(project_root=None, runner_cmd=None, engine=None, retention_interval_seconds=86400):
    root = Path(project_root or PROJECT_ROOT).resolve()
    auth_settings = AuthSettings.load(root)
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
        session_token, csrf_token = create_session(
            engine,
            user.id,
            workspace.id,
            auth_settings.session_ttl_seconds,
        )
        response = JSONResponse({
            "user": {
                "email": user.email,
                "display_name": user.display_name,
            },
            "workspace": {"id": workspace.id, "name": workspace.name},
        })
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
            return split_script(body.text, settings, language=body.language, use_ai=not fake)
        except ValueError as error:
            raise RequestValidationError([{"loc":("body","text"),"msg":str(error),"type":"value_error"}]) from None

    @application.post("/api/scripts/draft")
    def draft_creator_script(body: DraftScript, _context: AuthContext = Depends(require_csrf)):
        """Draft a script for a topic so the creator can review and edit it before rendering."""
        if fake:
            return sample_draft(body.topic, body.duration)
        base = options.settings()
        settings = replace(base, target_duration=body.duration, language=body.language or base.language,
                           effects_mode="off")
        if not settings.deepseek_api_key:
            raise HTTPException(409, "Script drafting needs DEEPSEEK_API_KEY. Write your own script instead.")
        try:
            script = compose_script(body.topic, settings)
        except Exception as error:  # noqa: BLE001 - provider failures become one friendly action error
            logger.warning("Script draft failed: %s", redact(error))
            raise HTTPException(409, "The script could not be drafted. Try again or write your own script.") from None
        return public_draft(script)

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
