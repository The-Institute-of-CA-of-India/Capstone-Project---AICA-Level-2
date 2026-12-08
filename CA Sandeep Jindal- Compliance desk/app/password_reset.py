"""Forgot password? Reset it with a one-time code (OTP) sent to the person's registered email.

How it works:
1. On the login screen: "Forgot password?" -> type your email.
2. If it belongs to an active account, a 6-digit code is emailed to that address (through the firm's
   Gmail). The message on screen is the same either way, so nobody can find out which emails exist.
3. Type the code and a new password. The code works once, for 10 minutes, and 5 wrong tries cancel it.

Safety: the code is stored only as a hash (like passwords), a new code can be sent at most once a
minute, and every request and reset is in the activity log. Test mode (Settings -> Gmail) also applies.
SMS to the registered mobile can be added later in send_code() once the firm has an SMS provider (DLT).
"""
import json
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, flash, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import validators as v
from .audit import audit
from .auth import MIN_PASSWORD_LENGTH, clear_failures, password_problems
from .db import get_db, get_setting
from .email_settings import gmail_details, test_mode
from .emails import EmailError, send_email
from .setup_wizard import _set_setting

bp = Blueprint("reset", __name__)

CODE_MINUTES = 10
MAX_TRIES = 5
RESEND_SECONDS = 60
GENERIC_SENT = ("If that email belongs to an active Compliance Desk account, a 6-digit code has been sent to it. "
                "It works for 10 minutes. No email after a few minutes? Check spam, or ask an Admin.")
GENERIC_WRONG = "The code is wrong or has expired. Request a new code if needed."


def _now():
    """Current time. A separate function so tests can pretend time has passed."""
    return datetime.now()


def _key(user_id):
    return f"pw_reset:{user_id}"


def _load(user_id):
    text = get_setting(_key(user_id))
    return json.loads(text) if text else None


def _save(user_id, record):
    _set_setting(get_db(), _key(user_id), json.dumps(record))


def _forget(user_id):
    get_db().execute("DELETE FROM settings WHERE key = ?", (_key(user_id),))


def _active_user(email):
    return get_db().execute("SELECT * FROM users WHERE email = ? AND active = 1", (email,)).fetchone()


def send_code(user, code):
    """Deliver the code. Today: the registered email (via the firm's Gmail).
    (Later: an SMS to the registered mobile can be added here, using an SMS provider's API.)"""
    address, password = gmail_details()
    to, subject = user["email"], "Compliance Desk - your password reset code"
    testing, test_address = test_mode()
    if testing:
        to, subject = test_address, f"[TEST - meant for {user['email']}] {subject}"
    body = (f"Hello {user['name'].split()[0]},\n\n"
            f"Your Compliance Desk password reset code is: {code}\n\n"
            f"It works for {CODE_MINUTES} minutes. If you did not ask to reset your password, ignore this email - "
            "your password has not changed.\n\n- Compliance Desk")
    send_email(address, password, to=to, subject=subject, body=body)


@bp.route("/forgot-password", methods=["GET", "POST"])
def forgot():
    if not all(gmail_details()):
        return render_template("auth/forgot.html", email_ready=False, email="")
    email = v.clean(request.values.get("email")).lower()
    if request.method == "POST":
        user = _active_user(email)
        if user:
            record = _load(user["id"])
            recently = record and (_now() - datetime.fromisoformat(record["sent_at"])).total_seconds() < RESEND_SECONDS
            if not recently:
                code = f"{secrets.randbelow(10 ** 6):06d}"            # 6 random digits, e.g. 048213
                _save(user["id"], {"hash": generate_password_hash(code), "tries": 0,
                                   "sent_at": _now().isoformat(timespec="seconds"),
                                   "expires": (_now() + timedelta(minutes=CODE_MINUTES)).isoformat(timespec="seconds")})
                try:
                    send_code(user, code)
                    audit("password_reset_code", "users", user["id"], "Password reset code sent by email",
                          user_id=user["id"])
                except EmailError as exc:
                    _forget(user["id"])
                    audit("password_reset_code", "users", user["id"], f"Reset code could not be sent: {exc}",
                          user_id=user["id"])
                get_db().commit()
        flash(GENERIC_SENT, "info")
        return redirect(url_for(".reset", email=email))
    return render_template("auth/forgot.html", email_ready=True, email=email)


@bp.route("/reset-password", methods=["GET", "POST"])
def reset():
    email = v.clean(request.values.get("email")).lower()
    errors = []
    if request.method == "POST":
        code = v.clean(request.form.get("code"))
        new, confirm = request.form.get("new_password") or "", request.form.get("confirm_password") or ""
        user = _active_user(email)
        record = _load(user["id"]) if user else None
        db = get_db()

        if (record is None or _now() > datetime.fromisoformat(record["expires"])
                or record["tries"] >= MAX_TRIES):
            errors.append(GENERIC_WRONG)
        elif not check_password_hash(record["hash"], code):
            record["tries"] += 1
            if record["tries"] >= MAX_TRIES:
                _forget(user["id"])                                  # too many wrong tries: the code is cancelled
            else:
                _save(user["id"], record)
            db.commit()
            errors.append(GENERIC_WRONG)
        else:
            errors += password_problems(new)
            if new != confirm:
                errors.append("The two new passwords do not match.")

        if not errors:
            db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
                       (generate_password_hash(new), user["id"]))
            _forget(user["id"])
            clear_failures(email)                                     # also lifts a wrong-password lock
            audit("password_reset_self", "users", user["id"], "Password reset with an emailed code",
                  user_id=user["id"])
            db.commit()
            flash("Your password has been changed. Log in with the new password.", "success")
            return redirect(url_for("auth.login"))
    return render_template("auth/reset.html", email=email, errors=errors, min_length=MIN_PASSWORD_LENGTH)
