"""Bangla-specific number normalization for text-to-speech input."""

import re

from .languages import resolve

_DIGIT_NAMES = ("শূন্য", "এক", "দুই", "তিন", "চার", "পাঁচ", "ছয়", "সাত", "আট", "নয়")
_UNDER_HUNDRED = {
    0: "",
    1: "এক", 2: "দুই", 3: "তিন", 4: "চার", 5: "পাঁচ", 6: "ছয়", 7: "সাত", 8: "আট", 9: "নয়",
    10: "দশ", 11: "এগারো", 12: "বারো", 13: "তেরো", 14: "চৌদ্দ", 15: "পনেরো", 16: "ষোলো",
    17: "সতেরো", 18: "আঠারো", 19: "উনিশ", 20: "বিশ", 21: "একুশ", 22: "বাইশ", 23: "তেইশ",
    24: "চব্বিশ", 25: "পঁচিশ", 26: "ছাব্বিশ", 27: "সাতাশ", 28: "আটাশ", 29: "ঊনত্রিশ",
    30: "ত্রিশ", 31: "একত্রিশ", 32: "বত্রিশ", 33: "তেত্রিশ", 34: "চৌত্রিশ", 35: "পঁয়ত্রিশ",
    36: "ছত্রিশ", 37: "সাঁইত্রিশ", 38: "আটত্রিশ", 39: "ঊনচল্লিশ", 40: "চল্লিশ",
    41: "একচল্লিশ", 42: "বিয়াল্লিশ", 43: "তেতাল্লিশ", 44: "চুয়াল্লিশ", 45: "পঁয়তাল্লিশ",
    46: "ছেচল্লিশ", 47: "সাতচল্লিশ", 48: "আটচল্লিশ", 49: "ঊনপঞ্চাশ", 50: "পঞ্চাশ",
    51: "একান্ন", 52: "বাহান্ন", 53: "তিপ্পান্ন", 54: "চুয়ান্ন", 55: "পঞ্চান্ন",
    56: "ছাপ্পান্ন", 57: "সাতান্ন", 58: "আটান্ন", 59: "ঊনষাট", 60: "ষাট",
    61: "একষট্টি", 62: "বাষট্টি", 63: "তেষট্টি", 64: "চৌষট্টি", 65: "পঁয়ষট্টি",
    66: "ছেষট্টি", 67: "সাতষট্টি", 68: "আটষট্টি", 69: "ঊনসত্তর", 70: "সত্তর",
    71: "একাত্তর", 72: "বাহাত্তর", 73: "তিয়াত্তর", 74: "চুয়াত্তর", 75: "পঁচাত্তর",
    76: "ছিয়াত্তর", 77: "সাতাত্তর", 78: "আটাত্তর", 79: "ঊনআশি", 80: "আশি",
    81: "একাশি", 82: "বিরাশি", 83: "তিরাশি", 84: "চুরাশি", 85: "পঁচাশি",
    86: "ছিয়াশি", 87: "সাতাশি", 88: "আটাশি", 89: "ঊননব্বই", 90: "নব্বই",
    91: "একানব্বই", 92: "বিরানব্বই", 93: "তিরানব্বই", 94: "চুরানব্বই",
    95: "পঁচানব্বই", 96: "ছিয়ানব্বই", 97: "সাতানব্বই", 98: "আটানব্বই", 99: "নিরানব্বই",
}
_SCALES = (
    (10**12, "খরব"),
    (10**9, "আরব"),
    (10**7, "কোটি"),
    (10**5, "লাখ"),
    (10**3, "হাজার"),
)
_DIGITS = "0-9০-৯"
_INTEGER = rf"(?:[{_DIGITS}]{{1,3}}(?:,[{_DIGITS}]{{2}})*,[{_DIGITS}]{{3}}|[{_DIGITS}]{{1,3}}(?:,[{_DIGITS}]{{3}})+|[{_DIGITS}]+)"
_NUMBER = rf"-?{_INTEGER}(?:\.[{_DIGITS}]+)?"
_CURRENCY = re.compile(rf"(?<!\w)৳\s*(?P<number>{_NUMBER})(?!\w)")
_PERCENT = re.compile(rf"(?<!\w)(?P<number>{_NUMBER})\s*%(?!\w)")
_STANDALONE = re.compile(rf"(?<!\w)(?P<number>{_NUMBER})(?!\w)")
_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def _under_thousand(value: int) -> str:
    parts = []
    hundreds, remainder = divmod(value, 100)
    if hundreds:
        parts.append(("এক" if hundreds == 1 else _UNDER_HUNDRED[hundreds]) + "শো")
    if remainder:
        parts.append(_UNDER_HUNDRED[remainder])
    return " ".join(parts)


def _integer_to_bangla(value: int) -> str:
    if value == 0:
        return _DIGIT_NAMES[0]
    parts = []
    for divisor, label in _SCALES:
        count, value = divmod(value, divisor)
        if count:
            parts.append(f"{_integer_to_bangla(count)} {label}")
    if value:
        parts.append(_under_thousand(value))
    return " ".join(parts)


def _number_to_bangla(value: str) -> str:
    normalized = value.translate(_BENGALI_DIGITS).replace(",", "")
    sign = ""
    if normalized.startswith("-"):
        sign, normalized = "মাইনাস ", normalized[1:]
    integer, dot, fraction = normalized.partition(".")
    integer_words = _integer_to_bangla(int(integer))
    if not dot:
        return sign + integer_words
    fraction_words = " ".join(_DIGIT_NAMES[int(digit)] for digit in fraction)
    return f"{sign}{integer_words} দশমিক {fraction_words}"


def for_tts(text: str, language: str) -> str:
    """Convert supported numeric forms to Bangla speech while preserving stored text."""
    if resolve(language).code != "bn":
        return text

    def currency(match: re.Match[str]) -> str:
        return f"{_number_to_bangla(match.group('number'))} টাকা"

    def percent(match: re.Match[str]) -> str:
        return f"{_number_to_bangla(match.group('number'))} শতাংশ"

    result = _CURRENCY.sub(currency, text)
    result = _PERCENT.sub(percent, result)
    return _STANDALONE.sub(lambda match: _number_to_bangla(match.group("number")), result)
