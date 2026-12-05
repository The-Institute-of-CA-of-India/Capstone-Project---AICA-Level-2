"""Heavy background jobs that run in their OWN process.

The Excel log and the periodic maintenance (daily summary, backups, achievements) can take
seconds and use a lot of CPU. Running them as threads inside the window process makes the
window stutter (Python threads share one interpreter lock) and lets them hold the shared
database lock. Here each job opens its own database connection in a separate, low-priority
process; the window only starts it and reads a short JSON result.

    python main.py --job excel --user alice
    python main.py --job maintenance --user alice
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time

from .logger import get_logger

log = get_logger("jobs")

JOBS = ("excel", "maintenance")
_running: dict[tuple[str, str], subprocess.Popen] = {}
_guard = threading.Lock()


# ----------------------------------------------------------------- child side
def run_job(name: str, username: str) -> dict:
    """Executed inside the child process. Returns a JSON-serialisable result."""
    from .analytics import Analytics
    from .auth import AuthStore
    from .config import Paths
    from .data_manager import DataManager
    from .database import Database
    from .excel_log import ExcelLogger
    from .gamification import Gamification
    from .settings import Settings
    from .tracker import local_day

    paths = Paths().ensure()
    paths.bind_user(username)
    db = Database(paths.db_path)
    auth = AuthStore(paths.auth_db_path)
    try:
        settings = Settings(db)
        analytics = Analytics(db, settings)
        if name == "excel":
            out = ExcelLogger(db, analytics, paths, username, auth).write_month()
            return {"ok": True, "path": str(out)}
        if name == "maintenance":
            analytics.rebuild_daily_summary(local_day(time.time()), settings.device_id)
            DataManager(db, settings, paths).auto_backup_if_due()
            keep = int(auth.get_meta("photo_keep_days", 30) or 0)
            auth.purge_photos(keep)
            return {"ok": True, "new": Gamification(db, analytics, settings).evaluate()}
        return {"ok": False, "error": f"unknown job {name}"}
    finally:
        for closer in (db.close, auth.close):
            try:
                closer()
            except Exception:
                pass


def child_main(name: str, username: str) -> int:
    try:
        res = run_job(name, username)
    except Exception as exc:  # noqa: BLE001
        res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    sys.stdout.write("\n@@RESULT@@" + json.dumps(res) + "\n")
    sys.stdout.flush()
    return 0 if res.get("ok") else 1


# ---------------------------------------------------------------- parent side
def _command(name: str, username: str) -> tuple[list[str], str]:
    from .config import IS_FROZEN, install_dir
    base = [sys.executable] if IS_FROZEN else [_console_python(), str(install_dir() / "main.py")]
    return base + ["--job", name, "--user", username], str(install_dir())


def _console_python() -> str:
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):  # pythonw has no stdout to read the result from
        import os
        cand = exe[:-len("pythonw.exe")] + "python.exe"
        if os.path.exists(cand):
            return cand
    return exe


def run_in_process(name: str, username: str, timeout: float = 300) -> dict:
    """Blocking call meant for a worker thread: start the job process and wait for it.
    The UI thread is never involved. Only one process per (job, user) at a time."""
    key = (name, username)
    with _guard:
        if key in _running and _running[key].poll() is None:
            return {"ok": True, "skipped": "already running"}
        cmd, cwd = _command(name, username)
        flags = 0
        if sys.platform == "win32":
            # no console flash + below-normal priority so it never competes with the window
            flags = 0x08000000 | 0x00004000
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace", creationflags=flags)
        _running[key] = proc
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return {"ok": False, "error": f"{name} took longer than {int(timeout)}s and was stopped"}
    finally:
        with _guard:
            _running.pop(key, None)
    for line in reversed((out or "").splitlines()):
        if line.startswith("@@RESULT@@"):
            return json.loads(line[len("@@RESULT@@"):])
    return {"ok": False, "error": (err or out or "job exited without a result").strip()[-400:]}


def stop_all() -> None:
    with _guard:
        for p in _running.values():
            if p.poll() is None:
                p.kill()
        _running.clear()
