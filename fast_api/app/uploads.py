"""Creator media uploads: staged per workspace, probed, then copied into jobs."""
from __future__ import annotations

import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pipeline.media import probe
from pipeline.workspace import read_json, write_json

LIMITS = {
    # kind: (max bytes, max seconds, allowed extensions, required stream)
    "clip": (300 * 1024 * 1024, 600.0, (".mp4", ".mov", ".webm"), "video"),
    "voice": (100 * 1024 * 1024, 900.0, (".mp3", ".wav", ".m4a"), "audio"),
}
UPLOAD_ID = re.compile(r"^[0-9a-f]{32}$")
WORKSPACE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PUBLIC_FIELDS = ("id", "kind", "filename", "size_bytes", "duration", "width", "height", "has_audio",
                 "created_at", "used_by_job")


class UploadError(Exception):
    """A rejected upload. `status` is 413 or 422; `loc` names the offending input."""

    def __init__(self, message, status=422, loc=("body", "file")):
        super().__init__(message)
        self.status = status
        self.loc = loc


def public(record):
    return {key: record.get(key) for key in PUBLIC_FIELDS}


class UploadStore:
    def __init__(self, project_root):
        self.root = Path(project_root).resolve()
        self.base = (self.root / "assets/uploads").resolve()

    def folder(self, workspace_id):
        if not isinstance(workspace_id, str) or not WORKSPACE_ID.fullmatch(workspace_id):
            raise UploadError("Unknown workspace", loc=("body", "file"))
        folder = (self.base / workspace_id).resolve()
        if folder.parent != self.base:
            raise UploadError("Unknown workspace", loc=("body", "file"))
        return folder

    @staticmethod
    def check_request(kind, filename):
        if kind not in LIMITS:
            raise UploadError("Choose clip or voice", loc=("query", "kind"))
        name = filename if isinstance(filename, str) else ""
        if not name or len(name) > 255 or "/" in name or "\\" in name or name in {".", ".."}:
            raise UploadError("Give the file's name", loc=("query", "filename"))
        extension = Path(name).suffix.lower()
        allowed = LIMITS[kind][2]
        if extension not in allowed:
            label = "video clip" if kind == "clip" else "voice recording"
            raise UploadError(f"Choose a {label} file ({', '.join(allowed)})", loc=("query", "filename"))
        return extension

    async def receive(self, workspace_id, kind, filename, chunks):
        """Stream chunks to a staged file, then probe and record it. Never leaves a partial file."""
        extension = self.check_request(kind, filename)
        folder = self.folder(workspace_id)
        folder.mkdir(parents=True, exist_ok=True)
        upload_id = uuid4().hex
        part = folder / f"{upload_id}.part"
        size = 0
        try:
            with open(part, "wb") as handle:
                async for chunk in chunks:
                    size += len(chunk)
                    if size > LIMITS[kind][0]:
                        raise UploadError(f"Choose a file smaller than {LIMITS[kind][0] // (1024 * 1024)} MB",
                                          status=413)
                    handle.write(chunk)
            return self.finalize(workspace_id, upload_id, kind, filename, extension, part, size)
        finally:
            part.unlink(missing_ok=True)

    def finalize(self, workspace_id, upload_id, kind, filename, extension, part, size):
        max_bytes, max_seconds, _allowed, stream_type = LIMITS[kind]
        if size <= 0:
            raise UploadError("The file is empty")
        if size > max_bytes:
            raise UploadError(f"Choose a file smaller than {max_bytes // (1024 * 1024)} MB", status=413)
        try:
            metadata = probe(part)
        except Exception:
            raise UploadError("The file could not be read as media") from None
        streams = metadata.get("streams") or []
        video = next((item for item in streams if item.get("codec_type") == "video"
                      and (item.get("disposition") or {}).get("attached_pic") != 1), None)
        has_audio = any(item.get("codec_type") == "audio" for item in streams)
        if stream_type == "video" and video is None:
            raise UploadError("This clip has no video picture")
        if stream_type == "audio" and not has_audio:
            raise UploadError("This recording has no sound")
        try:
            duration = float((metadata.get("format") or {}).get("duration"))
        except (TypeError, ValueError):
            raise UploadError("The file's length could not be read") from None
        if not duration > 0:
            raise UploadError("The file's length could not be read")
        if duration > max_seconds:
            raise UploadError(f"Choose a file no longer than {int(max_seconds // 60)} minutes")
        folder = self.folder(workspace_id)
        target = folder / f"{upload_id}{extension}"
        os.replace(part, target)
        record = {
            "id": upload_id, "kind": kind, "filename": filename, "size_bytes": size,
            "duration": round(duration, 3),
            "width": video.get("width") if video else None,
            "height": video.get("height") if video else None,
            "has_audio": has_audio, "created_at": datetime.now(timezone.utc).isoformat(),
            "used_by_job": None, "file": target.name,
        }
        try:
            write_json(folder / f"{upload_id}.json", record)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return record

    def get(self, workspace_id, upload_id):
        """Return the record of this workspace's upload, or None (also for another workspace's id)."""
        if not isinstance(upload_id, str) or not UPLOAD_ID.fullmatch(upload_id):
            return None
        try:
            folder = self.folder(workspace_id)
        except UploadError:
            return None
        try:
            record = read_json(folder / f"{upload_id}.json")
        except (OSError, ValueError):
            return None
        if not isinstance(record, dict) or record.get("id") != upload_id:
            return None
        path = self.path(workspace_id, record)
        return record if path is not None and path.is_file() else None

    def path(self, workspace_id, record):
        name = record.get("file")
        if not isinstance(name, str) or Path(name).name != name:
            return None
        folder = self.folder(workspace_id)
        path = (folder / name).resolve()
        return path if path.parent == folder else None

    def delete(self, workspace_id, upload_id):
        """Delete an unused upload. Returns False when unknown; raises UploadError(409) when used."""
        record = self.get(workspace_id, upload_id)
        if record is None:
            return False
        if record.get("used_by_job"):
            raise UploadError("This upload is already used by a job", status=409)
        self.path(workspace_id, record).unlink(missing_ok=True)
        (self.folder(workspace_id) / f"{upload_id}.json").unlink(missing_ok=True)
        return True

    def copy_into(self, workspace_id, record, workspace_root):
        """Hard-link (or copy) an upload into a job workspace; return its workspace-relative path."""
        source = self.path(workspace_id, record)
        uploads = Path(workspace_root) / "uploads"
        uploads.mkdir(exist_ok=True)
        target = uploads / source.name
        try:
            os.link(source, target)
        except OSError:
            shutil.copyfile(source, target)
        return f"uploads/{source.name}"

    def mark_used(self, workspace_id, upload_id, job_id):
        folder = self.folder(workspace_id)
        record = self.get(workspace_id, upload_id)
        if record is not None:
            record["used_by_job"] = job_id
            write_json(folder / f"{upload_id}.json", record)


