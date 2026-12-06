import json
from pathlib import Path

import pytest

from pipeline import config, local_library, paths
from pipeline.config import Settings
from pipeline.workspace import Workspace, read_json, write_json
from pipeline.media_credits import credits_text


@pytest.fixture
def project_library(tmp_path, monkeypatch):
    root = tmp_path / "project"
    folder = root / "assets" / "free-stock-video"
    folder.mkdir(parents=True)
    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    monkeypatch.setattr(local_library, "PROJECT_ROOT", root)
    monkeypatch.setattr(paths, "PROJECT_ROOT", root)
    return root, folder


def _record(folder, filename, *, title="Cargo ship at port", category="Trade & Logistics",
            query="cargo ship", provider="pexels", video_id="12345", license="Pexels License",
            license_url="https://www.pexels.com/license/", width=1920, height=1080,
            status=None, source_url=None):
    (folder / filename).write_bytes(b"fixture media")
    row = {"filename": filename, "title": title, "category": category, "query": query,
           "provider": provider, "id": video_id, "license": license, "license_url": license_url,
           "width": width, "height": height}
    if status is not None:
        row["status"] = status
    if source_url is not None:
        row["source_url"] = source_url
    return row


def test_loads_record_list_and_preserves_original_provenance(project_library):
    _root, folder = project_library
    rows = [_record(folder, "pexels-cargo-ship-port-12345-1080p.mp4",
        source_url="https://www.pexels.com/video/cargo-ship-12345/")]
    (folder / "pexels-downloads.json").write_text(json.dumps(rows), encoding="utf-8")

    items = local_library.load_library(Settings())

    assert len(items) == 1
    item = items[0]
    assert (item.provider, item.video_id, item.author) == ("pexels", "12345", "")
    assert item.page_url == "https://www.pexels.com/video/cargo-ship-12345/"
    assert item.license_name == "Pexels License"
    assert item.license_url == "https://www.pexels.com/license/"
    assert item.library_file == "free-stock-video/pexels-cargo-ship-port-12345-1080p.mp4"
    assert item.download_url == str((_root / "assets" / item.library_file).resolve())


def test_loads_plan_object_and_caches_probed_dimensions(project_library, monkeypatch):
    root, folder = project_library
    (folder / "mixkit-port.webm").write_bytes(b"fixture media")
    data = {"license": "Mixkit Stock Video Free License", "license_url": "https://mixkit.co/license/",
        "videos": [{"file": "mixkit-port.webm", "title": "Container port", "query": "container port",
                    "status": "downloaded", "id": "mixkit-id", "source_url": "https://mixkit.co/free-stock-video/port-123"}]}
    (folder / "mixkit-plan.json").write_text(json.dumps(data), encoding="utf-8")
    calls = []

    def probe(path):
        calls.append(Path(path).name)
        return {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}

    monkeypatch.setattr("pipeline.media.probe", probe)
    first = local_library.load_library(Settings())
    second = local_library.load_library(Settings())

    assert len(first) == len(second) == 1
    assert first[0].provider == "mixkit" and first[0].video_id == "mixkit-id"
    assert first[0].license_id == "mixkit-free-license"
    assert first[0].width == 1920 and first[0].height == 1080
    assert calls == ["mixkit-port.webm"]
    cache = read_json(root / "assets" / "temp" / "local-footage-index.json")
    assert cache["dimensions"]


def test_keeps_unknown_licence_files_and_skips_pending_unsafe_symlink_and_low_resolution(project_library, caplog):
    caplog.set_level("INFO")
    _root, folder = project_library
    rows = [
        _record(folder, "valid.mp4"),
        _record(folder, "pending.mp4", status="downloading"),
        _record(folder, "unknown-license.mp4", license="Custom terms"),
        _record(folder, "small.mp4", width=640, height=360),
        _record(folder, "subfolder.mp4"),
        {**_record(folder, "unused-name.mp4"), "filename": "../outside.mp4"},
    ]
    try:
        (folder / "linked.mp4").symlink_to(folder / "valid.mp4")
        rows.append(_record(folder, "valid.mp4"))
        rows.append({**_record(folder, "unused-name-2.mp4"), "filename": "linked.mp4"})
    except OSError:
        pass
    (folder / "list.json").write_text(json.dumps(rows), encoding="utf-8")
    (folder / "orphan.mp4").write_bytes(b"orphan")
    (folder / "bad.json").write_text("{broken", encoding="utf-8")

    items = local_library.load_library(Settings(stock_min_short_side=720))

    assert {item.library_file for item in items} == {
        "free-stock-video/valid.mp4", "free-stock-video/unknown-license.mp4",
        "free-stock-video/subfolder.mp4",
    }
    assert "unknown licences" in caplog.text
    assert "without metadata" in caplog.text
    assert "bad.json" in caplog.text


def test_walks_subfolders_skips_pipeline_folders_and_uses_unrecorded_video(project_library, monkeypatch):
    _root, folder = project_library
    region = folder / "shipping" / "ports"
    region.mkdir(parents=True)
    (region / "cargo-ship.mp4").write_bytes(b"fixture media")
    (folder / "temp").mkdir()
    (folder / "temp" / "rendered.mp4").write_bytes(b"not part of library")
    (folder / ".hidden").mkdir()
    (folder / ".hidden" / "hidden.mp4").write_bytes(b"not part of library")
    calls = []

    def probe(path):
        calls.append(Path(path).name)
        return {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}

    monkeypatch.setattr("pipeline.media.probe", probe)
    items = local_library.load_library(Settings())

    assert len(items) == 1
    assert items[0].library_file == "free-stock-video/shipping/ports/cargo-ship.mp4"
    assert items[0].license_id == "unknown"
    assert items[0].attribution == "check"
    assert calls == ["cargo-ship.mp4"]


