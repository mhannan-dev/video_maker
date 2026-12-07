"""Photo and text-card fallbacks: provider photo search, tier order, records and resume."""
import logging
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from pipeline import broll
from pipeline.config import Settings
from pipeline.workspace import Workspace, read_json, write_json


def response(payload, content_type="application/json"):
    reply = Mock()
    reply.json.return_value = payload
    reply.raise_for_status.return_value = None
    reply.headers = {"Content-Type": content_type}
    return reply


PEXELS_PHOTOS = {"photos": [
    {"id": 1, "width": 6000, "height": 4000, "url": "https://www.pexels.com/photo/1/",
     "photographer": "Wide", "alt": "mango market", "src": {"original": "https://images.pexels.com/1.jpeg"}},
    {"id": 2, "width": 3000, "height": 4500, "url": "https://www.pexels.com/photo/2/",
     "photographer": "Tall", "alt": "mango tree", "src": {"original": "https://images.pexels.com/2.jpeg?x=1"}},
    {"id": 3, "width": 0, "height": 100, "src": {"original": "https://images.pexels.com/3.jpeg"}},
    {"id": 4, "width": 100, "height": 100, "src": {"original": "ftp://bad"}},
    "not a photo",
    {"width": 100, "height": 100},
]}
PIXABAY_PHOTOS = {"hits": [
    {"id": 7, "imageWidth": 1280, "imageHeight": 853, "pageURL": "https://pixabay.com/photos/7/", "user": "P",
     "tags": "mango", "largeImageURL": "https://pixabay.com/get/7_1280.jpg"},
    {"id": 8, "imageWidth": "wide", "imageHeight": 853, "largeImageURL": "https://pixabay.com/get/8.jpg"},
    {"id": 9, "imageWidth": 640, "imageHeight": 480},
]}


# 2.1 photo search requests, rendition size, ranking and malformed items

@pytest.mark.parametrize("video_format,orientation,size_param,size", [
    ("landscape", "landscape", "w", "2880"), ("vertical", "portrait", "h", "2880")])
def test_pexels_photo_request_rendition_and_ranking(monkeypatch, video_format, orientation, size_param, size):
    get = Mock(return_value=response(PEXELS_PHOTOS))
    monkeypatch.setattr(broll.requests, "get", get)
    settings = Settings(video_format=video_format)
    photos = broll.search_pexels_photos("mango", "key", settings)
    assert get.call_args.args[0] == "https://api.pexels.com/v1/search"
    assert get.call_args.kwargs["headers"] == {"Authorization": "key"}
    assert get.call_args.kwargs["params"] == {"query": "mango", "orientation": orientation, "per_page": 10}
    assert [photo.video_id for photo in photos] == (["1", "2"] if video_format == "landscape" else ["2", "1"])
    assert all(photo.kind == "photo" and photo.provider == "pexels" for photo in photos)
    url = photos[0].download_url
    assert "auto=compress" in url and "cs=tinysrgb" in url and f"{size_param}={size}" in url
    assert photos[0].page_url.startswith("https://www.pexels.com/photo/")


@pytest.mark.parametrize("video_format,orientation", [("landscape", "horizontal"), ("vertical", "vertical")])
def test_pixabay_photo_request_uses_large_image_and_safesearch(monkeypatch, video_format, orientation):
    get = Mock(return_value=response(PIXABAY_PHOTOS))
    monkeypatch.setattr(broll.requests, "get", get)
    photos = broll.search_pixabay_photos("mango", "key", Settings(video_format=video_format))
    assert get.call_args.args[0] == "https://pixabay.com/api/"
    assert get.call_args.kwargs["params"] == {"key": "key", "q": "mango", "image_type": "photo",
                                             "orientation": orientation, "safesearch": "true", "per_page": 10}
    assert [(p.video_id, p.download_url, p.kind) for p in photos] == [
        ("7", "https://pixabay.com/get/7_1280.jpg", "photo")]


# 2.2 tier order

