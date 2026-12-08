"""Licensing (CLAUDE.md section 10): the app runs only on PCs the owner has authorised, until the
expiry date the owner sets, for at most the number of users the owner allows.

How it works:
- The owner's private program (license_generator.py, kept OUTSIDE this project) signs a small JSON
  file - licence.key - with the owner's PRIVATE key.
- This app contains only the PUBLIC key below. It can CHECK a signature but can never MAKE one,
  so nobody can create or edit a licence (e.g. type a later expiry date) without the private key.
- Checks: signature valid, Machine ID matches this PC, not expired, PC clock not turned back,
  and active users <= max users. They run at start-up, and again each new day.
- Without a valid licence every page leads to the Activation screen. Data is NEVER deleted;
  the app is only blocked until a valid licence is uploaded.

Honest limits: this deters copying and unauthorised use. A determined expert could still
reverse-engineer or modify a Python program; licensing like this raises the effort, nothing more.
"""
import base64
import hashlib
import json
import os
import platform
from collections import namedtuple
from datetime import date, datetime
from functools import lru_cache

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from flask import (Blueprint, current_app, flash, g, redirect, render_template, request, url_for)

from . import duedates as dd
from .audit import audit
from .auth import roles_required
from .db import get_db, get_setting
from .setup_wizard import _set_setting

bp = Blueprint("licensing", __name__)

# The owner's PUBLIC key (base64). Printed by "python license_generator.py init".
# It is safe to publish: it can only CHECK licences. The matching private key stays on the
# owner's computer (outside this project) and is the only thing that can MAKE a licence.
PUBLIC_KEY = "abhSpKU5Z8h228nYcx4/hZ3IKZjowOoj0+XDAka+QEg="

LICENCE_FORMAT = "compliance-desk-licence-1"
WARN_DAYS = 15                     # renewal banner for admins from this many days before expiry
CLOCK_TOLERANCE_DAYS = 1           # small clock corrections are fine; turning back more is not
MAX_FILE_BYTES = 20_000
# Pages that work without a valid licence: the Activation screen itself (and its upload).
OPEN_ENDPOINTS = {"static", "health", "licensing.activate", "licensing.upload"}
# With too many active users, admins may still reach these to fix it.
RESTRICTED_ALLOWED = {"admin.users_list", "admin.user_edit", "licensing.licence_page", "licensing.upload",
                      "auth.logout", "auth.change_password", "auth.login"}

Status = namedtuple("Status", "valid reason message payload days_left active_users over_limit")


class LicenceError(Exception):
    pass


# ============================================================================
# Machine ID and signatures
# ============================================================================

@lru_cache(maxsize=1)
def machine_id():
    """SHA-256 of Windows' MachineGuid + the PC name, shown as CD-7F3A-91B2-04C8-5D1E.
    Copying the program folder to another PC gives a different Machine ID."""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                             winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        guid = winreg.QueryValueEx(key, "MachineGuid")[0]
    except OSError as exc:            # also raised when not on Windows (no winreg module)
        raise LicenceError("Could not read this PC's Machine ID (Windows registry).") from exc
    name = (os.environ.get("COMPUTERNAME") or platform.node()).upper()
    digest = hashlib.sha256(f"{guid}|{name}".encode("utf-8")).hexdigest().upper()
    return "CD-" + "-".join(digest[i:i + 4] for i in range(0, 16, 4))


