"""Settings -> Rules & revised dates, and Settings -> Generate tasks (Admin only).

- Rules: see each standard compliance in plain words, tick it as checked against the current
  CBIC/CBDT notification, switch it on or off.
- Revised dates: when a deadline is extended, enter the new date once; every open task for
  that rule and period moves to it, and the dashboard shows "Original -> Revised".
- Generate tasks: create a whole financial year's deadlines for every active client.
"""
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db, get_setting

bp = Blueprint("rules", __name__, url_prefix="/settings")


def _rules():
    return get_db().execute(
        "SELECT r.*, m.name AS module_name, m.colour, m.text_colour, m.code AS module_code "
        "FROM compliance_rules r JOIN modules m ON m.id = r.module_id ORDER BY m.sort_order, r.id"
    ).fetchall()


def _get_rule(rule_id):
    rule = get_db().execute(
        "SELECT r.*, m.code AS module_code FROM compliance_rules r JOIN modules m ON m.id = r.module_id "
        "WHERE r.id = ?", (rule_id,)
    ).fetchone()
    if rule is None:
        abort(404)
    return rule


def year_choices():
    """Previous, current and next financial year (as start years)."""
    current = dd.fy_of(dd.today())
    return [current - 1, current, current + 1]


def _chosen_year(value):
    return int(value) if value and value.isdigit() and int(value) in year_choices() else dd.fy_of(dd.today())


def _periods(rule, start_year):
    """Periods of a rule for the revised-date dropdown. For the by-state GST rule the later
    (24th) date is shown, so an extension is always later than both standard dates."""
    gstin = "07" if rule["due_rule"].startswith("quarterly_by_state") else None
    return dd.periods_for(rule["due_rule"], start_year, gstin, rule["module_code"] in dd.INCOME_TAX_MODULES)


# ============================================================================
# Rules and revised dates
# ============================================================================

@bp.get("/rules")
@roles_required("admin")
def rules_page():
    start_year = _chosen_year(request.args.get("fy"))
    rules = _rules()
    overrides = get_db().execute(
        "SELECT o.*, r.name AS rule_name, u.name AS entered_by_name FROM due_date_overrides o "
        "JOIN compliance_rules r ON r.id = o.rule_id LEFT JOIN users u ON u.id = o.entered_by "
        "ORDER BY o.revised_date DESC"
    ).fetchall()
    # Labels for the stored period keys, so the list can say "Nov 2026" instead of "2026-11".
    labels = {o["id"]: _period_label(_get_rule(o["rule_id"]), o["period"]) for o in overrides}
    targets = [(r, _periods(r, start_year)) for r in rules if r["active"]]
    return render_template(
        "rules/rules.html", rules=rules, describe=dd.describe, overrides=overrides, labels=labels,
        seeded=dd.SEEDED_NAMES, hints=dd.RULE_HINTS,
        targets=targets, start_year=start_year, years=year_choices(), fy_text=dd.fy_text,
        unchecked=sum(1 for r in rules if r["needs_verification"]),
        show_revised=get_setting("show_revised_dates", "1") == "1",
    )


def _period_label(rule, period_key):
    """Find the readable label of a stored period key by trying the nearby financial years."""
    for start_year in range(dd.fy_of(dd.today()) - 3, dd.fy_of(dd.today()) + 3):
        for p in _periods(rule, start_year):
            if p.key == period_key:
                return p.label
    return period_key


@bp.post("/rules/<int:rule_id>/checked")
@roles_required("admin")
def rule_checked(rule_id):
    """The admin confirms this rule matches the current CBIC/CBDT notification."""
    rule = _get_rule(rule_id)
    db = get_db()
    note = f"Checked by {g.user['name']} on {dd.today():%d %b %Y}"
    db.execute("UPDATE compliance_rules SET needs_verification = 0, notes = ? WHERE id = ?", (note, rule_id))
    audit("verify", "compliance_rules", rule_id, f"Marked '{rule['name']}' as checked")
    db.commit()
    flash(f"'{rule['name']}' marked as checked.", "success")
    return redirect(url_for(".rules_page"))


