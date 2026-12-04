"""Unit tests for pipeline.workspace."""

from __future__ import annotations

from datetime import datetime
import pytest

from pipeline.config import Settings
from pipeline.render import render_fingerprint
from pipeline.workspace import Workspace, atomic_output, atomic_write, read_json, slugify, write_json


def test_slugify_and_workspace_layout(tmp_path):
    assert slugify("How Volcanoes Form!!") == "how-volcanoes-form"
    assert slugify("   ") == ""  # Workspace.create falls back to a unique run id

    now = datetime(2026, 12, 1, 15, 30, 0)
    ws = Workspace.create(tmp_path, "How Volcanoes Form!", now=now)
    assert ws.root == tmp_path / "20261201-153000_how-volcanoes-form"
    assert ws.path("clips").is_dir()
    assert ws.path("audio").is_dir()
    assert ws.path("render").is_dir()

    ws2 = Workspace.create(tmp_path, "How Volcanoes Form!", now=now)
    assert ws2.root == tmp_path / "20261201-153000_how-volcanoes-form_2"


def test_atomic_write_and_done_checks(tmp_path):
    ws = Workspace.create(tmp_path, "Topic", now=datetime(2026, 1, 1, 10, 0, 0))
    assert not ws.done("script")
    assert not ws.done("broll")
    assert not ws.done("voiceover")
    assert not ws.done("subtitles")

    target = tmp_path / "sample.txt"
    with pytest.raises(RuntimeError):
        with atomic_output(target) as tmp:
            tmp.write_text("partial", encoding="utf-8")
            raise RuntimeError("boom")
    assert not target.exists()
    assert not list(tmp_path.glob("*.tmp*"))

    write_json(
        ws.script,
        {
            "title": "My Topic",
            "scenes": [
                {"narration": "One", "visual_keyword": "sky"},
                {"narration": "Two", "visual_keyword": "sea"},
            ],
        },
    )
    assert read_json(ws.script)["title"] == "My Topic"
    assert ws.done("script")
    assert not ws.done("broll")

    write_json(ws.sources, [{"scene_index": 1}, {"scene_index": 2}])
    ws.clip(1).write_bytes(b"mp4")
    assert not ws.done("broll")
    ws.clip(2).write_bytes(b"mp4")
    assert ws.done("broll")

    ws.audio(1).write_bytes(b"mp3")
    ws.audio(2).write_bytes(b"mp3")
    ws.voiceover.write_bytes(b"wav")
    write_json(ws.durations, [2.0, 3.0])
    assert ws.done("voiceover")
    ws.set_timing_mode("generated")
    assert not ws.done("voiceover")
    ws.set_timing_mode("measured")
    assert ws.done("voiceover")

    atomic_write(ws.subtitles, "1\n00:00:00,000 --> 00:00:01,000\nHi\n")
    assert ws.done("subtitles")

    out_dir = tmp_path / "output"
    out_dir.mkdir()
    assert not ws.done("render", out_dir)
    out_file = ws.output_path(out_dir)
    assert out_file.name == "20260101-100000_topic_my-topic.mp4"
    out_file.touch()
    assert ws.done("render", out_dir)
    narrated = render_fingerprint(Settings())
    silent = render_fingerprint(Settings(voiceover_enabled=False))
    assert not ws.done("render", out_dir, narrated)
    ws.output_srt(out_dir).touch()
    assert ws.done("render", out_dir, narrated)
    assert not ws.done("render", out_dir, silent)
    ws.set_render_fingerprint(silent)
    assert ws.done("render", out_dir, silent)
    assert not ws.done(
        "render",
        out_dir,
        render_fingerprint(Settings(voiceover_enabled=False, target_duration=30)),
    )


def test_pruned_workspace_is_complete_only_while_final_video_exists(tmp_path):
    ws = Workspace.create(
        tmp_path / "assets/temp",
        "Pruned run",
        now=datetime(2026, 1, 1, 10, 0, 0),
    )
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    video = ws.output_path(output_dir)
    video.touch()
    write_json(ws.path("pruned.json"), {"bytes_freed": 123})

    assert all(ws.done(step, output_dir) for step in ("script", "broll", "voiceover", "subtitles", "render"))
    assert all(ws.done(step) for step in ("script", "broll", "voiceover", "subtitles"))
    assert not ws.done("render")
    assert not ws.done("render", output_dir, render_fingerprint(Settings(voiceover_enabled=False)))
    ws.set_timing_mode("generated")
    assert not ws.done("voiceover", output_dir)

    video.unlink()
    assert not any(ws.done(step, output_dir) for step in ("script", "broll", "voiceover", "subtitles", "render"))


def test_output_path_finds_video_rendered_with_legacy_name(tmp_path):
    ws = Workspace.create(tmp_path / "temp", "Old Run", now=datetime(2026, 1, 2, 3, 4, 5))
    write_json(ws.script, {"title": "Old Title", "scenes": [{"narration": "x"}]})
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    assert ws.output_path(out_dir).name == "20260102-030405_old-run_old-title.mp4"
    legacy = out_dir / "20260102-030405_old-title.mp4"
    legacy.write_bytes(b"mp4")
    assert ws.output_path(out_dir) == legacy


def test_broll_requires_recorded_fill_clips(tmp_path):
    ws = Workspace.create(tmp_path, "fill")
    write_json(ws.script, {"title": "Fill", "scenes": [{"narration": "a", "visual_keyword": "b"}]})
    ws.clip(1).write_bytes(b"video")
    write_json(ws.sources, [{"scene_index": 1, "provider": "pexels", "video_id": "1"}])
    assert ws.done("broll")  # legacy record without a fill
    write_json(ws.sources, [{"scene_index": 1, "provider": "pexels", "video_id": "1",
                             "fill": {"provider": "pexels", "video_id": "2"}}])
    assert not ws.done("broll")
    ws.path("clips/fill_01.mp4").write_bytes(b"video")
    assert ws.done("broll")
