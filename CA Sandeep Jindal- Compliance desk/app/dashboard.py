"""Dashboard (CLAUDE.md section 8, item 4), Compliance calendar (item 7), and the sidebar menu.

Every number on the dashboard links to the Tasks screen with matching filters, so anyone can
check a count by clicking it. The words open / overdue / this week are defined in tasks.py.
Staff see only their own tasks; Admin, Manager and Partner see the whole firm.
"""
import calendar
from collections import namedtuple
from datetime import date, datetime

from flask import Blueprint, g, render_template, request

from . import duedates as dd
from .auth import ALL_ROLES, roles_required
from .db import get_db, get_setting
from .tasks import (ACTIVE_SQL, DUE, OPEN_SQL, TASK_SELECT, UPCOMING_SQL, WORK_ROLES, assignable_users,
                    enabled_modules, month_end, quarter_end, scope, week_end)

bp = Blueprint("pages", __name__)

# Who may open which page (CLAUDE.md section 5).
REPORT_ROLES = ("admin", "manager", "partner")      # read-only reporting
ADMIN_ONLY = ("admin",)

NavItem = namedtuple("NavItem", "endpoint label url roles")

# The sidebar menu, in display order. Each person only sees items their role allows
# (and every page also checks the role itself, so typing an address does not get round it).
NAV_ITEMS = [
    NavItem("pages.dashboard", "Dashboard", "/", ALL_ROLES),
    NavItem("clients.clients_list", "Clients", "/clients", WORK_ROLES),
    NavItem("pages.calendar", "Compliance calendar", "/calendar", WORK_ROLES),
    NavItem("tasks.tasks_list", "Tasks", "/tasks", WORK_ROLES),
    NavItem("email.compose", "Email to client", "/email", WORK_ROLES),
    NavItem("notices.notices_list", "Notices", "/notices", WORK_ROLES),
    NavItem("reports.reports_page", "Reports", "/reports", REPORT_ROLES),
    NavItem("admin.settings_home", "Settings", "/settings", ADMIN_ONLY),
]

NEXT_7_ROWS = 8          # rows in the "Due in the next 7 days" table
GROUP_AT = 3             # this many identical deadlines are shown as one row
WORKLOAD_PEOPLE = 10
CALENDAR_CHIPS = 3       # deadlines listed per day on the calendar page
# Bar colours for the workload panel (module colours, so they match the boxes).
BAR_COLOURS = ["#0F766E", "#1D4ED8", "#7E22CE", "#C2410C", "#BE185D", "#047857", "#B91C1C"]


def visible_nav_items(role):
    """The menu items this role is allowed to open."""
    return [item for item in NAV_ITEMS if role in item.roles]


def _greeting(hour):
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


def _scope():
    return scope(g.user)


# ============================================================================
# Dashboard pieces
# ============================================================================

def module_boxes(today):
    """One row per switched-on box: ACTIVE work (due this month, overdue or started), due this week,
    overdue, and how many are UPCOMING (due later this quarter). Later deadlines are not counted."""
    condition, params = _scope()
    t, w = today.isoformat(), week_end(today).isoformat()
    m_end, q_end = month_end(today), quarter_end(today)
    return get_db().execute(
        "SELECT m.id, m.code, m.name, m.colour, m.text_colour, "
        f"COUNT(CASE WHEN {ACTIVE_SQL} THEN 1 END) AS open_count, "
        f"COUNT(CASE WHEN {OPEN_SQL} AND {DUE} BETWEEN ? AND ? THEN 1 END) AS week_count, "
        f"COUNT(CASE WHEN {OPEN_SQL} AND {DUE} < ? THEN 1 END) AS overdue_count, "
        f"COUNT(CASE WHEN {UPCOMING_SQL} THEN 1 END) AS upcoming_count "
        f"FROM modules m LEFT JOIN tasks t ON t.module_id = m.id AND {condition} "
        "WHERE m.enabled = 1 GROUP BY m.id ORDER BY m.sort_order",
        [m_end, t, w, t, m_end, q_end] + params,
    ).fetchall()


