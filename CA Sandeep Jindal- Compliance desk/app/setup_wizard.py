"""First-time setup wizard (CLAUDE.md section 8, item 2).

How it works:
- Until setup is finished, every page redirects here (see app/__init__.py).
- Each step's answers are saved as a DRAFT (JSON in the settings table, key 'wizard_draft'),
  so closing the browser half-way loses nothing.
- Nothing becomes "real" until Finish: then firm, users, boxes and settings are written in
  ONE database transaction (all or nothing), temporary passwords are shown once, and the
  wizard locks itself.
- The Gmail app password is written only to the .env file, never to the database or draft.
"""
import json
import os
import re
import uuid
from datetime import date
from io import BytesIO
from pathlib import Path

from dotenv import set_key
from flask import (Blueprint, abort, current_app, flash, jsonify, make_response, redirect,
                   render_template, request, send_file, url_for)
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from werkzeug.security import generate_password_hash

from . import validators as v
from .auth import ROLE_LABELS, temporary_password
from .db import get_db
from .emails import EmailError, send_email

bp = Blueprint("setup", __name__, url_prefix="/setup")

# (step number, title, hint shown under the title)
STEPS = [
    (1, "Firm details", "Name, GSTIN, address"),
    (2, "Partners & admins", "Who manages the software"),
    (3, "Staff members", "Your team"),
    (4, "Dashboard boxes", "Areas you handle"),
    (5, "Email & backup", "Gmail, WhatsApp, Drive"),
    (6, "Finish", "Review and start"),
]
LAST_FORM_STEP = 5

# Step 2 offers every role except Staff (staff are added on step 3).
ROLES = {k: label for k, label in ROLE_LABELS.items() if k != "staff"}
REMINDER_CHOICES = [15, 7, 3, 1, 0]
# Colours for custom boxes - all dark enough for white text (contrast 4.5:1 or better).
CUSTOM_COLOURS = {
    "#4F46E5": "Indigo", "#0E7490": "Cyan", "#9D174D": "Rose",
    "#374151": "Slate", "#A16207": "Amber", "#15803D": "Green",
}
DEFAULT_BACKUP_FOLDER = r"G:\My Drive\Compliance Desk Backups"
DEFAULT_BACKUP_TIME = "20:00"


# ============================================================================
# Setup status and the draft
# ============================================================================

def is_setup_complete():
    row = get_db().execute("SELECT value FROM settings WHERE key = 'setup_complete'").fetchone()
    return bool(row and row["value"] == "1")


def load_draft():
    row = get_db().execute("SELECT value FROM settings WHERE key = 'wizard_draft'").fetchone()
    draft = json.loads(row["value"]) if row else {}
    draft.setdefault("completed", [])
    return draft


def save_draft(draft):
    _set_setting(get_db(), "wizard_draft", json.dumps(draft))
    get_db().commit()


def _set_setting(db, key, value):
    db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def first_open_step(draft):
    """The first step not yet completed (6 = all done, ready to finish)."""
    for num in range(1, LAST_FORM_STEP + 1):
        if num not in draft["completed"]:
            return num
    return 6


def step_url(num):
    return url_for(".finish") if num == 6 else url_for(".step", n=num)


def current_financial_year():
    """Indian financial year for today, e.g. '2026-27' (April to March)."""
    today = date.today()
    start = today.year if today.month >= 4 else today.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def financial_year_choices():
    start = int(current_financial_year()[:4])
    return [f"{y}-{str(y + 1)[2:]}" for y in (start - 1, start, start + 1)]


@bp.before_request
def lock_after_setup():
    """Once setup is finished the wizard can never be opened again (changes go via Settings)."""
    if is_setup_complete():
        return redirect(url_for("pages.dashboard"))


# ============================================================================
# Step 1 - Firm details
# ============================================================================

FIRM_FIELDS = ["name", "frn", "gstin", "pan", "email", "phone", "address", "start_fy"]


def read_firm(form):
    firm = {f: v.clean(form.get(f)) for f in FIRM_FIELDS}
    for f in ("frn", "gstin", "pan"):
        firm[f] = firm[f].upper()
    firm["email"] = firm["email"].lower()
    return firm


