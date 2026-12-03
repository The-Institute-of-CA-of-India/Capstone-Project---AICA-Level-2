"""Licensing: 30-day free trial, then a signed subscription key priced per authorised user.

How it works
------------
* The vendor holds an Ed25519 private key (vendor\\private_key.pem, never shipped). This module holds only the
  matching PUBLIC key, so a key can be checked offline but not forged or edited.
* A key is  OMNI-<payload>.<signature>  where payload is base64url JSON such as
      {"t":"lic","v":1,"id":"L-0001","c":"Customer LLC","u":5,"exp":"2027-11-21","m":"ABCD-...","plan":"Business"}
  t = token type (lic = licence, support = vendor support access, reset = admin password reset)
  u = maximum active users, exp = last valid day, m = Installation ID the key is bound to ("*" = any computer).
* The trial starts at first run. The start date is written to the database, to a file in %LOCALAPPDATA%
  and to the registry (HKCU); the EARLIEST of the three counts, so deleting the database does not restart it.
* A clock set back by more than a day blocks the program until the date is corrected.
* Support and reset tokens carry a one-time challenge code generated on the customer's screen, so they work
  only for that installation, only for that request and only until exp.

Statuses returned by status():
  TRIAL      trial running                       ok
  LICENSED   paid key, in date                   ok
  GRACE      paid key expired < GRACE_DAYS ago   ok, warning
  EXPIRED    trial over / key long expired       blocked
  INVALID    key does not verify / wrong PC      blocked unless the trial is still running
  CLOCK      system clock set back               blocked
"""
import base64
import hashlib
import json
import os
import secrets
import uuid
from datetime import date, datetime, timedelta

from . import brand

PUBLIC_KEY_B64 = "SsofwM3eB3ONyDuE10fb5R85sAVkLtdhFNjfEsFlg/w="
PREFIX = "OMNI-"
OK_MODES = ("TRIAL", "LICENSED", "GRACE")


class LicenceError(Exception):
    pass


# ----------------------------------------------------------------------------------------------- helpers
def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _public_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY_B64))


def clean_key(text: str) -> str:
    """Remove whitespace / line breaks that come with copy-paste from e-mail or WhatsApp."""
    return "".join((text or "").split())


def decode_token(text: str, public_key=None) -> dict:
    """Verify the signature and return the payload dict. Raises LicenceError."""
    key = clean_key(text)
    if not key.startswith(PREFIX):
        raise LicenceError(f"A licence key starts with {PREFIX}")
    body = key[len(PREFIX):]
    if "." not in body:
        raise LicenceError("The key is incomplete - paste the whole key")
    p64, s64 = body.split(".", 1)
    try:
        payload, sig = _b64d(p64), _b64d(s64)
    except Exception:
        raise LicenceError("The key contains invalid characters")
    try:
        (public_key or _public_key()).verify(sig, payload)
    except Exception:
        raise LicenceError("The key signature is not valid - check for typing mistakes or ask for a new key")
    try:
        data = json.loads(payload.decode())
    except ValueError:
        raise LicenceError("The key payload is unreadable")
    if not isinstance(data, dict) or "t" not in data:
        raise LicenceError("The key payload is unreadable")
    return data


def encode_token(payload: dict, private_key) -> str:
    """Used by the vendor tool (and tests) - sign a payload with the private key."""
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return PREFIX + _b64e(body) + "." + _b64e(private_key.sign(body))


# ----------------------------------------------------------------------------------------------- machine identity
def _machine_guid():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                            0, winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)) as k:
            return winreg.QueryValueEx(k, "MachineGuid")[0]
    except Exception:
        return None


def install_id() -> str:
    """Stable identifier of this computer, shown on the Licence screen as 'Installation ID'."""
    raw = _machine_guid() or f"{uuid.getnode():012x}"
    h = hashlib.sha256(("omnibooks:" + str(raw)).encode()).hexdigest()[:16].upper()
    return "-".join(h[i:i + 4] for i in range(0, 16, 4))


# ----------------------------------------------------------------------------------------------- side channels
def _sidecar_path():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, brand.APP_ID, "install.json")


