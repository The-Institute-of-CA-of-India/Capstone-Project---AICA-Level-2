"""GSTIN format and checksum validation."""
from __future__ import annotations

import re

_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z][A-Z][0-9A-Z]$")
# Generic pattern also covering TDS/TCS/NRTP/UN-body registrations.
GSTIN_LOOSE_RE = re.compile(r"^[0-9]{2}[0-9A-Z]{13}$")


def normalize_gstin(value) -> str:
    if value is None:
        return ""
    text = str(value).strip().upper()
    if text in ("NAN", "NONE", "NAT", "-"):
        return ""
    return re.sub(r"\s+", "", text)


def checksum_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        val = _CHARS.index(ch) * (2 if i % 2 else 1)
        total += val // 36 + val % 36
    return _CHARS[(36 - total % 36) % 36]


def validate_gstin(value) -> tuple[bool, str]:
    """Return (is_valid, reason). reason is '' when valid."""
    g = normalize_gstin(value)
    if not g:
        return False, "Missing GSTIN"
    if len(g) != 15:
        return False, f"GSTIN must be 15 characters (found {len(g)})"
    if not GSTIN_LOOSE_RE.match(g) or any(c not in _CHARS for c in g):
        return False, "Invalid GSTIN format"
    state = int(g[:2])
    if not (1 <= state <= 38 or state in (97, 99)):
        return False, f"Invalid state code {g[:2]}"
    if checksum_char(g[:14]) != g[14]:
        return False, "GSTIN checksum mismatch"
    return True, ""


def pan_of(gstin: str) -> str:
    g = normalize_gstin(gstin)
    return g[2:12] if len(g) == 15 else ""


def make_gstin(state: str, pan: str, entity: str = "1") -> str:
    """Build a checksum-valid GSTIN (used for anonymized sample data/tests)."""
    first14 = f"{state}{pan}{entity}Z"
    return first14 + checksum_char(first14)
