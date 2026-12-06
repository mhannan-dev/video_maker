import pytest
from pathlib import Path
from dataclasses import fields
from types import SimpleNamespace

from pipeline import config


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch, request):
    # Keep fake keys from one test out of another test's logs, and keep real
    # workstation credentials out of offline tests. Integration tests opt in.
    if request.node.get_closest_marker("integration"):
        return
    monkeypatch.setattr(config, "_secrets", set())
    for setting in fields(config.Settings):
        monkeypatch.delenv(setting.name.upper(), raising=False)


@pytest.fixture(autouse=True)
def prevent_live_open_media_requests(monkeypatch, request):
    """Keep ordinary tests offline; provider tests replace requests.get with fixtures."""
    if request.node.get_closest_marker("integration"):
        return
    from pipeline import broll

    def empty_response(url, *args, **kwargs):
        if url == broll.COMMONS_API:
            payload = {"query": {"pages": []}}
        elif url == broll.ARCHIVE_SEARCH:
            payload = {"response": {"docs": []}}
        elif str(url).startswith(broll.ARCHIVE_METADATA):
            payload = {"files": [], "metadata": {}}
        else:
            return requests_get(url, *args, **kwargs)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload)

    requests_get = broll.requests.get
    monkeypatch.setattr(broll.requests, "get", empty_response)


@pytest.fixture(autouse=True)
def keep_real_local_library_out_of_offline_tests(monkeypatch, request):
    """Only local-library fixtures and explicit integration tests read creator assets."""
    if (request.node.get_closest_marker("integration")
            or request.node.module.__name__.endswith(("test_local_library", "test_coverr"))):
        return
    from pipeline import local_library
    monkeypatch.setattr(local_library, "load_library", lambda _settings: [])


@pytest.fixture(autouse=True)
def fake_media_signatures(monkeypatch, request):
    """Fake clip bytes still need signatures; dedupe tests exercise the real sampler."""
    if (request.node.get_closest_marker("integration")
            or request.node.module.__name__.endswith("test_dedupe")):
        return
    from pipeline import dedupe
    import hashlib

    def signature(path, duration=None):
        try:
            data = Path(path).read_bytes()
        except OSError:
            data = b""
        digest = hashlib.sha256(str(path).encode() + b"\0" + data).digest()
        return {"v": 1, "hashes": [digest[offset:offset + 8].hex()
                                   for offset in (0, 8, 16)]}

    monkeypatch.setattr(dedupe, "signature_for", signature)
    monkeypatch.setattr(dedupe, "signature_for_image", lambda path: signature(path))


def pytest_sessionfinish(session, exitstatus):
    # An empty scaffold is a valid suite during group 1.
    if (exitstatus == pytest.ExitCode.NO_TESTS_COLLECTED
            and not list(Path(__file__).parent.glob("test_*.py"))):
        session.exitstatus = pytest.ExitCode.OK
