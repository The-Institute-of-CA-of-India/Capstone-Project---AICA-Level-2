"""Notices register (CLAUDE.md section 8, item 10): GST and Income-tax notices with reply and hearing dates.

Every notice has ONE linked task that always points at the next date needing action:
  Open                        -> "Reply to GST notice ... " due on the reply date
                                 (or "Hearing – ..." if only a hearing date is known)
  Reply filed + hearing date  -> "Hearing – ..." due on the hearing date
  Reply filed, no hearing     -> task marked Filed
  Closed                      -> task marked Closed
The task sits in the 'GST notices' or 'Income tax notices' box, so the dashboard, calendar and
staff task lists show notices automatically. When staff mark the task Filed on the Tasks screen,
the notice moves on by itself (see advance_from_task).

Who can do what: Admin / Manager add and edit. Staff see notices of their own clients (read-only)
and work through the linked task. Partners use dashboards and reports.
The section is free text only - it is never used in any calculation (CLAUDE.md section 7).
"""
from datetime import date, datetime

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db

bp = Blueprint("notices", __name__, url_prefix="/notices")

NOTICE_STATUSES = ["Open", "Reply filed", "Closed"]
NOTICE_TYPES = {"GST": "GST notice", "IT": "Income-tax notice"}
MODULE_FOR_TYPE = {"GST": "gst_notices", "IT": "it_notices"}
WORK_ROLES = ("admin", "manager", "staff")
MANAGE_ROLES = ("admin", "manager")
FIELDS = ["client_id", "module", "reference_no", "section", "date_received", "reply_due",
          "hearing_date", "assigned_to", "status", "remarks"]
DATE_FIELDS = ("date_received", "reply_due", "hearing_date")


def _now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ============================================================================
# The linked task
# ============================================================================

def task_plan(notice, client_name):
    """What the linked task should look like now: (title, due date, forced status or None)."""
    label = NOTICE_TYPES[notice["module"]] + (f" {notice['reference_no']}" if notice["reference_no"] else "")
    reply_step = (f"Reply to {label} – {client_name}", notice["reply_due"])
    hearing_step = (f"Hearing – {label} – {client_name}", notice["hearing_date"])

    if notice["status"] == "Open":
        title, due = reply_step if notice["reply_due"] else hearing_step
        return title, due, None
    if notice["status"] == "Reply filed":
        if notice["hearing_date"]:
            return hearing_step[0], hearing_step[1], None
        return reply_step[0], notice["reply_due"] or notice["hearing_date"], "Filed"
    return reply_step[0] if notice["reply_due"] else hearing_step[0], \
        notice["reply_due"] or notice["hearing_date"], "Closed"


def sync_notice_task(db, notice_id, assigned_to, created_by=None):
    """Create or update the notice's task so it matches the notice. The caller commits."""
    notice = db.execute(
        "SELECT n.*, c.name AS client_name FROM notices n JOIN clients c ON c.id = n.client_id WHERE n.id = ?",
        (notice_id,)
    ).fetchone()
    title, due, forced = task_plan(notice, notice["client_name"])
    module_id = db.execute("SELECT id FROM modules WHERE code = ?",
                           (MODULE_FOR_TYPE[notice["module"]],)).fetchone()["id"]
    task = db.execute("SELECT * FROM tasks WHERE id = ?", (notice["task_id"],)).fetchone() \
        if notice["task_id"] else None

    # Status: forced by the notice (Filed/Closed), otherwise keep the task's own open status
    # (e.g. "In progress"), reopening it as Pending if it had been finished.
    if forced:
        status = forced
    elif task and task["status"] in dd.OPEN_STATUSES:
        status = task["status"]
    else:
        status = "Pending"
    done = status in ("Filed", "Closed")
    completed_at = ((task["completed_at"] if task and task["completed_at"] else _now_text()) if done else None)

    if task is None:
        cursor = db.execute(
            "INSERT INTO tasks (client_id, module_id, title, original_due, assigned_to, created_by, status, completed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (notice["client_id"], module_id, title, due, assigned_to, created_by, status, completed_at),
        )
        db.execute("UPDATE notices SET task_id = ? WHERE id = ?", (cursor.lastrowid, notice_id))
    else:
        db.execute(
            "UPDATE tasks SET client_id = ?, module_id = ?, title = ?, original_due = ?, revised_due = NULL, "
            "assigned_to = ?, status = ?, completed_at = ?, updated_at = ? WHERE id = ?",
            (notice["client_id"], module_id, title, due, assigned_to, status, completed_at, _now_text(), task["id"]),
        )


