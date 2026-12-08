"""Settings -> Dashboard boxes (Admin only). The "+ Add a box" tile on the dashboard opens this.

- Switch any box on or off (switched-off boxes keep their tasks; they are just not shown).
- Add a custom box, e.g. "ROC filings", in one of the readable colours.
- The "Show original and revised dates" setting from the setup wizard.
Boxes are never deleted, because tasks may belong to them.
"""
import uuid

from flask import Blueprint, flash, redirect, render_template, request, url_for

from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db, get_setting
from .setup_wizard import CUSTOM_COLOURS, _set_setting

bp = Blueprint("boxes", __name__, url_prefix="/settings/boxes")

MAX_NAME = 30


def _modules():
    return get_db().execute("SELECT * FROM modules ORDER BY sort_order").fetchall()


@bp.get("")
@roles_required("admin")
def boxes_page():
    return render_template("admin/boxes.html", modules=_modules(), colours=CUSTOM_COLOURS,
                           show_revised=get_setting("show_revised_dates", "1") == "1", errors=[], new={})


@bp.post("")
@roles_required("admin")
def boxes_save():
    """Save the on/off switches and the revised-dates setting."""
    db = get_db()
    enabled = set(request.form.getlist("enabled"))
    changes = []
    for m in _modules():
        on = 1 if str(m["id"]) in enabled else 0
        if on != m["enabled"]:
            db.execute("UPDATE modules SET enabled = ? WHERE id = ?", (on, m["id"]))
            changes.append(f"{m['name']} {'on' if on else 'off'}")
    show_revised = "1" if request.form.get("show_revised") == "1" else "0"
    if show_revised != get_setting("show_revised_dates", "1"):
        _set_setting(db, "show_revised_dates", show_revised)
        changes.append(f"original and revised dates {'shown' if show_revised == '1' else 'hidden'}")
    if changes:
        audit("update", "modules", None, "Dashboard boxes: " + "; ".join(changes))
    db.commit()
    flash("Dashboard boxes saved." if changes else "Nothing changed.", "success" if changes else "info")
    return redirect(url_for(".boxes_page"))


@bp.post("/new")
@roles_required("admin")
def box_new():
    name = v.clean(request.form.get("name"))
    colour = request.form.get("colour", "")
    taken = {m["name"].lower() for m in _modules()}
    errors = []
    if not name:
        errors.append("Enter a name for the box.")
    elif len(name) > MAX_NAME:
        errors.append(f"Keep the name to {MAX_NAME} characters.")
    elif name.lower() in taken:
        errors.append(f"There is already a box called '{name}'.")
    if colour not in CUSTOM_COLOURS:
        errors.append("Choose a colour.")
    if errors:
        return render_template("admin/boxes.html", modules=_modules(), colours=CUSTOM_COLOURS,
                               show_revised=get_setting("show_revised_dates", "1") == "1",
                               errors=errors, new={"name": name, "colour": colour})

    db = get_db()
    order = db.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM modules").fetchone()[0]
    cursor = db.execute(
        "INSERT INTO modules (code, name, colour, text_colour, enabled, is_custom, sort_order) "
        "VALUES (?, ?, ?, '#FFFFFF', 1, 1, ?)",
        (f"custom_{uuid.uuid4().hex[:8]}", name, colour, order),
    )
    audit("create", "modules", cursor.lastrowid, f"Added dashboard box '{name}'")
    db.commit()
    flash(f"Box '{name}' added. Use '+ New task' and choose this box to add work to it.", "success")
    return redirect(url_for(".boxes_page"))
