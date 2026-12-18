"""Per-computer configuration (where the shared storage root is, Tesseract path).

Firm-wide settings (SMTP, alert days, file-name code toggle, labels) live in the
shared database instead, so every staff PC sees the same values.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


def local_app_dir() -> Path:
    """Folder for this PC's config file (not shared)."""
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    path = base / "KYCManager"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_tesseract_path() -> str:
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if Path(candidate).exists():
            return candidate
    return ""


@dataclass
class LocalConfig:
    storage_root: str = ""
    tesseract_path: str = field(default_factory=default_tesseract_path)
    last_email: str = ""

    @classmethod
    def path(cls) -> Path:
        override = os.environ.get("KYC_CONFIG_FILE")
        return Path(override) if override else local_app_dir() / "config.json"

    @classmethod
    def load(cls) -> "LocalConfig":
        p = cls.path()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                cfg = cls()
                for k, v in data.items():
                    if hasattr(cfg, k):
                        setattr(cfg, k, v)
                return cfg
            except (OSError, ValueError):
                pass
        return cls()

    def save(self) -> None:
        p = self.path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")


def system_dir(storage_root: str | Path) -> Path:
    """Hidden-ish system folder inside the shared storage root."""
    return Path(storage_root) / "_KYC_SYSTEM"
