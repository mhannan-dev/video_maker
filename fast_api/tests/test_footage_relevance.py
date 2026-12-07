"""improve-stock-footage-relevance: candidates compete on query match; full local match; head-noun retry."""
from unittest.mock import Mock

import pytest

from pipeline import broll, local_library, stock_search
from pipeline.config import Settings
from pipeline.workspace import Workspace

KEYS = dict(pexels_api_key="pexels-test-key", pixabay_api_key="pixabay-test-key",
            coverr_api_key="coverr-test-key")


def item(provider, number, description="", width=1920, height=1080, kind="video", library_file=""):
    visual = broll.Visual(provider, str(number), f"https://example.com/{number}", "Author", "query",
                          "https://media.example/file.mp4", width, height, description, 30, 10, kind=kind)
    visual.library_file = library_file
    return visual


@pytest.fixture
def providers(monkeypatch):
    """Every search returns nothing unless a test sets its return value."""
    mocks = {}
    for name in ("search_pexels", "search_pixabay", "search_coverr", "search_commons", "search_archive",
                 "search_pexels_photos", "search_pixabay_photos", "search_unsplash",
                 "search_commons_photos", "search_archive_photos"):
        mocks[name] = Mock(return_value=[])
        monkeypatch.setattr(broll, name, mocks[name])
    mocks["search_local"] = Mock(return_value=[])
    monkeypatch.setattr(local_library, "search_local", mocks["search_local"])
    return mocks


# 1.1 shared matching

@pytest.mark.parametrize("keyword,expected", [
    ("chemical ripened mango", "mango"),
    ("motivational applause", "applause"),
    ("rain street slow motion", "street"),
    ("city traffic footage", "traffic"),
    ("ocean close up", "ocean"),
    ("mango", "mango"),
    ("time-lapse", "time-lapse"),
    ("", ""),
])
def test_head_word_is_the_last_meaningful_word(keyword, expected):
    assert broll.head_word(keyword) == expected


def test_query_match_is_the_share_of_query_words_found():
    assert local_library.query_match("office workers", "An office worker at a desk") == 1.0
    assert local_library.query_match("corporate layoffs", "glass corporate buildings") == 0.5
    assert local_library.query_match("the a of", "anything") == 0.0
    assert local_library.query_match("ocean", "") == 0.0


def test_visual_text_uses_description_page_name_and_library_file_not_keyword():
    visual = broll.Visual("pexels", "1", "https://www.pexels.com/video/man-walking-in-rain-123/", "A",
                          "secret query echo", "https://media.example/1.mp4", 1920, 1080, "wet street")
    visual.library_file = "free-stock-video/foggy-night-city.mp4"
    text = local_library.visual_text(visual)
    assert "wet street" in text and "man walking in rain" in text and "foggy-night-city" in text
    assert "echo" not in text


# 2.1 standard search

def test_a_better_matching_later_provider_wins(providers):
    providers["search_pixabay"].return_value = [item("pixabay", 1, "office")]
    providers["search_coverr"].return_value = [item("coverr", 2, "office worker laptop")]
    found = broll.source_scene({"visual_keyword": "office worker"}, 1, Settings(**KEYS), set())
    assert (found.provider, found.video_id) == ("coverr", "2")
    assert providers["search_pexels"].call_count == 1


def test_public_archives_are_not_searched_when_a_keyed_provider_answers(providers):
    providers["search_pixabay"].return_value = [item("pixabay", 1, "harbour")]
    found = broll.source_scene({"visual_keyword": "container port"}, 1, Settings(**KEYS), set())
    assert found.provider == "pixabay"
    providers["search_commons"].assert_not_called()
    providers["search_archive"].assert_not_called()


def test_public_archives_answer_when_keyed_providers_have_nothing(providers):
    providers["search_commons"].return_value = [item("wikimedia", "c1", "container port")]
    found = broll.source_scene({"visual_keyword": "container port"}, 1, Settings(**KEYS), set())
    assert found.provider == "wikimedia"
    providers["search_archive"].assert_not_called()


def test_partial_local_match_competes_with_online(providers):
    providers["search_local"].return_value = [
        item("mixkit", "l1", "glass corporate buildings", library_file="free-stock-video/city.mp4")]
    providers["search_pexels"].return_value = [item("pexels", 7, "corporate layoffs office")]
    found = broll.source_scene({"visual_keyword": "corporate layoffs"}, 1, Settings(**KEYS), set())
    assert (found.provider, found.video_id) == ("pexels", "7")


