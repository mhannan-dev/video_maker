import pytest

from pipeline.text_normalize import for_tts


@pytest.mark.parametrize(
    "source,expected",
    [
        ("0", "শূন্য"),
        ("1", "এক"),
        ("5", "পাঁচ"),
        ("9", "নয়"),
        ("10", "দশ"),
        ("11", "এগারো"),
        ("19", "উনিশ"),
        ("20", "বিশ"),
        ("21", "একুশ"),
        ("25", "পঁচিশ"),
        ("50", "পঞ্চাশ"),
        ("99", "নিরানব্বই"),
        ("100", "একশো"),
        ("101", "একশো এক"),
        ("500", "পাঁচশো"),
        ("999", "নয়শো নিরানব্বই"),
        ("1,000", "এক হাজার"),
        ("1,234", "এক হাজার দুইশো চৌত্রিশ"),
        ("1,25,000", "এক লাখ পঁচিশ হাজার"),
        ("95,000", "পঁচানব্বই হাজার"),
        ("1,00,000", "এক লাখ"),
        ("1,00,00,000", "এক কোটি"),
        ("125000", "এক লাখ পঁচিশ হাজার"),
        ("১২৫০০০", "এক লাখ পঁচিশ হাজার"),
        ("৩.৫", "তিন দশমিক পাঁচ"),
        ("-5", "মাইনাস পাঁচ"),
        ("20%", "বিশ শতাংশ"),
        ("৳500", "পাঁচশো টাকা"),
        ("2026", "দুই হাজার ছাব্বিশ"),
        ("7.05", "সাত দশমিক শূন্য পাঁচ"),
    ],
)
def test_bangla_numeric_speech(source, expected):
    assert for_tts(source, "bn") == expected


def test_bangla_normalization_preserves_non_numeric_words_and_embedded_digits():
    text = "ঢাকা ২০২৬ সালে, ২০জন নয়; growth2day remains."
    assert for_tts(text, "bn") == "ঢাকা দুই হাজার ছাব্বিশ সালে, ২০জন নয়; growth2day remains."


def test_english_text_is_unchanged():
    text = "English: 125,000 and ৳500 in 2026."
    assert for_tts(text, "en") == text
