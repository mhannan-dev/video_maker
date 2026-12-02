from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil

import pytest

from pipeline.retention import prune_workspaces
from pipeline.workspace import Workspace, read_json, write_json


def _finished_run(temp_base, output_dir, name, age_days, status=None, video=True):
    workspace = Workspace(temp_base / name)
    workspace.ensure_dirs()
    write_json(workspace.script, {
        "title": name,
        "scenes": [{"narration": "A story", "visual_keyword": "forest"}],
    })
    write_json(workspace.sources, [{"scene": 1, "license": "kept"}])
    write_json(workspace.durations, [2])
    workspace.subtitles.write_text("subtitle record", encoding="utf-8")
    workspace.path("job.log").write_text("run log", encoding="utf-8")
    if status is not None:
        write_json(workspace.path("job.json"), {"status": status})
    for folder in ("clips", "audio", "render"):
        (workspace.path(folder) / f"{folder}.bin").write_bytes(folder.encode() * 5)

    final_video = None
    if video:
        output_dir.mkdir(parents=True, exist_ok=True)
        final_video = workspace.output_path(output_dir)
        final_video.write_bytes(b"final video")
        age = datetime.now(timezone.utc) - timedelta(days=age_days)
        os.utime(final_video, (age.timestamp(), age.timestamp()))
    return workspace, final_video


def _intermediate_bytes(workspace):
    return sum(
        path.stat().st_size
        for folder in ("clips", "audio", "render")
        for path in workspace.path(folder).rglob("*")
        if path.is_file()
    )


def test_old_finished_workspace_keeps_records_video_and_reports_bytes(tmp_path, caplog):
    temp_base, output_dir = tmp_path / "assets" / "temp", tmp_path / "output"
    workspace, video = _finished_run(
        temp_base, output_dir, "20250101-010101_old-run", 25
    )
    expected_bytes = _intermediate_bytes(workspace)
    caplog.set_level("INFO", logger="pipeline.retention")

    result = prune_workspaces(temp_base, output_dir, 20)

    assert result.cleaned == [workspace.root.name]
    assert result.bytes_freed == expected_bytes
    assert all(not workspace.path(folder).exists() for folder in ("clips", "audio", "render"))
    assert workspace.script.is_file() and workspace.sources.is_file()
    assert workspace.durations.is_file() and workspace.subtitles.is_file()
    assert workspace.path("job.log").is_file()
    assert video is not None and video.read_bytes() == b"final video"
    marker = read_json(workspace.path("pruned.json"))
    assert marker["bytes_freed"] == expected_bytes
    assert marker["retention_days"] == 20
    assert "Pruned 1 workspaces" in caplog.text
    assert "MB" in caplog.text

    second = prune_workspaces(temp_base, output_dir, 20)
    assert second.cleaned == [] and second.bytes_freed == 0


def test_recent_unfinished_and_missing_video_workspaces_are_untouched(tmp_path):
    temp_base, output_dir = tmp_path / "assets" / "temp", tmp_path / "output"
    recent, _ = _finished_run(
        temp_base, output_dir, "20250101-010101_recent-run", 5
    )
    no_video, _ = _finished_run(
        temp_base, output_dir, "20250101-010102_no-video", 40,
        status="failed", video=False,
    )
    failed, _ = _finished_run(
        temp_base, output_dir, "20250101-010103_failed-run", 40,
        status="failed",
    )

    result = prune_workspaces(temp_base, output_dir, 20)

    assert result.cleaned == []
    for workspace in (recent, no_video, failed):
        assert all(workspace.path(folder).is_dir() for folder in ("clips", "audio", "render"))
        assert not workspace.path("pruned.json").exists()


def test_zero_days_disables_cleanup_and_logs_only_at_debug(tmp_path, caplog):
    temp_base, output_dir = tmp_path / "assets" / "temp", tmp_path / "output"
    workspace, _ = _finished_run(
        temp_base, output_dir, "20250101-010101_disabled-run", 40
    )
    caplog.set_level("DEBUG", logger="pipeline.retention")

    result = prune_workspaces(temp_base, output_dir, 0)

    assert result.cleaned == [] and result.bytes_freed == 0
    assert workspace.path("clips").is_dir()
    assert not any(record.levelname == "INFO" for record in caplog.records)
    assert any(record.levelname == "DEBUG" for record in caplog.records)


def test_removal_error_warns_and_other_workspaces_are_still_processed(
    tmp_path, monkeypatch, caplog
):
    temp_base, output_dir = tmp_path / "assets" / "temp", tmp_path / "output"
    locked, _ = _finished_run(
        temp_base, output_dir, "20250101-010101_locked-run", 40
    )
    good, _ = _finished_run(
        temp_base, output_dir, "20250101-010102_good-run", 40
    )
    real_rmtree = shutil.rmtree

    def rmtree_with_locked_file(path, *args, **kwargs):
        target = Path(path)
        if target == locked.path("clips"):
            raise PermissionError("simulated locked file")
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr("pipeline.retention.shutil.rmtree", rmtree_with_locked_file)
    caplog.set_level("WARNING", logger="pipeline.retention")

    result = prune_workspaces(temp_base, output_dir, 20)

    assert len(result.errors) == 1
    assert "locked-run" in result.errors[0]
    assert "simulated locked file" in caplog.text
    assert good.path("clips").exists() is False
    assert locked.path("clips").is_dir()
    assert locked.path("audio").exists() is False
    assert locked.path("pruned.json").is_file()


def test_cleanup_stays_inside_temp_and_never_touches_output(tmp_path):
    temp_base, output_dir = tmp_path / "assets" / "temp", tmp_path / "output"
    outside = tmp_path / "outside"
    outside.mkdir(parents=True)
    sentinel = outside / "keep.txt"
    sentinel.write_text("outside", encoding="utf-8")
    workspace, video = _finished_run(
        temp_base, output_dir, "20250101-010101_safe-run", 40
    )
    before_video = video.read_bytes()
    external_workspace = temp_base / "20250101-010102_external"
    try:
        external_workspace.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("This Windows environment does not permit creating symlinks")

    result = prune_workspaces(temp_base, output_dir, 20)

    assert workspace.root.name in result.cleaned
    assert sentinel.read_text(encoding="utf-8") == "outside"
    assert video.read_bytes() == before_video
    assert external_workspace.is_symlink()
