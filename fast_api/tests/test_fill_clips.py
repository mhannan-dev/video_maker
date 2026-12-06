"""Fill clips are sourced during B-roll for scenes whose footage looks too short."""
from unittest.mock import Mock

import requests

from pipeline import broll, dedupe, scene_fill
from pipeline.config import Settings
from pipeline.workspace import Workspace


def clip(number, provider="pexels", duration=0):
    return broll.Clip(provider, str(number), f"https://www.{provider}.com/video/{number}/", "Author",
                      "ocean", f"https://media.example/{number}.mp4", 1920, 1080, duration=duration)


NARRATION = " ".join(["word"] * 15)  # ~6 s at 150 words per minute (English)


def run(monkeypatch, tmp_path, lengths, results, download=None, settings=None):
    ws = Workspace.create(tmp_path, "fill")
    monkeypatch.setattr(broll, "search_pexels", Mock(return_value=results))
    monkeypatch.setattr(broll, "search_pixabay", Mock(return_value=[]))
    monkeypatch.setattr(broll, "download", download or (lambda url, path: path.write_bytes(b"video")))
    monkeypatch.setattr(scene_fill, "clip_info", lambda path: (lengths.get(path.name), 1920, 1080))
    monkeypatch.setattr(scene_fill, "probe", lambda path: {"streams": [{"codec_type": "video"}]})
    settings = settings or Settings(language="en", pexels_api_key="p", effects_mode="off")
    script = {"scenes": [{"narration": NARRATION, "visual_keyword": "ocean"},
                         {"narration": NARRATION, "visual_keyword": "ocean"}]}
    return ws, broll.source_broll(script, settings, ws)


def test_short_clip_gets_an_unused_fill_clip(monkeypatch, tmp_path):
    ws, records = run(monkeypatch, tmp_path, {"scene_01.mp4": 2.0, "scene_02.mp4": 20.0},
                      [clip(1), clip(2), clip(3)])
    fill = records[0]["fill"]
    assert {key: fill[key] for key in ("provider", "video_id", "author", "keyword", "page_url",
                                       "license_url")} == {
        "provider": "pexels", "video_id": "2", "author": "Author", "keyword": "ocean",
        "page_url": "https://www.pexels.com/video/2/",
        "license_url": "https://www.pexels.com/license/"}
    assert dedupe.valid_signature(fill["signature"])
    assert ws.path("clips/fill_01.mp4").is_file()
    # The fill clip is never reused as another scene's footage.
    assert records[1]["video_id"] == "3" and "fill" not in records[1]
    assert not ws.path("clips/fill_02.mp4").exists()


def test_long_enough_clip_gets_no_fill(monkeypatch, tmp_path):
    ws, records = run(monkeypatch, tmp_path, {"scene_01.mp4": 7.0, "scene_02.mp4": 7.0},
                      [clip(1), clip(2), clip(3)])
    assert all("fill" not in record for record in records)
    assert not list(ws.path("clips").glob("fill_*.mp4"))


def test_fill_download_failure_is_not_fatal(monkeypatch, tmp_path):
    def download(url, path):
        if path.name.startswith("fill_"):
            raise requests.HTTPError("expired")
        path.write_bytes(b"video")
    ws, records = run(monkeypatch, tmp_path, {"scene_01.mp4": 2.0, "scene_02.mp4": 2.0},
                      [clip(1), clip(2), clip(3), clip(4), clip(5), clip(6)], download=download)
    assert len(records) == 2 and all("fill" not in record for record in records)
    assert not list(ws.path("clips").glob("fill_*.mp4"))


def test_estimate_without_narration_uses_target_duration():
    settings = Settings(voiceover_enabled=False, target_duration=20)
    assert scene_fill.estimated_scene_seconds({}, {"scenes": [{}, {}, {}, {}]}, settings) == 5
    assert scene_fill.needs_fill(3, 5) and not scene_fill.needs_fill(5, 5) and not scene_fill.needs_fill(None, 5)
