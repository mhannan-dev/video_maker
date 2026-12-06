import pytest

from pipeline import script_hints
from pipeline.config import Settings


def script(narration, keyword):
    return {"title": "Hint test", "scenes": [{"narration": narration, "visual_keyword": keyword}]}


@pytest.fixture(autouse=True)
def no_library(monkeypatch):
    monkeypatch.setattr(script_hints, "search_local", lambda *_: [])


@pytest.mark.parametrize(("language", "narration"), [("bn", "একটি"), ("en", "One")])
def test_narration_too_short_uses_language_rate(language, narration):
    hints = script_hints.evaluate_script(script(narration, "container port"), 5, language, Settings())
    assert any(hint["field"] == "narration" and hint["code"] == "too_short" for hint in hints)


@pytest.mark.parametrize(("language", "narration"), [
    ("bn", " ".join(["শব্দ"] * 16)), ("en", " ".join(["word"] * 21)),
])
def test_narration_too_long_uses_language_rate(language, narration):
    hints = script_hints.evaluate_script(script(narration, "container port"), 20, language, Settings())
    assert any(hint["field"] == "narration" and hint["code"] == "too_long" for hint in hints)


@pytest.mark.parametrize(("keyword", "code"), [
    ("ship", "too_short"), ("container port freight ship harbor logistics", "too_long"),
    ("growth future", "abstract"), ("শেয়ার বাজার", "not_english"),
])
def test_visual_keyword_hints(keyword, code):
    hints = script_hints.evaluate_script(script("একটি গল্প বলা হচ্ছে", keyword), 5, "bn", Settings())
    assert any(hint["field"] == "visual_keyword" and hint["code"] == code for hint in hints)


@pytest.mark.parametrize("language", ["bn", "en"])
def test_repeated_keyword_is_trimmed_and_case_insensitive(language):
    value = {"title": "Repeat", "scenes": [
        {"narration": "A narrator speaks clearly now", "visual_keyword": "Cargo Ship Port"},
        {"narration": "Another narrator speaks clearly now", "visual_keyword": " cargo ship port "},
    ]}
    hints = script_hints.evaluate_script(value, 5, language, Settings())
    assert any(hint["scene"] == 2 and hint["code"] == "repeated" for hint in hints)


@pytest.mark.parametrize("digits", ["২০২৬", "2026"])
def test_bangla_narration_with_digits_gets_spelling_hint(digits):
    hints = script_hints.evaluate_script(script(f"সাল {digits} খুব গুরুত্বপূর্ণ", "busy city market"),
                                         5, "bn", Settings())
    assert any(hint["field"] == "narration" and hint["code"] == "digits" for hint in hints)


def test_english_narration_digits_do_not_get_bangla_hint():
    hints = script_hints.evaluate_script(script("In 2026 markets shift quickly", "busy city market"),
                                         5, "en", Settings())
    assert not any(hint["code"] == "digits" for hint in hints)


def test_local_match_is_positive_and_contains_no_path(monkeypatch):
    monkeypatch.setattr(script_hints, "search_local", lambda *_: [type("Match", (), {"library_file": "private/ship.mp4"})()])
    hints = script_hints.evaluate_script(script("শব্দগুলো এখানে বলা হচ্ছে", "cargo ship port"), 5, "bn", Settings())
    match = next(hint for hint in hints if hint["code"] == "local_match")
    assert match["scene"] == 1 and "private" not in match["message"]


@pytest.mark.parametrize(("language", "words"), [("bn", 10), ("en", 10)])
def test_total_spoken_duration_mismatch(language, words):
    narration = " ".join(["শব্দ" if language == "bn" else "word"] * words)
    hints = script_hints.evaluate_script(script(narration, "busy city market"), 10, language, Settings())
    assert any(hint["scene"] is None and hint["field"] == "script"
               and hint["code"] == "duration_mismatch" for hint in hints)


@pytest.mark.parametrize(("language", "words"), [("bn", 18), ("en", 25)])
def test_total_spoken_duration_inside_fifteen_percent_has_no_mismatch(language, words):
    narration = " ".join(["শব্দ" if language == "bn" else "word"] * words)
    hints = script_hints.evaluate_script(script(narration, "busy city market"), 10, language, Settings())
    assert not any(hint["code"] == "duration_mismatch" for hint in hints)
