from pathlib import Path
import json
import shutil
import sys
import time
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from pipeline.config import Settings
from app import options as option_module
from app.db import JobRecord
from app.main import create_app

FAKE = Path(__file__).resolve().parents[1] / "fixtures/fake_pipeline.py"


@pytest.fixture
def client(tmp_path, monkeypatch, database_engine, quick_login):
    monkeypatch.setenv("FAKE_STEP_DELAY", "0.03")
    monkeypatch.setattr(option_module.edge_tts, "list_voices", AsyncMock(side_effect=ConnectionError()))
    monkeypatch.setattr(option_module.media, "ffmpeg_available", lambda: False)
    monkeypatch.setattr(option_module.media, "ffprobe_available", lambda: False)
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)) as session:
        quick_login(session)
        yield session


def wait_job(client, identifier, status):
    until = time.monotonic() + 10
    while time.monotonic() < until:
        result = client.get(f"/api/jobs/{identifier}").json()
        if result["status"] == status:
            return result
        time.sleep(0.03)
    raise AssertionError(f"Job did not become {status}: {result}")


@pytest.mark.parametrize("field,value", [("topic"," "),("topic","x"*5001),("duration",1000),("duration",20.1),
    ("duration",4),("format","wide"),("resolution","4k"),("bgm","../secret.mp3"),
    ("bgm","C:\\secret.mp3"),("bgm","missing.mp3"),("voiceover_enabled","false"),
    ("voiceover_enabled",0),("language","fr")])
def test_invalid_requests_create_nothing(client, field, value):
    result = client.post("/api/jobs", json={"topic":"Topic", field:value})
    assert result.status_code == 422
    assert any(field in error["loc"] for error in result.json()["detail"])
    assert client.get("/api/jobs").json() == []


@pytest.mark.parametrize("character", ["x", "ক", "😀"])
def test_topic_limit_scales_with_duration(client, character):
    accepted = client.post("/api/jobs", json={
        "topic": f"  {character * 400}  ", "duration": 10, "bgm": "none"})
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["topic"] == character * 400

    rejected = client.post("/api/jobs", json={"topic": character * 401, "duration": 10, "bgm": "none"})
    assert rejected.status_code == 422
    assert any(error["loc"] == ["body", "topic"] for error in rejected.json()["detail"])
    assert len(client.get("/api/jobs").json()) == 1

    assert client.post("/api/jobs", json={
        "topic": character * 600, "duration": 15, "bgm": "none"}).status_code == 201
    assert client.post("/api/jobs", json={
        "topic": character * 601, "duration": 15, "bgm": "none"}).status_code == 422
    assert len(client.get("/api/jobs").json()) == 2


@pytest.mark.parametrize("character", ["x", "ক", "😀"])
def test_topic_limit_at_maximum_video_duration(client, character):
    topic = character * 800
    accepted = client.post("/api/jobs", json={"topic": topic, "duration": 20, "bgm": "none"})
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["topic"] == topic

    rejected = client.post("/api/jobs", json={"topic": character * 801, "duration": 20, "bgm": "none"})
    assert rejected.status_code == 422
    assert any(error["loc"] == ["body", "topic"] for error in rejected.json()["detail"])
    assert len(client.get("/api/jobs").json()) == 1


def test_new_job_defaults_to_no_subtitles(client):
    response = client.post("/api/jobs", json={"topic":"Ocean", "bgm":"none"})
    assert response.status_code == 201
    job = response.json()
    assert job["options"]["voiceover_enabled"] is True
    assert job["options"]["subtitles_enabled"] is False
    assert job["options"]["visual_generation_mode"] == "off"
    done = wait_job(client, job["id"], "succeeded")
    assert done["steps"]["subtitles"] == "skipped"
    assert all(state == "done" for step, state in done["steps"].items() if step != "subtitles"), done["steps"]


def test_caption_options_are_stored_and_passed_to_pipeline(client):
    client.app.state.runner.enqueue = lambda job: None
    body = {
        "topic": "Caption job",
        "bgm": "none",
        "subtitles_enabled": True,
        "subtitle_style": "highlight",
        "subtitle_position": "middle",
        "subtitle_size": "large",
        "subtitle_color": "yellow",
        "subtitle_highlight_color": "cyan",
        "subtitle_words": 3,
        "burn_subtitles": False,
    }

    response = client.post("/api/jobs", json=body)

    assert response.status_code == 201, response.text
    options = response.json()["options"]
    assert options["subtitle_style"] == "highlight"
    assert options["subtitle_position"] == "middle"
    assert options["subtitle_size"] == "large"
    assert options["subtitle_color"] == "yellow"
    assert options["subtitle_highlight_color"] == "cyan"
    assert options["subtitle_words"] == 3
    assert options["burn_subtitles"] is False
    job = client.app.state.store.get(response.json()["id"])
    command = client.app.state.runner.command_for(job)
    assert command[command.index("--subtitle-words") + 1] == "3"
    assert "--no-burn-subtitles" in command
    assert command[command.index("--subtitle-style") + 1] == "highlight"