def canonical_bytes(payload):
    """The exact bytes that were signed. MUST stay identical to canonical_bytes() in license_generator.py."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def read_licence(text, public_key_b64=None):
    """Parse a licence file and check its signature. Returns the payload or raises LicenceError."""
    public_key_b64 = PUBLIC_KEY if public_key_b64 is None else public_key_b64
    if not public_key_b64:
        raise LicenceError("no_key")
    try:
        data = json.loads(text)
        payload, signature = data["payload"], base64.b64decode(data["signature"], validate=True)
        if data.get("format") != LICENCE_FORMAT:
            raise ValueError
        for field in ("firm", "machine_id", "expiry", "max_users"):
            payload[field]                                       # all must be present
        date.fromisoformat(payload["expiry"])
        int(payload["max_users"])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise LicenceError("damaged") from None
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64)).verify(signature, canonical_bytes(payload))
    except (InvalidSignature, ValueError):
        raise LicenceError("bad_signature") from None
    return payload


# ============================================================================
# The full check
# ============================================================================

MESSAGES = {
    "missing": "No licence has been activated on this computer yet.",
    "no_key": "This copy of Compliance Desk has no licence key built in yet - contact the software owner.",
    "damaged": "The licence file is damaged or is not a Compliance Desk licence.",
    "bad_signature": "The licence has been altered or was not issued by the software owner.",
    "wrong_machine": "This licence was made for a different computer (Machine ID {machine}).",
    "expired": "The licence expired on {expiry}. Your data is safe - upload a renewed licence to continue.",
    "clock": "The computer's date ({today}) is earlier than the last time the app was used ({last}). "
             "Please correct the date and time in Windows.",
    "machine_unknown": "Could not read this PC's Machine ID.",
}


def active_users():
    return get_db().execute("SELECT COUNT(*) FROM users WHERE active = 1").fetchone()[0]


def evaluate(text, today, last_seen=None, this_machine=None, users=0):
    """Check a licence text completely. Pure: no database writes. Returns a Status."""
    def bad(reason, payload=None, **fmt):
        return Status(False, reason, MESSAGES[reason].format(**fmt), payload, None, users, False)

    if not text:
        return bad("missing")
    try:
        payload = read_licence(text)
    except LicenceError as exc:
        return bad(str(exc))
    try:
        this_machine = this_machine or machine_id()
    except LicenceError:
        return bad("machine_unknown", payload)
    if payload["machine_id"].upper() != this_machine:
        return bad("wrong_machine", payload, machine=payload["machine_id"])
    if last_seen and (date.fromisoformat(last_seen) - today).days > CLOCK_TOLERANCE_DAYS:
        return bad("clock", payload, today=f"{today:%d %b %Y}", last=f"{date.fromisoformat(last_seen):%d %b %Y}")
    expiry = date.fromisoformat(payload["expiry"])
    if today > expiry:                                   # the expiry date itself is still valid
        return bad("expired", payload, expiry=f"{expiry:%d %b %Y}")
    over = users > int(payload["max_users"])
    message = (f"There are {users} active users but the licence allows {payload['max_users']}. "
               "An Admin must disable some users in Settings → Users." if over else "Valid")
    return Status(True, "over_limit" if over else "ok", message, payload, (expiry - today).days, users, over)


def stored_licence_text():
    row = get_db().execute("SELECT licence_text FROM licence WHERE id = 1").fetchone()
    return row["licence_text"] if row else ""


# The result is kept per database and per day, so the signature is checked at start-up and
# then once each new day, not on every click. Uploading a licence clears it.
_cache = {}


def current_status(force=False):
    key = current_app.config["DATABASE"]
    today = dd.today()
    cached = _cache.get(key)
    if not force and cached and cached[0] == today:
        status = cached[1]
        if status.valid:      # the number of users can change at any moment, so it is always fresh
            users = active_users()
            over = users > int(status.payload["max_users"])
            status = status._replace(active_users=users, over_limit=over, reason="over_limit" if over else "ok")
        return status
    status = evaluate(stored_licence_text(), today, get_setting("licence_last_seen"), users=active_users())
    _remember_check(today, status)
    _cache[key] = (today, status)
    return status


def _remember_check(today, status):
    """Store the latest date seen (for the clock-back check) and when the licence was last verified."""
    db = get_db()
    last_seen = get_setting("licence_last_seen")
    if status.valid and (not last_seen or today.isoformat() > last_seen):
        _set_setting(db, "licence_last_seen", today.isoformat())
    db.execute("UPDATE licence SET last_verified = ? WHERE id = 1", (datetime.now().strftime("%Y-%m-%d %H:%M"),))
    db.commit()


def forget_cache():
    _cache.pop(current_app.config["DATABASE"], None)


def licence_ok():
    """For background jobs: is there a valid licence right now?"""
    return current_status().valid


# ============================================================================
# The gates (run before every request)
# ============================================================================

def licence_gate():
    """No valid licence -> the Activation screen. Runs before the setup wizard and login checks."""
    endpoint = request.endpoint
    if endpoint is None or endpoint in OPEN_ENDPOINTS:
        return None
    status = current_status()
    if not status.valid:
        return redirect(url_for("licensing.activate"))
    g.licence = status
    return None


def user_limit_gate():
    """Too many active users: only admins, and only the pages needed to fix it."""
    status = g.get("licence")
    if status is None or not status.over_limit or g.get("user") is None:
        return None
    if g.user["role"] == "admin" and request.endpoint in RESTRICTED_ALLOWED:
        return None
    return render_template("licence/restricted.html", status=status), 403


def can_add_users(how_many=1):
    """For Settings → Users and the setup wizard: (allowed?, message)."""
    status = current_status()
    if not status.valid:
        return False, status.message
    limit = int(status.payload["max_users"])
    if status.active_users + how_many > limit:
        return False, (f"Your licence allows {limit} active users and {status.active_users} are active. "
                       "Disable someone first, or ask the software owner for a licence with more users.")
    return True, ""


def banner():
    """Renewal warning for admins in the last 15 days."""
    status = g.get("licence")
    user = g.get("user")
    if not status or not status.valid or not user or user["role"] != "admin" or status.days_left > WARN_DAYS:
        return None
    expiry = date.fromisoformat(status.payload["expiry"])
    when = "today" if status.days_left == 0 else f"in {status.days_left} day{'' if status.days_left == 1 else 's'}"
    contact = status.payload.get("contact")
    return (f"The licence expires {when} ({expiry:%d %b %Y}). "
            + (f"Contact {contact} to renew." if contact else "Contact the software owner to renew."))


def init_app(app):
    with app.app_context():
        status = current_status(force=True)             # verification at start-up
        if not status.valid:
            app.logger.warning("Licence not valid: %s", status.reason)
    app.jinja_env.globals["licence_banner"] = banner


# ============================================================================
# Pages
# ============================================================================

def _this_machine():
    try:
        return machine_id()
    except LicenceError:
        return None


@bp.get("/activate")
def activate():
    status = current_status()
    if status.valid:
        return redirect(url_for("pages.dashboard"))
    return render_template("licence/activate.html", status=status, machine=_this_machine(), error=None)


@bp.post("/activate")
def upload():
    """Accept an uploaded licence.key (or pasted text). Only a correctly signed licence for THIS PC is kept."""
    upload_file = request.files.get("licence")
    text = (upload_file.read(MAX_FILE_BYTES + 1).decode("utf-8", errors="replace") if upload_file and upload_file.filename
            else (request.form.get("licence_text") or ""))
    text = text.strip()
    back = "licensing.licence_page" if g.get("user") and g.user["role"] == "admin" and request.form.get("from") == "settings" \
        else "licensing.activate"

    if len(text) > MAX_FILE_BYTES:
        status = Status(False, "damaged", MESSAGES["damaged"], None, None, 0, False)
    else:
        status = evaluate(text, dd.today(), get_setting("licence_last_seen"), users=active_users())
    if not status.valid:
        if back == "licensing.activate":
            return render_template("licence/activate.html", status=current_status(), machine=_this_machine(),
                                   error=status.message), 400
        flash(f"That licence was not accepted: {status.message}", "error")
        return redirect(url_for(back))

    db = get_db()
    db.execute("INSERT INTO licence (id, licence_text, last_verified) VALUES (1, ?, ?) "
               "ON CONFLICT(id) DO UPDATE SET licence_text = excluded.licence_text, last_verified = excluded.last_verified",
               (text, datetime.now().strftime("%Y-%m-%d %H:%M")))
    p = status.payload
    audit("licence", "licence", 1, f"Licence {p.get('licence_id', '')} activated for {p['firm']}: "
                                   f"valid until {p['expiry']}, up to {p['max_users']} users")
    db.commit()
    forget_cache()
    flash(f"Licence activated for {p['firm']} – valid until {date.fromisoformat(p['expiry']):%d %b %Y}, "
          f"up to {p['max_users']} users.", "success")
    return redirect(url_for("pages.dashboard") if back == "licensing.activate" else url_for(back))


@bp.get("/settings/licence")
@roles_required("admin")
def licence_page():
    status = current_status()
    row = get_db().execute("SELECT last_verified FROM licence WHERE id = 1").fetchone()
    return render_template("licence/settings.html", status=status, machine=_this_machine(),
                           last_verified=row["last_verified"] if row else None)
