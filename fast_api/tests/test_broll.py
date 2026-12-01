import json
from pathlib import Path
from unittest.mock import MagicMock, Mock
import pytest
import requests
from pipeline import broll
from pipeline.config import Settings
from pipeline.workspace import Workspace, read_json


def clip(number, provider="pexels", keyword="ocean waves"):
    return broll.Clip(provider, str(number), f"https://example.com/{number}", "Author", keyword, "https://media.example/video.mp4", 1920, 1080)


@pytest.mark.parametrize("provider", ["pexels", "pixabay"])
def test_provider_fixtures(monkeypatch, provider):
    response = Mock()
    response.json.return_value = json.loads((Path(__file__).parent / "fixtures" / f"{provider}.json").read_text())
    get = Mock(return_value=response)
    monkeypatch.setattr(broll.requests, "get", get)
    search = getattr(broll, f"search_{provider}")
    results = search("ocean", "fake", Settings())
    assert results[0].width == 1920 and results[0].height == 1080
    assert results[0].author == "Fixture Author"
    assert get.call_args.kwargs["timeout"] == broll.TIMEOUT
    assert broll._choose_file([], (1920, 1080)) is None
    if provider == "pexels":
        assert search("ocean", "fake", Settings(video_format="vertical"))[0].video_id == "102"
        assert get.call_args.kwargs["params"]["orientation"] == "portrait"
    else:
        assert get.call_args.kwargs["params"]["key"] == "fake"


@pytest.mark.parametrize("pexels_result", [[], requests.RequestException("unavailable")])
def test_provider_fallback(monkeypatch, pexels_result):
    first = Mock(side_effect=pexels_result) if isinstance(pexels_result, Exception) else Mock(return_value=pexels_result)
    second = Mock(return_value=[clip(2, "pixabay")])
    monkeypatch.setattr(broll, "search_pexels", first)
    monkeypatch.setattr(broll, "search_pixabay", second)
    found = broll.source_scene({"visual_keyword":"quantum foam"}, 1, Settings(pexels_api_key="p", pixabay_api_key="q"), set())
    assert found.provider == "pixabay"
    assert second.call_args.args[0] == "quantum foam"


def test_keyword_fallback_and_failure(monkeypatch):
    search = Mock(side_effect=lambda word, *_: [clip(1)] if word == "ancient" else [])
    monkeypatch.setattr(broll, "search_pexels", search)
    settings = Settings(pexels_api_key="p")
    assert broll.source_scene({"visual_keyword":"ancient roman aqueduct engineering"}, 1, settings, set()).video_id == "1"
    assert [c.args[0] for c in search.call_args_list] == ["ancient roman aqueduct engineering", "ancient"]
    search.side_effect = None
    search.return_value = []
    with pytest.raises(RuntimeError, match="scene 3.*ocean waves, ocean, nature"):
        broll.source_scene({"visual_keyword":"ocean waves"}, 3, settings, set())


def test_duplicate_avoidance_and_last_resort(monkeypatch):
    search = Mock(return_value=[clip(1), clip(2)])
    monkeypatch.setattr(broll, "search_pexels", search)
    settings = Settings(pexels_api_key="p")
    scene = {"visual_keyword":"ocean waves"}
    assert broll.source_scene(scene, 2, settings, {("pexels", "1")}).video_id == "2"
    search.return_value = [clip(1)]
    assert broll.source_scene(scene, 2, settings, {("pexels", "1")}).video_id == "1"


def test_five_clips_source_log_and_unconfigured_primary(monkeypatch, tmp_path):
    monkeypatch.setattr(broll, "search_pexels", Mock(side_effect=AssertionError("unconfigured")))
    search = Mock(return_value=[clip(i, "pixabay") for i in range(5)])
    monkeypatch.setattr(broll, "search_pixabay", search)
    monkeypatch.setattr(broll, "download", lambda url, path: path.write_bytes(b"video"))
    ws = Workspace.create(tmp_path, "ocean")
    records = broll.source_broll({"scenes":[{"visual_keyword":"ocean waves"}]*5}, Settings(pixabay_api_key="q"), ws)
    assert len(list(ws.path("clips").glob("*.mp4"))) == 5
    assert len({r["video_id"] for r in records}) == 5
    assert read_json(ws.sources) == records
    assert all(r["provider"] and r["page_url"] and r["author"] and r["keyword"] and r["license_url"] for r in records)


def test_no_keys(monkeypatch, tmp_path):
    search = Mock()
    monkeypatch.setattr(broll, "search_pexels", search)
    with pytest.raises(ValueError, match="PEXELS_API_KEY or PIXABAY_API_KEY"):
        broll.source_broll({"scenes":[]}, Settings(), Workspace.create(tmp_path, "x"))
    search.assert_not_called()


def test_failed_rebuild_invalidates_old_source_manifest(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "topic")
    ws.sources.write_text("[]")
    monkeypatch.setattr(broll, "source_scene", Mock(side_effect=RuntimeError("failed")))
    with pytest.raises(RuntimeError):
        broll.source_broll({"scenes":[{"visual_keyword":"ocean"}]}, Settings(pexels_api_key="fake"), ws)
    assert not ws.sources.exists()


def test_download_failure_falls_back_to_other_provider(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "topic")
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[clip(1)]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[clip(2, "pixabay")]))
    count = 0
    def download(url, path):
        nonlocal count
        count += 1
        if count == 1:
            raise requests.HTTPError("Expired download")
        path.write_bytes(b"video")
    monkeypatch.setattr(broll, "download", download)
    records = broll.source_broll({"scenes":[{"visual_keyword":"ocean waves"}]},
                                Settings(pexels_api_key="fake-p", pixabay_api_key="fake-q"), ws)
    assert records[0]["provider"] == "pixabay"


def test_stream_download_retry_and_atomic_failure(monkeypatch, tmp_path):
    response = MagicMock()
    response.__enter__.return_value = response
    response.headers = {"Content-Length":"6"}
    response.iter_content.side_effect = [iter([b"abc", b"", b"def"]), iter([b"short"]), iter([b"short"])]
    get = Mock(side_effect=[requests.Timeout("timeout"), response, response, response])
    monkeypatch.setattr(broll.requests, "get", get)
    path = tmp_path / "scene.mp4"
    broll.download("https://example.com/clip", path)
    assert path.read_bytes() == b"abcdef"
    assert get.call_args.kwargs["stream"] is True
    with pytest.raises(IOError, match="truncated"):
        broll.download("https://example.com/clip", path)
    assert path.read_bytes() == b"abcdef"
    assert not list(tmp_path.glob("*.tmp*"))
