"""User-imported YouTube Audio Library MP3s and attribution metadata."""
import base64
import binascii
import re
from pathlib import Path
from uuid import uuid4
from pydantic import BaseModel, Field
from pipeline.workspace import atomic_write, write_json, read_json

MAX_AUDIO_BYTES = 20 * 1024 * 1024
MAX_REQUEST_BYTES = 28 * 1024 * 1024 + 20000

class ImportTrack(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    audio_base64: str = Field(min_length=1, max_length=28 * 1024 * 1024)
    title: str = Field(default="", max_length=200)
    artist: str = Field(default="", max_length=200)
    attribution_required: bool = False
    attribution: str = Field(default="", max_length=10000)

def import_track(root, body):
    if "/" in body.filename or "\\" in body.filename or Path(body.filename).suffix.lower() != ".mp3":
        raise ValueError("Choose an MP3 downloaded from YouTube Audio Library")
    if body.attribution_required and not body.attribution.strip():
        raise ValueError("Paste the attribution text supplied by YouTube for this track")
    try:
        audio = base64.b64decode(body.audio_base64, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("Invalid MP3 upload") from None
    if not audio or len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("Choose an MP3 smaller than 20 MB")
    if not (audio.startswith(b"ID3") or (len(audio) > 1 and audio[0] == 255 and audio[1] & 224 == 224)):
        raise ValueError("The selected file does not have an MP3 header")
    root = Path(root).resolve()
    base = (root / "assets/bgm").resolve()
    if not base.is_relative_to(root):
        raise ValueError("Music directory must be inside the project")
    base.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9-]+", "-", Path(body.filename).stem).strip("-")[:60] or "track"
    filename = f"youtube-{uuid4().hex}-{slug}.mp3"
    record = {"filename":filename, "title":body.title.strip() or Path(body.filename).stem,
        "artist":body.artist.strip(), "source":"youtube_audio_library",
        "source_url":"https://www.youtube.com/audiolibrary",
        "attribution_required":body.attribution_required, "attribution":body.attribution.strip()}
    atomic_write(base / filename, audio)
    try:
        write_json(base / (filename + ".json"), record)
    except Exception:
        (base / filename).unlink(missing_ok=True)
        raise
    return record

def track_info(root, filename):
    base = (Path(root) / "assets/bgm").resolve()
    if Path(filename).name != filename or "/" in filename or "\\" in filename:
        return None
    path = (base / (filename + ".json")).resolve()
    if path.parent != base or not path.is_file():
        return None
    try:
        record = read_json(path)
        return record if isinstance(record, dict) and record.get("filename") == filename else None
    except (OSError, ValueError):
        return None
