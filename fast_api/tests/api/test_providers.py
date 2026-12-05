import asyncio
from unittest.mock import AsyncMock
import httpx

from pipeline.config import Settings
from app import options as module
from app.jobs import JobStore
from app.runner import JobRunner


def test_elevenlabs_voice_options_are_cached_and_key_is_not_exposed(tmp_path, monkeypatch):
    service = module.OptionService(tmp_path)
    settings = Settings(elevenlabs_api_key="eleven-private-test-key")
    monkeypatch.setattr(service, "settings", lambda: settings)
    monkeypatch.setattr(module.edge_tts, "list_voices", AsyncMock(side_effect=ConnectionError()))
    calls = []
    def response(request):
        calls.append(request)
        assert request.headers["xi-api-key"] == settings.elevenlabs_api_key
        if request.url.path.endswith("/v2/voices"):
            return httpx.Response(200, json={"voices":[{"voice_id":"account-voice", "name":"My narrator",
                "labels":{"gender":"female"}, "verified_languages":[{"language_id":"bn","model_id":"eleven_v3"}]}]})
        return httpx.Response(200, json=[{"model_id":"eleven_v3", "can_do_text_to_speech":True,
            "languages":[{"language_id":"bn","name":"Bengali"}]}])
    client_type = httpx.AsyncClient
    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **kwargs: client_type(transport=httpx.MockTransport(response), **kwargs))
    result = asyncio.run(service.options())
    assert result["tts_providers"][1]["voices"][0]["voice_id"] == "account-voice"
    assert result["tts_providers"][1]["voices"][0]["languages"] == ["bn"]
    assert result["elevenlabs_models"][0]["languages"] == ["bn"]
    assert result["tts_providers"][1]["configured"] is True
    assert settings.elevenlabs_api_key not in str(result)
    asyncio.run(service.options())
    assert [call.url.path for call in calls] == ["/v2/voices", "/v1/models"]


def test_provider_and_voice_survive_job_storage_and_resume(tmp_path, database_engine):
    store = JobStore(tmp_path, database_engine)
    original = {"duration":15,"format":"vertical","voice":"selected-eleven-voice", "bgm":"none",
                "tts_provider":"elevenlabs","elevenlabs_model_id":"original-model"}
    job = store.create("Provider selection", original)
    job.status = "failed"
    store.save(job)
    reloaded = JobStore(tmp_path, database_engine)
    runner = JobRunner(reloaded)
    queued = runner.resume(job.id)
    assert queued.options == original
    command = runner.command_for(queued)
    assert command[command.index("--tts-provider") + 1] == "elevenlabs"
    assert command[command.index("--elevenlabs-voice") + 1] == "selected-eleven-voice"
