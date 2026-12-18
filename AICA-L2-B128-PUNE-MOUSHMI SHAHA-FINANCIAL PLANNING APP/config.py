"""
Central configuration for Shaha & Associates Financial Consultants app.

Holds: app identity, default business details, theme colours, default settings,
and helpers for locating bundled resources and the user's data folder.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------
# App identity
# --------------------------------------------------------------------------
APP_NAME = "Shaha & Associates Financial Consultants"
APP_VERSION = "1.0.0"
DATA_FOLDER_NAME = "Shaha & Associates Financial Consultants"   # folder created under Documents
CONFIG_FOLDER_NAME = "Shaha & Associates Financial Consultants"  # folder created under %APPDATA%

# --------------------------------------------------------------------------
# Theme colours
# --------------------------------------------------------------------------
NAVY = "#14284B"
NAVY_LIGHT = "#1F3B6E"
ORANGE = "#F26A21"
ORANGE_DARK = "#D2550F"
GREEN_LIGHT = "#DFF3E3"
GREEN = "#2E9E4F"
GOLD = "#C9A227"
RED = "#C0392B"
BG = "#F4F6F9"
WHITE = "#FFFFFF"
GREY_BORDER = "#D5DAE1"
TEXT = "#1E2A38"

# --------------------------------------------------------------------------
# Default business details and settings (written to settings.json on first run;
# everything here is editable later in the Settings screen)
# --------------------------------------------------------------------------
DEFAULT_SETTINGS: dict[str, Any] = {
    "business": {
        "name": "SHAHA & ASSOCIATES FINANCIAL CONSULTANTS",
        "address": "",
        "phone": "",
        "email": "",
        "arn": "",
        "euin": "",
        "ria": "",
        "advisor_name": "",
    },
    "disclaimer": (
        "Mutual fund investments are subject to market risks, read all scheme related "
        "documents carefully. Past performance is not indicative of future returns. "
        "Projections in this report are illustrative, based on assumed rates of return "
        "and inflation, and are not guaranteed. Please consult your tax advisor for "
        "tax-related matters."
    ),
    "logo_file": "",            # file name inside <data>/logo; blank = bundled logo
    "show_lakh_crore": True,    # also show amounts as "12.35 Lakh / 1.23 Crore"
    "password_hash": "",        # blank = no login password
    # Printing: blank printer = Windows default; "ask" = show the Windows Print dialog
    "printing": {"printer": "", "copies": 1, "color": True, "ask": True},
    "first_run_done": False,
    # Default assumptions (all marked "verify before use" in the UI)
    "assumptions": {
        "equity_return": 12.0,
        "hybrid_return": 10.0,
        "debt_return": 7.0,
        "gold_return": 8.0,
        "general_inflation": 6.0,
        "post_retirement_return": 8.0,
        "retirement_age": 60,
        "life_expectancy": 85,
        "emergency_months": 6,
        "goal_inflation": {
            "Retirement": 6.0,
            "Child Education": 10.0,
            "Child Marriage": 8.0,
            "House": 7.0,
            "Car": 5.0,
            "Vacation": 7.0,
            "Emergency Fund": 6.0,
            "Custom": 6.0,
        },
    },
}

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------

def resource_path(relative: str) -> Path:
    """Return the absolute path to a bundled resource.

    Works both when running from source and inside a PyInstaller --onefile .exe
    (where files are unpacked to a temporary folder given by sys._MEIPASS).
    Use only for READ-ONLY assets (icon, default logo, fonts) - never for data.
    """
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def documents_folder() -> Path:
    """Return the user's real Documents folder (handles OneDrive redirection)."""
    try:
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_PERSONAL = 5 ("My Documents"), SHGFP_TYPE_CURRENT = 0
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    except Exception:  # not Windows or API unavailable
        pass
    return Path.home() / "Documents"


def default_data_dir() -> Path:
    """Default data folder: Documents\\Shaha & Associates Financial Consultants."""
    return documents_folder() / DATA_FOLDER_NAME


def app_config_dir() -> Path:
    """%APPDATA%\\Shaha & Associates Financial Consultants - stores only the data-folder location."""
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / CONFIG_FOLDER_NAME


def app_config_file() -> Path:
    return app_config_dir() / "config.json"


def read_app_config() -> dict[str, Any]:
    """Read %APPDATA% config.json; returns {} if missing or unreadable.

    utf-8-sig also accepts a file saved by Notepad with a byte-order mark (BOM)."""
    try:
        with open(app_config_file(), "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_app_config(data: dict[str, Any]) -> None:
    """Save %APPDATA% config.json (atomic write)."""
    folder = app_config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "config.json.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, app_config_file())


def get_data_dir() -> Path:
    """Return the configured data folder (or the default if none is set)."""
    cfg = read_app_config()
    path = cfg.get("data_dir")
    return Path(path) if path else default_data_dir()


def set_data_dir(path: Path) -> None:
    """Remember a new data folder location in %APPDATA% config.json."""
    cfg = read_app_config()
    cfg["data_dir"] = str(path)
    write_app_config(cfg)
