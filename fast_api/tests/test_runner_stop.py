"""stop_tree must survive a slow taskkill instead of crashing the worker."""
import subprocess
from unittest.mock import Mock

import pytest

from app import runner


@pytest.mark.skipif(runner.os.name != "nt", reason="taskkill path is Windows-only")
def test_stop_tree_falls_back_when_taskkill_times_out(monkeypatch):
    process = Mock()
    process.poll.return_value = None
    monkeypatch.setattr(runner.subprocess, "run",
                        Mock(side_effect=subprocess.TimeoutExpired("taskkill", 15)))
    runner.stop_tree(process)
    process.kill.assert_called_once()
