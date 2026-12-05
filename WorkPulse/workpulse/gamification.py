"""XP, levels, streaks, achievements and the daily 'vibe' — all computed from stored data."""
from __future__ import annotations

import math
import time
from datetime import date, datetime, timedelta

from .analytics import Analytics, Period, dstr, fmt_duration
from .database import Database

ACHIEVEMENTS = [
    # code, emoji, title, description
    ("first_day", "🌱", "Hello World", "Track your first day with WorkPulse"),
    ("deep_diver", "🤿", "Deep Diver", "One uninterrupted app session of 60+ minutes"),
    ("focus_1", "🎯", "Locked In", "Complete your first focus session"),
    ("focus_5day", "🧠", "Focus Beast", "Complete 5 focus sessions in a single day"),
    ("early_bird", "🐦", "Early Bird", "Be active before 7:00 AM"),
    ("night_owl", "🦉", "Night Owl", "Be active after 11:00 PM"),
    ("productive_4h", "🚀", "Main Character", "4+ hours in productive apps in a day"),
    ("ratio_75", "💎", "Diamond Hands", "75%+ productivity ratio on a 2h+ day"),
    ("streak_3", "🔥", "On Fire", "Hit your productive goal 3 days in a row"),
    ("streak_7", "☄️", "Unstoppable", "Hit your productive goal 7 days in a row"),
    ("touch_grass", "🌿", "Touch Grass", "Acknowledge 3 break reminders in a day"),
    ("low_ent", "🧘", "Zen Mode", "A 4h+ screen day with under 15 min entertainment"),
    ("hundred_h", "💯", "Century Club", "100 total tracked hours"),
    ("explorer", "🧭", "Explorer", "Use 15 different apps in one day"),
    ("vibe_check", "💬", "Vibe Check", "Log your mood 5 times"),
    ("reporter", "📄", "Paper Trail", "Generate your first report"),
]
ACH_MAP = {a[0]: a for a in ACHIEVEMENTS}


def level_for_xp(xp: float) -> tuple[int, float, float]:
    """Returns (level, xp into level, xp needed for next level). Level n needs 100*n^1.5 XP."""
    level, need = 1, 100.0
    remaining = xp
    while remaining >= need:
        remaining -= need
        level += 1
        need = 100 * math.pow(level, 1.5)
    return level, remaining, need


def vibe_for(summary: dict, focus: dict) -> tuple[str, str, str]:
    """(emoji, label, caption) describing the day."""
    active = summary["active"]
    if active < 600:
        return "🌙", "Warming Up", "Barely any screen time yet — fresh start energy."
    ratio = summary["productivity_ratio"]
    hours = max(active / 3600, 0.1)
    switch_rate = summary["switches"] / hours
    ent_share = summary["entertainment"] / active * 100
    if focus.get("completed", 0) >= 3 or (ratio >= 70 and switch_rate < 25):
        return "🔒", "Locked In", "Deep work mode. Distractions? Never heard of them."
    if ratio >= 55:
        return "✨", "Main Character Energy", "Solid productive flow with room to breathe."
    if switch_rate >= 45:
        return "🌀", "Tab Goblin", "Lots of context switching — try batching tasks."
    if ent_share >= 40:
        return "🎮", "Side Quest Mode", "Entertainment took the wheel today. No judgement."
    if summary["idle"] > active:
        return "☁️", "Low Battery", "More idle than active. Rest is valid too."
    return "🌊", "Going With The Flow", "A balanced, steady day."


