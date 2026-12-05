"""Automatic Excel activity log.

One workbook per user per month in logs/excel/, refreshed every few minutes and
on exit:  WorkPulse_Log_<user>_<YYYY-MM>.xlsx
Sheets: Daily summary · Sessions · Websites · Idle & away · Reminders & alerts ·
Focus · Logins. Administrators can also export one workbook covering all users.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from .analytics import Analytics, Period, fmt_duration
from .config import safe_name
from .database import Database
from .logger import get_logger

log = get_logger("excel_log")


def _hm(sec) -> str:
    return fmt_duration(sec or 0, short=True)


def _ts(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts else ""


class _Book:
    def __init__(self, title: str):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        self.wb = Workbook()
        self.wb.remove(self.wb.active)
        self.fill = PatternFill("solid", fgColor="6D28D9")
        self.font = Font(bold=True, color="FFFFFF")
        self.title = title

    def sheet(self, name: str, headers: list[str], rows: list[list], widths: dict[int, int] | None = None):
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.table import Table, TableStyleInfo
        ws = self.wb.create_sheet(name[:31])
        ws.append(headers)
        for c in ws[1]:
            c.fill, c.font = self.fill, self.font
        for r in rows:
            ws.append(r)
        ws.freeze_panes = "A2"
        for i, h in enumerate(headers, 1):
            ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(i, max(11, len(h) + 3))
        if rows:  # an Excel table gives filter buttons + banded rows
            ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
            t = Table(displayName="T_" + "".join(ch for ch in name if ch.isalnum())[:20], ref=ref)
            t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium12", showRowStripes=True)
            ws.add_table(t)
        return ws

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.wb.save(path)
            return path
        except PermissionError:
            # the file is open in Excel: write a side copy instead of failing
            alt = path.with_name(path.stem + f"_{datetime.now():%H%M%S}.xlsx")
            self.wb.save(alt)
            log.warning("%s is open in Excel; wrote %s instead", path.name, alt.name)
            return alt


def _user_rows(db: Database, an: Analytics, p: Period, user: str) -> dict:
    a, b = p.args
    daily = []
    for d in an.daily_series(p):
        if not d["active"] and not d["idle"]:
            continue
        s = an.summary(Period.day(datetime.strptime(d["day"], "%Y-%m-%d").date()))
        daily.append([user, d["day"], round(d["active"] / 3600, 2), round(d["productive"] / 3600, 2),
                      round(d["neutral"] / 3600, 2), round(d["entertainment"] / 3600, 2), round(d["idle"] / 3600, 2),
                      s["sessions"], s["switches"], s["top_app"]["app_name"] if s["top_app"] else "",
                      round(s["productivity_ratio"], 1), _ts(s["first_ts"])[11:16], _ts(s["last_ts"])[11:16]])
    sessions = [[user, r["day"], _ts(r["start_ts"]), _ts(r["end_ts"]), r["app_name"], r["exe"], r["pid"],
                 r["window_title"] or "", r["site"] or "", round(r["duration"] / 60, 2), r["category"],
                 r["end_reason"] or ("open" if r["is_open"] else "")]
                for r in db.query(
                    "SELECT s.day, g.start_ts, g.end_ts, s.app_name, s.exe, s.pid, g.window_title, g.site, g.duration, "
                    "g.category, s.end_reason, s.is_open FROM activity_segments g JOIN activity_sessions s "
                    "ON s.id=g.session_id WHERE g.day BETWEEN ? AND ? ORDER BY g.start_ts", (a, b))]
    sites = [[user, r["site"], round(r["total"] / 60, 2), r["visits"], round(r["avg"] / 60, 2), r["category"]]
             for r in an.site_usage(p)]
    idle = [[user, r["day"], r["kind"], _ts(r["start_ts"]), _ts(r["end_ts"]), round(r["duration"] / 60, 2),
             r["reason"] or ""]
            for r in db.query("SELECT day, kind, start_ts, end_ts, duration, reason FROM idle_periods "
                              "WHERE day BETWEEN ? AND ? ORDER BY start_ts", (a, b))]
    rem = [[user, _ts(r["ts"]), r["kind"], r["app_name"] or "", round((r["elapsed"] or 0) / 60, 1), r["message"] or "",
            "suppressed" if r["suppressed"] else ("acknowledged" if r["acknowledged"] else "shown")]
           for r in db.query("SELECT * FROM reminder_logs WHERE day BETWEEN ? AND ? ORDER BY ts", (a, b))]
    focus = [[user, _ts(r["start_ts"]), r["label"], round(r["planned"] / 60), round(r["actual"] / 60, 1),
              r["status"], r["interruptions"], r["primary_app"] or ""]
             for r in db.query("SELECT * FROM focus_sessions WHERE day BETWEEN ? AND ? ORDER BY start_ts", (a, b))]
    return {"daily": daily, "sessions": sessions, "sites": sites, "idle": idle, "rem": rem, "focus": focus}


def _write(rows: dict, logins: list[list], title: str, path: Path) -> Path:
    bk = _Book(title)
    bk.sheet("Daily summary", ["User", "Date", "Active h", "Productive h", "Neutral h", "Entertainment h", "Idle h",
                               "Sessions", "Switches", "Top app", "Productive %", "First", "Last"], rows["daily"],
             {10: 24})
    bk.sheet("Sessions", ["User", "Date", "Start", "End", "Application", "Executable", "PID", "Window title",
                          "Website", "Minutes", "Category", "Ended by"], rows["sessions"],
             {3: 20, 4: 20, 5: 24, 6: 18, 8: 50, 9: 22})
    bk.sheet("Websites", ["User", "Domain", "Minutes", "Visits", "Avg visit min", "Category"], rows["sites"], {2: 30})
    bk.sheet("Idle & away", ["User", "Date", "Type", "Start", "End", "Minutes", "Reason given"], rows["idle"],
             {4: 20, 5: 20, 7: 18})
    bk.sheet("Reminders & alerts", ["User", "Time", "Type", "App", "Elapsed min", "Message", "Status"], rows["rem"],
             {2: 20, 6: 60})
    bk.sheet("Focus", ["User", "Start", "Label", "Planned min", "Actual min", "Status", "Interruptions", "Main app"],
             rows["focus"], {2: 20, 3: 26})
    bk.sheet("Logins", ["User", "Time", "Event", "Detail", "Photo"], logins, {2: 20, 4: 40, 5: 60})
    return bk.save(path)


class ExcelLogger:
    def __init__(self, db: Database, analytics: Analytics, paths, username: str, auth=None):
        self.db = db
        self.analytics = analytics
        self.paths = paths
        self.username = username
        self.auth = auth
        self.last_path: Path | None = None
        self.last_ts = 0.0

    def path_for(self, month: date) -> Path:
        return self.paths.excel_log_dir / f"WorkPulse_Log_{safe_name(self.username)}_{month:%Y-%m}.xlsx"

    def write_month(self, month: date | None = None) -> Path:
        month = (month or date.today()).replace(day=1)
        p = Period.month_of(month)
        rows = _user_rows(self.db, self.analytics, p, self.username)
        logins = []
        if self.auth is not None:
            since = datetime.combine(p.start, datetime.min.time()).timestamp()
            until = datetime.combine(p.end + timedelta(days=1), datetime.min.time()).timestamp()
            logins = [[e["username"], _ts(e["ts"]), e["event"], e["detail"] or "", e["photo_path"] or ""]
                      for e in self.auth.events(self.username, 5000, since) if e["ts"] < until]
        out = _write(rows, logins, f"WorkPulse log {self.username} {month:%B %Y}", self.path_for(month))
        self.last_path, self.last_ts = out, datetime.now().timestamp()
        return out


def export_all_users(paths, auth, month: date, dest: Path) -> Path:
    """Admin export: one workbook with every user's activity for a month (read-only access to each DB)."""
    month = month.replace(day=1)
    p = Period.month_of(month)
    merged = {k: [] for k in ("daily", "sessions", "sites", "idle", "rem", "focus")}
    for u in auth.list_users():
        dbp = paths.user_db_path(u["username"])
        if not dbp.exists():
            continue
        db = Database(dbp)
        try:
            part = _user_rows(db, Analytics(db), p, u["username"])
        finally:
            db.close()
        for k in merged:
            merged[k].extend(part[k])
    since = datetime.combine(p.start, datetime.min.time()).timestamp()
    logins = [[e["username"], _ts(e["ts"]), e["event"], e["detail"] or "", e["photo_path"] or ""]
              for e in auth.events(None, 20000, since)]
    return _write(merged, logins, f"WorkPulse all users {month:%B %Y}", Path(dest))
