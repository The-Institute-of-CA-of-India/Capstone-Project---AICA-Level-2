"""Daily backup of the database and key file; restore."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path

from .context import AppContext

KEEP_DAYS = 60


def backup_dir(ctx: AppContext) -> Path:
    return ctx.db.sys_dir / "BACKUP"


def run_backup(ctx: AppContext, force: bool = False) -> Path | None:
    """Back up once a day (called at login).  Returns the backup folder or None."""
    today = date.today().isoformat()
    if not force and ctx.db.get_setting("last_backup") == today:
        return None
    target = backup_dir(ctx) / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    target.mkdir(parents=True, exist_ok=True)
    with ctx.db.file_lock():
        src = sqlite3.connect(ctx.db.path)
        dst = sqlite3.connect(target / "kyc.db")
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
    shutil.copy2(ctx.cipher.key_file, target / "kyc.key")
    ctx.db.set_setting("last_backup", today)
    _prune(ctx)
    return target


def _prune(ctx: AppContext) -> None:
    folders = sorted(p for p in backup_dir(ctx).iterdir() if p.is_dir())
    for old in folders[:-KEEP_DAYS]:
        shutil.rmtree(old, ignore_errors=True)


def list_backups(ctx: AppContext) -> list[Path]:
    return sorted((p for p in backup_dir(ctx).iterdir() if (p / "kyc.db").exists()), reverse=True)


def restore(ctx: AppContext, folder: Path) -> None:
    """Replace the live database with a backup (current one is kept as a safety copy)."""
    ctx.require_admin()
    folder = Path(folder)
    if not (folder / "kyc.db").exists():
        raise FileNotFoundError("That backup has no database file.")
    with ctx.db.file_lock():
        safety = backup_dir(ctx) / f"before_restore_{datetime.now():%Y%m%d_%H%M%S}"
        safety.mkdir(parents=True)
        shutil.copy2(ctx.db.path, safety / "kyc.db")
        shutil.copy2(ctx.cipher.key_file, safety / "kyc.key")
        shutil.copy2(folder / "kyc.db", ctx.db.path)
        if (folder / "kyc.key").exists():
            shutil.copy2(folder / "kyc.key", ctx.cipher.key_file)
    ctx.db.audit(ctx.user_email, "database restored", details=folder.name)