@bp.post("/rules/<int:rule_id>/active")
@roles_required("admin")
def rule_toggle_active(rule_id):
    """Switch a rule off (no new tasks are created for it) or back on. Existing tasks stay."""
    rule = _get_rule(rule_id)
    new_state = 0 if rule["active"] else 1
    db = get_db()
    db.execute("UPDATE compliance_rules SET active = ? WHERE id = ?", (new_state, rule_id))
    audit("update", "compliance_rules", rule_id, f"{'Switched on' if new_state else 'Switched off'} '{rule['name']}'")
    db.commit()
    flash(f"'{rule['name']}' is now {'on' if new_state else 'off'}.", "success")
    return redirect(url_for(".rules_page"))


@bp.post("/revised-dates")
@roles_required("admin")
def add_override():
    """Enter a revised (extended) date for one rule and period."""
    target = request.form.get("target", "")
    revised_text = v.clean(request.form.get("revised_date"))
    notification = v.clean(request.form.get("notification_ref"))
    start_year = _chosen_year(request.form.get("fy"))

    rule_part, _, period_key = target.partition("|")
    rule = _get_rule(int(rule_part)) if rule_part.isdigit() else None
    period = next((p for p in _periods(rule, start_year) if p.key == period_key), None) if rule else None
    try:
        revised = date.fromisoformat(revised_text)
    except ValueError:
        revised = None

    error = None
    if period is None:
        error = "Choose the compliance and period that was extended."
    elif revised is None:
        error = "Enter the revised date."
    elif revised <= period.due:
        error = f"The revised date must be later than the standard date ({period.due:%d %b %Y})."
    if error:
        flash(error, "error")
        return redirect(url_for(".rules_page", fy=start_year))

    db = get_db()
    updated = dd.set_override(db, rule["id"], period.key, period.due.isoformat(), revised.isoformat(),
                              notification, g.user["id"])
    audit("revised_date", "compliance_rules", rule["id"],
          f"{rule['name']} – {period.label}: {period.due:%d %b %Y} -> {revised:%d %b %Y}"
          f"{' (' + notification + ')' if notification else ''}; {updated} open tasks updated")
    db.commit()
    flash(f"Revised date saved: {rule['name']} – {period.label} is now due {revised:%d %b %Y}. "
          f"{updated} open task{'' if updated == 1 else 's'} updated.", "success")
    return redirect(url_for(".rules_page", fy=start_year))


@bp.post("/revised-dates/<int:override_id>/delete")
@roles_required("admin")
def delete_override(override_id):
    db = get_db()
    override = db.execute(
        "SELECT o.*, r.name AS rule_name FROM due_date_overrides o JOIN compliance_rules r ON r.id = o.rule_id "
        "WHERE o.id = ?", (override_id,)
    ).fetchone()
    if override is None:
        abort(404)
    updated = dd.remove_override(db, override)
    audit("revised_date_removed", "compliance_rules", override["rule_id"],
          f"Removed revised date for {override['rule_name']} ({override['period']}); {updated} open tasks back to "
          f"{override['original_date']}")
    db.commit()
    flash(f"Revised date removed. {updated} open task{'' if updated == 1 else 's'} back to the standard date.", "success")
    return redirect(url_for(".rules_page"))


# ============================================================================
# Generate tasks for a whole financial year
# ============================================================================

@bp.route("/generate-tasks", methods=["GET", "POST"])
@roles_required("admin")
def generate_tasks():
    start_year = _chosen_year(request.values.get("fy"))
    include_past = request.values.get("past") == "1"
    from_date = None if include_past else dd.today()
    db = get_db()
    planned = dd.plan_tasks(db, start_year, from_date=from_date)

    if request.method == "POST":
        created = dd.create_tasks(db, planned, created_by=g.user["id"])
        audit("generate_tasks", "tasks", None,
              f"Created {created} tasks for FY {dd.fy_text(start_year)}"
              f"{' including passed deadlines' if include_past else ' (due from today)'}")
        db.commit()
        flash(f"Created {created} task{'' if created == 1 else 's'} for FY {dd.fy_text(start_year)}.", "success")
        return redirect(url_for(".generate_tasks", fy=start_year, past="1" if include_past else ""))

    by_client = {}
    for t in planned:
        by_client[t["client_name"]] = by_client.get(t["client_name"], 0) + 1
    return render_template(
        "rules/generate.html", planned=planned, by_client=sorted(by_client.items()),
        start_year=start_year, years=year_choices(), fy_text=dd.fy_text, include_past=include_past,
        today=dd.today(),
    )
