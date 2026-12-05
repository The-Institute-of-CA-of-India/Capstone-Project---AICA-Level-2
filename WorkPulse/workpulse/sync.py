"""Optional, opt-in synchronisation of daily activity summaries to a central server.

Only aggregated daily summaries are sent (totals per category and per
application). Window titles, websites' page titles, files and documents are
never uploaded.
"""
from __future__ import annotations

import json
import platform
import threading
import time
from datetime import date, timedelta

import requests

from .analytics import Analytics, dstr
from .config import APP_VERSION
from .database import Database
from .logger import get_logger

log = get_logger("sync")


class SyncError(Exception):
    pass


class SyncClient:
    def __init__(self, db: Database, settings, analytics: Analytics):
        self.db = db
        self.settings = settings
        self.analytics = analytics
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_status = "never"
        self.last_ts = 0.0

    # config helpers
    def _cfg(self) -> dict:
        return self.settings.get("server") or {}

    def _url(self, path: str) -> str:
        base = (self._cfg().get("url") or "").rstrip("/")
        if not base:
            raise SyncError("Server URL is not configured.")
        if not (base.startswith("https://") or base.startswith("http://localhost")
                or base.startswith("http://127.0.0.1")):
            raise SyncError("For security the server URL must use HTTPS (http is allowed for localhost only).")
        return base + path

    def _log(self, status: str, message: str, records: int = 0) -> None:
        self.db.execute("INSERT INTO sync_logs(ts, status, message, records) VALUES (?,?,?,?)",
                        (time.time(), status, message[:500], records))
        self.last_status, self.last_ts = status, time.time()

    # API calls
    def register(self, url: str, registration_code: str, device_name: str) -> str:
        cfg = self._cfg()
        cfg.update(url=url.strip(), device_name=device_name.strip())
        self.settings.set("server", cfg)
        payload = {"registration_code": registration_code, "device_id": self.settings.device_id,
                   "device_name": device_name or platform.node(), "hostname": platform.node(),
                   "os": f"{platform.system()} {platform.release()}", "app_version": APP_VERSION}
        try:
            r = requests.post(self._url("/api/v1/devices/register"), json=payload, timeout=15,
                              verify=cfg.get("verify_ssl", True))
        except requests.RequestException as exc:
            self._log("error", f"Registration failed: {exc}")
            raise SyncError(f"Could not reach server: {exc}") from exc
        if r.status_code != 200:
            self._log("error", f"Registration rejected ({r.status_code}): {r.text[:200]}")
            raise SyncError(f"Server rejected registration ({r.status_code}): {r.text[:200]}")
        token = r.json()["device_token"]
        cfg["device_token"] = token
        self.settings.set("server", cfg)
        self.db.audit("server_registered", url)
        self._log("ok", "Device registered")
        return token

    def build_payload(self, days_back: int = 7) -> list[dict]:
        cfg = self._cfg()
        today = date.today()
        out = []
        for i in range(days_back, -1, -1):
            day = dstr(today - timedelta(days=i))
            self.analytics.rebuild_daily_summary(day, self.settings.device_id)
        rows = self.db.query("SELECT * FROM daily_summaries WHERE synced_ts IS NULL OR updated_ts > synced_ts "
                             "ORDER BY day")
        for r in rows:
            apps = json.loads(r["apps_json"] or "[]")
            if not cfg.get("share_app_names", True):
                apps = []
            out.append({"day": r["day"], "active_seconds": r["active"], "idle_seconds": r["idle"],
                        "productive_seconds": r["productive"], "neutral_seconds": r["neutral"],
                        "entertainment_seconds": r["entertainment"], "sessions": r["sessions"],
                        "switches": r["switches"], "score": r["score"], "focus_minutes": r["focus_minutes"],
                        "top_app": r["top_app"] if cfg.get("share_app_names", True) else None,
                        "apps": [{"app": a["app"], "seconds": a["seconds"], "sessions": a["sessions"],
                                  "category": a["category"]} for a in apps]})
        return out

    def sync_now(self) -> int:
        cfg = self._cfg()
        if not cfg.get("enabled"):
            raise SyncError("Server sync is disabled.")
        if not cfg.get("device_token"):
            raise SyncError("This device is not registered yet.")
        payload = self.build_payload()
        if not payload:
            self._log("ok", "Nothing new to sync")
            return 0
        try:
            r = requests.post(self._url("/api/v1/sync"),
                              json={"device_id": self.settings.device_id, "summaries": payload},
                              headers={"Authorization": f"Bearer {cfg['device_token']}"},
                              timeout=30, verify=cfg.get("verify_ssl", True))
        except requests.RequestException as exc:
            self._log("error", f"Network error: {exc}")
            raise SyncError(f"Could not reach server: {exc}") from exc
        if r.status_code != 200:
            self._log("error", f"Server error {r.status_code}: {r.text[:200]}")
            raise SyncError(f"Server returned {r.status_code}: {r.text[:200]}")
        now = time.time()
        with self.db.transaction() as c:
            for item in payload:
                c.execute("UPDATE daily_summaries SET synced_ts=? WHERE day=?", (now, item["day"]))
        self._log("ok", f"Synced {len(payload)} day(s)", len(payload))
        log.info("Synced %d daily summaries", len(payload))
        return len(payload)

    def test_connection(self) -> str:
        cfg = self._cfg()
        r = requests.get(self._url("/api/v1/health"), timeout=10, verify=cfg.get("verify_ssl", True))
        r.raise_for_status()
        return r.json().get("status", "ok")

    # background loop
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="WorkPulseSync", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        self._stop.wait(60)
        while not self._stop.is_set():
            cfg = self._cfg()
            if cfg.get("enabled") and cfg.get("device_token"):
                try:
                    self.sync_now()
                except SyncError as exc:
                    log.warning("sync: %s", exc)
                except Exception:
                    log.exception("unexpected sync failure")
            interval = max(5, int(cfg.get("interval_minutes", 30))) * 60
            self._stop.wait(interval)