@pytest.mark.parametrize("field,value", [
    ("subtitle_style", "neon"),
    ("subtitle_position", "side"),
    ("subtitle_size", "huge"),
    ("subtitle_color", "red"),
    ("subtitle_highlight_color", "blue"),
    ("subtitle_words", 0),
    ("subtitle_words", 9),
    ("burn_subtitles", "false"),
])
def test_invalid_caption_options_are_422(client, field, value):
    response = client.post("/api/jobs", json={
        "topic": "Invalid caption", "bgm": "none", field: value,
    })

    assert response.status_code == 422
    assert any(error["loc"][:2] == ["body", field] for error in response.json()["detail"])


def test_omitted_caption_options_are_not_stored(client):
    client.app.state.runner.enqueue = lambda job: None
    response = client.post("/api/jobs", json={
        "topic": "Default caption", "bgm": "none", "subtitles_enabled": True,
    })

    assert response.status_code == 201
    options = response.json()["options"]
    assert all(key not in options for key in (
        "subtitle_style", "subtitle_position", "subtitle_size", "subtitle_color",
        "subtitle_highlight_color", "subtitle_words", "burn_subtitles",
    ))
    job = client.app.state.store.get(response.json()["id"])
    command = client.app.state.runner.command_for(job)
    assert not any(flag.startswith("--subtitle-") for flag in command)
    assert "--no-burn-subtitles" not in command


def test_options_list_caption_presets_and_defaults(client):
    captions = client.get("/api/options").json()["captions"]

    assert [item["value"] for item in captions["styles"]] == ["outline", "box", "highlight"]
    assert [item["value"] for item in captions["positions"]] == ["bottom", "middle", "top"]
    assert [item["value"] for item in captions["sizes"]] == ["small", "medium", "large"]
    assert [item["value"] for item in captions["text_colors"]] == ["white", "yellow"]
    assert [item["value"] for item in captions["highlight_colors"]] == ["yellow", "green", "cyan"]
    assert captions["words_range"] == {"min": 1, "max": 8}
    assert captions["defaults"] == {
        "style": "outline", "position": "bottom", "size": "medium",
        "text_color": "white", "highlight_color": "yellow", "words": 6, "burn": True,
    }


def test_subtitle_download_headers_and_missing_file(client):
    job = client.post("/api/jobs", json={
        "topic": "Caption download", "bgm": "none", "subtitles_enabled": True,
    }).json()
    done = wait_job(client, job["id"], "succeeded")
    srt = client.app.state.options.root / "output" / Path(done["output_file"]).with_suffix(".srt").name
    assert srt.is_file()
    srt.unlink()
    assert client.get(f"/api/jobs/{job['id']}/subtitles").status_code == 404

    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
    response = client.get(f"/api/jobs/{job['id']}/subtitles")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["content-disposition"].endswith('.srt"')
    assert response.text.replace("\r\n", "\n").startswith("1\n")


def test_subtitle_download_404_for_off_job_and_unknown_job(client):
    response = client.post("/api/jobs", json={"topic": "No captions", "bgm": "none"})
    job = response.json()
    client.app.state.runner.enqueue = lambda item: None

    assert client.get(f"/api/jobs/{job['id']}/subtitles").status_code == 404
    assert client.get("/api/jobs/does-not-exist/subtitles").status_code == 404


@pytest.mark.parametrize("mode_field", ["omitted", "null"])
def test_voiceover_install_default_and_null_normalize_subtitles(client, mode_field):
    client.app.state.runner.enqueue = lambda job: None
    (client.app.state.options.root / ".env").write_text(
        "VOICEOVER_ENABLED=false\nSUBTITLES_ENABLED=true\n", encoding="utf-8"
    )
    body = {"topic": "Mode default", "bgm": "none", "subtitles_enabled": True}
    if mode_field == "null":
        body["voiceover_enabled"] = None

    response = client.post("/api/jobs", json=body)

    assert response.status_code == 201
    assert response.json()["options"]["voiceover_enabled"] is False
    assert response.json()["options"]["subtitles_enabled"] is False


def test_explicit_voiceover_overrides_installation_default(client):
    client.app.state.runner.enqueue = lambda job: None
    (client.app.state.options.root / ".env").write_text(
        "VOICEOVER_ENABLED=false\n", encoding="utf-8"
    )

    response = client.post("/api/jobs", json={
        "topic": "Narrated override",
        "bgm": "none",
        "voiceover_enabled": True,
        "subtitles_enabled": True,
    })

    assert response.status_code == 201
    assert response.json()["options"]["voiceover_enabled"] is True
    assert response.json()["options"]["subtitles_enabled"] is True


