import json
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from pipeline import broll, config, coverr, local_library
from pipeline.config import Settings, redact
from pipeline.workspace import Workspace


class Response:
    def __init__(self, payload=None, status=200, headers=None):
        self.payload = payload if payload is not None else {}
        self.status_code = status
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(
                f"HTTP {self.status_code} for https://api.coverr.co/x?token=signed-secret",
                response=self,
            )

    def json(self):
        return self.payload


class Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers, "timeout": timeout})
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def fresh_budget(monkeypatch):
    budget = coverr._Budget()
    monkeypatch.setattr(coverr, "_BUDGET", budget)
    return budget


def video_hit(**changes):
    hit = {
        "id": "v1", "title": "City night", "description": "Street at night",
        "tags": ["city", "night"], "max_width": 1920, "max_height": 1080,
        "duration": 8.5, "is_vertical": False,
        "urls": {"mp4_download": "https://cdn.coverr.co/v1.mp4?token=signed"},
    }
    hit.update(changes)
    return hit


def audio_hit(**changes):
    hit = {
        "id": "a1", "title": "Corporate morning", "genres": ["corporate"],
        "moods": ["uplifting"], "duration": 90, "createdBy": {"name": "Composer"},
        "urls": {"masterDownload": "https://cdn.coverr.co/a1.wav",
                 "previewDownload": "https://cdn.coverr.co/a1-preview.mp3"},
    }
    hit.update(changes)
    return hit


def search_videos(session, **kwargs):
    return coverr.CoverrClient("secret-key", session).search_videos("city", **kwargs)


