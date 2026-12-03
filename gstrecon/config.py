"""Application configuration: data root location and default settings."""
from __future__ import annotations

import copy
import os
from pathlib import Path

ENV_HOME = "GST_RECON_HOME"


def data_root() -> Path:
    """Root folder holding all local data (GST_Reconciliation/).

    Defaults to ~/GST_Reconciliation; override with the GST_RECON_HOME
    environment variable (useful for tests and portable installs).
    """
    root = os.environ.get(ENV_HOME)
    path = Path(root).expanduser() if root else Path.home() / "GST_Reconciliation"
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_root() / "gst_recon.db"


DEFAULT_SETTINGS: dict = {
    # Matching rules of the reconciliation engine (same defaults as the browser tool).
    "matching": {
        "tol_taxable": 1.0, "tol_igst": 1.0, "tol_cgst": 1.0, "tol_sgst": 1.0,   # Rs. per head
        "dateTolDays": 0,              # date difference above this -> PARTIALLY MATCHED
        "validationWindowDays": 7,     # Level 3/4/5/6 date window
        "separators": " -/\\._,#:;'\"()[]",
        "ignoreCase": True, "stripLeadingZeros": True, "stripFY": True,
        "enableL3": True, "enableL4": True, "enableL5": True, "enableL6": True,
        "fuzzyThreshold": 80, "rcmSeparate": True, "absAmounts": False,
    },
    "portal": {
        # Browser to drive. "msedge" ships with Windows, so the .exe needs
        # no separate browser download. Falls back in order.
        "browser_channels": ["msedge", "chrome", "chromium"],
        "step_timeout_ms": 15000,
        "login_wait_minutes": 10,
        "close_after_download": True,   # close the portal window and reconcile automatically
        "switch_windows": True,         # Windows: minimise the tool while the portal is used, then restore it
    },
}


def default_settings() -> dict:
    return copy.deepcopy(DEFAULT_SETTINGS)


def merge_settings(stored: dict | None) -> dict:
    """Overlay stored settings on defaults so new keys always exist."""
    merged = default_settings()
    for section, values in (stored or {}).items():
        if isinstance(values, dict) and section in merged:
            merged[section].update(values)
        else:
            merged[section] = values
    return merged
