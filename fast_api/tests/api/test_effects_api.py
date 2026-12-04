from pathlib import Path
import sys
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app import options as option_module
from pipeline.config import Settings
from pipeline.workspace import write_json

FAKE=Path(__file__).resolve().parents[1]/"fixtures/fake_pipeline.py"


@pytest.fixture
def client(tmp_path,database_engine,quick_login,monkeypatch):
    monkeypatch.setattr(option_module.edge_tts,"list_voices",AsyncMock(side_effect=ConnectionError()))
    with TestClient(create_app(tmp_path,[sys.executable,str(FAKE)],engine=database_engine)) as session:
        quick_login(session)
        monkeypatch.setattr(session.app.state.runner,"enqueue",lambda job:None)
        yield session


def test_effects_contract_and_worker_legacy(client,monkeypatch):
    assert client.post("/api/jobs",json={"topic":"Ocean","effects_mode":"bad"}).status_code==422
    for mode in ("off","subtle",None):
        response=client.post("/api/jobs",json={"topic":"Ocean","effects_mode":mode})
        assert response.status_code==201
        job=response.json()
        assert job["options"]["effects_mode"]==(mode or "off")
        stored=client.app.state.store.get(job["id"])
        command=client.app.state.runner.command_for(stored)
        assert command[command.index("--effects")+1]==(mode or "off")
        stored.options.pop("effects_mode")
        command=client.app.state.runner.command_for(stored)
        assert command[command.index("--effects")+1]=="off"
    options=client.get("/api/options").json()
    assert options["effects_presets"]==[{"value":"off","label":"Off"},{"value":"subtle","label":"Subtle"}]
    monkeypatch.setattr(client.app.state.options,"settings",lambda:Settings(effects_mode="subtle"))
    assert client.post("/api/jobs",json={"topic":"Ocean"}).json()["options"]["effects_mode"]=="subtle"


def test_owned_cutaway_credits_roundtrip_without_private_data(client):
    store=client.app.state.store
    job=client.post("/api/jobs",json={"topic":"Ocean","effects_mode":"subtle"}).json()
    credit=dict(provider="pexels",video_id="2",page_url="https://www.pexels.com/video/2/",
                author="Creator",keyword="waves",license_url="https://www.pexels.com/license/")
    source=dict(scene_index=1,provider="pexels",video_id="1",page_url="https://www.pexels.com/video/1/",
                author="Creator",keyword="ocean",cutaway={**credit,"download_url":"PRIVATE","file":"PRIVATE"})
    write_json(store.workspace(job["id"]).sources,[source])
    response=client.get(f"/api/jobs/{job['id']}/sources")
    assert response.json()[0]["cutaway"]==credit and "PRIVATE" not in response.text
    store.replace_sources(job["id"],[source])
    assert client.get(f"/api/jobs/{job['id']}/sources").json()[0]["cutaway"]==credit
    write_json(store.workspace(job["id"]).sources,[{**source,"video_id":"other"}])
    assert "cutaway" not in client.get(f"/api/jobs/{job['id']}/sources").json()[0]
    assert client.post("/api/auth/dev/quick-login",json={"account":"tenant-b"},headers={"Origin":"http://localhost:3000"}).status_code==200
    assert client.get(f"/api/jobs/{job['id']}/sources").status_code==404
