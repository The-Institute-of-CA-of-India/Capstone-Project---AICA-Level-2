"""Reports (CLAUDE.md section 8, item 11): summaries on screen and Excel downloads.

Open to Admin, Manager and Partner (view only). Staff use their own Tasks screen instead.
- On time = filed/closed on or before the due date; Late = filed/closed after it.
  (Due date = revised date if any, else original - the same rule as everywhere else.)
Every download is written to the activity log.
"""
from datetime import date
from io import BytesIO

from flask import Blueprint, render_template, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db
from .notices import NOTICE_SELECT, NOTICE_TYPES
from .tasks import DUE, OPEN_SQL, STATUSES, assignable_users, enabled_modules

bp = Blueprint("reports", __name__, url_prefix="/reports")

REPORT_ROLES = ("admin", "manager", "partner")
DONE_SQL = "t.status IN ('Filed', 'Closed')"
HEADER_FILL = PatternFill("solid", fgColor="4F46E5")
DATE_FORMAT = "DD-MMM-YYYY"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ============================================================================
# Filters and summaries
# ============================================================================

def read_filters(args):
    """Due-date range (default: this financial year), box, staff and status."""
    start = dd.fy_of(dd.today())
    f = {
        "start": v.clean(args.get("start")) or date(start, 4, 1).isoformat(),
        "end": v.clean(args.get("end")) or date(start + 1, 3, 31).isoformat(),
        "module": v.clean(args.get("module")),
        "staff": v.clean(args.get("staff")),
        "status": v.clean(args.get("status")) or "all",
    }
    for key in ("start", "end"):
        try:
            date.fromisoformat(f[key])
        except ValueError:
            f[key] = date(start, 4, 1).isoformat() if key == "start" else date(start + 1, 3, 31).isoformat()
    return f


def where_clause(f):
    where, params = [f"{DUE} BETWEEN ? AND ?"], [f["start"], f["end"]]
    if f["module"].isdigit():
        where.append("t.module_id = ?")
        params.append(int(f["module"]))
    if f["staff"] == "none":
        where.append("t.assigned_to IS NULL")
    elif f["staff"].isdigit():
        where.append("t.assigned_to = ?")
        params.append(int(f["staff"]))
    if f["status"] == "open":
        where.append(OPEN_SQL)
    elif f["status"] == "done":
        where.append(DONE_SQL)
    elif f["status"] in STATUSES:
        where.append("t.status = ?")
        params.append(f["status"])
    return " AND ".join(where), params


# The counts shown in both summaries.
COUNTS_SQL = (
    "COUNT(t.id) AS total, "
    f"COUNT(CASE WHEN {OPEN_SQL} THEN 1 END) AS open_count, "
    f"COUNT(CASE WHEN {OPEN_SQL} AND {DUE} < ? THEN 1 END) AS overdue, "
    f"COUNT(CASE WHEN {DONE_SQL} THEN 1 END) AS done, "
    f"COUNT(CASE WHEN {DONE_SQL} AND substr(t.completed_at, 1, 10) <= {DUE} THEN 1 END) AS on_time, "
    f"COUNT(CASE WHEN {DONE_SQL} AND substr(t.completed_at, 1, 10) > {DUE} THEN 1 END) AS late"
)


def summary_by_box(f):
    where, params = where_clause(f)
    return get_db().execute(
        f"SELECT COALESCE(m.name, 'No box') AS name, m.colour, m.text_colour, {COUNTS_SQL} "
        f"FROM tasks t LEFT JOIN modules m ON m.id = t.module_id WHERE {where} "
        "GROUP BY m.id ORDER BY m.sort_order", [dd.today().isoformat()] + params,
    ).fetchall()


def summary_by_staff(f):
    where, params = where_clause(f)
    return get_db().execute(
        f"SELECT COALESCE(u.name, 'Not assigned') AS name, {COUNTS_SQL} "
        f"FROM tasks t LEFT JOIN users u ON u.id = t.assigned_to WHERE {where} "
        "GROUP BY t.assigned_to ORDER BY u.name IS NULL, u.name COLLATE NOCASE", [dd.today().isoformat()] + params,
    ).fetchall()


def totals(rows):
    keys = ("total", "open_count", "overdue", "done", "on_time", "late")
    return {k: sum(r[k] for r in rows) for k in keys}


# ============================================================================
# Excel helpers
# ============================================================================

def to_date(text):
    """'2026-12-11' or '2026-12-11 10:00:00' -> a real date, so Excel can sort and filter it."""
    return date.fromisoformat(text[:10]) if text else None


def write_sheet(ws, headers, rows, widths, date_columns=()):
    """Coloured header row, frozen at the top, with filter buttons and Excel dates."""
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
    for row in rows:
        ws.append(list(row))
    for col_index, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=1, column=col_index).column_letter].width = width
    for col_index in date_columns:
        for (cell,) in ws.iter_rows(min_row=2, min_col=col_index, max_col=col_index):
            cell.number_format = DATE_FORMAT
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def summary_rows(rows):
    return [(r["name"], r["total"], r["open_count"], r["overdue"], r["done"], r["on_time"], r["late"]) for r in rows]


