import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from pipeline import broll, cli, dedupe, scene_fill
from pipeline.config import Settings
from pipeline.workspace import Workspace


def frame(rows):
    data = bytearray()
    for row in rows:
        data.extend(row)
    return bytes(data)


INCREASING = frame([[0, 1, 2, 3, 4, 5, 6, 7, 8]] * 8)
DECREASING = frame([[8, 7, 6, 5, 4, 3, 2, 1, 0]] * 8)
MIXED = frame([[0, 8, 1, 7, 2, 6, 3, 5, 4]] * 8)
SIG = {"v": 1, "hashes": ["0" * 16] * 3}


def test_dhash_uses_left_to_right_adjacent_pixels():
    assert dedupe.dhash(INCREASING) == "0000000000000000"
    assert dedupe.dhash(DECREASING) == "ffffffffffffffff"
    assert dedupe.dhash(MIXED) == "5555555555555555"


def test_signature_round_trip_and_validation():
    signature = dedupe.signature_from_frames([INCREASING, DECREASING, MIXED])
    # These synthetic frames span only 9 grey levels, so all three are marked low-detail.
    assert signature == {"v": 1, "hashes": ["0000000000000000", "ffffffffffffffff",
                                            "5555555555555555"], "low": [0, 1, 2]}
    assert dedupe.valid_signature(signature)
    assert not dedupe.valid_signature({"v": 2, "hashes": signature["hashes"]})
    assert not dedupe.valid_signature({"v": 1, "hashes": ["abc"]})
    with pytest.raises(dedupe.DedupeError):
        dedupe.signature_from_frames([INCREASING])
    with pytest.raises(dedupe.DedupeError):
        dedupe.dhash(b"short")


def detailed(seed):
    """A deterministic high-contrast 9x8 frame whose dHash has plenty of set and unset bits."""
    value, data = seed, bytearray()
    for _ in range(72):
        value = (value * 1103515245 + 12345) % 2**31
        data.append(value % 256)
    return bytes(data)


A, B, C = detailed(1), detailed(2), detailed(3)


def test_matches_identical_trimmed_and_different_signatures():
    left = dedupe.signature_from_frames([A, B, C])
    assert "low" not in left and all(dedupe.informative(left, index) for index in range(3))
    trimmed = {"v": 1, "hashes": [dedupe.dhash(B), dedupe.dhash(C), dedupe.dhash(detailed(4))]}
    different = {"v": 1, "hashes": [dedupe.dhash(A), dedupe.dhash(detailed(5)), dedupe.dhash(detailed(6))]}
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


def test_attach_fill_rejects_duplicate_then_uses_the_next_candidate(monkeypatch, tmp_path):
    workspace = Workspace.create(tmp_path, "fill")
    main = broll.Clip("pexels", "1", "https://example/1", "A", "ocean",
                      "https://example/1.mp4", 1920, 1080, duration=2)
    first = broll.Clip("pexels", "2", "https://example/2", "A", "ocean",
                       "https://example/2.mp4", 1920, 1080)
    second = broll.Clip("pexels", "3", "https://example/3", "A", "ocean",
                        "https://example/3.mp4", 1920, 1080)
    history_signature = {"v": 1, "hashes": ["a" * 16, "b" * 16, "c" * 16]}
    second_signature = {"v": 1, "hashes": ["d" * 16, "e" * 16, "f" * 16]}

    monkeypatch.setattr(scene_fill, "clip_info", lambda path: (2.0, 1920, 1080))
    monkeypatch.setattr(scene_fill, "probe",
                        lambda path: {"streams": [{"codec_type": "video"}]})
    monkeypatch.setattr(broll, "fetch_visual",
                        lambda clip, target: target.write_bytes(clip.video_id.encode()))
    monkeypatch.setattr(dedupe, "signature_for", lambda target, duration=None:
                        history_signature if target.read_bytes() == b"2" else second_signature)
    session = dedupe.DedupeSession(dedupe.History([
        {"provider": "old", "video_id": "old", "used_at": 10,
         "signature": history_signature}]))
    rejected = []
    record = {}

    scene_fill.attach_fill(record, main, {"narration": " ".join(["word"] * 15),
                                         "visual_keyword": "ocean"},
                           {"scenes": [{"narration": " ".join(["word"] * 15)}]}, 1,
                           Settings(language="en", pexels_api_key="p"), workspace, set(),
                           ranked=[first, second], dedupe=session, rejected=rejected)

    assert record["fill"]["video_id"] == "3"
    assert record["fill"]["signature"] == second_signature
    assert rejected[0].visual is first


