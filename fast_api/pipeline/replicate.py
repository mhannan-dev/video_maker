"""Small, bounded Replicate HTTP client for background scene generation."""

from __future__ import annotations

from pathlib import Path
import re
import time
from urllib.parse import urlparse

import requests

from .config import redact
from .workspace import atomic_output

API = "https://api.replicate.com/v1"
POLL_INTERVAL = 5
MAX_IMAGE_BYTES = 40 * 1024 * 1024
MAX_VIDEO_BYTES = 1024 * 1024 * 1024
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_PREDICTION_ID = re.compile(r"[A-Za-z0-9]+\Z")


class ReplicateError(RuntimeError):
    """Provider failure with no response body, token, or request headers attached."""


def _json(response):
    try:
        value = response.json()
    except (ValueError, requests.RequestException):
        raise ReplicateError(f"Replicate returned invalid JSON (HTTP {response.status_code})") from None
    if not isinstance(value, dict):
        raise ReplicateError("Replicate returned an invalid response")
    return value


def prediction_output(token: str, model: str, inputs: dict, timeout_seconds: int):
    if not token:
        raise ReplicateError("Replicate is not configured")
    if not _MODEL.fullmatch(model):
        raise ReplicateError("Replicate model must be an owner/model identifier")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
               "Prefer": "wait=60"}
    try:
        response = requests.post(f"{API}/models/{model}/predictions", headers=headers,
                                 json={"input": inputs}, timeout=(10, 65))
        response.raise_for_status()
        prediction = _json(response)
        deadline = time.monotonic() + timeout_seconds
        status = prediction.get("status")
        while status in {"starting", "processing"}:
            identifier = prediction.get("id")
            if not isinstance(identifier, str) or not _PREDICTION_ID.fullmatch(identifier):
                raise ReplicateError("Replicate returned an invalid prediction identifier")
            if time.monotonic() >= deadline:
                raise ReplicateError("Replicate prediction timed out")
            time.sleep(min(POLL_INTERVAL, max(0, deadline - time.monotonic())))
            response = requests.get(f"{API}/predictions/{identifier}", headers=headers,
                                    timeout=(10, 30))
            response.raise_for_status()
            prediction = _json(response)
            status = prediction.get("status")
        if status != "succeeded":
            raise ReplicateError(f"Replicate prediction ended with status {status or 'unknown'}")
        output = prediction.get("output")
        if isinstance(output, list):
            output = output[0] if output else None
        if not isinstance(output, str):
            raise ReplicateError("Replicate returned no media output")
        return output, str(prediction.get("id") or "")
    except ReplicateError:
        raise
    except requests.Timeout:
        raise ReplicateError("Replicate request timed out") from None
    except requests.RequestException as error:
        # Do not include URLs, response bodies, headers, or request exceptions.
        code = error.response.status_code if error.response is not None else "network"
        raise ReplicateError(f"Replicate request failed ({code})") from None


def download_output(url: str, path: Path, media_kind: str):
    try:
        parsed = urlparse(url) if isinstance(url, str) else None
        port = parsed.port if parsed else None
    except ValueError:
        raise ReplicateError("Replicate returned an unsafe output URL") from None
    host = (parsed.hostname or "").lower() if parsed else ""
    if (not parsed or parsed.scheme != "https" or parsed.username or parsed.password
            or port is not None or not (host == "replicate.delivery" or host.endswith(".replicate.delivery"))):
        raise ReplicateError("Replicate returned an unsafe output URL")
    limit = MAX_IMAGE_BYTES if media_kind == "image" else MAX_VIDEO_BYTES
    try:
        with requests.get(url, stream=True, timeout=(10, 120)) as response:
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
            if (media_kind == "image" and content_type != "image/jpeg") or (
                    media_kind == "video" and content_type != "video/mp4"):
                raise ReplicateError(f"Replicate returned an unsupported {media_kind} content type")
            size = 0
            with atomic_output(path) as temporary:
                with temporary.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if not chunk:
                            continue
                        size += len(chunk)
                        if size > limit:
                            raise ReplicateError("Replicate output exceeds the download size limit")
                        output.write(chunk)
            if size == 0:
                raise ReplicateError("Replicate returned an empty media file")
    except ReplicateError:
        raise
    except requests.Timeout:
        raise ReplicateError("Replicate output download timed out") from None
    except (requests.RequestException, OSError, ValueError) as error:
        raise ReplicateError(redact(f"Replicate output download failed: {type(error).__name__}")) from None