def validate_firm(firm, _draft=None):
    errors = []
    if not firm["name"]:
        errors.append("Firm name is required.")
    if not v.is_valid_email(firm["email"]):
        errors.append("Enter a valid office email address.")
    if firm["frn"] and not v.is_valid_frn(firm["frn"]):
        errors.append("FRN should be 6 digits followed by a letter, e.g. 012345C.")
    if firm["pan"] and not v.is_valid_pan(firm["pan"]):
        errors.append("PAN should look like AAAAA9999A (5 letters, 4 digits, 1 letter).")
    if firm["gstin"] and not v.is_valid_gstin(firm["gstin"]):
        errors.append("GSTIN is not valid - check all 15 characters (the last one is a check digit).")
    elif firm["gstin"] and firm["pan"] and not v.gstin_matches_pan(firm["gstin"], firm["pan"]):
        errors.append("The GSTIN does not contain the firm's PAN (characters 3 to 12 should be the PAN).")
    if firm["phone"] and not v.is_valid_phone(firm["phone"]):
        errors.append("Phone number can contain only digits, spaces, + and -.")
    if not re.match(r"^\d{4}-\d{2}$", firm["start_fy"]):
        errors.append("Choose the financial year to start with.")
    return errors


# ============================================================================
# Steps 2 and 3 - People (partners/admins and staff)
# ============================================================================

PERSON_FIELDS = ["name", "email", "whatsapp", "designation"]


def read_rows(form, fields):
    """Turn repeated form fields (name, name, name ...) into a list of row dicts, skipping blank rows."""
    columns = {f: form.getlist(f) for f in fields}
    count = max((len(c) for c in columns.values()), default=0)
    rows = []
    for i in range(count):
        row = {f: v.clean(columns[f][i]) if i < len(columns[f]) else "" for f in fields}
        row["email"] = row["email"].lower()
        if any(row[f] for f in PERSON_FIELDS):   # ignore rows left completely empty
            rows.append(row)
    return rows


def validate_people(rows, taken_emails=(), need_admin=False):
    """Check each person; emails must be unique because the email is the login ID."""
    errors, seen = [], set()
    taken = {e.lower() for e in taken_emails}
    for i, r in enumerate(rows, start=1):
        who = f"Row {i}" + (f" ({r['name']})" if r["name"] else "")
        if not r["name"]:
            errors.append(f"{who}: name is required.")
        if not v.is_valid_email(r["email"]):
            errors.append(f"{who}: enter a valid email address (it will be their login).")
        elif r["email"] in seen or r["email"] in taken:
            errors.append(f"{who}: {r['email']} is used more than once - each person needs their own email.")
        seen.add(r["email"])
        if r["whatsapp"] and not v.normalise_mobile(r["whatsapp"]):
            errors.append(f"{who}: WhatsApp number should be 10 digits (country code optional).")
        if "role" in r and r["role"] not in ROLES:
            errors.append(f"{who}: choose an access level.")
    if need_admin and not any(r.get("role") == "admin" for r in rows):
        errors.append("At least one person must have Admin access, so someone can manage the software.")
    return errors


def read_partners(form):
    return read_rows(form, PERSON_FIELDS + ["role"])


def validate_partners(rows, draft):
    staff_emails = [s["email"] for s in draft.get("staff", [])]
    return validate_people(rows, taken_emails=staff_emails, need_admin=True)


def read_staff(form):
    return read_rows(form, PERSON_FIELDS)


def validate_staff(rows, draft):
    partner_emails = [p["email"] for p in draft.get("partners", [])]
    return validate_people(rows, taken_emails=partner_emails)


# ---------- Staff import from Excel ----------

STAFF_HEADERS = {  # header text in the Excel file (letters only, lower case) -> our field
    "name": "name", "staffname": "name", "fullname": "name",
    "email": "email", "emailaddress": "email", "emailid": "email",
    "whatsapp": "whatsapp", "whatsappnumber": "whatsapp", "mobile": "whatsapp", "mobilenumber": "whatsapp",
    "designation": "designation",
}



