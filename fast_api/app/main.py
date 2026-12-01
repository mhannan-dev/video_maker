"""FastAPI application factory; the CLI remains the video execution boundary."""
from contextlib import asynccontextmanager
import os
from pathlib import Path
import json
import sys

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import FileResponse, JSONResponse
from .jobs import JobStore, scrub
from .runner import JobRunner
from .options import OptionService, bgm_files
from .schemas import CreateJob
from .db import make_engine, upgrade_to_head, wait_for_database
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from pipeline.config import redact
from pipeline.paths import CODE_ROOT, PROJECT_ROOT
from pipeline.workspace import read_json


class PublicJSONResponse(JSONResponse):
    def render(self, content):
        return super().render(scrub(content))

WEB_HOST = os.environ.get("WEB_HOST", "127.0.0.1")
WEB_PORT = int(os.environ.get("WEB_PORT", "8000"))


def create_app(project_root=None, runner_cmd=None, engine=None):
    root = Path(project_root or PROJECT_ROOT).resolve()
    owns_engine = engine is None
    if engine is None:
        engine = make_engine(project_root=root)
    fake = os.environ.get("VIDEO_UI_FAKE_PIPELINE") == "1"
    if runner_cmd is None and fake:
        runner_cmd = [sys.executable, str(CODE_ROOT / "tests/fixtures/fake_pipeline.py")]

    @asynccontextmanager
    async def lifespan(application):
        try:
            wait_for_database(engine, timeout=30)
            upgrade_to_head(engine)
            store.import_files()
            store.recover()
            runner.start()
            yield
        finally:
            application.state.runner.close()
            if owns_engine:
                engine.dispose()

    application = FastAPI(title="Frame — Video Studio", lifespan=lifespan, default_response_class=PublicJSONResponse)
    application.state.project_root = root
    application.state.runner_cmd = runner_cmd
    application.state.engine = engine
    application.state.store = JobStore(root, engine)
    application.state.runner = JobRunner(application.state.store, runner_cmd)
    application.state.options = OptionService(root, fake)
    store, runner, options = application.state.store, application.state.runner, application.state.options

    @application.exception_handler(RequestValidationError)
    async def safe_validation(request, error):
        response = await request_validation_exception_handler(request, error)
        return PublicJSONResponse(json.loads(response.body), status_code=422)

    def job_or_404(job_id):
        try:
            return store.get(job_id)
        except (KeyError, ValueError, OSError):
            raise HTTPException(404, "Job not found") from None

    def public(job, with_log=False):
        result = job.public()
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

    @application.get("/api/options")
    async def get_options():
        return await options.options()

    @application.get("/api/status")
    def get_status():
        return options.status()

    @application.post("/api/jobs", status_code=201)
    def create_job(body: CreateJob):
        if body.bgm not in {"random", "none"} and body.bgm not in bgm_files(root):
            raise RequestValidationError([{"type":"value_error", "loc":("body","bgm"),
                "msg":"Choose a music file from the available list", "input":body.bgm}])
        settings = options.settings()
        provider = body.tts_provider or settings.tts_provider
        job = store.create(body.topic, {"duration":body.duration, "format":body.format,
            "resolution":body.resolution,
            "voice":body.voice or (settings.elevenlabs_voice_id if provider=="elevenlabs" else settings.tts_voice),
            "tts_provider":provider, "elevenlabs_model_id":settings.elevenlabs_model_id,
            "language":settings.language, "bgm":body.bgm, "demo_mode":fake})
        runner.enqueue(job)
        return public(job)

    @application.get("/api/jobs")
    def list_jobs():
        return [public(job) for job in store.list()]

    @application.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        return public(job_or_404(job_id), with_log=True)

    @application.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        job_or_404(job_id)
        try:
            return public(runner.cancel(job_id), with_log=True)
        except ValueError as error:
            raise HTTPException(409, redact(error)) from None

    @application.post("/api/jobs/{job_id}/resume")
    def resume_job(job_id: str):
        job = job_or_404(job_id)
        if bool(job.options.get("demo_mode", False)) != fake:
            raise HTTPException(409, "Restart the studio in the job's original demo or real mode before resuming it")
        try:
            return public(runner.resume(job_id), with_log=True)
        except ValueError as error:
            raise HTTPException(409, redact(error)) from None

    @application.get("/api/jobs/{job_id}/sources")
    def get_sources(job_id: str):
        job_or_404(job_id)
        records = store.sources(job_id)
        if records:
            return records
        try:
            path = store.workspace(job_id).sources
        except KeyError:
            return []
        return read_json(path) if path.is_file() else []

    @application.get("/api/jobs/{job_id}/video")
    def video(job_id: str, download: bool = False):
        job = job_or_404(job_id)
        try:
            store.workspace(job.id)
        except KeyError:
            raise HTTPException(404, "Video not available") from None
        filename = job.output_file
        if job.status != "succeeded" or not filename or Path(filename).name != filename:
            raise HTTPException(404, "Video not available")
        base = (root / "output").resolve()
        path = (base / filename).resolve()
        if path.parent != base or not path.is_file():
            raise HTTPException(404, "Video not available")
        return FileResponse(path, media_type="video/mp4", filename=path.name,
            content_disposition_type="attachment" if download else "inline")

    return application


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=WEB_HOST, port=WEB_PORT)