def test_explicit_voiceover_off_overrides_installation_and_subtitles(client):
    client.app.state.runner.enqueue = lambda job: None
    (client.app.state.options.root / ".env").write_text(
        "VOICEOVER_ENABLED=true\n", encoding="utf-8"
    )

    response = client.post("/api/jobs", json={
        "topic": "Silent override",
        "bgm": "none",
        "voiceover_enabled": False,
        "subtitles_enabled": True,
    })

    assert response.status_code == 201
    assert response.json()["options"]["voiceover_enabled"] is False
    assert response.json()["options"]["subtitles_enabled"] is False


def test_voiceover_off_does_not_skip_unrelated_music_validation(client):
    response = client.post("/api/jobs", json={
        "topic": "Missing music",
        "bgm": "missing.mp3",
        "voiceover_enabled": False,
    })

    assert response.status_code == 422
    assert any("bgm" in error["loc"] for error in response.json()["detail"])


def test_create_read_sources_video_ranges_and_actions(client):
    result = client.post("/api/jobs", json={"topic":"  black holes  ","duration":15,"format":"vertical","bgm":"none","subtitles_enabled":True})
    assert result.status_code == 201
    job = result.json()
    assert job["status"] == "queued" and job["topic"] == "black holes"
    assert job["options"]["resolution"] == "1080p"
    assert client.get(f"/api/jobs/{job['id']}/video").status_code == 404
    done = wait_job(client, job["id"], "succeeded")
    assert set(done["steps"].values()) == {"done"} and done["log"]
    prefix = f"/api/jobs/{job['id']}"
    client.app.state.store.workspace(job["id"]).sources.unlink()
    sources = client.get(prefix + "/sources").json()
    assert len(sources) == 1 and sources[0]["page_url"]
    full = client.get(prefix + "/video")
    partial = client.get(prefix + "/video", headers={"Range":"bytes=100-199"})
    assert full.status_code == 200 and partial.status_code == 206
    assert partial.content == full.content[100:200]
    assert "attachment" in client.get(prefix + "/video?download=1").headers["content-disposition"]
    assert client.post(prefix + "/resume").status_code == 409
    assert client.post(prefix + "/cancel").status_code == 409


def _regeneration_job(client, *, status="succeeded", options=None, script=None, media=None):
    workspace_id = client.get("/api/auth/me").json()["workspace"]["id"]
    job = client.app.state.store.create(
        "Original topic", {"duration":15, "format":"vertical", "resolution":"1080p",
                           "frame_rate":30, "language":"en", "voice":"en-US-AriaNeural",
                           "voiceover_enabled":True, "subtitles_enabled":True, "subtitle_style":"box",
                           "subtitle_position":"top", "subtitle_size":"large", "subtitle_color":"yellow",
                           "subtitle_highlight_color":"cyan", "subtitle_words":4, "burn_subtitles":False,
                           "bgm":"none", "tts_provider":"edge", "stock_search_mode":"standard",
                           "visual_generation_mode":"off", "effects_mode":"subtle", "frame_fit":"crop",
                           **(options or {})},
        workspace_id=workspace_id,
    )
    job.status = status
    client.app.state.store.save(job, workspace_id=workspace_id)
    workspace = client.app.state.store.workspace(job.id)
    if script is not None:
        workspace.script.write_text(json.dumps(script), encoding="utf-8")
    if media is not None:
        uploads = workspace.path("uploads")
        uploads.mkdir(exist_ok=True)
        if media.get("voice"):
            (uploads / "voice.mp3").write_bytes(b"voice")
        for number, _clip in enumerate(media.get("clips", []), 1):
            (uploads / f"clip-{number}.mp4").write_bytes(b"clip")
        manifest = {
            "version":1,
            "voice":{"file":"uploads/voice.mp3", "upload_id":"voice-upload"} if media.get("voice") else None,
            "clips":[{"scene":clip["scene"], "file":f"uploads/clip-{index}.mp4",
                      "keep_audio":clip.get("keep_audio", False)}
                     for index, clip in enumerate(media.get("clips", []), 1)],
        }
        workspace.path("custom_media.json").write_text(json.dumps(manifest), encoding="utf-8")
    return job