def advance_from_task(db, task_id, new_task_status):
    """Called when a task's status changes on the Tasks screen. If it is a notice's task:
    filing the reply moves the notice to 'Reply filed' (and on to the hearing, if any);
    finishing the hearing task closes the notice."""
    notice = db.execute("SELECT * FROM notices WHERE task_id = ?", (task_id,)).fetchone()
    if notice is None or new_task_status not in ("Filed", "Closed"):
        return
    if notice["status"] == "Open" and new_task_status == "Filed" and notice["reply_due"]:
        new_status = "Reply filed"
    else:
        new_status = "Closed"
    if new_status == notice["status"]:
        return
    db.execute("UPDATE notices SET status = ? WHERE id = ?", (new_status, notice["id"]))
    audit("update", "notices", notice["id"], f"Notice status {notice['status']} -> {new_status} (from its task)")
    assigned = db.execute("SELECT assigned_to FROM tasks WHERE id = ?", (task_id,)).fetchone()["assigned_to"]
    sync_notice_task(db, notice["id"], assigned)


# ============================================================================
# Look-ups
# ============================================================================

NOTICE_SELECT = (
    "SELECT n.*, c.name AS client_name, c.pan, c.gstin, c.assigned_user_id, t.assigned_to, t.status AS task_status, "
    "COALESCE(t.revised_due, t.original_due) AS next_date, t.title AS task_title, u.name AS staff_name "
    "FROM notices n JOIN clients c ON c.id = n.client_id LEFT JOIN tasks t ON t.id = n.task_id "
    "LEFT JOIN users u ON u.id = t.assigned_to"
)


def scope_sql(user):
    """Staff: notices of their own clients, or whose task is assigned to them."""
    if user["role"] == "staff":
        return "(c.assigned_user_id = ? OR t.assigned_to = ?)", [user["id"], user["id"]]
    return "1 = 1", []


def get_notice_or_404(notice_id):
    condition, params = scope_sql(g.user)
    notice = get_db().execute(f"{NOTICE_SELECT} WHERE n.id = ? AND {condition}", [notice_id] + params).fetchone()
    if notice is None:
        abort(404)
    return notice


def client_notices(client_id):
    """Notices of one client, newest first (for the client page)."""
    return get_db().execute(f"{NOTICE_SELECT} WHERE n.client_id = ? ORDER BY n.status = 'Closed', n.id DESC",
                            (client_id,)).fetchall()


def _clients():
    return get_db().execute("SELECT id, name, assigned_user_id FROM clients WHERE active = 1 "
                            "ORDER BY name COLLATE NOCASE").fetchall()


def _users():
    return get_db().execute("SELECT id, name FROM users WHERE active = 1 AND role != 'partner' "
                            "ORDER BY name COLLATE NOCASE").fetchall()


# ============================================================================
# Form
# ============================================================================

def read_form(form):
    data = {f: v.clean(form.get(f)) for f in FIELDS}
    data["reference_no"] = data["reference_no"].upper() if data["reference_no"] else ""
    return data


def validate(data, current_client_id=None):
    errors = []
    client_ids = {str(c["id"]) for c in _clients()} | ({str(current_client_id)} if current_client_id else set())
    if data["client_id"] not in client_ids:
        errors.append("Choose the client.")
    if data["module"] not in NOTICE_TYPES:
        errors.append("Choose GST or Income-tax.")
    dates = {}
    for field in DATE_FIELDS:
        if data[field]:
            try:
                dates[field] = date.fromisoformat(data[field])
            except ValueError:
                errors.append(f"{field.replace('_', ' ').capitalize()} is not a valid date.")
    if not data["reply_due"] and not data["hearing_date"]:
        errors.append("Enter the reply due date or the hearing date (or both).")
    received = dates.get("date_received")
    for field, label in (("reply_due", "reply due date"), ("hearing_date", "hearing date")):
        if received and dates.get(field) and dates[field] < received:
            errors.append(f"The {label} cannot be before the date the notice was received.")
    if data["assigned_to"] and data["assigned_to"] not in {str(u["id"]) for u in _users()}:
        errors.append("Choose who will handle it.")
    if data["status"] not in NOTICE_STATUSES:
        errors.append("Choose the status.")
    return errors


