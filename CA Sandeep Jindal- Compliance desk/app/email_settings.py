"""Settings -> Email templates and Settings -> Gmail (Admin only).

Test mode: while it is ON, every email and Gmail draft goes to ONE address (yours) instead of the
client, with the subject marked "[TEST – meant for ...]". It is on until an Admin switches it off,
so dummy or real client addresses are never emailed by accident while the app is being tried out.
"""
import os
import re

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db, get_setting
from .emails import TOPIC_META, EmailError, default_template, send_email
from .setup_wizard import _clean_app_password, _set_setting, save_to_env

bp = Blueprint("email_settings", __name__, url_prefix="/settings")

PLACEHOLDERS = {
    "client": "client name", "contact": "contact person (or client name)", "period": "the period typed",
    "topic": "the topic", "reply_by": "reply-by date", "staff": "assigned staff member", "firm": "your firm's name",
}
MAX_ITEMS = 30
MAX_ITEM_LENGTH = 200


# ============================================================================
# Shared helpers (also used by the Email to client screen)
# ============================================================================

def gmail_details():
    return os.environ.get("GMAIL_ADDRESS", ""), os.environ.get("GMAIL_APP_PASSWORD", "")


def test_mode():
    """(on?, address). On by default; the address defaults to the firm's Gmail address."""
    on = get_setting("email_test_mode", "1") == "1"
    address = get_setting("email_test_address", "") or gmail_details()[0]
    return on, address


def topic_colours():
    """{topic: (colour, text colour)} from the matching dashboard box."""
    rows = {r["code"]: r for r in get_db().execute("SELECT code, colour, text_colour FROM modules")}
    return {topic: (rows[code]["colour"], rows[code]["text_colour"]) if code in rows else ("#4F46E5", "#FFFFFF")
            for topic, (code, _period) in TOPIC_META.items()}


# ============================================================================
# Email templates
# ============================================================================

def _template_or_404(template_id):
    row = get_db().execute("SELECT * FROM email_templates WHERE id = ?", (template_id,)).fetchone()
    if row is None:
        abort(404)
    return row


@bp.get("/email-templates")
@roles_required("admin")
def templates_page():
    templates = get_db().execute("SELECT * FROM email_templates ORDER BY id").fetchall()
    return render_template("admin/email_templates.html", templates=templates, colours=topic_colours())


def validate_template(data):
    errors = []
    for field, label in (("subject_template", "Subject"), ("opening_first", "First request"),
                         ("opening_gentle", "Gentle reminder"), ("opening_urgent", "Urgent")):
        if not data[field]:
            errors.append(f"{label} cannot be empty.")
        unknown = set(re.findall(r"\{(\w*)\}", data[field])) - set(PLACEHOLDERS)
        if unknown:
            errors.append(f"{label} uses an unknown placeholder: " + ", ".join("{" + u + "}" for u in sorted(unknown)))
    items = [line.strip() for line in data["checklist"].splitlines() if line.strip()]
    if not items:
        errors.append("Add at least one document to the checklist.")
    if len(items) > MAX_ITEMS:
        errors.append(f"Keep the checklist to {MAX_ITEMS} items.")
    if any(len(i) > MAX_ITEM_LENGTH for i in items):
        errors.append(f"Keep each checklist item to {MAX_ITEM_LENGTH} characters.")
    data["checklist"] = "\n".join(items)
    return errors


@bp.route("/email-templates/<int:template_id>", methods=["GET", "POST"])
@roles_required("admin")
def template_edit(template_id):
    template = _template_or_404(template_id)
    errors = []
    data = dict(template)
    if request.method == "POST":
        data = {f: (request.form.get(f) or "").strip() for f in
                ("subject_template", "opening_first", "opening_gentle", "opening_urgent", "checklist")}
        errors = validate_template(data)
        if not errors:
            db = get_db()
            db.execute("UPDATE email_templates SET subject_template = ?, opening_first = ?, opening_gentle = ?, "
                       "opening_urgent = ?, checklist = ? WHERE id = ?",
                       (data["subject_template"], data["opening_first"], data["opening_gentle"],
                        data["opening_urgent"], data["checklist"], template_id))
            audit("update", "email_templates", template_id, f"Edited the '{template['topic']}' email template")
            db.commit()
            flash(f"'{template['topic']}' template saved.", "success")
            return redirect(url_for(".templates_page"))
    return render_template("admin/email_template_form.html", template=template, data=data, errors=errors,
                           placeholders=PLACEHOLDERS, has_default=default_template(template["topic"]) is not None)


