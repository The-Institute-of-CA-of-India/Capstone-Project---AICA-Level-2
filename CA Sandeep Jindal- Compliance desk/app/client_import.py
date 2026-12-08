"""Bulk import of clients from Excel (.xlsx) or Word (.docx) - CLAUDE.md section 8, item 6.

The four steps:
1. Upload  - the file is read once into a temporary "import job" (JSON in data/uploads/)
             and the uploaded file itself is deleted straight away.
2. Map     - say which column is which (the app pre-selects its best guess).
3. Preview - every row is checked: OK, Warning (imported but flagged) or Error (skipped).
4. Confirm - only now are clients saved, in one transaction; the job file is then deleted.
"""
import json
import re
import time
import uuid
from io import BytesIO
from pathlib import Path

from docx import Document
from flask import (Blueprint, current_app, flash, g, redirect, render_template, request, send_file,
                   session, url_for)
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .clients import (CLIENT_TYPES, MANAGE_ROLES, active_rules, assignable_users, check_client,
                      fill_pan_from_gstin, preset_rule_ids, save_client)
from .db import get_db

bp = Blueprint("clients_import", __name__, url_prefix="/clients/import")

MAX_ROWS = 2000
JOB_MAX_AGE_SECONDS = 24 * 60 * 60     # forgotten import jobs are cleaned up after a day

# Fields a column can be mapped to: key -> label shown on the mapping screen.
FIELDS = {
    "name": "Client name", "type": "Type", "pan": "PAN", "gstin": "GSTIN", "email": "Email",
    "mobile": "Mobile", "contact_person": "Contact person", "assigned_staff": "Assigned staff",
    "gst": "GST (Monthly / QRMP)", "tds": "TDS (Yes/No)", "tcs": "TCS (Yes/No)",
    "advance_tax": "Advance tax (Yes/No)", "tax_audit": "Tax audit (Yes/No)",
    "itr": "ITR (ITR-1/2, ITR-3/4, Audit, TP)",
}
TEMPLATE_HEADERS = ["Name", "Type", "PAN", "GSTIN", "Email", "Mobile", "Contact person", "Assigned staff",
                    "GST", "TDS", "TCS", "Advance tax", "Tax audit", "ITR"]

# Column headings we recognise (letters and digits only, lower case) -> field.
HEADER_GUESSES = {
    "name": "name", "clientname": "name", "client": "name", "partyname": "name", "nameofclient": "name",
    "type": "type", "clienttype": "type", "constitution": "type", "entitytype": "type", "status": "type",
    "pan": "pan", "panno": "pan", "pannumber": "pan",
    "gstin": "gstin", "gstno": "gstin", "gstinno": "gstin", "gstnumber": "gstin", "gstinnumber": "gstin",
    "email": "email", "emailid": "email", "emailaddress": "email", "mail": "email",
    "mobile": "mobile", "mobileno": "mobile", "mobilenumber": "mobile", "phone": "mobile",
    "contactno": "mobile", "whatsapp": "mobile",
    "contactperson": "contact_person", "contact": "contact_person", "contactname": "contact_person",
    "assignedstaff": "assigned_staff", "staff": "assigned_staff", "assignedto": "assigned_staff",
    "handledby": "assigned_staff",
    "gst": "gst", "gstscheme": "gst", "gstfiling": "gst", "gstreturns": "gst",
    "tds": "tds", "tdsdeductor": "tds", "tcs": "tcs", "tcscollector": "tcs",
    "advancetax": "advance_tax", "taxaudit": "tax_audit", "audit": "tax_audit",
    "itr": "itr", "itrtype": "itr", "itrform": "itr",
}

