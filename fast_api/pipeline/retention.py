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