def read_staff_excel(path):
    """Read staff rows from the first sheet; row 1 must contain the column headings."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = wb.worksheets[0].iter_rows(values_only=True)
        header = next(rows, None) or ()
        columns = {}
        for idx, heading in enumerate(header):
            field = STAFF_HEADERS.get(re.sub(r"[^a-z]", "", str(heading or "").lower()))
            if field and field not in columns.values():
                columns[idx] = field
        if "name" not in columns.values():
            raise ValueError("The first row must have a 'Name' heading.")

        staff = []
        for values in rows:
            row = dict.fromkeys(PERSON_FIELDS, "")
            for idx, field in columns.items():
                if idx < len(values) and values[idx] is not None:
                    row[field] = v.cell_text(values[idx])
            row["email"] = row["email"].lower()
            if any(row.values()):
                staff.append(row)
        return staff
    finally:
        wb.close()   # Windows cannot delete a file that is still open


@bp.get("/staff-template")
def staff_template():
    """Download an empty Excel file with the right column headings."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Staff"
    ws.append(["Name", "Email", "WhatsApp", "Designation"])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for col, width in zip("ABCD", (28, 34, 18, 22)):
        ws.column_dimensions[col].width = width

    notes = wb.create_sheet("Instructions")
    for line in [
        "Fill one staff member per row on the 'Staff' sheet. Keep the headings in row 1.",
        "Name and Email are required. The email becomes the person's login.",
        "WhatsApp: 10-digit mobile number (country code optional).",
        "Save as .xlsx and upload it on step 3 of the setup wizard.",
    ]:
        notes.append([line])
    notes.column_dimensions["A"].width = 90

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="staff-import-template.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.post("/staff-import")
def staff_import():
    """Add staff rows from an uploaded Excel file to the draft, for the user to check on step 3."""
    draft = load_draft()
    if 3 > first_open_step(draft):
        return redirect(step_url(first_open_step(draft)))

    upload = request.files.get("file")
    if not upload or not upload.filename.lower().endswith(".xlsx"):
        flash("Please choose an Excel file (.xlsx). You can download the template below.", "error")
        return redirect(url_for(".step", n=3))

    # Save to data/uploads, read it, and always delete it afterwards (CLAUDE.md section 11).
    path = Path(current_app.config["UPLOAD_FOLDER"]) / f"staff-{uuid.uuid4().hex}.xlsx"
    upload.save(path)
    try:
        imported = read_staff_excel(path)
    except Exception:  # any unreadable/corrupt file gets the same friendly message
        flash("Could not read this file. Please use the template and save it as .xlsx.", "error")
        return redirect(url_for(".step", n=3))
    finally:
        path.unlink(missing_ok=True)

    existing = draft.get("staff", [])
    known = {s["email"] for s in existing if s["email"]}
    added = [r for r in imported if not r["email"] or r["email"] not in known]
    draft["staff"] = existing + added
    if 3 in draft["completed"]:
        draft["completed"].remove(3)     # the new rows must be checked and saved again
    save_draft(draft)

    skipped = len(imported) - len(added)
    message = f"{len(added)} staff imported from Excel."
    if skipped:
        message += f" {skipped} skipped because their email was already in the list."
    flash(message + " Check the rows below, then click Save and continue.", "success")
    return redirect(url_for(".step", n=3))


# ============================================================================
# Step 4 - Dashboard boxes
# ============================================================================

def all_modules():
    return get_db().execute(
        "SELECT code, name, colour, text_colour FROM modules WHERE is_custom = 0 ORDER BY sort_order"
    ).fetchall()


def read_boxes(form):
    custom = []
    for name, colour in zip(form.getlist("custom_name"), form.getlist("custom_colour")):
        if v.clean(name):
            custom.append({"name": v.clean(name), "colour": colour})
    return {
        "enabled": form.getlist("enabled"),
        "custom": custom,
        "show_revised": form.get("show_revised") == "1",
    }