def test_cli_history_flag_reads_history_and_warns_on_invalid_file(monkeypatch, tmp_path, caplog):
    valid = tmp_path / "history.json"
    valid.write_text(json.dumps({"v": 1, "items": [
        {"provider": "pexels", "video_id": "1", "used_at": 10}]}))
    run = SimpleNamespace(call_count=0)
    calls = []

    def fake_run(*args, **kwargs):
        calls.append(kwargs)
        return 0

    monkeypatch.setattr(cli, "run_pipeline", fake_run)
    assert cli.main(["topic", "--history", str(valid)], project_root=tmp_path) == 0
    assert calls[0]["history"].items[0]["video_id"] == "1"

    missing = tmp_path / "missing.json"
    assert cli.main(["topic", "--history", str(missing)], project_root=tmp_path) == 0
    assert calls[1]["history"].items == []

    invalid = tmp_path / "invalid.json"
    invalid.write_text("{", encoding="utf-8")
    assert cli.main(["topic", "--history", str(invalid)], project_root=tmp_path) == 0
    assert "history" not in calls[2]
    assert "Ignoring media history file" in caplog.text


@pytest.mark.integration
def test_photo_signature_reads_a_still_image(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg is not installed")
    photo = tmp_path / "p.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360",
                    "-frames:v", "1", str(photo)], check=True)
    signature = dedupe.signature_for_image(photo)
    assert dedupe.valid_signature(signature)
    assert dedupe.matches(signature, signature)
    with pytest.raises(dedupe.DedupeError):
        dedupe.signature_for_image(tmp_path / "missing.jpg")


def test_photo_scene_uses_the_image_signature(monkeypatch, tmp_path):
    workspace = Workspace.create(tmp_path, "photo")
    workspace.photo(1).parent.mkdir(parents=True, exist_ok=True)
    workspace.photo(1).write_bytes(b"jpg")
    seen = []
    monkeypatch.setattr(dedupe, "signature_for", lambda path: (_ for _ in ()).throw(AssertionError("video path")))
    monkeypatch.setattr(dedupe, "signature_for_image", lambda path: seen.append(path) or SIG)
    clip = broll.Visual("wikimedia", "1", "", "", "sky", "https://example.com/1.jpg", 1920, 1080, kind="photo")
    broll._remember_clip_signature(clip, workspace, 1, dedupe.DedupeSession(), [])
    assert seen == [workspace.photo(1)] and clip.signature == SIG


def flat(level):
    return bytes([level] * 72)


def test_low_detail_frames_never_make_a_match():
    fog = dedupe.signature_from_frames([flat(200), flat(205), flat(198)])
    night = dedupe.signature_from_frames([flat(10), flat(12), flat(8)])
    assert fog["low"] == [0, 1, 2] and night["low"] == [0, 1, 2]
    assert not dedupe.matches(fog, night)
    assert not dedupe.matches(fog, fog), "an all-fog clip is judged by provider ID only"


def test_detailed_frames_still_match_when_others_are_low_detail():
    left = dedupe.signature_from_frames([A, B, flat(0)])
    right = dedupe.signature_from_frames([A, B, flat(250)])
    assert left["low"] == [2]
    assert dedupe.matches(left, right)
    one_detail = dedupe.signature_from_frames([A, flat(0), flat(0)])
    assert not dedupe.matches(one_detail, dedupe.signature_from_frames([A, flat(90), flat(90)]))


def test_hash_only_low_detail_frames_from_history_are_ignored():
    # History rows written before the "low" field still skip near-empty hashes.
    legacy = {"v": 1, "hashes": ["0000000000000000", "0000000000000001", "ffffffffffffffff"]}
    assert not dedupe.informative(legacy, 0) and not dedupe.informative(legacy, 2)
    assert not dedupe.matches(legacy, legacy)


def test_dark_frame_with_one_bright_spot_is_low_detail():
    # Real Pexels night/fog clips (29615708, 29725268) gave mostly-zero hashes from frames like
    # this: dark everywhere except one street light, so unrelated clips matched on looks.
    dark = bytearray([20] * 72)
    dark[40:43] = bytes([200, 230, 200])
    assert dedupe.low_detail(bytes(dark))
    assert not dedupe.low_detail(A)
    one_light = dedupe.signature_from_frames([bytes(dark)] * 3)
    other_light = bytearray([30] * 72); other_light[10:12] = bytes([250, 250])
    assert not dedupe.matches(one_light, dedupe.signature_from_frames([bytes(other_light)] * 3))
