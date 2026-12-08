"""Tasks screen (CLAUDE.md section 8, item 8): filters, status updates, remarks, bulk change, new task.

Words used everywhere (dashboard, calendar and this screen):
- Open      = status Pending, Awaiting data or In progress (i.e. not yet filed or closed).
- Due date  = the revised date if there is one, otherwise the original date.
- Active    = the live work: due THIS CALENDAR MONTH (or overdue), or already started
              (Awaiting data / In progress). Dashboard boxes and the Tasks screen show Active by default.
- Upcoming  = Pending and due later in the CURRENT QUARTER (Apr–Jun, Jul–Sep, Oct–Dec, Jan–Mar).
- Later     = Pending and due after this quarter: not shown on the dashboard or in the default
              Tasks list (only under "All not filed"). The whole year's deadlines exist from day one,
              but they come into view on the 1st of their quarter and become live on the 1st of their month.
- Overdue   = open, and the due date is before today.
- This week = due from today up to 6 days ahead.

Staff see and update only tasks assigned to them. Admin and Manager see everything and can
reassign and create tasks. Partners (view only) use the dashboard and reports instead.
"""
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import _safe_next, roles_required
from .db import get_db, get_setting
from .notices import advance_from_task

bp = Blueprint("tasks", __name__, url_prefix="/tasks")

STATUSES = ["Pending", "Awaiting data", "In progress", "Filed", "Closed"]
DONE_STATUSES = ("Filed", "Closed")
WORK_ROLES = ("admin", "manager", "staff")
MANAGE_ROLES = ("admin", "manager")
PER_PAGE = 50

# The effective due date, as an SQL expression (a fixed piece of text, never user input).
DUE = "COALESCE(t.revised_due, t.original_due)"
OPEN_SQL = "t.status IN ('Pending', 'Awaiting data', 'In progress')"
# ACTIVE_SQL needs one '?' (the last day of this month);
# UPCOMING_SQL needs two (the last day of this month, then the last day of this quarter).
ACTIVE_SQL = f"(t.status IN ('Awaiting data', 'In progress') OR (t.status = 'Pending' AND {DUE} <= ?))"
UPCOMING_SQL = f"(t.status = 'Pending' AND {DUE} > ? AND {DUE} <= ?)"


def month_end(today=None):
    """Last day of the current calendar month: Pending tasks due up to here are Active."""
    today = today or dd.today()
    return dd.safe_date(today.year, today.month, 31).isoformat()


