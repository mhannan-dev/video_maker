"""Safe age-based cleanup of completed run intermediates."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import re
import shutil

from .workspace import Workspace, read_json, write_json

logger = logging.getLogger(__name__)
_RUN_NAME = re.compile(r"\d{8}-\d{6}_[a-z0-9-]+(?:_\d+)?")
_INTERMEDIATE_DIRS = ("clips", "audio", "render", "search")
_UPLOAD_RECORD = re.compile(r"([0-9a-f]{32})\.json")
_UPLOAD_PART = re.compile(r"([0-9a-f]{32})\.part")
_PART_MAX_AGE_SECONDS = 24 * 60 * 60


@dataclass
class PruneResult:
    cleaned: list[str] = field(default_factory=list)
    bytes_freed: int = 0
    errors: list[str] = field(default_factory=list)


def _record_error(result: PruneResult, workspace: str, message: str) -> None:
    text = f"{workspace}: {message}"
    result.errors.append(text)
    logger.warning("Temporary workspace cleanup failed for %s", text)


def _directory_size(directory: Path) -> int:
    total = 0

    def raise_walk_error(error):
        raise error

    for current, directories, files in os.walk(directory, followlinks=False, onerror=raise_walk_error):
        directories[:] = [
            name for name in directories
            if not (Path(current) / name).is_symlink()
        ]
        for name in files:
            path = Path(current) / name
            total += path.lstat().st_size
    return total


def _as_utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def prune_workspaces(
    temp_base: Path | str,
    output_dir: Path | str,
    days: int,
    now: datetime | None = None,
    skip_workspace: Path | str | None = None,
    managed_candidates: set[str] | None = None,
) -> PruneResult:
    """Prune old completed workspaces while preserving records and final videos."""
    if isinstance(days, bool) or not isinstance(days, int) or days < 0:
        raise ValueError("TEMP_RETENTION_DAYS must be a non-negative integer")
    result = PruneResult()
    if days == 0:
        logger.debug("Temporary workspace cleanup is disabled")
        return result

    base = Path(temp_base).resolve()
    output = Path(output_dir).resolve()
    excluded = Path(skip_workspace).resolve() if skip_workspace is not None else None
    if not base.is_dir():
        logger.debug("No temporary workspaces found")
        return result
    current_time = _as_utc(now)
    cutoff = current_time.timestamp() - days * 24 * 60 * 60

    try:
        entries = list(base.iterdir())
    except OSError as error:
        _record_error(result, str(base), str(error))
        return result

    for entry in entries:
        if not _RUN_NAME.fullmatch(entry.name) or entry.is_symlink() or not entry.is_dir():
            continue
        try:
            workspace_root = entry.resolve()
            if workspace_root.parent != base or workspace_root == base:
                continue
            if excluded is not None and workspace_root == excluded:
                continue

            workspace = Workspace(workspace_root)
            if workspace.path("managed.json").exists() and (
                managed_candidates is None or entry.name not in managed_candidates
            ):
                continue
            video = workspace.output_path(output)
            video_resolved = video.resolve()
            if video_resolved.parent != output or video.is_symlink() or not video.is_file():
                continue
            if video.stat().st_mtime >= cutoff:
                continue

            manifest = workspace.path("job.json")
            if manifest.exists():
                data = read_json(manifest)
                if not isinstance(data, dict) or data.get("status") != "succeeded":
                    continue

            targets = []
            had_errors = False
            for name in _INTERMEDIATE_DIRS:
                target = workspace_root / name
                if not target.exists() and not target.is_symlink():
                    continue
                if target.is_symlink() or target.resolve().parent != workspace_root:
                    had_errors = True
                    _record_error(result, entry.name, f"unsafe intermediate path: {name}")
                    continue
                if not target.is_dir():
                    had_errors = True
                    _record_error(result, entry.name, f"intermediate path is not a directory: {name}")
                    continue
                targets.append((name, target))

            marker = workspace.path("pruned.json")
            if marker.is_file() and not targets:
                continue

            workspace_bytes = 0
            removed_folder = False
            for name, target in targets:
                size_before = 0
                try:
                    size_before = _directory_size(target)
                    shutil.rmtree(target)
                    workspace_bytes += size_before
                    removed_folder = True
                except FileNotFoundError:
                    continue
                except OSError as error:
                    had_errors = True
                    _record_error(result, entry.name, f"could not remove {name}: {error}")
                    try:
                        size_after = _directory_size(target) if target.is_dir() else 0
                        workspace_bytes += max(0, size_before - size_after)
                    except OSError:
                        pass

            try:
                write_json(marker, {
                    "pruned_at": current_time.isoformat(),
                    "bytes_freed": workspace_bytes,
                    "retention_days": days,
                })
            except OSError as error:
                _record_error(result, entry.name, f"could not write pruned.json: {error}")
                continue

            result.bytes_freed += workspace_bytes
            if not had_errors or removed_folder:
                result.cleaned.append(entry.name)
        except (OSError, ValueError) as error:
            _record_error(result, entry.name, str(error))

    if result.cleaned:
        logger.info(
            "Pruned %d workspaces; freed %.2f MB",
            len(result.cleaned),
            result.bytes_freed / (1024 * 1024),
        )
    else:
        logger.debug("No temporary workspaces needed pruning")
    return result


def _parse_created_at(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return _as_utc(parsed)


def _upload_file(folder: Path, name: object) -> Path | None:
    """The record's media file, only when it stays inside its upload folder."""
    if not isinstance(name, str) or Path(name).name != name:
        return None
    if (folder / name).is_symlink():
        return None
    path = (folder / name).resolve()
    if path.parent != folder or not path.is_file():
        return None
    return path


