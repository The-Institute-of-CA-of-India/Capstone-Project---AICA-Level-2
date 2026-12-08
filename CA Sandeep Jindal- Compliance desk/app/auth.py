"""Login, logout, passwords and roles (CLAUDE.md section 5).

The rules, in the order they run on every request:
1. load_logged_in_user  - who is this? (and log them out if 8 hours are up or the account was disabled)
2. require_login        - no user -> login page; temporary password -> change-password page
3. @roles_required(...) - on each page: is this role allowed to open it?
"""
import re
import secrets
import threading
from datetime import datetime, timedelta
from functools import wraps

from flask import (Blueprint, current_app, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from . import validators as v
from .audit import audit
from .db import get_db

bp = Blueprint("auth", __name__)

ROLE_LABELS = {"admin": "Admin", "manager": "Manager", "partner": "Partner (view only)", "staff": "Staff"}
ALL_ROLES = tuple(ROLE_LABELS)

MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15
MIN_PASSWORD_LENGTH = 8
# No 0/O or 1/I/L, so temporary passwords cannot be misread.
PASSWORD_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
# Pages anyone may open without logging in.
PUBLIC_ENDPOINTS = {"static", "health", "auth.login", "reset.forgot", "reset.reset",
                    "licensing.activate", "licensing.upload"}

# A real hash of a throw-away password. When someone types an unknown email we still check
# against this, so the reply takes the same time and cannot reveal which emails exist.
_DUMMY_HASH = generate_password_hash(secrets.token_hex(16))


def _now():
    """Current time. A separate function so tests can pretend the clock has moved."""
    return datetime.now()


# ============================================================================
# Passwords
# ============================================================================

def temporary_password():
    """e.g. 'K7QM-4XPA-9RDT' - random, easy to read out and type."""
    return "-".join("".join(secrets.choice(PASSWORD_CHARS) for _ in range(4)) for _ in range(3))


def password_problems(password):
    """List what is wrong with a new password (empty list = acceptable)."""
    problems = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    if not re.search(r"[A-Za-z]", password):
        problems.append("Include at least one letter.")
    if not re.search(r"[0-9]", password):
        problems.append("Include at least one number.")
    return problems


# ============================================================================
# Lock-out after too many wrong passwords
# Kept in memory (one server PC, so this is enough). Restarting the app clears it.
# ============================================================================

_failures = {}                 # email -> {"count": wrong tries, "locked_until": time or None}
_failures_lock = threading.Lock()  # Waitress serves several requests at once


def is_locked(email):
    with _failures_lock:
        record = _failures.get(email)
        return bool(record and record["locked_until"] and record["locked_until"] > _now())


def record_failure(email):
    with _failures_lock:
        record = _failures.setdefault(email, {"count": 0, "locked_until": None})
        record["count"] += 1
        if record["count"] >= MAX_FAILED_ATTEMPTS:
            record["locked_until"] = _now() + timedelta(minutes=LOCK_MINUTES)
            record["count"] = 0


def clear_failures(email):
    with _failures_lock:
        _failures.pop(email, None)


# ============================================================================
# Who is logged in?  (runs before every request)
# ============================================================================

def load_logged_in_user():
    g.user = None
    user_id = session.get("user_id")
    if user_id is None:
        return

    # 8 hours after login, the session ends - even if the person is still active.
    login_at = datetime.fromisoformat(session.get("login_at", "2000-01-01T00:00:00"))
    if _now() - login_at > current_app.config["PERMANENT_SESSION_LIFETIME"]:
        session.clear()
        flash("You were logged out because 8 hours have passed. Please log in again.", "info")
        return

    user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None or not user["active"]:
        session.clear()
        flash("Your account is not active. Please contact an Admin.", "error")
        return
    g.user = user


def require_login():
    """Send visitors to the login page, and force a new password after a temporary one."""
    endpoint = request.endpoint
    if endpoint is None or endpoint in PUBLIC_ENDPOINTS or endpoint.startswith("setup."):
        return None
    if g.user is None:
        # Remember where they were going, so login can take them there afterwards.
        target = None
        if request.method == "GET":
            target = request.full_path if request.query_string else request.path
        return redirect(url_for("auth.login", next=target))
    if g.user["must_change_password"] and endpoint not in ("auth.change_password", "auth.logout"):
        return redirect(url_for("auth.change_password"))
    return None


def roles_required(*roles):
    """Decorator for a page: only these roles may open it, e.g. @roles_required("admin")."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("auth.login"))
            if g.user["role"] not in roles:
                return render_template("errors/403.html"), 403
            return view(*args, **kwargs)
        return wrapped
    return decorator


def _safe_next(target):
    """Only follow 'next' to a page on this site (stops links that bounce to other websites)."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return None


# ============================================================================
# Pages
# ============================================================================

@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("pages.dashboard"))

    error, email = None, ""
    next_page = _safe_next(request.values.get("next"))
    if request.method == "POST":
        email = v.clean(request.form.get("email")).lower()
        password = request.form.get("password") or ""
        error = _attempt_login(email, password)
        if error is None:
            return redirect(next_page or url_for("pages.dashboard"))
    return render_template("auth/login.html", error=error, email=email, next_page=next_page)


