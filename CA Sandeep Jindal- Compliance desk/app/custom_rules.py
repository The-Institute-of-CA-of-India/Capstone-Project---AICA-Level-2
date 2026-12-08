"""Settings -> Rules -> "+ Add a compliance": the firm's OWN compliances, for any box (including
custom boxes), e.g. a state professional-tax return.

The admin chooses how often it falls due from simple choices; the program turns that into the same
short rule code the standard compliances use (see duedates.py) and shows the next due dates before
saving, so mistakes are caught. Standard compliances cannot be edited here (their names are how the
program recognises them); the firm's own can be edited, switched off, or deleted while unused.
"""
import re
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .clients import CLIENT_TYPES
from .db import get_db

bp = Blueprint("custom_rules", __name__, url_prefix="/settings/rules")

# pattern -> (label shown, frequency stored, how many dates it needs)
PATTERNS = {
    "monthly": ("Every month – on a day of the next month", "monthly", 0),
    "quarterly": ("Every quarter – on a day of the month after the quarter", "quarterly", 0),
    "half_yearly": ("Every half-year – one date for Apr–Sep, one for Oct–Mar", "half-yearly", 2),
    "yearly": ("Every year – a date after the financial year ends", "yearly", 1),
    "fixed": ("Four dates a year – one after each quarter (Apr–Jun, Jul–Sep, Oct–Dec, Jan–Mar)", "quarterly", 4),
}
DATE_RE = re.compile(r"^\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*$")      # DD-MM, e.g. 31-10


def _rule_or_404(rule_id, own_only=True):
    rule = get_db().execute("SELECT * FROM compliance_rules WHERE id = ?", (rule_id,)).fetchone()
    if rule is None or (own_only and rule["name"] in dd.SEEDED_NAMES):
        abort(404)
    return rule


def _modules():
    return get_db().execute("SELECT id, name, colour FROM modules ORDER BY sort_order").fetchall()


# ============================================================================
# From the form to a rule code, and back
# ============================================================================

def parse_dd_mm(text):
    """'31-10' -> '10-31' (MM-DD, the order rule codes use), or None if it is not a real date."""
    match = DATE_RE.match(text or "")
    if not match:
        return None
    day, month = int(match.group(1)), int(match.group(2))
    try:
        date(2024, month, day)               # 2024 is a leap year, so 29-02 is accepted
    except ValueError:
        return None
    return f"{month:02d}-{day:02d}"


def read_form(form):
    return {
        "name": v.clean(form.get("name")),
        "module_id": v.clean(form.get("module_id")),
        "applies_to": [t for t in form.getlist("applies_to") if t in CLIENT_TYPES],
        "pattern": form.get("pattern", "monthly"),
        "day": v.clean(form.get("day")),
        "dates": [v.clean(form.get(f"date{i}")) for i in range(1, 5)],
        "later": form.get("later") == "1",
    }


def build_rule(data):
    """Turn the form into (due_rule code, frequency, errors)."""
    errors = []
    if data["pattern"] not in PATTERNS:
        return None, None, ["Choose how often it falls due."]
    _label, frequency, how_many_dates = PATTERNS[data["pattern"]]
    if data["pattern"] in ("monthly", "quarterly"):
        if not (data["day"].isdigit() and 1 <= int(data["day"]) <= 31):
            return None, frequency, ["Enter the day of the month (1 to 31)."]
        return f"{data['pattern']}:{int(data['day'])}", frequency, []

    codes = [parse_dd_mm(text) for text in data["dates"][:how_many_dates]]
    if any(c is None for c in codes):
        errors.append(f"Enter {how_many_dates} date{'s' if how_many_dates > 1 else ''} as DD-MM, e.g. 31-10.")
        return None, frequency, errors
    if data["pattern"] == "yearly":
        return f"after_fy:{codes[0]}" + ("+1" if data["later"] else ""), frequency, []
    return f"{data['pattern']}:{','.join(codes)}", frequency, []


def form_from_rule(rule):
    """Fill the form from a saved rule (for editing)."""
    kind, _, spec = rule["due_rule"].partition(":")
    data = {"name": rule["name"], "module_id": str(rule["module_id"]),
            "applies_to": (rule["applies_to"] or "").split(","), "pattern": "monthly", "day": "",
            "dates": ["", "", "", ""], "later": False}

    def dd_mm(code):
        month, day = code.split("-")
        return f"{int(day):02d}-{int(month):02d}"

    if kind in ("monthly", "quarterly") and spec.isdigit():
        data.update(pattern=kind, day=spec)
    elif kind in ("half_yearly", "fixed"):
        dates = [dd_mm(c) for c in spec.split(",")]
        data.update(pattern=kind, dates=dates + [""] * (4 - len(dates)))
    elif kind == "after_fy":
        code, _, extra = spec.partition("+")
        data.update(pattern="yearly", dates=[dd_mm(code), "", "", ""], later=bool(extra))
    return data