def test_key_loads_and_is_redacted(tmp_path):
    env = tmp_path / ".env"
    env.write_text("COVERR_API_KEY=coverr-secret-123\n", encoding="utf-8")
    settings = Settings.load(env, {}, {})
    assert settings.coverr_api_key == "coverr-secret-123"
    assert redact("failed with coverr-secret-123") == "failed with [REDACTED]"
    assert "COVERR_API_KEY=" in (config.PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")


def test_header_only_and_video_mapping():
    session = Session([Response({"hits": [video_hit()]})])
    videos = search_videos(session, orientation="landscape", min_short_side=360)
    assert [video.id for video in videos] == ["v1"]
    assert videos[0].creator == ""
    call = session.calls[0]
    assert call["url"] == "https://api.coverr.co/videos"
    assert call["headers"] == {"x-api-key": "secret-key"}
    assert "api_key" not in call["url"]
    assert "api_key" not in call["params"]
    assert call["params"]["urls"] == "true"
    assert call["params"]["page_size"] == 10
    assert "is_premium:false" in call["params"]["filter"]
    assert "-is_ai_generated:true" in call["params"]["filter"]


def test_portrait_filter_and_client_side_rejections():
    session = Session([Response({"hits": [
        video_hit(id="vertical", is_vertical=True),
        video_hit(id="horizontal", is_vertical=False),
        video_hit(id="premium", is_premium=True),
        video_hit(id="ai", is_ai_generated=True),
        video_hit(id="sponsored", sponsored=True),
        video_hit(id="empty", urls={"mp4_download": ""}),
        video_hit(id="small", max_width=320, max_height=180),
    ]})])
    videos = search_videos(session, orientation="portrait", min_short_side=360)
    assert [video.id for video in videos] == ["vertical"]
    assert "is_vertical:true" in session.calls[0]["params"]["filter"]


def test_landscape_rejects_vertical_and_any_keeps_it():
    session = Session([Response({"hits": [video_hit(id="vertical", is_vertical=True)]})])
    assert search_videos(session, orientation="landscape") == []
    session = Session([Response({"hits": [video_hit(id="vertical", is_vertical=True)]})])
    assert [video.id for video in search_videos(session, orientation="any")] == ["vertical"]


def test_malformed_video_response_is_a_miss():
    session = Session([Response({"page": 1})])
    assert search_videos(session) == []


def test_audio_mapping_master_fallback_and_rejections():
    session = Session([Response({"hits": [
        audio_hit(id="master"),
        audio_hit(id="preview", urls={"masterDownload": "", "previewDownload": "https://cdn.coverr.co/p.mp3"}),
        audio_hit(id="premium", isPremium=True),
        audio_hit(id="empty", urls={"masterDownload": "", "previewDownload": ""}),
    ]})])
    tracks = coverr.CoverrClient("secret-key", session).search_audios("corporate", genre="corporate")
    assert [track.id for track in tracks] == ["master", "preview"]
    assert tracks[0].creator == "Composer"
    assert tracks[1].download_url.endswith("p.mp3")
    assert tracks[1].filename.endswith(".mp3")
    assert session.calls[0]["params"]["filter"] == "is_premium:false,genres:corporate"


def test_malformed_audio_response_is_a_miss():
    session = Session([Response({"unexpected": []})])
    assert coverr.CoverrClient("secret-key", session).search_audios("x") == []


def test_429_blocks_until_retry_after():
    clock = [0.0]
    budget = coverr._Budget(clock=lambda: clock[0])
    session = Session([Response(status=429, headers={"Retry-After": "60"}),
                       Response({"hits": [video_hit()]})])
    client = coverr.CoverrClient("secret-key", session)
    original = coverr._BUDGET
    coverr._BUDGET = budget
    try:
        assert client.search_videos("city") == []
        assert client.search_videos("city") == []
        assert len(session.calls) == 1
        clock[0] = 61
        assert [video.id for video in client.search_videos("city")] == ["v1"]
    finally:
        coverr._BUDGET = original


def test_budget_refuses_the_46th_request_and_window_resets(monkeypatch):
    clock = [0.0]
    budget = coverr._Budget(clock=lambda: clock[0])
    monkeypatch.setattr(coverr, "_BUDGET", budget)
    session = Session([Response({"hits": []}) for _ in range(46)])
    client = coverr.CoverrClient("secret-key", session)
    for _ in range(45):
        assert client._get("/videos", {}) == {"hits": []}
    with pytest.raises(coverr.CoverrError, match="budget"):
        client._get("/videos", {})
    assert len(session.calls) == 45
    clock[0] = 3601
    session.responses.append(Response({"hits": []}))
    assert client._get("/videos", {}) == {"hits": []}
    assert len(session.calls) == 46


def test_errors_do_not_leak_key_or_signed_url():
    class Broken(Session):
        def get(self, *args, **kwargs):
            raise requests.Timeout("https://cdn.coverr.co/x?token=signed-secret key secret-key")

    client = coverr.CoverrClient("secret-key", Broken([]))
    assert client.search_videos("city") == []
    error = coverr._safe_error("request", error=RuntimeError("secret-key token=signed-secret"))
    assert "secret-key" not in str(error)
    assert "token=" not in str(error)


def test_save_video_record_and_local_library(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(local_library, "PROJECT_ROOT", tmp_path)
    folder = tmp_path / "assets/free-stock-video/coverr"

    def download(url, path, **kwargs):
        Path(path).write_bytes(b"video")

    monkeypatch.setattr(broll, "download", download)
    monkeypatch.setattr("pipeline.media.probe", lambda path: {"streams": [
        {"codec_type": "video", "width": 1920, "height": 1080}]})
    item = coverr.CoverrVideo("v1", "City night", "Street", "city night", 1920, 1080,
                              8.5, False, "Creator", "https://cdn.coverr.co/v1.mp4?token=signed")
    path = coverr.save_video(item, folder, "city night")
    assert path.is_file()
    records = json.loads((folder / "coverr-videos.json").read_text(encoding="utf-8"))
    assert records[0]["provider"] == "coverr"
    assert records[0]["license"] == "Coverr License"
    assert "download_url" not in json.dumps(records)

    settings = Settings(local_footage_dir="assets", stock_min_short_side=90)
    entries = local_library.load_library(settings)
    assert entries[0].provider == "coverr"
    assert entries[0].license_id == "coverr-license"
    assert entries[0].attribution == "required"


def test_failed_save_video_removes_file(tmp_path, monkeypatch):
    folder = tmp_path / "coverr"
    monkeypatch.setattr(broll, "download", lambda url, path, **kwargs: Path(path).write_bytes(b"bad"))
    monkeypatch.setattr("pipeline.media.probe", lambda path: {"streams": []})
    item = coverr.CoverrVideo("v1", "Bad", "", "", 1920, 1080, 1, False, "",
                              "https://cdn.coverr.co/bad.mp4")
    with pytest.raises(ValueError):
        coverr.save_video(item, folder, "bad")
    assert not list(folder.glob("*.mp4"))


def test_save_track_sidecar(tmp_path, monkeypatch):
    folder = tmp_path / "bgm"
    monkeypatch.setattr(broll, "download", lambda url, path, **kwargs: Path(path).write_bytes(b"audio"))
    monkeypatch.setattr("pipeline.media.probe", lambda path: {"streams": [{"codec_type": "audio"}]})
    item = coverr.CoverrTrack("a1", "Corporate morning", "corporate", "uplifting", 90,
                              "Composer", "https://cdn.coverr.co/a1.wav", "coverr-track.wav")
    path = coverr.save_track(item, folder)
    sidecar = json.loads(path.with_name(path.name + ".json").read_text(encoding="utf-8"))
    assert sidecar["source"] == "coverr"
    assert sidecar["attribution_required"] is True
    assert sidecar["attribution"] == "Music by Composer on Coverr"
    assert "a1.wav" not in json.dumps(sidecar)


def test_cli_rejects_images_without_a_request(monkeypatch):
    request = Mock(side_effect=AssertionError("no request"))
    monkeypatch.setattr(coverr.requests, "get", request)
    assert coverr.main(["search", "--type", "image", "--query", "city"]) == 2


def test_cli_limit_and_missing_key(monkeypatch, capsys):
    assert coverr.main(["download", "--query", "city", "--limit", "50"]) == 2
    assert "at most 10" in capsys.readouterr().err.lower()
    monkeypatch.setattr(coverr.Settings, "load", lambda *args, **kwargs: Settings())
    assert coverr.main(["search", "--query", "city"]) == 2
    assert "COVERR_API_KEY" in capsys.readouterr().err


def test_cli_download_skips_already_saved(monkeypatch, capsys):
    class FakeClient:
        def __init__(self, key):
            pass

        def search_videos(self, *args):
            return [coverr.CoverrVideo("v1", "One", "", "", 1920, 1080, 1, False, "",
                                       "https://cdn.coverr.co/1.mp4")]

    monkeypatch.setattr(coverr, "CoverrClient", FakeClient)
    monkeypatch.setattr(coverr, "Settings", Mock(load=lambda *args, **kwargs: Settings(coverr_api_key="k")))
    monkeypatch.setattr(coverr, "_saved_video_ids", lambda folder: {"v1"})
    assert coverr.main(["download", "--query", "city"]) == 1
    assert "No unused" in capsys.readouterr().err


def test_coverr_provider_mapping_and_missing_key(monkeypatch):
    monkeypatch.setattr(broll, "CoverrClient",
                        Mock(side_effect=AssertionError("no request without a key")))
    assert broll.search_coverr("city", "", Settings()) == []
    monkeypatch.setattr(broll, "CoverrClient", lambda key: Mock(
        search_videos=lambda *args: [coverr.CoverrVideo(
            "v1", "City", "Street", "city", 1920, 1080, 5, False, "Creator",
            "https://cdn.coverr.co/1.mp4?token=signed")]))
    found = broll.search_coverr("city", "secret-key", Settings())
    assert found[0].provider == "coverr"
    assert found[0].page_url == ""
    assert found[0].author == "Creator"
    assert found[0].license_id == "coverr-license"
    assert found[0].download_url.startswith("https://")


def test_public_cutaway_and_credits_include_coverr():
    from pipeline.effects import public_cutaway
    from pipeline.media_credits import credits_text
    record = {"provider": "coverr", "video_id": "v1", "page_url": "", "author": "",
              "keyword": "city", "license_name": "Coverr License",
              "license_id": "coverr-license", "license_url": "https://coverr.co/license",
              "attribution": "required", "library_file": ""}
    assert public_cutaway(record) is not None
    text = credits_text([{"scene_index": 1, "provider": "coverr", "video_id": "v1",
                          "page_url": "", "author": "", "license_name": "Coverr License",
                          "license_id": "coverr-license", "license_url": "https://coverr.co/license",
                          "attribution": "required"}])
    assert "Video on Coverr" in text
    assert "https://coverr.co" in text
    assert "Attribution required" in text

def test_cli_orientation_genre_and_dry_run_options(monkeypatch):
    calls = []
    class FakeClient:
        def __init__(self, key):
            pass
        def search_videos(self, *args):
            calls.append(("video", args))
            return [coverr.CoverrVideo("v1", "One", "", "", 1920, 1080, 1, False, "",
                                       "https://cdn.coverr.co/1.mp4")]
        def search_audios(self, *args):
            calls.append(("audio", args))
            return [coverr.CoverrTrack("a1", "Track", "corporate", "", 10, "",
                                       "https://cdn.coverr.co/a.wav", "a.wav")]
    monkeypatch.setattr(coverr, "CoverrClient", FakeClient)
    monkeypatch.setattr(coverr, "Settings", Mock(load=lambda *args, **kwargs: Settings(coverr_api_key="k")))
    monkeypatch.setattr(coverr, "_saved_video_ids", lambda folder: set())
    monkeypatch.setattr(coverr, "_saved_track_ids", lambda folder: set())
    saved = []
    monkeypatch.setattr(coverr, "save_video", lambda *args: saved.append(args) or Path("video.mp4"))
    monkeypatch.setattr(coverr, "save_track", lambda *args: saved.append(args) or Path("a.wav"))

    assert coverr.main(["download", "--query", "city", "--orientation", "portrait", "--limit", "2"]) == 0
    assert calls[-1] == ("video", ("city", "portrait", 2))
    assert len(saved) == 1
    saved.clear()
    assert coverr.main(["download", "--type", "audio", "--query", "music", "--genre", "corporate",
                        "--limit", "3", "--dry-run"]) == 0
    assert calls[-1] == ("audio", ("music", "corporate", 3))
    assert saved == []


def test_options_status_counts_the_coverr_key(monkeypatch, tmp_path):
    from app.options import OptionService
    service = OptionService(tmp_path)
    monkeypatch.setattr(service, "settings", lambda: Settings(coverr_api_key="c", fallback_cards=False))
    stock = next(item for item in service.status() if item["name"] == "Stock footage")
    assert stock["ok"] is True
    assert "COVERR_API_KEY" in stock["hint"]
