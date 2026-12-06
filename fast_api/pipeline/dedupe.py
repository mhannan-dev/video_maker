"""Perceptual signatures and near-duplicate rules for sourced footage."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
import logging
from pathlib import Path
import subprocess
import time

from .media import probe_duration

logger = logging.getLogger(__name__)

VERSION = 1
SIGNATURE_VERSION = VERSION
FRAME_COUNT = 3
GRID_WIDTH = 9
GRID_HEIGHT = 8
FRAME_BYTES = GRID_WIDTH * GRID_HEIGHT
MAX_DISTANCE = 10
MIN_MATCHES = 2
SAMPLE_POSITIONS = (0.15, 0.50, 0.85)
# Low-detail frames (fog, night sky, black fades, smooth gradients) hash to nearly the same
# value whatever they show, so they say nothing about whether two clips are the same footage.
# A frame is low-detail when its 9x8 grey pixels span at most LOW_DETAIL_RANGE levels, when at
# least LOW_DETAIL_TIES of its 64 neighbour pairs differ by at most TIE_LEVELS (a dark or foggy
# frame with one bright spot), or when its hash has at most LOW_DETAIL_BITS set or unset bits.
# Such frames are left out of matching; provider-ID checks still catch the same file.
LOW_DETAIL_RANGE = 12
LOW_DETAIL_TIES = 32
TIE_LEVELS = 1
LOW_DETAIL_BITS = 4


class DedupeError(RuntimeError):
    """A clip's frames could not be sampled into a signature."""


class HistoryError(ValueError):
    """The optional history file is not a valid dedupe history."""


def signature_from_frames(frames: list[bytes]) -> dict:
    """Build a version-1 signature from exactly three 9x8 grayscale frames."""
    if len(frames) != FRAME_COUNT:
        raise DedupeError("A signature needs three frames")
    signature = {"v": VERSION, "hashes": [dhash(frame) for frame in frames]}
    low = [index for index, frame in enumerate(frames) if low_detail(frame)]
    if low:
        signature["low"] = low
    return signature


def low_detail(frame: bytes) -> bool:
    """Whether a 9x8 grey frame is too flat to say which footage it came from."""
    if max(frame) - min(frame) <= LOW_DETAIL_RANGE:
        return True
    ties = sum(abs(frame[row * GRID_WIDTH + column] - frame[row * GRID_WIDTH + column + 1]) <= TIE_LEVELS
               for row in range(GRID_HEIGHT) for column in range(GRID_WIDTH - 1))
    return ties >= LOW_DETAIL_TIES


def dhash(frame: bytes) -> str:
    """Return a 64-bit difference hash as 16 lowercase hex characters."""
    if not isinstance(frame, (bytes, bytearray)) or len(frame) != FRAME_BYTES:
        raise DedupeError("A dHash frame must be 9x8 grayscale bytes")
    bits = 0
    for row in range(GRID_HEIGHT):
        offset = row * GRID_WIDTH
        for column in range(GRID_WIDTH - 1):
            bits = (bits << 1) | (frame[offset + column] > frame[offset + column + 1])
    return f"{bits:016x}"


def valid_signature(signature) -> bool:
    if not isinstance(signature, dict) or signature.get("v") != VERSION:
        return False
    hashes = signature.get("hashes")
    return (isinstance(hashes, list) and len(hashes) == FRAME_COUNT
            and all(isinstance(value, str) and len(value) == 16
                    and all(char in "0123456789abcdef" for char in value)
                    for value in hashes))


def hamming_distance(left: str, right: str) -> int:
    return (int(left, 16) ^ int(right, 16)).bit_count()


def informative(signature, index: int) -> bool:
    """Whether frame `index` carries enough detail to compare (see LOW_DETAIL_RANGE)."""
    low = signature.get("low")
    if isinstance(low, list) and index in low:
        return False
    bits = int(signature["hashes"][index], 16).bit_count()
    return LOW_DETAIL_BITS < bits < 64 - LOW_DETAIL_BITS


def _aligned_pairs(offset: int) -> list[tuple[int, int]]:
    return [(index, index + offset) for index in range(FRAME_COUNT)
            if 0 <= index + offset < FRAME_COUNT]


def matches(left, right) -> bool:
    """True when at least two aligned, detailed frame hashes are within the distance limit.

    Low-detail frames are skipped, so clips made of fog or darkness never match on looks."""
    if not valid_signature(left) or not valid_signature(right):
        return False
    for offset in (0, -1, 1):
        pairs = [(a, b) for a, b in _aligned_pairs(offset)
                 if informative(left, a) and informative(right, b)]
        if len(pairs) < MIN_MATCHES:
            continue
        close = sum(hamming_distance(left["hashes"][a], right["hashes"][b]) <= MAX_DISTANCE
                    for a, b in pairs)
        if close >= MIN_MATCHES:
            return True
    return False


