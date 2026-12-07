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


@pytest.mark.parametrize("video_format,orientation", [
    ("landscape", "landscape"), ("vertical", "portrait"), ("square", "square"),
    ("portrait", "portrait"), ("cinema", "landscape"),
])
def test_pexels_orientation_follows_canvas(monkeypatch, video_format, orientation):
    response = Mock()
    response.json.return_value = {"videos": []}
    get = Mock(return_value=response)
    monkeypatch.setattr(broll.requests, "get", get)
    assert broll.search_pexels("ocean", "fake", Settings(video_format=video_format)) == []
    assert get.call_args.kwargs["params"]["orientation"] == orientation


def test_pixabay_has_no_orientation_parameter(monkeypatch):
    response = Mock()
    response.json.return_value = {"hits": []}
    get = Mock(return_value=response)
    monkeypatch.setattr(broll.requests, "get", get)
    broll.search_pixabay("ocean", "fake", Settings(video_format="square"))
    assert "orientation" not in get.call_args.kwargs["params"]


def sized(number, width, height):
    result = clip(number)
    result.width, result.height = width, height
    return result


@pytest.mark.parametrize("video_format,expected", [
    ("landscape", "landscape"), ("vertical", "vertical"), ("square", "square"),
    ("portrait", "portrait"), ("cinema", "cinema"),
])
def test_rank_prefers_closest_aspect_ratio(video_format, expected):
    results = broll._rank([
        sized("landscape", 1600, 900), sized("vertical", 900, 1600),
        sized("square", 1000, 1000), sized("portrait", 800, 1000),
        sized("cinema", 2100, 900),
    ], Settings(video_format=video_format).resolution)
    assert results[0].video_id == expected