def test_regeneration_draft_returns_safe_saved_inputs_and_custom_media_summary(client):
    script = {"title":"An edited story", "scenes":[
        {"narration":"A short opening.", "visual_keyword":"busy harbor"},
        {"narration":"The goods arrive.", "visual_keyword":"cargo warehouse"},
    ]}
    job = _regeneration_job(
        client,
        options={"custom_script":True, "voice_recording":True, "user_clip_count":1},
        script=script,
        media={"voice":True, "clips":[{"scene":2, "keep_audio":True}]},
    )
    headers = dict(client.headers)
    client.headers.pop("X-CSRF-Token", None)
    response = client.get(f"/api/jobs/{job.id}/regeneration")
    client.headers.update(headers)

    assert response.status_code == 200
    draft = response.json()
    assert draft["source_job_id"] == job.id and draft["topic"] == "Original topic"
    assert draft["options"] == {
        "duration":15, "format":"vertical", "resolution":"1080p", "frame_rate":30,
        "language":"en", "voice":"en-US-AriaNeural", "voiceover_enabled":True,
        "subtitles_enabled":True, "subtitle_style":"box", "subtitle_position":"top",
        "subtitle_size":"large", "subtitle_color":"yellow", "subtitle_highlight_color":"cyan",
        "subtitle_words":4, "burn_subtitles":False, "bgm":"none", "tts_provider":"edge",
        "stock_search_mode":"standard", "visual_generation_mode":"off", "effects_mode":"subtle",
        "frame_fit":"crop",
    }
    assert draft["script"] == script
    assert draft["custom_media"] == {"voice_recording":True, "scene_clips":[2], "scene_clip_count":1}
    assert "assets" not in response.text and "uploads/" not in response.text


def test_regeneration_draft_uses_null_script_when_old_job_has_no_script(client):
    job = _regeneration_job(client)
    assert client.get(f"/api/jobs/{job.id}/regeneration").json()["script"] is None


@pytest.mark.parametrize("status", ["queued", "running"])
def test_active_job_cannot_be_used_for_regeneration(client, status):
    job = _regeneration_job(client, status=status)
    response = client.get(f"/api/jobs/{job.id}/regeneration")
    assert response.status_code == 409
    assert "finish or stop" in response.json()["detail"]


def test_regeneration_draft_hides_unknown_and_foreign_jobs(client):
    job = _regeneration_job(client)
    assert client.get("/api/jobs/unknown-job/regeneration").status_code == 404

    switched = client.post("/api/auth/dev/quick-login", json={"account":"tenant-b"},
                           headers={"Origin":"http://localhost:3000"})
    assert switched.status_code == 200
    assert client.get(f"/api/jobs/{job.id}/regeneration").status_code == 404


def test_creator_script_job_without_valid_saved_script_is_conflict(client):
    job = _regeneration_job(client, options={"custom_script":True})
    client.app.state.store.workspace(job.id).script.write_text("not-json", encoding="utf-8")
    response = client.get(f"/api/jobs/{job.id}/regeneration")
    assert response.status_code == 409
    assert "saved script is unavailable" in response.json()["detail"]


def test_visual_generation_mode_and_source_metadata_are_persisted(client):
    client.app.state.runner.enqueue = lambda job: None
    created = client.post("/api/jobs", json={"topic":"Rare subject", "bgm":"none",
                                             "visual_generation_mode":"video"})
    assert created.status_code == 201
    job = created.json()
    assert job["options"]["visual_generation_mode"] == "video"
    assert client.app.state.store.get(job["id"]).options["visual_generation_mode"] == "video"
    command = client.app.state.runner.command_for(client.app.state.store.get(job["id"]))
    assert command[command.index("--visual-generation-mode") + 1] == "video"
    records = [{"scene_index":1, "provider":"replicate", "video_id":"prediction-1",
                "page_url":"", "author":"", "keyword":"rare subject", "file":"clips/scene_01.mp4",
                "kind":"video", "model":"google/veo-3.1-fast", "generation_mode":"video"}]
    client.app.state.store.replace_sources(job["id"], records)
    response = client.get(f"/api/jobs/{job['id']}/sources")
    assert response.status_code == 200
    assert response.json()[0]["model"] == "google/veo-3.1-fast"
    assert response.json()[0]["generation_mode"] == "video"


def test_visual_generation_options_report_readiness_without_credentials(client):
    from pipeline.config import Settings

    client.app.state.options.settings = lambda: Settings(replicate_api_token="do-not-return-this")
    response = client.get("/api/options")
    options = response.json()["visual_generation"]
    assert options == {"modes":["off","image","video"], "default":"off", "configured":True,
                       "image_model":"black-forest-labs/flux-schnell",
                       "video_model":"google/veo-3.1-fast", "max_scenes":3}
    assert "do-not-return-this" not in response.text
    assert "replicate_api_token" not in response.text


def test_sources_fall_back_to_workspace_file_before_database_copy(client):
    workspace_id = client.get("/api/auth/me").json()["workspace"]["id"]
    job = client.app.state.store.create(
        "Sources fallback", {"duration":15, "format":"landscape", "voice":"aria", "bgm":"none"},
        workspace_id=workspace_id,
    )
    records = [{"scene_index":1, "provider":"pexels", "video_id":"file-only",
                "page_url":"https://example.test/clip", "author":"Creator", "keyword":"forest"}]
    client.app.state.store.workspace(job.id).sources.write_text(
        json.dumps(records), encoding="utf-8"
    )
    response = client.get(f"/api/jobs/{job.id}/sources")
    # Records written before visual fallbacks are reported as videos.
    assert response.status_code == 200 and response.json() == [{**records[0], "kind": "video"}]


