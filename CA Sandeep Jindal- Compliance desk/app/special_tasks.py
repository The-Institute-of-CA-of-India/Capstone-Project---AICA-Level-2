"""Special tasks with a WhatsApp alert (CLAUDE.md sections 1, 8 item 4 and 9).

1. An Admin or Manager clicks "+ Assign" on the dashboard and fills in the task.
2. The next page has one button: "Open WhatsApp to <name>". It opens wa.me with the details
   typed in; the person presses Send in WhatsApp (click-to-send, no WhatsApp API).
   It is a button, not automatic, because browsers block tabs that open by themselves.
3. Clicking it records "WhatsApp opened" on the task, shown on the dashboard's Special tasks panel.
   (Click-to-send cannot confirm delivery, so the app says "opened", not "delivered".)
"""
from datetime import datetime

from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db
from .emails import nice_long_date
from .whatsapp import wa_link

bp = Blueprint("special", __name__, url_prefix="/tasks/special")

MANAGE_ROLES = ("admin", "manager")
FIELDS = ["title", "client_id", "assigned_to", "due", "notes"]


def _users():
    return get_db().execute("SELECT id, name, whatsapp FROM users WHERE active = 1 AND role != 'partner' "
                            "ORDER BY name COLLATE NOCASE").fetchall()


def _clients():
    return get_db().execute("SELECT id, name FROM clients WHERE active = 1 ORDER BY name COLLATE NOCASE").fetchall()


def _special_or_404(task_id):
    task = get_db().execute(
        "SELECT t.*, c.name AS client_name, u.name AS staff_name, u.whatsapp AS staff_whatsapp, "
        "cb.name AS created_by_name FROM tasks t LEFT JOIN clients c ON c.id = t.client_id "
        "LEFT JOIN users u ON u.id = t.assigned_to LEFT JOIN users cb ON cb.id = t.created_by "
        "WHERE t.id = ? AND t.is_special = 1", (task_id,)
    ).fetchone()
    if task is None:
        abort(404)
    return task


def whatsapp_message(task):
    """The text typed into WhatsApp for the staff member."""
    first_name = (task["staff_name"] or "there").split()[0]
    by = (task["created_by_name"] or "the office").split()[0]
    due = datetime.strptime(task["original_due"], "%Y-%m-%d").date()
    lines = [f"Hi {first_name}, a special task has been assigned to you by {by}:", f"*{task['title']}*"]
    if task["client_name"]:
        lines.append(f"Client: {task['client_name']}")
    lines.append(f"Due: {nice_long_date(due)}")
    if task["notes"]:
        lines.append(f"Notes: {task['notes']}")
    lines.append("– Compliance Desk")
    return "\n".join(lines)


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def special_new():
    users, clients = _users(), _clients()
    data = dict.fromkeys(FIELDS, "") | {"client_id": request.args.get("client_id", "")}
    errors = []
    if request.method == "POST":
        data = {f: v.clean(request.form.get(f)) for f in FIELDS}
        if not data["title"]:
            errors.append("Enter what needs to be done.")
        if data["assigned_to"] not in {str(u["id"]) for u in users}:
            errors.append("Choose who should do it.")
        if data["client_id"] and data["client_id"] not in {str(c["id"]) for c in clients}:
            errors.append("Choose a client from the list.")
        try:
            datetime.strptime(data["due"], "%Y-%m-%d")
        except ValueError:
            errors.append("Enter the due date.")
        if not errors:
            db = get_db()
            cursor = db.execute(
                "INSERT INTO tasks (client_id, title, original_due, assigned_to, created_by, status, notes, is_special) "
                "VALUES (?, ?, ?, ?, ?, 'Pending', ?, 1)",
                (int(data["client_id"]) if data["client_id"] else None, data["title"], data["due"],
                 int(data["assigned_to"]), g.user["id"], data["notes"] or None),
            )
            audit("create", "tasks", cursor.lastrowid, f"Special task '{data['title']}' assigned, due {data['due']}")
            db.commit()
            return redirect(url_for(".whatsapp_step", task_id=cursor.lastrowid))
    return render_template("special/new.html", data=data, errors=errors, users=users, clients=clients,
                           today=dd.today().isoformat())


@bp.get("/<int:task_id>/whatsapp")
@roles_required(*MANAGE_ROLES)
def whatsapp_step(task_id):
    task = _special_or_404(task_id)
    return render_template("special/whatsapp.html", task=task, message=whatsapp_message(task))


@bp.post("/<int:task_id>/whatsapp")
@roles_required(*MANAGE_ROLES)
def whatsapp_open(task_id):
    """Record that WhatsApp was opened, then send the browser to the wa.me link."""
    task = _special_or_404(task_id)
    now = datetime.now()
    status = f"WhatsApp opened · {now.day} {now:%b}, {now:%H:%M}"
    db = get_db()
    db.execute("UPDATE tasks SET whatsapp_status = ?, updated_at = ? WHERE id = ?",
               (status, now.strftime("%Y-%m-%d %H:%M:%S"), task_id))
    audit("whatsapp_alert", "tasks", task_id, f"Opened WhatsApp to {task['staff_name']} for '{task['title']}'")
    db.commit()
    return redirect(wa_link(task["staff_whatsapp"], whatsapp_message(task)))
