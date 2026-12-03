"""Logging with automatic redaction of secrets (passwords, OTPs, CAPTCHA)."""
from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

from .config import data_root

_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|otp|captcha|secret|token|master[_ ]?key)\b(\s*[:=]\s*)(\S+)"
)


class RedactingFilter(logging.Filter):
    """Masks anything that looks like `password=...` / `otp: ...` in log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # pragma: no cover - malformed record
            return True
        redacted = _SECRET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}***", msg)
        record.msg, record.args = redacted, None
        return True


def redact(text: str) -> str:
    return _SECRET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)


_configured = False


def get_logger(name: str = "gstrecon") -> logging.Logger:
    global _configured
    root = logging.getLogger("gstrecon")
    if not _configured:
        log_dir = data_root() / "Logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        fh = RotatingFileHandler(log_dir / "application.log", maxBytes=5_000_000,
                                 backupCount=5, encoding="utf-8")
        fh.setFormatter(fmt)
        fh.addFilter(RedactingFilter())
        root.addHandler(fh)
        root.setLevel(logging.INFO)
        root.propagate = False
        _configured = True
    return root if name == "gstrecon" else root.getChild(name.replace("gstrecon.", ""))