@pytest.mark.parametrize("suffix", ["", "/sources", "/video", "/cancel", "/resume"])
def test_unknown_and_traversal_ids_are_404(client, suffix):
    method = client.post if suffix in {"/cancel","/resume"} else client.get
    for identifier in ("does-not-exist", "..%2F..%2Fsecret", "20261201-000000_not-found"):
        assert method(f"/api/jobs/{identifier}{suffix}").status_code == 404


@pytest.mark.parametrize("video_format", ["landscape", "vertical", "square", "portrait", "cinema"])
def test_create_job_for_every_canvas(client, video_format):
    client.app.state.runner.enqueue = lambda job: None
    response = client.post("/api/jobs", json={"topic":"Canvas", "format":video_format, "bgm":"none"})
    assert response.status_code == 201, response.text
    assert response.json()["options"]["format"] == video_format


@pytest.mark.parametrize("duration", [5, 20])
def test_create_job_accepts_duration_boundaries(client, duration):
    client.app.state.runner.enqueue = lambda job: None
    response = client.post("/api/jobs", json={"topic": "Short video", "duration": duration, "bgm": "none"})
    assert response.status_code == 201, response.text
    assert response.json()["options"]["duration"] == duration


def test_options_fallback_cache_and_status(client):
    a, b = client.get("/api/options").json(), client.get("/api/options").json()
    assert a == b
    assert a["languages"] == [{"code":"bn","name":"Bangla"},{"code":"en","name":"English"}]
    assert a["default_language"] == "bn"
    assert a["tts_providers"][0]["voices"][0]["voice_id"] == "bn-BD-NabanitaNeural"
    assert a["tts_providers"][0]["default_voices"] == {
        "bn":"bn-BD-NabanitaNeural", "en":"en-US-AriaNeural",
    }
    assert "voices" not in a  # only the normalized provider catalog is public
    assert a["duration_presets"] == [10,15,20]
    assert a["defaults"]["duration"] == 15
    assert a["defaults"]["voiceover_enabled"] is True
    assert {item["id"] for item in a["tts_fallbacks"]} == {"coqui", "piper"}
    assert all(isinstance(item["ready"], bool) and item["hint"] for item in a["tts_fallbacks"])
    assert a["resolution_presets"] == [
        {"value":"720p","label":"HD · 720p"},
        {"value":"1080p","label":"Full HD · 1080p"},
        {"value":"1440p","label":"2K · 1440p"},
    ]
    assert a["format_presets"] == [
        {"value":"landscape","label":"Landscape","ratio":"16:9","hint":"YouTube & more"},
        {"value":"vertical","label":"Vertical","ratio":"9:16","hint":"Shorts & Reels"},
        {"value":"square","label":"Square","ratio":"1:1","hint":"Social square"},
        {"value":"portrait","label":"Portrait","ratio":"4:5","hint":"Feed portrait"},
        {"value":"cinema","label":"Cinema","ratio":"21:9","hint":"Cinematic widescreen"},
    ]
    assert a["defaults"]["format"] == "landscape"
    assert option_module.edge_tts.list_voices.call_count == 1
    status = client.get("/api/status").json()
    assert next(item for item in status if item["name"] == "DeepSeek")["ok"] is False
    assert next(item for item in status if item["name"] == "FFmpeg")["required"] is True
    subtitles = next(item for item in status if item["name"] == "FFmpeg subtitles")
    elevenlabs = next(item for item in status if item["name"] == "ElevenLabs")
    piper = next(item for item in status if item["name"] == "Piper TTS fallback")
    assert subtitles["required"] is False and subtitles["required_for"] == ["subtitles"]
    assert elevenlabs["required"] is False and elevenlabs["required_for"] == ["voiceover"]
    assert piper["required"] is False and "Piper" in piper["hint"]


def test_job_language_selects_default_voice_and_is_passed_to_pipeline(client):
    client.app.state.options.settings = lambda: Settings(language="bn")
    async def catalog(_settings):
        return {
            "edge":[
                {"provider":"edge","voice_id":"bn-BD-NabanitaNeural","languages":["bn"]},
                {"provider":"edge","voice_id":"en-US-AriaNeural","languages":["en"]},
            ],
            "elevenlabs":[], "elevenlabs_models":[],
        }
    client.app.state.options.voice_catalog = catalog
    client.app.state.runner.enqueue = lambda job: None
    response = client.post("/api/jobs", json={"topic":"English story", "language":"en", "bgm":"none"})
    assert response.status_code == 201, response.text
    job = response.json()
    assert job["options"]["language"] == "en"
    assert job["options"]["voice"] == "en-US-AriaNeural"
    command = client.app.state.runner.command_for(client.app.state.store.get(job["id"]))
    assert command[command.index("--language") + 1] == "en"


