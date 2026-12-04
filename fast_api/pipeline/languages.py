"""Supported narration languages and their language-specific defaults."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    prompt_name: str
    whisper: str
    locales: tuple[str, ...]
    edge_default: str
    words_per_minute: int
    font: str
    aliases: tuple[str, ...]

    def accepts_locale(self, locale: str) -> bool:
        locale_code = locale.split("-", 1)[0].casefold()
        return locale_code == self.code or locale in self.locales


LANGUAGES = {
    "bn": Language(
        code="bn",
        name="Bangla",
        prompt_name="standard Bangladeshi Bangla",
        whisper="bn",
        locales=("bn-BD", "bn-IN"),
        edge_default="bn-BD-NabanitaNeural",
        words_per_minute=110,
        font="Noto Sans Bengali",
        aliases=("bangla", "bengali", "বাংলা"),
    ),
    "en": Language(
        code="en",
        name="English",
        prompt_name="English",
        whisper="en",
        locales=("en",),
        edge_default="en-US-AriaNeural",
        words_per_minute=150,
        font="Arial",
        aliases=("english",),
    ),
}

_ALIASES = {
    alias.casefold(): language
    for language in LANGUAGES.values()
    for alias in (language.code, language.name, *language.aliases)
}


def resolve(value: str) -> Language:
    """Resolve a supported language code or human-readable alias."""
    if not isinstance(value, str):
        raise ValueError("Unsupported language; accepted values are bn and en")
    language = _ALIASES.get(value.strip().casefold())
    if language is None:
        raise ValueError(f"Unsupported language {value!r}; accepted values are bn and en")
    return language