def validate_boxes(boxes, _draft=None):
    errors = []
    modules = all_modules()
    codes = {m["code"] for m in modules}
    taken_names = {m["name"].lower() for m in modules}
    if any(code not in codes for code in boxes["enabled"]):
        errors.append("Unknown dashboard box selected - please reload the page.")
    for box in boxes["custom"]:
        if len(box["name"]) > 30:
            errors.append(f"Custom box '{box['name'][:30]}…' - keep the name to 30 characters.")
        if box["name"].lower() in taken_names:
            errors.append(f"There is already a box called '{box['name']}'.")
        taken_names.add(box["name"].lower())
        if box["colour"] not in CUSTOM_COLOURS:
            errors.append(f"Choose a colour for '{box['name']}'.")
    if not boxes["enabled"] and not boxes["custom"]:
        errors.append("Switch on at least one dashboard box.")
    return errors


# ============================================================================
# Step 5 - Email, WhatsApp and backup
# ============================================================================

def _clean_app_password(text):
    """Google shows app passwords as 'abcd efgh ijkl mnop' - remove the spaces."""
    return re.sub(r"\s", "", text or "")


def saved_gmail_password():
    return os.environ.get("GMAIL_APP_PASSWORD", "")


def read_comms(form):
    return {
        "gmail_address": v.clean(form.get("gmail_address")).lower(),
        "gmail_app_password": _clean_app_password(form.get("gmail_app_password")),  # removed before saving the draft
        "country_code": re.sub(r"\D", "", form.get("country_code") or ""),
        "backup_folder": v.clean(form.get("backup_folder")),
        "backup_time": v.clean(form.get("backup_time")),
        "reminder_days": sorted({int(d) for d in form.getlist("reminder_days") if d.isdigit()}, reverse=True),
    }


def validate_comms(comms, _draft=None):
    errors = []
    typed_password = comms.get("gmail_app_password", "")
    if comms["gmail_address"]:
        if not v.is_valid_email(comms["gmail_address"]):
            errors.append("Enter a valid Gmail address, or leave it empty to set up email later.")
        if typed_password and len(typed_password) != 16:
            errors.append("A Gmail App Password has 16 letters. Copy it again from your Google account.")
        if not typed_password and not saved_gmail_password():
            errors.append("Enter the Gmail App Password for this address.")
    if not re.match(r"^\d{1,3}$", comms["country_code"]):
        errors.append("WhatsApp country code should be 1 to 3 digits, e.g. 91 for India.")
    if comms["backup_time"] and not v.is_valid_time(comms["backup_time"]):
        errors.append("Backup time should be in HH:MM format, e.g. 20:00.")
    if any(d not in REMINDER_CHOICES for d in comms["reminder_days"]):
        errors.append("Unknown reminder day selected.")
    if not comms["reminder_days"]:
        errors.append("Choose at least one reminder day.")
    return errors


def save_to_env(values):
    """Write secrets to the .env file (never the database) and use them immediately."""
    env_path = Path(current_app.config["ENV_FILE"])
    env_path.touch(exist_ok=True)
    for key, value in values.items():
        set_key(str(env_path), key, value, quote_mode="never")
        os.environ[key] = value


def after_comms_saved(comms):
    """Step 5 extras: move Gmail details to .env, warn if the backup folder is missing."""
    password = comms.pop("gmail_app_password", "")
    if comms["gmail_address"]:
        values = {"GMAIL_ADDRESS": comms["gmail_address"]}
        if password:
            values["GMAIL_APP_PASSWORD"] = password
        save_to_env(values)
    if comms["backup_folder"] and not Path(comms["backup_folder"]).is_dir():
        flash("Note: the backup folder does not exist yet. That's fine if Google Drive for desktop "
              "is not installed yet - create the folder before backups start (Phase 9).", "warning")


@bp.post("/test-email")
def test_email():
    """Send one test email to the Gmail address itself, using the details typed on step 5."""
    address = v.clean(request.form.get("gmail_address")).lower()
    password = _clean_app_password(request.form.get("gmail_app_password")) or saved_gmail_password()
    if not v.is_valid_email(address):
        return jsonify(ok=False, message="Enter the Gmail address first.")
    if not password:
        return jsonify(ok=False, message="Enter the Gmail App Password first.")
    try:
        send_email(address, password, to=address,
                   subject="Compliance Desk - test email",
                   body="This is a test email from Compliance Desk.\n\n"
                        "If you can read this, Gmail sending is set up correctly.")
    except EmailError as exc:
        return jsonify(ok=False, message=str(exc))
    return jsonify(ok=True, message=f"Test email sent to {address}. Please check that inbox.")