SUMMARY_HEADERS = ["Name", "Total", "Open", "Overdue", "Filed / closed", "On time", "Late"]


def download(wb, name, what):
    """Send the workbook and record the download in the activity log."""
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    audit("export", None, None, f"Downloaded {what}", commit=True)
    return send_file(buffer, as_attachment=True, mimetype=XLSX,
                     download_name=f"{name}-{dd.today().isoformat()}.xlsx")


# ============================================================================
# Pages
# ============================================================================

@bp.get("")
@roles_required(*REPORT_ROLES)
def reports_page():
    f = read_filters(request.args)
    boxes, people = summary_by_box(f), summary_by_staff(f)
    return render_template("reports/index.html", f=f, boxes=boxes, people=people, total=totals(boxes),
                           modules=enabled_modules(), users=assignable_users(), statuses=STATUSES,
                           links={k: val for k, val in f.items() if val})


@bp.get("/tasks.xlsx")
@roles_required(*REPORT_ROLES)
def tasks_excel():
    f = read_filters(request.args)
    where, params = where_clause(f)
    today = dd.today().isoformat()
    tasks = get_db().execute(
        f"SELECT t.*, {DUE} AS due, c.name AS client_name, c.pan, c.gstin, m.name AS module_name, "
        "u.name AS staff_name FROM tasks t LEFT JOIN clients c ON c.id = t.client_id "
        "LEFT JOIN modules m ON m.id = t.module_id LEFT JOIN users u ON u.id = t.assigned_to "
        f"WHERE {where} ORDER BY due, c.name COLLATE NOCASE", params,
    ).fetchall()

    wb = Workbook()
    ws = wb.active
    ws.title = "Tasks"
    rows = [(t["client_name"] or "Internal", t["pan"], t["gstin"], t["module_name"], t["title"], t["period"],
             to_date(t["original_due"]), to_date(t["revised_due"]), to_date(t["due"]), t["status"],
             "Yes" if t["status"] not in ("Filed", "Closed") and t["due"] < today else "No",
             t["staff_name"] or "Not assigned", to_date(t["completed_at"]), t["remarks"]) for t in tasks]
    write_sheet(ws, ["Client", "PAN", "GSTIN", "Box", "Task", "Period", "Original due", "Revised due",
                     "Due date used", "Status", "Overdue", "Assigned to", "Filed / closed on", "Remarks"],
                rows, (30, 13, 18, 18, 44, 12, 13, 13, 14, 14, 9, 18, 15, 40), date_columns=(7, 8, 9, 13))
    write_sheet(wb.create_sheet("By box"), SUMMARY_HEADERS, summary_rows(summary_by_box(f)), (26, 9, 9, 10, 14, 10, 8))
    write_sheet(wb.create_sheet("By staff"), SUMMARY_HEADERS, summary_rows(summary_by_staff(f)), (26, 9, 9, 10, 14, 10, 8))
    return download(wb, "tasks-report", f"tasks report ({len(rows)} tasks, due {f['start']} to {f['end']})")


@bp.get("/notices.xlsx")
@roles_required(*REPORT_ROLES)
def notices_excel():
    notices = get_db().execute(f"{NOTICE_SELECT} ORDER BY n.status = 'Closed', n.reply_due").fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "Notices"
    rows = [(n["client_name"], n["pan"], n["gstin"], NOTICE_TYPES[n["module"]], n["reference_no"], n["section"],
             to_date(n["date_received"]), to_date(n["reply_due"]), to_date(n["hearing_date"]), n["status"],
             n["staff_name"] or "Not assigned", n["remarks"]) for n in notices]
    write_sheet(ws, ["Client", "PAN", "GSTIN", "Type", "Reference no.", "Section", "Received", "Reply due",
                     "Hearing", "Status", "Handled by", "Remarks"],
                rows, (30, 13, 18, 18, 22, 16, 13, 13, 13, 12, 18, 40), date_columns=(7, 8, 9))
    return download(wb, "notices-register", f"notices register ({len(rows)} notices)")


@bp.get("/clients.xlsx")
@roles_required(*REPORT_ROLES)
def clients_excel():
    db = get_db()
    clients = db.execute(
        "SELECT c.*, u.name AS staff_name, "
        "(SELECT GROUP_CONCAT(r.name, ', ') FROM client_compliances cc JOIN compliance_rules r ON r.id = cc.rule_id "
        " WHERE cc.client_id = c.id) AS compliances "
        "FROM clients c LEFT JOIN users u ON u.id = c.assigned_user_id ORDER BY c.name COLLATE NOCASE"
    ).fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "Clients"
    rows = [(c["name"], c["type"], c["pan"], c["gstin"], c["email"], c["mobile"], c["contact_person"],
             c["staff_name"] or "Not assigned", "Active" if c["active"] else "Inactive", c["compliances"],
             to_date(c["created_at"])) for c in clients]
    write_sheet(ws, ["Client", "Type", "PAN", "GSTIN", "Email", "Mobile", "Contact person", "Assigned to",
                     "Status", "Compliances", "Added on"],
                rows, (32, 11, 13, 18, 30, 15, 20, 18, 9, 70, 12), date_columns=(11,))
    return download(wb, "clients", f"client list ({len(rows)} clients)")
