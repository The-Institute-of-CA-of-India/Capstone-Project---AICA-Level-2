"""OmniBooks desktop launcher - designed & developed by CA Noor (noor36399@gmail.com).

Runs with pythonw.exe (no console window) or as the packaged OmniBooks.exe:
  1. starts the OmniBooks server in the background (or re-uses one that is already running),
  2. opens it in its own app window (Microsoft Edge / Chrome "app" mode: no tabs, no address bar),
  3. shuts the server down about a minute after the last window is closed, taking an automatic backup first
     (Admin > Settings > auto_backup).

    OmniBooks.exe            real books   (http://127.0.0.1:5000)
    OmniBooks.exe --demo     demo data    (http://127.0.0.1:5001)

Network mode (Admin > Settings > lan_mode = 1): the server also listens on the office network so colleagues can
open http://<this computer's IP>:5000 in their browser. Allow the program through Windows Firewall when asked.
"""
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request

FROZEN = getattr(sys, "frozen", False)
if FROZEN:
    ROOT = os.path.dirname(os.path.abspath(sys.executable))     # the installation folder (data\, backups\, data_demo\)
else:
    ROOT = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, ROOT)

from app import brand  # noqa: E402

ENV = brand.APP_ID.upper()
DEMO = "--demo" in sys.argv
PORT = int(os.environ.get(f"{ENV}_PORT") or (5001 if DEMO else 5000))
URL = f"http://127.0.0.1:{PORT}/"
DATA = os.path.join(ROOT, "data_demo" if DEMO else "data")
DB = os.path.join(DATA, "demo.db" if DEMO else "books.db")
IDLE_SECONDS = int(os.environ.get(f"{ENV}_IDLE", 60))
STARTUP_GRACE = int(os.environ.get(f"{ENV}_GRACE", 90))

os.makedirs(DATA, exist_ok=True)
logging.basicConfig(filename=os.path.join(DATA, "launcher.log"), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("launcher")


def message(text, error=True):
    log.log(logging.ERROR if error else logging.INFO, text)
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, brand.PRODUCT, 0x10 if error else 0x40)
    except Exception:
        pass


def hold_mutex():
    """Named mutex so the Setup program knows when the program is open (AppMutex in the installer)."""
    try:
        import ctypes
        return ctypes.windll.kernel32.CreateMutexW(None, False, f"{brand.APP_ID}Running")
    except Exception:
        return None


def is_running():
    try:
        with urllib.request.urlopen(URL + "health", timeout=1.5) as r:
            return brand.PRODUCT.encode() in r.read()
    except Exception:
        return False


def port_busy():
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def read_setting(key, default):
    try:
        if not os.path.exists(DB):
            return default
        c = sqlite3.connect(DB)
        r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        c.close()
        return r[0] if r else default
    except Exception:
        return default


def find_browser():
    candidates = []
    try:
        import winreg
        for exe in ("msedge.exe", "chrome.exe"):
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                        candidates.append(winreg.QueryValue(k, None))
                except OSError:
                    pass
    except ImportError:
        pass
    for base in [os.environ.get(v, "") for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]:
        if base:
            candidates.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
            candidates.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    for name in ("msedge", "google-chrome", "chromium", "chrome"):
        p = shutil.which(name)
        if p:
            candidates.append(p)
    for c in candidates:
        if c and os.path.isfile(c.strip('"')):
            return c.strip('"')
    return None