def _attempt_login(email, password):
    """Check the email and password. Returns an error message, or None when logged in."""
    if is_locked(email):
        return (f"Too many wrong attempts. Please wait {LOCK_MINUTES} minutes, "
                "or ask an Admin to reset your password.")

    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    password_ok = check_password_hash(user["password_hash"] if user else _DUMMY_HASH, password)

    if not password_ok:
        record_failure(email)
        audit("login_failed", "users", user["id"] if user else None,
              f"Wrong password for '{email}'", user_id=user["id"] if user else None, commit=True)
        return "Email or password is incorrect."
    if not user["active"]:
        return "This account has been disabled. Please contact an Admin."

    clear_failures(email)
    session.clear()                 # fresh session on login (stops someone planting an old one)
    session.permanent = True
    session["user_id"] = user["id"]
    session["login_at"] = _now().isoformat(timespec="seconds")
    db.execute("UPDATE users SET last_login = ? WHERE id = ?",
               (_now().strftime("%Y-%m-%d %H:%M:%S"), user["id"]))
    audit("login", "users", user["id"], "Logged in", user_id=user["id"])
    db.commit()
    return None


@bp.post("/logout")
def logout():
    # POST only (with CSRF token), so another website cannot log people out with a link.
    if g.user:
        audit("logout", "users", g.user["id"], "Logged out", commit=True)
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/change-password", methods=["GET", "POST"])
def change_password():
    forced = bool(g.user["must_change_password"])
    errors = []
    if request.method == "POST":
        current = request.form.get("current_password") or ""
        new = request.form.get("new_password") or ""
        confirm = request.form.get("confirm_password") or ""

        if not check_password_hash(g.user["password_hash"], current):
            errors.append("Your current password is not correct.")
        errors += password_problems(new)
        if new != confirm:
            errors.append("The two new passwords do not match.")
        if new and new == current:
            errors.append("Choose a password different from the current one.")

        if not errors:
            db = get_db()
            db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
                       (generate_password_hash(new), g.user["id"]))
            audit("password_change", "users", g.user["id"], "Changed own password")
            db.commit()
            flash("Your password has been changed.", "success")
            return redirect(url_for("pages.dashboard"))

    return render_template("auth/change_password.html", errors=errors, forced=forced,
                           min_length=MIN_PASSWORD_LENGTH)


def init_app(app):
    """Run the two checks before every request (after the setup-wizard check)."""
    app.before_request(load_logged_in_user)
    app.before_request(require_login)
    app.jinja_env.globals["role_labels"] = ROLE_LABELS
