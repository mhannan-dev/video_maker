from pathlib import Path
import sys
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app import options as option_module
from pipeline.config import Settings
from pipeline.stock_search import WEIGHTS
from pipeline.workspace import write_json

FAKE = Path(__file__).resolve().parents[1]/"fixtures/fake_pipeline.py"


@pytest.fixture
def client(tmp_path,database_engine,quick_login,monkeypatch):
    monkeypatch.setattr(option_module.edge_tts,"list_voices",AsyncMock(side_effect=ConnectionError()))
    with TestClient(create_app(tmp_path,[sys.executable,str(FAKE)],engine=database_engine)) as session:
        quick_login(session)
        monkeypatch.setattr(session.app.state.runner,"enqueue",lambda job:None)
        yield session


def test_mode_validation_default_and_missing_setup(client):
    before = client.get("/api/jobs").json()
    response = client.post("/api/jobs",json={"topic":"Ocean","stock_search_mode":"intelligent"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body","stock_search_mode"]
    assert client.get("/api/jobs").json() == before
    assert client.post("/api/jobs",json={"topic":"Ocean","stock_search_mode":"bad"}).status_code == 422
    job = client.post("/api/jobs",json={"topic":"Ocean"}).json()
    assert job["options"]["stock_search_mode"] == "standard"
    command = client.app.state.runner.command_for(client.app.state.store.get(job["id"]))
    assert command[command.index("--stock-search-mode")+1] == "standard"


def test_enabled_job_snapshots_search_settings_and_legacy_default(client,monkeypatch):
    monkeypatch.setattr("pipeline.stock_embeddings.embedding_ready",lambda root:True)
    monkeypatch.setattr(client.app.state.options,"settings",lambda:Settings(
        deepseek_api_key="synthetic-key-not-public",stock_search_mode="intelligent",stock_max_candidates=12))
    response = client.post("/api/jobs",json={"topic":"Ocean","stock_search_mode":None})
    assert response.status_code == 201
    job = response.json()
    assert job["options"]["stock_search_mode"] == "intelligent"
    assert job["options"]["stock_max_candidates"] == 12
    assert "synthetic-key-not-public" not in response.text
    stored = client.app.state.store.get(job["id"])
    command = client.app.state.runner.command_for(stored)
    assert command[command.index("--stock-max-candidates")+1] == "12"
    stored.options.pop("stock_search_mode")
    assert client.app.state.runner.command_for(stored)[command.index("--stock-search-mode")+1] == "standard"


def test_readiness_contract_without_loading_model(client):
    options = client.get("/api/options").json()
    assert options["defaults"]["stock_search_mode"] == "standard"
    assert options["stock_search"]["weights"] == WEIGHTS
    assert options["stock_search"]["available"] is False
    status = client.get("/api/status").json()
    assert next(s for s in status if s["name"]=="Intelligent stock search")["required"] is False


def test_ranked_source_is_preserved_and_workspace_scoped(client):
    store = client.app.state.store
    job = client.post("/api/jobs",json={"topic":"Ocean"}).json()
    ranking = {"total":.8,"components":dict.fromkeys(WEIGHTS,.8),"weights":WEIGHTS,
               "reason":"Best weighted match","basis":"Text metadata and dimensions/FPS"}
    source = {"scene_index":1,"provider":"pexels","video_id":"1","page_url":"https://example.com",
              "author":"Author","keyword":"ocean","ranking":ranking}
    write_json(store.workspace(job["id"]).sources,[{**source,"download_url":"PRIVATE signed URL",
        "ranking":{**ranking,"debug":"PRIVATE provider details"}}])
    pending = client.get(f"/api/jobs/{job['id']}/sources")
    assert pending.json()[0]["ranking"] == ranking
    assert "PRIVATE" not in pending.text
    store.replace_sources(job["id"],[source])
    result = client.get(f"/api/jobs/{job['id']}/sources").json()
    assert result[0]["ranking"] == ranking
    # A mismatched manifest must not attach another candidate's explanation.
    write_json(store.workspace(job["id"]).sources,[{**source,"video_id":"other"}])
    assert "ranking" not in client.get(f"/api/jobs/{job['id']}/sources").json()[0]
    assert client.post("/api/auth/dev/quick-login",json={"account":"tenant-b"},
                       headers={"Origin":"http://localhost:3000"}).status_code == 200
    assert client.get(f"/api/jobs/{job['id']}/sources").status_code == 404
