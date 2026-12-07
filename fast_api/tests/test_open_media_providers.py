import json
from unittest.mock import Mock

import pytest
import requests

from pipeline import broll
from pipeline import stock_search
from pipeline.media_credits import write_media_credits
from pipeline.config import Settings
from pipeline.workspace import Workspace, read_json


def test_commons_video_search_maps_file_metadata_and_bounds_request(monkeypatch):
    response = Mock()
    response.json.return_value = {"query": {"pages": [{
        "pageid": 123, "title": "File:Container port.webm", "imageinfo": [{
            "url": "https://upload.wikimedia.org/container.webm", "mime": "video/webm",
            "width": 1920, "height": 1080, "extmetadata": {
                "LicenseShortName": {"value": "CC BY-SA 4.0"},
                "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0/"},
                "Artist": {"value": "<a>Creator Name</a>"},
                "ObjectName": {"value": "Container port"},
            },
        }],
    }]}}
    get = Mock(return_value=response)
    monkeypatch.setattr(broll.requests, "get", get)

    result = broll.search_commons("container port", None, Settings())

    assert len(result) == 1
    visual = result[0]
    assert (visual.provider, visual.video_id, visual.kind) == ("wikimedia", "123", "video")
    assert visual.page_url == "https://commons.wikimedia.org/wiki/File:Container_port.webm"
    assert (visual.author, visual.license_id, visual.attribution) == (
        "Creator Name", "cc-by-sa-4.0", "required")
    assert visual.license_url == "https://creativecommons.org/licenses/by-sa/4.0/"
    assert get.call_args.args[0] == broll.COMMONS_API
    assert get.call_args.kwargs["params"]["gsrlimit"] == 10
    assert get.call_args.kwargs["params"]["gsrsearch"] == "container port filetype:video"
    assert get.call_args.kwargs["headers"]["User-Agent"] == broll.OPEN_MEDIA_USER_AGENT


def test_commons_skips_bad_dimensions_mime_and_unknown_rights(monkeypatch):
    page = {"pageid": 1, "title": "File:unknown.webm", "imageinfo": [{
        "url": "https://upload.wikimedia.org/unknown.webm", "mime": "video/webm",
        "width": 1920, "height": 1080, "extmetadata": {
            "LicenseShortName": {"value": "Custom permission"},
            "LicenseUrl": {"value": ""}, "Artist": {"value": "Creator"},
        },
    }]}
    bad_mime = {"pageid": 2, "title": "File:script.exe", "imageinfo": [{
        "url": "https://example.invalid/file", "mime": "application/octet-stream",
        "width": 1920, "height": 1080, "extmetadata": {},
    }]}
    response = Mock()
    response.json.return_value = {"query": {"pages": [page, bad_mime]}}
    monkeypatch.setattr(broll.requests, "get", Mock(return_value=response))

    assert broll.search_commons("trade", None, Settings()) == []


def test_archive_search_fetches_only_bounded_item_metadata_and_selects_hd_file(monkeypatch):
    search_response, metadata_response = Mock(), Mock()
    search_response.json.return_value = {"response": {"docs": [{
        "identifier": "container-film", "title": "Container Film",
    }]}}
    metadata_response.json.return_value = {
        "metadata": {"title": "Container Film", "creator": "Archive Creator",
                     "licenseurl": "https://creativecommons.org/publicdomain/zero/1.0/"},
        "files": [
            {"name": "container film.mp4", "format": "MPEG4", "source": "original",
             "width": "1920", "height": "1080"},
            {"name": "container.xml", "format": "Metadata", "source": "original"},
        ],
    }
    get = Mock(side_effect=[search_response, metadata_response])
    monkeypatch.setattr(broll.requests, "get", get)

    result = broll.search_archive("container port", None, Settings())

    assert len(result) == 1
    visual = result[0]
    assert (visual.provider, visual.video_id, visual.kind) == ("archive", "container-film", "video")
    assert visual.download_url == "https://archive.org/download/container-film/container%20film.mp4"
    assert (visual.author, visual.license_name, visual.license_id, visual.attribution) == (
        "Archive Creator", "CC0 1.0", "cc0-1.0", "requested")
    assert visual.page_url == "https://archive.org/details/container-film"
    assert get.call_args_list[0].kwargs["params"]["rows"] == 10
    assert "mediatype:movies" in get.call_args_list[0].kwargs["params"]["q"]
    assert get.call_args_list[0].kwargs["headers"]["User-Agent"] == broll.OPEN_MEDIA_USER_AGENT
    assert get.call_args_list[1].args[0] == "https://archive.org/metadata/container-film"


