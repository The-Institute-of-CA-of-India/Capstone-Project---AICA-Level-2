"""Licensing: 7-day trial, then signed licence keys bound to a PC with an expiry date.

* Licence keys are signed by the vendor's PRIVATE key (Licence Manager, never shipped).
  The application only contains the PUBLIC key, so keys cannot be forged.
* Key format: GST9-<payload base64url>.<signature base64url>
  payload = {"v":1, "id", "cust", "mid" (machine id or "*"), "iss", "exp" (yyyy-mm-dd)}
* The trial start date is kept in the database, in a hidden marker file in the user's
  profile and (on Windows) in the registry; the earliest one wins, so deleting the data
  folder does not restart the trial. A clock set back by more than 2 days is detected.
* Without a licence configuration file the application runs unrestricted (developer mode).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from . import ed25519

TRIAL_DAYS = 7
RENEW_WARNING_DAYS = 30
CLOCK_TOLERANCE_DAYS = 2
PREFIX = "GST9-"
CONFIG_NAME = "license_config.json"


# ---- licence contact (shown in the trial version and on the licence screens) -----------------------
CONTACT = {"name": "PRADYUT MEYUR", "phone": "9831802787", "email": "gdascoca@yahoo.co.in"}

# ---- configuration (public key, vendor details) -------------------------------------------
def config_path() -> Path:
    here = Path(__file__).with_name(CONFIG_NAME)
    if here.exists():
        return here
    return Path(getattr(sys, "_MEIPASS", ".")) / "gstrecon_resources" / CONFIG_NAME


def load_config() -> dict | None:
    p = config_path()
    if not p.exists():
        return None
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
        bytes.fromhex(cfg["public_key"])
        return cfg
    except Exception:
        return None


# ---- machine id ---------------------------------------------------------------------------------
def _windows_machine_guid() -> str | None:
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                           winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0))
        return winreg.QueryValueEx(k, "MachineGuid")[0]
    except Exception:
        return None


def machine_id() -> str:
    """Stable ID of this PC (Windows MachineGuid; /etc/machine-id on Linux)."""
    raw = os.environ.get("GST_RECON_MACHINE_ID_SEED")      # tests only
    if not raw:
        raw = _windows_machine_guid()
    if not raw:
        for f in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            try:
                raw = Path(f).read_text().strip()
                break
            except OSError:
                continue
    if not raw:
        raw = f"{platform.node()}|{uuid.getnode()}"
    h = hashlib.sha256(("gstr9-recon|" + raw).encode()).hexdigest().upper()[:16]
    return "-".join(h[i:i + 4] for i in range(0, 16, 4))


# ---- key encoding -------------------------------------------------------------------------------------
def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_key(private_key: bytes, payload: dict) -> str:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return PREFIX + _b64e(body) + "." + _b64e(ed25519.sign(private_key, body))


class LicenceError(Exception):
    pass


def parse_key(key: str, public_key_hex: str) -> dict:
    key = "".join((key or "").split())          # tolerate line breaks / spaces from e-mail
    if not key.startswith(PREFIX) or "." not in key:
        raise LicenceError("This is not a licence key for this tool.")
    body_s, sig_s = key[len(PREFIX):].split(".", 1)
    try:
        body, sig = _b64d(body_s), _b64d(sig_s)
    except Exception as exc:
        raise LicenceError("The licence key is damaged – copy it again exactly as received.") from exc
    if not ed25519.verify(bytes.fromhex(public_key_hex), body, sig):
        raise LicenceError("The licence key is not valid (signature check failed).")
    payload = json.loads(body)
    payload["exp_date"] = date.fromisoformat(payload["exp"])
    return payload


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:                           # 29 February
        return d.replace(year=d.year + years, day=28)


# ---- tamper-resistant markers (trial start, last seen date) ----------------------------------------------
def _marker_file() -> Path:
    base = os.environ.get("GST_RECON_MARKER_DIR") or str(Path.home())
    return Path(base) / ".gstr9recon" / "state.json"


def _read_markers(db) -> list[dict]:
    out = []
    v = db.get_meta("lic_state")
    if v:
        try:
            out.append(json.loads(v))
        except Exception:
            pass
    try:
        out.append(json.loads(_marker_file().read_text()))
    except Exception:
        pass
    if sys.platform == "win32" and not os.environ.get("GST_RECON_MARKER_DIR"):
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\GSTR9Recon")
            out.append(json.loads(winreg.QueryValueEx(k, "State")[0]))
        except Exception:
            pass
    return out


def _write_markers(db, state: dict) -> None:
    txt = json.dumps(state)
    db.set_meta("lic_state", txt)
    try:
        f = _marker_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt)
    except Exception:
        pass
    if sys.platform == "win32" and not os.environ.get("GST_RECON_MARKER_DIR"):
        try:
            import winreg
            k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\GSTR9Recon")
            winreg.SetValueEx(k, "State", 0, winreg.REG_SZ, txt)
        except Exception:
            pass


# ---- status ---------------------------------------------------------------------------------------------
def status(db, today: date | None = None) -> dict:
    """state: unconfigured | trial | licensed | trial_over | expired | clock"""
    cfg = load_config()
    mid = machine_id()
    base = {"machine_id": mid, "vendor": CONTACT["name"],
            "contact": f"Phone {CONTACT['phone']} · E-mail {CONTACT['email']}", "trial_days": TRIAL_DAYS}
    if not cfg:
        return {**base, "state": "unconfigured", "ok": True}
    today = today or date.today()
    markers = _read_markers(db)
    starts = [date.fromisoformat(m["trial_start"]) for m in markers if m.get("trial_start")]
    seens = [date.fromisoformat(m["last_seen"]) for m in markers if m.get("last_seen")]
    trial_start = min(starts) if starts else today
    last_seen = max(seens) if seens else today
    if today < last_seen - timedelta(days=CLOCK_TOLERANCE_DAYS):
        return {**base, "state": "clock", "ok": False, "last_seen": last_seen}
    _write_markers(db, {"trial_start": trial_start.isoformat(), "last_seen": max(last_seen, today).isoformat()})

    info = None
    key = db.get_meta("lic_key")
    if key:
        try:
            payload = parse_key(key, cfg["public_key"])
            if payload.get("mid") in ("*", mid):
                info = payload
        except LicenceError:
            info = None
    if info:
        days_left = (info["exp_date"] - today).days
        st = "licensed" if days_left >= 0 else "expired"
        return {**base, "state": st, "ok": st == "licensed", "customer": info.get("cust", ""),
                "expiry": info["exp_date"], "days_left": days_left, "licence_id": info.get("id", ""),
                "renew_soon": 0 <= days_left <= RENEW_WARNING_DAYS}
    trial_end = trial_start + timedelta(days=TRIAL_DAYS - 1)
    days_left = (trial_end - today).days
    if days_left >= 0:
        return {**base, "state": "trial", "ok": True, "trial_start": trial_start, "trial_end": trial_end,
                "days_left": days_left}
    return {**base, "state": "trial_over", "ok": False, "trial_start": trial_start, "trial_end": trial_end}


def activate(db, key: str, today: date | None = None) -> dict:
    """Validate and store a licence key. Raises LicenceError with a user-readable message."""
    cfg = load_config()
    if not cfg:
        raise LicenceError("Licensing is not configured in this copy of the tool.")
    payload = parse_key(key, cfg["public_key"])
    mid = machine_id()
    if payload.get("mid") not in ("*", mid):
        raise LicenceError(f"This licence key was issued for another computer (Machine ID {payload.get('mid')}). "
                           f"This computer's Machine ID is {mid}.")
    today = today or date.today()
    if payload["exp_date"] < today:
        raise LicenceError(f"This licence key expired on {payload['exp_date']:%d-%m-%Y}. Ask for a renewal key.")
    db.set_meta("lic_key", "".join(key.split()))
    db.audit("LICENCE_ACTIVATED", f"licence {payload.get('id', '')} for {payload.get('cust', '')}, valid till "
             f"{payload['exp_date']:%d-%m-%Y}")
    return payload


def issue(private_key: bytes, customer: str, machine: str, expiry: date, licence_id: str | None = None) -> str:
    payload = {"v": 1, "id": licence_id or ("L" + datetime.now().strftime("%Y%m%d%H%M%S")), "cust": customer.strip(),
               "mid": machine.strip().upper() or "*", "iss": date.today().isoformat(), "exp": expiry.isoformat()}
    return make_key(private_key, payload)