@pytest.mark.parametrize("video_format", ["square", "portrait", "cinema"])
def test_choose_file_uses_canvas_dimensions(video_format):
    width, height = Settings(video_format=video_format).resolution
    exact = {"url":"exact", "width":width, "height":height}
    files = [exact, {"url":"larger", "width":width * 2, "height":height * 2},
             {"url":"small", "width":width // 2, "height":height // 2}]
    assert broll._choose_file(files, (width, height)) is exact


def test_unsplash_fixture_request_orientation_and_ranking(monkeypatch):
    response = Mock()
    response.json.return_value = json.loads(
        (Path(__file__).parent / "fixtures" / "unsplash.json").read_text(encoding="utf-8"))
    get = Mock(return_value=response)
    monkeypatch.setattr(broll.requests, "get", get)

    results = broll.search_unsplash("ocean", "fake", Settings())

    assert get.call_args.args[0] == broll.UNSPLASH_SEARCH
    assert get.call_args.kwargs["headers"] == {"Authorization": "Client-ID fake"}
    assert get.call_args.kwargs["timeout"] == broll.TIMEOUT
    assert get.call_args.kwargs["params"] == {
        "query": "ocean", "per_page": 10, "content_filter": "high", "orientation": "landscape"}
    assert [clip.video_id for clip in results] == ["land", "port"]
    first = results[0]
    assert first.provider == "unsplash" and first.author == "Fixture Photographer"
    assert first.page_url == "https://unsplash.com/photos/land"
    assert (first.width, first.height, first.fps, first.duration) == (4000, 3000, 0, 0)
    assert first.description == "ocean waves at sunset"
    assert first.download_url == "https://images.unsplash.com/land?w=2880&fit=max&fm=jpg&q=85"
    assert first.download_location.startswith("https://api.unsplash.com/photos/land/download")
    assert results[1].description == "tall sea cliffs"

    portrait = broll.search_unsplash("ocean", "fake", Settings(video_format="vertical"))
    assert get.call_args.kwargs["params"]["orientation"] == "portrait"
    assert [clip.video_id for clip in portrait] == ["port", "land"]


@pytest.mark.parametrize("resolution,long_edge", [("720p", 1920), ("1080p", 2880), ("1440p", 3840)])
def test_unsplash_rendition_requests_one_and_a_half_times_the_long_edge(resolution, long_edge):
    assert broll._unsplash_rendition("https://images.unsplash.com/land",
                                     Settings(output_resolution=resolution).resolution) == (
        f"https://images.unsplash.com/land?w={long_edge}&fit=max&fm=jpg&q=85")
    assert broll._unsplash_rendition("https://images.unsplash.com/land?ixid=x",
                                     Settings(output_resolution=resolution).resolution) == (
        f"https://images.unsplash.com/land?ixid=x&w={long_edge}&fit=max&fm=jpg&q=85")


@pytest.mark.parametrize("pexels_result", [[], requests.RequestException("unavailable")])
def test_provider_fallback(monkeypatch, pexels_result):
    first = Mock(side_effect=pexels_result) if isinstance(pexels_result, Exception) else Mock(return_value=pexels_result)
    second = Mock(return_value=[clip(2, "pixabay")])
    monkeypatch.setattr(broll, "search_pexels", first)
    monkeypatch.setattr(broll, "search_pixabay", second)
    found = broll.source_scene({"visual_keyword":"quantum foam"}, 1, Settings(pexels_api_key="p", pixabay_api_key="q"), set())
    assert found.provider == "pixabay"
    assert second.call_args.args[0] == "quantum foam"


def test_local_match_precedes_online_video_providers(monkeypatch):
    from pipeline import local_library
    local = clip("local-1", "pexels", "cargo ship port")
    local.library_file = "free-stock-video/cargo-ship-port.mp4"  # every query word: a full match
    monkeypatch.setattr(local_library, "search_local", Mock(return_value=[local]))
    pexels = Mock(return_value=[clip("online-1")])
    monkeypatch.setattr(broll, "search_pexels", pexels)

    found = broll.source_scene({"visual_keyword": "cargo ship port"}, 1,
        Settings(pexels_api_key="fake"), set())

    assert found is local
    pexels.assert_not_called()


def test_local_duplicate_is_skipped_and_online_provider_is_used(monkeypatch):
    from pipeline import local_library
    local = clip("local-1", "pexels", "cargo ship port")
    local.library_file = "free-stock-video/cargo-ship-port.mp4"  # every query word: a full match
    monkeypatch.setattr(local_library, "search_local", Mock(return_value=[local]))
    online = clip("online-1")
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[online]))

    found = broll.source_scene({"visual_keyword": "cargo ship port"}, 2,
        Settings(pexels_api_key="fake"), {("pexels", "local-1")})

    assert found is online


def test_fetch_visual_copies_library_file_without_changing_source(tmp_path):
    source = tmp_path / "library.mp4"
    target = tmp_path / "workspace.mp4"
    source.write_bytes(b"original footage")
    local = clip("local-1", "local")
    local.library_file = "library.mp4"
    local.download_url = str(source)

    broll.fetch_visual(local, target)
    assert target.read_bytes() == b"original footage"
    target.unlink()
    assert source.read_bytes() == b"original footage"


def test_invalid_local_copy_is_marked_unusable_and_online_is_tried(monkeypatch, tmp_path):
    from pipeline import local_library
    local = clip("bad-local", "local", "cargo ship port")
    local.library_file = "free-stock-video/bad.mp4"
    monkeypatch.setattr(local_library, "search_local", Mock(return_value=[local]))
    remote = clip("online-good", "pexels")
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[remote]))
    monkeypatch.setattr(broll, "download_visual", lambda clip, index, settings, workspace:
        workspace.clip(index).write_bytes(b"bad" if clip.library_file else b"good"))
    monkeypatch.setattr(broll, "probe", lambda path: {"streams": [{"codec_type": "video",
        "width": 320 if Path(path).read_bytes() == b"bad" else 1920,
        "height": 180 if Path(path).read_bytes() == b"bad" else 1080}],
        "format": {"duration": "10"}})
    workspace = Workspace.create(tmp_path, "library-validation")

    records = broll.source_broll({"scenes": [{"visual_keyword": "cargo ship port"}]},
        Settings(pexels_api_key="fake", target_duration=5, fallback_cards=False), workspace)

    assert records[0]["provider"] == "pexels"
    assert records[0]["video_id"] == "online-good"