def open_window():
    exe = find_browser()
    if exe:
        profile = os.path.join(os.environ.get("LOCALAPPDATA") or DATA, brand.APP_ID, "window-demo" if DEMO else "window")
        os.makedirs(profile, exist_ok=True)
        args = [exe, f"--app={URL}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                "--disable-features=Translate", "--disable-background-mode", "--window-size=1480,920"]
        log.info("opening app window with %s", exe)
        return subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    import webbrowser
    log.info("no Edge/Chrome found - using the default browser")
    webbrowser.open(URL)
    return None


def auto_backup(app):
    try:
        from app.backup import make_backup
        if read_setting("auto_backup", "1") != "1":
            return
        dest = make_backup(app.config["DB_PATH"], app.config["DATA_DIR"], app.config["BACKUP_DIR"],
                           read_setting("backup_copy_dir", "") or None, prefix="auto")
        log.info("automatic backup written: %s", dest)
        # keep the last 30 automatic backups
        bdir = app.config["BACKUP_DIR"]
        autos = sorted(f for f in os.listdir(bdir) if f.startswith("auto_") and f.endswith(".zip"))
        for old in autos[:-30]:
            os.remove(os.path.join(bdir, old))
    except Exception:
        log.exception("automatic backup failed")


def self_check():
    """--check: start the application against a temporary folder, write a report, exit. Used after a build."""
    import tempfile
    report = os.path.join(tempfile.gettempdir(), f"{brand.APP_ID}_check.txt")
    try:
        tmp = tempfile.mkdtemp(prefix="omnicheck_")
        os.environ[f"{ENV}_DATA"], os.environ[f"{ENV}_DB"] = tmp, os.path.join(tmp, "books.db")
        from app import create_app
        app = create_app(testing=True)
        with app.test_client() as c:
            ok = c.get("/health").status_code == 200 and c.get("/login").status_code == 200
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"{brand.PRODUCT} {brand.VERSION} self-check {'OK' if ok else 'FAILED'}\n")
        sys.exit(0 if ok else 1)
    except Exception as e:                                   # noqa: BLE001
        with open(report, "w", encoding="utf-8") as f:
            f.write(f"{brand.PRODUCT} {brand.VERSION} self-check FAILED: {e!r}\n")
        sys.exit(2)


def main():
    if "--check" in sys.argv:
        self_check()
    if is_running():
        log.info("server already running on %s - opening a window only", PORT)
        open_window()
        return
    if port_busy():
        message(f"Port {PORT} is used by another program, so {brand.PRODUCT} cannot start.\n\n"
                "Close that program (or restart the computer) and try again.")
        return
    if DEMO and (not os.path.exists(DB) or time.time() - os.path.getmtime(DB) > 30 * 86400):
        from app.demo import build
        log.info("building a fresh demo database")
        build(DB, DATA)
    os.environ[f"{ENV}_DATA"], os.environ[f"{ENV}_DB"] = DATA, DB
    try:
        from app import create_app
        from waitress import create_server
        app = create_app()
        host = "0.0.0.0" if read_setting("lan_mode", "0") == "1" else "127.0.0.1"
        server = create_server(app, host=host, port=PORT, threads=8)
    except Exception as e:
        log.exception("startup failed")
        message(f"{brand.PRODUCT} could not start:\n\n{e}\n\nIf this is a new installation, run the installer again."
                f"\nSupport: {brand.DEVELOPER} - {brand.EMAIL}")
        return
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(60):
        if is_running():
            break
        time.sleep(0.25)
    log.info("server started on %s (host %s, db %s)", URL, host, app.config["DB_PATH"])
    started = time.time()
    app.config["LAST_PING"] = started
    proc = open_window()
    strikes = 0
    while True:
        time.sleep(float(os.environ.get(f"{ENV}_TICK", 5)))
        if time.time() - started < STARTUP_GRACE:
            continue
        browser_open = proc is not None and proc.poll() is None
        idle = time.time() - app.config.get("LAST_PING", started)
        limit = 300 if browser_open else IDLE_SECONDS
        strikes = strikes + 1 if idle > limit else 0
        if strikes >= 5:
            log.info("no open windows for %ds - shutting down", int(idle))
            break
    server.close()
    if not DEMO:
        auto_backup(app)


if __name__ == "__main__":
    _mutex = hold_mutex()
    try:
        main()
    except Exception as e:
        log.exception("fatal")
        message(f"{brand.PRODUCT} stopped unexpectedly:\n\n{e}\n\nDetails are in launcher.log.")
