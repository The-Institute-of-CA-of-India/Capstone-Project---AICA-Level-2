"""Daily reminder emails to staff (CLAUDE.md sections 1 and 8), and Settings -> Reminders.

Each morning (9:00 by default) every person with assigned tasks gets ONE email listing:
- their open tasks due exactly on the chosen reminder days (e.g. in 15, 7, 3, 1 days, or today), and
- everything of theirs that is overdue.
People with nothing to report get no email. Partners (view only) are never assigned work.

Safety:
- Test mode (Settings -> Gmail) applies here too: reminders then go only to the test address.
- The date of the last daily run is remembered, so the automatic run never sends twice in a day.
  The "Send reminders now" button (for testing) sends regardless.
"""
import threading
from datetime import datetime, timedelta

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db, get_setting
from .email_settings import gmail_details, test_mode
from .emails import EmailError, nice_long_date, send_email
from .setup_wizard import REMINDER_CHOICES, _set_setting

bp = Blueprint("reminders", __name__, url_prefix="/settings/reminders")

DEFAULT_TIME = "09:00"
_send_lock = threading.Lock()     # the scheduler and the button must not run at the same moment


# ============================================================================
# Settings
# ============================================================================

def reminder_settings():
    """(on?, 'HH:MM', [days]) - days come from the setup wizard, editable on the Reminders page."""
    on = get_setting("reminders_enabled", "1") == "1"
    time_text = get_setting("reminder_time", DEFAULT_TIME)
    days_text = get_setting("reminder_days", ",".join(str(d) for d in REMINDER_CHOICES))
    days = sorted({int(d) for d in days_text.split(",") if d.strip().isdigit()}, reverse=True)
    return on, time_text, days


# ============================================================================
# Who gets what
# ============================================================================

def build_reminders(today):
    """[{user, overdue: [tasks], due: {days: [tasks]}, due_count}] for everyone with something to report."""
    _on, _time, days = reminder_settings()
    dates = {(today + timedelta(days=d)).isoformat(): d for d in days}
    placeholders = ",".join("?" * len(dates)) or "''"
    tasks = get_db().execute(
        "SELECT t.*, COALESCE(t.revised_due, t.original_due) AS due, c.name AS client_name "
        "FROM tasks t LEFT JOIN clients c ON c.id = t.client_id JOIN users u ON u.id = t.assigned_to "
        "WHERE u.active = 1 AND u.role != 'partner' "
        "AND t.status IN ('Pending', 'Awaiting data', 'In progress') "
        f"AND (COALESCE(t.revised_due, t.original_due) < ? OR COALESCE(t.revised_due, t.original_due) IN ({placeholders})) "
        "ORDER BY due, c.name COLLATE NOCASE, t.id",
        [today.isoformat()] + list(dates),
    ).fetchall()

    people = {}
    for t in tasks:
        entry = people.setdefault(t["assigned_to"], {"overdue": [], "due": {}})
        if t["due"] < today.isoformat():
            entry["overdue"].append(t)
        else:
            entry["due"].setdefault(dates[t["due"]], []).append(t)

    users = {u["id"]: u for u in get_db().execute("SELECT * FROM users WHERE active = 1")}
    result = []
    for user_id, entry in people.items():
        result.append({"user": users[user_id], "overdue": entry["overdue"],
                       "due": dict(sorted(entry["due"].items())),
                       "due_count": sum(len(x) for x in entry["due"].values())})
    return sorted(result, key=lambda e: e["user"]["name"].lower())


def _task_line(task, today, overdue):
    line = f"• {task['title']} · {task['client_name'] or 'Internal'}"
    if overdue:
        late = (today - datetime.strptime(task["due"], "%Y-%m-%d").date()).days
        line += f" · was due {_short(task['due'])} ({late} day{'' if late == 1 else 's'} late)"
    if task["revised_due"]:
        line += " (revised date)"
    return line


def _short(date_text):
    day = datetime.strptime(date_text, "%Y-%m-%d").date()
    return f"{day:%a}, {day.day} {day:%b %Y}"


def compose_reminder(entry, today, firm_name):
    """(subject, body) for one person's reminder email."""
    first_name = entry["user"]["name"].split()[0]
    counts = []
    if entry["due_count"]:
        counts.append(f"{entry['due_count']} due soon")
    if entry["overdue"]:
        counts.append(f"{len(entry['overdue'])} overdue")
    subject = f"Your compliance reminders – {today:%a}, {today.day} {today:%b %Y} ({', '.join(counts)})"

    lines = [f"Hello {first_name},", "", f"Here are your compliance reminders for {nice_long_date(today)}.", ""]
    if entry["overdue"]:
        lines.append(f"OVERDUE ({len(entry['overdue'])})")
        lines += [_task_line(t, today, True) for t in entry["overdue"]]
        lines.append("")
    for days, tasks in entry["due"].items():
        when = "DUE TODAY" if days == 0 else \
            f"DUE IN {days} DAY{'' if days == 1 else 'S'} – {_short((today + timedelta(days=days)).isoformat())}"
        lines.append(f"{when} ({len(tasks)})")
        lines += [_task_line(t, today, False) for t in tasks]
        lines.append("")
    lines += ["Please open Compliance Desk to update the status of each task.", "", f"– Compliance Desk, {firm_name}"]
    return subject, "\n".join(lines)


