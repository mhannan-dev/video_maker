import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline import broll, dedupe
from pipeline.config import Settings


def frame(rows):
    data = bytearray()
    for row in rows:
        data.extend(row)
    return bytes(data)


INCREASING = frame([[0, 1, 2, 3, 4, 5, 6, 7, 8]] * 8)
DECREASING = frame([[8, 7, 6, 5, 4, 3, 2, 1, 0]] * 8)
MIXED = frame([[0, 8, 1, 7, 2, 6, 3, 5, 4]] * 8)


def test_dhash_uses_left_to_right_adjacent_pixels():
    assert dedupe.dhash(INCREASING) == "0000000000000000"
    assert dedupe.dhash(DECREASING) == "ffffffffffffffff"
    assert dedupe.dhash(MIXED) == "5555555555555555"


def test_signature_round_trip_and_validation():
    signature = dedupe.signature_from_frames([INCREASING, DECREASING, MIXED])
    assert signature == {"v": 1, "hashes": ["0000000000000000", "ffffffffffffffff",
                                            "5555555555555555"]}
    assert dedupe.valid_signature(signature)
    assert not dedupe.valid_signature({"v": 2, "hashes": signature["hashes"]})
    assert not dedupe.valid_signature({"v": 1, "hashes": ["abc"]})
    with pytest.raises(dedupe.DedupeError):
        dedupe.signature_from_frames([INCREASING])
    with pytest.raises(dedupe.DedupeError):
        dedupe.dhash(b"short")


def test_matches_identical_trimmed_and_different_signatures():
    left = {"v": 1, "hashes": [dedupe.dhash(INCREASING), dedupe.dhash(DECREASING),
                               dedupe.dhash(MIXED)]}
    trimmed = {"v": 1, "hashes": [dedupe.dhash(DECREASING), dedupe.dhash(MIXED),
                                  "ffffffffffffffff"]}
    different = {"v": 1, "hashes": [dedupe.dhash(INCREASING), "0000000000000000",
                                    "0000000000000000"]}
    assert dedupe.matches(left, left)
    assert dedupe.matches(left, trimmed)
    assert not dedupe.matches(left, different)
    assert not dedupe.matches(left, None)


def test_signature_for_samples_three_positions_through_one_ffmpeg(monkeypatch):
    calls = []
    frames = INCREASING + DECREASING + MIXED

    def run(command, capture_output, check):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout=frames, stderr=b"")

    monkeypatch.setattr(dedupe, "probe_duration", lambda path: 10.0)
    monkeypatch.setattr(dedupe.subprocess, "run", run)
    signature = dedupe.signature_for("clip.mp4")

    assert signature == dedupe.signature_from_frames([INCREASING, DECREASING, MIXED])
    command = calls[0]
    assert command[:4] == ["ffmpeg", "-y", "-loglevel", "error"]
    assert command.count("-ss") == 3
    assert ["-ss", "1.500000"] == command[4:6]
    assert command[-2:] == ["rawvideo", "pipe:1"]
    assert "scale=9:8,format=gray" in command[command.index("-filter_complex") + 1]


def test_signature_for_rejects_unreadable_clips(monkeypatch):
    monkeypatch.setattr(dedupe, "probe_duration", lambda path: 10.0)
    monkeypatch.setattr(dedupe.subprocess, "run",
                        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=b"", stderr=b"no"))
    with pytest.raises(dedupe.DedupeError):
        dedupe.signature_for("clip.mp4")

    monkeypatch.setattr(dedupe, "probe_duration", lambda path: 0)
    with pytest.raises(dedupe.DedupeError):
        dedupe.signature_for("clip.mp4")


def test_read_history_missing_valid_and_invalid(tmp_path):
    missing = dedupe.read_history(tmp_path / "missing.json")
    assert missing.items == []

    valid = tmp_path / "history.json"
    valid.write_text(json.dumps({"v": 1, "items": [
        {"provider": "pexels", "video_id": "1", "used_at": 4,
         "signature": {"v": 1, "hashes": ["a" * 16, "b" * 16, "c" * 16]}},
        {"provider": "", "video_id": "skip"},
        "junk",
    ]}))
    history = dedupe.read_history(valid)
    assert history.items == [{"provider": "pexels", "video_id": "1",
                              "signature": {"v": 1, "hashes": ["a" * 16, "b" * 16, "c" * 16]},
                              "used_at": 4.0}]

    for payload in ("{", json.dumps({"v": 2, "items": []}), json.dumps({"v": 1})):
        valid.write_text(payload)
        with pytest.raises(dedupe.HistoryError):
            dedupe.read_history(valid)