def test_video_can_mix_local_and_online_footage(monkeypatch, tmp_path):
    from pipeline import local_library
    local = clip("local-1", "pexels", "cargo ship port")
    local.library_file = "free-stock-video/cargo-ship-port.mp4"  # every query word: a full match
    monkeypatch.setattr(local_library, "search_local", Mock(side_effect=lambda query, *_:
        [local] if "cargo" in query else []))
    remote = clip("online-1", "pexels", "finance office")
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[remote]))
    monkeypatch.setattr(broll, "download_visual", lambda clip, index, settings, workspace:
        workspace.clip(index).write_bytes(b"local" if clip.library_file else b"online"))
    monkeypatch.setattr(broll, "probe", lambda _path: {"streams": [{"codec_type": "video",
        "width": 1920, "height": 1080}], "format": {"duration": "10"}})
    workspace = Workspace.create(tmp_path, "mixed-library")

    records = broll.source_broll({"scenes": [
        {"visual_keyword": "cargo ship port"}, {"visual_keyword": "finance office"}]},
        Settings(pexels_api_key="fake", target_duration=10, fallback_cards=False), workspace)

    assert [(record["provider"], record["video_id"]) for record in records] == [
        ("pexels", "local-1"), ("pexels", "online-1")]
    assert records[0]["library_file"] == "free-stock-video/cargo-ship-port.mp4"


@pytest.mark.parametrize("pixabay_result", [[], requests.RequestException("unavailable")])
def test_unsplash_is_the_last_resort_after_both_video_providers(monkeypatch, pixabay_result):
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[]))
    pixabay = (Mock(side_effect=pixabay_result) if isinstance(pixabay_result, Exception)
               else Mock(return_value=pixabay_result))
    monkeypatch.setattr(broll, "search_pixabay", pixabay)
    monkeypatch.setattr(broll, "search_pexels_photos", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay_photos", Mock(return_value=[]))
    unsplash = Mock(return_value=[clip(9, "unsplash")])
    monkeypatch.setattr(broll, "search_unsplash", unsplash)

    found = broll.source_scene({"visual_keyword": "quantum foam"}, 1,
        Settings(pexels_api_key="p", pixabay_api_key="q", unsplash_access_key="u"), set())

    assert found.provider == "unsplash"
    assert unsplash.call_args.args[0] == "quantum foam"


def test_available_pixabay_video_prevents_unsplash_search(monkeypatch):
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[clip(2, "pixabay")]))
    unsplash = Mock()
    monkeypatch.setattr(broll, "search_unsplash", unsplash)

    found = broll.source_scene({"visual_keyword": "quantum foam"}, 1,
        Settings(pexels_api_key="p", pixabay_api_key="q", unsplash_access_key="u"), set())

    assert found.provider == "pixabay"
    unsplash.assert_not_called()


def test_missing_unsplash_key_is_skipped(monkeypatch):
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pexels_photos", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay_photos", Mock(return_value=[]))
    unsplash = Mock()
    monkeypatch.setattr(broll, "search_unsplash", unsplash)

    with pytest.raises(RuntimeError, match="scene 1"):
        broll.source_scene({"visual_keyword": "quantum foam"}, 1,
            Settings(pexels_api_key="p", pixabay_api_key="q", fallback_cards=False), set())
    unsplash.assert_not_called()


def test_keyword_fallback_and_failure(monkeypatch):
    search = Mock(side_effect=lambda word, *_: [clip(1)] if word == "engineering" else [])
    monkeypatch.setattr(broll, "search_pexels", search)
    monkeypatch.setattr(broll, "search_pexels_photos", Mock(return_value=[]))
    settings = Settings(pexels_api_key="p", fallback_photos=False, fallback_cards=False)
    assert broll.source_scene({"visual_keyword":"ancient roman aqueduct engineering"}, 1, settings, set()).video_id == "1"
    assert [c.args[0] for c in search.call_args_list] == ["ancient roman aqueduct engineering", "engineering"]
    search.side_effect = None
    search.return_value = []
    with pytest.raises(RuntimeError, match="scene 3.*ocean waves, waves, nature"):
        broll.source_scene({"visual_keyword":"ocean waves"}, 3, settings, set())


