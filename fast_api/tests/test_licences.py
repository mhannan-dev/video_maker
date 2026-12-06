from pipeline import broll, effects, licences, local_library
from pipeline.config import Settings


def test_registry_is_versioned_complete_and_covers_sources():
    expected = {"pexels", "pixabay", "unsplash", "coverr", "wikimedia", "archive",
                "mixkit", "local", "library", "user", "generated", "replicate",
                "youtube-audio-library"}
    assert expected <= set(licences.REGISTRY)
    for provider, item in licences.REGISTRY.items():
        assert item["id"] == provider and item["version"] == licences.REGISTRY_VERSION
        assert isinstance(item["name"], str)
        assert isinstance(item["url"], str)
        assert item["attribution"] in {"required", "requested", "none"}
        assert isinstance(item["obligations"], list)


def test_allowed_rejects_unknown_or_noncommercial_sources():
    for provider in licences.REGISTRY:
        assert licences.allowed(provider)
    assert not licences.allowed("unknown")
    licences.REGISTRY["pexels"]["commercial_use"] = False
    try:
        assert not licences.allowed("pexels")
    finally:
        licences.REGISTRY["pexels"]["commercial_use"] = True


def test_fields_and_ensure_fill_only_missing_values():
    clip = broll.Visual("local", "x", "", "Author", "cargo", "https://example.com/x.mp4",
                        1920, 1080, kind="video",
                        license_id="unknown", license_name="Unknown licence")
    assert licences.ensure(clip) is True
    assert clip.license_id == "unknown" and clip.license_name == "Unknown licence"
    assert clip.license_version == licences.REGISTRY_VERSION
    assert clip.attribution == "none"
    assert clip.license_url == ""
    assert licences.ensure(broll.Visual("missing", "y", "", "", "", "https://example.com/y.mp4",
                                        1920, 1080, kind="video")) is False


def test_source_scene_records_licence_version(monkeypatch):
    clip = broll.Visual("pexels", "1", "https://example.com/1", "A", "cargo",
                        "https://example.com/1.mp4", 1920, 1080, kind="video")
    monkeypatch.setattr(local_library, "search_local", lambda query, key, settings: [])
    monkeypatch.setattr(broll, "search_pexels", lambda query, key, settings: [clip])
    found = broll.source_scene({"visual_keyword": "cargo ship"}, 1,
                               Settings(pexels_api_key="p"), set())
    assert found.license_id == "pexels"
    assert found.license_version == licences.REGISTRY_VERSION
    assert found.license_url == "https://www.pexels.com/license/"
    assert found.attribution == "requested"


def test_cutaway_and_fill_records_include_licence_version(monkeypatch):
    clip = broll.Visual("pexels", "2", "https://example.com/2", "B", "port",
                        "https://example.com/2.mp4", 1920, 1080, kind="video")
    public = effects.public_cutaway({"provider": "pexels", "video_id": "2",
                                     "page_url": "https://example.com/2", "author": "B",
                                     "keyword": "port", "license_name": "Pexels License",
                                     "license_id": "pexels",
                                     "license_version": licences.REGISTRY_VERSION,
                                     "attribution": "requested",
                                     "license_url": "https://www.pexels.com/license/"})
    assert public["license_version"] == licences.REGISTRY_VERSION


def test_local_library_file_with_unregistered_provider_is_allowed_and_flagged():
    clip = broll.Visual("videvo", "v1", "", "", "city", "C:/lib/v1.mp4", 1920, 1080, kind="video",
                        library_file="free-stock-video/v1.mp4", license_id="unknown",
                        license_name="Unknown licence", attribution="check")
    assert not licences.allowed("videvo")
    assert licences.allowed_clip(clip)
    assert licences.ensure(clip) is True
    assert clip.license_id == "unknown" and clip.attribution == "check"
    assert clip.license_version == licences.REGISTRY_VERSION
    online = broll.Visual("videvo", "v2", "", "", "city", "https://example.com/v2.mp4", 1920, 1080)
    assert not licences.allowed_clip(online)


def test_scene_providers_gate_each_provider_by_its_own_name(monkeypatch):
    settings = Settings(pexels_api_key="p", pixabay_api_key="x", coverr_api_key="c")
    monkeypatch.setitem(licences.REGISTRY["pixabay"], "commercial_use", False)
    searches = [search for _key, search in broll._scene_providers(settings, "video")]
    assert broll.search_pexels in searches and broll.search_coverr in searches
    assert broll.search_pixabay not in searches
    photo_searches = [search for _key, search in broll._scene_providers(settings, "photo")]
    assert broll.search_pixabay_photos not in photo_searches


def test_unsplash_download_tracking_runs_from_registry_obligation(monkeypatch):
    calls = []
    monkeypatch.setattr(broll, "trigger_unsplash_download", lambda clip, key: calls.append((clip.video_id, key)))
    unsplash = broll.Visual("unsplash", "u1", "", "", "sky", "https://example.com/u1.jpg", 1920, 1080)
    pexels = broll.Visual("pexels", "p1", "", "", "sky", "https://example.com/p1.mp4", 1920, 1080)
    broll.fulfil_obligations(unsplash, Settings(unsplash_access_key="k"))
    broll.fulfil_obligations(pexels, Settings(unsplash_access_key="k"))
    assert calls == [("u1", "k")]
