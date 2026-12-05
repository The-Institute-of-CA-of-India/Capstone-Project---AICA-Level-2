"""Backups, restore, retention, raw export, deletion and Windows autostart."""
from __future__ import annotations

import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from .analytics import Analytics, Period, dstr
from .config import APP_NAME, IS_FROZEN, IS_WINDOWS, install_dir
from .database import Database
from .logger import get_logger

log = get_logger("data")


class DataManager:
    def __init__(self, db: Database, settings, paths):
        self.db = db
        self.settings = settings
        self.paths = paths

    # backups
    def backup(self, label: str = "manual") -> Path:
        name = f"workpulse_{label}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        dest = self.db.backup(self.paths.backups_dir / name)
        self.db.audit("backup_created", str(dest))
        self._prune_backups()
        return dest

    def list_backups(self) -> list[Path]:
        return sorted(self.paths.backups_dir.glob("workpulse_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)

    def _prune_backups(self) -> None:
        keep = int(self.settings.get("backup_keep"))
        autos = [p for p in self.list_backups() if "_auto_" in p.name]
        for old in autos[keep:]:
            try:
                old.unlink()
            except OSError:
                pass

    def auto_backup_if_due(self) -> Path | None:
        if not self.settings.get("auto_backup"):
            return None
        autos = [p for p in self.list_backups() if "_auto_" in p.name]
        if autos and time.time() - autos[0].stat().st_mtime < 24 * 3600:
            return None
        return self.backup("auto")

    def restore(self, path: Path) -> None:
        self.backup("pre_restore")
        self.db.restore(path)
        self.settings.reload()
        self.db.audit("backup_restored", str(path))

    # retention / deletion
    def apply_retention(self) -> int:
        days = int(self.settings.get("retention_days") or 0)
        if days <= 0:
            return 0
        cutoff = dstr(date.today() - timedelta(days=days))
        return self.delete_range(None, cutoff, inclusive_end=False, audit=False)

    def delete_range(self, start: str | None, end: str, inclusive_end: bool = True, audit: bool = True) -> int:
        op = "<=" if inclusive_end else "<"
        cond = f"day {op} ?"
        params: list = [end]
        if start:
            cond = f"day >= ? AND {cond}"
            params = [start, end]
        with self.db.transaction() as c:
            n = c.execute(f"DELETE FROM activity_segments WHERE {cond}", params).rowcount
            c.execute(f"DELETE FROM activity_sessions WHERE {cond} AND is_open=0", params)
            for table in ("idle_periods", "reminder_logs", "focus_sessions", "mood_logs", "daily_summaries"):
                extra = " AND is_open=0" if table == "idle_periods" else ""
                c.execute(f"DELETE FROM {table} WHERE {cond}{extra}", params)
        if audit:
            self.db.audit("data_deleted", f"{start or 'beginning'} → {end}")
        if n:
            log.info("Deleted %d segment(s) (%s → %s)", n, start, end)
        return n

    def delete_all(self) -> None:
        with self.db.transaction() as c:
            for table in ("activity_segments", "activity_sessions", "idle_periods", "reminder_logs",
                          "focus_sessions", "mood_logs", "daily_summaries", "achievements", "sync_logs"):
                c.execute(f"DELETE FROM {table} WHERE " + ("is_open=0" if table in
                          ("activity_segments", "activity_sessions", "idle_periods") else "1=1"))
        self.db.audit("data_deleted", "all history")
        try:
            self.db.execute("VACUUM")
        except Exception:
            pass

    # export
    def export_raw(self, analytics: Analytics, p: Period, path: Path) -> Path:
        import pandas as pd
        rows = analytics.raw_sessions(p)
        df = pd.DataFrame(rows)
        path = Path(path)
        if path.suffix.lower() == ".xlsx":
            df.to_excel(path, index=False, sheet_name="Raw activity")
        else:
            df.to_csv(path, index=False, encoding="utf-8-sig")
        self.db.audit("raw_export", f"{path} ({len(rows)} rows)")
        return path


# Windows autostart (HKCU Run key — per user, no admin rights required)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command() -> str:
    if IS_FROZEN:
        return f'"{sys.executable}" --minimized'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(sys.executable)
    return f'"{exe}" "{install_dir() / "main.py"}" --minimized'


def set_autostart(enabled: bool) -> bool:
    if not IS_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:
        log.error("Autostart change failed: %s", exc)
        return False


def autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False
