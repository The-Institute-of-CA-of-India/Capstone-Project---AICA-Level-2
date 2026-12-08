"""Runtime settings, read from CAOFFICE_* environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def default_data_dir() -> Path:
    # Deliberately outside the project folder: SQLite files inside a synced
    # folder (OneDrive, Dropbox) can be corrupted by the sync client.
    base = os.environ.get("LOCALAPPDATA")
    return Path(base) / "CAOffice" if base else Path.home() / ".caoffice"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")
    cookie_secure: bool = False
    session_hours: int = 12
    timezone: str = "Asia/Kolkata"
    max_body_bytes: int = 20 * 1024 * 1024
    ssl_cert: str | None = None
    ssl_key: str | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "caoffice.db"

    def today(self) -> date:
        try:
            return datetime.now(ZoneInfo(self.timezone)).date()
        except (ZoneInfoNotFoundError, ValueError):
            return date.today()

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        env = dict(os.environ) if env is None else env
        get = lambda key, default=None: env.get("CAOFFICE_" + key) or default
        host = get("HOST", "127.0.0.1")
        hosts = get("ALLOWED_HOSTS")
        if hosts:
            allowed = tuple(h.strip() for h in hosts.split(",") if h.strip())
        else:
            allowed = ("127.0.0.1", "localhost")
            if host not in ("0.0.0.0", "::", *allowed):
                allowed += (host,)
        cert, key = get("SSL_CERT"), get("SSL_KEY")
        secure = get("COOKIE_SECURE")
        return cls(
            data_dir=Path(get("DATA_DIR") or default_data_dir()),
            host=host,
            port=int(get("PORT", "8000")),
            allowed_hosts=allowed,
            cookie_secure=(secure.lower() in ("1", "true", "yes")) if secure else bool(cert),
            session_hours=int(get("SESSION_HOURS", "12")),
            timezone=get("TZ", "Asia/Kolkata"),
            ssl_cert=cert,
            ssl_key=key,
        )
