"""Self-diagnosis: checks Python, packages, data folders, database, Qt and live Windows tracking.

Run:  python main.py --diagnose      (or WorkPulse.exe --diagnose, or WorkPulse_Setup.bat -> Diagnose)
Writes logs/diagnose.txt — send that file when reporting a problem. It contains no activity data.
"""
from __future__ import annotations

import importlib
import os
import platform
import sys
import time
import traceback
from pathlib import Path


def run() -> int:
    lines: list[str] = []
    problems: list[str] = []
    report: list[Path] = []

    def out(msg: str = "") -> None:
        lines.append(msg)
        try:
            print(msg, flush=True)
        except Exception:
            pass
        if report:  # written as we go, so a hard crash still leaves a report
            try:
                report[0].write_text("\n".join(lines), encoding="utf-8")
            except OSError:
                pass

    def check(name: str, fn) -> object:
        try:
            res = fn()
            out(f"[ OK ] {name}" + (f": {res}" if res not in (None, True) else ""))
            return res
        except Exception as exc:
            out(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
            problems.append(f"{name}: {exc}")
            lines.append("       " + traceback.format_exc().replace("\n", "\n       "))
            return None

    out("WorkPulse diagnostics  " + time.strftime("%Y-%m-%d %H:%M:%S"))
    out("=" * 60)
    out(f"Python      : {sys.version.split()[0]} ({platform.architecture()[0]})  {sys.executable}")
    out(f"OS          : {platform.platform()}")
    out(f"Frozen EXE  : {bool(getattr(sys, 'frozen', False))}")
    out(f"Working dir : {os.getcwd()}")
    if sys.version_info >= (3, 14):
        out("[WARN] Python 3.14+ is very new; some packages may not have wheels yet. Python 3.12 is recommended.")
    out("")

    for mod in ("PySide6", "psutil", "pandas", "matplotlib", "PIL", "docx", "reportlab", "openpyxl", "requests"):
        check(f"import {mod}", lambda m=mod: getattr(importlib.import_module(m), "__version__", "ok"))
    if sys.platform == "win32":
        check("import win32api (optional)", lambda: importlib.import_module("win32api") and "ok")
    out("")

    from .config import Paths
    paths = check("data folders", lambda: Paths().ensure() and "created / writable")
    paths = Paths().ensure() if paths else None
    if paths:
        report.append(paths.logs_dir / "diagnose.txt")
        out(f"       root      : {paths.root}")
        out(f"       database  : {paths.db_path}")

        def _db():
            from .auth import AuthStore
            from .database import Database
            auth = AuthStore(paths.auth_db_path)
            users = auth.list_users()
            auth.close()
            parts = [f"{len(users)} account(s)"]
            for u in users:
                dbp = paths.user_db_path(u["username"])
                if dbp.exists():
                    db = Database(dbp)
                    n = db.scalar("SELECT COUNT(*) FROM activity_sessions", default=0)
                    cons = db.get_setting("consent", {})
                    db.close()
                    parts.append(f"{u['username']} ({u['role']}): {n} sessions, consent={'yes' if cons.get('accepted') else 'NO'}")
                else:
                    parts.append(f"{u['username']} ({u['role']}): no data yet")
            return "; ".join(parts)
        check("accounts & databases", _db)
    out("")

    def _qt():
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from PySide6.QtWidgets import QSystemTrayIcon
        return f"Qt OK, system tray available={QSystemTrayIcon.isSystemTrayAvailable()}"
    check("Qt / PySide6 GUI", _qt)

    def _cam():
        from PySide6.QtMultimedia import QMediaDevices
        cams = QMediaDevices.videoInputs()
        return f"{len(cams)} camera(s): " + ", ".join(c.description() for c in cams) if cams else "no camera found"
    check("Camera (photo check-in)", _cam)

    def _ui():
        from .ui import main_window  # noqa: F401  (imports every page)
        return "all UI modules import"
    check("UI modules", _ui)
    out("")

    if sys.platform == "win32":
        from .win_api import get_provider
        prov = check("Windows tracking provider", get_provider)
        if prov is not None:
            check("locked?", lambda: prov.is_locked())
            check("idle seconds", lambda: round(prov.idle_seconds(), 1))
            out("Sampling the foreground window for 6 seconds - switch between a couple of apps now...")
            seen = []
            for _ in range(6):
                fg = None
                try:
                    fg = prov.foreground()
                except Exception as exc:
                    problems.append(f"foreground(): {exc}")
                    out(f"[FAIL] foreground(): {exc}")
                    break
                label = f"{fg.exe} (pid {fg.pid})" if fg else "None"
                seen.append(label)
                out(f"       {label}")
                time.sleep(1)
            if seen and all(s == "None" for s in seen):
                problems.append("foreground window could not be read")
    else:
        out("[INFO] Not Windows: live foreground tracking is unavailable on this OS.")

    out("")
    out("=" * 60)
    if problems:
        out(f"RESULT: {len(problems)} problem(s) found:")
        for p in problems:
            out("  - " + p.splitlines()[0])
    else:
        out("RESULT: everything looks OK.")
    if report:
        out(f"Report saved to {report[0]}")
    return 1 if problems else 0
