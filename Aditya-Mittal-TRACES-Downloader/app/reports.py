"""Excel reports generated from the database."""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import years
from .database import ALL_STATES, FAILED, MANUAL, PENDING_STATES, Database

HEAD = PatternFill("solid", fgColor="1F4E78")
FILLS = {"COMPLETED": "E2EFDA", "FAILED": "F8CBAD", "MANUAL": "FFE699", "REQUESTED": "DDEBF7",
         "DOWNLOADED": "DDEBF7", "AVAILABLE": "DDEBF7", "QUEUED": "EDEDED", "NO_DATA": "F2F2F2", "No data": "F2F2F2"}


def _sheet(wb, title: str, headers: list[str], rows: list[list], status_col: int | None = None):
    ws = wb.create_sheet(title)
    for i, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=i, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEAD
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r, row in enumerate(rows, 2):
        for i, v in enumerate(row, 1):
            ws.cell(row=r, column=i, value=v)
        if status_col is not None:
            color = FILLS.get(str(row[status_col]))
            if color:
                ws.cell(row=r, column=status_col + 1).fill = PatternFill("solid", fgColor=color)
    for i, h in enumerate(headers, 1):
        width = max([len(str(h))] + [len(str(r[i - 1] or "")) for r in rows[:500]]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(max(width, 9), 60)
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    return ws


def _task_row(t, new_act_first: str) -> list:
    pf = years.portal_form(t["form"], t["fy"], t["statement"], new_act_first)
    return [t["client_code"], t["client_name"], t["tan"], t["fy"], pf.year_term, t["quarter"],
            f"Form {t['form']}", pf.portal_name, pf.statement,
            "No data" if t["status"] == "NO_DATA" else t["status"], t["request_no"] or "",
            t["requested_at"] or "", t["pdf_count"], t["attempts"], t["last_error"] or "",
            t["output_dir"] or "", t["updated_at"]]


TASK_HEADERS = ["Client ID", "Client Name", "TAN", "Year", "Year Type", "Quarter", "Form", "Portal Form",
                "Statement", "Status", "Request No", "Requested At", "PDFs", "Attempts", "Last Error",
                "Folder", "Updated"]


def export(db: Database, path: str | Path, new_act_first: str = "2026-27") -> Path:
    path = Path(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    st = db.stats()
    ws["A1"] = "TRACES Certificate Download Report"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Generated {_dt.datetime.now():%d-%m-%Y %H:%M}"
    items = [("Total clients", st["total_clients"]), ("Active clients", st["active_clients"]),
             ("Fully completed clients", st["completed_clients"]),
             ("Certificates (PDF files) downloaded", st["certificates"]),
             ("Completed periods", st["completed_tasks"]), ("Pending periods", st["pending"]),
             ("Failed periods", st["failed"]), ("Needing manual attention", st["manual"])]
    for i, (k, v) in enumerate(items, 4):
        ws.cell(row=i, column=1, value=k)
        ws.cell(row=i, column=2, value=v).font = Font(bold=True)
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 14

    tasks = db.tasks_view()
    # client-wise matrix
    by_client: dict[str, dict] = {}
    for t in tasks:
        d = by_client.setdefault(t["client_code"], {"name": t["client_name"], "tan": t["tan"],
                                                     **{s: 0 for s in ALL_STATES}, "pdfs": 0})
        d[t["status"]] = d.get(t["status"], 0) + 1
        d["pdfs"] += t["pdf_count"] or 0
    crow = []
    for code, d in sorted(by_client.items(), key=lambda kv: kv[1]["name"].lower()):
        pend = sum(d.get(s, 0) for s in PENDING_STATES)
        crow.append([code, d["name"], d["tan"], d.get("COMPLETED", 0), pend, d.get(FAILED, 0),
                     d.get(MANUAL, 0), d.get("NO_DATA", 0), d["pdfs"]])
    _sheet(wb, "Client-wise", ["Client ID", "Client Name", "TAN", "Completed", "Pending", "Failed",
                               "Manual", "No Data", "PDFs"], crow)

    rows = [_task_row(t, new_act_first) for t in tasks]
    _sheet(wb, "All Periods", TASK_HEADERS, rows, status_col=9)
    _sheet(wb, "Pending", TASK_HEADERS, [r for r in rows if r[9] in PENDING_STATES], status_col=9)
    _sheet(wb, "Failed", TASK_HEADERS, [r for r in rows if r[9] == FAILED], status_col=9)
    _sheet(wb, "Manual Attention", TASK_HEADERS, [r for r in rows if r[9] == MANUAL], status_col=9)

    hist = db.history_view(limit=20000)
    _sheet(wb, "History", ["Time", "Client", "TAN", "Year", "Quarter", "Form", "Request No", "Event", "Detail"],
           [[h["ts"], h["client_name"] or "", h["tan"] or "", h["fy"] or "", h["quarter"] or "",
             h["form"] or "", h["request_no"] or "", h["event"], h["detail"] or ""] for h in hist])

    clients = db.clients(include_inactive=True)
    _sheet(wb, "Clients", ["Client ID", "Client Name", "TAN", "User ID", "Active", "Form 130", "Form 131", "Form 133",
                           "Last Login OK", "Last Login Error"],
           [[c["client_code"], c["name"], c["tan"], c["user_id"], "YES" if c["active"] else "NO",
             "YES" if c["form130"] else "NO", "YES" if c["form131"] else "NO",
             "YES" if c["form133"] else "NO", c["last_login_ok"] or "",
             c["last_login_error"] or ""] for c in clients])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