def status_strip(today):
    """The four numbers under the boxes."""
    condition, params = _scope()
    row = get_db().execute(
        "SELECT "
        "COUNT(CASE WHEN t.status IN ('Filed', 'Closed') AND substr(t.completed_at, 1, 7) = ? THEN 1 END) AS filed, "
        "COUNT(CASE WHEN t.status = 'In progress' THEN 1 END) AS in_progress, "
        "COUNT(CASE WHEN t.status = 'Awaiting data' THEN 1 END) AS awaiting, "
        f"COUNT(CASE WHEN {OPEN_SQL} AND {DUE} < ? THEN 1 END) AS overdue, "
        f"COUNT(CASE WHEN {OPEN_SQL} AND {DUE} BETWEEN ? AND ? THEN 1 END) AS this_week "
        f"FROM tasks t WHERE {condition}",
        [today.strftime("%Y-%m"), today.isoformat(), today.isoformat(), week_end(today).isoformat()] + params,
    ).fetchone()
    return dict(row)


def next_seven_days(today):
    """Overdue tasks first, then those due in the next 7 days. 3+ clients with the same
    compliance, period and date are shown as one row (e.g. '22 clients')."""
    condition, params = _scope()
    tasks = get_db().execute(
        f"{TASK_SELECT} WHERE {condition} AND {OPEN_SQL} AND {DUE} <= ? "
        "ORDER BY due, c.name COLLATE NOCASE, t.id",
        params + [week_end(today).isoformat()],
    ).fetchall()

    # Same compliance + period + due date = one group. One-off tasks (no rule) are always alone.
    groups = {}
    for task in tasks:
        key = (task["rule_id"], task["period"], task["due"]) if task["rule_id"] else ("one-off", task["id"], None)
        groups.setdefault(key, []).append(task)

    rows = []
    for members in groups.values():
        first = members[0]
        rule_name, _, period_label = first["title"].partition(" – ")
        row = {"task": first, "rule_name": rule_name, "period_label": period_label, "count": len(members),
               "due": first["due"], "grouped": len(members) >= GROUP_AT}
        if row["grouped"]:
            staff = {m["staff_name"] for m in members}
            statuses = {m["status"] for m in members}
            row.update(rule_id=first["rule_id"], period=first["period"],
                       staff_name=staff.pop() if len(staff) == 1 else "Several",
                       status=statuses.pop() if len(statuses) == 1 else "Mixed")
            rows.append(row)
        else:
            for m in members:                        # 1-2 tasks: show each one
                name, _, label = m["title"].partition(" – ")
                rows.append({"task": m, "rule_name": name, "period_label": label, "count": 1,
                             "due": m["due"], "grouped": False, "staff_name": m["staff_name"],
                             "status": m["status"]})
    return rows[:NEXT_7_ROWS], len(rows)


def month_marks(year, month, open_only=True, module_id=None, staff_id=None):
    """{date text: [(colour, text colour, box name, count), ...]} for a month's deadlines."""
    condition, params = _scope()
    first, last = date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    where = [condition, f"{DUE} BETWEEN ? AND ?"]
    params = params + [first.isoformat(), last.isoformat()]
    if open_only:
        where.append(OPEN_SQL)
    if module_id:
        where.append("t.module_id = ?")
        params.append(module_id)
    if staff_id:
        where.append("t.assigned_to = ?")
        params.append(staff_id)
    rows = get_db().execute(
        f"SELECT {DUE} AS due, COALESCE(m.colour, '#55527A') AS colour, COALESCE(m.text_colour, '#FFFFFF') AS text_colour, "
        f"COALESCE(m.name, 'Other') AS module_name, COUNT(*) AS n FROM tasks t LEFT JOIN modules m ON m.id = t.module_id "
        f"WHERE {' AND '.join(where)} GROUP BY due, m.id ORDER BY due, n DESC",
        params,
    ).fetchall()
    marks = {}
    for r in rows:
        marks.setdefault(r["due"], []).append(r)
    return marks


def month_weeks(year, month):
    """Weeks of the month, Monday first, as lists of dates (days of nearby months included)."""
    return calendar.Calendar(firstweekday=0).monthdatescalendar(year, month)


def special_tasks():
    """Open special tasks, with who assigned them (e.g. 'Asha → Neha') and the WhatsApp status."""
    condition, params = _scope()
    return get_db().execute(
        f"SELECT t.*, {DUE} AS due, u.name AS staff_name, cb.name AS created_by_name, c.name AS client_name "
        "FROM tasks t LEFT JOIN users u ON u.id = t.assigned_to LEFT JOIN users cb ON cb.id = t.created_by "
        f"LEFT JOIN clients c ON c.id = t.client_id WHERE {condition} AND t.is_special = 1 AND {OPEN_SQL} "
        "ORDER BY due LIMIT 5", params
    ).fetchall()


