"""Projects & clients: rule-based attribution of tracked time, timesheets and Outlook meetings.

A rule maps text in a window title, app name or website to a project, e.g.
"title contains 'Acme'" -> project "Acme audit", client "Acme Ltd". Rules are
applied when reports are built, so new rules also work on past data.
"""
from __future__ import annotations

import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from .analytics import Period, dstr
from .database import Database
from .logger import get_logger

log = get_logger("projects")
UNASSIGNED = "Unassigned"


class ProjectManager:
    def __init__(self, db: Database):
        self.db = db

    # rules
    def rules(self) -> list[dict]:
        return self.db.query("SELECT * FROM project_rules ORDER BY project, id")

    def add_rule(self, project: str, pattern: str, client: str = "", field: str = "any",
                 color: str = "#A855F7") -> None:
        if not project.strip() or not pattern.strip():
            raise ValueError("Project name and matching text are required.")
        if field not in ("any", "title", "app", "site"):
            raise ValueError("Match field must be any, title, app or site.")
        self.db.execute("INSERT INTO project_rules(project, client, field, pattern, color, active, created_ts) "
                        "VALUES (?,?,?,?,?,1,?)", (project.strip(), client.strip(), field, pattern.strip(),
                                                   color, time.time()))
        self.db.audit("project_rule_added", f"{project} <- {field}:{pattern}")

    def delete_rule(self, rule_id: int) -> None:
        self.db.execute("DELETE FROM project_rules WHERE id=?", (rule_id,))

    def toggle_rule(self, rule_id: int, active: bool) -> None:
        self.db.execute("UPDATE project_rules SET active=? WHERE id=?", (1 if active else 0, rule_id))

    # matching
    @staticmethod
    def _match(rule: dict, seg: dict) -> bool:
        pat = rule["pattern"].lower()
        fields = {"title": seg.get("window_title") or "", "app": f"{seg.get('app_name', '')} {seg.get('exe', '')}",
                  "site": seg.get("site") or ""}
        if rule["field"] == "any":
            return any(pat in v.lower() for v in fields.values())
        return pat in fields[rule["field"]].lower()

    def _segments(self, p: Period) -> list[dict]:
        return self.db.query("SELECT exe, app_name, window_title, site, start_ts, duration, day FROM activity_segments "
                             "WHERE day BETWEEN ? AND ?", p.args)

    def attribute(self, p: Period) -> list[dict]:
        rules = [r for r in self.rules() if r["active"]]
        out = []
        for seg in self._segments(p):
            hit = next((r for r in rules if self._match(r, seg)), None)
            out.append({**seg, "project": hit["project"] if hit else UNASSIGNED,
                        "client": hit["client"] if hit else "", "color": hit["color"] if hit else "#64748B"})
        return out

    def project_usage(self, p: Period) -> list[dict]:
        agg: dict[str, dict] = {}
        for s in self.attribute(p):
            a = agg.setdefault(s["project"], {"project": s["project"], "client": s["client"], "color": s["color"],
                                              "seconds": 0.0, "days": set(), "apps": defaultdict(float)})
            a["seconds"] += s["duration"] or 0
            a["days"].add(s["day"])
            a["apps"][s["app_name"]] += s["duration"] or 0
        rows = []
        total = sum(a["seconds"] for a in agg.values()) or 1
        for a in agg.values():
            top = sorted(a["apps"].items(), key=lambda kv: -kv[1])[:3]
            rows.append({"project": a["project"], "client": a["client"], "color": a["color"], "seconds": a["seconds"],
                         "days": len(a["days"]), "share": a["seconds"] / total * 100,
                         "top_apps": ", ".join(n for n, _ in top)})
        return sorted(rows, key=lambda r: (r["project"] == UNASSIGNED, -r["seconds"]))

    def timesheet(self, p: Period) -> tuple[list[str], list[dict]]:
        days = [dstr(p.start + timedelta(days=i)) for i in range(p.days)]
        grid: dict[tuple, dict] = {}
        for s in self.attribute(p):
            key = (s["project"], s["client"])
            row = grid.setdefault(key, {"project": s["project"], "client": s["client"], **{d: 0.0 for d in days}})
            row[s["day"]] += s["duration"] or 0
        rows = sorted(grid.values(), key=lambda r: (r["project"] == UNASSIGNED, r["project"]))
        return days, rows

    def export_timesheet(self, p: Period, path: Path, user_label: str = "", meetings: list[dict] | None = None) -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        days, rows = self.timesheet(p)
        wb = Workbook()
        ws = wb.active
        ws.title = "Timesheet"
        ws["A1"] = f"WorkPulse timesheet · {p.label}"
        ws["A1"].font = Font(bold=True, size=14, color="6D28D9")
        ws["A2"] = f"{user_label} · hours per project per day, from tracked foreground time · generated " \
                   f"{datetime.now():%d %b %Y %H:%M}"
        head = ["Project", "Client"] + [datetime.strptime(d, "%Y-%m-%d").strftime("%a %d %b") for d in days] + ["Total"]
        ws.append([])
        ws.append(head)
        fill, font = PatternFill("solid", fgColor="6D28D9"), Font(bold=True, color="FFFFFF")
        for c in ws[4]:
            c.fill, c.font, c.alignment = fill, font, Alignment(horizontal="center")
        for r in rows:
            vals = [round(r[d] / 3600, 2) for d in days]
            ws.append([r["project"], r["client"], *vals, round(sum(vals), 2)])
        n = len(rows)
        if n:
            tot_row = ["Total", ""]
            for i in range(len(days) + 1):
                col = get_column_letter(3 + i)
                tot_row.append(f"=SUM({col}5:{col}{4 + n})")
            ws.append(tot_row)
            for c in ws[ws.max_row]:
                c.font = Font(bold=True)
        ws.column_dimensions["A"].width = 28
        ws.column_dimensions["B"].width = 20
        for i in range(len(days) + 1):
            ws.column_dimensions[get_column_letter(3 + i)].width = 12
        ws.freeze_panes = "C5"
        if meetings:
            wm = wb.create_sheet("Outlook meetings")
            wm.append(["Date", "Start", "End", "Hours", "Subject", "Organizer"])
            for c in wm[1]:
                c.fill, c.font = fill, font
            for m in meetings:
                wm.append([m["start"].strftime("%Y-%m-%d"), m["start"].strftime("%H:%M"), m["end"].strftime("%H:%M"),
                           round(m["hours"], 2), m["subject"], m.get("organizer", "")])
            wm.column_dimensions["E"].width = 50
            wm.column_dimensions["F"].width = 26
        detail = wb.create_sheet("Detail")
        detail.append(["Date", "Start", "Project", "Client", "Application", "Window / site", "Minutes"])
        for c in detail[1]:
            c.fill, c.font = fill, font
        for s in sorted(self.attribute(p), key=lambda s: s["start_ts"]):
            detail.append([s["day"], datetime.fromtimestamp(s["start_ts"]).strftime("%H:%M:%S"), s["project"],
                           s["client"], s["app_name"], s["site"] or s["window_title"] or "",
                           round((s["duration"] or 0) / 60, 2)])
        detail.column_dimensions["F"].width = 60
        wb.save(path)
        self.db.audit("timesheet_exported", str(path))
        return path


