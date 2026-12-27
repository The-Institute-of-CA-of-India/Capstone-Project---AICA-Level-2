"""PyInstaller entry-point launcher for Red-Team Financial Analyst.

Starts the bundled Streamlit application cleanly on a free local TCP port
and auto-opens the user's default web browser.
"""

from __future__ import annotations

import logging
import os
import socket
import sys
import threading
import time
import traceback
import webbrowser


def _get_base_dir() -> str:
    """Resolve asset root directory for both frozen PyInstaller and dev modes."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS  # type: ignore[attr-defined]
    return os.path.dirname(os.path.abspath(__file__))


def _get_log_path() -> str:
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "app_startup.log")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_startup.log")


def _find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def _open_browser_later(url: str, delay: float = 2.5) -> None:
    time.sleep(delay)
    try:
        webbrowser.open(url)
    except Exception:
        logging.exception("Failed to open default browser automatically for %s", url)


def main() -> None:
    log_path = _get_log_path()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_path, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )

    try:
        base_dir = _get_base_dir()
        if base_dir not in sys.path:
            sys.path.insert(0, base_dir)

        app_path = os.path.join(base_dir, "app.py")
        if not os.path.exists(app_path):
            raise FileNotFoundError(f"Bundled Streamlit app not found at: {app_path}")

        port = int(os.environ.get("RTFA_PORT", "0")) or _find_free_port("127.0.0.1")
        url = f"http://127.0.0.1:{port}"

        # Mandatory environment variables BEFORE importing Streamlit
        os.environ["STREAMLIT_GLOBAL_DEVELOPMENT_MODE"] = "false"
        os.environ["STREAMLIT_SERVER_HEADLESS"] = "true"
        os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"

        logging.info("Starting Red-Team Financial Analyst on %s", url)
        logging.info("Resolved app.py path: %s (frozen=%s)", app_path, getattr(sys, "frozen", False))

        if os.environ.get("RTFA_NO_BROWSER", "0") != "1":
            threading.Thread(target=_open_browser_later, args=(url, 2.5), daemon=True).start()

        import streamlit.web.cli as stcli

        sys.argv = [
            "streamlit",
            "run",
            app_path,
            "--server.port",
            str(port),
            "--server.address",
            "127.0.0.1",
            "--global.developmentMode=false",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ]
        sys.exit(stcli.main())
    except SystemExit:
        raise
    except Exception:
        err = traceback.format_exc()
        logging.error("Fatal startup error:\n%s", err)
        print("\n[ERROR] Red-Team Financial Analyst failed to start. See app_startup.log for details.\n")
        print(err)
        sys.exit(1)


if __name__ == "__main__":
    main()
