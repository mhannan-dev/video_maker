import pytest

from pipeline.languages import LANGUAGES, resolve


@pytest.mark.parametrize(
    "value,code",
    [
        ("bn", "bn"),
        ("Bangla", "bn"),
        ("Bengali", "bn"),
        ("বাংলা", "bn"),
        (" ENGLISH ", "en"),
        ("en", "en"),
    ],
)
def test_language_aliases_resolve_case_insensitively(value, code):
    assert resolve(value) is LANGUAGES[code]


@pytest.mark.parametrize("value", ["", "fr", "Spanish", None])
def test_unknown_languages_name_supported_codes(value):
    with pytest.raises(ValueError, match="bn and en"):
        resolve(value)


def test_voice_locale_matching_uses_language_part():
    assert LANGUAGES["bn"].accepts_locale("bn-BD")
    assert LANGUAGES["bn"].accepts_locale("bn-IN")
    assert not LANGUAGES["bn"].accepts_locale("en-US")
    assert LANGUAGES["en"].accepts_locale("en-GB")