def test_job_rejects_edge_voice_for_a_different_language(client):
    client.app.state.options.settings = lambda: Settings(language="bn")
    async def catalog(_settings):
        return {"edge":[{"provider":"edge","voice_id":"en-US-AriaNeural","languages":["en"]}],
                "elevenlabs":[], "elevenlabs_models":[]}
    client.app.state.options.voice_catalog = catalog
    response = client.post("/api/jobs", json={
        "topic":"Wrong voice", "language":"bn", "voice":"en-US-AriaNeural", "bgm":"none",
    })
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "voice"
    assert client.get("/api/jobs").json() == []


def test_job_rejects_elevenlabs_model_known_not_to_support_language(client):
    client.app.state.options.settings = lambda: Settings(
        tts_provider="elevenlabs", elevenlabs_api_key="test-key",
        elevenlabs_model_id_bn="test-model", elevenlabs_voice_id="test-voice",
    )
    async def catalog(_settings):
        return {
            "edge":[],
            "elevenlabs":[{"provider":"elevenlabs","voice_id":"test-voice","languages":["bn"]}],
            "elevenlabs_models":[{"model_id":"test-model", "can_do_text_to_speech":True, "languages":["en"]}],
        }
    client.app.state.options.voice_catalog = catalog
    response = client.post("/api/jobs", json={
        "topic":"Unsupported model", "language":"bn", "tts_provider":"elevenlabs", "bgm":"none",
    })
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "tts_provider"
    assert client.get("/api/jobs").json() == []


def test_status_reports_unsplash_as_stock_footage(client):
    (client.app.state.options.root / ".env").write_text(
        "UNSPLASH_ACCESS_KEY=unsplash-test-access\n", encoding="utf-8"
    )

    status = client.get("/api/status").json()
    stock = next(item for item in status if item["name"] == "Stock footage")

    assert stock["ok"] is True
    assert "UNSPLASH_ACCESS_KEY" in stock["hint"]


def test_options_and_status_report_disabled_install_voiceover(client):
    (client.app.state.options.root / ".env").write_text(
        "VOICEOVER_ENABLED=false\nTTS_PROVIDER=elevenlabs\n", encoding="utf-8"
    )

    defaults = client.get("/api/options").json()["defaults"]
    status = client.get("/api/status").json()

    assert defaults["voiceover_enabled"] is False
    ffmpeg = next(item for item in status if item["name"] == "FFmpeg")
    subtitles = next(item for item in status if item["name"] == "FFmpeg subtitles")
    elevenlabs = next(item for item in status if item["name"] == "ElevenLabs")
    assert ffmpeg["required"] is True
    assert subtitles["required"] is False and subtitles["required_for"] == ["subtitles"]
    assert elevenlabs["required"] is False and elevenlabs["required_for"] == ["voiceover"]


def test_secrets_never_in_responses_records_or_logs(client, monkeypatch):
    secret = "api-private-key-xyz-123456789"
    Settings(deepseek_api_key=secret)
    monkeypatch.setenv("FAKE_FAIL_STEP", "render")
    monkeypatch.setenv("FAKE_ERROR_TEXT", secret)
    job = client.post("/api/jobs", json={"topic":"Security test"}).json()
    wait_job(client, job["id"], "failed")
    for route in ("/api/health", "/api/status", "/api/options", "/api/jobs", f"/api/jobs/{job['id']}", f"/api/jobs/{job['id']}/sources"):
        assert secret not in client.get(route).text
    invalid = client.post("/api/jobs", json={"topic":"x","bgm":secret})
    assert invalid.status_code == 422 and secret not in invalid.text
    workspace = client.app.state.store.workspace(job["id"])
    with Session(client.app.state.engine) as session:
        stored = session.get(JobRecord, job["id"])
        assert stored is not None and secret not in str(stored.error)
    assert secret not in workspace.path("job.log").read_text()
    assert "[REDACTED]" in workspace.path("job.log").read_text()


def test_cancel_resume_failure_and_log_tail(client, monkeypatch):
    monkeypatch.setenv("FAKE_FAIL_STEP", "render")
    job = client.post("/api/jobs", json={"topic":"Resume me"}).json()
    wait_job(client, job["id"], "failed")
    monkeypatch.delenv("FAKE_FAIL_STEP")
    assert client.post(f"/api/jobs/{job['id']}/resume").status_code == 200
    done = wait_job(client, job["id"], "succeeded")
    assert done["steps"]["script"] == "skipped"
    log = client.app.state.store.workspace(job["id"]).path("job.log")
    log.write_text("\n".join(str(i) for i in range(250)))
    assert client.get(f"/api/jobs/{job['id']}").json()["log"] == [str(i) for i in range(50,250)]
    monkeypatch.setenv("FAKE_STEP_DELAY", "30")
    slow = client.post("/api/jobs", json={"topic":"Cancel me"}).json()
    wait_job(client, slow["id"], "running")
    assert client.post(f"/api/jobs/{slow['id']}/cancel").json()["status"] == "cancelled"


