"""Offline Playwright app; delayed chunks prove Next's SSE proxy is incremental."""
import asyncio
from types import SimpleNamespace

from app.main import create_app
from pipeline.config import Settings


class Stream:
    def __aiter__(self):
        return self.generate()
    async def generate(self):
        for index,text in enumerate(("First chunk", " and second chunk")):
            if index:
                await asyncio.sleep(1.2)
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text))])
    async def close(self):
        pass


class Client:
    def __init__(self): self.chat=SimpleNamespace(completions=self)
    async def create(self,**kwargs): return Stream()


app=create_app(assistant_client=Client())
app.state.assistant_settings=lambda:Settings(deepseek_api_key="synthetic-assistant-proxy-key")  # secret-scan: allow