def creator_media(store, workspace_id, body):
    """Check a job request's creator media; return (voice record or None, [(clip request, record)]).

    Raises UploadError with a `loc` naming the offending request field.
    """
    script = body.script
    if body.topic is None and script is None:
        raise UploadError("Describe your video, or add your own script", loc=("body", "topic"))
    if body.voice_upload_id is not None and script is None:
        raise UploadError("Add your script before adding a voice recording", loc=("body", "voice_upload_id"))
    if body.scene_clips and script is None:
        raise UploadError("Add your script before adding clips", loc=("body", "scene_clips"))
    voice = None
    if body.voice_upload_id is not None:
        voice = store.get(workspace_id, body.voice_upload_id)
        if voice is None or voice.get("kind") != "voice":
            raise UploadError("Choose one of your uploaded voice recordings", loc=("body", "voice_upload_id"))
    clips, seen = [], set()
    for clip in body.scene_clips:
        if clip.scene > len(script.scenes):
            raise UploadError(f"Scene {clip.scene} is not in your script", loc=("body", "scene_clips"))
        if clip.scene in seen:
            raise UploadError(f"Scene {clip.scene} has more than one clip", loc=("body", "scene_clips"))
        seen.add(clip.scene)
        record = store.get(workspace_id, clip.upload_id)
        if record is None or record.get("kind") != "clip":
            raise UploadError("Choose one of your uploaded clips", loc=("body", "scene_clips"))
        clips.append((clip, record))
    return voice, clips


def media_options(body, voice, clips):
    """Read-only job option summary fields for creator media."""
    if body.script is None:
        return {}
    return {"custom_script": True, "voice_recording": voice is not None, "user_clip_count": len(clips),
            **({"recording_duration": voice["duration"]} if voice else {})}


def prepare_workspace(store, workspace_id, body, voice, clips, workspace):
    """Write script.json, copy the uploads and write custom_media.json into a new job workspace."""
    from pipeline.script_gen import validate_script
    script = {"title": body.script.title,
              "scenes": [scene.model_dump() for scene in body.script.scenes]}
    errors = validate_script(script)
    if errors:
        raise UploadError("; ".join(errors), loc=("body", "script"))
    write_json(workspace.script, script)
    manifest = {"version": 1, "voice": None, "clips": []}
    if voice is not None:
        manifest["voice"] = {"file": store.copy_into(workspace_id, voice, workspace.root),
                             "upload_id": voice["id"]}
    for clip, record in sorted(clips, key=lambda pair: pair[0].scene):
        manifest["clips"].append({"scene": clip.scene, "file": store.copy_into(workspace_id, record, workspace.root),
                                  "keep_audio": clip.keep_audio, "upload_id": record["id"]})
    write_json(workspace.path("custom_media.json"), manifest)
