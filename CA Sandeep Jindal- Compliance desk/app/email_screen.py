"""Email to client screen (CLAUDE.md section 8, item 9).

Pick the client and topic, tick the documents, choose the tone and reply-by date - the draft writes
itself. The preview is made by the server with the same function that writes the email that is
sent, so they always match. Nothing is sent until the person clicks Send (and confirms).

Staff may email only their own clients. Partners (view only) do not use this screen.
"""
from datetime import date, timedelta

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db
from .email_settings import gmail_details, test_mode, topic_colours
from .emails import TONES, TOPIC_META, EmailError, compose_email, save_gmail_draft, send_email
from .whatsapp import wa_link

bp = Blueprint("email", __name__, url_prefix="/email")

WORK_ROLES = ("admin", "manager", "staff")
REPLY_CHOICES = {"3": "Within 3 days", "7": "Within 7 days", "15": "Within 15 days", "date": "Pick a date"}
MAX_ITEMS = 40
MAX_ITEM_LENGTH = 200
RECENT = 20


# ============================================================================
# Look-ups
# ============================================================================

def allowed_clients():
    """Active clients this person may email (staff: only those assigned to them)."""
    sql = "SELECT * FROM clients WHERE active = 1"
    params = []
    if g.user["role"] == "staff":
        sql += " AND assigned_user_id = ?"
        params.append(g.user["id"])
    return get_db().execute(sql + " ORDER BY name COLLATE NOCASE", params).fetchall()


def all_templates():
    """Templates with their colour, checklist as a list and suggested period."""
    colours = topic_colours()
    result = []
    for t in get_db().execute("SELECT * FROM email_templates ORDER BY id"):
        colour, text_colour = colours.get(t["topic"], ("#4F46E5", "#FFFFFF"))
        result.append(dict(t) | {"colour": colour, "text_colour": text_colour,
                                 "items": [i for i in (t["checklist"] or "").splitlines() if i.strip()],
                                 "period": default_period(t["topic"])})
    return result


def default_period(topic):
    """Suggested period: last year for audits and returns, this year for advance tax, last month for GST data."""
    today = dd.today()
    kind = TOPIC_META.get(topic, (None, "none"))[1]
    this_fy = dd.fy_of(today)
    income_tax = topic in ("Tax audit", "Income tax return", "Advance tax")
    if kind == "last_fy":
        return dd.income_tax_year_label(this_fy - 1) if income_tax else f"FY {dd.fy_text(this_fy - 1)}"
    if kind == "current_fy":
        return dd.income_tax_year_label(this_fy) if income_tax else f"FY {dd.fy_text(this_fy)}"
    if kind == "last_month":
        last = today.replace(day=1) - timedelta(days=1)
        return f"{last:%b %Y}"
    return ""


def firm_name():
    row = get_db().execute("SELECT name FROM firm WHERE id = 1").fetchone()
    return row["name"] if row else "Our firm"


def signer_for(client):
    """The client's assigned staff member signs and is copied in; if none, the person writing."""
    if client["assigned_user_id"]:
        staff = get_db().execute("SELECT * FROM users WHERE id = ? AND active = 1",
                                 (client["assigned_user_id"],)).fetchone()
        if staff:
            return staff
    return g.user


def reply_by_date(choice, date_text):
    today = dd.today()
    if choice == "date":
        try:
            picked = date.fromisoformat(date_text)
            if picked >= today:
                return picked
        except ValueError:
            pass
    return today + timedelta(days=int(choice) if choice in ("3", "7", "15") else 7)


# ============================================================================
# Reading the form and writing the email
# ============================================================================

def read_choices(values):
    """The person's choices from the form or address bar. Missing/invalid ones get sensible defaults."""
    clients = {str(c["id"]): c for c in allowed_clients()}
    templates = {str(t["id"]): t for t in all_templates()}
    client_id = values.get("client_id", "")
    if client_id and client_id not in clients:
        abort(404)                                 # not their client (or does not exist)
    template = templates.get(values.get("topic", "")) or next(iter(templates.values()), None)

    if "item" in values or values.get("items_sent") == "1":
        items = [v.clean(i)[:MAX_ITEM_LENGTH] for i in values.getlist("item") if v.clean(i)][:MAX_ITEMS]
    else:
        items = template["items"] if template else []   # first visit: everything ticked
    tone = values.get("tone") if values.get("tone") in TONES else "first"
    reply = values.get("reply") if values.get("reply") in REPLY_CHOICES else "7"
    period = values.get("period")
    return {
        "client": clients.get(client_id), "template": template, "items": items, "tone": tone,
        "period": v.clean(period) if period is not None else (template["period"] if template else ""),
        "reply": reply, "reply_date": values.get("reply_date", ""),
    }