# Words people use for client types -> our type.
TYPE_WORDS = {
    "individual": "individual", "proprietor": "individual", "proprietorship": "individual",
    "person": "individual", "huf": "HUF", "hinduundividedfamily": "HUF",
    "firm": "firm", "partnership": "firm", "partnershipfirm": "firm",
    "llp": "LLP", "limitedliabilitypartnership": "LLP",
    "company": "company", "pvtltd": "company", "privatelimited": "company",
    "privatelimitedcompany": "company", "ltd": "company", "limited": "company",
    "publiclimited": "company", "opc": "company", "trust": "trust",
}
YES_WORDS, NO_WORDS = {"yes", "y", "true", "1"}, {"no", "n", "false", "0", ""}
GST_WORDS = {"monthly": "gst_monthly", "m": "gst_monthly", "qrmp": "gst_qrmp",
             "quarterly": "gst_qrmp", "q": "gst_qrmp"}
ITR_WORDS = {"itr12": "itr12", "itr1": "itr12", "itr2": "itr12", "itr34": "itr34", "itr3": "itr34",
             "itr4": "itr34", "audit": "itr_audit", "auditcase": "itr_audit", "itraudit": "itr_audit",
             "tp": "itr_tp", "transferpricing": "itr_tp"}
YES_NO_PRESETS = {"tds": "tds", "tcs": "tcs", "advance_tax": "advance_tax", "tax_audit": "tax_audit"}


def _key(text):
    """'GSTIN No.' -> 'gstinno': lower case, letters and digits only (for matching words)."""
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


# ============================================================================
# Reading files
# ============================================================================

def read_xlsx(path):
    """First sheet: the first non-empty row is the heading row; the rest are data."""
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = [[v.cell_text(c) for c in row] for row in wb.worksheets[0].iter_rows(values_only=True)]
    finally:
        wb.close()   # Windows cannot delete a file that is still open
    return _split_table(rows)


def read_docx(path):
    """First table in the Word document; its first row is the heading row."""
    document = Document(path)
    if not document.tables:
        raise ValueError("No table was found in the Word file.")
    rows = [[cell.text.strip() for cell in row.cells] for row in document.tables[0].rows]
    return _split_table(rows)


def _split_table(rows):
    """Return (headings, data rows with their row numbers), dropping blank rows and empty columns."""
    numbered = [(n, r) for n, r in enumerate(rows, start=1) if any(c.strip() for c in r)]
    if len(numbered) < 2:
        raise ValueError("The file needs a heading row and at least one client row.")
    (_, headings), data = numbered[0], numbered[1:]
    width = max(len(r) for _, r in numbered)
    keep = [i for i in range(width)
            if (i < len(headings) and headings[i].strip()) or any(i < len(r) and r[i].strip() for _, r in data)]
    headings = [(headings[i].strip() if i < len(headings) else "") or f"Column {i + 1}" for i in keep]
    data = [{"row": n, "cells": [r[i] if i < len(r) else "" for i in keep]} for n, r in data]
    return headings, data


def guess_mapping(headings):
    """Pre-select a field for each column whose heading we recognise (each field used once)."""
    mapping, used = {}, set()
    for i, heading in enumerate(headings):
        field = HEADER_GUESSES.get(_key(heading))
        if field and field not in used:
            mapping[str(i)] = field
            used.add(field)
    return mapping


# ============================================================================
# Import jobs (temporary JSON files in data/uploads)
# ============================================================================

def _uploads():
    return Path(current_app.config["UPLOAD_FOLDER"])


def _job_path(job_id):
    # job_id is always a uuid we generated; re-check its shape so it can never point elsewhere.
    if not re.fullmatch(r"[0-9a-f]{32}", job_id or ""):
        return None
    return _uploads() / f"import-{job_id}.json"


def load_job():
    path = _job_path(session.get("import_job"))
    if path is None or not path.exists():
        return None, None
    return path, json.loads(path.read_text(encoding="utf-8"))


def save_job(path, job):
    path.write_text(json.dumps(job), encoding="utf-8")


def delete_job():
    path = _job_path(session.pop("import_job", None))
    if path:
        path.unlink(missing_ok=True)