class Searches:
    """Records every provider search as (kind, provider, query) and answers from a table."""

    def __init__(self, monkeypatch, results=None):
        self.calls, self.results = [], results or {}
        for name, kind, provider in (("search_pexels", "video", "pexels"), ("search_pixabay", "video", "pixabay"),
                                     ("search_pexels_photos", "photo", "pexels"),
                                     ("search_pixabay_photos", "photo", "pixabay"),
                                     ("search_unsplash", "photo", "unsplash")):
            monkeypatch.setattr(broll, name, self.search(kind, provider))

    def search(self, kind, provider):
        def run(query, key, settings):
            self.calls.append((kind, provider, query))
            return [visual(provider, number, kind) for number in self.results.get((kind, provider, query), [])]
        return run


def visual(provider, number, kind="video"):
    return broll.Visual(provider, str(number), f"https://example.com/{number}", "Author", "kw",
                        "https://media.example/file", 1920, 1080, kind=kind)


KEYS = dict(pexels_api_key="p", pixabay_api_key="q")
SCENE = {"visual_keyword": "chemical ripened mango", "narration": "Mangoes are ripened with carbide."}


def test_a_video_is_used_when_found(monkeypatch):
    searches = Searches(monkeypatch, {("video", "pexels", "chemical ripened mango"): [1]})
    found = broll.source_scene(SCENE, 1, Settings(**KEYS), set())
    assert (found.kind, found.video_id) == ("video", "1")
    # Every keyed video provider competes for the step (improve-stock-footage-relevance).
    assert searches.calls == [("video", "pexels", "chemical ripened mango"),
                              ("video", "pixabay", "chemical ripened mango")]


def test_a_photo_is_used_before_the_head_noun_video_search(monkeypatch):
    searches = Searches(monkeypatch, {("photo", "pixabay", "chemical ripened mango"): [5],
                                      ("video", "pexels", "mango"): [6]})
    found = broll.source_scene(SCENE, 1, Settings(**KEYS), set())
    assert (found.kind, found.provider, found.video_id) == ("photo", "pixabay", "5")
    assert ("video", "pexels", "mango") not in searches.calls


def test_a_text_card_is_the_last_resort_and_never_searches_the_generic_keyword(monkeypatch, caplog):
    searches = Searches(monkeypatch)
    with caplog.at_level(logging.INFO, logger="pipeline.broll"):
        found = broll.source_scene(SCENE, 4, Settings(**KEYS, unsplash_access_key="u"), set())
    assert found.kind == "card" and found.provider == "generated"
    assert found.description == SCENE["narration"]
    assert [(kind, query) for kind, _, query in searches.calls] == [
        ("video", "chemical ripened mango"), ("video", "chemical ripened mango"),
        ("photo", "chemical ripened mango"), ("photo", "chemical ripened mango"), ("photo", "chemical ripened mango"),
        ("video", "mango"), ("video", "mango"),
        ("photo", "mango"), ("photo", "mango"), ("photo", "mango")]
    assert all(query != "nature" for _, _, query in searches.calls)
    assert 'Scene 4: no video or photo for "chemical ripened mango", "mango"; using a text card' in caplog.messages


def test_with_cards_off_the_generic_keyword_is_searched_then_it_fails(monkeypatch):
    searches = Searches(monkeypatch)
    with pytest.raises(RuntimeError, match="No footage for scene 2; keywords tried: .*nature"):
        broll.source_scene(SCENE, 2, Settings(pexels_api_key="p", fallback_cards=False), set())
    assert ("video", "pexels", "nature") in searches.calls and ("photo", "pexels", "nature") in searches.calls


def test_only_used_visuals_left_gives_a_card_and_never_reuses(monkeypatch):
    Searches(monkeypatch, {(kind, "pexels", query): [1] for kind in ("video", "photo")
                           for query in ("chemical ripened mango", "mango")})
    found = broll.source_scene(SCENE, 1, Settings(pexels_api_key="p"), {("pexels", "1")})
    assert found.kind == "card"