# ============================================================================
# Sending
# ============================================================================

def send_reminders(force=False):
    """Send today's reminders. force=True is the 'Send reminders now' button (ignores 'already sent'
    and 'switched off'). Returns a short result in plain words. The caller does NOT need to commit."""
    with _send_lock:
        today = dd.today()
        on, _time, _days = reminder_settings()
        if not force and not on:
            return "Daily reminders are switched off."
        if not force and get_setting("last_reminder_date") == today.isoformat():
            return "Already sent today."

        address, password = gmail_details()
        if not (address and password):
            return _finish(today, "Not sent: Gmail is not set up (Settings > Gmail).", mark_sent=False)

        testing, test_address = test_mode()
        firm = get_db().execute("SELECT name FROM firm WHERE id = 1").fetchone()
        firm_name = firm["name"] if firm else "Compliance Desk"
        db = get_db()
        sent, failed = 0, []
        for entry in build_reminders(today):
            subject, body = compose_reminder(entry, today, firm_name)
            to = entry["user"]["email"]
            if testing:
                to, subject = test_address, f"[TEST – meant for {to}] {subject}"
            try:
                send_email(address, password, to=to, subject=subject, body=body, to_name=None)
            except EmailError as exc:
                failed.append(f"{entry['user']['name']}: {exc}")
                continue
            db.execute("INSERT INTO email_log (to_address, subject, body, method, sent_by) VALUES (?, ?, ?, 'sent', ?)",
                       (to, subject, body, g.user["id"] if g.get("user") else None))
            sent += 1

        result = f"{sent} reminder email{'' if sent == 1 else 's'} sent" + (" (test mode)" if testing else "")
        if failed:
            result += f"; {len(failed)} failed - " + "; ".join(failed)
        if sent == 0 and not failed:
            result = "Nothing to remind anyone about today."
        return _finish(today, result, mark_sent=not failed or sent > 0)


def _finish(today, result, mark_sent):
    """Remember the outcome (shown on the Reminders page) and write it to the activity log."""
    db = get_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    _set_setting(db, "last_reminder_result", f"{now} – {result}")
    if mark_sent:
        _set_setting(db, "last_reminder_date", today.isoformat())
    audit("reminders", "email_log", None, f"Daily reminders: {result}")
    db.commit()
    return result


# ============================================================================
# Settings -> Reminders page
# ============================================================================

@bp.get("")
@roles_required("admin")
def reminders_page():
    on, time_text, days = reminder_settings()
    return render_template(
        "admin/reminders.html", on=on, time_text=time_text, days=days, choices=REMINDER_CHOICES,
        preview=build_reminders(dd.today()), last=get_setting("last_reminder_result", ""),
        test=test_mode(), gmail_ready=all(gmail_details()), errors=[],
    )


@bp.post("")
@roles_required("admin")
def reminders_save():
    on = request.form.get("enabled") == "1"
    time_text = v.clean(request.form.get("time"))
    days = sorted({int(d) for d in request.form.getlist("days") if d.isdigit() and int(d) in REMINDER_CHOICES},
                  reverse=True)
    errors = []
    if not v.is_valid_time(time_text):
        errors.append("Enter the time as HH:MM, e.g. 09:00.")
    if not days:
        errors.append("Choose at least one reminder day.")
    if errors:
        return render_template(
            "admin/reminders.html", on=on, time_text=time_text, days=days, choices=REMINDER_CHOICES,
            preview=build_reminders(dd.today()), last=get_setting("last_reminder_result", ""),
            test=test_mode(), gmail_ready=all(gmail_details()), errors=errors,
        )
    db = get_db()
    _set_setting(db, "reminders_enabled", "1" if on else "0")
    _set_setting(db, "reminder_time", time_text)
    _set_setting(db, "reminder_days", ",".join(str(d) for d in days))
    audit("update", "settings", None,
          f"Reminders {'on' if on else 'off'} at {time_text}; days {', '.join(str(d) for d in days)}")
    db.commit()

    from .scheduler import reschedule   # imported here: the scheduler module imports this one
    reschedule(time_text)
    flash(f"Reminder settings saved. Daily reminders are {'on, at ' + time_text if on else 'off'}.", "success")
    return redirect(url_for(".reminders_page"))


@bp.post("/send-now")
@roles_required("admin")
def send_now():
    result = send_reminders(force=True)
    flash(f"Send reminders now: {result}", "success" if "failed" not in result and "Not sent" not in result else "error")
    return redirect(url_for(".reminders_page"))