def test_recorded_video_cannot_escape_output(client, tmp_path):
    store = client.app.state.store
    workspace_id = client.get("/api/auth/me").json()["workspace"]["id"]
    job = store.create("Unsafe record", {"duration":15,"format":"landscape","voice":"x","bgm":"none"},
                       workspace_id=workspace_id)
    job.status, job.output_file = "succeeded", "../outside.mp4"
    store.save(job)
    assert client.get(f"/api/jobs/{job.id}/video").status_code == 404


def test_missing_workspace_keeps_job_listed_but_hides_video(client, tmp_path):
    store = client.app.state.store
    workspace_id = client.get("/api/auth/me").json()["workspace"]["id"]
    job = store.create("Missing media workspace", {
        "duration":15, "format":"landscape", "voice":"aria", "bgm":"none"
    }, workspace_id=workspace_id)
    output = tmp_path / "output" / "existing.mp4"
    output.parent.mkdir(exist_ok=True)
    output.touch()
    job.status, job.output_file = "succeeded", output.name
    store.save(job)
    shutil.rmtree(store.workspace(job.id).root)

    assert any(item["id"] == job.id for item in client.get("/api/jobs").json())
    assert client.get(f"/api/jobs/{job.id}").status_code == 200
    assert client.get(f"/api/jobs/{job.id}/video").status_code == 404


@pytest.mark.parametrize("resolution", ["1080p", "1440p"])
def test_job_accepts_higher_resolutions(client, resolution):
    job = client.post("/api/jobs", json={"topic":"Sharp video","resolution":resolution,"bgm":"none"}).json()
    assert job["options"]["resolution"] == resolution


def test_job_rejects_unknown_resolution(client):
    assert client.post("/api/jobs", json={"topic":"4K video","resolution":"2160p"}).status_code == 422


def test_resume_cannot_mix_demo_and_real_artifacts(tmp_path, monkeypatch, database_engine, quick_login):
    monkeypatch.setenv("VIDEO_UI_FAKE_PIPELINE", "1")
    monkeypatch.setenv("FAKE_FAIL_STEP", "render")
    monkeypatch.setenv("FAKE_STEP_DELAY", "0.01")
    with TestClient(create_app(tmp_path, [sys.executable,str(FAKE)], engine=database_engine)) as demo:
        quick_login(demo)
        job = demo.post("/api/jobs", json={"topic":"Demo mode guard"}).json()
        assert job["options"]["demo_mode"] is True
        wait_job(demo, job["id"], "failed")
        workspace_id = demo.get("/api/auth/me").json()["workspace"]["id"]
        real = demo.app.state.store.create(
            "Real run", {"duration":15,"format":"landscape","voice":"aria","bgm":"none"},
            workspace_id=workspace_id,
        )
        real.status = "interrupted"
        demo.app.state.store.save(real)
        assert demo.post(f"/api/jobs/{real.id}/resume").status_code == 409
    monkeypatch.setenv("VIDEO_UI_FAKE_PIPELINE", "0")
    with TestClient(create_app(tmp_path, [sys.executable,str(FAKE)], engine=database_engine)) as real:
        quick_login(real)
        response = real.post(f"/api/jobs/{job['id']}/resume")
        assert response.status_code == 409
        assert "original demo or real mode" in response.json()["detail"]


def test_youtube_import_selection_and_required_credits(client, monkeypatch):
    import base64
    body = {"filename":"Library track.mp3", "audio_base64":base64.b64encode(b"ID3test music").decode(),
            "title":"Library track", "artist":"Artist", "attribution_required":True, "attribution":"Credit Artist"}
    response = client.post("/api/music/youtube/import", json=body)
    assert response.status_code == 201, response.text
    track = response.json()
    assert track["filename"] in client.get("/api/options").json()["bgm_files"]
    monkeypatch.setattr(client.app.state.runner, "enqueue", lambda job:None)
    for choice in (track["filename"], "random"):
        job = client.post("/api/jobs", json={"topic":"Ocean", "bgm":choice})
        assert job.status_code == 201, job.text
        assert job.json()["options"]["bgm"] == track["filename"]
        assert job.json()["options"]["bgm_attribution"] == "Credit Artist"
    invalid = client.post("/api/music/youtube/import", json={**body,"attribution":""})
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["body","file"]
    forbidden = client.post("/api/music/youtube/import", json=body, headers={"X-CSRF-Token":"invalid"})
    assert forbidden.status_code == 403
    client.cookies.clear()
    assert client.post("/api/music/youtube/import", json=body).status_code == 401


