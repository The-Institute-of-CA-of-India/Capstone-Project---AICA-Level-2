"""Focus (Pomodoro-style) session tracker."""
from __future__ import annotations

import threading
import time
from collections import Counter
from typing import Optional

from .database import Database
from .logger import get_logger
from .tracker import ActivityTracker, local_day

log = get_logger("focus")


class FocusManager:
    """A focus session counts as interrupted each time an entertainment app/site
    gains the foreground. It completes when the planned time has elapsed."""

    def __init__(self, db: Database, tracker: ActivityTracker):
        self.db = db
        self.tracker = tracker
        self._lock = threading.RLock()
        self.current: Optional[dict] = None
        self._apps: Counter = Counter()
        tracker.listeners.append(self._on_event)
        tracker.focus_active = self.is_active

    def is_active(self) -> bool:
        return self.current is not None

    def start(self, minutes: float, label: str = "") -> dict:
        with self._lock:
            if self.current:
                return self.current
            now = time.time()
            cur = self.db.execute(
                "INSERT INTO focus_sessions(label, start_ts, planned, actual, status, interruptions, day) "
                "VALUES (?,?,?,0,'running',0,?)", (label or "Focus session", now, minutes * 60, local_day(now)))
            self.current = {"id": int(cur.lastrowid), "label": label or "Focus session", "start": now,
                            "planned": minutes * 60, "interruptions": 0}
            self._apps.clear()
            self.db.audit("focus_started", f"{minutes} min")
            return self.current

    def _on_event(self, name: str, data: dict) -> None:
        if self.current is None:
            return
        if name in ("session_started", "segment_kind_changed"):
            with self._lock:
                if self.current and data.get("kind") == "entertainment":
                    self.current["interruptions"] += 1
                if name == "session_started":
                    self._apps[data.get("app")] += 1

    def status(self) -> Optional[dict]:
        """Returns progress; finalises the session when the planned time is reached."""
        with self._lock:
            if not self.current:
                return None
            elapsed = time.time() - self.current["start"]
            if elapsed >= self.current["planned"]:
                return self._finish("completed", self.current["planned"])
            return {**self.current, "elapsed": elapsed, "remaining": self.current["planned"] - elapsed,
                    "status": "running"}

    def stop(self) -> Optional[dict]:
        with self._lock:
            if not self.current:
                return None
            elapsed = time.time() - self.current["start"]
            return self._finish("completed" if elapsed >= self.current["planned"] else "abandoned", elapsed)

    def _finish(self, status: str, actual: float) -> dict:
        cur = self.current
        assert cur is not None
        primary = self._apps.most_common(1)[0][0] if self._apps else self.tracker.snapshot().get("app")
        self.db.execute("UPDATE focus_sessions SET end_ts=?, actual=?, status=?, interruptions=?, primary_app=? "
                        "WHERE id=?", (cur["start"] + actual, actual, status, cur["interruptions"], primary, cur["id"]))
        result = {**cur, "elapsed": actual, "remaining": 0, "status": status, "primary_app": primary}
        self.current = None
        self.db.audit("focus_finished", f"{status} after {actual / 60:.1f} min")
        log.info("Focus session %s (%s)", status, cur["label"])
        return result