def _prune_upload_folder(
    result: PruneResult,
    folder: Path,
    cutoff: float,
    part_cutoff: float,
) -> None:
    try:
        entries = list(folder.iterdir())
    except OSError as error:
        _record_error(result, folder.name, str(error))
        return

    for entry in entries:
        match = _UPLOAD_RECORD.fullmatch(entry.name)
        if match is None or entry.is_symlink() or not entry.is_file():
            continue
        upload_id = match.group(1)
        try:
            record = read_json(entry)
        except (OSError, ValueError) as error:
            _record_error(result, folder.name, f"could not read {entry.name}: {error}")
            continue
        if not isinstance(record, dict) or record.get("id") != upload_id:
            continue
        if record.get("used_by_job"):
            continue
        created = _parse_created_at(record.get("created_at"))
        if created is None or created.timestamp() >= cutoff:
            continue

        try:
            # A job may have claimed it since the first read; never delete a used upload.
            if (read_json(entry) or {}).get("used_by_job"):
                continue
        except (OSError, ValueError):
            continue
        media = _upload_file(folder, record.get("file"))
        freed = 0
        if media is not None:
            try:
                freed = media.lstat().st_size
                media.unlink(missing_ok=True)
            except OSError as error:
                _record_error(result, folder.name, f"could not remove {media.name}: {error}")
                continue
        try:
            freed += entry.lstat().st_size
            entry.unlink(missing_ok=True)
        except OSError as error:
            _record_error(result, folder.name, f"could not remove {entry.name}: {error}")
            continue
        result.bytes_freed += freed
        result.cleaned.append(upload_id)

    for entry in entries:
        match = _UPLOAD_PART.fullmatch(entry.name)
        if match is None or entry.is_symlink() or not entry.is_file():
            continue
        try:
            if entry.stat().st_mtime >= part_cutoff:
                continue
            size = entry.lstat().st_size
            entry.unlink(missing_ok=True)
        except OSError as error:
            _record_error(result, folder.name, f"could not remove {entry.name}: {error}")
            continue
        result.bytes_freed += size
        result.cleaned.append(f"{match.group(1)}.part")


def prune_uploads(
    uploads_base: Path | str,
    days: int,
    now: datetime | None = None,
) -> PruneResult:
    """Delete staged uploads no job used, plus `.part` files older than one day."""
    if isinstance(days, bool) or not isinstance(days, int) or days < 0:
        raise ValueError("TEMP_RETENTION_DAYS must be a non-negative integer")
    result = PruneResult()
    if days == 0:
        logger.debug("Staged upload cleanup is disabled")
        return result

    base = Path(uploads_base).resolve()
    if not base.is_dir():
        logger.debug("No staged uploads found")
        return result
    current_time = _as_utc(now)
    cutoff = current_time.timestamp() - days * 24 * 60 * 60
    part_cutoff = current_time.timestamp() - _PART_MAX_AGE_SECONDS

    try:
        folders = list(base.iterdir())
    except OSError as error:
        _record_error(result, str(base), str(error))
        return result

    for folder in folders:
        if folder.is_symlink() or not folder.is_dir():
            continue
        try:
            folder_root = folder.resolve()
            if folder_root.parent != base:
                continue
            _prune_upload_folder(result, folder_root, cutoff, part_cutoff)
        except (OSError, ValueError) as error:
            _record_error(result, folder.name, str(error))

    if result.cleaned:
        logger.info(
            "Pruned %d staged uploads; freed %.2f MB",
            len(result.cleaned),
            result.bytes_freed / (1024 * 1024),
        )
    else:
        logger.debug("No staged uploads needed pruning")
    return result
