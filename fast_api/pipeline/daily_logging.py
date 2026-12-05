"""Daily UTF-8 file logging shared by the API process and pipeline CLI."""

from __future__ import annotations

import copy
from datetime import date, timedelta
import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
import re
import sys
import time

from .config import SecretFilter
from .paths import CODE_ROOT

_ROLES = {"api", "pipeline"}
_LOG_FILE = re.compile(r"^(api|pipeline)-(\d{4}-\d{2}-\d{2})\.log$")


def _today() -> date:
    return date.today()


class DailyLogHandler(TimedRotatingFileHandler):
    """Rotate by local midnight into explicit role-YYYY-MM-DD.log files."""

    def __init__(self, log_dir: Path, role: str, retention_days: int):
        self.log_dir = Path(log_dir)
        self.role = role
        self.retention_days = retention_days
        self.log_dir.mkdir(parents=True, exist_ok=True)
        filename = self._path_for(_today())
        super().__init__(
            filename,
            when="midnight",
            interval=1,
            backupCount=0,
            encoding="utf-8",
            delay=True,
            utc=False,
        )
        self.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        self._prune(_today())

    def _path_for(self, day: date) -> Path:
        return self.log_dir / f"{self.role}-{day.isoformat()}.log"

    def emit(self, record: logging.LogRecord) -> None:
        safe_record = copy.copy(record)
        SecretFilter().filter(safe_record)
        super().emit(safe_record)

    def _prune(self, today: date) -> None:
        cutoff = today - timedelta(days=self.retention_days - 1)
        try:
            for candidate in self.log_dir.iterdir():
                if candidate.is_symlink() or not candidate.is_file():
                    continue
                match = _LOG_FILE.fullmatch(candidate.name)
                if not match or match.group(1) != self.role:
                    continue
                try:
                    log_day = date.fromisoformat(match.group(2))
                except ValueError:
                    continue
                if log_day < cutoff:
                    candidate.unlink(missing_ok=True)
        except OSError:
            # Retention is best-effort; opening today's log remains useful.
            return

    def doRollover(self) -> None:
        if self.stream:
            self.stream.flush()
            self.stream.close()
            self.stream = None
        now = int(time.time())
        self.baseFilename = str(self._path_for(_today()).resolve())
        self.rolloverAt = self.computeRollover(now)
        while self.rolloverAt <= now:
            self.rolloverAt += self.interval
        self.stream = self._open()
        self._prune(_today())

    def handleError(self, record: logging.LogRecord) -> None:
        if getattr(self, "_disabled_after_error", False):
            return
        self._disabled_after_error = True
        root = logging.getLogger()
        root.removeHandler(self)
        try:
            self.close()
        except OSError:
            pass
        root.warning(
            "Daily %s log file is unavailable; console logging remains active",
            self.role,
        )


def _protect_existing_handlers() -> None:
    secret_filter = SecretFilter()
    root = logging.getLogger()
    known_loggers = [
        root,
        *(value for value in logging.Logger.manager.loggerDict.values()
          if isinstance(value, logging.Logger)),
    ]
    for logger in known_loggers:
        for handler in logger.handlers:
            if type(handler) is not logging.StreamHandler or handler.stream not in (sys.stdout, sys.stderr):
                continue
            if not any(getattr(item, "_video_maker_secret_filter", False) for item in handler.filters):
                setattr(secret_filter, "_video_maker_secret_filter", True)
                handler.addFilter(secret_filter)


def configure_daily_logging(
    role: str,
    settings,
    log_dir: Path | str | None = None,
) -> DailyLogHandler | None:
    """Attach one role-specific daily file handler; file errors never stop work."""
    if role not in _ROLES:
        raise ValueError("role must be api or pipeline")
    root = logging.getLogger()
    _protect_existing_handlers()
    destination = Path(log_dir or CODE_ROOT / "logs").resolve()
    level = getattr(logging, settings.log_level)
    for handler in tuple(root.handlers):
        if getattr(handler, "_video_maker_daily_role", None) != role:
            continue
        if Path(handler.baseFilename).parent.resolve() == destination:
            handler.setLevel(level)
            handler.retention_days = settings.log_retention_days
            handler._prune(_today())
            return handler
        root.removeHandler(handler)
        handler.close()
    try:
        handler = DailyLogHandler(destination, role, settings.log_retention_days)
        handler.setLevel(level)
    except OSError:
        root.warning(
            "Daily %s log file could not be initialized; console logging remains active",
            role,
        )
        return None
    handler._video_maker_daily_role = role
    root.addHandler(handler)
    return handler