def test_session_combines_job_and_history_and_tracks_last_use():
    signature = {"v": 1, "hashes": ["a" * 16, "b" * 16, "c" * 16]}
    history = dedupe.History([{"provider": "pexels", "video_id": "1", "used_at": 3,
                               "signature": signature}])
    session = dedupe.DedupeSession(history)
    assert session.identity_last_used("pexels", "1") == 3
    assert session.signature_last_used(signature) == 3
    assert not session.duplicate_last_used({"v": 1, "hashes": ["0" * 16] * 3})
    session.remember("pixabay", "2", signature)
    assert session.signature_last_used(signature) > 3


def test_source_scene_uses_history_then_reuses_least_recent_candidate(monkeypatch):
    settings = Settings()
    old = broll.Visual("pexels", "1", "https://example/1", "A", "ocean", "https://example/1.mp4",
                       1920, 1080)
    new = broll.Visual("pexels", "2", "https://example/2", "A", "ocean", "https://example/2.mp4",
                       1920, 1080)
    monkeypatch.setattr(broll, "_scene_providers",
                        lambda settings, kind: [("key", lambda query, key, settings: [old, new])])
    session = dedupe.DedupeSession(dedupe.History([
        {"provider": "pexels", "video_id": "1", "used_at": 100},
        {"provider": "pexels", "video_id": "2", "used_at": 50},
    ]))
    rejected = []

    visual = broll.source_scene({"visual_keyword": "ocean"}, 1, settings, set(),
                                dedupe=session, rejected=rejected)
    assert visual.repeated and visual.video_id == "2"
    assert [(item.visual.provider, item.visual.video_id, item.last_used)
            for item in rejected] == [("pexels", "1", 100.0), ("pexels", "2", 50.0)]


def test_signature_is_stored_and_duplicate_is_rejected(monkeypatch, tmp_path):
    clip = broll.Visual("pexels", "1", "https://example/1", "A", "ocean",
                        "https://example/1.mp4", 1920, 1080)
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"video")
    workspace = SimpleNamespace(clip=lambda index: path, photo=lambda index: path)
    signature = {"v": 1, "hashes": ["a" * 16, "b" * 16, "c" * 16]}
    monkeypatch.setattr(dedupe, "signature_for", lambda target, duration=None: signature)
    session = dedupe.DedupeSession()
    rejected = []

    broll._remember_clip_signature(clip, workspace, 1, session, rejected)
    assert clip.signature == signature
    assert session.signature_last_used(signature) > 0

    duplicate = broll.Visual("pixabay", "2", "https://example/2", "B", "ocean",
                             "https://example/2.mp4", 1920, 1080)
    with pytest.raises(ValueError):
        broll._remember_clip_signature(duplicate, workspace, 1, session, rejected)
    assert rejected[0].visual is duplicate


def test_repeated_candidate_may_publish_the_same_signature(monkeypatch, tmp_path):
    clip = broll.Visual("pexels", "1", "https://example/1", "A", "ocean",
                        "https://example/1.mp4", 1920, 1080)
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"video")
    workspace = SimpleNamespace(clip=lambda index: path, photo=lambda index: path)
    signature = {"v": 1, "hashes": ["a" * 16, "b" * 16, "c" * 16]}
    monkeypatch.setattr(dedupe, "signature_for", lambda target, duration=None: signature)
    session = dedupe.DedupeSession(dedupe.History([
        {"provider": "pexels", "video_id": "1", "used_at": 1, "signature": signature}]))
    clip.repeated = True

    broll._remember_clip_signature(clip, workspace, 1, session, [])
    assert clip.signature == signature
    assert session.signature_last_used(signature) > 1