def outlook_meetings(start: date, end: date) -> list[dict]:
    """Read meetings from the local Outlook calendar (Windows + Outlook + pywin32). Read-only."""
    if sys.platform != "win32":
        raise RuntimeError("Outlook calendar access is only available on Windows.")
    try:
        import pythoncom
        import win32com.client
    except ImportError as exc:
        raise RuntimeError("pywin32 is not installed (run Install_Libraries.bat).") from exc
    pythoncom.CoInitialize()
    try:
        try:
            outlook = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
        except Exception as exc:
            raise RuntimeError("Microsoft Outlook (desktop) is not installed or not set up.") from exc
        items = outlook.GetDefaultFolder(9).Items          # 9 = olFolderCalendar
        items.IncludeRecurrences = True
        items.Sort("[Start]")
        fmt = "%m/%d/%Y %H:%M"
        flt = (f"[Start] >= '{datetime.combine(start, datetime.min.time()).strftime(fmt)}' AND "
               f"[Start] < '{datetime.combine(end + timedelta(days=1), datetime.min.time()).strftime(fmt)}'")
        out = []
        for it in items.Restrict(flt):
            try:
                s = datetime.fromtimestamp(it.Start.timestamp())
                e = datetime.fromtimestamp(it.End.timestamp())
                if getattr(it, "AllDayEvent", False):
                    continue
                out.append({"subject": str(it.Subject)[:120], "start": s, "end": e,
                            "hours": max(0.0, (e - s).total_seconds() / 3600),
                            "organizer": str(getattr(it, "Organizer", ""))[:60]})
            except Exception:
                continue
            if len(out) > 500:
                break
        return out
    finally:
        pythoncom.CoUninitialize()
