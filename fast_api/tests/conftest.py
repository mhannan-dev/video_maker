import pytest
from pathlib import Path
from dataclasses import fields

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


def pytest_sessionfinish(session, exitstatus):
    # An empty scaffold is a valid suite during group 1.
    if (exitstatus == pytest.ExitCode.NO_TESTS_COLLECTED
            and not list(Path(__file__).parent.glob("test_*.py"))):
        session.exitstatus = pytest.ExitCode.OK