def _save(db, data, notice_id=None):
    values = (int(data["client_id"]), data["module"], data["reference_no"] or None, data["section"] or None,
              data["date_received"] or None, data["reply_due"] or None, data["hearing_date"] or None,
              data["status"], data["remarks"] or None)
    if notice_id is None:
        cursor = db.execute(
            "INSERT INTO notices (client_id, module, reference_no, section, date_received, reply_due, "
            "hearing_date, status, remarks) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", values)
        return cursor.lastrowid
    db.execute(
        "UPDATE notices SET client_id = ?, module = ?, reference_no = ?, section = ?, date_received = ?, "
        "reply_due = ?, hearing_date = ?, status = ?, remarks = ? WHERE id = ?", values + (notice_id,))
    return notice_id


def _describe(old, new):
    fields = ["module", "reference_no", "section", "date_received", "reply_due", "hearing_date", "status", "remarks"]
    changes = [f"{f.replace('_', ' ')}: {old[f] or '-'} -> {new[f] or '-'}"
               for f in fields if (old[f] or "") != (new[f] or "")]
    return "; ".join(changes) or "no changes"


# ============================================================================
# Pages
# ============================================================================

@bp.get("")
@roles_required(*WORK_ROLES)
def notices_list():
    args = request.args
    kind = args.get("type", "")
    status = args.get("status", "active")
    search = v.clean(args.get("q"))
    overdue = args.get("overdue") == "1"

    condition, params = scope_sql(g.user)
    where = [condition]
    if kind in NOTICE_TYPES:
        where.append("n.module = ?")
        params.append(kind)
    if status == "active":
        where.append("n.status != 'Closed'")
    elif status in NOTICE_STATUSES:
        where.append("n.status = ?")
        params.append(status)
    else:
        status = "all"
    if search:
        where.append("(c.name LIKE ? OR n.reference_no LIKE ? OR n.section LIKE ?)")
        params += [f"%{search}%"] * 3
    if overdue:
        where.append("n.status = 'Open' AND n.reply_due < ?")
        params.append(dd.today().isoformat())

    notices = get_db().execute(
        f"{NOTICE_SELECT} WHERE {' AND '.join(where)} "
        "ORDER BY n.status = 'Closed', next_date IS NULL, next_date, c.name COLLATE NOCASE", params
    ).fetchall()
    return render_template("notices/list.html", notices=notices, types=NOTICE_TYPES, statuses=NOTICE_STATUSES,
                           filters={"type": kind, "status": status, "q": search, "overdue": overdue},
                           today=dd.today().isoformat(), can_manage=g.user["role"] in MANAGE_ROLES)


@bp.get("/<int:notice_id>")
@roles_required(*WORK_ROLES)
def notice_view(notice_id):
    return render_template("notices/detail.html", notice=get_notice_or_404(notice_id), types=NOTICE_TYPES,
                           today=dd.today().isoformat(), can_manage=g.user["role"] in MANAGE_ROLES)


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def notice_new():
    return _notice_form(None)


@bp.route("/<int:notice_id>/edit", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def notice_edit(notice_id):
    return _notice_form(get_notice_or_404(notice_id))


def _notice_form(notice):
    clients = _clients()
    errors = []
    if request.method == "POST":
        data = read_form(request.form)
        if notice is None:
            data["status"] = "Open"                     # a new notice always starts open
        errors = validate(data, notice["client_id"] if notice else None)
        if not errors:
            db = get_db()
            notice_id = _save(db, data, notice["id"] if notice else None)
            assigned = int(data["assigned_to"]) if data["assigned_to"] else None
            sync_notice_task(db, notice_id, assigned, g.user["id"])
            if notice is None:
                audit("create", "notices", notice_id,
                      f"Added {NOTICE_TYPES[data['module']]} {data['reference_no'] or ''} for client #{data['client_id']}".replace("  ", " "))
            else:
                audit("update", "notices", notice_id, _describe(notice, data))
            db.commit()
            flash("Notice saved. Its task is on the dashboard and in the assigned person's task list.", "success")
            return redirect(url_for(".notice_view", notice_id=notice_id))
    elif notice:
        data = {f: (str(notice[f]) if notice[f] is not None else "") for f in FIELDS}
    else:
        # A new notice: pre-select the client (from a client page) and their staff member.
        client_id = request.args.get("client_id", "")
        staff = next((c["assigned_user_id"] for c in clients if str(c["id"]) == client_id), None)
        data = dict.fromkeys(FIELDS, "") | {"client_id": client_id, "module": "GST", "status": "Open",
                                             "assigned_to": str(staff or ""), "date_received": dd.today().isoformat()}
    return render_template("notices/form.html", notice=notice, data=data, errors=errors, clients=clients,
                           users=_users(), types=NOTICE_TYPES, statuses=NOTICE_STATUSES)
