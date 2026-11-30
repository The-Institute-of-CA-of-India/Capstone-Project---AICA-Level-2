"""Reference index for New Party Check (v3.0).

After every analysis the app keeps a minimal copy of the master (one per master
type): party code, entity, normalised name, VATIN, CR, phone and IBAN. Nothing
else. On Windows the file is encrypted with the user's Windows login (DPAPI),
so a copied file cannot be read on another PC or by another user.
"""

import base64
import hashlib
import hmac
import json
import os
import sys
import zlib
from datetime import datetime
from pathlib import Path

import pandas as pd

FIELDS = ["entity", "customer_code", "name_en", "_key", "_vatin", "cr_number", "_phone", "_iban", "_country",
          "status"]
FOLDER = Path.home() / ".daqeeq" / "reference"
STALE_DAYS = 30


# ---------------------------------------------------------------- protection
def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in, blob_out = BLOB(len(data), buf), BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out))  # UI_FORBIDDEN
    if not ok:
        raise OSError("Windows data protection failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _local_key() -> bytes:
    from .security import load_or_create_key
    return load_or_create_key(Path.home() / ".fawtara_readiness" / "pseudonym.key")


def _stream(data: bytes, key: bytes) -> bytes:
    """Non-Windows fallback (development and tests only): HMAC-SHA256 keystream."""
    out = bytearray()
    for i in range(0, len(data), 32):
        ks = hmac.new(key, i.to_bytes(8, "big"), hashlib.sha256).digest()
        out += bytes(a ^ b for a, b in zip(data[i:i + 32], ks))
    return bytes(out)


def protect(raw: bytes) -> bytes:
    raw = zlib.compress(raw, 6)
    if sys.platform == "win32":
        return b"DPAPI1" + _dpapi(raw, True)
    return b"LOCAL1" + _stream(raw, _local_key())


def unprotect(blob: bytes) -> bytes:
    tag, body = blob[:6], blob[6:]
    raw = _dpapi(body, False) if tag == b"DPAPI1" else _stream(body, _local_key())
    return zlib.decompress(raw)


# ---------------------------------------------------------------- index
def _path(master_type):
    return FOLDER / f"{master_type.replace(' ', '_').lower()}.idx"


def save_index(prepared: pd.DataFrame, master_type: str, source_name: str):
    FOLDER.mkdir(parents=True, exist_ok=True)
    cols = [c for c in FIELDS if c in prepared.columns]
    payload = {"master_type": master_type, "source": source_name, "saved": datetime.now().isoformat(timespec="seconds"),
               "records": len(prepared), "rows": prepared[cols].fillna("").astype(str).to_dict("list")}
    _path(master_type).write_bytes(protect(json.dumps(payload, ensure_ascii=False).encode("utf-8")))
    try:
        os.chmod(_path(master_type), 0o600)
    except OSError:
        pass


def load_index(master_type: str):
    p = _path(master_type)
    if not p.exists():
        return None
    try:
        d = json.loads(unprotect(p.read_bytes()).decode("utf-8"))
    except Exception:        # noqa: BLE001  (created by another user or PC, or damaged)
        return None
    df = pd.DataFrame(d["rows"])
    saved = datetime.fromisoformat(d["saved"])
    return {"df": df, "source": d["source"], "saved": saved, "records": d["records"],
            "age_days": (datetime.now() - saved).days, "stale": (datetime.now() - saved).days > STALE_DAYS}


def index_info(master_type):
    i = load_index(master_type)
    return None if i is None else {k: v for k, v in i.items() if k != "df"}


def clear_all():
    n = 0
    if FOLDER.exists():
        for f in FOLDER.glob("*.idx"):
            f.unlink()
            n += 1
    return n


def index_from_file(path, master_type, as_of=None):
    """'Use another file': build an index in memory without saving it."""
    from .checks import prepare
    from .loader import load_master
    p = prepare(load_master(path)[0], as_of)
    cols = [c for c in FIELDS if c in p.columns]
    return {"df": p[cols].fillna("").astype(str), "source": Path(path).name, "saved": datetime.now(),
            "records": len(p), "age_days": 0, "stale": False}


def _b64(x):  # kept for future format versions
    return base64.b64encode(x).decode()