def quarter_end(today=None):
    """Last day of the current quarter (Jun, Sep, Dec or Mar): Pending tasks due after this month
    but up to here are Upcoming; anything after it is Later (not shown yet)."""
    today = today or dd.today()
    last_month = ((today.month - 1) // 3 + 1) * 3
    return dd.safe_date(today.year, last_month, 31).isoformat()


def scope(user):
    """Which tasks this person may see: (SQL condition, parameters)."""
    if user["role"] == "staff":
        return "t.assigned_to = ?", [user["id"]]
    return "1 = 1", []


def week_end(today):
    return today + timedelta(days=6)


# ============================================================================
# Filters (shared by the list and by every dashboard link)
# ============================================================================

FILTER_KEYS = ["status", "module", "staff", "month", "date", "q", "overdue", "week", "filed", "rule", "period", "special"]


def build_filters(args, user):
    """Turn the address-bar filters into an SQL WHERE clause. Returns (where, params, filters)."""
    f = {k: v.clean(args.get(k)) for k in FILTER_KEYS}
    f["status"] = f["status"] or "active"
    today = dd.today()
    where, params = [], []

    condition, scope_params = scope(user)
    where.append(condition)
    params += scope_params

    if f["status"] == "active":                    # the default: live work only
        where.append(ACTIVE_SQL)
        params.append(month_end(today))
    elif f["status"] == "upcoming":
        where.append(UPCOMING_SQL)
        params += [month_end(today), quarter_end(today)]
    elif f["status"] == "open":
        where.append(OPEN_SQL)
    elif f["status"] in STATUSES:
        where.append("t.status = ?")
        params.append(f["status"])
    elif f["status"] != "all":
        f["status"] = "all"

    if f["module"].isdigit():
        where.append("t.module_id = ?")
        params.append(int(f["module"]))
    if user["role"] != "staff":
        if f["staff"] == "none":
            where.append("t.assigned_to IS NULL")
        elif f["staff"].isdigit():
            where.append("t.assigned_to = ?")
            params.append(int(f["staff"]))
    if len(f["month"]) == 7:                                  # e.g. 2026-12
        where.append(f"substr({DUE}, 1, 7) = ?")
        params.append(f["month"])
    if len(f["date"]) == 10:                                  # e.g. 2026-12-20
        where.append(f"{DUE} = ?")
        params.append(f["date"])
    if f["q"]:
        where.append("(c.name LIKE ? OR t.title LIKE ?)")
        params += [f"%{f['q']}%"] * 2
    if f["overdue"] == "1":
        where.append(f"{OPEN_SQL} AND {DUE} < ?")
        params.append(today.isoformat())
    if f["week"] == "1":
        where.append(f"{DUE} BETWEEN ? AND ?")
        params += [today.isoformat(), week_end(today).isoformat()]
    if len(f["filed"]) == 7:                                  # filed/closed in that month
        where.append("t.status IN ('Filed', 'Closed') AND substr(t.completed_at, 1, 7) = ?")
        params.append(f["filed"])
    if f["rule"].isdigit():
        where.append("t.rule_id = ?")
        params.append(int(f["rule"]))
    if f["period"]:
        where.append("t.period = ?")
        params.append(f["period"])
    if f["special"] == "1":
        where.append("t.is_special = 1")
    return " AND ".join(where), params, f


TASK_SELECT = (
    f"SELECT t.*, {DUE} AS due, c.name AS client_name, c.email AS client_email, u.name AS staff_name, "
    "m.name AS module_name, m.colour, m.text_colour FROM tasks t "
    "LEFT JOIN clients c ON c.id = t.client_id LEFT JOIN users u ON u.id = t.assigned_to "
    "LEFT JOIN modules m ON m.id = t.module_id"
)
TASK_FROM = ("FROM tasks t LEFT JOIN clients c ON c.id = t.client_id "
             "LEFT JOIN users u ON u.id = t.assigned_to LEFT JOIN modules m ON m.id = t.module_id")


def filter_links(filters):
    """Only the filters that are set - for building page links."""
    return {k: val for k, val in filters.items() if val}


# ============================================================================
# Look-ups
# ============================================================================

def assignable_users():
    return get_db().execute(
        "SELECT id, name FROM users WHERE active = 1 AND role != 'partner' ORDER BY name COLLATE NOCASE"
    ).fetchall()


def enabled_modules():
    return get_db().execute("SELECT * FROM modules WHERE enabled = 1 ORDER BY sort_order").fetchall()


def get_task_or_404(task_id):
    task = get_db().execute(f"{TASK_SELECT} WHERE t.id = ?", (task_id,)).fetchone()
    if task is None or (g.user["role"] == "staff" and task["assigned_to"] != g.user["id"]):
        abort(404)
    return task


# ============================================================================
# Changing tasks
# ============================================================================

def _now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def change_status(db, task, new_status):
    """Set a new status. Filed/Closed records today's date (for 'Filed this month');
    reopening clears it. Returns True if something changed."""
    if new_status not in STATUSES or new_status == task["status"]:
        return False
    if new_status in DONE_STATUSES:
        completed_at = task["completed_at"] if task["status"] in DONE_STATUSES else _now_text()
    else:
        completed_at = None
    db.execute("UPDATE tasks SET status = ?, completed_at = ?, updated_at = ? WHERE id = ?",
               (new_status, completed_at, _now_text(), task["id"]))
    audit("update", "tasks", task["id"], f"{task['title']}: status {task['status']} -> {new_status}")
    # If this is a notice's task, filing the reply moves the notice on (to its hearing, or closed).
    advance_from_task(db, task["id"], new_status)
    return True


def change_due_date(db, task, new_due):
    """A different due date for ONE task (e.g. a company whose AGM is not on 30 September).
    The standard date is kept as 'original'; the new one is stored as the revised date, so the
    screens show Original -> Revised. Choosing the original date again removes the revision.
    Returns an error message, or None when done."""
    try:
        datetime.strptime(new_due, "%Y-%m-%d")
    except ValueError:
        return "The new due date is not a valid date."
    if task["original_due"] is None:
        return "This task has no due date to change."
    revised = None if new_due == task["original_due"] else new_due
    db.execute("UPDATE tasks SET revised_due = ?, updated_at = ? WHERE id = ?", (revised, _now_text(), task["id"]))
    audit("update", "tasks", task["id"], f"{task['title']}: due date {task['due']} -> {new_due} (this task only)")
    return None


def _back(default):
    """Return to the page the person came from (only pages of this site)."""
    return redirect(_safe_next(request.form.get("next")) or default)


# ============================================================================
# Pages
# ============================================================================

@bp.get("")
@roles_required(*WORK_ROLES)
def tasks_list():
    where, params, filters = build_filters(request.args, g.user)
    page_text = request.args.get("page", "1")
    page = int(page_text) if page_text.isdigit() and int(page_text) > 0 else 1
    db = get_db()
    total = db.execute(f"SELECT COUNT(*) {TASK_FROM} WHERE {where}", params).fetchone()[0]
    pages = max(1, -(-total // PER_PAGE))
    page = min(page, pages)
    tasks = db.execute(
        f"{TASK_SELECT} WHERE {where} ORDER BY due, c.name COLLATE NOCASE, t.id LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()
    return render_template(
        "tasks/list.html", tasks=tasks, total=total, page=page, pages=pages, filters=filters,
        links=filter_links(filters), statuses=STATUSES, modules=enabled_modules(), users=assignable_users(),
        today=dd.today().isoformat(), can_manage=g.user["role"] in MANAGE_ROLES,
        show_revised=get_setting("show_revised_dates", "1") == "1", here=request.full_path,
    )


@bp.route("/<int:task_id>", methods=["GET", "POST"])
@roles_required(*WORK_ROLES)
def task_detail(task_id):
    task = get_task_or_404(task_id)
    can_manage = g.user["role"] in MANAGE_ROLES
    if request.method == "POST":
        db = get_db()
        changed = change_status(db, task, request.form.get("status", task["status"]))

        remarks = v.clean(request.form.get("remarks"))
        if remarks != (task["remarks"] or ""):
            db.execute("UPDATE tasks SET remarks = ?, updated_at = ? WHERE id = ?",
                       (remarks or None, _now_text(), task_id))
            audit("update", "tasks", task_id, f"{task['title']}: remarks changed")
            changed = True

        assignee = request.form.get("assigned_to", "")
        if can_manage and assignee != str(task["assigned_to"] or ""):
            valid = {str(u["id"]) for u in assignable_users()} | {""}
            if assignee in valid:
                db.execute("UPDATE tasks SET assigned_to = ?, updated_at = ? WHERE id = ?",
                           (int(assignee) if assignee else None, _now_text(), task_id))
                audit("update", "tasks", task_id, f"{task['title']}: reassigned")
                changed = True

        new_due = v.clean(request.form.get("due_date"))
        if can_manage and new_due and new_due != task["due"]:
            problem = change_due_date(db, task, new_due)
            if problem:
                flash(problem, "error")
            else:
                changed = True

        db.commit()
        flash("Task updated." if changed else "Nothing changed.", "success" if changed else "info")
        return redirect(url_for(".task_detail", task_id=task_id, next=request.form.get("next", "")))

    history = get_db().execute(
        "SELECT a.*, u.name AS user_name FROM audit_log a LEFT JOIN users u ON u.id = a.user_id "
        "WHERE a.table_name = 'tasks' AND a.record_id = ? ORDER BY a.id DESC", (task_id,)
    ).fetchall()
    return render_template(
        "tasks/detail.html", task=task, statuses=STATUSES, users=assignable_users(), can_manage=can_manage,
        history=history, today=dd.today().isoformat(), back=_safe_next(request.args.get("next")),
        show_revised=get_setting("show_revised_dates", "1") == "1",
    )


@bp.post("/<int:task_id>/status")
@roles_required(*WORK_ROLES)
def task_status(task_id):
    """Quick status change from the list (the dropdown on each row)."""
    task = get_task_or_404(task_id)
    db = get_db()
    if change_status(db, task, request.form.get("status", "")):
        db.commit()
        flash(f"'{task['title']}' is now {request.form['status']}.", "success")
    return _back(url_for(".tasks_list"))


@bp.post("/bulk")
@roles_required(*WORK_ROLES)
def tasks_bulk():
    """Change the status of all ticked tasks at once."""
    new_status = request.form.get("status", "")
    ids = [int(i) for i in request.form.getlist("task_ids") if i.isdigit()]
    if new_status not in STATUSES or not ids:
        flash("Tick at least one task and choose a status.", "error")
        return _back(url_for(".tasks_list"))
    db = get_db()
    changed = 0
    for task_id in ids:
        task = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if task is None or (g.user["role"] == "staff" and task["assigned_to"] != g.user["id"]):
            continue                                    # quietly skip tasks this person cannot change
        changed += change_status(db, task, new_status)
    db.commit()
    flash(f"{changed} task{'' if changed == 1 else 's'} changed to {new_status}.", "success")
    return _back(url_for(".tasks_list"))


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def task_new():
    """A one-off task, e.g. 'Bank reconciliation – Demo Alpha Traders'."""
    db = get_db()
    clients = db.execute("SELECT id, name, assigned_user_id FROM clients WHERE active = 1 "
                         "ORDER BY name COLLATE NOCASE").fetchall()
    data = {"title": "", "client_id": request.args.get("client_id", ""), "module_id": "", "due": "",
            "assigned_to": "", "remarks": ""}
    errors = []
    if request.method == "POST":
        data = {k: v.clean(request.form.get(k)) for k in data}
        client_ids = {str(c["id"]) for c in clients}
        if not data["title"]:
            errors.append("Enter what needs to be done.")
        if data["client_id"] and data["client_id"] not in client_ids:
            errors.append("Choose a client from the list.")
        if data["module_id"] and data["module_id"] not in {str(m["id"]) for m in enabled_modules()}:
            errors.append("Choose a box from the list.")
        if data["assigned_to"] and data["assigned_to"] not in {str(u["id"]) for u in assignable_users()}:
            errors.append("Choose who should do it.")
        try:
            datetime.strptime(data["due"], "%Y-%m-%d")
        except ValueError:
            errors.append("Enter the due date.")
        if not errors:
            cursor = db.execute(
                "INSERT INTO tasks (client_id, module_id, title, original_due, assigned_to, created_by, status, remarks) "
                "VALUES (?, ?, ?, ?, ?, ?, 'Pending', ?)",
                (int(data["client_id"]) if data["client_id"] else None,
                 int(data["module_id"]) if data["module_id"] else None, data["title"], data["due"],
                 int(data["assigned_to"]) if data["assigned_to"] else None, g.user["id"], data["remarks"] or None),
            )
            audit("create", "tasks", cursor.lastrowid, f"New task '{data['title']}' due {data['due']}")
            db.commit()
            flash(f"Task '{data['title']}' created.", "success")
            return redirect(url_for(".task_detail", task_id=cursor.lastrowid))
    return render_template("tasks/new.html", data=data, errors=errors, clients=clients,
                           modules=enabled_modules(), users=assignable_users())
