"""Backup: a consistent copy of the database, all stored files, scan folder and settings."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from .config import Config


def backup(cfg: Config, target: str) -> str:
    dest = Path(target) / datetime.now().strftime("dms-backup-%Y%m%d-%H%M%S")
    dest.mkdir(parents=True, exist_ok=False)
    src = sqlite3.connect(str(cfg.db_path))
    dst = sqlite3.connect(str(dest / "dms.db"))
    with dst:
        src.backup(dst)                       # safe even while the application is running
    src.close(); dst.close()
    if cfg.storage_path.exists():
        shutil.copytree(cfg.storage_path, dest / "files")
    if cfg.scan_folder.exists():
        shutil.copytree(cfg.scan_folder, dest / "scan_inbox")
    for f in ("settings.json", "secret.key"):
        if (cfg.home / f).exists():
            shutil.copy2(cfg.home / f, dest / f)
    return f"Backup written to {dest}"
