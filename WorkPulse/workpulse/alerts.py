"""Automated alerts: long sessions, idle, daily limits, goal progress and unusual activity."""
from __future__ import annotations

import time
from datetime import date, datetime

from .analytics import Analytics, Period, fmt_duration
from .database import Database


class AlertEngine:
    """Call check() about once a minute. Each alert fires at most once per key per day."""

    def __init__(self, db: Database, analytics: Analytics, settings):
        self.db = db
        self.analytics = analytics
        self.settings = settings
        self._fired: set[str] = set()
        self._day = date.today()

    def _once(self, key: str) -> bool:
        today = date.today()
        if today != self._day:
            self._fired.clear()
            self._day = today
        if key in self._fired:
            return False
        self._fired.add(key)
        return True

    def check(self, snap: dict) -> list[dict]:
        if not self.settings.get("alerts_enabled"):
            return []
        out: list[dict] = []
        today = date.today()
        p = Period.day(today)
        s = self.analytics.summary(p)
        goals = self.settings.get("goals") or {}

        long_min = float(self.settings.get("long_session_minutes"))
        if snap.get("session_id") and snap.get("elapsed", 0) >= long_min * 60:
            if self._once(f"long:{snap['session_id']}"):
                out.append(self._mk("long_session", "⏳ Long session",
                                    f"You've been in {snap['app']} for {fmt_duration(snap['elapsed'], True)} "
                                    "without switching. Stretch break?", snap.get("app")))

        idle_min = float(self.settings.get("idle_alert_minutes"))
        if s["idle"] >= idle_min * 60 and self._once("idle"):
            out.append(self._mk("idle", "😴 Lots of idle time",
                                f"Idle time today has reached {fmt_duration(s['idle'], True)}."))

        ent_max = float(goals.get("max_entertainment_minutes", 0) or 0)
        if ent_max and s["entertainment"] >= ent_max * 60 and self._once("ent_limit"):
            out.append(self._mk("limit", "🎮 Entertainment limit reached",
                                f"You've hit your {int(ent_max)} min entertainment limit for today."))

        screen_max = float(goals.get("max_screen_minutes", 0) or 0)
        if screen_max and s["active"] >= screen_max * 60 and self._once("screen_limit"):
            out.append(self._mk("limit", "📵 Screen-time limit reached",
                                f"Today's screen time passed {fmt_duration(screen_max * 60, True)}."))

        limits = goals.get("app_limits") or {}
        if limits:
            usage = {r["exe"]: r for r in self.analytics.app_usage(p)}
            for exe, minutes in limits.items():
                r = usage.get(exe)
                if r and minutes and r["total"] >= float(minutes) * 60 and self._once(f"app_limit:{exe}"):
                    out.append(self._mk("limit", "⛔ App limit reached",
                                        f"{r['app_name']} reached your {int(minutes)} min daily limit.", r["app_name"]))

        prod_goal = float(goals.get("min_productive_minutes", 0) or 0)
        if prod_goal and s["productive"] >= prod_goal * 60 and self._once("prod_goal"):
            out.append(self._mk("goal", "🏁 Goal smashed!",
                                f"You reached {int(prod_goal)} productive minutes today. Streak secured 🔥"))

        late = int(self.settings.get("late_night_hour"))
        if snap.get("state") == "active" and datetime.now().hour >= late and self._once("late_night"):
            out.append(self._mk("unusual", "🌙 Late-night session",
                                "You're active later than usual. Remember to rest."))

        avg = self.analytics.averages(today)
        if avg.get("active") and s["active"] > avg["active"] * 1.6 and s["active"] > 3 * 3600 \
                and self._once("unusual_high"):
            out.append(self._mk("unusual", "📈 Unusually high screen time",
                                f"Today is already {s['active'] / avg['active']:.1f}× your recent daily average."))
        for a in out:
            self.db.execute("INSERT INTO reminder_logs(ts, day, kind, app_name, elapsed, modes, message) "
                            "VALUES (?,?,?,?,?,?,?)", (time.time(), today.strftime("%Y-%m-%d"), "alert",
                                                       a.get("app"), snap.get("elapsed", 0), "toast",
                                                       f"{a['title']}: {a['message']}"))
        return out

    @staticmethod
    def _mk(kind: str, title: str, message: str, app: str | None = None) -> dict:
        return {"kind": kind, "title": title, "message": message, "app": app}