def _sidecar_read():
    try:
        with open(_sidecar_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _sidecar_write(data):
    try:
        p = _sidecar_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except OSError:
        pass


def _reg_get(name):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\{brand.APP_ID}") as k:
            return winreg.QueryValueEx(k, name)[0]
    except Exception:
        return None


def _reg_set(name, value):
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\{brand.APP_ID}") as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, str(value))
    except Exception:
        pass


def _setting(conn, key, default=None):
    r = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def _set_setting(conn, key, value, description=""):
    if conn.execute("SELECT 1 FROM settings WHERE key=?", (key,)).fetchone():
        conn.execute("UPDATE settings SET value=? WHERE key=?", (value, key))
    else:
        conn.execute("INSERT INTO settings(key, value, description) VALUES (?,?,?)", (key, value, description))


def _parse_date(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------------------------------------- trial
def first_run_date(conn, testing=False, today=None) -> date:
    """Earliest recorded first-run date; records today when nothing is recorded yet."""
    today = today or date.today()
    candidates = [_parse_date(_setting(conn, "licence_first_run"))]
    side = {} if testing else _sidecar_read()
    if not testing:
        candidates += [_parse_date(side.get("first_run")), _parse_date(_reg_get("FirstRun"))]
    found = [c for c in candidates if c]
    first = min(found) if found else today
    if first > today:                          # recorded in the future = clock games; keep today
        first = today
    if not candidates[0] or candidates[0] != first:
        _set_setting(conn, "licence_first_run", first.isoformat(), "Date of first run (trial start)")
    if not testing:
        if side.get("first_run") != first.isoformat():
            side["first_run"] = first.isoformat()
            _sidecar_write(side)
        if _reg_get("FirstRun") != first.isoformat():
            _reg_set("FirstRun", first.isoformat())
    return first


def clock_check(testing=False, today=None):
    """Returns the last-seen date if the clock has gone back more than a day, else None. Updates last-seen."""
    if testing:
        return None
    today = today or date.today()
    side = _sidecar_read()
    last = _parse_date(side.get("last_seen")) or _parse_date(_reg_get("LastSeen"))
    if last and today < last - timedelta(days=1):
        return last
    if last != today:
        side["last_seen"] = today.isoformat()
        _sidecar_write(side)
        _reg_set("LastSeen", today.isoformat())
    return None


# ----------------------------------------------------------------------------------------------- status
def active_user_count(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM users WHERE active=1").fetchone()[0]


def status(conn, testing=False, today=None, public_key=None) -> dict:
    today = today or date.today()
    out = dict(mode="TRIAL", ok=True, blocked=False, days_left=None, expires=None, max_users=brand.TRIAL_MAX_USERS,
               customer="", plan="Trial", licence_id="", message="", warn=False, key_present=False,
               install_id=install_id(), price_text=brand.PRICE_TEXT, active_users=active_user_count(conn))
    back = clock_check(testing, today)
    if back:
        out.update(mode="CLOCK", ok=False, blocked=True,
                   message=f"The computer's date ({today:%d/%m/%Y}) is earlier than the last time the program ran "
                           f"({back:%d/%m/%Y}). Correct the date and time in Windows settings and start again.")
        return out
    first = first_run_date(conn, testing, today)
    trial_end = first + timedelta(days=brand.TRIAL_DAYS)
    trial_left = (trial_end - today).days
    key = _setting(conn, "licence_key")
    lic = None
    if key:
        out["key_present"] = True
        try:
            lic = decode_token(key, public_key)
            if lic.get("t") != "lic":
                raise LicenceError("This is not a licence key")
            if lic.get("m") not in ("*", None, "", out["install_id"]):
                raise LicenceError("This key was issued for a different computer (Installation ID does not match)")
        except LicenceError as e:
            lic = None
            out["message"] = str(e)
            out["mode"] = "INVALID"
    if lic:
        exp = _parse_date(lic.get("exp")) or today
        left = (exp - today).days
        out.update(expires=exp.isoformat(), days_left=left, max_users=int(lic.get("u") or 1),
                   customer=lic.get("c", ""), plan=lic.get("plan", "Subscription"), licence_id=lic.get("id", ""))
        if left >= 0:
            out.update(mode="LICENSED", warn=left <= 14,
                       message=(f"Subscription ends on {exp:%d/%m/%Y} ({left} days) - renew in time." if left <= 14
                                else f"Licensed to {lic.get('c', '')} until {exp:%d/%m/%Y}."))
        elif left >= -brand.GRACE_DAYS:
            out.update(mode="GRACE", warn=True,
                       message=f"Subscription ended on {exp:%d/%m/%Y}. The program stops working in "
                               f"{brand.GRACE_DAYS + left} day(s) unless a renewal key is entered.")
        else:
            out.update(mode="EXPIRED", ok=False, blocked=True,
                       message=f"Subscription ended on {exp:%d/%m/%Y}. Enter a renewal key to continue.")
        return out
    # no valid key: trial rules
    if trial_left >= 0:
        out.update(days_left=trial_left, expires=trial_end.isoformat(), warn=trial_left <= 7,
                   message=(out["message"] + " " if out["message"] else "") +
                           f"Free trial - {trial_left} day(s) left (until {trial_end:%d/%m/%Y}).")
        if out["mode"] == "INVALID":
            out["mode"] = "TRIAL"
    else:
        out.update(mode="EXPIRED", ok=False, blocked=True, days_left=trial_left, expires=trial_end.isoformat(),
                   message=(out["message"] + " " if out["message"] else "") +
                           f"The free trial ended on {trial_end:%d/%m/%Y}. Enter a licence key to continue.")
    return out


def apply_key(conn, text, testing=False, public_key=None) -> dict:
    """Validate and store a licence key. Returns the decoded payload. Raises LicenceError."""
    data = decode_token(text, public_key)
    if data.get("t") != "lic":
        raise LicenceError("This is a support/reset token, not a licence key")
    if data.get("m") not in ("*", None, "", install_id()):
        raise LicenceError(f"This key was issued for Installation ID {data.get('m')}; this computer is {install_id()}")
    exp = _parse_date(data.get("exp"))
    if not exp:
        raise LicenceError("The key has no expiry date")
    if exp < date.today() - timedelta(days=brand.GRACE_DAYS):
        raise LicenceError(f"This key expired on {exp:%d/%m/%Y}")
    _set_setting(conn, "licence_key", clean_key(text), "Subscription licence key")
    return data


def remove_key(conn):
    _set_setting(conn, "licence_key", "", "Subscription licence key")


def user_limit_message(conn, st=None, adding=1):
    """None if `adding` more active users fit the licence, else a message."""
    st = st or status(conn)
    n = active_user_count(conn)
    if n + adding > st["max_users"]:
        return (f"Your {st['plan'].lower()} allows {st['max_users']} active user(s) and you already have {n}. "
                "Deactivate a user or upgrade the subscription (Admin > Licence).")
    return None


# ----------------------------------------------------------------------------------------------- support / reset
def new_challenge(conn, kind):
    """Create a one-time challenge code for a support ('support') or password-reset ('reset') request."""
    code = "-".join(secrets.token_hex(2).upper() for _ in range(3))
    _set_setting(conn, f"{kind}_challenge", json.dumps(dict(code=code, at=datetime.now().isoformat(timespec="minutes"))),
                 f"Pending {kind} challenge (one-time)")
    return code


def current_challenge(conn, kind):
    try:
        return json.loads(_setting(conn, f"{kind}_challenge") or "{}")
    except ValueError:
        return {}


def clear_challenge(conn, kind):
    _set_setting(conn, f"{kind}_challenge", "", "")


def verify_signed_request(conn, text, kind, testing=False, public_key=None) -> dict:
    """Check a support or reset token against the pending challenge, this installation and its expiry."""
    data = decode_token(text, public_key)
    if data.get("t") != kind:
        raise LicenceError(f"This is not a {kind} token")
    ch = current_challenge(conn, kind)
    if not ch.get("code"):
        raise LicenceError(f"No {kind} request is pending on this computer - generate a new request code first")
    if data.get("ch") != ch["code"]:
        raise LicenceError("The token does not match the request code shown on this computer")
    if data.get("m") not in ("*", install_id()):
        raise LicenceError("The token was issued for a different computer")
    exp = data.get("exp")
    try:
        if datetime.fromisoformat(exp) < datetime.now():
            raise LicenceError("The token has expired - ask for a new one")
    except (TypeError, ValueError):
        raise LicenceError("The token has no valid expiry")
    return data