def test_duplicate_avoidance_and_last_resort(monkeypatch):
    search = Mock(return_value=[clip(1), clip(2)])
    monkeypatch.setattr(broll, "search_pexels", search)
    settings = Settings(pexels_api_key="p")
    scene = {"visual_keyword":"ocean waves"}
    assert broll.source_scene(scene, 2, settings, {("pexels", "1")}).video_id == "2"
    search.return_value = [clip(1)]
    visual = broll.source_scene(scene, 2, settings, {("pexels", "1")})
    assert visual.kind == "card" and visual.provider == "generated"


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
    for name in ("search_commons", "search_archive", "search_commons_photos", "search_archive_photos"):
        monkeypatch.setattr(broll, name, Mock(return_value=[]))
    workspace = Workspace.create(tmp_path, "x")
    records = broll.source_broll({"scenes":[{"visual_keyword":"rare bird", "narration":"A rare bird."}]},
                                 Settings(), workspace)
    assert records[0]["kind"] == "card" and records[0]["provider"] == "generated"
    with pytest.raises(RuntimeError, match="No footage for scene 1"):
        broll.source_broll({"scenes":[{"visual_keyword":"rare bird"}]},
            Settings(fallback_cards=False), Workspace.create(tmp_path, "without-cards"))
    search.assert_not_called()


def test_failed_rebuild_invalidates_old_source_manifest(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "topic")
    ws.sources.write_text("[]")
    monkeypatch.setattr(broll, "source_scene", Mock(side_effect=RuntimeError("failed")))
    with pytest.raises(RuntimeError):
        broll.source_broll({"scenes":[{"visual_keyword":"ocean"}]},
                           Settings(pexels_api_key="fake", fallback_cards=False), ws)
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


def test_download_checks_expected_content_type(monkeypatch, tmp_path):
    bad = MagicMock()
    bad.__enter__.return_value = bad
    bad.headers = {"Content-Type": "text/html"}
    good = MagicMock()
    good.__enter__.return_value = good
    good.headers = {"Content-Type": "image/jpeg; charset=binary", "Content-Length": "4"}
    good.iter_content.return_value = iter([b"jpeg"])
    get = Mock(side_effect=[bad, bad, good])
    monkeypatch.setattr(broll.requests, "get", get)

    with pytest.raises(IOError, match="Expected image/"):
        broll.download("https://example.com/photo.jpg", tmp_path / "photo.jpg", expected_type="image/")
    assert not (tmp_path / "photo.jpg").exists()

    broll.download("https://example.com/photo.jpg", tmp_path / "photo.jpg", expected_type="image/")
    assert (tmp_path / "photo.jpg").read_bytes() == b"jpeg"


def test_photo_clip_writes_a_silent_resolution_matched_video(monkeypatch, tmp_path):
    calls = []

    def fake_run_ffmpeg(args, cwd=None):
        calls.append((args, cwd))
        Path(args[-1]).write_bytes(b"video")

    monkeypatch.setattr(broll, "run_ffmpeg", fake_run_ffmpeg)
    photo, destination = tmp_path / "photo.jpg", tmp_path / "scene.mp4"
    photo.write_bytes(b"jpeg")

    broll.photo_clip(photo, destination,
                     Settings(video_format="vertical", output_resolution="720p", frame_rate=25))

    args, cwd = calls[0]
    assert args[:4] == ["-loop", "1", "-i", str(photo)]
    assert args[args.index("-t") + 1] == "2"
    video_filter = args[args.index("-vf") + 1]
    assert "scale=720:1280" in video_filter
    assert "crop=720:1280" in video_filter
    assert "fps=25" in video_filter
    assert "-an" in args
    assert args[args.index("-c:v") + 1] == "libx264"
    assert cwd == tmp_path and destination.read_bytes() == b"video"


