"""Logging with automatic secret redaction.

Every password/token the application touches is registered with
``register_secret`` and is replaced by ``******`` in all log output (file,
console and the live GUI log), even if a developer accidentally logs it.
"""
from __future__ import annotations

import logging
import logging.handlers
import queue
import re
import threading

from . import paths

_SECRETS: set[str] = set()
_SECRETS_LOCK = threading.Lock()
_PATTERNS = [
    re.compile(r"(?i)(password|passwd|pwd|psw|captcha|token)(\s*[=:]\s*)(\S+)"),
]

GUI_LOG_QUEUE: "queue.Queue[logging.LogRecord]" = queue.Queue(maxsize=5000)


def register_secret(value: str | None) -> None:
    if value and len(value) >= 3:
        with _SECRETS_LOCK:
            _SECRETS.add(value)


def redact(text: str) -> str:
    with _SECRETS_LOCK:
        secrets = sorted(_SECRETS, key=len, reverse=True)
    for s in secrets:
        if s in text:
            text = text.replace(s, "******")
    for pat in _PATTERNS:
        text = pat.sub(lambda m: f"{m.group(1)}{m.group(2)}******", text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # pragma: no cover
            msg = str(record.msg)
        record.msg = redact(msg)
        record.args = ()
        return True


class GuiQueueHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            GUI_LOG_QUEUE.put_nowait(record)
        except queue.Full:
            try:
                GUI_LOG_QUEUE.get_nowait()
                GUI_LOG_QUEUE.put_nowait(record)
            except queue.Empty:
                pass


_configured = False


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    global _configured
    logger = logging.getLogger("traces")
    if _configured:
        return logger
    paths.ensure_dirs()
    logger.setLevel(level)
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%Y-%m-%d %H:%M:%S")
    redactor = RedactingFilter()

    fh = logging.handlers.RotatingFileHandler(
        paths.LOG_DIR / "activity.log", maxBytes=5_000_000, backupCount=10, encoding="utf-8"
    )
    fh.setFormatter(fmt)
    fh.addFilter(redactor)
    logger.addHandler(fh)

    gh = GuiQueueHandler()
    gh.setFormatter(fmt)
    gh.addFilter(redactor)
    logger.addHandler(gh)

    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    sh.addFilter(redactor)
    logger.addHandler(sh)
    logger.propagate = False
    _configured = True
    return logger


log = logging.getLogger("traces")
