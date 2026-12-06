"""Database-backed job records and safe discovery of CLI workspaces."""
from copy import deepcopy
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import os
from pathlib import Path
import re
import shutil
import threading
import uuid

from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from pipeline.config import Settings, redact
from pipeline.workspace import Workspace, read_json, write_json
from .db import JobRecord, JobSourceRecord, MediaUsageRecord, persist_job_record

STEPS = ("script", "broll", "voiceover", "subtitles", "render")
HISTORY_LIMIT = 2000


LICENCE_FIELDS = ("license_id", "license_version", "license_name", "attribution")
logger = logging.getLogger(__name__)


def public_licence(item):
    """Licence fields of a source record that are safe to return (short plain text only).
    `license_url` is handled with the other URL fields. Legacy records simply have none."""
    result = {}
    for key in LICENCE_FIELDS:
        value = item.get(key) if isinstance(item, dict) else None
        if isinstance(value, str) and value.strip() and len(value) <= 200:
            result[key] = value.strip()
    return result


def usage_items(records):
    """Main, fill and cutaway clips with a valid signature, as media_usage rows (no ids yet)."""
    from pipeline.dedupe import valid_signature
    items = []
    for record in records if isinstance(records, list) else []:
        if not isinstance(record, dict):
            continue
        for role, item in (("main", record), ("fill", record.get("fill")), ("cutaway", record.get("cutaway"))):
            if not isinstance(item, dict) or not valid_signature(item.get("signature")):
                continue
            provider, video_id = str(item.get("provider") or ""), str(item.get("video_id") or "")
            if not provider or not video_id:
                continue
            items.append({"provider": provider[:32], "video_id": video_id[:255], "role": role,
                          "signature": item["signature"]})
    return items
JOB_ID = re.compile(r"^\d{8}-\d{6}_[a-z0-9-]+(_\d+)?$")
_UNSET = object()


def now():
    return datetime.now(timezone.utc).isoformat()