def test_unsplash_download_trigger_uses_header_and_logs_redacted_errors(monkeypatch, caplog):
    Settings(unsplash_access_key="unsplash-secret-access-123")
    clip = broll.Clip("unsplash", "1", "", "", "", "https://images.example/photo", 100, 100,
                      download_location="https://api.unsplash.com/photos/1/download?ixid=private")
    get = Mock()
    monkeypatch.setattr(broll.requests, "get", get)

    broll.trigger_unsplash_download(clip, "unsplash-secret-access-123")
    assert get.call_args.kwargs["headers"] == {"Authorization": "Client-ID unsplash-secret-access-123"}
    assert get.call_args.kwargs["timeout"] == broll.TIMEOUT

    get.return_value.raise_for_status.side_effect = requests.HTTPError("failed with unsplash-secret-access-123")
    broll.trigger_unsplash_download(clip, "unsplash-secret-access-123")
    assert "unsplash-secret-access-123" not in caplog.text
    assert "[REDACTED]" in caplog.text


@pytest.mark.parametrize("mode,kind", [("image", "photo"), ("video", "video")])
def test_ai_generation_is_opt_in_and_records_local_media(monkeypatch, tmp_path, mode, kind):
    from pipeline import replicate
    from pipeline.workspace import Workspace

    settings = Settings(visual_generation_mode=mode, replicate_api_token="test-token",
                        fallback_cards=True, ai_max_scenes=1)
    workspace = Workspace.create(tmp_path / "temp", "generated scenes")
    calls = []

    def prediction(token, model, inputs, timeout):
        calls.append((model, inputs))
        return "https://replicate.delivery/test/output", "prediction123"

    def download(url, target, media_kind):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"generated-media")

    monkeypatch.setattr(replicate, "prediction_output", prediction)
    monkeypatch.setattr(replicate, "download_output", download)
    monkeypatch.setattr(broll, "probe", lambda path: {"streams":[{"codec_type":"video","width":1280,"height":720}]})
    records = broll.source_broll({"scenes":[{"visual_keyword":"rare coral reef",
        "description":"Colorful coral fish swim through a quiet reef.", "narration":"The reef is full of life."}]},
        settings, workspace)

    assert len(calls) == 1
    assert calls[0][1]["aspect_ratio"] == "16:9"
    assert "rare coral reef" in calls[0][1]["prompt"]
    assert "Colorful coral fish" in calls[0][1]["prompt"]
    assert calls[0][1].get("generate_audio", False) is False
    record = records[0]
    assert record["kind"] == kind
    assert record["provider"] == "replicate"
    assert record["model"] == calls[0][0]
    assert record["generation_mode"] == mode
    assert Path(workspace.root / record["file"]).is_file()
    assert "license_url" not in record


def test_ai_generation_limit_and_failure_use_text_cards(monkeypatch, tmp_path):
    from pipeline import replicate
    from pipeline.workspace import Workspace

    settings = Settings(visual_generation_mode="image", replicate_api_token="test-token",
                        fallback_cards=True, ai_max_scenes=1)
    workspace = Workspace.create(tmp_path / "temp", "limited generation")
    calls = []
    monkeypatch.setattr(replicate, "prediction_output", lambda *args: calls.append(args) or
                        ("https://replicate.delivery/test/output", "prediction123"))
    monkeypatch.setattr(replicate, "download_output", lambda url, target, kind:
                        (target.parent.mkdir(parents=True, exist_ok=True), target.write_bytes(b"image")))
    records = broll.source_broll({"scenes":[{"visual_keyword":"rare reef"},
        {"visual_keyword":"rare mountain"}]}, settings, workspace)
    assert len(calls) == 1
    assert [record["kind"] for record in records] == ["photo", "card"]

    monkeypatch.setattr(replicate, "prediction_output", lambda *args: (_ for _ in ()).throw(
        replicate.ReplicateError("provider failed safely")))
    failed = Workspace.create(tmp_path / "temp", "failed generation")
    settings = Settings(visual_generation_mode="image", replicate_api_token="test-token", fallback_cards=True)
    records = broll.source_broll({"scenes":[{"visual_keyword":"rare subject"}]}, settings, failed)
    assert records[0]["kind"] == "card"