def _clean_old_jobs():
    """Remove import jobs that were never finished or cancelled."""
    now = time.time()
    for path in _uploads().glob("import-*.json"):
        if now - path.stat().st_mtime > JOB_MAX_AGE_SECONDS:
            path.unlink(missing_ok=True)


# ============================================================================
# Checking every row (the preview)
# ============================================================================

def parse_type(text):
    return TYPE_WORDS.get(_key(text))


def staff_lookup():
    """Match 'Assigned staff' by name or email (not case-sensitive)."""
    lookup = {}
    for u in assignable_users():
        lookup[u["name"].strip().lower()] = u["id"]
        lookup[u["email"].lower()] = u["id"]
    return lookup


def compliance_rule_ids(rec, presets):
    """Turn the GST / TDS / TCS / Advance tax / Tax audit / ITR columns into rule ids."""
    ids, errors = set(), []
    gst = _key(rec.get("gst"))
    if gst and gst not in ("no", "n", "none", "na"):
        if gst in GST_WORDS:
            ids.update(presets[GST_WORDS[gst]]["ids"])
        else:
            errors.append(f"GST should be Monthly, QRMP or blank (found '{rec['gst']}').")
    for field, preset in YES_NO_PRESETS.items():
        answer = _key(rec.get(field))
        if answer in YES_WORDS:
            ids.update(presets[preset]["ids"])
        elif answer not in NO_WORDS:
            errors.append(f"{FIELDS[field].split(' (')[0]} should be Yes or No (found '{rec[field]}').")
    itr = _key(rec.get("itr"))
    if itr and itr not in ("no", "none", "na"):
        if itr in ITR_WORDS:
            ids.update(presets[ITR_WORDS[itr]]["ids"])
        else:
            errors.append(f"ITR should be ITR-1/2, ITR-3/4, Audit or TP (found '{rec['itr']}').")
    return sorted(ids), errors


def analyse(job):
    """Check every row. Returns a list of results with status 'ok', 'warning' or 'error'."""
    db = get_db()
    rules = active_rules()
    rules_by_id = {r["id"]: r for r in rules}
    presets = preset_rule_ids(rules)
    staff = staff_lookup()
    valid_users = set(staff.values())
    default_type = job.get("default_type", "")
    seen = {"pan": {}, "gstin": {}}          # within this file: value -> first row number

    def find_clash(field, value):
        """Duplicate in the database, or earlier in this same file."""
        sql = {"pan": "SELECT name FROM clients WHERE pan = ?",
               "gstin": "SELECT name FROM clients WHERE gstin = ?"}[field]
        row = db.execute(sql, (value,)).fetchone()
        if row:
            return row["name"]
        if value in seen[field]:
            return f"row {seen[field][value]} of this file"
        return None

    results = []
    for item in job["rows"]:
        rec = {field: v.clean(item["cells"][int(col)]) for col, field in job["mapping"].items()}
        data = {
            "name": rec.get("name", ""),
            "pan": rec.get("pan", "").upper().replace(" ", ""),
            "gstin": rec.get("gstin", "").upper().replace(" ", ""),
            "email": rec.get("email", "").lower(),
            "mobile": rec.get("mobile", ""),
            "contact_person": rec.get("contact_person", ""),
            "assigned_user_id": None,
        }
        notes = []
        if fill_pan_from_gstin(data):
            notes.append("PAN taken from the GSTIN.")

        # Type: from the column, else guessed from the PAN, else the default chosen on the mapping screen.
        typed = rec.get("type", "")
        data["type"] = parse_type(typed) if typed else (v.type_from_pan(data["pan"], data["name"]) or default_type)
        type_error = []
        if typed and not data["type"]:
            type_error = [f"Unknown type '{typed}' - use Individual, HUF, Firm, LLP, Company or Trust."]
        elif not data["type"]:
            type_error = ["Type is missing and could not be worked out from the PAN - "
                          "fill the Type column, or choose a default type on the mapping screen."]
        if not typed and data["type"] and data["type"] != default_type:
            notes.append(f"Type taken from the PAN: {CLIENT_TYPES[data['type']]}.")

        staff_text = rec.get("assigned_staff", "")
        staff_warning = []
        if staff_text:
            data["assigned_user_id"] = staff.get(staff_text.lower())
            if data["assigned_user_id"] is None:
                staff_warning.append(f"Staff '{staff_text}' not found - client will be unassigned.")

        rule_ids, rule_errors = compliance_rule_ids(rec, presets)
        errors, warnings = check_client(data, rule_ids, find_clash, rules_by_id, valid_users)
        errors = type_error + [e for e in errors if not (type_error and e.startswith("Choose the client type"))]
        errors += rule_errors
        warnings += staff_warning

        for field in ("pan", "gstin"):
            if data[field] and data[field] not in seen[field]:
                seen[field][data[field]] = item["row"]

        results.append({
            "row": item["row"], "data": data, "rule_ids": rule_ids,
            "rule_names": [rules_by_id[r]["name"] for r in rule_ids if r in rules_by_id],
            "staff_name": staff_text if data["assigned_user_id"] else "",
            "errors": errors, "warnings": warnings, "notes": notes,
            "status": "error" if errors else ("warning" if warnings else "ok"),
        })
    return results


