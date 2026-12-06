"""Pure advisory checks for creator scripts before video generation."""

import re

from .languages import resolve
from .local_library import search_local

# This intentionally small starter vocabulary is easy to extend. Keywords made
# only from these vague concepts rarely identify camera-ready footage.
ABSTRACT_KEYWORDS = frozenset({
    "success", "growth", "hope", "future", "economy", "idea", "motivation",
    "love", "freedom", "change",
})

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_LATIN = re.compile(r"[A-Za-z]")
_DIGITS = re.compile(r"[0-9০-৯]")


def _hint(scene, field, code, message):
    return {"scene": scene, "field": field, "code": code, "message": message}


def evaluate_script(script, duration, language, settings):
    """Return ordered, non-blocking quality hints without changing the script."""
    language_info = resolve(language)
    hints = []
    total_words = 0
    previous_keyword = None

    for number, scene in enumerate(script["scenes"], 1):
        narration = scene["narration"]
        word_count = len(narration.split())
        total_words += word_count
        seconds = word_count / language_info.words_per_minute * 60
        if seconds < 2:
            hints.append(_hint(number, "narration", "too_short",
                               "This narration may finish in under 2 seconds; add a little more detail."))
        elif seconds > 8:
            hints.append(_hint(number, "narration", "too_long",
                               "This narration may take over 8 seconds; shorten it or split the scene."))
        if language_info.code == "bn" and _DIGITS.search(narration):
            hints.append(_hint(number, "narration", "digits",
                               "Write numbers in words so Bangla narration is pronounced more reliably."))

        keyword = scene["visual_keyword"].strip()
        keyword_words = [word.casefold() for word in _WORD.findall(keyword)]
        normalized_keyword = keyword.casefold()
        if not _LATIN.search(keyword):
            hints.append(_hint(number, "visual_keyword", "not_english",
                               "Use an English search phrase so stock libraries can find this scene."))
        if keyword_words and all(word in ABSTRACT_KEYWORDS for word in keyword_words):
            hints.append(_hint(number, "visual_keyword", "abstract",
                               "Use concrete, filmable objects or actions instead of an abstract idea."))
        if len(keyword_words) == 1:
            hints.append(_hint(number, "visual_keyword", "too_short",
                               "Add a few descriptive words to make this search more specific."))
        elif len(keyword_words) > 5:
            hints.append(_hint(number, "visual_keyword", "too_long",
                               "Shorten this search phrase to five words or fewer."))
        if previous_keyword is not None and normalized_keyword == previous_keyword:
            hints.append(_hint(number, "visual_keyword", "repeated",
                               "Try a different visual keyword from the previous scene."))
        previous_keyword = normalized_keyword

        try:
            if search_local(keyword, None, settings):
                hints.append(_hint(number, "visual_keyword", "local_match",
                                   "Your local footage library has a matching clip for this scene."))
        except Exception:  # A local index problem must not block a script check or render.
            pass

    spoken_seconds = total_words / language_info.words_per_minute * 60
    if duration and (spoken_seconds > duration * 1.15 or spoken_seconds < duration * 0.85):
        hints.append(_hint(None, "script", "duration_mismatch",
                           "The spoken script length differs from the selected video duration by over 15%."))
    return hints
