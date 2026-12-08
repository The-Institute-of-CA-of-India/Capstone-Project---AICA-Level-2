"""Settings -> Firm details (Admin only, CLAUDE.md section 8 item 12).

The same fields and the same checks as step 1 of the setup wizard (PAN, GSTIN with check digit,
GSTIN containing the PAN, FRN, email, phone), so the firm's details can be corrected later.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from .audit import audit
from .auth import roles_required
from .db import get_db
from .setup_wizard import FIRM_FIELDS, financial_year_choices, read_firm, validate_firm

bp = Blueprint("firm", __name__, url_prefix="/settings/firm")


def _firm():
    row = get_db().execute("SELECT * FROM firm WHERE id = 1").fetchone()
    return {f: (row[f] or "") for f in FIRM_FIELDS} if row else dict.fromkeys(FIRM_FIELDS, "")


@bp.route("", methods=["GET", "POST"])
@roles_required("admin")
def firm_page():
    data, errors = _firm(), []
    if request.method == "POST":
        old = data
        data = read_firm(request.form)
        errors = validate_firm(data)
        if not errors:
            db = get_db()
            db.execute(
                "UPDATE firm SET name = ?, frn = ?, gstin = ?, pan = ?, email = ?, phone = ?, address = ?, "
                "start_fy = ? WHERE id = 1",
                tuple(data[f] or None for f in FIRM_FIELDS),
            )
            changes = [f"{f}: {old[f] or '-'} -> {data[f] or '-'}" for f in FIRM_FIELDS if old[f] != data[f]]
            audit("update", "firm", 1, "; ".join(changes) or "no changes")
            db.commit()
            flash("Firm details saved." if changes else "Nothing changed.", "success" if changes else "info")
            return redirect(url_for(".firm_page"))
    years = financial_year_choices()
    if data["start_fy"] and data["start_fy"] not in years:
        years = [data["start_fy"]] + years             # keep an older starting year selectable
    return render_template("admin/firm.html", data=data, errors=errors, fy_choices=years)