def test_ai_mode_never_skips_available_stock_and_missing_token_uses_card(monkeypatch, tmp_path, caplog):
    from pipeline import replicate
    from pipeline.workspace import Workspace

    stock = clip("stock-first")
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[stock]))
    monkeypatch.setattr(broll, "download_visual", lambda *_: None)
    generation = Mock(side_effect=AssertionError("stock result should prevent generation"))
    monkeypatch.setattr(replicate, "prediction_output", generation)
    settings = Settings(pexels_api_key="test", visual_generation_mode="image",
                        replicate_api_token="test-token", fallback_cards=True)
    workspace = Workspace.create(tmp_path / "temp", "stock first")
    records = broll.source_broll({"scenes":[{"visual_keyword":"ocean waves"}]}, settings, workspace)
    assert records[0]["provider"] == "pexels"
    generation.assert_not_called()

    settings = Settings(visual_generation_mode="image", fallback_cards=True)
    workspace = Workspace.create(tmp_path / "temp", "missing replicate")
    records = broll.source_broll({"scenes":[{"visual_keyword":"rare ocean"}]}, settings, workspace)
    assert records[0]["kind"] == "card"
    assert "REPLICATE_API_TOKEN is not configured" in caplog.text


def test_ai_generation_mode_off_never_calls_replicate(monkeypatch, tmp_path):
    from pipeline import replicate
    from pipeline.workspace import Workspace

    prediction = Mock(side_effect=AssertionError("mode off must not call Replicate"))
    monkeypatch.setattr(replicate, "prediction_output", prediction)
    workspace = Workspace.create(tmp_path, "generation off")
    records = broll.source_broll({"scenes":[{"visual_keyword":"rare subject"}]},
                                 Settings(replicate_api_token="token", fallback_cards=True), workspace)
    assert records[0]["kind"] == "card"
    prediction.assert_not_called()


def unsplash_photo(identifier):
    return broll.Clip("unsplash", identifier, f"https://unsplash.com/photos/{identifier}",
        "Photographer", "ocean waves", f"https://images.example/{identifier}.jpg?ixid=PRIVATE",
        4000, 3000, "ocean waves", 0, 0,
        download_location=f"https://api.unsplash.com/photos/{identifier}/download?ixid=PRIVATE")


def test_unsplash_sources_record_omits_private_data_and_retries(monkeypatch, tmp_path):
    bad, good = unsplash_photo("bad"), unsplash_photo("good")
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_unsplash", Mock(return_value=[bad, good]))
    trigger = Mock()
    monkeypatch.setattr(broll, "trigger_unsplash_download", trigger)

    def fake_download(url, path, expected_type=None):
        if url == bad.download_url:
            raise IOError("Expected image/ response, got text/html")
        assert expected_type == "image/"
        Path(path).write_bytes(b"jpeg")

    monkeypatch.setattr(broll, "download", fake_download)
    monkeypatch.setattr(broll, "photo_clip", lambda source, destination, settings:
                        Path(destination).write_bytes(b"video"))
    workspace = Workspace.create(tmp_path, "ocean")

    records = broll.source_broll({"scenes": [{"visual_keyword": "ocean waves"}]},
        Settings(unsplash_access_key="unsplash-secret-access-123"), workspace)

    assert trigger.call_count == 2
    record = records[0]
    assert record["provider"] == "unsplash" and record["video_id"] == "good"
    assert record["license_url"] == broll.UNSPLASH_LICENSE
    assert record["page_url"] == "https://unsplash.com/photos/good"
    assert "download_url" not in record and "download_location" not in record
    assert "PRIVATE" not in workspace.sources.read_text()
    assert "unsplash-secret-access-123" not in workspace.sources.read_text()
    assert workspace.clip(1).read_bytes() == b"video"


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


