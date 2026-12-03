"""Font coverage checks used by rendering preflight."""

from pathlib import Path


def has_bengali_glyph(fonts_dir: Path | str) -> bool:
    """Return whether a bundled font can render the Bengali letter KA."""
    from fontTools.ttLib import TTFont, TTLibError

    directory = Path(fonts_dir)
    if not directory.is_dir():
        return False
    for path in directory.iterdir():
        if not path.is_file() or path.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
            continue
        try:
            font = TTFont(path, lazy=True)
            try:
                if 0x0995 in (font.getBestCmap() or {}):
                    return True
            finally:
                font.close()
        except (OSError, TTLibError):
            continue
    return False
