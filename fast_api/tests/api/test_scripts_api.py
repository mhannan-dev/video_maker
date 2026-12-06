import sys

from fastapi.testclient import TestClient

from app import main as main_module
from app.main import create_app
from tests.api.test_api import FAKE, client  # noqa: F401  (pytest fixture)

TEXT = "The phone is fast. The battery lasts two days! Is the camera good? Yes, in daylight."


def test_split_returns_scenes_with_the_creators_words(client):
    response = client.post("/api/scripts/split", json={"text": TEXT, "language": "en"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"title", "scenes", "fallback", "hints"}
    assert isinstance(body["hints"], list)
    assert body["fallback"] is True
    assert " ".join(scene["narration"] for scene in body["scenes"]) == TEXT
    assert all(set(scene) == {"narration", "visual_keyword"} for scene in body["scenes"])


def test_split_validation_errors(client):
    for payload in ({"text": ""}, {"text": "   "}, {"text": "x" * 8001}, {"text": "ok", "language": "fr"}):
        response = client.post("/api/scripts/split", json=payload)
        assert response.status_code == 422, payload
        locations = [error["loc"] for error in response.json()["detail"]]
        assert any(location[:2] == ["body", "text"] or location[:2] == ["body", "language"]
                   for location in locations)


def test_split_auth_and_csrf(client):
    assert client.post("/api/scripts/split", json={"text": TEXT},
                       headers={"X-CSRF-Token": "invalid"}).status_code == 403
    client.cookies.clear()
    assert client.post("/api/scripts/split", json={"text": TEXT}).status_code == 401


def test_fake_mode_never_calls_the_provider(tmp_path, monkeypatch, database_engine, quick_login):
    monkeypatch.setenv("VIDEO_UI_FAKE_PIPELINE", "1")
    seen = {}

    def spy(text, settings, language=None, use_ai=True):
        seen["use_ai"] = use_ai
        return {"title": "T", "scenes": [{"narration": text, "visual_keyword": "k"}], "fallback": True}

    monkeypatch.setattr(main_module, "split_script", spy)
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)) as session:
        quick_login(session)
        assert session.post("/api/scripts/split", json={"text": TEXT}).status_code == 200
    assert seen["use_ai"] is False


# --- Drafting a script from a topic so the creator can review it before rendering. ---

def test_draft_without_deepseek_key_is_an_action_error(client):
    response = client.post("/api/scripts/draft", json={"topic": "Why the sea is salty", "duration": 15})
    assert response.status_code == 409
    assert "DEEPSEEK_API_KEY" in response.json()["detail"]


def test_draft_returns_only_creator_script_fields(client, tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=test-key\n", encoding="utf-8")
    seen = {}

    def compose(topic, settings, client=None):
        seen.update(topic=topic, duration=settings.target_duration, language=settings.language,
                    effects=settings.effects_mode)
        return {"title": "Salt", "scenes": [
            {"narration": "Rivers carry salt.", "visual_keyword": "river", "key_text": "salt", "cutaway_keyword": "rock"},
            {"narration": "The sun leaves it behind.", "visual_keyword": "sun over sea"}]}

    monkeypatch.setattr(main_module, "compose_script", compose)
    response = client.post("/api/scripts/draft", json={"topic": "Why the sea is salty", "duration": 12, "language": "en"})
    assert response.status_code == 200, response.text
    assert {key: response.json()[key] for key in ("title", "scenes")} == {"title": "Salt", "scenes": [
        {"narration": "Rivers carry salt.", "visual_keyword": "river"},
        {"narration": "The sun leaves it behind.", "visual_keyword": "sun over sea"}]}
    assert isinstance(response.json()["hints"], list)
    assert seen == {"topic": "Why the sea is salty", "duration": 12, "language": "en", "effects": "off"}


def test_draft_provider_failure_is_friendly_and_has_no_details(client, tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("DEEPSEEK_API_KEY=test-key\n", encoding="utf-8")

    def broken(topic, settings, client=None):
        raise RuntimeError("upstream https://api.example/secret failed")

    monkeypatch.setattr(main_module, "compose_script", broken)
    response = client.post("/api/scripts/draft", json={"topic": "Salt", "duration": 15})
    assert response.status_code == 409
    assert "example" not in response.text
    assert "could not be drafted" in response.json()["detail"]


def test_draft_validation_errors(client):
    for payload in ({"topic": ""}, {"topic": "   "}, {"topic": "x" * 201, "duration": 5},
                    {"topic": "ok", "duration": 4}, {"topic": "ok", "language": "fr"}, {"topic": "ok", "extra": 1}):
        assert client.post("/api/scripts/draft", json=payload).status_code == 422, payload


def test_draft_auth_and_csrf(client):
    assert client.post("/api/scripts/draft", json={"topic": "Salt"},
                       headers={"X-CSRF-Token": "invalid"}).status_code == 403
    client.cookies.clear()
    assert client.post("/api/scripts/draft", json={"topic": "Salt"}).status_code == 401


def test_draft_fake_mode_is_deterministic_and_offline(tmp_path, monkeypatch, database_engine, quick_login):
    monkeypatch.setenv("VIDEO_UI_FAKE_PIPELINE", "1")

    def never(*args, **kwargs):
        raise AssertionError("fake mode must not call the provider")

    monkeypatch.setattr(main_module, "compose_script", never)
    with TestClient(create_app(tmp_path, [sys.executable, str(FAKE)], engine=database_engine)) as session:
        quick_login(session)
        first = session.post("/api/scripts/draft", json={"topic": "Salt", "duration": 15}).json()
        second = session.post("/api/scripts/draft", json={"topic": "Salt", "duration": 15}).json()
    assert first == second
    assert first["title"] == "Salt" and len(first["scenes"]) >= 1
    assert all(set(scene) == {"narration", "visual_keyword"} for scene in first["scenes"])
    assert isinstance(first["hints"], list)


def test_check_returns_hint_shape_without_provider_key(client):
    response = client.post("/api/scripts/check", json={
        "title": "Bangla script",
        "scenes": [{"narration": "সাল ২০২৬ খুব গুরুত্বপূর্ণ", "visual_keyword": "শেয়ার বাজার"}],
        "duration": 15,
        "language": "bn",
    })
    assert response.status_code == 200, response.text
    hints = response.json()["hints"]
    assert {key: hints[0][key] for key in ("scene", "field", "code")} == {
        "scene": 1, "field": "narration", "code": "digits"
    }
    assert any(hint["code"] == "not_english" and hint["field"] == "visual_keyword" for hint in hints)
    assert all(set(hint) == {"scene", "field", "code", "message"} for hint in hints)


def test_check_validation_auth_and_csrf(client):
    valid = {"title": "Title", "scenes": [{"narration": "Words here", "visual_keyword": "market trade"}],
             "duration": 15, "language": "en"}
    for payload in ({**valid, "duration": 4}, {**valid, "language": "fr"}, {key: value for key, value in valid.items() if key != "duration"}):
        assert client.post("/api/scripts/check", json=payload).status_code == 422, payload
    assert client.post("/api/scripts/check", json=valid,
                       headers={"X-CSRF-Token": "invalid"}).status_code == 403
    client.cookies.clear()
    assert client.post("/api/scripts/check", json=valid).status_code == 401