def build(choices):
    """The email for these choices, plus what can be done with it right now."""
    client, template = choices["client"], choices["template"]
    if client is None or template is None:
        return None
    mail = compose_email(template, choices["tone"], choices["items"], client, signer_for(client), firm_name(),
                         choices["period"], reply_by_date(choices["reply"], choices["reply_date"]))
    address, password = gmail_details()
    on, test_address = test_mode()
    problems = []
    if not mail["to_email"]:
        problems.append("This client has no email address. Add one on the client page, or use WhatsApp / Copy text.")
    if not (address and password):
        problems.append("Gmail is not set up yet. An Admin can add it in Settings → Gmail.")
    mail["problems"] = problems
    mail["can_send"] = not problems
    mail["test_note"] = (f"Test mode is on: this will go to {test_address}, not to the client."
                         if on and mail["to_email"] else "")
    mail["whatsapp_url"] = wa_link(client["mobile"], f"{mail['subject']}\n\n{mail['body']}")
    mail["has_mobile"] = bool(client["mobile"])
    return mail


def actual_recipients(mail):
    """Where the email really goes. In test mode: only the test address, with the subject marked."""
    on, test_address = test_mode()
    if on:
        return test_address, None, f"[TEST – meant for {mail['to_email']}] {mail['subject']}", None, None
    return mail["to_email"], mail["cc_email"] or None, mail["subject"], mail["to_name"], mail["cc_name"] or None


# ============================================================================
# Pages
# ============================================================================

@bp.get("")
@roles_required(*WORK_ROLES)
def compose():
    choices = read_choices(request.args)
    return render_template(
        "email/compose.html", clients=allowed_clients(), templates=all_templates(), choices=choices,
        mail=build(choices), tones=TONES, reply_choices=REPLY_CHOICES, recent=recent_emails(),
        test=test_mode(), today=dd.today().isoformat(),
    )


@bp.post("/preview")
@roles_required(*WORK_ROLES)
def preview():
    """Called by the page a moment after each change; returns the draft as JSON."""
    mail = build(read_choices(request.form))
    if mail is None:
        return jsonify(ready=False)
    return jsonify(ready=True, **{k: mail[k] for k in ("to_name", "to_email", "cc_name", "cc_email", "subject",
                                                       "body", "problems", "can_send", "test_note",
                                                       "whatsapp_url", "has_mobile")})


def _back_to(choices):
    return redirect(url_for(".compose", client_id=choices["client"]["id"] if choices["client"] else "",
                            topic=choices["template"]["id"] if choices["template"] else ""))


def _deliver(action):
    """Shared by Send and Save as draft: write, deliver through Gmail, log."""
    choices = read_choices(request.form)
    mail = build(choices)
    if mail is None:
        flash("Choose the client and topic first.", "error")
        return _back_to(choices)
    if not mail["can_send"]:
        for problem in mail["problems"]:
            flash(problem, "error")
        return _back_to(choices)

    to, cc, subject, to_name, cc_name = actual_recipients(mail)
    address, password = gmail_details()
    try:
        deliver = send_email if action == "sent" else save_gmail_draft
        deliver(address, password, to=to, subject=subject, body=mail["body"], cc=cc, to_name=to_name, cc_name=cc_name)
    except EmailError as exc:
        flash(str(exc), "error")
        return _back_to(choices)

    db = get_db()
    cursor = db.execute(
        "INSERT INTO email_log (to_address, cc, subject, body, method, sent_by, client_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (to, cc, subject, mail["body"], action, g.user["id"], choices["client"]["id"]),
    )
    what = "Sent email" if action == "sent" else "Saved Gmail draft"
    audit("email", "email_log", cursor.lastrowid,
          f"{what} '{subject}' to {to}" + (f" (cc {cc})" if cc else ""))
    db.commit()
    if action == "sent":
        flash(f"Email sent to {to}" + (f", copy to {cc}." if cc else "."), "success")
    else:
        flash(f"Saved in Gmail Drafts ({address}). Open Gmail to review and send it.", "success")
    return _back_to(choices)


@bp.post("/send")
@roles_required(*WORK_ROLES)
def send():
    return _deliver("sent")


@bp.post("/draft")
@roles_required(*WORK_ROLES)
def draft():
    return _deliver("draft")


@bp.post("/whatsapp")
@roles_required(*WORK_ROLES)
def whatsapp():
    """Record the share in the activity log, then open WhatsApp with the message typed in."""
    choices = read_choices(request.form)
    mail = build(choices)
    if mail is None:
        flash("Choose the client and topic first.", "error")
        return _back_to(choices)
    audit("whatsapp_share", "clients", choices["client"]["id"],
          f"Opened WhatsApp with '{mail['subject']}' for {choices['client']['name']}", commit=True)
    return redirect(mail["whatsapp_url"])


def recent_emails(client_id=None):
    """Latest emails and drafts (staff: only their own)."""
    where, params = [], []
    if g.user["role"] == "staff":
        where.append("e.sent_by = ?")
        params.append(g.user["id"])
    if client_id:
        where.append("e.client_id = ?")
        params.append(client_id)
    sql = ("SELECT e.*, c.name AS client_name, u.name AS sent_by_name FROM email_log e "
           "LEFT JOIN clients c ON c.id = e.client_id LEFT JOIN users u ON u.id = e.sent_by")
    if where:
        sql += " WHERE " + " AND ".join(where)
    return get_db().execute(sql + " ORDER BY e.id DESC LIMIT ?", params + [RECENT]).fetchall()