def workload():
    """Active (live) tasks per person - not the whole year's - (not shown to staff).
    Includes a 'Not assigned' line if any."""
    cutoff = month_end()
    rows = get_db().execute(
        f"SELECT u.id, u.name, COUNT(t.id) AS n FROM users u "
        f"LEFT JOIN tasks t ON t.assigned_to = u.id AND {ACTIVE_SQL} "
        "WHERE u.active = 1 AND u.role != 'partner' GROUP BY u.id ORDER BY n DESC, u.name LIMIT ?",
        (cutoff, WORKLOAD_PEOPLE),
    ).fetchall()
    people = [dict(r) for r in rows]
    unassigned = get_db().execute(f"SELECT COUNT(*) FROM tasks t WHERE {ACTIVE_SQL} AND t.assigned_to IS NULL",
                                  (cutoff,)).fetchone()[0]
    if unassigned:
        people.append({"id": "none", "name": "Not assigned", "n": unassigned})
    biggest = max([p["n"] for p in people] + [1])
    for i, p in enumerate(people):
        p["percent"] = round(100 * p["n"] / biggest)
        p["colour"] = BAR_COLOURS[i % len(BAR_COLOURS)]
    return people


# ============================================================================
# Pages
# ============================================================================

@bp.route("/")
@roles_required(*ALL_ROLES)
def dashboard():
    today = dd.today()
    now = datetime.now()
    strip = status_strip(today)
    rows, row_count = next_seven_days(today)
    marks = month_marks(today.year, today.month)
    legend = {}
    for day_marks in marks.values():
        for m in day_marks:
            legend[m["module_name"]] = m["colour"]
    return render_template(
        "dashboard.html",
        greeting=f"{_greeting(now.hour)}, {g.user['name'].split()[0]}",
        today=today, today_text=f"{today:%A}, {today.day} {today:%B %Y}",
        boxes=module_boxes(today), strip=strip, rows=rows, more_rows=row_count > len(rows),
        weeks=month_weeks(today.year, today.month), marks=marks, legend=legend,
        specials=special_tasks(), people=workload() if g.user["role"] != "staff" else [],
        can_open_tasks=g.user["role"] in WORK_ROLES, can_manage=g.user["role"] in ("admin", "manager"),
        is_admin=g.user["role"] == "admin", month=today.strftime("%Y-%m"), week_end=week_end(today),
        show_revised=get_setting("show_revised_dates", "1") == "1",
    )


@bp.get("/calendar", endpoint="calendar")
@roles_required(*WORK_ROLES)
def calendar_page():
    """The CURRENT month's deadlines, filtered by box and (for Admin/Manager) by staff.
    Only this month is shown (no browsing ahead); it moves to the new month by itself on the 1st."""
    today = dd.today()
    shown = today.replace(day=1)
    module = request.args.get("module", "")
    staff = request.args.get("staff", "") if g.user["role"] != "staff" else ""

    condition, params = _scope()
    first = shown.replace(day=1)
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    where = [condition, f"{DUE} BETWEEN ? AND ?"]
    params = params + [first.isoformat(), last.isoformat()]
    if module.isdigit():
        where.append("t.module_id = ?")
        params.append(int(module))
    if staff.isdigit():
        where.append("t.assigned_to = ?")
        params.append(int(staff))
    tasks = get_db().execute(
        f"{TASK_SELECT} WHERE {' AND '.join(where)} ORDER BY due, m.sort_order, c.name COLLATE NOCASE", params
    ).fetchall()
    by_day = {}
    for t in tasks:
        by_day.setdefault(t["due"], []).append(t)

    return render_template(
        "calendar.html", weeks=month_weeks(first.year, first.month), shown=first, by_day=by_day,
        today=today, modules=enabled_modules(),
        users=assignable_users(), module=module, staff=staff, chips=CALENDAR_CHIPS,
        total=len(tasks), open_total=sum(1 for t in tasks if t["status"] not in ("Filed", "Closed")),
    )
