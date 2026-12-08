"""GSTIN format and checksum helpers, shared by checks.py and make_samples.py."""
import re

GSTIN_PATTERN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_checksum(first14: str) -> str:
    """Mod-36 Luhn checksum used for the 15th character of a GSTIN."""
    total, factor = 0, 2
    for ch in reversed(first14):
        prod = factor * _GSTIN_CHARS.index(ch)
        total += prod // 36 + prod % 36
        factor = 1 if factor == 2 else 2
    return _GSTIN_CHARS[(36 - total % 36) % 36]


def is_valid_format(gstin: str) -> bool:
    return bool(GSTIN_PATTERN.match(gstin))


def is_valid_gstin(gstin: str) -> bool:
    """True if the GSTIN matches the format and its last character is the right checksum."""
    return is_valid_format(gstin) and gstin_checksum(gstin[:14]) == gstin[14]


def make_gstin(state_code: str, pan: str, entity: str = "1") -> str:
    first14 = f"{state_code}{pan}{entity}Z"
    return first14 + gstin_checksum(first14)


def corrupt_gstin(gstin: str) -> str:
    """Return the same GSTIN with a wrong (but well-formed) check character."""
    good = gstin[-1]
    bad = _GSTIN_CHARS[(_GSTIN_CHARS.index(good) + 7) % 36]
    return gstin[:-1] + bad