def test_both_settings_off_searches_videos_only_and_fails(monkeypatch):
    searches = Searches(monkeypatch)
    with pytest.raises(RuntimeError, match="scene 1"):
        broll.source_scene(SCENE, 1, Settings(pexels_api_key="p", fallback_photos=False, fallback_cards=False),
                           set())
    assert {kind for kind, _, _ in searches.calls} == {"video"}
    assert [query for _, _, query in searches.calls] == ["chemical ripened mango", "mango", "nature"]


def test_single_word_keyword_is_searched_once_per_kind(monkeypatch):
    searches = Searches(monkeypatch)
    broll.source_scene({"visual_keyword": "mango"}, 1, Settings(pexels_api_key="p"), set())
    assert searches.calls == [("video", "pexels", "mango"), ("photo", "pexels", "mango")]


# 2.3 records, files and log lines for a mixed job

def test_mixed_job_writes_kinds_files_and_log_lines(monkeypatch, tmp_path, caplog):
    Searches(monkeypatch, {("video", "pexels", "ocean waves"): [1], ("photo", "pexels", "rare mango"): [2]})
    def fake_download(url, path, expected_type=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"jpeg" if expected_type else b"video")
    monkeypatch.setattr(broll, "download", fake_download)
    workspace = Workspace.create(tmp_path, "mixed")
    script = {"scenes": [{"visual_keyword": "ocean waves", "narration": "Waves."},
                         {"visual_keyword": "rare mango", "narration": "A rare mango."},
                         {"visual_keyword": "unknown thing", "narration": "Nothing matches this."}]}
    with caplog.at_level(logging.INFO, logger="pipeline.broll"):
        records = broll.source_broll(script, Settings(pexels_api_key="p", effects_mode="off"), workspace)
    assert read_json(workspace.sources) == records
    assert [record["kind"] for record in records] == ["video", "photo", "card"]
    assert records[0]["file"] == "clips/scene_01.mp4" and workspace.clip(1).is_file()
    assert records[1]["file"] == "clips/scene_02.jpg" and workspace.photo(2).is_file()
    assert records[1]["license_url"] == broll.LICENSE_URLS["pexels"]
    card = records[2]
    assert card["provider"] == "generated" and card["keyword"] == "unknown thing"
    assert "file" not in card and "license_url" not in card and "download_url" not in card
    assert 'Scene 2: no video for "rare mango"; using pexels photo 2' in caplog.messages
    assert any(message.startswith("Scene 3: ") and message.endswith("using a text card") for message in caplog.messages)
    assert "1 of 3 scenes used text cards" in caplog.messages


def test_a_non_image_photo_response_is_unusable(monkeypatch, tmp_path):
    reply = Mock()
    reply.__enter__ = Mock(return_value=reply)
    reply.__exit__ = Mock(return_value=False)
    reply.raise_for_status.return_value = None
    reply.headers = {"Content-Type": "text/html"}
    reply.iter_content.return_value = [b"<html>"]
    monkeypatch.setattr(broll.requests, "get", Mock(return_value=reply))
    with pytest.raises(IOError, match="image/"):
        broll.download("https://images.example/1.jpg", tmp_path / "scene.jpg", expected_type="image/")
    assert not (tmp_path / "scene.jpg").exists()


def test_intelligent_mode_without_candidates_falls_back_to_a_card(monkeypatch, tmp_path):
    from pipeline import stock_search, stock_embeddings
    monkeypatch.setattr(stock_embeddings, "LocalEmbedder", Mock())
    monkeypatch.setattr(stock_search, "intelligent_candidates",
                        Mock(side_effect=RuntimeError("No unused footage candidates for scene 1")))
    Searches(monkeypatch)
    records = broll.source_broll({"scenes": [{"visual_keyword": "rare", "narration": "Rare."}]},
                                 Settings(pexels_api_key="p", stock_search_mode="intelligent"),
                                 Workspace.create(tmp_path, "smart"))
    assert records[0]["kind"] == "card"


