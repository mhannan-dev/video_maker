from pipeline.fonts import has_bengali_glyph
from pipeline.paths import PROJECT_ROOT


def test_bundled_fonts_cover_bengali():
    # Default installs narrate and caption in Bangla, so a glyph-capable font
    # must ship with the project rather than relying on the host's fonts.
    assert has_bengali_glyph(PROJECT_ROOT / "assets" / "fonts")