def _sample_frames(path: Path, duration: float) -> list[bytes]:
    times = [max(0.0, duration * position) for position in SAMPLE_POSITIONS]
    command = ["ffmpeg", "-y", "-loglevel", "error"]
    for moment in times:
        command.extend(["-ss", f"{moment:.6f}", "-i", str(path)])
    command.extend([
        "-filter_complex",
        "[0:v]trim=end_frame=1,setpts=PTS-STARTPTS,scale=9:8,format=gray[a];"
        "[1:v]trim=end_frame=1,setpts=PTS-STARTPTS,scale=9:8,format=gray[b];"
        "[2:v]trim=end_frame=1,setpts=PTS-STARTPTS,scale=9:8,format=gray[c];"
        "[a][b][c]concat=n=3:v=1:a=0[out]",
        "-map", "[out]", "-frames:v", str(FRAME_COUNT), "-f", "rawvideo", "pipe:1",
    ])
    try:
        process = subprocess.run(command, capture_output=True, check=False)
    except OSError as error:
        raise DedupeError("FFmpeg is needed to sample clip frames") from error
    raw = process.stdout or b""
    if process.returncode != 0 or len(raw) != FRAME_BYTES * FRAME_COUNT:
        raise DedupeError("Clip frames cannot be read")
    return [raw[index * FRAME_BYTES:(index + 1) * FRAME_BYTES] for index in range(FRAME_COUNT)]


def signature_for(path: Path | str, duration: float | None = None) -> dict:
    """Sample three frames and return their signature; unreadable clips raise."""
    if duration is None:
        try:
            duration = probe_duration(path)
        except Exception as error:
            raise DedupeError("Clip duration cannot be read") from error
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise DedupeError("Clip duration cannot be read")
    return signature_from_frames(_sample_frames(Path(path), float(duration)))


def signature_for_image(path: Path | str) -> dict:
    """Signature for a still photo: its one frame stands for all three sample positions,
    so a photo matches itself and re-encodes of itself under the same rule as clips."""
    command = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-frames:v", "1",
               "-vf", "scale=9:8,format=gray", "-f", "rawvideo", "pipe:1"]
    try:
        process = subprocess.run(command, capture_output=True, check=False)
    except OSError as error:
        raise DedupeError("FFmpeg is needed to sample photo frames") from error
    raw = process.stdout or b""
    if process.returncode != 0 or len(raw) != FRAME_BYTES:
        raise DedupeError("Photo frame cannot be read")
    return signature_from_frames([raw] * FRAME_COUNT)


def _timestamp(value, fallback=0.0) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str) and value.strip():
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return float(fallback)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return parsed.timestamp()
    return float(fallback)


@dataclass
class History:
    """Validated cross-job usage entries, newest-use timestamps and signatures."""

    items: list[dict] = field(default_factory=list)

    def __post_init__(self):
        cleaned = []
        for item in self.items if isinstance(self.items, list) else []:
            if not isinstance(item, dict):
                continue
            provider = str(item.get("provider") or "").strip()
            video_id = str(item.get("video_id") or "").strip()
            if not provider or not video_id:
                continue
            cleaned.append({
                "provider": provider,
                "video_id": video_id,
                "signature": item.get("signature") if valid_signature(item.get("signature")) else None,
                "used_at": _timestamp(item.get("used_at")),
            })
        self.items = cleaned


def read_history(path: Path | str) -> History:
    """Read the optional ``history.json`` file; a missing file means no history."""
    target = Path(path)
    if not target.is_file():
        return History()
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise HistoryError("History file is not valid JSON") from error
    if not isinstance(payload, dict) or payload.get("v") != VERSION:
        raise HistoryError("History file has an unsupported version")
    items = payload.get("items")
    if not isinstance(items, list):
        raise HistoryError("History file has no items list")
    return History(items)


@dataclass
class Rejected:
    visual: object
    last_used: float


def remember_rejected(rejected: list | None, visual, last_used=None) -> None:
    """Keep one rejected candidate per identity, remembering its latest use."""
    if rejected is None:
        return
    identity = (getattr(visual, "provider", ""), getattr(visual, "video_id", ""))
    moment = _timestamp(last_used) if last_used is not None else 0.0
    for item in rejected:
        if (item.visual.provider, item.visual.video_id) == identity:
            item.last_used = max(item.last_used, moment)
            return
    rejected.append(Rejected(visual, moment))


def last_resort(rejected: list | None, unusable=()):
    """Return the least recently used rejected candidate that is still usable."""
    choices = [item for item in rejected or []
               if (item.visual.provider, item.visual.video_id) not in unusable]
    return min(choices, key=lambda item: item.last_used).visual if choices else None


class DedupeSession:
    """Combines within-job signatures with optional cross-job history."""

    def __init__(self, history: History | list | None = None):
        if history is None:
            history = History()
        elif isinstance(history, list):
            history = History(history)
        elif not isinstance(history, History):
            raise TypeError("history must be a History or a list of items")
        self.history = history
        self.job: list[dict] = []

    def identity_last_used(self, provider, video_id):
        identity = (str(provider), str(video_id))
        moments = [item["used_at"] for item in self.history.items
                   if (item["provider"], item["video_id"]) == identity]
        moments.extend(item["used_at"] for item in self.job
                       if (item["provider"], item["video_id"]) == identity)
        return max(moments) if moments else None

    def signature_last_used(self, signature):
        if not valid_signature(signature):
            return None
        moments = [item["used_at"] for item in self.history.items
                   if item.get("signature") and matches(item["signature"], signature)]
        moments.extend(item["used_at"] for item in self.job
                       if matches(item["signature"], signature))
        return max(moments) if moments else None

    def duplicate_last_used(self, signature):
        return self.signature_last_used(signature)

    def remember(self, provider, video_id, signature) -> None:
        if not valid_signature(signature):
            return
        self.job.append({"provider": str(provider), "video_id": str(video_id),
                         "signature": signature, "used_at": time.time()})


def signature_key(signature) -> str:
    """Stable compact key used by tests and diagnostics."""
    if not valid_signature(signature):
        return ""
    return hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