# ============================================================================
# The step pages (1 to 5)
# ============================================================================

def _defaults():
    """What each step shows the first time it is opened."""
    return {
        "firm": {**dict.fromkeys(FIRM_FIELDS, ""), "start_fy": current_financial_year()},
        "partners": [],
        "staff": [],
        "boxes": {"enabled": [m["code"] for m in all_modules()], "custom": [], "show_revised": True},
        "comms": {
            "gmail_address": os.environ.get("GMAIL_ADDRESS", ""),
            "country_code": "91",
            "backup_folder": DEFAULT_BACKUP_FOLDER,
            "backup_time": DEFAULT_BACKUP_TIME,
            "reminder_days": list(REMINDER_CHOICES),
        },
    }


# step number -> (draft key, read form, validate, template, optional extra work after saving)
STEP_HANDLERS = {
    1: ("firm", read_firm, validate_firm, "wizard/step1_firm.html", None),
    2: ("partners", read_partners, validate_partners, "wizard/step2_partners.html", None),
    3: ("staff", read_staff, validate_staff, "wizard/step3_staff.html", None),
    4: ("boxes", read_boxes, validate_boxes, "wizard/step4_boxes.html", None),
    5: ("comms", read_comms, validate_comms, "wizard/step5_comms.html", after_comms_saved),
}


def render_step(num, draft, data, errors, template):
    return render_template(
        template,
        steps=STEPS, current=num, completed=draft["completed"], open_step=first_open_step(draft),
        step_url=step_url, data=data, errors=errors,
        roles=ROLES, fy_choices=financial_year_choices(), modules=all_modules(),
        custom_colours=CUSTOM_COLOURS, reminder_choices=REMINDER_CHOICES,
        password_saved=bool(saved_gmail_password()),
    )


@bp.get("/")
def start():
    return redirect(step_url(first_open_step(load_draft())))


@bp.route("/step/<int:n>", methods=["GET", "POST"])
def step(n):
    if n == 6:
        return redirect(url_for(".finish"))
    if n not in STEP_HANDLERS:
        abort(404)
    draft = load_draft()
    if n > first_open_step(draft):          # cannot skip ahead of unfinished steps
        return redirect(step_url(first_open_step(draft)))

    key, read, validate, template, after_save = STEP_HANDLERS[n]
    if request.method == "POST":
        data = read(request.form)
        errors = validate(data, draft)
        if errors:
            if isinstance(data, dict):
                data.pop("gmail_app_password", None)   # never send a typed password back to the page
            return render_step(n, draft, data, errors, template)
        if after_save:
            after_save(data)
        draft[key] = data
        if n not in draft["completed"]:
            draft["completed"].append(n)
        save_draft(draft)
        return redirect(step_url(first_open_step(draft) if n == LAST_FORM_STEP else n + 1))

    data = draft.get(key, _defaults()[key])
    return render_step(n, draft, data, [], template)


# ============================================================================
# Step 6 - Finish
# ============================================================================

def validate_everything(draft):
    """Check all steps again before writing (data may have changed since each step was saved)."""
    checks = [
        (1, validate_firm(draft["firm"])),
        (2, validate_partners(draft["partners"], draft)),
        (3, validate_staff(draft.get("staff", []), draft)),
        (4, validate_boxes(draft["boxes"])),
        (5, validate_comms(draft["comms"])),
    ]
    errors = [(num, msg) for num, messages in checks for msg in messages]

    # The licence decides how many users the firm may have (CLAUDE.md section 10).
    from .licensing import can_add_users   # imported here: licensing.py uses this file's helpers
    people = len(draft.get("partners", [])) + len(draft.get("staff", []))
    allowed, why = can_add_users(people)
    if not allowed:
        errors.append((2, f"You are adding {people} people. {why}"))
    return errors