@pytest.mark.parametrize("rate", [24, 25, 30, 60])
def test_job_accepts_each_frame_rate(client, rate):
    response = client.post("/api/jobs", json={"topic":"Smooth video","frame_rate":rate,"bgm":"none"})
    assert response.status_code == 201
    job = response.json()
    assert job["options"]["frame_rate"] == rate
    assert client.get(f"/api/jobs/{job['id']}").json()["options"]["frame_rate"] == rate


def test_job_frame_rate_defaults_to_30(client):
    job = client.post("/api/jobs", json={"topic":"Default rate","bgm":"none"}).json()
    assert job["options"]["frame_rate"] == 30


@pytest.mark.parametrize("value", [50, 29.97, 0, "fast"])
def test_job_rejects_unknown_frame_rate(client, value):
    before = len(client.get("/api/jobs").json())
    response = client.post("/api/jobs", json={"topic":"Bad rate","frame_rate":value})
    assert response.status_code == 422
    assert any(error["loc"] == ["body","frame_rate"] for error in response.json()["detail"])
    assert len(client.get("/api/jobs").json()) == before


def test_job_frame_rate_numeric_string_is_rejected(client):
    # Pins the contract: the API takes JSON integers, not numeric strings.
    response = client.post("/api/jobs", json={"topic":"String rate","frame_rate":"30"})
    assert response.status_code == 422


def test_older_web_job_reports_30_fps(client, tmp_path, database_engine):
    job = client.post("/api/jobs", json={"topic":"Old job","bgm":"none"}).json()
    wait_job(client, job["id"], "succeeded")
    (tmp_path / ".env").write_text("FRAME_RATE=60\n", encoding="utf-8")
    with Session(database_engine) as session:
        record = session.get(JobRecord, job["id"])
        record.options = {key:value for key, value in record.options.items() if key != "frame_rate"}
        session.commit()
    assert client.get(f"/api/jobs/{job['id']}").json()["options"]["frame_rate"] == 30
    listed = next(item for item in client.get("/api/jobs").json() if item["id"] == job["id"])
    assert listed["options"]["frame_rate"] == 30


def test_options_list_frame_rate_presets_and_install_default(client, tmp_path):
    options = client.get("/api/options").json()
    assert options["frame_rate_presets"] == [
        {"value":24,"label":"24 fps · Cinematic"},
        {"value":25,"label":"25 fps · Broadcast (PAL)"},
        {"value":30,"label":"30 fps · Standard"},
        {"value":60,"label":"60 fps · Smooth motion"},
    ]
    assert options["defaults"]["frame_rate"] == 30
    assert options["defaults"]["frame_fit"] == "auto"
    (tmp_path / ".env").write_text("FRAME_RATE=25\n", encoding="utf-8")
    assert client.get("/api/options").json()["defaults"]["frame_rate"] == 25


def test_fake_job_has_a_quality_report(client):
    job = client.post("/api/jobs", json={"topic": "Quality report"}).json()
    wait_job(client, job["id"], "succeeded")
    report = client.get(f"/api/jobs/{job['id']}/qa").json()
    assert report["status"] == "warnings"
    assert [check["id"] for check in report["checks"] if not check["ok"]] == ["held_scene"]


def test_sources_report_kind_for_cards_photos_and_older_jobs(client, monkeypatch):
    monkeypatch.setenv("FAKE_SOURCE_KIND", "card")
    card_job = client.post("/api/jobs", json={"topic": "Card scene"}).json()
    wait_job(client, card_job["id"], "succeeded")
    card = client.get(f"/api/jobs/{card_job['id']}/sources").json()
    assert card == [{"scene_index": 1, "provider": "generated", "video_id": "", "page_url": "",
                     "author": "", "keyword": "ocean waves", "kind": "card"}]
    monkeypatch.delenv("FAKE_SOURCE_KIND")
    store = client.app.state.store
    job = client.post("/api/jobs", json={"topic": "Older job"}).json()
    wait_job(client, job["id"], "succeeded")
    old = dict(scene_index=1, provider="pexels", video_id="1", page_url="https://www.pexels.com/video/1/",
               author="Creator", keyword="ocean", license_url="https://www.pexels.com/license/")
    from pipeline.workspace import write_json
    store.replace_sources(job["id"], [])
    write_json(store.workspace(job["id"]).sources, [old])
    assert client.get(f"/api/jobs/{job['id']}/sources").json()[0]["kind"] == "video"
    photo = {**old, "scene_index": 2, "kind": "photo", "file": "clips/scene_02.jpg"}
    store.replace_sources(job["id"], [old, photo])
    assert [item["kind"] for item in client.get(f"/api/jobs/{job['id']}/sources").json()] == ["video", "photo"]