# 2.4 resume: Workspace.visual and done("broll")

def mixed_workspace(tmp_path):
    workspace = Workspace.create(tmp_path, "resume")
    write_json(workspace.script, {"title": "T", "scenes": [{"narration": "a", "visual_keyword": "a"}] * 3})
    write_json(workspace.sources, [
        {"scene_index": 1, "kind": "video", "file": "clips/scene_01.mp4"},
        {"scene_index": 2, "kind": "photo", "file": "clips/scene_02.jpg"},
        {"scene_index": 3, "kind": "card", "provider": "generated"}])
    workspace.clip(1).write_bytes(b"video")
    workspace.photo(2).write_bytes(b"jpeg")
    return workspace


def test_mixed_workspace_is_done_and_a_missing_photo_is_not(tmp_path):
    workspace = mixed_workspace(tmp_path)
    assert workspace.visual(1) == ("video", workspace.clip(1).resolve())
    assert workspace.visual(2) == ("photo", workspace.photo(2).resolve())
    assert workspace.visual(3) == ("card", None)
    assert workspace.done("broll")
    workspace.photo(2).unlink()
    assert not workspace.done("broll")


def test_old_format_records_are_videos_and_still_done(tmp_path):
    workspace = Workspace.create(tmp_path, "legacy")
    write_json(workspace.script, {"title": "T", "scenes": [{"narration": "a", "visual_keyword": "a"}]})
    write_json(workspace.sources, [{"scene_index": 1, "provider": "pexels", "video_id": "1"}])
    workspace.clip(1).write_bytes(b"video")
    assert workspace.visual(1) == ("video", workspace.clip(1).resolve())
    assert workspace.done("broll")


@pytest.mark.parametrize("record", [
    {"scene_index": 1, "kind": "photo", "file": "../outside.jpg"},
    {"scene_index": 1, "kind": "video", "file": "clips/scene_01.jpg"},
    {"scene_index": 1, "kind": "gif"}])
def test_unsafe_or_invalid_records_are_rejected(tmp_path, record):
    workspace = Workspace.create(tmp_path, "unsafe")
    write_json(workspace.sources, [record])
    with pytest.raises(ValueError):
        workspace.visual(1)


# 3.1 photo and card render commands

from pipeline import render  # noqa: E402

BANGLA = "কেমিক্যাল দেওয়া আম চেনার সবচেয়ে সহজ উপায় হলো রং আর গন্ধ খেয়াল করা। দ্বিতীয় বাক্য।"


def test_photo_command_scales_crops_and_moves_linearly_over_the_scene(tmp_path):
    command = render.photo_command(tmp_path / "p.jpg", tmp_path / "o.mp4", 4, (720, 1280), 25, 1)
    assert command[:6] == ["-loop", "1", "-framerate", "25", "-i", str(tmp_path / "p.jpg")]
    assert command[command.index("-t") + 1] == "4" and "-an" in command
    graph = command[command.index("-vf") + 1]
    assert graph.startswith("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,zoompan=")
    assert "s=720x1280:fps=25" in graph and "1+0.12*min(on/(25*4),1)" in graph


def test_consecutive_photo_scenes_use_different_motions(tmp_path):
    commands = [render.photo_command("p.jpg", "o.mp4", 3, (1280, 720), 30, index) for index in range(1, 6)]
    graphs = [command[command.index("-vf") + 1] for command in commands]
    assert len(set(graphs[:4])) == 4
    assert all(a != b for a, b in zip(graphs, graphs[1:]))


def test_card_text_keeps_short_sentences_and_cuts_long_bangla_at_a_word():
    assert render.card_text("Short one. Second sentence.") == "Short one."
    assert render.card_text(r"Is it {bold}\N safe?") == "Is it boldN safe?"
    text = render.card_text(BANGLA)
    assert len(text) <= 60 and text.endswith("…")
    assert BANGLA.startswith(text[:-1]) and BANGLA[len(text) - 1] == " "


