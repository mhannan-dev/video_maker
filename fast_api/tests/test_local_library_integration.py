"""End-to-end local footage sourcing without stock credentials."""
import json

import pytest

pytestmark = pytest.mark.integration


def test_renders_all_scenes_from_local_library_without_stock_keys(tmp_path, monkeypatch):
    from pipeline import config, local_library, paths
    from pipeline.config import Settings
    from pipeline.media import ffmpeg_available, ffprobe_available, probe, run_ffmpeg
    from pipeline.render import render_video
    from pipeline.broll import source_broll
    from pipeline.media_credits import write_media_credits
    from pipeline.workspace import Workspace, write_json

    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")

    root = tmp_path / "project"
    assets = root / "assets"
    folder = assets / "free-stock-video"
    folder.mkdir(parents=True)
    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    monkeypatch.setattr(local_library, "PROJECT_ROOT", root)
    monkeypatch.setattr(paths, "PROJECT_ROOT", root)
    from pipeline import broll as _broll
    for _name in ("search_commons", "search_archive", "search_commons_photos", "search_archive_photos"):
        monkeypatch.setattr(_broll, _name, lambda *args, **kwargs: [])

    rows = []
    for index, (title, query, color) in enumerate((
        ("Cargo ship at container port", "cargo ship port", "testsrc2"),
        ("Banking office teamwork", "banking office", "mandelbrot"),
    ), 1):
        filename = f"manual-{index}.mp4"
        run_ffmpeg(["-f", "lavfi", "-i", f"{color}=size=1280x720:rate=25",
                    "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(folder / filename)])
        rows.append({"filename": filename, "title": title, "query": query, "provider": "local",
                     "id": f"manual-{index}", "license": "CC0 1.0", "width": 1280, "height": 720})
    (folder / "library.json").write_text(json.dumps(rows), encoding="utf-8")

    settings = Settings(target_duration=5, output_resolution="720p", frame_rate=25,
        voiceover_enabled=False, subtitles_enabled=False, bgm_disabled=True,
        fallback_photos=False, fallback_cards=False, local_footage_dir="assets")
    script = {"title": "Local footage check", "scenes": [
        {"narration": "Cargo ships carry goods through container ports.",
         "visual_keyword": "cargo ship port"},
        {"narration": "Bank teams help businesses move money.",
         "visual_keyword": "banking office"},
    ]}
    workspace = Workspace.create(assets / "temp", "local-library-integration")
    write_json(workspace.script, script)

    records = source_broll(script, settings, workspace)
    assert all(record["provider"] == "local" and record.get("library_file") for record in records)
    assert [record["license_name"] for record in records] == ["CC0 1.0", "CC0 1.0"]
    write_json(workspace.durations, [2.5, 2.5])
    output = render_video(script, settings, workspace, tmp_path / "output", tmp_path / "bgm", tmp_path / "fonts")
    assert probe(output)["streams"]

    credits = write_media_credits(records, tmp_path / "video.credits.txt").read_text(encoding="utf-8")
    assert "CC0 1.0" in credits
    assert all(record["library_file"] in credits for record in records)

def test_mixed_local_and_online_scenes_keep_library_files_identical(tmp_path, monkeypatch):
    from pipeline import broll, config, local_library, paths
    from pipeline.config import Settings
    from pipeline.media import ffmpeg_available, ffprobe_available, probe, run_ffmpeg
    from pipeline.render import render_video
    from pipeline.workspace import Workspace, write_json
    import shutil

    if not (ffmpeg_available() and ffprobe_available()):
        pytest.skip("FFmpeg + ffprobe required")

    root = tmp_path / "project"
    folder = root / "assets" / "free-stock-video"
    folder.mkdir(parents=True)
    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    monkeypatch.setattr(local_library, "PROJECT_ROOT", root)
    monkeypatch.setattr(paths, "PROJECT_ROOT", root)
    from pipeline import broll as _broll
    for _name in ("search_commons", "search_archive", "search_commons_photos", "search_archive_photos"):
        monkeypatch.setattr(_broll, _name, lambda *args, **kwargs: [])

    rows = []
    for index, (title, query, color) in enumerate((
        ("Cargo ship at container port", "cargo ship port", "testsrc2"),
        ("Banking office teamwork", "banking office", "mandelbrot"),
    ), 1):
        filename = f"mixed-{index}.mp4"
        run_ffmpeg(["-f", "lavfi", "-i", f"{color}=size=1280x720:rate=25",
                    "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(folder / filename)])
        rows.append({"filename": filename, "title": title, "query": query, "provider": "local",
                     "id": f"mixed-{index}", "license": "CC0 1.0", "width": 1280, "height": 720})
    (folder / "library.json").write_text(json.dumps(rows), encoding="utf-8")
    original = {path.name: path.read_bytes() for path in folder.glob("*.mp4")}

    online = tmp_path / "online.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "smptebars=size=1280x720:rate=25", "-t", "5",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(online)])
    candidate = broll.Clip("pexels", "online-1", "https://www.pexels.com/video/1/",
        "Creator", "rare nebula", str(online), 1280, 720, duration=5)
    monkeypatch.setattr(broll, "search_pexels",
        lambda query, key, settings: [candidate] if "nebula" in query else [])
    monkeypatch.setattr(broll, "download", lambda url, target, **kwargs: shutil.copyfile(url, target))

    settings = Settings(target_duration=5, output_resolution="720p", frame_rate=25,
        voiceover_enabled=False, subtitles_enabled=False, bgm_disabled=True,
        fallback_photos=False, fallback_cards=False, local_footage_dir="assets", pexels_api_key="fake")
    script = {"title": "Mixed local and online", "scenes": [
        {"narration": "Cargo ships carry goods through container ports.",
         "visual_keyword": "cargo ship port"},
        {"narration": "Bank teams help businesses move money.",
         "visual_keyword": "banking office"},
        {"narration": "A rare nebula glows in deep space.", "visual_keyword": "rare nebula"},
    ]}
    workspace = Workspace.create(root / "assets" / "temp", "mixed-integration")
    write_json(workspace.script, script)
    records = broll.source_broll(script, settings, workspace)
    assert [record["provider"] for record in records] == ["local", "local", "pexels"]
    assert records[2]["video_id"] == "online-1"
    write_json(workspace.durations, [2.5, 2.5, 2.5])
    output = render_video(script, settings, workspace, tmp_path / "output", tmp_path / "bgm", tmp_path / "fonts")
    assert probe(output)["streams"]
    assert {path.name: path.read_bytes() for path in folder.glob("*.mp4")} == original