def test_full_local_match_is_used_without_online_search(providers):
    providers["search_local"].return_value = [
        item("pexels", "l2", "", library_file="free-stock-video/pexels-humanoid-robot-ai.mp4")]
    found = broll.source_scene({"visual_keyword": "humanoid robot"}, 1, Settings(**KEYS), set())
    assert found.video_id == "l2"
    for name in ("search_pexels", "search_pixabay", "search_coverr", "search_commons", "search_archive"):
        providers[name].assert_not_called()


def test_equal_matches_prefer_a_clip_that_fits_the_canvas(providers):
    providers["search_pexels"].return_value = [item("pexels", 1, "ocean waves", 1920, 1080)]
    providers["search_pixabay"].return_value = [item("pixabay", 2, "ocean waves", 1080, 1920)]
    found = broll.source_scene({"visual_keyword": "ocean waves"}, 1,
                               Settings(**KEYS, video_format="vertical"), set())
    assert found.video_id == "2"


def test_equal_matches_and_shapes_follow_provider_then_result_order(providers):
    providers["search_pexels"].return_value = [item("pexels", 1, "ocean"), item("pexels", 2, "ocean waves")]
    providers["search_pixabay"].return_value = [item("pixabay", 3, "ocean waves")]
    found = broll.source_scene({"visual_keyword": "ocean waves"}, 1, Settings(**KEYS), set())
    assert (found.provider, found.video_id) == ("pexels", "2")


def test_used_candidates_are_skipped_before_ranking(providers):
    providers["search_pexels"].return_value = [item("pexels", 1, "ocean waves")]
    providers["search_pixabay"].return_value = [item("pixabay", 2, "ocean")]
    found = broll.source_scene({"visual_keyword": "ocean waves"}, 1, Settings(**KEYS), {("pexels", "1")})
    assert found.video_id == "2"


def test_retry_uses_the_head_noun_after_filler_words(providers):
    providers["search_pexels"].side_effect = lambda query, *_: (
        [item("pexels", 9, "street")] if query == "street" else [])
    found = broll.source_scene({"visual_keyword": "rain street slow motion"}, 1,
                               Settings(**KEYS, fallback_photos=False), set())
    assert found.video_id == "9"
    assert [call.args[0] for call in providers["search_pexels"].call_args_list] == [
        "rain street slow motion", "street"]


def test_choice_is_logged_without_urls(providers, caplog):
    providers["search_pexels"].return_value = [item("pexels", 1, "ocean waves")]
    with caplog.at_level("INFO", logger="pipeline.broll"):
        broll.source_scene({"visual_keyword": "ocean waves"}, 3, Settings(**KEYS), set())
    assert "Scene 3: chose pexels 1 for 'ocean waves' (match 100%, 1 candidates)" in caplog.messages
    assert not any("http" in message for message in caplog.messages)


# 3.1 intelligent search

class FakeEmbedder:
    identity = "offline-relevance-test"

    def encode(self, texts, query=False):
        return [[1.0, 0.0] if query or "layoff" in text else [0.0, 1.0] for text in texts]


def _intelligent(monkeypatch, tmp_path, local, online):
    monkeypatch.setattr(stock_search, "plan_scene", Mock(return_value={
        "context": "people leaving an office after layoffs", "queries": ["corporate layoffs"]}))
    monkeypatch.setattr(local_library, "search_local", Mock(return_value=local))
    pexels = Mock(return_value=online)
    monkeypatch.setattr(broll, "search_pexels", pexels)
    for name in ("search_pixabay", "search_coverr", "search_commons", "search_archive"):
        monkeypatch.setattr(broll, name, Mock(return_value=[]))
    result = stock_search.intelligent_candidates(
        {"narration": "Layoffs hit the company", "visual_keyword": "corporate layoffs"}, 1,
        Settings(stock_search_mode="intelligent", pexels_api_key="pexels-test-key"),
        Workspace.create(tmp_path, "relevance"), set(), embedder=FakeEmbedder())
    return result, pexels


def test_intelligent_partial_local_match_is_ranked_with_online(monkeypatch, tmp_path):
    local = item("mixkit", "l1", "glass corporate buildings", library_file="free-stock-video/city.mp4")
    online = item("pexels", 7, "corporate layoffs office boxes")
    result, pexels = _intelligent(monkeypatch, tmp_path, [local], [online])
    assert pexels.call_count == 1
    assert [clip.video_id for clip in result] == ["7", "l1"]


def test_intelligent_full_local_match_skips_online(monkeypatch, tmp_path):
    local = item("mixkit", "l1", "corporate layoffs", library_file="free-stock-video/layoffs.mp4")
    result, pexels = _intelligent(monkeypatch, tmp_path, [local], [item("pexels", 7, "corporate layoffs")])
    pexels.assert_not_called()
    assert [clip.video_id for clip in result] == ["l1"]