@bp.post("/email-templates/<int:template_id>/restore")
@roles_required("admin")
def template_restore(template_id):
    template = _template_or_404(template_id)
    original = default_template(template["topic"])
    if original is None:
        abort(404)
    db = get_db()
    db.execute("UPDATE email_templates SET subject_template = ?, opening_first = ?, opening_gentle = ?, "
               "opening_urgent = ?, checklist = ? WHERE id = ?",
               (original["subject"], original["first"], original["gentle"], original["urgent"],
                "\n".join(original["checklist"]), template_id))
    audit("update", "email_templates", template_id, f"Restored the default '{template['topic']}' template")
    db.commit()
    flash(f"'{template['topic']}' template restored to the original wording.", "success")
    return redirect(url_for(".template_edit", template_id=template_id))


# ============================================================================
# Gmail and test mode
# ============================================================================

@bp.route("/gmail", methods=["GET", "POST"])
@roles_required("admin")
def gmail_page():
    address, password = gmail_details()
    on, test_address = test_mode()
    data = {"gmail_address": address, "test_mode": on, "test_address": get_setting("email_test_address", "")}
    errors = []
    if request.method == "POST":
        data = {
            "gmail_address": v.clean(request.form.get("gmail_address")).lower(),
            "test_mode": request.form.get("test_mode") == "1",
            "test_address": v.clean(request.form.get("test_address")).lower(),
        }
        new_password = _clean_app_password(request.form.get("gmail_app_password"))
        if data["gmail_address"] and not v.is_valid_email(data["gmail_address"]):
            errors.append("Enter a valid Gmail address.")
        if new_password and len(new_password) != 16:
            errors.append("A Gmail App Password has 16 letters. Copy it again from your Google account.")
        if data["gmail_address"] and not new_password and not password:
            errors.append("Enter the Gmail App Password for this address.")
        if data["test_address"] and not v.is_valid_email(data["test_address"]):
            errors.append("Enter a valid address for test mode.")
        if data["test_mode"] and not (data["test_address"] or data["gmail_address"]):
            errors.append("Test mode needs an address to send to – enter yours.")
        if not errors:
            values = {"GMAIL_ADDRESS": data["gmail_address"]}
            if new_password:
                values["GMAIL_APP_PASSWORD"] = new_password
            save_to_env(values)                       # secrets go to .env only, never the database
            db = get_db()
            _set_setting(db, "email_test_mode", "1" if data["test_mode"] else "0")
            _set_setting(db, "email_test_address", data["test_address"])
            audit("update", "settings", None,
                  f"Gmail settings saved (address {data['gmail_address'] or 'none'}, "
                  f"{'new app password, ' if new_password else ''}test mode {'on' if data['test_mode'] else 'off'})")
            db.commit()
            flash("Gmail settings saved." + ("" if data["test_mode"] else
                  " Test mode is OFF – emails now go to the real client addresses."), "success")
            return redirect(url_for(".gmail_page"))
    return render_template("admin/gmail.html", data=data, errors=errors, password_saved=bool(password),
                           test_address_default=gmail_details()[0])


@bp.post("/gmail/test")
@roles_required("admin")
def gmail_test():
    """Send one test email to the Gmail address itself (the button on the Gmail page)."""
    address = v.clean(request.form.get("gmail_address")).lower()
    password = _clean_app_password(request.form.get("gmail_app_password")) or gmail_details()[1]
    if not v.is_valid_email(address):
        return jsonify(ok=False, message="Enter the Gmail address first.")
    if not password:
        return jsonify(ok=False, message="Enter the Gmail App Password first.")
    try:
        send_email(address, password, to=address, subject="Compliance Desk - test email",
                   body="This is a test email from Compliance Desk.\n\nGmail sending is set up correctly.")
    except EmailError as exc:
        return jsonify(ok=False, message=str(exc))
    return jsonify(ok=True, message=f"Test email sent to {address}. Please check that inbox.")