@pytest.mark.parametrize("license_url,filename,width,height", [
    ("", "clip.mp4", "1920", "1080"),
    ("https://creativecommons.org/licenses/by-nc/4.0/", "clip.mp4", "1920", "1080"),
    # Archive accepts only CC0 / Public Domain: uploader-declared CC BY(-SA) is not trusted.
    ("https://creativecommons.org/licenses/by/4.0/", "clip.mp4", "1920", "1080"),
    ("https://creativecommons.org/licenses/by-sa/4.0/", "clip.mp4", "1920", "1080"),
    ("https://creativecommons.org/publicdomain/zero/1.0/", "clip.avi", "1920", "1080"),
    ("https://creativecommons.org/publicdomain/zero/1.0/", "clip.mp4", "", "1080"),
])
def test_archive_skips_unknown_rights_unsupported_files_and_missing_dimensions(
        monkeypatch, license_url, filename, width, height):
    search_response, metadata_response = Mock(), Mock()
    search_response.json.return_value = {"response": {"docs": [{"identifier": "archive-item"}]}}
    metadata_response.json.return_value = {
        "metadata": {"licenseurl": license_url, "creator": "Creator"},
        "files": [{"name": filename, "source": "original", "width": width, "height": height}],
    }
    monkeypatch.setattr(broll.requests, "get", Mock(side_effect=[search_response, metadata_response]))

    assert broll.search_archive("business", None, Settings()) == []


def test_archive_query_escapes_lucene_syntax():
    query = broll._archive_query('trade" OR mediatype:movies', "video")
    assert query.startswith('mediatype:movies AND (title:"')
    assert " OR mediatype:movies" not in query


def test_archive_provider_propagates_api_failure_for_fallback_layer(monkeypatch):
    monkeypatch.setattr(broll.requests, "get", Mock(side_effect=requests.ConnectionError("offline")))
    with pytest.raises(requests.RequestException):
        broll.search_archive("business", None, Settings())