def test_missing_library_warns_and_returns_empty(project_library, caplog):
    root, _folder = project_library
    settings = Settings(local_footage_dir="assets/missing-library")
    assert local_library.load_library(settings) == []
    assert "folder is missing" in caplog.text


def test_search_matches_metadata_rejects_weak_terms_and_breaks_ties_by_name(project_library):
    _root, folder = project_library
    rows = [
        _record(folder, "z-cargo-ship-port.mp4", title="Container ship near port", video_id="z"),
        _record(folder, "a-cargo-ship-port.mp4", title="Container ship near port", video_id="a"),
        _record(folder, "trade-only.mp4", title="Trade show", category="Business", query="trade", video_id="weak"),
    ]
    metadata = folder / "records.json"
    metadata.write_text(json.dumps(rows), encoding="utf-8")

    result = local_library.search_local("cargo ships port", None, Settings(local_footage_min_match=0.5))
    weak = local_library.search_local("global finance trade crypto", None,
        Settings(local_footage_min_match=0.5))

    assert [item.library_file for item in result] == ["free-stock-video/a-cargo-ship-port.mp4",
        "free-stock-video/z-cargo-ship-port.mp4"]
    assert all(item.provider == "pexels" for item in result)
    assert weak == []


def test_search_prefers_known_licence_on_equal_score_and_keeps_provenance(project_library):
    _root, folder = project_library
    rows = [
        _record(folder, "a-unknown-cargo-ship.mp4", title="Cargo ship port",
                license="Unrecognized terms", provider="local", video_id="unknown"),
        _record(folder, "z-known-cargo-ship.mp4", title="Cargo ship port",
                provider="pexels", video_id="known", source_url="https://www.pexels.com/video/ship-12345/"),
    ]
    rows[1]["author"] = "Example Creator"
    (folder / "records.json").write_text(json.dumps(rows), encoding="utf-8")

    result = local_library.search_local("cargo ship port", None, Settings())

    assert [item.video_id for item in result] == ["known", "unknown"]
    assert (result[0].provider, result[0].author, result[0].page_url,
            result[0].license_name, result[0].license_id) == (
                "pexels", "Example Creator", "https://www.pexels.com/video/ship-12345/",
                "Pexels License", "pexels-license")


def test_library_fingerprint_tracks_entries_settings_and_is_stable(project_library):
    _root, folder = project_library
    rows = [_record(folder, "first.mp4")]
    metadata = folder / "records.json"
    metadata.write_text(json.dumps(rows), encoding="utf-8")
    settings = Settings()

    first = local_library.library_fingerprint(settings)
    assert first == local_library.library_fingerprint(settings)

    rows.append(_record(folder, "second.mp4", video_id="second"))
    metadata.write_text(json.dumps(rows), encoding="utf-8")
    assert local_library.library_fingerprint(settings) != first
    assert local_library.library_fingerprint(Settings(local_footage_min_match=0.8)) != first
    assert local_library.library_fingerprint(Settings(local_footage_dir="assets/other")) != first

    (folder / "second.mp4").unlink()
    rows.pop()
    metadata.write_text(json.dumps(rows), encoding="utf-8")
    assert local_library.library_fingerprint(settings) == first


def test_broll_fingerprint_tracks_library_and_credits_known_and_unknown_licences(project_library):
    _root, folder = project_library
    rows = [_record(folder, "known-cargo-ship.mp4"),
            _record(folder, "unknown-port.mp4", title="Container port", license="Unlisted terms")]
    metadata = folder / "records.json"
    metadata.write_text(json.dumps(rows), encoding="utf-8")
    from pipeline.stock_search import broll_inputs, broll_settings
    settings = Settings()
    script = {"title": "Library test", "scenes": [{"narration": "cargo at sea",
        "visual_keyword": "cargo ship"}]}
    workspace = Workspace.create(_root / "assets" / "temp", "library-resume")
    write_json(workspace.script, script)
    write_json(workspace.sources, [{"scene_index": 1, "kind": "video", "file": "clips/scene_01.mp4"}])
    workspace.clip(1).write_bytes(b"video")
    write_json(workspace.path("broll_inputs.json"), broll_inputs(script, settings))
    assert workspace.done("broll", broll_options=broll_settings(settings))

    before = broll_settings(settings)
    rows.append(_record(folder, "new-trade.mp4", title="Trade routes"))
    metadata.write_text(json.dumps(rows), encoding="utf-8")
    new_items = local_library.load_library(settings)
    after = broll_settings(settings)

    assert before["local_library"] != after["local_library"]
    assert not workspace.done("broll", broll_options=after)
    selected = next(item for item in new_items if item.license_id == "unknown")
    credit = credits_text([{**selected.__dict__, "scene_index": 3}])
    assert "Licence unknown — check before publishing" in credit
    assert selected.library_file in credit
    known = next(item for item in new_items if item.license_id == "pexels-license")
    known_credit = credits_text([{**known.__dict__, "scene_index": 1}])
    assert "Pexels License" in known_credit and "Attribution requested" in known_credit

