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
    assert set(body) == {"title", "scenes", "fallback"}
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