def scrub(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {str(key): scrub(item) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub(item) for item in value]
    return value


def _parse_timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _timestamp_string(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


@dataclass
class Job:
    id: str
    topic: str
    options: dict
    status: str = "queued"
    steps: dict = field(default_factory=lambda: dict.fromkeys(STEPS, "pending"))
    attempts: list = field(default_factory=list)
    error: str | None = None
    failed_step: str | None = None
    output_file: str | None = None
    created_at: str = field(default_factory=now)
    updated_at: str = field(default_factory=now)
    title: str | None = None
    source: str = "ui"
    resumable: bool = True
    queue_generation: int = 1

    def public(self):
        return scrub(asdict(self))


class JobStore:
    def __init__(self, project_root, engine: Engine):
        self.root = Path(project_root).resolve()
        self.base = (self.root / "assets/temp").resolve()
        self.base.mkdir(parents=True, exist_ok=True)
        self.engine = engine
        self.lock = threading.RLock()
        Settings.load(self.root / ".env")  # Register pipeline keys before persisted text is read.

    def _workspace_directory(self, job_id):
        if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
            raise KeyError("Unknown job")
        directory = (self.base / job_id).resolve()
        if directory.parent != self.base:
            raise KeyError("Unknown job")
        return directory

    def workspace(self, job_id):
        directory = self._workspace_directory(job_id)
        if not directory.is_dir():
            raise KeyError("Unknown job")
        return Workspace(directory)

    def _values(self, job, workspace_id=_UNSET):
        clean = Job(**job.public())
        values = clean.public()
        if workspace_id is not _UNSET:
            values["workspace_id"] = workspace_id
        values["created_at"] = _parse_timestamp(clean.created_at)
        values["updated_at"] = _parse_timestamp(clean.updated_at)
        return clean, values

    @staticmethod
    def _from_record(record):
        return Job(
            id=record.id,
            topic=record.topic,
            title=record.title,
            options=deepcopy(record.options),
            status=record.status,
            steps=deepcopy(record.steps),
            attempts=deepcopy(record.attempts),
            error=record.error,
            failed_step=record.failed_step,
            output_file=record.output_file,
            created_at=_timestamp_string(record.created_at),
            updated_at=_timestamp_string(record.updated_at),
            source=record.source,
            resumable=record.resumable,
            queue_generation=record.queue_generation,
        )

    def save(self, job, workspace_id=_UNSET):
        with self.lock:
            directory = self._workspace_directory(job.id)
            if directory.is_dir() and not (directory / "managed.json").exists():
                write_json(directory / "managed.json", {"managed": True})
            clean, values = self._values(job, workspace_id)
            persist_job_record(self.engine, values)
            return deepcopy(clean)

    def create(self, topic, options, workspace_id=None, prepare=None):
        """Create a job. `prepare(workspace)` fills the workspace first; if it fails, nothing is kept."""
        with self.lock:
            workspace = Workspace.create(self.base, redact(topic))
            if prepare is not None:
                try:
                    prepare(workspace)
                except BaseException:
                    shutil.rmtree(workspace.root, ignore_errors=True)
                    raise
            job = Job(id=workspace.root.name, topic=redact(topic), options=scrub(options))
            return self.save(job, workspace_id=workspace_id)

    def _discover(self, workspace):
        try:
            script = read_json(workspace.script)
        except (OSError, ValueError):
            script = {}
        if not isinstance(script, dict):
            script = {}
        title = script.get("title") if isinstance(script.get("title"), str) else None
        settings = Settings.load(self.root / ".env")
        output = workspace.output_path(self.root / "output")
        created = datetime.fromtimestamp(workspace.root.stat().st_ctime, timezone.utc).isoformat()
        return Job(
            id=workspace.root.name,
            topic=title or workspace.root.name.split("_", 1)[-1],
            title=title,
            options={
                "duration":settings.target_duration,
                "format":settings.video_format,
                "frame_rate":settings.frame_rate,
                "voice":settings.elevenlabs_voice_id if settings.tts_provider == "elevenlabs" else settings.tts_voice,
                "language":settings.language,
                "tts_provider":settings.tts_provider,
                "elevenlabs_model_id":settings.elevenlabs_model_id,
                "bgm":"none" if settings.bgm_disabled else "random",
            },
            status="succeeded" if output.is_file() else "interrupted",
            steps={step:"done" if workspace.done(step, self.root / "output") else "pending" for step in STEPS},
            output_file=output.name if output.is_file() else None,
            source="cli",
            resumable=bool(title and workspace.done("script")),
            created_at=created,
            updated_at=created,
        )

    def _manifest_job(self, workspace):
        try:
            data = scrub(read_json(workspace.path("job.json")))
            if not isinstance(data, dict) or data.get("id") != workspace.root.name:
                return None
            job = Job(**data)
            if not isinstance(job.options, dict) or not isinstance(job.steps, dict) or not isinstance(job.attempts, list):
                return None
            return job
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def _insert_imported(self, job):
        clean, values = self._values(job)
        inserted = persist_job_record(self.engine, values, insert_only=True)
        if inserted and clean.steps.get("broll") in {"done", "skipped"}:
            self._refresh_sources(clean.id)
        return inserted

    def import_files(self):
        imported = 0
        with self.lock:
            for directory in self.base.iterdir():
                if not directory.is_dir():
                    continue
                try:
                    workspace = self.workspace(directory.name)
                except KeyError:
                    continue
                if not workspace.path("job.json").is_file():
                    continue
                job = self._manifest_job(workspace)
                if job is not None and self._insert_imported(job):
                    imported += 1
        return imported

    def _refresh_sources(self, job_id):
        try:
            workspace = self.workspace(job_id)
            records = read_json(workspace.sources)
        except (KeyError, OSError, ValueError):
            return
        if isinstance(records, list):
            self.replace_sources(job_id, records)

    def workspace_id_of(self, job_id):
        with Session(self.engine) as session:
            return session.scalar(select(JobRecord.workspace_id).where(JobRecord.id == job_id))

    def media_history(self, job_id, days):
        """Newest clip uses of the job's tenant workspace within `days`, excluding this job.

        Returns the version-1 history file body, or None when there is nothing to send."""
        if not isinstance(days, int) or days <= 0:
            return None
        workspace_id = self.workspace_id_of(job_id)
        if not workspace_id:
            return None
        since = datetime.now(timezone.utc) - timedelta(days=days)
        with Session(self.engine) as session:
            rows = session.scalars(
                select(MediaUsageRecord)
                .where(MediaUsageRecord.workspace_id == workspace_id,
                       MediaUsageRecord.job_id != job_id,
                       MediaUsageRecord.used_at >= since)
                .order_by(MediaUsageRecord.used_at.desc(), MediaUsageRecord.id.desc())
                .limit(HISTORY_LIMIT)
            ).all()
        if not rows:
            return None
        return {"v": 1, "items": [{"provider": row.provider, "video_id": row.video_id,
                                   "signature": row.signature,
                                   "used_at": _timestamp_string(row.used_at)} for row in rows]}

    def replace_sources(self, job_id, records, record_usage=False):
        """Store a job's source records; with `record_usage`, also its media_usage rows
        (one transaction, so usage only exists for jobs whose sources were stored)."""
        self._workspace_directory(job_id)
        rows = []
        for record in records:
            if not isinstance(record, dict):
                continue
            rows.append({
                "job_id":job_id,
                "scene":record.get("scene_index", record.get("scene")),
                "provider":record.get("provider", ""),
                "video_id":str(record.get("video_id", "")),
                "page_url":record.get("page_url", ""),
                "author":record.get("author", ""),
                "keyword":record.get("keyword", ""),
                "file":record.get("file"),
                "license_url":record.get("license_url"),
                "kind":record.get("kind", "video"),
                "model":record.get("model"),
                "generation_mode":record.get("generation_mode"),
                "license_id":(str(record["license_id"])[:64] if record.get("license_id") else None),
                "license_version":(str(record["license_version"])[:32] if record.get("license_version") else None),
            })
        if any(not isinstance(row["scene"], int) for row in rows):
            raise ValueError("Source records must include an integer scene index")
        workspace_id = self.workspace_id_of(job_id) if record_usage else None
        usage = []
        if workspace_id:
            used_at = datetime.now(timezone.utc)
            usage = [{**item, "job_id": job_id, "workspace_id": workspace_id, "used_at": used_at}
                     for item in usage_items(records)]
        with self.lock, self.engine.begin() as connection:
            connection.execute(delete(JobSourceRecord).where(JobSourceRecord.job_id == job_id))
            if rows:
                connection.execute(JobSourceRecord.__table__.insert(), rows)
            if record_usage:
                connection.execute(delete(MediaUsageRecord).where(MediaUsageRecord.job_id == job_id))
                if usage:
                    connection.execute(MediaUsageRecord.__table__.insert(), usage)

    def sources(self, job_id):
        self._workspace_directory(job_id)
        with Session(self.engine) as session:
            records = session.scalars(
                select(JobSourceRecord).where(JobSourceRecord.job_id == job_id)
                .order_by(JobSourceRecord.scene)
            ).all()
        result = [{
            "scene_index":record.scene,
            "provider":record.provider,
            "video_id":record.video_id,
            "page_url":record.page_url,
            "author":record.author,
            "keyword":record.keyword,
            **({"file":record.file} if record.file is not None else {}),
            **({"license_url":record.license_url} if record.license_url is not None else {}),
            "kind":record.kind,
            **({"model":record.model} if record.model is not None else {}),
            **({"generation_mode":record.generation_mode} if record.generation_mode is not None else {}),
            **public_licence({"license_id": record.license_id, "license_version": record.license_version}),
        } for record in records]
        try:
            manifest = read_json(self.workspace(job_id).sources)
            details = {(item["scene_index"],item["provider"],str(item["video_id"])):item
                       for item in manifest if isinstance(item,dict)}
            from pipeline.stock_search import public_ranking
            from pipeline.effects import public_cutaway
            for item in result:
                saved = details.get((item["scene_index"],item["provider"],str(item["video_id"])),{})
                # Name and attribution come from the saved record; the columns win for id/version.
                item.update({**public_licence(saved), **public_licence(item)})
                ranking = public_ranking(saved.get("ranking"))
                if ranking is not None:
                    item["ranking"] = ranking
                cutaway = public_cutaway(saved.get("cutaway"))
                if cutaway is not None:
                    item["cutaway"] = cutaway
                # Fill clips share the cutaway credit whitelist (same fields and URL checks).
                fill = public_cutaway(saved.get("fill"))
                if fill is not None:
                    item["fill"] = fill
        except (KeyError,OSError,ValueError,TypeError):
            pass
        return result

    def get(self, job_id):
        with self.lock:
            directory = self._workspace_directory(job_id)
            with Session(self.engine) as session:
                record = session.get(JobRecord, job_id)
            if record is not None:
                job = self._from_record(record)
                if job.source == "cli" and directory.is_dir():
                    discovered = self._discover(Workspace(directory))
                    discovered.queue_generation = job.queue_generation
                    job = self.save(discovered)
                    if job.steps.get("broll") in {"done", "skipped"}:
                        self._refresh_sources(job.id)
                return deepcopy(job)

            if not directory.is_dir():
                raise KeyError("Unknown job")
            workspace = Workspace(directory)
            if workspace.path("job.json").is_file():
                manifest = self._manifest_job(workspace)
                if manifest is None:
                    raise KeyError("Unknown job")
                self._insert_imported(manifest)
                with Session(self.engine) as session:
                    record = session.get(JobRecord, job_id)
                if record is not None:
                    return self._from_record(record)
            discovered = self._discover(workspace)
            saved = self.save(discovered)
            if saved.steps.get("broll") in {"done", "skipped"}:
                self._refresh_sources(saved.id)
            return saved

    def list(self):
        with self.lock:
            for directory in self.base.iterdir():
                if not directory.is_dir():
                    continue
                try:
                    self.get(directory.name)
                except (KeyError, ValueError, OSError):
                    continue
            with Session(self.engine) as session:
                records = session.scalars(
                    select(JobRecord).order_by(JobRecord.created_at.desc(), JobRecord.id.desc())
                ).all()
            return [self._from_record(record) for record in records]

    def list_for_workspace(self, workspace_id):
        with Session(self.engine) as session:
            records = session.scalars(
                select(JobRecord)
                .where(JobRecord.workspace_id == workspace_id)
                .order_by(JobRecord.created_at.desc(), JobRecord.id.desc())
            ).all()
        return [self._from_record(record) for record in records]

    def output_is_unique(self, job_id, filename):
        with Session(self.engine) as session:
            return session.scalar(select(JobRecord.id).where(
                JobRecord.output_file == filename, JobRecord.id != job_id
            ).limit(1)) is None

    @contextmanager
    def retention_candidates(self):
        # Hold the same lock used by worker/cancel/resume through deletion.
        with self.lock:
            with Session(self.engine) as session:
                rows = session.execute(select(JobRecord.id, JobRecord.status)).all()
            for identifier, _ in rows:
                directory = self._workspace_directory(identifier)
                if directory.is_dir() and not (directory / "managed.json").exists():
                    write_json(directory / "managed.json", {"managed": True})
            yield {identifier for identifier, status in rows if status == "succeeded"}

    def get_for_workspace(self, job_id, workspace_id):
        self._workspace_directory(job_id)
        with Session(self.engine) as session:
            record = session.scalar(
                select(JobRecord).where(
                    JobRecord.id == job_id,
                    JobRecord.workspace_id == workspace_id,
                )
            )
        if record is None:
            raise KeyError("Unknown job")
        return self.get(job_id)

    # Files the render step writes next to `output/<stem>.mp4` (subtitles and credits).
    OUTPUT_SIDECARS = (".srt", ".credits.txt")

    @classmethod
    def _owned_output_files(cls, output_path):
        """The job's MP4 plus its sidecar files that exist as real files beside it."""
        if output_path is None:
            return []
        files = [output_path]
        for suffix in cls.OUTPUT_SIDECARS:
            sidecar = output_path.with_suffix(suffix)
            try:
                if sidecar.parent == output_path.parent and sidecar.is_file() and not sidecar.is_symlink():
                    files.append(sidecar)
            except OSError:
                continue
        return files

    def delete_for_workspace(self, job_id, workspace_id):
        """Remove a stopped job and its owned files, restoring them if DB deletion fails."""
        with self.lock:
            directory = self._workspace_directory(job_id)
            with Session(self.engine) as session:
                record = session.scalar(select(JobRecord).where(
                    JobRecord.id == job_id, JobRecord.workspace_id == workspace_id
                ))
            if record is None:
                raise KeyError("Unknown job")
            job = self._from_record(record)
            if job.status in {"queued", "running"}:
                raise ValueError("Stop the video before removing this project")

            workspace_dir = directory if directory.is_dir() else None
            output_path = None
            if workspace_dir is not None and job.output_file:
                output_root = (self.root / "output").resolve()
                candidate = Workspace(workspace_dir).output_path(output_root)
                try:
                    owned = (
                        candidate.parent.resolve() == output_root
                        and candidate.name == job.output_file
                        and not candidate.is_symlink()
                        and candidate.is_file()
                        and self.output_is_unique(job_id, candidate.name)
                    )
                except OSError:
                    owned = False
                if owned:
                    output_path = candidate

            quarantine = self.base / ".removed" / f"{job_id}-{uuid.uuid4().hex}"
            staged = []
            try:
                if workspace_dir is not None:
                    quarantine.mkdir(parents=True, exist_ok=False)
                    staged_workspace = quarantine / "workspace"
                    os.replace(workspace_dir, staged_workspace)
                    staged.append((staged_workspace, workspace_dir))
                for owned_path in self._owned_output_files(output_path):
                    quarantine.mkdir(parents=True, exist_ok=True)
                    staged_output = quarantine / owned_path.name
                    os.replace(owned_path, staged_output)
                    staged.append((staged_output, owned_path))

                with self.engine.begin() as connection:
                    connection.execute(delete(JobSourceRecord).where(JobSourceRecord.job_id == job_id))
                    connection.execute(delete(MediaUsageRecord).where(MediaUsageRecord.job_id == job_id))
                    result = connection.execute(delete(JobRecord).where(
                        JobRecord.id == job_id, JobRecord.workspace_id == workspace_id
                    ))
                    if result.rowcount != 1:
                        raise KeyError("Unknown job")
            except BaseException:
                restored = True
                for staged_path, original_path in reversed(staged):
                    try:
                        if staged_path.exists() and not original_path.exists():
                            os.replace(staged_path, original_path)
                    except OSError:
                        restored = False
                        logger.exception("Could not restore staged files for removed job %s", job_id)
                if restored and quarantine.exists():
                    shutil.rmtree(quarantine, ignore_errors=True)
                raise

            if quarantine.exists():
                try:
                    shutil.rmtree(quarantine)
                except OSError:
                    logger.warning("Could not purge staged files for removed job %s", job_id)
            return job

    def sources_for_workspace(self, job_id, workspace_id):
        self._workspace_directory(job_id)
        with Session(self.engine) as session:
            owned_id = session.scalar(
                select(JobRecord.id).where(
                    JobRecord.id == job_id,
                    JobRecord.workspace_id == workspace_id,
                )
            )
        if owned_id is None:
            raise KeyError("Unknown job")
        return self.sources(job_id)

    def recover(self):
        with self.lock:
            with Session(self.engine) as session:
                records = session.scalars(
                    select(JobRecord).where(JobRecord.status.in_(("queued", "running")))
                ).all()
                jobs = [self._from_record(record) for record in records]
            for job in jobs:
                job.status = "interrupted"
                job.updated_at = now()
                if job.attempts and job.attempts[-1].get("ended_at") is None:
                    job.attempts[-1]["ended_at"] = now()
                self.save(job)