class Gamification:
    def __init__(self, db: Database, analytics: Analytics, settings):
        self.db = db
        self.analytics = analytics
        self.settings = settings

    def goal_minutes(self) -> float:
        return float((self.settings.get("goals") or {}).get("min_productive_minutes", 240))

    def xp_total(self) -> float:
        prod = self.db.scalar(
            "SELECT SUM(s.duration) FROM activity_segments s JOIN application_categories c ON c.name=s.category "
            "WHERE c.kind='productive'", default=0.0)
        focus_done = self.db.scalar("SELECT COUNT(*) FROM focus_sessions WHERE status='completed'", default=0)
        ach = self.db.scalar("SELECT COUNT(*) FROM achievements", default=0)
        breaks = self.db.scalar("SELECT COUNT(*) FROM reminder_logs WHERE kind='break' AND acknowledged=1", default=0)
        return prod / 60.0 + focus_done * 25 + ach * 50 + breaks * 5

    def level(self) -> dict:
        xp = self.xp_total()
        lvl, into, need = level_for_xp(xp)
        titles = ["Newbie", "Rookie", "Grinder", "Focused", "Pro", "Elite", "Legend", "Mythic"]
        return {"xp": xp, "level": lvl, "into": into, "need": need,
                "title": titles[min(len(titles) - 1, (lvl - 1) // 3)]}

    def streak(self, today: date | None = None) -> dict:
        today = today or date.today()
        goal = self.goal_minutes() * 60
        start = today - timedelta(days=120)
        series = {s["day"]: s for s in self.analytics.daily_series(Period(start, today, ""))}
        cur = 0
        d = today
        # today counts if already reached; otherwise streak continues from yesterday
        if series[dstr(d)]["productive"] < goal:
            d -= timedelta(days=1)
        while dstr(d) in series and series[dstr(d)]["productive"] >= goal:
            cur += 1
            d -= timedelta(days=1)
        best = run = 0
        for k in sorted(series):
            run = run + 1 if series[k]["productive"] >= goal else 0
            best = max(best, run)
        return {"current": cur, "best": best, "goal_minutes": goal / 60,
                "today_done": series[dstr(today)]["productive"] >= goal}

    def unlocked(self) -> dict[str, float]:
        return {r["code"]: r["unlocked_ts"] for r in self.db.query("SELECT code, unlocked_ts FROM achievements")}

    def evaluate(self, d: date | None = None) -> list[str]:
        """Check achievement conditions against stored data; returns newly unlocked codes."""
        d = d or date.today()
        have = self.unlocked()
        p = Period.day(d)
        s = self.analytics.summary(p)
        f = self.analytics.focus_stats(p)
        checks = {
            "first_day": s["active"] > 300,
            "deep_diver": bool(s["longest"] and s["longest"]["duration"] >= 3600),
            "focus_1": self.db.scalar("SELECT COUNT(*) FROM focus_sessions WHERE status='completed'", default=0) >= 1,
            "focus_5day": f["completed"] >= 5,
            "early_bird": bool(s["first_ts"] and datetime.fromtimestamp(s["first_ts"]).hour < 7),
            "night_owl": bool(s["last_ts"] and datetime.fromtimestamp(s["last_ts"]).hour >= 23),
            "productive_4h": s["productive"] >= 4 * 3600,
            "ratio_75": s["active"] >= 7200 and s["productivity_ratio"] >= 75,
            "touch_grass": self.db.scalar("SELECT COUNT(*) FROM reminder_logs WHERE kind='break' AND acknowledged=1 "
                                          "AND day=?", (dstr(d),), 0) >= 3,
            "low_ent": s["active"] >= 4 * 3600 and s["entertainment"] < 900,
            "hundred_h": self.analytics.lifetime()["seconds"] >= 100 * 3600,
            "explorer": s["apps"] >= 15,
            "vibe_check": self.db.scalar("SELECT COUNT(*) FROM mood_logs", default=0) >= 5,
            "reporter": self.db.scalar("SELECT COUNT(*) FROM audit_logs WHERE event='report_generated'", default=0) >= 1,
        }
        st = self.streak(d)
        checks["streak_3"] = st["current"] >= 3
        checks["streak_7"] = st["current"] >= 7
        new = []
        for code, ok in checks.items():
            if ok and code not in have:
                self.db.execute("INSERT OR IGNORE INTO achievements(code, unlocked_ts, detail) VALUES (?,?,?)",
                                (code, time.time(), dstr(d)))
                new.append(code)
        return new

    def log_mood(self, mood: str, note: str = "") -> None:
        now = time.time()
        self.db.execute("INSERT INTO mood_logs(ts, day, mood, note) VALUES (?,?,?,?)",
                        (now, datetime.fromtimestamp(now).strftime("%Y-%m-%d"), mood, note[:200]))

    def moods(self, p: Period) -> list[dict]:
        return self.db.query("SELECT mood, COUNT(*) AS n FROM mood_logs WHERE day BETWEEN ? AND ? "
                             "GROUP BY mood ORDER BY n DESC", p.args)

    def wrapped(self, p: Period) -> dict:
        """Data for the 'Pulse Wrapped' recap card set."""
        s = self.analytics.summary(p)
        f = self.analytics.focus_stats(p)
        apps = self.analytics.app_usage(p, limit=5)
        sites = self.analytics.site_usage(p, limit=3)
        peak = self.analytics.peak_hour(p)
        emoji, label, caption = vibe_for(s, f)
        moods = self.moods(p)
        switches_caption = ("certified multitasker 🌀" if s["switches"] > 150 else
                            "pretty focused 🎯" if s["switches"] < 40 else "balanced juggling 🤹")
        return {
            "summary": s, "focus": f, "apps": apps, "sites": sites, "peak_hour": peak,
            "vibe": (emoji, label, caption), "top_mood": moods[0]["mood"] if moods else None,
            "switches_caption": switches_caption,
            "screen_time_text": fmt_duration(s["active"], True),
        }
