"""Characterization tests: the stored B-roll inputs and render fingerprint must not change shape.

Finished workspaces keep `broll_inputs.json` and `render_fingerprint.json` on disk and are
compared whole on resume. Any drift here would re-download footage or re-render old jobs.
"""
import pytest

from pipeline.config import Settings
from pipeline.render import render_fingerprint
from pipeline.stock_search import broll_inputs, broll_settings, search_options
from pipeline.workspace import Workspace, write_json

SCRIPT = {"title": "T", "scenes": [{"narration": "n", "visual_keyword": "k"}]}
AI_OFF = {"configured": False, "image_model": "black-forest-labs/flux-schnell", "max_scenes": 3,
          "mode": "off", "video_model": "google/veo-3.1-fast"}
STANDARD = {"mode": "standard", "ranking_version": 1}
CARD_COLOURS = {"card_background": "#1F2433", "card_text_color": "#FFFFFF"}


def providers(pexels=False, pixabay=False, coverr=None, unsplash=False):
    found = {"pexels": pexels, "pixabay": pixabay, "unsplash": unsplash}
    if coverr is not None:
        found["coverr"] = coverr
    return found


# name -> (settings, providers, visual_fallbacks, ai_generation, search or None for search_options, extra)
CASES = {
    "default": (dict(), providers(), {"cards": True, "keyword": None, "photos": True}, AI_OFF, STANDARD, {}),
    "intelligent_subtle": (dict(stock_search_mode="intelligent", effects_mode="subtle", pexels_api_key="p"),
                           providers(pexels=True), {"cards": True, "keyword": None, "photos": True}, AI_OFF,
                           None, {"effects": "subtle"}),
    "cards_off": (dict(fallback_cards=False, fallback_keyword="city", pixabay_api_key="q"),
                  providers(pixabay=True), {"cards": False, "keyword": "city", "photos": True}, AI_OFF,
                  STANDARD, {}),
    "ai_image": (dict(visual_generation_mode="image", replicate_api_token="r", unsplash_access_key="u"),
                 providers(unsplash=True), {"cards": True, "keyword": None, "photos": True},
                 {**AI_OFF, "configured": True, "mode": "image"}, STANDARD, {}),
    "coverr_video": (dict(coverr_api_key="c"),
                     providers(coverr=True), {"cards": True, "keyword": None, "photos": True},
                     AI_OFF, STANDARD, {}),
}
FINGERPRINT_KEYS = {"ai_generation", "bgm_disabled", "bgm_file", "bgm_volume", "captions", "fill_version",
                    "frame_fit", "frame_rate", "narration", "output_resolution", "stock_search",
                    "subtitle_style", "subtitles_enabled", "target_duration", "video_format",
                    "visual_fallbacks", "voiceover_enabled"}


def expected(name):
    values, found, fallbacks, ai, search, extra = CASES[name]
    settings = Settings(**values)
    search = search if search is not None else search_options(settings)
    return settings, found, fallbacks, ai, search, extra


@pytest.mark.parametrize("name", CASES)
def test_broll_inputs_shape_is_unchanged(name):
    settings, found, fallbacks, ai, search, extra = expected(name)
    assert broll_inputs(SCRIPT, settings) == {
        "script": SCRIPT, "format": "landscape", "resolution": "1080p", "search": search,
        "providers": found, "visual_fallbacks": fallbacks, "ai_generation": ai, **extra}


@pytest.mark.parametrize("name", CASES)
def test_render_fingerprint_shape_is_unchanged(name):
    settings, found, fallbacks, ai, search, extra = expected(name)
    fingerprint = render_fingerprint(settings)
    keys = FINGERPRINT_KEYS | ({"effects_mode", "effects_version", "effects_font"} if extra else set())
    assert set(fingerprint) == keys
    assert fingerprint["stock_search"] == search
    assert fingerprint["visual_fallbacks"] == {**fallbacks, **CARD_COLOURS, "providers": found}
    assert fingerprint["ai_generation"] == ai


def finished_workspace(tmp_path, settings):
    """A workspace whose stored records were written from the pinned literals, as old code wrote them."""
    workspace = Workspace.create(tmp_path / "temp", "finished")
    write_json(workspace.script, SCRIPT)
    write_json(workspace.sources, [{"scene_index": 1, "provider": "pixabay", "video_id": "1"}])
    workspace.clip(1).write_bytes(b"video")
    _, found, fallbacks, ai, search, extra = expected("cards_off")
    write_json(workspace.path("broll_inputs.json"), {
        "script": SCRIPT, "format": "landscape", "resolution": "1080p", "search": search,
        "providers": found, "visual_fallbacks": fallbacks, "ai_generation": ai, **extra})
    fingerprint = render_fingerprint(settings)
    fingerprint.update(stock_search=search, ai_generation=ai,
                       visual_fallbacks={**fallbacks, **CARD_COLOURS, "providers": found})
    workspace.set_render_fingerprint(fingerprint)
    output = tmp_path / "output"
    output.mkdir()
    workspace.output_path(output).write_bytes(b"mp4")
    workspace.output_srt(output).write_bytes(b"1")
    return workspace, output


def broll_done(workspace, output, settings):
    return workspace.done("broll", output, render_options=render_fingerprint(settings),
                          broll_options=broll_settings(settings))


def test_finished_workspace_stays_reusable_and_a_broll_change_rebuilds(tmp_path):
    settings = expected("cards_off")[0]
    workspace, output = finished_workspace(tmp_path, settings)
    assert broll_done(workspace, output, settings)
    assert workspace.render_matches(output, render_fingerprint(settings))
    changed = Settings(**{**CASES["cards_off"][0], "fallback_keyword": "forest"})
    assert not broll_done(workspace, output, changed)
    assert not workspace.render_matches(output, render_fingerprint(changed))


def test_cli_resume_reuses_broll_until_a_broll_setting_changes(monkeypatch, tmp_path):
    from unittest.mock import Mock
    from pipeline import cli
    from tests.test_cli import ready_workspace
    monkeypatch.setattr(cli, "preflight", lambda *args: None)
    workspace = ready_workspace(tmp_path)
    settings = Settings(**CASES["cards_off"][0])
    write_json(workspace.path("broll_inputs.json"), broll_inputs(read_script(workspace), settings))

    def run(current):
        stages = {name: Mock() for name in cli.STEPS}
        output = workspace.output_path(tmp_path / "output")
        def publish():
            output.parent.mkdir(parents=True, exist_ok=True)
            output.touch()
            workspace.output_srt(tmp_path / "output").touch()
            workspace.set_render_fingerprint(cli.render_fingerprint(current))
        stages["render"].side_effect = publish
        assert cli.run_pipeline(None, current, workspace, tmp_path, resume=True, stages=stages) == 0
        return stages

    unchanged = run(settings)
    unchanged["script"].assert_not_called()
    unchanged["broll"].assert_not_called()
    changed = run(Settings(**{**CASES["cards_off"][0], "fallback_keyword": "forest"}))
    changed["broll"].assert_called_once()


def read_script(workspace):
    from pipeline.workspace import read_json
    return read_json(workspace.script)
