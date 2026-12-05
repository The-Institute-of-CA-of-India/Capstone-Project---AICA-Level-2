"""Live foreground-activity tracking engine.

Runs on a background thread, polls the foreground window once per interval and
writes sessions (one per foreground stint of an application) and segments
(title / website changes inside a session) to SQLite. Idle, locked and paused
time is stored separately in idle_periods so it is never counted as app usage.
"""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, time as dtime
from typing import Callable, Optional

from .classifier import BROWSERS, Classifier, normalize_domain, resolve_window
from .database import Database
from .logger import get_logger
from .settings import Settings
from .win_api import BaseProvider, get_provider

log = get_logger("tracker")

LOCK_EXES = {"lockapp.exe", "logonui.exe"}
SHELL_NOISE = {"searchhost.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe",
               "searchapp.exe", "textinputhost.exe"}
HEARTBEAT_SECONDS = 5.0


def local_day(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def midnight_of(ts: float) -> float:
    d = datetime.fromtimestamp(ts).date()
    return datetime.combine(d, dtime.min).timestamp()


@dataclass
class OpenSession:
    id: int
    app_id: int
    app_name: str
    exe: str
    exe_path: str
    pid: int
    category: str
    start: float
    continuous_start: float
    day: str
    last_hb: float
    seg_id: int = 0
    seg_title: Optional[str] = None
    seg_site: Optional[str] = None
    seg_start: float = 0.0
    seg_category: str = "Neutral"
    next_reminder: float = 0.0


@dataclass
class OpenIdle:
    id: int
    kind: str
    start: float
    day: str


@dataclass
class TrackerConfig:
    monitoring: bool = True
    poll: float = 1.0
    idle_threshold: float = 120
    min_session: float = 1.0
    schedule: dict = field(default_factory=dict)
    collect_titles: bool = True
    detect_sites: bool = True
    excluded_apps: set = field(default_factory=set)
    excluded_sites: list = field(default_factory=list)
    reminder_enabled: bool = True
    reminder_interval: float = 5
    reminder_apps: set = field(default_factory=set)
    suppress_in_focus: bool = True
    break_enabled: bool = True
    break_interval: float = 50
    device_id: str = ""
    idle_prompt: float = 300
    meeting_aware: bool = True


class ActivityTracker:
    def __init__(self, db: Database, settings: Settings, classifier: Classifier,
                 provider: BaseProvider | None = None, bridge=None,
                 clock: Callable[[], float] = time.time):
        self.db = db
        self.settings = settings
        self.classifier = classifier
        self.provider = provider or get_provider()
        self.bridge = bridge
        self.clock = clock
        self.events: "queue.Queue[dict]" = queue.Queue()
        self.listeners: list[Callable[[str, dict], None]] = []
        self.focus_active: Callable[[], bool] = lambda: False

        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._paused = False
        self._session: OpenSession | None = None
        self._idle: OpenIdle | None = None
        self._floor = 0.0              # latest timestamp already written; prevents overlaps
        self._last_tick: float | None = None
        self._streak_start: float | None = None
        self._next_break = 0.0
        self._state = "stopped"
        self._idle_seconds = 0.0
        self._cfg: TrackerConfig | None = None
        self._cfg_ts = 0.0
        self._app_cache: dict[str, tuple] = {}
        self._app_cache_version = -1
        self._mic_app: Optional[str] = None
        self._mic_ts = 0.0
        self._was_locked = False
        self.settings.on_change(lambda *_: self.invalidate_config())

    # lifecycle
    @staticmethod
    def recover(db: Database) -> int:
        """Close records left open by an unexpected shutdown (uses the last heartbeat)."""
        with db.transaction() as c:
            n = c.execute("UPDATE activity_sessions SET is_open=0, end_reason='recovered', "
                          "duration=MAX(0, end_ts-start_ts) WHERE is_open=1").rowcount
            c.execute("UPDATE activity_segments SET is_open=0, duration=MAX(0, end_ts-start_ts) WHERE is_open=1")
            c.execute("UPDATE idle_periods SET is_open=0, duration=MAX(0, end_ts-start_ts) WHERE is_open=1")
            c.execute("UPDATE focus_sessions SET status='interrupted', end_ts=COALESCE(end_ts, start_ts+actual) "
                      "WHERE status='running'")
        if n:
            log.info("Recovered %d session(s) after unexpected shutdown", n)
            db.audit("session_recovery", f"{n} sessions closed at last heartbeat")
        return n

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._state = "starting"
        self._thread = threading.Thread(target=self._run, name="WorkPulseTracker", daemon=True)
        self._thread.start()
        log.info("Tracker started (provider available=%s)", self.provider.available)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        with self._lock:
            now = self.clock()
            self._close_session(now, "shutdown")
            self._close_idle(now)
            self._state = "stopped"
        log.info("Tracker stopped")

    def pause(self) -> None:
        with self._lock:
            self._paused = True
        self.db.audit("monitoring_paused", "")

    def resume(self) -> None:
        with self._lock:
            self._paused = False
        self.db.audit("monitoring_resumed", "")

    @property
    def paused(self) -> bool:
        return self._paused

    def invalidate_config(self) -> None:
        self._cfg_ts = 0.0

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                log.exception("tracker tick failed")
            cfg = self._cfg
            self._stop.wait(cfg.poll if cfg else 1.0)

    # configuration
    def _config(self, now: float) -> TrackerConfig:
        if self._cfg is None or now - self._cfg_ts > 3 or self._cfg_ts == 0:
            s = self.settings
            self._cfg = TrackerConfig(
                monitoring=bool(s.get("monitoring_enabled")),
                poll=max(0.5, float(s.get("poll_interval"))),
                idle_threshold=max(15.0, float(s.get("idle_threshold"))),
                min_session=float(s.get("min_session_seconds")),
                schedule=s.get("schedule"),
                collect_titles=bool(s.get("collect_titles")),
                detect_sites=bool(s.get("detect_sites")),
                excluded_apps={e.lower() for e in s.get("excluded_apps")},
                excluded_sites=[normalize_domain(d) for d in s.get("excluded_sites") if d],
                reminder_enabled=bool(s.get("reminder_enabled")),
                reminder_interval=max(1.0, float(s.get("reminder_interval"))),
                reminder_apps={e.lower() for e in s.get("reminder_apps")},
                suppress_in_focus=bool(s.get("reminder_suppress_in_focus")),
                break_enabled=bool(s.get("break_enabled")),
                break_interval=max(5.0, float(s.get("break_interval"))),
                device_id=s.device_id,
                idle_prompt=float(s.get("idle_prompt_minutes") or 0) * 60,
                meeting_aware=bool(s.get("meeting_aware")),
            )
            self._cfg_ts = now
        return self._cfg

    @staticmethod
    def _in_schedule(now: float, schedule: dict) -> bool:
        if not schedule or not schedule.get("enabled"):
            return True
        dt = datetime.fromtimestamp(now)
        if dt.weekday() not in schedule.get("days", []):
            return False
        hm = dt.strftime("%H:%M")
        start, end = schedule.get("start", "00:00"), schedule.get("end", "23:59")
        if start <= end:
            return start <= hm < end
        return hm >= start or hm < end  # overnight schedule

    # main loop body
    def tick(self, now: float | None = None) -> None:
        now = self.clock() if now is None else now
        with self._lock:
            cfg = self._config(now)
            gap_limit = max(30.0, cfg.poll * 6)
            if self._last_tick is not None and now - self._last_tick > gap_limit:
                # computer slept / process was suspended: stop counting at the last tick
                end = self._last_tick + cfg.poll
                self._close_session(end, "sleep")
                self._close_idle(end)
                self._streak_start = None
            self._last_tick = now
            self._split_midnight(now)

            if self._paused or not cfg.monitoring or not self._in_schedule(now, cfg.schedule):
                self._close_session(now, "paused")
                self._open_idle(now, "paused")
                self._set_state("paused")
                self._streak_start = None
                return

            fg = None
            locked = self.provider.is_locked()
            if not locked:
                fg = self.provider.foreground()
                locked = fg is not None and fg.exe in LOCK_EXES
            if locked:
                self._close_session(now, "locked")
                self._open_idle(now, "locked")
                self._set_state("locked")
                self._streak_start = None
                self._was_locked = True
                return
            if self._was_locked:
                self._was_locked = False
                self.events.put({"type": "unlocked", "ts": now})

            idle = self.provider.idle_seconds()
            self._idle_seconds = idle
            if idle >= cfg.idle_threshold and cfg.meeting_aware and self._in_call(now):
                idle = 0.0      # on a call: listening/talking without typing is still work
            if idle >= cfg.idle_threshold:
                idle_start = now - idle
                self._close_session(idle_start, "idle")
                self._open_idle(idle_start, "idle")
                self._set_state("idle")
                self._streak_start = None
                return

            self._close_idle(now)
            if self._streak_start is None:
                self._streak_start = now
                self._next_break = cfg.break_interval * 60

            if fg is None or fg.exe in SHELL_NOISE:
                # desktop / start menu / nothing focused: no application receives time
                self._close_session(now, "no_window")
                self._set_state("active")
                self._check_break(now, cfg)
                return

            app_id, app_name, app_category, excluded = self._app_info(fg.exe, fg.exe_path, now)
            if excluded or fg.exe in cfg.excluded_apps:
                self._close_session(now, "excluded")
                self._set_state("excluded")
                return

            bridge_domain = None
            if self.bridge is not None and fg.exe in BROWSERS:
                bridge_domain = self.bridge.current_domain(max_age=12)
            res = resolve_window(fg.exe, fg.title, cfg.collect_titles, cfg.detect_sites, bridge_domain)
            if res.site and any(res.site == d or res.site.endswith("." + d) for d in cfg.excluded_sites):
                self._close_session(now, "excluded")
                self._set_state("excluded")
                return
            seg_category = app_category
            if res.site:
                seg_category = self.classifier.site_category(res.site) or app_category

            cur = self._session
            if cur is None or cur.exe != fg.exe:
                self._close_session(now, "switch")
                self._open_session(now, app_id, app_name, fg.exe, fg.exe_path, fg.pid,
                                   app_category, res.title, res.site, seg_category, cfg)
            elif (res.title, res.site) != (cur.seg_title, cur.seg_site):
                self._roll_segment(now, res.title, res.site, seg_category)
            elif now - cur.last_hb >= HEARTBEAT_SECONDS:
                self._heartbeat(now)
            self._set_state("active")
            self._check_reminder(now, cfg)
            self._check_break(now, cfg)

    # app lookup cache
    def _app_info(self, exe: str, exe_path: str, now: float) -> tuple:
        if self._app_cache_version != self.classifier.version:
            self._app_cache.clear()
            self._app_cache_version = self.classifier.version
        info = self._app_cache.get(exe)
        if info is None:
            try:
                hint = self.provider.display_name(exe, exe_path)
            except Exception:
                log.exception("display name lookup failed for %s", exe)
                hint = exe
            info = self.classifier.ensure_app(exe, hint, exe_path, now)
            self._app_cache[exe] = info
        return info

    def _set_state(self, state: str) -> None:
        self._state = state

    # session writes
    def _open_session(self, now, app_id, app_name, exe, exe_path, pid, category,
                      title, site, seg_category, cfg: TrackerConfig, continuous_start=None) -> None:
        start = max(now, self._floor)
        day = local_day(start)
        with self.db.transaction() as c:
            cur = c.execute(
                "INSERT INTO activity_sessions(device_id, app_id, app_name, exe, pid, window_title, start_ts, "
                "end_ts, duration, category, day, is_open) VALUES (?,?,?,?,?,?,?,?,0,?,?,1)",
                (cfg.device_id, app_id, app_name, exe, pid, title, start, start, category, day))
            sid = int(cur.lastrowid)
            seg = c.execute(
                "INSERT INTO activity_segments(session_id, exe, app_name, window_title, site, new_visit, "
                "start_ts, end_ts, duration, category, day, is_open) VALUES (?,?,?,?,?,?,?,?,0,?,?,1)",
                (sid, exe, app_name, title, site, 1 if site else 0, start, start, seg_category, day))
        interval = cfg.reminder_interval * 60
        cont = continuous_start if continuous_start is not None else start
        elapsed = start - cont
        self._session = OpenSession(
            id=sid, app_id=app_id, app_name=app_name, exe=exe, exe_path=exe_path, pid=pid,
            category=category, start=start, continuous_start=cont, day=day, last_hb=start,
            seg_id=int(seg.lastrowid), seg_title=title, seg_site=site, seg_start=start,
            seg_category=seg_category, next_reminder=(int(elapsed // interval) + 1) * interval)
        self._notify("session_started", {"exe": exe, "app": app_name, "category": category,
                                         "kind": self.classifier.kind_of(seg_category), "ts": start})

    def _roll_segment(self, now: float, title, site, seg_category) -> None:
        cur = self._session
        assert cur is not None
        end = max(now, cur.seg_start)
        new_visit = 1 if site and site != cur.seg_site else 0
        with self.db.transaction() as c:
            c.execute("UPDATE activity_segments SET end_ts=?, duration=?, is_open=0 WHERE id=?",
                      (end, end - cur.seg_start, cur.seg_id))
            c.execute("UPDATE activity_sessions SET end_ts=?, duration=? WHERE id=?",
                      (end, end - cur.start, cur.id))
            seg = c.execute(
                "INSERT INTO activity_segments(session_id, exe, app_name, window_title, site, new_visit, "
                "start_ts, end_ts, duration, category, day, is_open) VALUES (?,?,?,?,?,?,?,?,0,?,?,1)",
                (cur.id, cur.exe, cur.app_name, title, site, new_visit, end, end, seg_category, cur.day))
        prev_kind = self.classifier.kind_of(cur.seg_category)
        cur.seg_id, cur.seg_title, cur.seg_site = int(seg.lastrowid), title, site
        cur.seg_start, cur.seg_category, cur.last_hb = end, seg_category, end
        kind = self.classifier.kind_of(seg_category)
        if kind != prev_kind:
            self._notify("segment_kind_changed", {"exe": cur.exe, "app": cur.app_name, "site": site,
                                                  "kind": kind, "ts": end})

    def _heartbeat(self, now: float) -> None:
        cur = self._session
        if cur is None:
            return
        with self.db.transaction() as c:
            c.execute("UPDATE activity_sessions SET end_ts=?, duration=? WHERE id=?",
                      (now, max(0.0, now - cur.start), cur.id))
            c.execute("UPDATE activity_segments SET end_ts=?, duration=? WHERE id=?",
                      (now, max(0.0, now - cur.seg_start), cur.seg_id))
        cur.last_hb = now

    def _close_session(self, end: float, reason: str) -> None:
        cur = self._session
        if cur is None:
            return
        end = max(end, cur.start, cur.seg_start)
        duration = end - cur.start
        cfg = self._cfg or TrackerConfig()
        with self.db.transaction() as c:
            if duration < cfg.min_session:
                c.execute("DELETE FROM activity_segments WHERE session_id=?", (cur.id,))
                c.execute("DELETE FROM activity_sessions WHERE id=?", (cur.id,))
            else:
                c.execute("UPDATE activity_segments SET end_ts=?, duration=?, is_open=0 WHERE id=?",
                          (end, end - cur.seg_start, cur.seg_id))
                c.execute("DELETE FROM activity_segments WHERE session_id=? AND duration<=0 AND is_open=0 "
                          "AND id<>(SELECT MIN(id) FROM activity_segments WHERE session_id=?)", (cur.id, cur.id))
                c.execute("UPDATE activity_sessions SET end_ts=?, duration=?, is_open=0, end_reason=? WHERE id=?",
                          (end, duration, reason, cur.id))
        self._floor = max(self._floor, end)
        self._session = None
        self._notify("session_closed", {"exe": cur.exe, "app": cur.app_name, "duration": duration,
                                        "reason": reason, "ts": end})

    # idle writes
    def _open_idle(self, start: float, kind: str) -> None:
        start = max(start, self._floor)
        if self._idle is not None:
            if self._idle.kind == kind:
                self._idle_heartbeat()
                return
            self._close_idle(start)
            start = max(start, self._floor)
        day = local_day(start)
        cur = self.db.execute("INSERT INTO idle_periods(kind, start_ts, end_ts, duration, day, is_open) "
                              "VALUES (?,?,?,0,?,1)", (kind, start, start, day))
        self._idle = OpenIdle(int(cur.lastrowid), kind, start, day)
        self._idle_hb = start

    def _idle_heartbeat(self) -> None:
        now = self.clock() if self._last_tick is None else self._last_tick
        if self._idle and now - getattr(self, "_idle_hb", 0) >= HEARTBEAT_SECONDS:
            end = max(now, self._idle.start)
            self.db.execute("UPDATE idle_periods SET end_ts=?, duration=? WHERE id=?",
                            (end, end - self._idle.start, self._idle.id))
            self._idle_hb = now

    def _close_idle(self, end: float) -> None:
        idle = self._idle
        if idle is None:
            return
        end = max(end, idle.start)
        dur = end - idle.start
        if dur < 1:
            self.db.execute("DELETE FROM idle_periods WHERE id=?", (idle.id,))
        else:
            self.db.execute("UPDATE idle_periods SET end_ts=?, duration=?, is_open=0 WHERE id=?",
                            (end, dur, idle.id))
            cfg = self._cfg or TrackerConfig()
            if idle.kind == "idle" and cfg.idle_prompt and dur >= cfg.idle_prompt and \
                    datetime.fromtimestamp(end).date() == datetime.fromtimestamp(idle.start).date():
                self.events.put({"type": "idle_return", "idle_id": idle.id, "duration": dur, "ts": end})
        self._floor = max(self._floor, end)
        self._idle = None

    def _split_midnight(self, now: float) -> None:
        boundary = midnight_of(now)
        cur = self._session
        if cur is not None and cur.start < boundary:
            cfg = self._cfg or TrackerConfig()
            info = (cur.app_id, cur.app_name, cur.exe, cur.exe_path, cur.pid, cur.category,
                    cur.seg_title, cur.seg_site, cur.seg_category, cur.continuous_start)
            self._close_session(boundary, "midnight")
            self._open_session(boundary, *info[:9], cfg, continuous_start=info[9])
        if self._idle is not None and self._idle.start < boundary:
            kind = self._idle.kind
            self._close_idle(boundary)
            self._open_idle(boundary, kind)

    def _in_call(self, now: float) -> bool:
        if now - self._mic_ts >= 5:
            try:
                self._mic_app = self.provider.mic_in_use()
            except Exception:
                self._mic_app = None
            self._mic_ts = now
        return bool(self._mic_app)

    # reminders
    def _check_reminder(self, now: float, cfg: TrackerConfig) -> None:
        cur = self._session
        if cur is None or not cfg.reminder_enabled:
            return
        if cfg.reminder_apps and cur.exe not in cfg.reminder_apps:
            return
        if cfg.suppress_in_focus and self.focus_active():
            return
        interval = cfg.reminder_interval * 60
        elapsed = now - cur.continuous_start
        if elapsed >= cur.next_reminder:
            cur.next_reminder = (int(elapsed // interval) + 1) * interval
            self.events.put({"type": "app_reminder", "app": cur.app_name, "exe": cur.exe,
                             "elapsed": elapsed, "ts": now})

    def _check_break(self, now: float, cfg: TrackerConfig) -> None:
        if not cfg.break_enabled or self._streak_start is None:
            return
        streak = now - self._streak_start
        if streak >= self._next_break:
            self._next_break += cfg.break_interval * 60
            if not self.focus_active():
                self.events.put({"type": "break", "elapsed": streak, "ts": now})

    def _notify(self, name: str, data: dict) -> None:
        for cb in list(self.listeners):
            try:
                cb(name, data)
            except Exception:
                log.exception("listener failed for %s", name)

    # read API for the UI
    def snapshot(self) -> dict:
        with self._lock:
            now = self.clock()
            cur = self._session
            snap = {
                "state": "paused" if self._paused and self._state != "stopped" else self._state,
                "provider": self.provider.available,
                "idle_seconds": self._idle_seconds,
                "streak": (now - self._streak_start) if self._streak_start else 0.0,
                "app": None, "exe": None, "title": None, "site": None, "category": None,
                "kind": None, "elapsed": 0.0, "continuous": 0.0, "session_id": None, "pid": None,
                "idle_kind": self._idle.kind if self._idle else None,
                "in_call": self._mic_app,
                "idle_for": (now - self._idle.start) if self._idle else 0.0,
            }
            if cur is not None:
                snap.update(app=cur.app_name, exe=cur.exe, title=cur.seg_title, site=cur.seg_site,
                            category=cur.seg_category, kind=self.classifier.kind_of(cur.seg_category),
                            elapsed=now - cur.start, continuous=now - cur.continuous_start,
                            session_id=cur.id, pid=cur.pid)
            return snap

    def flush(self) -> None:
        """Write the current heartbeat immediately (used before reports / sync)."""
        with self._lock:
            if self._session is not None:
                self._heartbeat(self.clock())
