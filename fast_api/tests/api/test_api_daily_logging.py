import logging

from app import main as app_module


def test_api_logging_setup_writes_daily_file(tmp_path, monkeypatch):
    log_dir = tmp_path / "logs"
    monkeypatch.setattr(app_module, "LOG_DIR", log_dir)
    app_module.configure_api_logging(tmp_path, log_dir)
    app_module.logger.warning("api daily log marker")

    path = next(log_dir.glob("api-*.log"))
    assert "api daily log marker" in path.read_text(encoding="utf-8")
    for handler in tuple(logging.getLogger().handlers):
        if getattr(handler, "_video_maker_daily_role", None) == "api":
            logging.getLogger().removeHandler(handler)
            handler.close()
