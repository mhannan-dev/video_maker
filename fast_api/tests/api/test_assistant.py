import asyncio
import logging
from types import SimpleNamespace

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app.assistant import ChatRequest, next_chunk, reserve_request
from app.auth import resolve_session
from app.db import AssistantRequestRecord, alembic_config, upgrade_to_head
from app.main import create_app
from pipeline.config import Settings, redact

KEY = "synthetic-assistant-key-for-tests"  # secret-scan: allow


class FakeStream:
    def __init__(self, parts):
        self.parts=iter(parts); self.closed=False
    def __aiter__(self):
        return self
    async def __anext__(self):
        try: value=next(self.parts)
        except StopIteration: raise StopAsyncIteration from None
        if isinstance(value,Exception): raise value
        return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=value))])
    async def close(self):
        self.closed=True


class FakeClient:
    def __init__(self):
        self.chat=SimpleNamespace(completions=self);self.parts=["Hello ","world"];self.calls=[];self.streams=[];self.fail=False
    async def create(self, **kwargs):
        # Simulate the SDK's debug request diagnostics, which include prompt data.
        logging.getLogger("openai._base_client").debug("Request options: %s %s", kwargs, KEY)
        self.calls.append(kwargs)
        if self.fail: raise RuntimeError("PRIVATE upstream detail " + KEY)
        stream=FakeStream(self.parts);self.streams.append(stream);return stream


@pytest.fixture
def setup(tmp_path,database_engine,quick_login):
    fake=FakeClient()
    app=create_app(tmp_path,engine=database_engine,assistant_client=fake)
    app.state.options.settings=lambda:Settings(deepseek_api_key=KEY)
    with TestClient(app) as client:
        identity=quick_login(client)
        yield client,fake,identity


def body():
    return {"messages":[{"role":"user","content":"A PRIVATE idea about oceans"}],"language":"en",
            "context":{"page":"/generate/video","topic":"Ocean","duration":15,"format":"vertical"}}


def test_auth_and_csrf_required(setup):
    client,fake,_=setup
    client.headers.pop("X-CSRF-Token")
    assert client.post("/api/assistant/chat",json=body()).status_code==403
    client.cookies.clear()
    assert client.get("/api/assistant/config").status_code==401
    assert client.post("/api/assistant/chat",json=body()).status_code==401
    assert not fake.calls


def test_config_missing_key_and_model_fallback(setup):
    client,fake,_=setup
    client.app.state.options.settings=lambda:Settings()
    assert client.get("/api/assistant/config").json()=={"available":False,"model":"deepseek-chat"}
    response=client.post("/api/assistant/chat",json=body())
    assert response.status_code==503 and response.json()=={"detail":"Assistant is not configured"}
    client.app.state.options.settings=lambda:Settings(deepseek_api_key=KEY,assistant_model="assistant-test-model")
    assert client.get("/api/assistant/config").json()["model"]=="assistant-test-model"
    assert not fake.calls


@pytest.mark.parametrize("change",["system","count","length","total","empty","blank","last_assistant","language","context"])
def test_limits_are_422_before_provider(setup,change):
    client,fake,_=setup;payload=body()
    if change=="system": payload["messages"][0]["role"]="system"
    if change=="count": payload["messages"]*=21
    if change=="length": payload["messages"][0]["content"]="x"*4001
    if change=="total": payload["messages"]=[{"role":"user","content":"x"*4000}]*7
    if change=="empty": payload["messages"][0]["content"]=""
    if change=="blank": payload["messages"][0]["content"]=" \n "
    if change=="last_assistant": payload["messages"][0]["role"]="assistant"
    if change=="language": payload["language"]="fr"
    if change=="context": payload["context"]["workspace_id"]="other"
    assert client.post("/api/assistant/chat",json=payload).status_code==422
    assert not fake.calls


def test_stream_prompt_and_private_logs(setup,caplog):
    client,fake,_=setup;payload=body();payload["language"]="bn"
    with caplog.at_level(logging.INFO):
        response=client.post("/api/assistant/chat",json=payload)
    assert response.status_code==200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'event: delta\ndata: {"text": "Hello "}' in response.text
    assert 'event: done\ndata: {}' in response.text
    prompt=fake.calls[0]["messages"][0]
    assert prompt["role"]=="system" and "standard Bangladeshi Bangla" in prompt["content"]
    assert "```script" in prompt["content"] and "5–20" in prompt["content"]
    assert fake.streams[0].closed
    assert "PRIVATE" not in caplog.text and KEY not in caplog.text
    assert "messages=1" in caplog.text and "outcome=done" in caplog.text
    assert redact(KEY)=="[REDACTED]"