# ============================================================================
# Pages
# ============================================================================

@bp.get("")
@roles_required(*MANAGE_ROLES)
def upload_page():
    return render_template("clients/import_upload.html")


@bp.get("/template")
@roles_required(*MANAGE_ROLES)
def template():
    """Download an Excel template with dropdowns for Type, GST, Yes/No and ITR columns."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Clients"
    ws.append(TEMPLATE_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
    for col, width in zip("ABCDEFGHIJKLMN", (32, 14, 14, 20, 30, 15, 20, 20, 10, 8, 8, 12, 10, 10)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"

    dropdowns = {"B": "Individual,HUF,Firm,LLP,Company,Trust", "I": "Monthly,QRMP",
                 "J": "Yes,No", "K": "Yes,No", "L": "Yes,No", "M": "Yes,No", "N": "ITR-1/2,ITR-3/4,Audit,TP"}
    for col, choices in dropdowns.items():
        rule = DataValidation(type="list", formula1=f'"{choices}"', allow_blank=True)
        ws.add_data_validation(rule)
        rule.add(f"{col}2:{col}{MAX_ROWS + 1}")

    notes = wb.create_sheet("Instructions")
    for line in [
        "One client per row on the 'Clients' sheet. Keep the headings in row 1.",
        "Name is required. Type can be left blank if the PAN is given (it is worked out from the PAN).",
        "PAN: AAAAA9999A. GSTIN: 15 characters and must contain the PAN. If only GSTIN is given, PAN is taken from it.",
        "Assigned staff: the staff member's name or email exactly as in Compliance Desk.",
        "GST: Monthly or QRMP (blank = no GST). TDS / TCS / Advance tax / Tax audit: Yes or No.",
        "ITR: ITR-1/2, ITR-3/4, Audit or TP (blank = none).",
        "Nothing is saved until you check the preview and click Import.",
    ]:
        notes.append([line])
    notes.column_dimensions["A"].width = 110

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="client-import-template.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.post("/upload")
@roles_required(*MANAGE_ROLES)
def upload():
    upload_file = request.files.get("file")
    name = (upload_file.filename or "").lower() if upload_file else ""
    if not name.endswith((".xlsx", ".docx")):
        flash("Please choose an Excel (.xlsx) or Word (.docx) file.", "error")
        return redirect(url_for(".upload_page"))

    _clean_old_jobs()
    delete_job()                                   # forget any earlier unfinished import
    path = _uploads() / f"upload-{uuid.uuid4().hex}{Path(name).suffix}"
    upload_file.save(path)
    try:
        headings, rows = read_xlsx(path) if name.endswith(".xlsx") else read_docx(path)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for(".upload_page"))
    except Exception:  # corrupt or password-protected files all get the same friendly message
        flash("Could not read this file. Please use the template, or save the file again as .xlsx / .docx.", "error")
        return redirect(url_for(".upload_page"))
    finally:
        path.unlink(missing_ok=True)               # the uploaded file is never kept (CLAUDE.md section 11)

    if len(rows) > MAX_ROWS:
        flash(f"The file has {len(rows)} rows. Please import at most {MAX_ROWS} at a time.", "error")
        return redirect(url_for(".upload_page"))

    job_id = uuid.uuid4().hex
    save_job(_job_path(job_id), {"filename": upload_file.filename, "headings": headings, "rows": rows,
                                 "mapping": guess_mapping(headings), "default_type": ""})
    session["import_job"] = job_id
    return redirect(url_for(".map_columns"))


@bp.route("/map", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def map_columns():
    path, job = load_job()
    if job is None:
        flash("Please upload a file first.", "info")
        return redirect(url_for(".upload_page"))

    errors = []
    if request.method == "POST":
        mapping = {}
        for i in range(len(job["headings"])):
            field = request.form.get(f"col_{i}", "")
            if field in FIELDS:
                if field in mapping.values():
                    errors.append(f"'{FIELDS[field]}' is chosen for more than one column.")
                mapping[str(i)] = field
        if "name" not in mapping.values():
            errors.append("Choose which column holds the client name.")
        default_type = request.form.get("default_type", "")
        job["mapping"] = mapping
        job["default_type"] = default_type if default_type in CLIENT_TYPES else ""
        if not errors:
            save_job(path, job)
            return redirect(url_for(".preview"))

    samples = [[r["cells"][i] for r in job["rows"][:3]] for i in range(len(job["headings"]))]
    return render_template("clients/import_map.html", job=job, samples=samples, fields=FIELDS,
                           types=CLIENT_TYPES, errors=errors)


@bp.get("/preview")
@roles_required(*MANAGE_ROLES)
def preview():
    _path, job = load_job()
    if job is None or "name" not in job["mapping"].values():
        return redirect(url_for(".upload_page"))
    results = analyse(job)
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("ok", "warning", "error")}
    return render_template("clients/import_preview.html", job=job, results=results, counts=counts,
                           types=CLIENT_TYPES)


@bp.post("/confirm")
@roles_required(*MANAGE_ROLES)
def confirm():
    _path, job = load_job()
    if job is None:
        flash("This import has already finished or was cancelled.", "info")
        return redirect(url_for("clients.clients_list"))

    # Check again: someone may have added clients since the preview was shown.
    results = [r for r in analyse(job) if r["status"] != "error"]
    db = get_db()
    try:
        tasks_created = 0
        for r in results:
            client_id = save_client(db, r["data"], r["rule_ids"])
            audit("create", "clients", client_id,
                  f"Imported client '{r['data']['name']}' from {job['filename']} (row {r['row']})")
            tasks_created += dd.sync_client_tasks(db, client_id, g.user["id"])[0]   # upcoming deadlines
        audit("import", "clients", None,
              f"Imported {len(results)} clients from {job['filename']}; {tasks_created} upcoming deadlines created")
        db.commit()
    except Exception:
        db.rollback()
        raise
    delete_job()
    flash(f"Imported {len(results)} clients from {job['filename']} "
          f"and created {tasks_created} upcoming deadlines.", "success")
    return redirect(url_for("clients.clients_list"))


@bp.post("/cancel")
@roles_required(*MANAGE_ROLES)
def cancel():
    delete_job()
    flash("Import cancelled. Nothing was saved.", "info")
    return redirect(url_for("clients.clients_list"))
