"""Typed settings store backed by the user_settings table."""
from __future__ import annotations

import copy
import secrets
import threading
import uuid
from typing import Any, Callable

from .database import Database

DEFAULTS: dict[str, Any] = {
    # monitoring
    "monitoring_enabled": True,
    "poll_interval": 1.0,
    "idle_threshold": 120,          # seconds without input -> idle
    "min_session_seconds": 1.0,
    "schedule": {"enabled": False, "start": "09:00", "end": "18:00", "days": [0, 1, 2, 3, 4]},
    "autostart": False,
    "minimize_to_tray": True,
    "start_minimized": False,
    "idle_prompt_minutes": 5,       # ask "where were you?" after idle this long (0 = off)
    "meeting_aware": True,          # mic in use (Teams/Zoom call) -> not idle
    "hotkey_enabled": True,         # Ctrl+Alt+P pauses / resumes
    "excel_log": {"enabled": True, "interval_minutes": 15},
    # reminders
    "reminder_enabled": True,
    "reminder_interval": 5,         # minutes
    "reminder_modes": {"eye": True, "toast": True, "mini": False},
    "reminder_apps": [],            # empty -> every application
    "reminder_suppress_in_focus": True,
    "reminder_auto_hide": 90,       # seconds before an unanswered popup closes
    "break_enabled": True,
    "break_interval": 50,           # minutes of continuous screen time
    # alerts
    "alerts_enabled": True,
    "long_session_minutes": 90,
    "idle_alert_minutes": 90,
    "late_night_hour": 23,
    # privacy
    "collect_titles": True,
    "detect_sites": True,
    "excluded_apps": [],
    "excluded_sites": [],
    # storage
    "retention_days": 365,
    "auto_backup": True,
    "backup_keep": 10,
    # UI
    "theme": "neon",
    "notifications": True,
    "floating_widget": False,
    "sound": False,
    # focus
    "focus_minutes": 25,
    # goals
    "goals": {
        "min_productive_minutes": 240,
        "max_entertainment_minutes": 60,
        "min_focus_minutes": 50,
        "max_screen_minutes": 600,
        "app_limits": {},           # exe -> minutes
    },
    "score_weights": {"productive": 50, "focus": 30, "idle": 20},
    # server sync
    "server": {"enabled": False, "url": "", "device_name": "", "device_token": "",
               "verify_ssl": True, "interval_minutes": 30, "share_app_names": True},
    # browser extension bridge
    "bridge": {"enabled": True, "port": 47811, "token": ""},
    # profile
    "profile": {"nickname": "", "role": "", "status": "Locked in", "status_emoji": "🎧",
                "show_in_reports": True, "show_system_details": True},
    # consent
    "consent": {"accepted": False, "ts": 0, "version": 1},
}


class Settings:
    def __init__(self, db: Database):
        self.db = db
        self._lock = threading.RLock()
        self._cache: dict[str, Any] = {}
        self._listeners: list[Callable[[str, Any], None]] = []
        self.reload()
        self._ensure_identity()

    def reload(self) -> None:
        with self._lock:
            stored = self.db.all_settings()
            merged = copy.deepcopy(DEFAULTS)
            for k, v in stored.items():
                if isinstance(merged.get(k), dict) and isinstance(v, dict):
                    merged[k].update(v)
                else:
                    merged[k] = v
            self._cache = merged

    def _ensure_identity(self) -> None:
        if not self._cache.get("device_id"):
            self.set("device_id", str(uuid.uuid4()))
        bridge = self.get("bridge")
        if not bridge.get("token"):
            bridge["token"] = secrets.token_urlsafe(18)
            self.set("bridge", bridge)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            if key in self._cache:
                return copy.deepcopy(self._cache[key])
            return copy.deepcopy(DEFAULTS.get(key, default))

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._cache[key] = copy.deepcopy(value)
            self.db.set_setting(key, value)
        for cb in list(self._listeners):
            try:
                cb(key, value)
            except Exception:  # listener errors must not break saving
                pass

    def update(self, key: str, **changes) -> None:
        current = self.get(key) or {}
        current.update(changes)
        self.set(key, current)

    def on_change(self, callback: Callable[[str, Any], None]) -> None:
        self._listeners.append(callback)

    @property
    def device_id(self) -> str:
        return self.get("device_id")