def _visual(provider, identifier, kind="video"):
    return broll.Visual(provider, identifier, f"https://{provider}.example/item/{identifier}",
        "Creator", "container port", f"https://media.example/{identifier}.mp4", 1920, 1080,
        "Container ship at a port", 30, 10, kind=kind, license_name="CC BY 4.0",
        license_id="cc-by-4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution="required")


class _Embedder:
    identity = "open-media-test"

    def encode(self, texts, query=False):
        return [[1.0, 0.0] for _ in texts]


def test_intelligent_search_pools_both_public_video_providers(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "intelligent-open-search")
    monkeypatch.setattr(stock_search, "plan_scene", Mock(return_value={
        "context": "Container ship at port", "queries": ["container port"]}))
    commons = Mock(return_value=[_visual("wikimedia", "commons-1")])
    archive = Mock(return_value=[_visual("archive", "archive-1")])
    monkeypatch.setattr(broll, "search_commons", commons)
    monkeypatch.setattr(broll, "search_archive", archive)

    results = stock_search.intelligent_candidates({"narration": "Ships carry trade"}, 1,
        Settings(stock_search_mode="intelligent"), ws, set(), embedder=_Embedder())

    assert {item.provider for item in results} == {"wikimedia", "archive"}
    commons.assert_called_once()
    archive.assert_called_once()
    assert all(item.ranking["total"] >= 0 for item in results)


def test_intelligent_search_excludes_used_and_below_minimum_candidates(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "intelligent-filter")
    monkeypatch.setattr(stock_search, "plan_scene", Mock(return_value={
        "context": "Container port", "queries": ["container port"]}))
    used_visual = _visual("wikimedia", "already-used")
    low_resolution = _visual("archive", "too-small")
    low_resolution.width, low_resolution.height = 640, 360
    monkeypatch.setattr(broll, "search_commons", Mock(return_value=[used_visual]))
    monkeypatch.setattr(broll, "search_archive", Mock(return_value=[low_resolution]))

    with pytest.raises(RuntimeError, match="No footage meets minimum quality"):
        stock_search.intelligent_candidates({"narration": "trade"}, 1,
            Settings(stock_search_mode="intelligent", stock_min_short_side=720), ws,
            {("wikimedia", "already-used")}, embedder=_Embedder())


def test_intelligent_search_retries_next_public_candidate_after_download_failure(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "intelligent-retry")
    monkeypatch.setattr(stock_search, "plan_scene", Mock(return_value={
        "context": "Container port", "queries": ["container port"]}))
    monkeypatch.setattr("pipeline.stock_embeddings.LocalEmbedder", lambda _root: _Embedder())
    monkeypatch.setattr(broll, "search_commons", Mock(return_value=[_visual("wikimedia", "commons-1")]))
    monkeypatch.setattr(broll, "search_archive", Mock(return_value=[_visual("archive", "archive-1")]))

    def download(url, path, **_kwargs):
        if "archive-1" in url:
            raise requests.ConnectionError("signed media URL failed")
        path.write_bytes(b"valid-video")

    monkeypatch.setattr(broll, "download", download)
    monkeypatch.setattr(broll, "probe", Mock(return_value={"streams": [
        {"codec_type": "video", "width": 1920, "height": 1080}]}))
    monkeypatch.setattr("pipeline.scene_fill.attach_fill", Mock(return_value=None))
    monkeypatch.setattr("pipeline.effects.source_cutaways", Mock())

    records = broll.source_broll({"scenes": [{"visual_keyword": "container port",
        "narration": "Trade reaches the port."}]},
        Settings(stock_search_mode="intelligent", fallback_cards=False), ws)

    assert records[0]["provider"] == "wikimedia"


def test_intelligent_open_photo_fallback_downloads_photo_record(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "intelligent-photo")
    monkeypatch.setattr(stock_search, "plan_scene", Mock(return_value={
        "context": "Container port", "queries": ["container port"]}))
    monkeypatch.setattr("pipeline.stock_embeddings.LocalEmbedder", lambda _root: _Embedder())
    monkeypatch.setattr(broll, "search_commons", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_archive", Mock(return_value=[]))
    photo = _visual("wikimedia", "commons-photo", "photo")
    monkeypatch.setattr(broll, "search_commons_photos", Mock(return_value=[photo]))
    monkeypatch.setattr(broll, "search_archive_photos", Mock(return_value=[]))
    monkeypatch.setattr(broll, "download", lambda _url, path, **_kwargs: path.write_bytes(b"jpeg"))
    monkeypatch.setattr("pipeline.scene_fill.attach_fill", Mock(return_value=None))
    monkeypatch.setattr("pipeline.effects.source_cutaways", Mock())

    records = broll.source_broll({"scenes": [{"visual_keyword": "container port",
        "narration": "Trade reaches the port."}]},
        Settings(stock_search_mode="intelligent", fallback_cards=False), ws)

    assert records[0]["kind"] == "photo" and records[0]["provider"] == "wikimedia"
    assert (ws.root / records[0]["file"]).is_file()


def test_standard_search_keeps_pexels_ahead_of_open_providers(monkeypatch):
    pexels = _visual("pexels", "1")
    commons, archive = Mock(return_value=[_visual("wikimedia", "2")]), Mock(return_value=[])
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[pexels]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_commons", commons)
    monkeypatch.setattr(broll, "search_archive", archive)

    result = broll.source_scene({"visual_keyword": "container port"}, 1,
        Settings(pexels_api_key="test-key", fallback_cards=False), set())

    assert result.provider == "pexels"
    commons.assert_not_called()
    archive.assert_not_called()


def test_standard_search_uses_archive_after_empty_commons(monkeypatch):
    commons = Mock(return_value=[])
    archive_visual = _visual("archive", "ia-item")
    archive = Mock(return_value=[archive_visual])
    monkeypatch.setattr(broll, "search_commons", commons)
    monkeypatch.setattr(broll, "search_archive", archive)

    result = broll.source_scene({"visual_keyword": "container port"}, 1,
        Settings(fallback_cards=False), set())

    assert result is archive_visual
    commons.assert_called_once()
    archive.assert_called_once()


def test_standard_search_prefers_configured_photo_providers_before_open(monkeypatch):
    monkeypatch.setattr("pipeline.local_library.search_local", Mock(return_value=[]))
    for name in ("search_pexels", "search_pixabay", "search_commons", "search_archive"):
        monkeypatch.setattr(broll, name, Mock(return_value=[]))
    pexels_photo = _visual("pexels", "pexels-photo", "photo")
    monkeypatch.setattr(broll, "search_pexels_photos", Mock(return_value=[pexels_photo]))
    pixabay_photos = Mock(return_value=[])
    unsplash = Mock(return_value=[])
    commons_photos = Mock(return_value=[])
    archive_photos = Mock(return_value=[])
    monkeypatch.setattr(broll, "search_pixabay_photos", pixabay_photos)
    monkeypatch.setattr(broll, "search_unsplash", unsplash)
    monkeypatch.setattr(broll, "search_commons_photos", commons_photos)
    monkeypatch.setattr(broll, "search_archive_photos", archive_photos)

    result = broll.source_scene({"visual_keyword": "container port"}, 1,
        Settings(pexels_api_key="p", pixabay_api_key="q", unsplash_access_key="u",
                 fallback_photos=True, fallback_cards=False), set())

    assert result is pexels_photo
    # Keyed photo providers compete; the open archives are not searched while one answers.
    pixabay_photos.assert_called_once()
    unsplash.assert_called_once()
    commons_photos.assert_not_called()
    archive_photos.assert_not_called()


def test_standard_search_uses_open_photos_after_configured_photo_providers(monkeypatch):
    monkeypatch.setattr("pipeline.local_library.search_local", Mock(return_value=[]))
    for name in ("search_pexels", "search_pixabay", "search_commons", "search_archive"):
        monkeypatch.setattr(broll, name, Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pexels_photos", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay_photos", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_unsplash", Mock(return_value=[]))
    photo = _visual("wikimedia", "commons-photo", "photo")
    monkeypatch.setattr(broll, "search_commons_photos", Mock(return_value=[photo]))
    archive_photos = Mock(return_value=[])
    monkeypatch.setattr(broll, "search_archive_photos", archive_photos)

    result = broll.source_scene({"visual_keyword": "container port"}, 1,
        Settings(pexels_api_key="p", pixabay_api_key="q", unsplash_access_key="u",
                 fallback_photos=True, fallback_cards=False), set())

    assert result is photo
    archive_photos.assert_not_called()


def test_standard_search_does_not_query_photos_when_a_later_video_provider_succeeds(monkeypatch):
    monkeypatch.setattr("pipeline.local_library.search_local", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[]))
    video = _visual("wikimedia", "commons-video")
    monkeypatch.setattr(broll, "search_commons", Mock(return_value=[video]))
    monkeypatch.setattr(broll, "search_archive", Mock(return_value=[]))
    pexels_photos = Mock(return_value=[])
    monkeypatch.setattr(broll, "search_pexels_photos", pexels_photos)

    result = broll.source_scene({"visual_keyword": "container port"}, 1,
        Settings(pexels_api_key="p", pixabay_api_key="q", fallback_photos=True,
                 fallback_cards=False), set())

    assert result is video
    pexels_photos.assert_not_called()


def test_standard_search_continues_after_commons_provider_error(monkeypatch, caplog):
    monkeypatch.setattr(broll, "search_commons", Mock(side_effect=requests.ConnectionError(
        "private response https://commons.wikimedia.org/with-secret")))
    archive = Mock(return_value=[_visual("archive", "available-item")])
    monkeypatch.setattr(broll, "search_archive", archive)

    result = broll.source_scene({"visual_keyword": "finance"}, 1,
        Settings(fallback_cards=False), set())

    assert result.provider == "archive"
    assert archive.called
    assert "with-secret" not in caplog.text and "commons.wikimedia.org/with-secret" not in caplog.text


def test_archive_malformed_payload_is_an_empty_result(monkeypatch):
    response = Mock()
    response.json.return_value = {"response": {"docs": ["not-an-item"]}}
    monkeypatch.setattr(broll.requests, "get", Mock(return_value=response))
    assert broll.search_archive("finance", None, Settings()) == []


def test_standard_search_continues_after_archive_error_without_logging_urls(monkeypatch, caplog):
    monkeypatch.setattr("pipeline.local_library.search_local", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_commons", Mock(return_value=[]))
    monkeypatch.setattr(broll, "search_archive", Mock(side_effect=requests.ConnectionError(
        "private response https://archive.org/download/item?token=secret")))

    result = broll.source_scene({"visual_keyword": "finance"}, 1,
        Settings(fallback_cards=True), set())

    assert result.kind == "card"
    assert "secret" not in caplog.text and "archive.org/download" not in caplog.text


def test_commons_malformed_payload_is_an_empty_result(monkeypatch):
    response = Mock()
    response.json.return_value = None
    monkeypatch.setattr(broll.requests, "get", Mock(return_value=response))
    assert broll.search_commons("finance", None, Settings()) == []


def test_open_provider_photo_is_used_only_after_video_tier_is_empty(monkeypatch):
    commons_video, archive_video = Mock(return_value=[]), Mock(return_value=[])
    photo = _visual("wikimedia", "photo-1", "photo")
    commons_photo = Mock(return_value=[photo])
    monkeypatch.setattr(broll, "search_commons", commons_video)
    monkeypatch.setattr(broll, "search_archive", archive_video)
    monkeypatch.setattr(broll, "search_commons_photos", commons_photo)

    result = broll.source_scene({"visual_keyword": "container port"}, 1,
        Settings(fallback_photos=True, fallback_cards=False), set())

    assert result is photo and result.kind == "photo"
    assert commons_video.called and archive_video.called and commons_photo.called


def test_intelligent_open_photo_fallback_follows_unsplash(monkeypatch, tmp_path):
    ws = Workspace.create(tmp_path, "intelligent-open-photo")
    monkeypatch.setattr(stock_search, "plan_scene", Mock(return_value={
        "context": "Container port", "queries": ["container port"]}))
    monkeypatch.setattr("pipeline.local_library.search_local", Mock(return_value=[]))
    for name in ("search_pexels", "search_pixabay", "search_commons", "search_archive"):
        monkeypatch.setattr(broll, name, Mock(return_value=[]))
    unsplash_photos = Mock(return_value=[])
    monkeypatch.setattr(broll, "search_unsplash", unsplash_photos)
    photo = _visual("wikimedia", "commons-photo", "photo")
    monkeypatch.setattr(broll, "search_commons_photos", Mock(return_value=[photo]))
    archive_photos = Mock(return_value=[])
    monkeypatch.setattr(broll, "search_archive_photos", archive_photos)

    result = stock_search.intelligent_candidates({"narration": "Ships carry trade"}, 1,
        Settings(stock_search_mode="intelligent", pexels_api_key="p",
                 pixabay_api_key="q", unsplash_access_key="u"),
        ws, set(), embedder=_Embedder())

    assert [item.provider for item in result] == ["wikimedia"]
    unsplash_photos.assert_called_once()
    archive_photos.assert_called_once()


@pytest.mark.parametrize("provider", ["wikimedia", "archive"])
def test_selected_open_media_source_has_license_provenance_but_no_media_url(monkeypatch, tmp_path, provider):
    ws = Workspace.create(tmp_path, "container-port")
    selected = _visual(provider, "123")
    monkeypatch.setattr(broll, "search_commons", Mock(return_value=[selected] if provider == "wikimedia" else []))
    monkeypatch.setattr(broll, "search_archive", Mock(return_value=[selected] if provider == "archive" else []))
    monkeypatch.setattr(broll, "download", lambda _url, path: path.write_bytes(b"video"))
    monkeypatch.setattr(broll, "probe", Mock(return_value={"streams": [
        {"codec_type": "video", "width": 1920, "height": 1080}]}))
    monkeypatch.setattr("pipeline.scene_fill.attach_fill", Mock(return_value=None))
    monkeypatch.setattr("pipeline.effects.source_cutaways", Mock())

    records = broll.source_broll({"scenes": [{"visual_keyword": "container port"}]},
        Settings(fallback_cards=False), ws)

    record = read_json(ws.sources)[0]
    assert records[0]["provider"] == provider
    assert record["license_name"] == "CC BY 4.0"
    assert record["license_id"] == "cc-by-4.0"
    assert record["license_url"] == selected.license_url
    assert record["attribution"] == "required"
    assert record["author"] == "Creator" and record["page_url"] == selected.page_url
    assert "download_url" not in record and "https://media.example/" not in ws.sources.read_text()


@pytest.mark.parametrize("provider", ["wikimedia", "archive"])
def test_media_credits_include_provider_license_music_and_review_notice(tmp_path, provider):
    destination = tmp_path / "result.credits.txt"
    write_media_credits([{
        "scene_index": 1, "provider": provider, "author": "Creator",
        "page_url": f"https://{provider}.example/details/item", "license_name": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/", "attribution": "required",
        "download_url": "https://private-media.example/signed.mp4",
    }, {"scene_index": 2, "provider": "generated"}], destination,
        "Market beat", "Music provided by Example")

    text = destination.read_text(encoding="utf-8")
    assert f"Creator — {provider}" in text
    assert "CC BY 4.0" in text and "Attribution required" in text
    assert "Market beat" in text and "Music provided by Example" in text
    assert "Review notice" in text
    assert "private-media" not in text and "signed.mp4" not in text


def test_media_credits_tolerate_legacy_source_records(tmp_path):
    destination = tmp_path / "legacy.credits.txt"
    write_media_credits([{"scene_index": 1, "provider": "pexels", "author": "Old Creator",
        "page_url": "https://www.pexels.com/video/old-clip", "license_url": "https://www.pexels.com/license/"}],
        destination)
    text = destination.read_text(encoding="utf-8")
    assert "Old Creator" in text and "https://www.pexels.com/license/" in text



@pytest.mark.parametrize("name,url,expected", [
    ("CC0 1.0", "", "cc0-1.0"),
    ("Public domain", "", "public-domain"),
    ("", "https://creativecommons.org/licenses/by/4.0/", "cc-by-4.0"),
    ("CC BY-SA 3.0", "", "cc-by-sa-3.0"),
    ("CC BY-NC 4.0", "", None),
    ("CC BY-ND 4.0", "", None),
    ("Not CC0; copyright reserved", "", None),
    ("Unknown license", "", None),
    ("", "", None),
])
def test_open_license_allowlist_is_conservative(name, url, expected):
    assert broll.normalize_open_license(name, url) == expected


def test_open_license_url_is_canonicalized_and_required_author_is_enforced():
    fields = broll._open_license_fields("CC BY 4.0", "https://untrusted.example/terms")
    assert fields[2] == "https://creativecommons.org/licenses/by/4.0/"
    assert broll._open_visual("archive", "item", "https://archive.org/details/item", "", "finance",
        "https://archive.org/download/item/file.mp4", 1920, 1080, "Finance clip",
        "CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/", "video") is None



def test_archive_accepts_public_domain_mark_but_commons_keeps_cc_by():
    pd = broll._open_visual("archive", "pd-item", "https://archive.org/details/pd-item", "", "port",
                            "https://archive.org/download/pd-item/a.mp4", 1920, 1080, "",
                            "", "https://creativecommons.org/publicdomain/mark/1.0/", "video")
    assert pd is not None and pd.license_id == "public-domain"
    by_args = ("Creator", "port", "https://example.org/a.mp4", 1920, 1080, "", "CC BY 4.0",
               "https://creativecommons.org/licenses/by/4.0/", "video")
    assert broll._open_visual("archive", "by", "https://archive.org/details/by", *by_args) is None
    commons = broll._open_visual("wikimedia", "1", "https://commons.wikimedia.org/wiki/File:a", *by_args)
    assert commons is not None and commons.license_id == "cc-by-4.0"


def test_credits_tell_creators_to_verify_archive_items(tmp_path):
    target = tmp_path / "credits.txt"
    write_media_credits([{"scene_index": 1, "provider": "archive", "video_id": "pd-item",
                              "author": "", "page_url": "https://archive.org/details/pd-item",
                              "license_id": "public-domain", "license_name": "Public Domain",
                              "attribution": "requested", "license_url": ""},
                             {"scene_index": 2, "provider": "wikimedia", "video_id": "1",
                              "author": "A", "page_url": "https://commons.wikimedia.org/wiki/File:a",
                              "license_id": "cc-by-4.0", "license_name": "CC BY 4.0",
                              "attribution": "required", "license_url": ""}], target)
    text = target.read_text(encoding="utf-8")
    assert text.count("verify its public-domain status") == 1