def test_failed_ai_attempts_count_toward_the_scene_cap(monkeypatch, tmp_path):
    """A failed prediction can still be billed, so the cap bounds attempts, not successes."""
    from pipeline import replicate
    from pipeline.workspace import Workspace

    calls = []
    def failing(*args):
        calls.append(args)
        raise replicate.ReplicateError("provider failed safely")
    monkeypatch.setattr(replicate, "prediction_output", failing)
    settings = Settings(visual_generation_mode="video", replicate_api_token="test-token",
                        fallback_cards=True, ai_max_scenes=2)
    records = broll.source_broll({"scenes": [{"visual_keyword": f"rare {n}"} for n in range(4)]},
                                 settings, Workspace.create(tmp_path / "temp", "capped"))
    assert len(calls) == 2
    assert [record["kind"] for record in records] == ["card"] * 4

def _coverr_clip(number=9):
    return broll.Visual("coverr", str(number), "", "Creator", "city night",
                        "https://cdn.coverr.co/v.mp4?token=signed", 1920, 1080,
                        license_name="Coverr License", license_id="coverr-license",
                        attribution="required", license_url=broll.COVERR_LICENSE)


def test_coverr_competes_and_provider_order_breaks_a_tie(monkeypatch, tmp_path):
    monkeypatch.setattr("pipeline.local_library.search_local", lambda query, key, settings: [])
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[clip(1)]))
    coverr = Mock(return_value=[clip(2, "coverr")])
    monkeypatch.setattr(broll, "search_coverr", coverr)
    monkeypatch.setattr(broll, "download", lambda url, path, **kwargs: Path(path).write_bytes(b"video"))
    monkeypatch.setattr(broll, "probe", lambda path: {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}], "format": {"duration": "10"}})
    records = broll.source_broll({"scenes": [{"visual_keyword": "ocean waves"}]},
                                 Settings(pexels_api_key="p", coverr_api_key="c"),
                                 Workspace.create(tmp_path / "temp", "coverr-order"))
    # Coverr is searched too (improve-stock-footage-relevance); equal matches go to Pexels.
    assert records[0]["provider"] == "pexels"
    assert coverr.call_count == 1


def test_coverr_is_used_after_earlier_video_providers_miss(monkeypatch, tmp_path):
    monkeypatch.setattr("pipeline.local_library.search_local", lambda query, key, settings: [])
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_coverr", Mock(return_value=[_coverr_clip()]))
    calls = []
    def download(url, path, **kwargs):
        calls.append(kwargs)
        Path(path).write_bytes(b"video")
    monkeypatch.setattr(broll, "download", download)
    monkeypatch.setattr(broll, "probe", lambda path: {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}], "format": {"duration": "10"}})
    workspace = Workspace.create(tmp_path / "temp", "coverr-fallback")
    records = broll.source_broll({"scenes": [{"visual_keyword": "city night"}]},
                                 Settings(pexels_api_key="p", pixabay_api_key="q", coverr_api_key="c"),
                                 workspace)
    assert records[0]["provider"] == "coverr"
    assert records[0]["license_id"] == "coverr-license"
    assert calls and calls[0]["max_bytes"] == broll.COVERR_MAX_DOWNLOAD_BYTES
    assert "token=signed" not in workspace.sources.read_text()

def test_download_max_bytes_rejects_header_and_streaming_without_partial_file(monkeypatch, tmp_path):
    response = MagicMock()
    response.__enter__.return_value = response
    response.headers = {"Content-Length": "100"}
    monkeypatch.setattr(broll.requests, "get", Mock(return_value=response))
    with pytest.raises(IOError, match="size limit"):
        broll.download("https://cdn.coverr.co/v.mp4", tmp_path / "video.mp4", max_bytes=10)
    assert not (tmp_path / "video.mp4").exists()

    response = MagicMock()
    response.__enter__.return_value = response
    response.headers = {}
    response.iter_content.side_effect = lambda *args, **kwargs: iter([b"123456", b"7890"])
    monkeypatch.setattr(broll.requests, "get", Mock(return_value=response))
    with pytest.raises(IOError, match="size limit"):
        broll.download("https://cdn.coverr.co/v.mp4", tmp_path / "video.mp4", max_bytes=8)
    assert not (tmp_path / "video.mp4").exists()
    assert not list(tmp_path.glob("*.tmp*"))
