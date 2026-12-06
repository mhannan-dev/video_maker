from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sys
import time

import pytest
from sqlalchemy.orm import Session

from app.db import JobRecord, JobSourceRecord
from app.jobs import JobStore
from app.runner import JobRunner
from pipeline.config import Settings
from pipeline.workspace import Workspace, write_json


FAKE = Path(__file__).resolve().parents[1] / "fixtures/fake_pipeline.py"
OPTIONS = {"duration":15, "format":"vertical", "voice":"en-US-AriaNeural", "language":"English", "bgm":"none"}


def wait_for(predicate, seconds=12):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        value = predicate()
        if value:
            return value
        time.sleep(0.03)
    raise AssertionError("Timed out waiting for job state")


def test_store_roundtrip_safe_ids_and_discovery(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    first = store.create("First", OPTIONS)
    second = store.create("Second", OPTIONS)
    assert store.list()[0].id == second.id
    assert JobStore(tmp_path, database_engine).get(first.id).options == OPTIONS
    for bad in ("../outside", "..", "not-an-id", "/etc/passwd", first.id + "/../"):
        with pytest.raises(KeyError):
            store.get(bad)
    old = Workspace.create(store.base, "CLI topic", datetime(2025, 1, 1))
    write_json(old.script, {"title":"CLI title", "scenes":[{}]})
    discovered = store.get(old.root.name)
    assert discovered.source == "cli" and discovered.status == "interrupted" and discovered.resumable
    assert not old.path("job.json").exists()
    output = old.output_path(tmp_path / "output")
    output.parent.mkdir()
    output.touch()
    assert store.get(old.root.name).status == "succeeded"
    assert store.get(old.root.name).output_file == output.name


@pytest.mark.parametrize("video_format", ["landscape", "vertical", "square", "portrait", "cinema"])
def test_canvas_roundtrips_to_fake_cli(tmp_path, database_engine, video_format):
    store = JobStore(tmp_path, database_engine)
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    job = store.create("Canvas", {**OPTIONS, "format":video_format})
    assert store.get(job.id).options["format"] == video_format
    command = runner.command_for(job)
    assert command[command.index("--format") + 1] == video_format


def test_recovery(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    queued = store.create("queued", OPTIONS)
    running = store.create("running", OPTIONS)
    running.status = "running"
    running.attempts.append({"started_at":"then", "ended_at":None, "exit_code":None})
    store.save(running)
    loaded = JobStore(tmp_path, database_engine)
    loaded.recover()
    assert loaded.get(queued.id).status == "interrupted"
    assert loaded.get(running.id).attempts[-1]["ended_at"]


def test_database_records_are_shared_between_store_instances(tmp_path, database_engine):
    reader = JobStore(tmp_path, database_engine)
    writer = JobStore(tmp_path, database_engine)
    job = writer.create("New managed job", {**OPTIONS,"tts_provider":"elevenlabs","voice":"selected-voice"})
    assert reader.get(job.id).source == "ui"
    assert reader.get(job.id).options["voice"] == "selected-voice"
    job.status = "cancelled"
    writer.save(job)
    assert reader.get(job.id).status == "cancelled"


def test_cli_runs_are_imported_refreshed_and_managed_on_resume(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    finished = Workspace.create(store.base, "Finished CLI")
    write_json(finished.script, {"title":"Finished CLI", "scenes":[{"narration":"Hello"}]})
    write_json(finished.sources, [{"scene_index":1, "provider":"pexels", "video_id":"cli-source",
                                  "page_url":"https://example.test/clip", "author":"Creator",
                                  "keyword":"forest", "file":"clips/scene_01.mp4"}])
    finished.clip(1).touch()
    finished.output_path(tmp_path / "output").parent.mkdir(parents=True, exist_ok=True)
    finished.output_path(tmp_path / "output").touch()

    incomplete = Workspace.create(store.base, "Interrupted CLI")
    write_json(incomplete.script, {"title":"Interrupted CLI", "scenes":[{"narration":"Hello"}]})
    listing = store.list()
    finished_job = next(job for job in listing if job.id == finished.root.name)
    incomplete_job = next(job for job in listing if job.id == incomplete.root.name)
    assert finished_job.status == "succeeded" and finished_job.source == "cli"
    assert incomplete_job.status == "interrupted" and incomplete_job.resumable
    with Session(database_engine) as session:
        rows = session.query(JobRecord).filter(JobRecord.source == "cli").all()
        assert {row.id for row in rows} == {finished.root.name, incomplete.root.name}
        assert session.query(JobSourceRecord).filter_by(job_id=finished.root.name).count() == 1

    runner = JobRunner(store, [sys.executable, str(FAKE)])
    queued = runner.resume(incomplete_job.id)
    assert queued.status == "queued" and queued.source == "ui"
    assert store.get(incomplete_job.id).source == "ui"


def test_pruned_cli_workspace_discovers_as_successfully_complete(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    workspace = Workspace.create(store.base, "Pruned CLI run")
    write_json(workspace.script, {
        "title": "Pruned CLI run",
        "scenes": [{"narration": "Hello", "visual_keyword": "forest"}],
    })
    output = workspace.output_path(tmp_path / "output")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.touch()
    write_json(workspace.path("pruned.json"), {"bytes_freed": 123})
    for folder in ("clips", "audio", "render"):
        shutil.rmtree(workspace.path(folder))

    discovered = store._discover(workspace)

    assert discovered.status == "succeeded"
    assert set(discovered.steps.values()) == {"done"}


def test_job_json_import_is_idempotent_preserves_database_and_files(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    workspace = Workspace.create(store.base, "Import me")
    data = {
        "id":workspace.root.name,
        "topic":"Imported topic",
        "options":OPTIONS,
        "status":"succeeded",
        "steps":dict.fromkeys(("script", "broll", "voiceover", "subtitles", "render"), "done"),
        "attempts":[],
        "error":None,
        "failed_step":None,
        "output_file":"imported.mp4",
        "created_at":"2026-01-02T03:04:05+00:00",
        "updated_at":"2026-01-02T03:05:05+00:00",
        "title":"Imported title",
        "source":"ui",
        "resumable":True,
        "queue_generation":3,
    }
    manifest = workspace.path("job.json")
    write_json(manifest, data)
    original = manifest.read_bytes()
    assert store.import_files() == 1
    assert store.import_files() == 0
    imported = store.get(workspace.root.name)
    assert imported.status == "succeeded" and imported.options == OPTIONS
    imported.status = "failed"
    imported.updated_at = "2026-02-01T00:00:00+00:00"
    store.save(imported)
    assert store.import_files() == 0
    assert store.get(workspace.root.name).status == "failed"
    assert manifest.read_bytes() == original
    assert len(store.list()) == 1


def test_job_json_import_skips_malformed_and_foreign_ids(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    malformed = Workspace.create(store.base, "Malformed")
    malformed.path("job.json").write_text("{invalid", encoding="utf-8")
    foreign = Workspace.create(store.base, "Foreign")
    write_json(foreign.path("job.json"), {"id":"20250101-010101_somewhere-else"})
    assert store.import_files() == 0
    assert store.list() == []


def test_import_files_command_imports_using_configured_store(tmp_path, database_engine, monkeypatch, capsys):
    from app import db

    workspace = Workspace.create(tmp_path / "assets/temp", "CLI import")
    data = {
        "id":workspace.root.name,
        "topic":"CLI import",
        "options":OPTIONS,
        "status":"interrupted",
        "steps":dict.fromkeys(("script", "broll", "voiceover", "subtitles", "render"), "pending"),
        "attempts":[],
        "created_at":"2026-01-02T03:04:05+00:00",
        "updated_at":"2026-01-02T03:04:05+00:00",
    }
    write_json(workspace.path("job.json"), data)
    monkeypatch.setattr(db, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(db, "make_engine", lambda: database_engine)
    monkeypatch.setattr(db, "wait_for_database", lambda engine: None)
    monkeypatch.setattr(db, "upgrade_to_head", lambda engine: None)
    db.main(["import-files"])
    assert capsys.readouterr().out == "Imported 1 job records.\n"


def test_fifo_success_progress_and_original_flags(tmp_path, monkeypatch, database_engine):
    monkeypatch.setenv("FAKE_STEP_DELAY", "0.1")
    store = JobStore(tmp_path, database_engine)
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    first, second = store.create("First", OPTIONS), store.create("Second", OPTIONS)
    runner.enqueue(first)
    runner.enqueue(second)
    assert runner.queue_position(second.id) == 2
    runner.start()
    try:
        wait_for(lambda: store.get(first.id).steps["voiceover"] == "running")
        assert store.get(second.id).status == "queued"
        assert store.get(first.id).steps["script"] == "done"
        wait_for(lambda: store.get(second.id).status == "succeeded")
        a, b = store.get(first.id), store.get(second.id)
        assert a.attempts[0]["ended_at"] <= b.attempts[0]["started_at"]
        assert set(a.steps.values()) == {"done"} and a.output_file.endswith(".mp4")
        credits = store.workspace(a.id).output_path(store.root / "output").with_suffix(".credits.txt")
        assert credits.is_file() and "Local test pattern" in credits.read_text(encoding="utf-8")
        command = runner.command_for(a)
        assert "--no-bgm" in command and command[command.index("--format") + 1] == "vertical"
        assert "--voiceover" in command and "--no-voiceover" not in command
        assert command[command.index("--resolution") + 1] == "1080p"
        selected = store.create("2K", {**OPTIONS, "resolution":"1440p"})
        command = runner.command_for(selected)
        assert command[command.index("--resolution") + 1] == "1440p"
        assert command[command.index("--fps") + 1] == "30"
        (tmp_path / ".env").write_text(
            "FRAME_RATE=60\nVOICEOVER_ENABLED=false\n", encoding="utf-8"
        )
        legacy = store.create("Legacy", OPTIONS)
        legacy_command = runner.command_for(legacy)
        assert legacy_command[legacy_command.index("--fps") + 1] == "30"
        assert "--voiceover" in legacy_command
        smooth = store.create("Smooth", {**OPTIONS, "frame_rate":60})
        assert runner.command_for(smooth)[runner.command_for(smooth).index("--fps") + 1] == "60"
        (tmp_path / ".env").unlink()
        with pytest.raises(ValueError, match="Cannot resume"):
            runner.resume(first.id)
        random = store.create("random", {**OPTIONS, "bgm":"random"})
        assert "--random-bgm" in runner.command_for(random) and "--no-bgm" not in runner.command_for(random)
        music = tmp_path / "assets/bgm"
        music.mkdir(parents=True)
        (music / "song.mp3").touch()
        explicit = store.create("music", {**OPTIONS, "bgm":"song.mp3"})
        assert runner.command_for(explicit)[-1] == str((music / "song.mp3").resolve())
        silent = store.create("Silent", {
            **OPTIONS, "voiceover_enabled":False, "subtitles_enabled":False,
        })
        silent_command = runner.command_for(silent)
        assert "--no-voiceover" in silent_command and "--voiceover" not in silent_command
        assert "--no-subtitles" in silent_command
    finally:
        runner.close()


def test_failure_redaction_and_resume_skips(tmp_path, monkeypatch, database_engine):
    secret = "private-runner-test-token"
    Settings(deepseek_api_key=secret)
    monkeypatch.setenv("FAKE_FAIL_STEP", "render")
    monkeypatch.setenv("FAKE_ERROR_TEXT", secret)
    store = JobStore(tmp_path, database_engine)
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    job = store.create("Failure", OPTIONS)
    runner.enqueue(job)
    runner.start()
    try:
        wait_for(lambda: store.get(job.id).status == "failed" and job.id not in runner.processes)
        failed = store.get(job.id)
        assert failed.failed_step == "render" and failed.steps["render"] == "failed"
        assert secret not in json.dumps(failed.public())
        ws = store.workspace(job.id)
        assert secret not in ws.path("job.log").read_text()
        with Session(database_engine) as session:
            stored = session.get(JobRecord, job.id)
            assert stored is not None and secret not in str(stored.error)
        monkeypatch.delenv("FAKE_FAIL_STEP")
        (tmp_path / ".env").write_text("VOICEOVER_ENABLED=false\n", encoding="utf-8")
        assert "--voiceover" in runner.command_for(failed)
        runner.resume(job.id)
        wait_for(lambda: store.get(job.id).status == "succeeded")
        resumed = store.get(job.id)
        assert all(resumed.steps[s] == "skipped" for s in ("script", "broll", "voiceover", "subtitles"))
        assert resumed.options == OPTIONS and len(resumed.attempts) == 2
    finally:
        runner.close()


def test_silent_worker_marks_speech_stages_skipped(tmp_path, monkeypatch, database_engine):
    monkeypatch.setenv("FAKE_STEP_DELAY", "0.01")
    store = JobStore(tmp_path, database_engine)
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    job = store.create("Silent job", {
        **OPTIONS, "voiceover_enabled":False, "subtitles_enabled":False,
    })
    runner.enqueue(job)
    runner.start()
    try:
        wait_for(lambda: store.get(job.id).status == "succeeded")
        done = store.get(job.id)
        workspace = store.workspace(job.id)
        assert done.steps["voiceover"] == "skipped"
        assert done.steps["subtitles"] == "skipped"
        assert not workspace.voiceover.exists()
        assert workspace.timing_mode_path.read_text(encoding="utf-8").strip() == "generated"
    finally:
        runner.close()


def process_alive(pid):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            exit_code = wintypes.DWORD()
            kernel.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            return exit_code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def test_cancel_kills_tree_then_next_job_starts_and_cancelled_can_resume(tmp_path, monkeypatch, database_engine):
    monkeypatch.setenv("FAKE_STEP_DELAY", "30")
    monkeypatch.setenv("FAKE_SPAWN_CHILD", "1")
    store = JobStore(tmp_path, database_engine)
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    first, second = store.create("slow", OPTIONS), store.create("next", OPTIONS)
    runner.enqueue(first)
    runner.enqueue(second)
    runner.start()
    try:
        pid_file = store.workspace(first.id).path("grandchild.pid")
        wait_for(pid_file.is_file)
        child_pid = int(pid_file.read_text())
        assert process_alive(child_pid)
        monkeypatch.setenv("FAKE_STEP_DELAY", "0.01")
        monkeypatch.delenv("FAKE_SPAWN_CHILD")
        started = time.monotonic()
        assert runner.cancel(first.id).status == "cancelled"
        wait_for(lambda: first.id not in runner.processes)
        assert time.monotonic() - started < 10
        assert not process_alive(child_pid)
        wait_for(lambda: store.get(second.id).status == "succeeded")
        runner.resume(first.id)
        wait_for(lambda: store.get(first.id).status == "succeeded")
    finally:
        runner.close()


def test_cancel_queued_and_resume_goes_to_back(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    runner = JobRunner(store, [sys.executable, str(FAKE)])
    a, b = store.create("a", OPTIONS), store.create("b", OPTIONS)
    runner.enqueue(a)
    runner.enqueue(b)
    runner.cancel(a.id)
    assert runner.queue_position(a.id) is None
    runner.resume(a.id)
    assert runner.queue_position(b.id) == 1 and runner.queue_position(a.id) == 2


def test_interrupted_resumes_and_app_recovers_on_start(tmp_path, database_engine):
    from fastapi.testclient import TestClient
    from app.main import create_app
    store = JobStore(tmp_path, database_engine)
    job = store.create("interrupted", OPTIONS)
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)) as client:
        assert client.app.state.store.get(job.id).status == "interrupted"
        assert client.app.state.runner.resume(job.id).status == "queued"


def test_cli_workspace_reports_install_frame_rate(tmp_path, database_engine):
    (tmp_path / ".env").write_text("FRAME_RATE=25\n", encoding="utf-8")
    store = JobStore(tmp_path, database_engine)
    old = Workspace.create(store.base, "CLI topic", datetime(2025, 1, 1))
    write_json(old.script, {"title":"CLI title", "scenes":[{}]})
    assert store.get(old.root.name).options["frame_rate"] == 25