def _create_user(db, person, role, country_code):
    password = temporary_password()
    cursor = db.execute(
        "INSERT INTO users (name, email, whatsapp, role, designation, password_hash, must_change_password) "
        "VALUES (?, ?, ?, ?, ?, ?, 1)",
        (person["name"], person["email"], v.with_country_code(person["whatsapp"], country_code),
         role, person["designation"] or None, generate_password_hash(password)),
    )
    db.execute(
        "INSERT INTO audit_log (action, table_name, record_id, details) VALUES ('create', 'users', ?, ?)",
        (cursor.lastrowid, f"Created {ROLE_LABELS[role]} account for {person['email']} in setup wizard"),
    )  # written directly (not via audit()) because nobody is logged in during setup
    return {"name": person["name"], "email": person["email"], "role": ROLE_LABELS[role], "password": password}


def complete_setup(draft):
    """Write everything in one transaction. If anything fails, nothing is saved."""
    db = get_db()
    firm, boxes, comms = draft["firm"], draft["boxes"], draft["comms"]
    accounts = []
    try:
        db.execute(
            "INSERT INTO firm (id, name, frn, gstin, pan, email, phone, address, start_fy) "
            "VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)",
            tuple(firm[f] or None for f in FIRM_FIELDS),
        )
        for person in draft["partners"]:
            accounts.append(_create_user(db, person, person["role"], comms["country_code"]))
        for person in draft.get("staff", []):
            accounts.append(_create_user(db, person, "staff", comms["country_code"]))

        # Dashboard boxes: switch standard ones on/off, then add the custom ones at the end.
        db.execute("UPDATE modules SET enabled = 0 WHERE is_custom = 0")
        for code in boxes["enabled"]:
            db.execute("UPDATE modules SET enabled = 1 WHERE code = ?", (code,))
        next_order = db.execute("SELECT COALESCE(MAX(sort_order), 0) FROM modules").fetchone()[0]
        for i, box in enumerate(boxes["custom"], start=1):
            db.execute(
                "INSERT INTO modules (code, name, colour, text_colour, enabled, is_custom, sort_order) "
                "VALUES (?, ?, ?, '#FFFFFF', 1, 1, ?)",
                (f"custom_{uuid.uuid4().hex[:8]}", box["name"], box["colour"], next_order + i),
            )

        settings = {
            "show_revised_dates": "1" if boxes["show_revised"] else "0",
            "whatsapp_country_code": comms["country_code"],
            "backup_folder": comms["backup_folder"],
            "backup_time": comms["backup_time"],
            "reminder_days": ",".join(str(d) for d in comms["reminder_days"]),
            "setup_complete": "1",
        }
        for key, value in settings.items():
            _set_setting(db, key, value)
        db.execute("DELETE FROM settings WHERE key = 'wizard_draft'")
        db.execute(
            "INSERT INTO audit_log (action, table_name, record_id, details) VALUES ('setup_complete', 'firm', 1, ?)",
            (f"Setup wizard completed for '{firm['name']}' with {len(accounts)} user accounts",),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return accounts


@bp.route("/finish", methods=["GET", "POST"])
def finish():
    draft = load_draft()
    if first_open_step(draft) < 6:
        return redirect(step_url(first_open_step(draft)))

    errors = validate_everything(draft)
    if request.method == "POST" and not errors:
        accounts = complete_setup(draft)
        # Shown once only. 'no-store' stops the browser keeping a copy (e.g. via the Back button).
        response = make_response(render_template("wizard/done.html", accounts=accounts, firm=draft["firm"]))
        response.headers["Cache-Control"] = "no-store"
        return response

    return render_template(
        "wizard/step6_finish.html",
        steps=STEPS, current=6, completed=draft["completed"], open_step=6, step_url=step_url,
        draft=draft, errors=[msg for _, msg in errors], error_steps=sorted({n for n, _ in errors}),
        roles=ROLE_LABELS, modules=all_modules(), password_saved=bool(saved_gmail_password()),
    )
