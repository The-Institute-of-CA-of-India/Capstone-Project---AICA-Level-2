"""Application context shared by all services and screens."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

from ..core.config import LocalConfig, system_dir
from ..core.db import Database
from ..core.security import Cipher


@dataclass
class CurrentUser:
    id: int
    email: str
    role: str
    full_name: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == "Admin"


class PermissionDenied(PermissionError):
    pass


class AppContext:
    def __init__(self, storage_root: str | Path, config: LocalConfig | None = None):
        self.config = config or LocalConfig.load()
        self.storage_root = Path(storage_root)
        if not self.storage_root.exists():
            raise FileNotFoundError(
                f"The storage folder {self.storage_root} cannot be reached. "
                "Check the network connection or the path in Settings.")
        self.db = Database(self.storage_root)
        self.cipher = Cipher(system_dir(self.storage_root) / "kyc.key")
        self.user: CurrentUser | None = None
        self.log = self._make_logger()

    def _make_logger(self) -> logging.Logger:
        log = logging.getLogger("kyc_manager")
        if not log.handlers:
            path = system_dir(self.storage_root) / "LOGS" / "app_errors.log"
            handler = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            log.addHandler(handler)
            log.setLevel(logging.INFO)
        return log

    @property
    def user_email(self) -> str | None:
        return self.user.email if self.user else None

    def require_admin(self) -> None:
        if not self.user or not self.user.is_admin:
            raise PermissionDenied("Only an Admin can do this.")

    def audit(self, action: str, client_code: str | None = None, details: str = "", conn=None) -> None:
        # never put client personal data in details; codes and document types only
        self.db.audit(self.user_email, action, client_code, details, conn=conn)