def test_sdk_request_diagnostics_stay_private_with_application_debug(setup,caplog):
    client,_,_=setup
    with caplog.at_level(logging.DEBUG):
        assert client.post("/api/assistant/chat",json=body()).status_code==200
    assert "A PRIVATE idea" not in caplog.text and KEY not in caplog.text
    assert "Request options:" not in caplog.text
    assert "outcome=done" in caplog.text


@pytest.mark.parametrize("stage",["open","first","later"])
def test_provider_errors_are_generic_and_close(setup,caplog,stage):
    client,fake,_=setup
    if stage=="open": fake.fail=True
    else: fake.parts=([RuntimeError("PRIVATE " + KEY)] if stage=="first" else ["Hello",RuntimeError("PRIVATE " + KEY)])
    response=client.post("/api/assistant/chat",json=body())
    assert response.status_code==(200 if stage=="later" else 502)
    if stage=="later": assert "event: error" in response.text and "event: done" not in response.text
    assert "PRIVATE" not in response.text and KEY not in response.text
    assert "PRIVATE" not in caplog.text and KEY not in caplog.text
    assert all(stream.closed for stream in fake.streams)


def test_rate_limit_is_per_user_with_retry_after(setup):
    client,fake,_=setup
    for _ in range(30): assert client.post("/api/assistant/chat",json=body()).status_code==200
    response=client.post("/api/assistant/chat",json=body())
    assert response.status_code==429 and 1<=int(response.headers["Retry-After"])<=600
    assert len(fake.calls)==30


def test_migration_and_timestamp_expiry(database_engine):
    assert "assistant_requests" in inspect(database_engine).get_table_names()
    # An independent user hash needs no content or workspace persistence.
    for _ in range(30): reserve_request(database_engine,"synthetic-user",now=1000)
    reserve_request(database_engine,"synthetic-user",now=1600)
    with database_engine.connect() as connection:
        rows=connection.execute(select(AssistantRequestRecord)).all()
    assert len(rows)==1 and "synthetic-user" not in str(rows)
    with database_engine.begin() as connection:
        command.downgrade(alembic_config(connection),"0006_youtube_studio")
    assert "assistant_requests" not in inspect(database_engine).get_table_names()
    upgrade_to_head(database_engine)


@pytest.fixture
def anyio_backend(): return "asyncio"


@pytest.mark.anyio
async def test_disconnect_cancels_a_pending_read():
    class Request:
        async def is_disconnected(self): return True
    class Waiting:
        async def __anext__(self): await asyncio.sleep(30)
    with pytest.raises(asyncio.CancelledError): await next_chunk(Waiting(),Request())


@pytest.mark.anyio
async def test_generator_cancellation_closes_upstream(setup):
    client,fake,identity=setup
    class Request:
        async def is_disconnected(self): return False
    endpoint=next(route.endpoint for route in client.app.routes if getattr(route,"path",None)=="/api/assistant/chat")
    context=resolve_session(client.app.state.engine,client.cookies.get("vm_session"))
    response=await endpoint(ChatRequest(**body()),Request(),context)
    await anext(response.body_iterator)
    await response.body_iterator.aclose()
    assert fake.streams[-1].closed


@pytest.mark.anyio
async def test_disconnect_before_body_starts_also_closes_upstream(setup):
    client,fake,_=setup
    class Request:
        async def is_disconnected(self): return False
    endpoint=next(route.endpoint for route in client.app.routes if getattr(route,"path",None)=="/api/assistant/chat")
    context=resolve_session(client.app.state.engine,client.cookies.get("vm_session"))
    response=await endpoint(ChatRequest(**body()),Request(),context)
    async def receive(): return {"type":"http.disconnect"}
    async def send(message): raise OSError("disconnected")
    with pytest.raises(Exception):
        await response({"type":"http","asgi":{"spec_version":"2.4"}},receive,send)
    assert fake.streams[-1].closed
