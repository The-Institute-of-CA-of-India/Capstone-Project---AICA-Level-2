"""JSON settings with defaults; unknown keys are preserved, missing keys filled."""
from __future__ import annotations

import copy
import json
import threading
from pathlib import Path
from typing import Any

from . import paths

DEFAULTS: dict[str, Any] = {
    # --- folders -----------------------------------------------------------
    "download_root": str(Path.home() / "Documents" / "TRACES Certificates"),
    "client_master_path": "",
    "folder_pattern": "{client_name}_{tan}/{fy_label}/{quarter}/{form_label}",
    # --- years -------------------------------------------------------------
    "first_year": "2022-23",          # oldest year shown in the matrix
    "extra_future_years": 1,          # years after the current one to show
    "custom_years": [],               # manually added labels, e.g. "2019-20"
    "new_act_first_tax_year": "2026-27",  # Income-tax Act 2025 starts here
    # --- portal ------------------------------------------------------------
    "portal_mode": "live",            # "live" (TRACES) or "simulation"
    "login_url": "https://traces.tdscpc.gov.in/auth/login/loginScreen",
    "headless": True,                 # Chrome works in the background; the CAPTCHA is shown in the app
    "browser_channel": "chrome",      # chrome (Google Chrome) / msedge / "" (bundled chromium)
    "slow_mo_ms": 150,
    "page_timeout_s": 60,
    "login_wait_s": 45,               # how long to wait for the dashboard after clicking Login
    "captcha_mode": "dialog",         # "dialog" (shown in app) or "browser"
    "manual_wait_timeout_min": 15,    # max wait for user CAPTCHA/KYC action
    "form131_statement_types": ["26Q"],  # default; 27Q can be added per client
    # --- robustness ----------------------------------------------------------
    "max_retries": 3,
    "retry_backoff_s": 5,
    "delay_between_clients_s": 3,
    "request_poll_note": "TRACES usually prepares files within minutes to 48 hours.",
    # --- PDF conversion ------------------------------------------------------
    "java_path": "java",
    "converter_jar": "",              # TRACES-PDF-CONVERTER jar path
    "converter_mode": "utility",      # "utility" (drives TRACES PDF Generation Utility V3) | "assisted" | "cli" | "off"
    "pdf_utility_exe": "",            # blank = tools/pdf_utility/pdf_generation_utility.exe (auto-unpacked)
    "converter_cli_template": "",     # e.g. "{java} -jar {jar} {zip} {password} {out}"
    "converter_timeout_min": 20,
    "pdf_dsc": False,                 # With DSC - honoured only for single-client runs
    "ready_wait_s": 180,              # after requesting, keep checking this long and download at once
    "ready_poll_s": 6,
    "download_wait_s": 90,            # max wait for the file after clicking Download
    "replace_old_files": True,        # a new download replaces the old ZIP + PDFs of the same period
    "allow_local_apps": True,         # auto-allow TRACES "access other apps on this device" prompt
    "login_first": False,             # multi-client START runs clients strictly one by one
    "login_batch_size": 10,           # (only used if login_first is switched on)
    "all_forms_start": False,         # START takes every enabled form of each client
    "reuse_existing_requests": False, # False = always initiate first; reuse an earlier request only if TRACES refuses
    # --- security --------------------------------------------------------------
    "auto_lock_minutes": 0,
    # --- ui --------------------------------------------------------------------
    "appearance": "light",
    "web_port": 8501,                 # the app opens in the browser at http://localhost:<web_port>
    "color_theme": "blue",
}


class Settings:
    _lock = threading.RLock()

    def __init__(self, path: Path | None = None):
        self.path = Path(path or paths.SETTINGS_PATH)
        self.data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        with self._lock:
            if self.path.exists():
                try:
                    stored = json.loads(self.path.read_text(encoding="utf-8"))
                    if isinstance(stored, dict):
                        self.data.update(stored)
                        self._migrate()
                except (OSError, json.JSONDecodeError):
                    pass
            else:
                self.save()

    _OLD_LOGIN_URLS = ("https://www.tdscpc.gov.in/app/login.xhtml", "https://www.tdscpc.gov.in/app/login.xhtml/")

    def _migrate(self) -> None:
        changed = False
        if self.data.get("login_url") in self._OLD_LOGIN_URLS:
            self.data["login_url"] = DEFAULTS["login_url"]
            changed = True
        if not self.data.get("_chrome_migrated"):
            # the app now uses Google Chrome for TRACES
            if self.data.get("browser_channel") in ("msedge", "", None):
                self.data["browser_channel"] = "chrome"
            self.data["_chrome_migrated"] = True
            changed = True
        if not self.data.get("_one_by_one_migrated"):
            # clients are processed strictly one by one (login, work, logout, next)
            self.data["login_first"] = False
            self.data["reuse_existing_requests"] = False
            self.data["_one_by_one_migrated"] = True
            changed = True
        if not self.data.get("_utility_migrated"):
            # TRACES now ships a Windows utility (V3.0) instead of the Java converter
            if self.data.get("converter_mode") == "assisted" and not self.data.get("converter_jar"):
                self.data["converter_mode"] = "utility"
            self.data["_utility_migrated"] = True
            changed = True
        if not self.data.get("_background_migrated"):
            # Chrome runs in the background - nothing opens on screen, CAPTCHA appears in the app
            self.data["headless"] = True
            self.data["captcha_mode"] = "dialog"
            self.data["_background_migrated"] = True
            changed = True
        if changed:
            self.save()

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            tmp.replace(self.path)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any, save: bool = True) -> None:
        with self._lock:
            self.data[key] = value
            if save:
                self.save()

    def __getitem__(self, key: str) -> Any:
        return self.get(key)
