from datetime import timedelta
import logging

import pytest

from pipeline import daily_logging
from pipeline.config import Settings, register_secrets
from pipeline.daily_logging import DailyLogHandler, configure_daily_logging


@pytest.fixture
def remove_test_handlers():
    root = logging.getLogger()
    original_level = root.level
    yield
    for handler in tuple(root.handlers):
        if getattr(handler, "_video_maker_daily_role", None) in {"api", "pipeline"}:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(original_level)


def test_daily_files_roll_over_by_local_date(tmp_path, monkeypatch, remove_test_handlers):
    first_day = daily_logging._today()
    handler = DailyLogHandler(tmp_path, "pipeline", 14)
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    root.info("first day")
    handler.flush()

    monkeypatch.setattr(daily_logging, "_today", lambda: first_day + timedelta(days=1))
    handler.doRollover()
    root.info("next day")
    handler.flush()

    assert (tmp_path / f"pipeline-{first_day.isoformat()}.log").read_text(encoding="utf-8").count("first day") == 1
    assert (tmp_path / f"pipeline-{(first_day + timedelta(days=1)).isoformat()}.log").read_text(encoding="utf-8").count("next day") == 1


def test_retention_only_removes_expired_role_logs(tmp_path, remove_test_handlers):
    today = daily_logging._today()
    expired = today - timedelta(days=15)
    recent = today - timedelta(days=13)
    (tmp_path / f"api-{expired.isoformat()}.log").write_text("old", encoding="utf-8")
    (tmp_path / f"api-{recent.isoformat()}.log").write_text("recent", encoding="utf-8")
    (tmp_path / f"pipeline-{expired.isoformat()}.log").write_text("other role", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("keep", encoding="utf-8")

    configure_daily_logging("api", Settings(log_retention_days=14), tmp_path)

    assert not (tmp_path / f"api-{expired.isoformat()}.log").exists()
    assert (tmp_path / f"api-{recent.isoformat()}.log").exists()
    assert (tmp_path / f"pipeline-{expired.isoformat()}.log").exists()
    assert (tmp_path / "notes.txt").exists()


def test_file_logs_redact_messages_and_exception_details(tmp_path, remove_test_handlers):
    secret = "daily-log-secret-123"
    register_secrets([secret])
    handler = configure_daily_logging("pipeline", Settings(), tmp_path)
    logger = logging.getLogger("daily_logging.redaction_test")
    try:
        raise RuntimeError(f"provider rejected {secret}")
    except RuntimeError:
        logger.exception("request included %s", secret)
    handler.flush()

    content = next(tmp_path.glob("pipeline-*.log")).read_text(encoding="utf-8")
    assert secret not in content
    assert content.count("[REDACTED]") >= 2


def test_configuration_is_idempotent_for_repeated_initialization(tmp_path, remove_test_handlers):
    root = logging.getLogger()
    first = configure_daily_logging("api", Settings(), tmp_path)
    second = configure_daily_logging("api", Settings(log_level="DEBUG"), tmp_path)
    root.setLevel(logging.INFO)
    root.info("one record")
    first.flush()

    assert first is second
    assert sum(getattr(item, "_video_maker_daily_role", None) == "api" for item in root.handlers) == 1
    log = next(tmp_path.glob("api-*.log")).read_text(encoding="utf-8")
    assert log.count("one record") == 1
    assert first.level == logging.DEBUG


def test_unavailable_file_handler_keeps_console_logging(tmp_path, caplog, remove_test_handlers):
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("file blocks directory creation", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        handler = configure_daily_logging("pipeline", Settings(), blocked / "logs")

    assert handler is None
    assert "console logging remains active" in caplog.text


def test_write_failure_disables_file_handler_and_keeps_console(tmp_path, caplog, monkeypatch, remove_test_handlers):
    handler = configure_daily_logging("pipeline", Settings(), tmp_path)
    monkeypatch.setattr(handler, "_open", lambda: (_ for _ in ()).throw(OSError("private path detail")))
    with caplog.at_level(logging.WARNING):
        logging.getLogger().warning("trigger write")

    assert handler not in logging.getLogger().handlers
    assert "console logging remains active" in caplog.text
    assert "private path detail" not in caplog.text
