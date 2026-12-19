"""TRACES Certificate Downloader - entry point.

    python main.py                 start the application (opens in your web browser)
    python main.py --template X    write a blank Client_Credentials.xlsx to X and exit
"""
from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path


_LOCK_HANDLE = None


def _single_instance() -> bool:
    """Only one copy may run: two copies would share the database and fight over TRACES sessions."""
    global _LOCK_HANDLE
    from app import paths
    lock = paths.DATA_DIR / "app.lock"
    try:
        fh = open(lock, "a+")
        if sys.platform.startswith("win"):
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        _LOCK_HANDLE = fh            # held until the process exits (released automatically)
        return True
    except OSError:
        return False


def _first_run_setup(settings, log) -> None:
    """One-time housekeeping done on the user's PC at start-up:
    1. install bundled wheels (pywinauto etc.) from tools/wheels if they are missing,
    2. apply settings_override.json placed next to main.py (then rename it to *.applied),
    3. move PDFs the TRACES utility left in its own sub-folders up into the period folders."""
    import json
    import re
    import subprocess
    from pathlib import Path

    from app import pdf_utility

    root = pdf_utility.app_root()
    if sys.platform.startswith("win") and not getattr(sys, "frozen", False):
        try:
            import pywinauto  # noqa: F401
        except ImportError:
            wheels = root / "tools" / "wheels"
            if wheels.is_dir() and any(wheels.glob("*.whl")):
                log.info("Installing PDF-utility automation packages from %s", wheels)
                r = subprocess.run([sys.executable, "-m", "pip", "install", "--no-index", "--find-links",
                                    str(wheels), "pywinauto"], capture_output=True, text=True)
                log.info("pip: %s", (r.stdout or r.stderr).strip().splitlines()[-1:] or "done")
    ov = root / "settings_override.json"
    if ov.is_file():
        try:
            data = json.loads(ov.read_text(encoding="utf-8"))
            for k, v in data.items():
                settings.set(k, v, save=False)
            settings.save()
            ov.replace(ov.with_suffix(".json.applied"))
            log.info("Applied settings from %s: %s", ov.name, ", ".join(data))
        except Exception as exc:
            log.warning("Could not apply %s: %s", ov.name, exc)
    dl = Path(settings.get("download_root") or "")
    if dl.is_dir():
        rx = re.compile(r"^\d{3}_[A-Z]{5}\d{4}[A-Z]_Q[1-4]_\d{4}-\d{2}$")
        for sub in [p for p in dl.rglob("*") if p.is_dir() and rx.match(p.name)]:
            n = pdf_utility.flatten_pdfs(sub.parent)
            log.info("Filed %d PDF(s) into %s", n, sub.parent)


def _open_browser_when_ready(port: int) -> None:
    """Streamlit runs headless (no first-run e-mail prompt on the console); we open the page ourselves."""
    import socket
    import threading
    import time
    import webbrowser

    def wait_and_open():
        for _ in range(120):
            try:
                with socket.create_connection(("localhost", port), timeout=1):
                    break
            except OSError:
                time.sleep(0.5)
        webbrowser.open(f"http://localhost:{port}")

    threading.Thread(target=wait_and_open, daemon=True).start()


def _safe_console() -> None:
    """Windows consoles often use cp1252: never let a symbol such as '⚠' in a log line crash the app."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


def main() -> int:
    _safe_console()
    ap = argparse.ArgumentParser(description="TRACES Form 130/131 certificate downloader")
    ap.add_argument("--template", help="create Client_Credentials.xlsx template at this path and exit")
    ap.add_argument("--simulation", action="store_true", help="start in simulation (practice) mode")
    args = ap.parse_args()

    from app import paths
    from app.log_setup import setup_logging

    paths.ensure_dirs()
    log = setup_logging()

    if args.template:
        from app.excel_master import create_template

        print(create_template(args.template))
        return 0

    if not _single_instance():
        # already running: just bring the user to it
        import webbrowser
        from app.settings import Settings
        port = int(Settings().get("web_port") or 8501)
        webbrowser.open(f"http://localhost:{port}")
        log.info("Already running - opened the browser page again")
        return 0

    from app.database import Database
    from app.portal import selectors
    from app.security import Vault
    from app.settings import Settings

    settings = Settings()
    _first_run_setup(settings, log)
    if args.simulation:
        settings.set("portal_mode", "simulation")
    selectors.load()  # writes editable selectors.json on first run
    db = Database()
    vault = Vault()
    from app.pdf_utility import app_root
    flag = app_root() / "clear_history.flag"
    if flag.is_file():   # one-time request placed next to main.py
        n = db.clear_history()
        log.info("Download history and pending list cleared at start-up (%d period record(s))", n)
        flag.replace(flag.with_suffix(".flag.done"))

    try:
        from app.excel_master import fix_stored_link_passwords
        n = fix_stored_link_passwords(db, vault)
        if n:
            log.info("Repaired %d stored password(s) that Excel had saved as e-mail links ('mailto:')", n)
    except Exception as exc:
        log.warning("Password check skipped: %s", exc)
    db.close()   # the browser interface opens its own connection

    port = int(settings.get("web_port") or 8501)
    script = paths.resource_dir() / "app" / "web" / "streamlit_app.py"
    log.info("Opening the app in the browser: http://localhost:%d", port)
    _open_browser_when_ready(port)
    try:
        from streamlit.web import cli as stcli
        sys.argv = ["streamlit", "run", str(script),
                    "--server.port", str(port), "--server.address", "localhost",
                    "--server.headless", "true",
                    "--browser.gatherUsageStats", "false", "--server.fileWatcherType", "none",
                    "--server.runOnSave", "false", "--client.toolbarMode", "minimal",
                    "--theme.base", "light", "--theme.primaryColor", "#4F46E5",
                    "--server.maxUploadSize", "50"]
        return stcli.main() or 0
    except SystemExit as exc:
        return int(exc.code or 0)
    except Exception:
        log.error("Fatal error:\n%s", traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
