"""Paths, constants and bootstrap configuration for WorkPulse."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_NAME = "WorkPulse"
APP_VERSION = "2.1.0"
APP_TAGLINE = "System Activity & Productivity Intelligence"
APP_ID = "WorkPulse.Desktop.2"
IS_WINDOWS = sys.platform == "win32"
IS_FROZEN = bool(getattr(sys, "frozen", False))


def install_dir() -> Path:
    """Folder that holds WorkPulse.exe (frozen) or the project root (source)."""
    if IS_FROZEN:
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Folder that holds bundled read-only resources (assets)."""
    if IS_FROZEN and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return install_dir()


def _writable(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".wp_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _data_root() -> Path:
    env = os.environ.get("WORKPULSE_HOME")
    if env:
        return Path(env).expanduser().resolve()
    base = install_dir()
    if _writable(base / "config"):
        return base
    # Installed somewhere read-only (e.g. Program Files) -> per-user data folder
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(local) / APP_NAME


class Paths:
    """All file-system locations used by the application."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else _data_root()
        self.config_dir = self.root / "config"
        self.database_dir = self.root / "database"
        self.logs_dir = self.root / "logs"
        self.backups_dir = self.root / "backups"
        self.default_reports_dir = self.root / "reports"
        self.assets_dir = resource_dir() / "assets"
        self.bootstrap_file = self.config_dir / "workpulse.json"
        self._bootstrap: dict = {}

    def ensure(self) -> "Paths":
        for d in (self.config_dir, self.database_dir, self.logs_dir,
                  self.backups_dir, self.default_reports_dir):
            d.mkdir(parents=True, exist_ok=True)
        self._bootstrap = self._load_bootstrap()
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        return self

    # bootstrap config (settings needed before the database is open)
    def _load_bootstrap(self) -> dict:
        try:
            if self.bootstrap_file.exists():
                return json.loads(self.bootstrap_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        return {}

    def save_bootstrap(self, **values) -> None:
        self._bootstrap.update(values)
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.bootstrap_file.write_text(json.dumps(self._bootstrap, indent=2), encoding="utf-8")

    @property
    def db_path(self) -> Path:
        if getattr(self, "_user_db", None):
            return self._user_db
        custom = self._bootstrap.get("db_path")
        return Path(custom) if custom else self.database_dir / "workpulse.db"

    @property
    def reports_dir(self) -> Path:
        custom = self._bootstrap.get("reports_dir")
        return Path(custom) if custom else self.default_reports_dir

    @property
    def avatar_path(self) -> Path:
        name = getattr(self, "username", "")
        return self.config_dir / (f"avatar_{safe_name(name)}.png" if name else "avatar.png")

    # multi-user locations
    @property
    def auth_db_path(self) -> Path:
        return self.database_dir / "auth.db"

    @property
    def users_db_dir(self) -> Path:
        return self.database_dir / "users"

    def user_db_path(self, username: str) -> Path:
        return self.users_db_dir / f"{safe_name(username)}.db"

    @property
    def photos_dir(self) -> Path:
        return self.root / "photos"

    @property
    def excel_log_dir(self) -> Path:
        return self.logs_dir / "excel"

    def bind_user(self, username: str) -> "Paths":
        """Point db_path at this user's own database (migrating a single-user database once)."""
        self.username = username
        target = self.user_db_path(username)
        target.parent.mkdir(parents=True, exist_ok=True)
        legacy = self.database_dir / "workpulse.db"
        if not target.exists() and legacy.exists() and not self._bootstrap.get("legacy_migrated"):
            import shutil
            for suffix in ("", "-wal", "-shm"):
                src = Path(str(legacy) + suffix)
                if src.exists():
                    shutil.move(str(src), str(target) + suffix)
            self.save_bootstrap(legacy_migrated=username)
        self._user_db = target
        return self


def safe_name(name: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in name.lower())[:40] or "user"
