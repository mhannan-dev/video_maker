"""Quality report parsing and rules, using FFmpeg log samples (no FFmpeg needed)."""
import pytest

from pipeline import qa
from pipeline.workspace import Workspace, read_json, write_json

STDERR = """
[blackdetect @ 0000] black_start:12 black_end:13.2 black_duration:1.2
[blackdetect @ 0000] black_start:20 black_end:20.2 black_duration:0.2
[freezedetect @ 0000] lavfi.freezedetect.freeze_start: 4
[freezedetect @ 0000] lavfi.freezedetect.freeze_duration: 4
[freezedetect @ 0000] lavfi.freezedetect.freeze_end: 8
[freezedetect @ 0000] lavfi.freezedetect.freeze_start: 25
[silencedetect @ 0000] silence_start: 20
[silencedetect @ 0000] silence_end: 23 | silence_duration: 3
[silencedetect @ 0000] silence_start: 29.5
[Parsed_ebur128_1 @ 0000] t: 1.0 TARGET:-23 LUFS M: -20.1 S:-120.7 I: -19.0 LUFS LRA: 0.0 LU
[Parsed_ebur128_1 @ 0000] Summary:

  Integrated loudness:
    I:         -23.0 LUFS
    Threshold: -33.0 LUFS

  True peak:
    Peak:       -0.4 dBFS
"""
CLEAN = """
[Parsed_ebur128_1 @ 0000] Summary:
  Integrated loudness:
    I:         -14.2 LUFS
  True peak:
    Peak:       -1.5 dBFS
"""


def ids(checks, ok=False):
    return [check["id"] for check in checks if check["ok"] is ok]


def test_parsers():
    assert qa.parse_black(STDERR) == [(12.0, 13.2), (20.0, 20.2)]
    assert qa.parse_freeze(STDERR, 30) == [(4.0, 8.0), (25.0, 30)]
    assert qa.parse_silence(STDERR, 30) == [(20.0, 23.0), (29.5, 30)]
    assert qa.parse_loudness(STDERR) == (-23.0, -0.4)  # summary values, not the running ones
    assert qa.parse_loudness("no audio") == (None, None)
    srt = "1\n00:00:01,000 --> 00:00:02,500\nHi\n\n2\n00:00:02,400 --> 00:00:31,000\nThere\n"
    assert qa.parse_srt(srt) == [(1.0, 2.5), (2.4, 31.0)]


def test_all_warning_rules():
    plans = [{"scene": 1, "duration": 10, "hold_seconds": 0, "still": False},
             {"scene": 2, "duration": 20, "hold_seconds": 1.5, "still": False}]
    checks = qa.build_checks(STDERR, 31.0, 30.0, True, True, plans, [(1.0, 2.5), (2.4, 31.2)])
    warnings = [check for check in checks if not check["ok"]]
    assert ids(checks) == ["duration", "black_frames", "frozen_frames", "frozen_frames", "silence",
                           "loudness", "true_peak", "caption_timing", "caption_timing", "held_scene"]
    duration = warnings[0]
    assert duration["details"] == {"value": 31.0, "expected": 30.0, "limit": 0.25}
    assert warnings[1]["details"] == {"start": 12.0, "end": 13.2}  # the 0.2 s black flash is ignored
    assert "Too quiet: -23.0 LUFS" in next(c["message"] for c in warnings if c["id"] == "loudness")
    # Silence after the narration ends is not a warning; silence during it is.
    assert [c["details"] for c in warnings if c["id"] == "silence"] == [{"start": 20.0, "end": 23.0}]
    assert next(c for c in warnings if c["id"] == "held_scene")["details"] == {"scene": 2.0, "value": 1.5}
    assert "Caption 1 overlaps" in warnings[7]["message"] and "Caption 2 ends after" in warnings[8]["message"]


def test_planned_holds_and_stills_are_not_frozen():
    plans = [{"scene": 1, "duration": 3, "hold_seconds": 0, "still": False},
             {"scene": 2, "duration": 6, "hold_seconds": 0, "still": True},   # 3–9 s photo/card
             {"scene": 3, "duration": 21, "hold_seconds": 5, "still": False}]  # held 25–30 s
    checks = qa.build_checks(STDERR, 30.0, 30.0, False, False, plans, None)
    assert "frozen_frames" not in ids(checks)
    assert "frozen_frames" in ids(checks, ok=True)
    assert "held_scene" in ids(checks)  # the hold itself is still reported once


def test_silent_video_has_no_audio_checks():
    checks = qa.build_checks("", 30.0, 30.0, False, False, [], None)
    assert {check["id"] for check in checks} == {"duration", "black_frames", "frozen_frames"}
    assert all(check["ok"] for check in checks)


def test_clean_video_passes(tmp_path, monkeypatch):
    ws = Workspace.create(tmp_path, "qa")
    ws.path("render").mkdir(exist_ok=True)
    write_json(ws.path("render/fill_plan.json"), [{"scene": 1, "duration": 30, "hold_seconds": 0, "still": False}])
    monkeypatch.setattr(qa, "probe_duration", lambda path: 30.1)
    monkeypatch.setattr(qa, "run_analysis", lambda video, has_audio: CLEAN)
    report = qa.run_quality_checks(ws, tmp_path / "video.mp4", 30, has_audio=True, narration=True)
    assert report["status"] == "passed" and read_json(ws.path("qa.json")) == report
    assert qa.public_report(report) == report


def test_analysis_error_is_unavailable_not_fatal(tmp_path, monkeypatch, caplog):
    ws = Workspace.create(tmp_path, "qa")
    monkeypatch.setattr(qa, "probe_duration", lambda path: 30.0)
    monkeypatch.setattr(qa, "run_analysis", lambda video, has_audio: (_ for _ in ()).throw(RuntimeError("C:\\secret")))
    report = qa.run_quality_checks(ws, tmp_path / "video.mp4", 30, has_audio=True, narration=True)
    assert report["status"] == "unavailable" and report["reason"] == "Quality analysis failed"
    assert report["checks"] == [] and "secret" not in str(read_json(ws.path("qa.json")))
    assert "Quality checks unavailable" in caplog.text


def test_analysis_command_skips_audio_filters_for_silent_video():
    assert "-af" not in qa.analysis_command("v.mp4", False)
    assert "ebur128=peak=true" in " ".join(qa.analysis_command("v.mp4", True))


@pytest.mark.parametrize("bad", [None, [], {"version": 2}, {"version": 1, "status": "odd", "created_at": "x"}])
def test_public_report_rejects_invalid(bad):
    assert qa.public_report(bad) is None


def test_public_report_strips_unknown_data():
    stored = {"version": 1, "status": "warnings", "created_at": "2026-12-04T10:00:00+00:00", "path": "C:\\x",
              "checks": [{"id": "black_frames", "ok": False, "message": "Black", "raw": "stderr",
                          "details": {"start": 1, "end": 2, "file": "C:\\x", "scene": "3"}},
                         {"id": "unknown", "ok": False, "message": "x"}]}
    assert qa.public_report(stored) == {"version": 1, "status": "warnings", "created_at": "2026-12-04T10:00:00+00:00",
                                        "checks": [{"id": "black_frames", "ok": False, "message": "Black",
                                                    "details": {"start": 1, "end": 2}}]}
