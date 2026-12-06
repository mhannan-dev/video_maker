from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil

import pytest

from pipeline.retention import prune_uploads, prune_workspaces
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


def _staged_upload(uploads_base, workspace_id, upload_id, age_days, *, used_by_job=None, now=None):
    folder = uploads_base / workspace_id
    folder.mkdir(parents=True, exist_ok=True)
    current = now or datetime.now(timezone.utc)
    media = folder / f"{upload_id}.mp4"
    media.write_bytes(b"media")
    record = {
        "id": upload_id,
        "kind": "clip",
        "filename": "clip.mp4",
        "size_bytes": media.stat().st_size,
        "duration": 1.0,
        "width": 1280,
        "height": 720,
        "has_audio": True,
        "created_at": (current - timedelta(days=age_days)).isoformat(),
        "used_by_job": used_by_job,
        "file": media.name,
    }
    record_path = folder / f"{upload_id}.json"
    write_json(record_path, record)
    return folder, media, record_path


def test_old_unused_upload_and_record_are_pruned(tmp_path):
    now = datetime.now(timezone.utc)
    uploads = tmp_path / "assets" / "uploads"
    _, media, record = _staged_upload(uploads, "w1", "a" * 32, 25, now=now)
    expected = media.stat().st_size + record.stat().st_size

    result = prune_uploads(uploads, 20, now=now)

    assert result.cleaned == ["a" * 32]
    assert result.bytes_freed == expected
    assert not media.exists() and not record.exists()


def test_upload_used_by_a_job_is_kept_even_when_old(tmp_path):
    now = datetime.now(timezone.utc)
    uploads = tmp_path / "assets" / "uploads"
    _, media, record = _staged_upload(uploads, "w1", "b" * 32, 25, used_by_job="job-1", now=now)

    result = prune_uploads(uploads, 20, now=now)

    assert result.cleaned == [] and result.bytes_freed == 0
    assert media.is_file() and record.is_file()


def test_recent_unused_upload_is_kept(tmp_path):
    now = datetime.now(timezone.utc)
    uploads = tmp_path / "assets" / "uploads"
    _, media, record = _staged_upload(uploads, "w1", "c" * 32, 5, now=now)

    result = prune_uploads(uploads, 20, now=now)

    assert result.cleaned == [] and result.bytes_freed == 0
    assert media.is_file() and record.is_file()


def test_part_files_older_than_one_day_are_pruned(tmp_path):
    now = datetime.now(timezone.utc)
    uploads = tmp_path / "assets" / "uploads"
    folder = uploads / "w1"
    folder.mkdir(parents=True)
    old_part = folder / f"{'d' * 32}.part"
    old_part.write_bytes(b"old part")
    recent_part = folder / f"{'e' * 32}.part"
    recent_part.write_bytes(b"new part")
    old_time = (now - timedelta(days=2)).timestamp()
    os.utime(old_part, (old_time, old_time))

    result = prune_uploads(uploads, 20, now=now)

    assert not old_part.exists() and recent_part.is_file()
    assert f"{'d' * 32}.part" in result.cleaned
    assert result.bytes_freed == len(b"old part")


def test_zero_days_disables_upload_cleanup(tmp_path):
    now = datetime.now(timezone.utc)
    uploads = tmp_path / "assets" / "uploads"
    _, media, record = _staged_upload(uploads, "w1", "f" * 32, 40, now=now)
    part = uploads / "w1" / f"{'1' * 32}.part"
    part.write_bytes(b"part")
    old_time = (now - timedelta(days=5)).timestamp()
    os.utime(part, (old_time, old_time))

    result = prune_uploads(uploads, 0, now=now)

    assert result.cleaned == [] and result.bytes_freed == 0
    assert media.is_file() and record.is_file() and part.is_file()


def test_upload_record_cannot_delete_files_outside_its_folder(tmp_path):
    now = datetime.now(timezone.utc)
    uploads = tmp_path / "assets" / "uploads"
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"keep me")
    folder = uploads / "w1"
    folder.mkdir(parents=True)
    upload_id = "2" * 32
    write_json(folder / f"{upload_id}.json", {
        "id": upload_id, "kind": "clip", "filename": "clip.mp4", "size_bytes": 7,
        "duration": 1.0, "width": 1, "height": 1, "has_audio": True,
        "created_at": (now - timedelta(days=40)).isoformat(),
        "used_by_job": None, "file": "../outside.mp4",
    })

    prune_uploads(uploads, 20, now=now)

    assert outside.read_bytes() == b"keep me"
    assert not (folder / f"{upload_id}.json").exists()


def test_missing_uploads_folder_is_harmless(tmp_path):
    result = prune_uploads(tmp_path / "assets" / "uploads", 20)
    assert result.cleaned == [] and result.bytes_freed == 0


def test_prune_uploads_rejects_invalid_days(tmp_path):
    with pytest.raises(ValueError, match="TEMP_RETENTION_DAYS"):
        prune_uploads(tmp_path / "assets" / "uploads", -1)


def test_a_symlinked_upload_file_is_never_followed(tmp_path):
    now = datetime.now(timezone.utc)
    uploads = tmp_path / "assets" / "uploads"
    folder, target, _ = _staged_upload(uploads, "w1", "b" * 32, 1, now=now)   # recent: must survive
    _staged_upload(uploads, "w1", "a" * 32, 25, now=now)
    link = folder / ("a" * 32 + ".mp4")
    link.unlink()
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks are not available")
    prune_uploads(uploads, 20, now=now)
    assert target.exists()


def test_an_upload_claimed_by_a_job_during_pruning_is_kept(tmp_path, monkeypatch):
    import pipeline.retention as retention
    now = datetime.now(timezone.utc)
    uploads = tmp_path / "assets" / "uploads"
    _, media, record = _staged_upload(uploads, "w1", "a" * 32, 25, now=now)
    original = retention.read_json
    reads = []

    def read_json(path):
        data = original(path)
        reads.append(path)
        if len(reads) > 1:   # a job marked it used between the first and second read
            data = dict(data, used_by_job="job-1")
        return data
    monkeypatch.setattr(retention, "read_json", read_json)
    prune_uploads(uploads, 20, now=now)
    assert media.exists() and record.exists()
