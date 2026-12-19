"""Central location for every file/folder the application uses.

All runtime data lives under %LOCALAPPDATA%\\TRACESDownloader on Windows
(or ~/.traces_downloader elsewhere) so the program folder can stay read-only
and a PyInstaller one-file build works without write access next to the EXE.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "TRACESDownloader"
APP_TITLE = "TRACES Certificate Downloader (Form 130 / 131)"
APP_VERSION = "1.0.0"


def _base_data_dir() -> Path:
    override = os.environ.get("TRACES_DL_HOME")
    if override:
        return Path(override)
    if sys.platform.startswith("win"):
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(root) / APP_NAME
    return Path.home() / ".traces_downloader"


def resource_dir() -> Path:
    """Folder with bundled read-only resources (works inside PyInstaller)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


DATA_DIR = _base_data_dir()
CONFIG_DIR = DATA_DIR / "config"
LOG_DIR = DATA_DIR / "logs"
DB_PATH = DATA_DIR / "traces_downloader.db"
SETTINGS_PATH = CONFIG_DIR / "settings.json"
SELECTORS_PATH = CONFIG_DIR / "selectors.json"
STAGING_DIR = DATA_DIR / "staging"
SCREENSHOT_DIR = DATA_DIR / "screenshots"
BROWSER_PROFILE_DIR = DATA_DIR / "browser"


def ensure_dirs() -> None:
    for d in (DATA_DIR, CONFIG_DIR, LOG_DIR, STAGING_DIR, SCREENSHOT_DIR):
        d.mkdir(parents=True, exist_ok=True)
