"""Analytics computed from stored activity data (no estimated or simulated values)."""
from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

from .classifier import document_name
from .database import Database

KINDS = ("productive", "neutral", "entertainment")


def dstr(d: date) -> str:
    return d.strftime("%Y-%m-%d")


def parse_day(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def fmt_duration(seconds: float, short: bool = False) -> str:
    seconds = int(round(max(0, seconds or 0)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if short:
        if h:
            return f"{h}h {m:02d}m"
        if m:
            return f"{m}m"
        return f"{s}s"
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


@dataclass
class Period:
    start: date
    end: date
    label: str

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def args(self) -> tuple[str, str]:
        return dstr(self.start), dstr(self.end)

    @staticmethod
    def day(d: date) -> "Period":
        return Period(d, d, d.strftime("%A, %d %B %Y"))

    @staticmethod
    def week_of(d: date) -> "Period":
        start = d - timedelta(days=d.weekday())
        end = start + timedelta(days=6)
        return Period(start, end, f"Week {start.strftime('%d %b')} – {end.strftime('%d %b %Y')}")

    @staticmethod
    def month_of(d: date) -> "Period":
        start = d.replace(day=1)
        nxt = (start + timedelta(days=32)).replace(day=1)
        return Period(start, nxt - timedelta(days=1), start.strftime("%B %Y"))

    @staticmethod
    def last_n(n: int, end: Optional[date] = None) -> "Period":
        end = end or date.today()
        return Period(end - timedelta(days=n - 1), end, f"Last {n} days")

    def previous(self) -> "Period":
        if self.days == 1:
            d = self.start - timedelta(days=1)
            return Period.day(d)
        if self.start.day == 1 and (self.end + timedelta(days=1)).day == 1:
            return Period.month_of(self.start - timedelta(days=1))
        span = timedelta(days=self.days)
        return Period(self.start - span, self.end - span, "Previous period")


class Analytics:
    def __init__(self, db: Database, settings=None):
        self.db = db
        self.settings = settings

    # core summaries
    def summary(self, p: Period) -> dict:
        a, b = p.args
        kinds = {k: 0.0 for k in KINDS}
        for r in self.db.query(
                "SELECT COALESCE(c.kind,'neutral') AS kind, SUM(s.duration) AS secs FROM activity_segments s "
                "LEFT JOIN application_categories c ON c.name=s.category WHERE s.day BETWEEN ? AND ? GROUP BY 1",
                (a, b)):
            kinds[r["kind"]] = kinds.get(r["kind"], 0.0) + (r["secs"] or 0.0)
        sess = self.db.query_one(
            "SELECT COUNT(*) AS n, COALESCE(SUM(duration),0) AS total, COALESCE(AVG(duration),0) AS avg, "
            "COUNT(DISTINCT exe) AS apps, COUNT(DISTINCT exe||':'||COALESCE(pid,0)) AS launches, "
            "SUM(CASE WHEN end_reason='switch' THEN 1 ELSE 0 END) AS switches, "
            "MIN(start_ts) AS first_ts, MAX(end_ts) AS last_ts "
            "FROM activity_sessions WHERE day BETWEEN ? AND ?", (a, b)) or {}
        idle_rows = {r["kind"]: r["secs"] or 0.0 for r in self.db.query(
            "SELECT kind, SUM(duration) AS secs FROM idle_periods WHERE day BETWEEN ? AND ? GROUP BY kind", (a, b))}
        longest = self.db.query_one(
            "SELECT app_name, duration, start_ts FROM activity_sessions WHERE day BETWEEN ? AND ? "
            "ORDER BY duration DESC LIMIT 1", (a, b))
        top = self.db.query_one(
            "SELECT app_name, exe, SUM(duration) AS secs, COUNT(*) AS n FROM activity_sessions "
            "WHERE day BETWEEN ? AND ? GROUP BY exe ORDER BY secs DESC LIMIT 1", (a, b))
        most_opened = self.db.query_one(
            "SELECT app_name, COUNT(*) AS n FROM activity_sessions WHERE day BETWEEN ? AND ? "
            "GROUP BY exe ORDER BY n DESC LIMIT 1", (a, b))
        active = float(sess.get("total") or 0.0)
        productive = kinds["productive"]
        return {
            "period": p,
            "active": active,
            "productive": productive,
            "neutral": kinds["neutral"],
            "entertainment": kinds["entertainment"],
            "idle": idle_rows.get("idle", 0.0),
            "locked": idle_rows.get("locked", 0.0),
            "paused": idle_rows.get("paused", 0.0),
            "sessions": int(sess.get("n") or 0),
            "switches": int(sess.get("switches") or 0),
            "launches": int(sess.get("launches") or 0),
            "apps": int(sess.get("apps") or 0),
            "avg_session": float(sess.get("avg") or 0.0),
            "longest": longest,
            "top_app": top,
            "most_opened": most_opened,
            "first_ts": sess.get("first_ts"),
            "last_ts": sess.get("last_ts"),
            "productivity_ratio": (productive / active * 100.0) if active else 0.0,
            "active_days": int(self.db.scalar(
                "SELECT COUNT(DISTINCT day) FROM activity_sessions WHERE day BETWEEN ? AND ?", (a, b), 0)),
        }

    def app_usage(self, p: Period, limit: int | None = None) -> list[dict]:
        a, b = p.args
        rows = self.db.query(
            "SELECT s.exe, MAX(s.app_name) AS app_name, COUNT(*) AS sessions, SUM(s.duration) AS total, "
            "AVG(s.duration) AS avg, MAX(s.duration) AS longest, MAX(s.end_ts) AS last_active, "
            "COUNT(DISTINCT COALESCE(s.pid,0)) AS launches, COALESCE(ap.category, MAX(s.category)) AS category, "
            "COALESCE(ap.display_name, MAX(s.app_name)) AS display "
            "FROM activity_sessions s LEFT JOIN applications ap ON ap.exe=s.exe "
            "WHERE s.day BETWEEN ? AND ? GROUP BY s.exe ORDER BY total DESC" + (f" LIMIT {int(limit)}" if limit else ""),
            (a, b))
        grand = sum(r["total"] or 0 for r in rows) or 1.0
        for r in rows:
            r["share"] = (r["total"] or 0) / grand * 100.0
            r["app_name"] = r["display"] or r["app_name"]
        return rows

    def site_usage(self, p: Period, limit: int | None = None) -> list[dict]:
        a, b = p.args
        rows = self.db.query(
            "SELECT site, SUM(duration) AS total, SUM(new_visit) AS visits, MAX(end_ts) AS last_active, "
            "COUNT(DISTINCT day) AS days, MAX(category) AS category, GROUP_CONCAT(DISTINCT app_name) AS browsers "
            "FROM activity_segments WHERE site IS NOT NULL AND day BETWEEN ? AND ? "
            "GROUP BY site ORDER BY total DESC" + (f" LIMIT {int(limit)}" if limit else ""), (a, b))
        for r in rows:
            r["visits"] = max(1, int(r["visits"] or 0))
            r["avg"] = (r["total"] or 0) / r["visits"]
        return rows

    def browser_time(self, p: Period) -> float:
        from .classifier import BROWSERS
        a, b = p.args
        marks = ",".join("?" * len(BROWSERS))
        return float(self.db.scalar(
            f"SELECT SUM(duration) FROM activity_sessions WHERE day BETWEEN ? AND ? AND exe IN ({marks})",
            (a, b, *BROWSERS), 0.0))

    def chatgpt(self, p: Period) -> dict:
        a, b = p.args
        web = self.db.query_one(
            "SELECT COALESCE(SUM(duration),0) AS total, COALESCE(SUM(new_visit),0) AS visits "
            "FROM activity_segments WHERE site='chatgpt.com' AND day BETWEEN ? AND ?", (a, b)) or {}
        app = self.db.query_one(
            "SELECT COALESCE(SUM(duration),0) AS total, COUNT(*) AS n FROM activity_sessions "
            "WHERE exe='chatgpt.exe' AND day BETWEEN ? AND ?", (a, b)) or {}
        visits = int(web.get("visits") or 0) + int(app.get("n") or 0)
        total = float(web.get("total") or 0) + float(app.get("total") or 0)
        return {"web": float(web.get("total") or 0), "app": float(app.get("total") or 0),
                "total": total, "visits": visits, "avg": total / visits if visits else 0.0}

    def category_breakdown(self, p: Period) -> list[dict]:
        a, b = p.args
        return self.db.query(
            "SELECT s.category AS name, COALESCE(c.kind,'neutral') AS kind, COALESCE(c.color,'#60A5FA') AS color, "
            "SUM(s.duration) AS secs FROM activity_segments s LEFT JOIN application_categories c ON c.name=s.category "
            "WHERE s.day BETWEEN ? AND ? GROUP BY s.category ORDER BY secs DESC", (a, b))

    def hourly(self, p: Period) -> list[dict]:
        """Seconds per hour of day, split by kind (sessions are split across hour boundaries)."""
        a, b = p.args
        hours = [{"hour": h, "productive": 0.0, "neutral": 0.0, "entertainment": 0.0, "idle": 0.0}
                 for h in range(24)]
        rows = self.db.query(
            "SELECT s.start_ts, s.end_ts, COALESCE(c.kind,'neutral') AS kind FROM activity_segments s "
            "LEFT JOIN application_categories c ON c.name=s.category WHERE s.day BETWEEN ? AND ?", (a, b))
        idle = self.db.query("SELECT start_ts, end_ts, 'idle' AS kind FROM idle_periods "
                             "WHERE kind='idle' AND day BETWEEN ? AND ?", (a, b))
        for r in rows + idle:
            t, end = r["start_ts"], r["end_ts"]
            while t < end:
                dt = datetime.fromtimestamp(t)
                nxt = (dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).timestamp()
                chunk = min(end, nxt) - t
                hours[dt.hour][r["kind"]] += chunk
                t = min(end, nxt)
        for h in hours:
            h["active"] = h["productive"] + h["neutral"] + h["entertainment"]
        return hours

    def daily_series(self, p: Period) -> list[dict]:
        a, b = p.args
        base = {}
        d = p.start
        while d <= p.end:
            base[dstr(d)] = {"day": dstr(d), "active": 0.0, "productive": 0.0, "neutral": 0.0,
                             "entertainment": 0.0, "idle": 0.0, "sessions": 0}
            d += timedelta(days=1)
        for r in self.db.query(
                "SELECT s.day, COALESCE(c.kind,'neutral') AS kind, SUM(s.duration) AS secs FROM activity_segments s "
                "LEFT JOIN application_categories c ON c.name=s.category WHERE s.day BETWEEN ? AND ? GROUP BY 1,2",
                (a, b)):
            if r["day"] in base:
                base[r["day"]][r["kind"]] += r["secs"] or 0
                base[r["day"]]["active"] += r["secs"] or 0
        for r in self.db.query("SELECT day, SUM(duration) AS secs FROM idle_periods WHERE kind='idle' "
                               "AND day BETWEEN ? AND ? GROUP BY day", (a, b)):
            if r["day"] in base:
                base[r["day"]]["idle"] = r["secs"] or 0
        for r in self.db.query("SELECT day, COUNT(*) AS n FROM activity_sessions WHERE day BETWEEN ? AND ? "
                               "GROUP BY day", (a, b)):
            if r["day"] in base:
                base[r["day"]]["sessions"] = r["n"]
        return list(base.values())

    def window_activity(self, p: Period, exe: str | None = None, limit: int = 50) -> list[dict]:
        a, b = p.args
        sql = ("SELECT app_name, exe, window_title, site, SUM(duration) AS total, COUNT(*) AS n, MAX(end_ts) AS last "
               "FROM activity_segments WHERE day BETWEEN ? AND ? AND window_title IS NOT NULL AND window_title<>'' ")
        params: list = [a, b]
        if exe:
            sql += "AND exe=? "
            params.append(exe)
        sql += "GROUP BY exe, window_title ORDER BY total DESC LIMIT ?"
        params.append(limit)
        return self.db.query(sql, params)

    def activity_summary(self, p: Period, top_apps: int = 6) -> list[str]:
        """High-level, human readable summary of what was worked on (from window metadata)."""
        lines = []
        for app in self.app_usage(p, limit=top_apps):
            docs = defaultdict(float)
            for w in self.window_activity(p, app["exe"], limit=200):
                name = document_name(app["app_name"], w["window_title"])
                if name:
                    docs[name] += w["total"] or 0
            line = f"{app['app_name']}: {fmt_duration(app['total'], True)} across {app['sessions']} session(s)"
            if docs:
                top = sorted(docs.items(), key=lambda kv: -kv[1])[:3]
                items = ", ".join(f"{n[:40]} ({fmt_duration(s, True)})" for n, s in top)
                line += f" — {len(docs)} distinct window(s); top: {items}"
            lines.append(line)
        return lines

    def recent_sessions(self, limit: int = 30) -> list[dict]:
        return self.db.query("SELECT id, app_name, exe, window_title, start_ts, end_ts, duration, category, "
                             "is_open, end_reason FROM activity_sessions ORDER BY start_ts DESC LIMIT ?", (limit,))

    def switches_last_hour(self) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM activity_sessions WHERE end_reason='switch' AND end_ts>=?",
                                  (time.time() - 3600,), 0))

    def long_sessions(self, p: Period, min_minutes: float = 60) -> list[dict]:
        a, b = p.args
        rows = self.db.query("SELECT app_name, exe, start_ts, end_ts, duration FROM activity_sessions "
                             "WHERE day BETWEEN ? AND ? AND duration>=? ORDER BY duration DESC LIMIT 20",
                             (a, b, min_minutes * 60))
        hist = {r["exe"]: r["avg"] for r in self.db.query(
            "SELECT exe, AVG(duration) AS avg FROM activity_sessions WHERE day < ? GROUP BY exe", (a,))}
        for r in rows:
            avg = hist.get(r["exe"])
            r["vs_avg"] = (r["duration"] / avg) if avg else None
        return rows

    # reminders / focus
    def reminder_stats(self, p: Period) -> dict:
        a, b = p.args
        rows = self.db.query("SELECT kind, COUNT(*) AS n, SUM(acknowledged) AS ack, SUM(suppressed) AS sup "
                             "FROM reminder_logs WHERE day BETWEEN ? AND ? GROUP BY kind", (a, b))
        by_app = self.db.query("SELECT app_name, COUNT(*) AS n FROM reminder_logs WHERE kind='app' AND "
                               "suppressed=0 AND day BETWEEN ? AND ? GROUP BY app_name ORDER BY n DESC", (a, b))
        total = sum(r["n"] for r in rows)
        shown = total - sum(r["sup"] or 0 for r in rows)
        ack = sum(r["ack"] or 0 for r in rows)
        return {"total": total, "shown": shown, "acknowledged": ack,
                "suppressed": total - shown, "by_kind": {r["kind"]: r["n"] for r in rows},
                "by_app": by_app, "ack_rate": (ack / shown * 100) if shown else 0.0}

    def focus_stats(self, p: Period) -> dict:
        a, b = p.args
        r = self.db.query_one(
            "SELECT COUNT(*) AS n, SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) AS done, "
            "SUM(CASE WHEN status IN ('abandoned','interrupted') THEN 1 ELSE 0 END) AS failed, "
            "COALESCE(SUM(actual),0) AS secs, COALESCE(SUM(interruptions),0) AS intr "
            "FROM focus_sessions WHERE day BETWEEN ? AND ? AND status<>'running'", (a, b)) or {}
        n = int(r.get("n") or 0)
        done = int(r.get("done") or 0)
        return {"sessions": n, "completed": done, "failed": int(r.get("failed") or 0),
                "seconds": float(r.get("secs") or 0), "interruptions": int(r.get("intr") or 0),
                "completion_rate": (done / n * 100) if n else 0.0}

    def focus_history(self, limit: int = 30) -> list[dict]:
        return self.db.query("SELECT * FROM focus_sessions ORDER BY start_ts DESC LIMIT ?", (limit,))

    # score
    def productivity_score(self, p: Period) -> dict:
        s = self.summary(p)
        f = self.focus_stats(p)
        weights = {"productive": 50, "focus": 30, "idle": 20}
        goals = {"min_focus_minutes": 50}
        if self.settings is not None:
            weights.update(self.settings.get("score_weights") or {})
            goals.update(self.settings.get("goals") or {})
        total_w = sum(max(0, v) for v in weights.values()) or 1
        ratio = s["productivity_ratio"] / 100.0
        focus_target = max(1.0, float(goals.get("min_focus_minutes", 50)) * 60 * p.days)
        focus_part = min(1.0, f["seconds"] / focus_target)
        tracked = s["active"] + s["idle"]
        idle_share = s["idle"] / tracked if tracked else 0.0
        idle_part = max(0.0, 1.0 - idle_share * 2)       # 50 % idle or more -> 0
        if not s["active"]:
            idle_part = 0.0
        parts = {
            "productive": ratio * weights["productive"] / total_w * 100,
            "focus": focus_part * weights["focus"] / total_w * 100,
            "idle": idle_part * weights["idle"] / total_w * 100,
        }
        score = round(sum(parts.values()), 1)
        explanation = [
            f"Productive share {s['productivity_ratio']:.0f}% × weight {weights['productive']} → {parts['productive']:.1f} pts",
            f"Focus {fmt_duration(f['seconds'], True)} of {fmt_duration(focus_target, True)} target × weight "
            f"{weights['focus']} → {parts['focus']:.1f} pts",
            f"Idle share {idle_share * 100:.0f}% (lower is better) × weight {weights['idle']} → {parts['idle']:.1f} pts",
            "Score measures how time was distributed across applications — not the quality or quantity of work output.",
        ]
        grade = ("S" if score >= 90 else "A" if score >= 75 else "B" if score >= 60 else
                 "C" if score >= 40 else "D")
        return {"score": score, "grade": grade, "parts": parts, "weights": weights, "explanation": explanation}

    # history
    def compare(self, cur: Period, prev: Period) -> dict:
        a, b = self.summary(cur), self.summary(prev)

        def delta(k):
            x, y = a[k], b[k]
            return {"current": x, "previous": y, "change": x - y,
                    "pct": ((x - y) / y * 100) if y else None}
        return {k: delta(k) for k in ("active", "productive", "neutral", "entertainment", "idle",
                                      "sessions", "switches", "productivity_ratio")}

    def monthly_top_apps(self, months: int = 6) -> list[dict]:
        out = []
        d = date.today().replace(day=1)
        for _ in range(months):
            p = Period.month_of(d)
            top = self.app_usage(p, limit=1)
            total = self.summary(p)["active"]
            out.append({"month": d.strftime("%b %Y"), "app": top[0]["app_name"] if top else "—",
                        "app_seconds": top[0]["total"] if top else 0, "total": total})
            d = (d - timedelta(days=1)).replace(day=1)
        return out

    def weekday_comparison(self, d: date) -> list[dict]:
        this = Period.week_of(d)
        last = this.previous()
        cur = self.daily_series(this)
        prev = self.daily_series(last)
        names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        return [{"day": names[i], "this": cur[i]["active"], "last": prev[i]["active"]} for i in range(7)]

    def averages(self, before: date, days: int = 14) -> dict:
        p = Period(before - timedelta(days=days), before - timedelta(days=1), "history")
        series = [s for s in self.daily_series(p) if s["active"] > 0]
        if not series:
            return {}
        n = len(series)
        return {k: sum(s[k] for s in series) / n for k in ("active", "productive", "entertainment", "idle", "sessions")}

    def peak_hour(self, p: Period) -> Optional[int]:
        hours = self.hourly(p)
        best = max(hours, key=lambda h: h["active"])
        return best["hour"] if best["active"] > 0 else None

    def lifetime(self) -> dict:
        r = self.db.query_one("SELECT COALESCE(SUM(duration),0) AS secs, COUNT(DISTINCT day) AS days, "
                              "MIN(start_ts) AS first FROM activity_sessions") or {}
        return {"seconds": float(r.get("secs") or 0), "days": int(r.get("days") or 0), "first_ts": r.get("first")}

    # insights
    def insights(self, d: date) -> list[tuple[str, str, str]]:
        """List of (emoji, text, level) where level in good|info|warn."""
        p = Period.day(d)
        s = self.summary(p)
        out: list[tuple[str, str, str]] = []
        if not s["active"]:
            return [("🌱", "No activity recorded yet today. Your stats will appear as you use your PC.", "info")]
        if s["top_app"]:
            out.append(("🏆", f"{s['top_app']['app_name']} is your most-used app today "
                              f"({fmt_duration(s['top_app']['secs'], True)}).", "info"))
        avg = self.averages(d)
        if avg.get("active"):
            diff = (s["active"] - avg["active"]) / avg["active"] * 100
            if abs(diff) >= 15:
                word = "more" if diff > 0 else "less"
                out.append(("📊", f"Screen time is {abs(diff):.0f}% {word} than your 14-day average.",
                            "warn" if diff > 40 else "info"))
        if avg.get("productive") and s["productive"] > avg["productive"] * 1.15:
            out.append(("🚀", "Productive app time is above your usual level today.", "good"))
        tracked = s["active"] + s["idle"]
        if tracked and s["idle"] / tracked > 0.3:
            out.append(("😴", f"Idle time is high: {fmt_duration(s['idle'], True)} "
                              f"({s['idle'] / tracked * 100:.0f}% of tracked time).", "warn"))
        hours_active = max(1.0, s["active"] / 3600)
        rate = s["switches"] / hours_active
        if rate > 40:
            out.append(("🔀", f"Frequent app switching: about {rate:.0f} switches per active hour. "
                              "Batching similar tasks may help focus.", "warn"))
        for ls in self.long_sessions(p, 60)[:2]:
            extra = f" ({ls['vs_avg']:.1f}× your usual)" if ls.get("vs_avg") and ls["vs_avg"] > 2 else ""
            out.append(("⏳", f"Long session: {ls['app_name']} for {fmt_duration(ls['duration'], True)}{extra}.", "info"))
        if s["entertainment"] > 3600:
            out.append(("🎮", f"Entertainment time reached {fmt_duration(s['entertainment'], True)}.", "warn"))
        if s["productivity_ratio"] >= 60:
            out.append(("🔥", f"{s['productivity_ratio']:.0f}% of app time went to productive apps.", "good"))
        out.append(("ℹ️", "Usage reflects time in applications, not the amount or quality of work produced.", "info"))
        return out

    def idle_reasons(self, p: Period) -> list[dict]:
        """What the user said they were doing while away (from the 'where were you?' prompt)."""
        return self.db.query("SELECT COALESCE(reason,'Not answered') AS reason, COUNT(*) AS n, SUM(duration) AS secs "
                             "FROM idle_periods WHERE kind='idle' AND day BETWEEN ? AND ? GROUP BY 1 ORDER BY secs DESC",
                             p.args)

    def narrative(self, p: Period) -> list[str]:
        """Automatic plain-language summary of a period, built only from stored totals."""
        s = self.summary(p)
        if not s["active"]:
            return ["No activity was recorded in this period."]
        prev = self.summary(p.previous())
        f = self.focus_stats(p)
        days = max(1, s["active_days"])
        apps = self.app_usage(p, limit=3)
        out = [f"You were active on the computer for {fmt_duration(s['active'], True)} across {s['active_days']} "
               f"day(s), about {fmt_duration(s['active'] / days, True)} per active day."]
        if prev["active"]:
            ch = (s["active"] - prev["active"]) / prev["active"] * 100
            out.append(f"That is {abs(ch):.0f}% {'more' if ch >= 0 else 'less'} than the previous period "
                       f"({fmt_duration(prev['active'], True)}).")
        if apps:
            names = ", ".join(f"{a['app_name']} ({fmt_duration(a['total'], True)})" for a in apps)
            out.append(f"Most time went to {names}.")
        out.append(f"{s['productivity_ratio']:.0f}% of application time was in productive apps; entertainment took "
                   f"{fmt_duration(s['entertainment'], True)}.")
        hours = self.hourly(p)
        best = max(hours, key=lambda h: h["productive"])
        if best["productive"] > 0:
            out.append(f"Your most productive hour was {best['hour']:02d}:00–{best['hour'] + 1:02d}:00 — "
                       "a good slot to protect for deep work.")
        if f["sessions"]:
            out.append(f"You ran {f['sessions']} focus session(s) and completed {f['completed']} "
                       f"({f['completion_rate']:.0f}%).")
        else:
            out.append("No focus sessions were started; try one 25-minute session a day.")
        reasons = [r for r in self.idle_reasons(p) if r["reason"] != "Not answered"]
        if reasons:
            out.append("Time away from the keyboard: " + ", ".join(
                f"{r['reason'].lower()} {fmt_duration(r['secs'], True)}" for r in reasons) + ".")
        hrs = max(s["active"] / 3600, 0.1)
        if s["switches"] / hrs > 40:
            out.append(f"Context switching was high at {s['switches'] / hrs:.0f} switches per hour.")
        return out

    # daily summaries (history + server sync)
    def rebuild_daily_summary(self, day: str, device_id: str) -> dict:
        p = Period.day(parse_day(day))
        s = self.summary(p)
        score = self.productivity_score(p)["score"]
        focus = self.focus_stats(p)["seconds"] / 60
        apps = [{"app": r["app_name"], "exe": r["exe"], "seconds": round(r["total"] or 0, 1),
                 "sessions": r["sessions"], "category": r["category"]} for r in self.app_usage(p, limit=50)]
        top_app = s["top_app"]["app_name"] if s["top_app"] else None
        apps_json = json.dumps(apps)
        existing = self.db.query_one("SELECT * FROM daily_summaries WHERE day=?", (day,))
        if existing and all(abs((existing[k] or 0) - v) < 0.5 for k, v in (
                ("active", s["active"]), ("idle", s["idle"]), ("productive", s["productive"]),
                ("neutral", s["neutral"]), ("entertainment", s["entertainment"]), ("sessions", s["sessions"]),
                ("switches", s["switches"]), ("score", score), ("focus_minutes", focus))) \
                and existing["apps_json"] == apps_json and existing["top_app"] == top_app:
            return {"day": day, "active": s["active"], "score": score}   # unchanged: keep updated_ts
        self.db.execute(
            "INSERT INTO daily_summaries(day, device_id, active, idle, productive, neutral, entertainment, sessions, "
            "switches, top_app, score, focus_minutes, apps_json, updated_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(day) DO UPDATE SET active=excluded.active, idle=excluded.idle, productive=excluded.productive, "
            "neutral=excluded.neutral, entertainment=excluded.entertainment, sessions=excluded.sessions, "
            "switches=excluded.switches, top_app=excluded.top_app, score=excluded.score, "
            "focus_minutes=excluded.focus_minutes, apps_json=excluded.apps_json, updated_ts=excluded.updated_ts",
            (day, device_id, s["active"], s["idle"], s["productive"], s["neutral"], s["entertainment"],
             s["sessions"], s["switches"], top_app, score, focus, apps_json, time.time()))
        return {"day": day, "active": s["active"], "score": score}

    def raw_sessions(self, p: Period) -> list[dict]:
        a, b = p.args
        return self.db.query(
            "SELECT s.id, s.device_id, s.app_name, s.exe, s.pid, g.window_title, g.site, "
            "datetime(g.start_ts,'unixepoch','localtime') AS start_local, "
            "datetime(g.end_ts,'unixepoch','localtime') AS end_local, ROUND(g.duration,1) AS duration_seconds, "
            "g.category, s.day FROM activity_segments g JOIN activity_sessions s ON s.id=g.session_id "
            "WHERE g.day BETWEEN ? AND ? ORDER BY g.start_ts", (a, b))
