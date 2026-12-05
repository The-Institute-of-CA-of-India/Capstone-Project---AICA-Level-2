"""Creates and owns every service; shared by the UI."""
from __future__ import annotations

import threading
import time

from .alerts import AlertEngine
from .analytics import Analytics
from .browser_bridge import BrowserBridge
from .classifier import Classifier
from .config import Paths
from .data_manager import DataManager
from .database import Database
from .focus import FocusManager
from .excel_log import ExcelLogger
from .gamification import Gamification
from .hotkey import GlobalHotkey
from .projects import ProjectManager
from .logger import get_logger
from .reports import ReportGenerator
from .settings import Settings
from .sync import SyncClient
from .system_info import person_details
from .tracker import ActivityTracker, local_day

log = get_logger("context")


class AppContext:
    def __init__(self, paths: Paths, provider=None, user: dict | None = None, auth=None):
        self.user = user or {"username": "local", "display_name": "Local user", "role": "admin"}
        self.auth = auth
        self.paths = paths
        if user:
            paths.bind_user(user["username"])
        self.db = Database(paths.db_path)
        ActivityTracker.recover(self.db)
        self.settings = Settings(self.db)
        self.classifier = Classifier(self.db)
        self.analytics = Analytics(self.db, self.settings)
        bcfg = self.settings.get("bridge")
        self.bridge = BrowserBridge(int(bcfg.get("port", 47811)), bcfg["token"]) if bcfg.get("enabled") else None
        self.tracker = ActivityTracker(self.db, self.settings, self.classifier, provider=provider, bridge=self.bridge)
        self.focus = FocusManager(self.db, self.tracker)
        self.gamification = Gamification(self.db, self.analytics, self.settings)
        self.alerts = AlertEngine(self.db, self.analytics, self.settings)
        self.sync = SyncClient(self.db, self.settings, self.analytics)
        self.data = DataManager(self.db, self.settings, paths)
        self.reports = ReportGenerator(self.db, self.analytics, self.settings, paths, self.gamification,
                                       person=self.person)
        self.projects = ProjectManager(self.db)
        self.excel = ExcelLogger(self.db, self.analytics, paths, self.user["username"], auth)
        self.hotkey = GlobalHotkey(self.tracker.events)
        if self.bridge:
            self.bridge.advice = self._focus_advice
        self._person: dict | None = None
        self._person_ts = 0.0
        self._plock = threading.Lock()

    @property
    def is_admin(self) -> bool:
        return self.user.get("role") == "admin"

    def _focus_advice(self, domain: str) -> dict:
        if not self.focus.is_active():
            return {"focus": False, "warn": False}
        cat = self.classifier.site_category(domain)
        bad = bool(cat) and self.classifier.kind_of(cat) == "entertainment"
        return {"focus": True, "warn": bad,
                "message": f"{domain} is marked as Entertainment. Your focus session is still running — back to it?"}

    def person(self, refresh: bool = False) -> dict:
        with self._plock:
            if refresh or self._person is None or time.time() - self._person_ts > 60:
                self._person = person_details()
                self._person_ts = time.time()
            d = dict(self._person)
        d["wp_user"] = self.user.get("username")
        d["wp_name"] = self.user.get("display_name")
        d["wp_role"] = self.user.get("role")
        return d

    def start_services(self) -> None:
        try:
            self.data.apply_retention()
            self.data.auto_backup_if_due()
        except Exception:
            log.exception("startup maintenance failed")
        if self.bridge:
            self.bridge.start()
        self.tracker.start()
        self.sync.start()
        if self.settings.get("hotkey_enabled"):
            self.hotkey.start()
        self.db.audit("app_started", "")

    def periodic_maintenance_isolated(self) -> list[str]:
        """Same work as periodic_maintenance, but in its own process with its own database
        connection, so it can never make the window wait. Call from a worker thread."""
        if self.auth is None:  # no real user account (tests): nothing to isolate
            return self.periodic_maintenance()
        from . import jobs
        res = jobs.run_in_process("maintenance", self.user["username"])
        if not res.get("ok"):
            log.warning("maintenance job failed: %s", res.get("error"))
            return []
        return res.get("new", [])

    def write_excel_log_isolated(self):
        """Excel log written by a separate process. Call from a worker thread."""
        from pathlib import Path
        if self.auth is None:
            return self.write_excel_log()
        from . import jobs
        self.tracker.flush()  # quick: make sure the latest session is in the database
        res = jobs.run_in_process("excel", self.user["username"])
        if not res.get("ok"):
            raise RuntimeError(res.get("error", "Excel log failed"))
        return Path(res.get("path", ""))

    def periodic_maintenance(self) -> list[str]:
        """Run every few minutes off the UI thread. Returns newly unlocked achievement codes."""
        self.analytics.rebuild_daily_summary(local_day(time.time()), self.settings.device_id)
        self.data.auto_backup_if_due()
        if self.auth is not None:
            keep = int(self.auth.get_meta("photo_keep_days", 30) or 0)
            self.auth.purge_photos(keep)
        return self.gamification.evaluate()

    def write_excel_log(self):
        self.tracker.flush()
        return self.excel.write_month()

    def shutdown(self) -> None:
        log.info("Shutting down")
        try:
            if self.focus.is_active():
                self.focus.stop()
            self.tracker.stop()
            self.sync.stop()
            self.hotkey.stop()
            try:
                from . import jobs
                jobs.stop_all()
            except Exception:
                pass
            if (self.settings.get("excel_log") or {}).get("enabled"):
                try:
                    self.excel.write_month()
                except Exception:
                    log.exception("excel log on exit failed")
            if self.auth is not None:
                self.auth.log_event(self.user["username"], "logout", "app closed")
            if self.bridge:
                self.bridge.stop()
            self.analytics.rebuild_daily_summary(local_day(time.time()), self.settings.device_id)
            self.db.audit("app_stopped", "")
        except Exception:
            log.exception("error during shutdown")
        finally:
            self.db.close()