def test_card_ass_uses_canvas_colour_font_fade_and_escapes(tmp_path):
    settings = Settings(video_format="vertical", output_resolution="720p", card_text_color="#FFEE00")
    path = tmp_path / "card_02.ass"
    render.write_card_ass(path, r"Braces {x} and \ slashes.", settings)
    ass = path.read_text(encoding="utf-8")
    assert "PlayResX: 720\nPlayResY: 1280" in ass
    assert ",&H0000EEFF," in ass and f",{round(1280 * 0.055)}," in ass
    assert r"{\fad(400,0)}Braces x and  slashes." in ass


def test_card_command_draws_text_on_a_solid_background():
    settings = Settings(card_background="#102030", frame_rate=24)
    command = render.card_command("o.mp4", 2.5, settings, 3)
    assert command[:4] == ["-f", "lavfi", "-i", "color=c=0x102030:s=1920x1080:r=24:d=2.5"]
    assert command[command.index("-vf") + 1] == "subtitles=render/card_03.ass:fontsdir=render/fonts"


def test_render_dispatches_video_photo_and_card_scenes(monkeypatch, tmp_path):
    workspace = mixed_workspace(tmp_path)
    write_json(workspace.durations, [1, 2, 3])
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(render, "clip_info", lambda path: (5.0, 1920, 1080))
    monkeypatch.setattr(render, "run_quality_checks", Mock(), raising=False)
    from pipeline import qa
    monkeypatch.setattr(qa, "run_quality_checks", Mock())
    calls = []
    monkeypatch.setattr(render, "run_ffmpeg", lambda args, cwd: (calls.append(args), Path(args[-1]).touch()))
    fonts = tmp_path / "fonts"
    fonts.mkdir()
    (fonts / "Card.ttf").write_bytes(b"font")
    settings = Settings(bgm_disabled=True, voiceover_enabled=False)
    script = read_json(workspace.script)
    render.render_video(script, settings, workspace, tmp_path / "out", tmp_path / "bgm", fonts)
    video, photo, card = calls[:3]
    assert "-filter_complex" in video and str(workspace.clip(1).resolve()) in video
    assert photo[:2] == ["-loop", "1"] and str(workspace.photo(2).resolve()) in photo
    assert card[:2] == ["-f", "lavfi"] and workspace.path("render/card_03.ass").is_file()
    assert (workspace.path("render/fonts") / "Card.ttf").is_file()


def test_generated_video_scene_keeps_its_audio_out_of_the_render(monkeypatch, tmp_path):
    workspace = Workspace.create(tmp_path, "generated")
    write_json(workspace.script, {"title": "T", "scenes": [{"narration": "a", "visual_keyword": "a"}]})
    write_json(workspace.sources, [{"scene_index": 1, "kind": "video", "provider": "replicate",
                                    "video_id": "p1", "model": "google/veo-3.1-fast",
                                    "generation_mode": "video", "file": "clips/scene_01.mp4"}])
    workspace.clip(1).write_bytes(b"generated video with an audio track")
    write_json(workspace.durations, [4])
    monkeypatch.setattr(render, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(render, "clip_info", lambda path: (8.0, 1920, 1080))
    from pipeline import qa
    monkeypatch.setattr(qa, "run_quality_checks", Mock())
    calls = []
    monkeypatch.setattr(render, "run_ffmpeg", lambda args, cwd: (calls.append(args), Path(args[-1]).touch()))
    render.render_video(read_json(workspace.script), Settings(bgm_disabled=True, voiceover_enabled=False),
                        workspace, tmp_path / "out", tmp_path / "bgm", tmp_path / "fonts")
    scene = calls[0]
    assert str(workspace.clip(1).resolve()) in scene
    assert "-an" in scene and scene[scene.index("-map") + 1] == "[video]"
    assert not any(str(arg).endswith(":a") or str(arg) == "0:a" for arg in scene)
