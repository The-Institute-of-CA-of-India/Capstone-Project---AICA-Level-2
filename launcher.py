"""Entry point used by start scripts and by the packaged Windows .exe.

Starts the Streamlit server on http://localhost:8501 and opens the browser.

The Windows .exe is built WITHOUT a console window (black screen). Therefore:
  * all output goes to <data folder>/Logs/launcher.log,
  * a start-up error is shown in a Windows message box,
  * the tool stops with the "⏻ Close the tool" button in the sidebar, by itself when no browser tab has been
    open for IDLE_STOP_MINUTES, or with "Stop GSTR9 Tool.bat".
Starting it again while it is running only opens the browser.
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

PORT = 8501
URL = f"http://localhost:{PORT}"
# stop the hidden server when no browser tab is open for this long (GST_RECON_IDLE_MINUTES overrides, for tests)
IDLE_STOP_MINUTES = float(os.environ.get("GST_RECON_IDLE_MINUTES", "30"))


def base_dir() -> Path:
    # PyInstaller unpacks bundled files to sys._MEIPASS
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def no_console() -> bool:
    """True for the windowed .exe (or pythonw): there is no console to print to."""
    return sys.stdout is None or sys.stderr is None or not hasattr(sys.stdout, "fileno") or \
        bool(os.environ.get("GST_RECON_NO_CONSOLE"))


def redirect_output() -> Path | None:
    """Send print / log output to Logs/launcher.log (a windowed program has no console)."""
    try:
        sys.path.insert(0, str(base_dir()))
        from gstrecon.config import data_root
        log_dir = data_root() / "Logs"
    except Exception:
        log_dir = Path.home() / "GST_Reconciliation" / "Logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        path = log_dir / "launcher.log"
        if path.exists() and path.stat().st_size > 5_000_000:
            path.replace(path.with_suffix(".old.log"))
        f = open(path, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f
        print(f"\n===== {time.strftime('%d-%m-%Y %H:%M:%S')} start =====")
        return path
    except Exception:
        devnull = open(os.devnull, "w")
        sys.stdout = sys.stderr = devnull
        return None


def message_box(text: str, title: str = "GSTR-9 Table 8A Reconciliation") -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x10 | 0x40000)   # error icon, top-most
            return
        except Exception:
            pass
    print(text)


def open_browser_when_ready() -> None:
    for _ in range(240):
        if port_in_use(PORT):
            webbrowser.open(URL)
            return
        time.sleep(0.5)
    message_box("The tool did not start within 2 minutes.\nSee the log file in the 'Logs' folder of "
                "GST_Reconciliation for details.")


def active_tabs() -> int | None:
    """Number of browser tabs connected to the tool (None if it cannot be told)."""
    try:
        from streamlit.runtime import Runtime
        if not Runtime.exists():
            return None
        return int(Runtime.instance()._session_mgr.num_active_sessions())
    except Exception:
        return None


def idle_watchdog(minutes: float = IDLE_STOP_MINUTES) -> None:
    """With no console window the user cannot 'close' the server; stop it when no tab has been open for a while."""
    seen, idle_since, started = False, None, time.time()
    while True:
        time.sleep(min(20.0, max(1.0, minutes * 60 / 4)))
        n = active_tabs()
        if n is None:
            continue
        if n > 0:
            seen, idle_since = True, None
            continue
        if not seen and time.time() - started < 2 * minutes * 60:
            continue                     # give the browser time to open the first tab
        idle_since = idle_since or time.time()
        if time.time() - idle_since >= minutes * 60:
            print(f"No browser tab open for {minutes:g} minutes - stopping.")
            os._exit(0)


def main() -> None:
    hidden = no_console()
    if hidden:
        redirect_output()
    if port_in_use(PORT):
        print(f"Port {PORT} is already in use - the application is already running. Opening {URL}")
        webbrowser.open(URL)
        return

    if getattr(sys, "frozen", False):
        # In the .exe, use the system Edge/Chrome for Playwright (no browser download needed).
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")
    os.environ["GST_RECON_LAUNCHER"] = "1"

    from streamlit.web import cli as stcli

    app = str(base_dir() / "app.py")
    sys.argv = [
        "streamlit", "run", app,
        f"--server.port={PORT}",
        "--server.address=localhost",
        "--server.headless=true",
        "--global.developmentMode=false",
        "--browser.gatherUsageStats=false",
        "--server.fileWatcherType=none",
        "--client.toolbarMode=minimal",
        "--server.maxUploadSize=500",
        "--theme.base=light",
        "--theme.primaryColor=#123F78",
    ]
    threading.Thread(target=open_browser_when_ready, daemon=True).start()
    if hidden:
        threading.Thread(target=idle_watchdog, daemon=True).start()
    print(f"GSTR-9 Table 8A Reconciliation is starting at {URL}")
    if not hidden:
        print("Keep this window open while using the application. Close it to stop.")
    sys.exit(stcli.main())


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:          # no console: tell the user in a message box
        import traceback
        traceback.print_exc()
        message_box(f"The tool could not start:\n\n{exc}\n\nDetails are in GST_Reconciliation\\Logs\\launcher.log.")
        sys.exit(1)