def check(data, rule_id=None):
    errors = []
    if not data["name"]:
        errors.append("Enter the name of the compliance.")
    elif data["name"] in dd.SEEDED_NAMES:
        errors.append("That is the name of a standard compliance – choose another name.")
    elif get_db().execute("SELECT 1 FROM compliance_rules WHERE name = ? AND id != ?",
                          (data["name"], rule_id or 0)).fetchone():
        errors.append("There is already a compliance with that name.")
    if data["module_id"] not in {str(m["id"]) for m in _modules()}:
        errors.append("Choose the box it belongs to.")
    if not data["applies_to"]:
        errors.append("Tick at least one client type it applies to.")
    due_rule, frequency, rule_errors = build_rule(data)
    return due_rule, frequency, errors + rule_errors


def preview(due_rule):
    """The next due dates, so the admin can check before saving."""
    if not due_rule:
        return []
    start = dd.fy_of(dd.today())
    periods = dd.periods_for(due_rule, start) + dd.periods_for(due_rule, start + 1)
    upcoming = [p for p in periods if p.due >= dd.today()]
    return upcoming[:6]


# ============================================================================
# Pages
# ============================================================================

def _render(data, errors, due_rule, rule=None):
    return render_template("rules/custom_form.html", data=data, errors=errors, rule=rule, patterns=PATTERNS,
                           modules=_modules(), types=CLIENT_TYPES, preview=preview(due_rule) if not errors else [],
                           describe=dd.describe(due_rule) if due_rule and not errors else "")


@bp.route("/new", methods=["GET", "POST"])
@roles_required("admin")
def rule_new():
    if request.method == "GET":
        data = {"name": "", "module_id": request.args.get("module", ""), "applies_to": list(CLIENT_TYPES),
                "pattern": "monthly", "day": "", "dates": ["", "", "", ""], "later": False}
        return _render(data, [], None)
    data = read_form(request.form)
    due_rule, frequency, errors = check(data)
    if errors or request.form.get("action") == "preview":
        return _render(data, errors, due_rule)
    db = get_db()
    cursor = db.execute(
        "INSERT INTO compliance_rules (module_id, name, frequency, due_rule, applies_to, needs_verification, notes) "
        "VALUES (?, ?, ?, ?, ?, 0, ?)",
        (int(data["module_id"]), data["name"], frequency, due_rule, ",".join(data["applies_to"]),
         f"Added by {g.user['name']} on {dd.today():%d %b %Y}"),
    )
    audit("create", "compliance_rules", cursor.lastrowid, f"Added compliance '{data['name']}' ({dd.describe(due_rule)})")
    db.commit()
    flash(f"'{data['name']}' added. Tick it on the clients it applies to; their deadlines are then created.", "success")
    return redirect(url_for("rules.rules_page"))


@bp.route("/<int:rule_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def rule_edit(rule_id):
    rule = _rule_or_404(rule_id)
    if request.method == "GET":
        data = form_from_rule(rule)
        return _render(data, [], rule["due_rule"], rule)
    data = read_form(request.form)
    due_rule, frequency, errors = check(data, rule_id)
    if errors or request.form.get("action") == "preview":
        return _render(data, errors, due_rule, rule)
    db = get_db()
    db.execute("UPDATE compliance_rules SET module_id = ?, name = ?, frequency = ?, due_rule = ?, applies_to = ? "
               "WHERE id = ?", (int(data["module_id"]), data["name"], frequency, due_rule,
                                ",".join(data["applies_to"]), rule_id))
    audit("update", "compliance_rules", rule_id,
          f"Edited compliance '{data['name']}': {dd.describe(rule['due_rule'])} -> {dd.describe(due_rule)}")
    db.commit()
    flash(f"'{data['name']}' saved. New deadlines use the new dates; tasks already created keep theirs.", "success")
    return redirect(url_for("rules.rules_page"))


@bp.post("/<int:rule_id>/delete")
@roles_required("admin")
def rule_delete(rule_id):
    rule = _rule_or_404(rule_id)
    db = get_db()
    if db.execute("SELECT 1 FROM tasks WHERE rule_id = ? LIMIT 1", (rule_id,)).fetchone():
        flash(f"'{rule['name']}' already has tasks, so it cannot be deleted. Switch it off instead.", "error")
        return redirect(url_for(".rule_edit", rule_id=rule_id))
    db.execute("DELETE FROM client_compliances WHERE rule_id = ?", (rule_id,))
    db.execute("DELETE FROM compliance_rules WHERE id = ?", (rule_id,))
    audit("delete", "compliance_rules", rule_id, f"Deleted compliance '{rule['name']}'")
    db.commit()
    flash(f"'{rule['name']}' deleted.", "success")
    return redirect(url_for("rules.rules_page"))
