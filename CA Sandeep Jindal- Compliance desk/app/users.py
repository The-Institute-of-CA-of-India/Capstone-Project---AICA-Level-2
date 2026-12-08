"""Settings home, user management and the activity log - Admin only (CLAUDE.md sections 5 and 8).

Safety rules:
- An admin cannot disable, demote or reset themselves here (they use Change password).
- The firm must always keep at least one active Admin, so nobody gets locked out of Settings.
"""
from flask import Blueprint, flash, g, make_response, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from . import validators as v
from .audit import audit
from .auth import ROLE_LABELS, roles_required, temporary_password
from .db import get_db, get_setting
from .licensing import can_add_users

bp = Blueprint("admin", __name__, url_prefix="/settings")

USER_FIELDS = ["name", "email", "whatsapp", "designation", "role"]
ACTIVITY_LIMIT = 200


@bp.get("", strict_slashes=False)   # works as both /settings and /settings/
@roles_required("admin")
def settings_home():
    return render_template("admin/settings.html")


# ============================================================================
# Helpers
# ============================================================================

def _get_user(user_id):
    return get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def _country_code():
    return get_setting("whatsapp_country_code", "91")


def _active_admin_count(excluding_id=None):
    return get_db().execute(
        "SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1 AND id != ?",
        (excluding_id or 0,),
    ).fetchone()[0]


def read_user_form(form):
    data = {f: v.clean(form.get(f)) for f in USER_FIELDS}
    data["email"] = data["email"].lower()
    data["active"] = form.get("active") == "1"
    return data


def validate_user(data, user=None):
    """Check the form. 'user' is the existing account when editing, None when adding."""
    errors = []
    if not data["name"]:
        errors.append("Name is required.")
    if not v.is_valid_email(data["email"]):
        errors.append("Enter a valid email address (it is the login).")
    else:
        clash = get_db().execute("SELECT id FROM users WHERE email = ? AND id != ?",
                                 (data["email"], user["id"] if user else 0)).fetchone()
        if clash:
            errors.append("Another user already has this email address.")
    if data["whatsapp"] and not v.normalise_mobile(data["whatsapp"]):
        errors.append("WhatsApp number should be 10 digits (country code optional).")
    if data["role"] not in ROLE_LABELS:
        errors.append("Choose an access level.")

    if user is not None:
        editing_self = user["id"] == g.user["id"]
        if editing_self and data["role"] != user["role"]:
            errors.append("You cannot change your own access level. Ask another Admin.")
        if editing_self and not data["active"]:
            errors.append("You cannot disable your own account.")
        losing_admin = user["role"] == "admin" and (data["role"] != "admin" or not data["active"])
        if losing_admin and _active_admin_count(excluding_id=user["id"]) == 0:
            errors.append("This is the only active Admin. Make someone else an Admin first.")
    return errors


def _show_password_once(user, password, heading):
    """Show a temporary password one time only; 'no-store' stops the browser keeping a copy."""
    response = make_response(render_template("admin/user_password.html", user=user,
                                             password=password, heading=heading))
    response.headers["Cache-Control"] = "no-store"
    return response


def _describe_changes(old, new):
    """Short text for the activity log, e.g. "role: staff -> manager; disabled"."""
    changes = [f"{f}: {old[f] or '-'} -> {new[f] or '-'}"
               for f in ("name", "email", "whatsapp", "designation", "role") if (old[f] or "") != (new[f] or "")]
    if bool(old["active"]) != new["active"]:
        changes.append("enabled" if new["active"] else "disabled")
    return "; ".join(changes) or "no changes"


# ============================================================================
# Users
# ============================================================================

@bp.get("/users")
@roles_required("admin")
def users_list():
    users = get_db().execute("SELECT * FROM users ORDER BY active DESC, name COLLATE NOCASE").fetchall()
    return render_template("admin/users.html", users=users)


@bp.route("/users/new", methods=["GET", "POST"])
@roles_required("admin")
def user_new():
    data = {f: "" for f in USER_FIELDS} | {"role": "staff", "active": True}
    errors = []
    if request.method == "POST":
        data = read_user_form(request.form) | {"active": True}
        errors = validate_user(data)
        allowed, why = can_add_users(1)              # the licence's maximum number of users
        if not allowed:
            errors.append(why)
        if not errors:
            password = temporary_password()
            db = get_db()
            cursor = db.execute(
                "INSERT INTO users (name, email, whatsapp, role, designation, password_hash, must_change_password) "
                "VALUES (?, ?, ?, ?, ?, ?, 1)",
                (data["name"], data["email"], v.with_country_code(data["whatsapp"], _country_code()),
                 data["role"], data["designation"] or None, generate_password_hash(password)),
            )
            audit("create", "users", cursor.lastrowid,
                  f"Created {ROLE_LABELS[data['role']]} account for {data['email']}")
            db.commit()
            return _show_password_once(data, password, "User added")
    return render_template("admin/user_form.html", data=data, errors=errors, user=None)


@bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def user_edit(user_id):
    user = _get_user(user_id)
    if user is None:
        return render_template("errors/404.html"), 404

    data = dict(user) | {"active": bool(user["active"])}
    errors = []
    if request.method == "POST":
        data = read_user_form(request.form)
        errors = validate_user(data, user)
        if data["active"] and not user["active"]:     # re-enabling someone counts towards the licence limit
            allowed, why = can_add_users(1)
            if not allowed:
                errors.append(why)
        if not errors:
            db = get_db()
            db.execute(
                "UPDATE users SET name = ?, email = ?, whatsapp = ?, designation = ?, role = ?, active = ? WHERE id = ?",
                (data["name"], data["email"], v.with_country_code(data["whatsapp"], _country_code()),
                 data["designation"] or None, data["role"], int(data["active"]), user_id),
            )
            audit("update", "users", user_id, _describe_changes(user, data))
            db.commit()
            flash(f"Saved changes for {data['name']}.", "success")
            return redirect(url_for(".users_list"))
    return render_template("admin/user_form.html", data=data, errors=errors, user=user)


@bp.post("/users/<int:user_id>/reset-password")
@roles_required("admin")
def user_reset_password(user_id):
    user = _get_user(user_id)
    if user is None:
        return render_template("errors/404.html"), 404
    if user["id"] == g.user["id"]:
        flash("To change your own password, use 'Change password' in the sidebar.", "error")
        return redirect(url_for(".user_edit", user_id=user_id))

    password = temporary_password()
    db = get_db()
    db.execute("UPDATE users SET password_hash = ?, must_change_password = 1 WHERE id = ?",
               (generate_password_hash(password), user_id))
    audit("password_reset", "users", user_id, f"Reset password for {user['email']}")
    db.commit()
    return _show_password_once(user, password, "Password reset")


# ============================================================================
# Activity log
# ============================================================================

@bp.get("/activity")
@roles_required("admin")
def activity():
    entries = get_db().execute(
        "SELECT a.*, u.name AS user_name FROM audit_log a "
        "LEFT JOIN users u ON u.id = a.user_id ORDER BY a.id DESC LIMIT ?",
        (ACTIVITY_LIMIT,),
    ).fetchall()
    return render_template("admin/activity.html", entries=entries, limit=ACTIVITY_LIMIT)
