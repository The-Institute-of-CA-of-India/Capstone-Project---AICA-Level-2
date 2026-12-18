"""Passwords, encryption of sensitive fields, masking."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path

import bcrypt
from cryptography.fernet import Fernet, InvalidToken

PASSWORD_RULES = [
    (r".{8,}", "at least 8 characters"),
    (r"[A-Z]", "one capital letter"),
    (r"[a-z]", "one small letter"),
    (r"[0-9]", "one number"),
    (r"[^A-Za-z0-9]", "one special character"),
]
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def password_problems(password: str) -> list[str]:
    return [msg for pattern, msg in PASSWORD_RULES if not re.search(pattern, password or "")]


def password_strength(password: str) -> int:
    """0-100 score for the strength meter."""
    score = (5 - len(password_problems(password))) * 16
    if len(password or "") >= 12:
        score += 20
    return max(0, min(100, score))


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def check_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("ascii"))
    except ValueError:
        return False


def valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match((email or "").strip()))


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Cipher:
    """AES (Fernet) encryption for sensitive fields; key file lives in the storage root."""

    def __init__(self, key_file: str | Path):
        self.key_file = Path(key_file)
        if not self.key_file.exists():
            self.key_file.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(Fernet.generate_key())
        self._key = self.key_file.read_bytes().strip()
        self._fernet = Fernet(self._key)

    def encrypt(self, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        return self._fernet.encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str | None) -> str:
        if not token:
            return ""
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError):
            return ""

    def lookup_hash(self, value: str | None) -> str | None:
        """Keyed hash so duplicates can be found without decrypting everything."""
        if not value:
            return None
        normal = re.sub(r"\s+", "", value).upper()
        return hmac.new(self._key, normal.encode("utf-8"), hashlib.sha256).hexdigest()


def mask_aadhaar(number: str | None) -> str:
    digits = re.sub(r"\D", "", number or "")
    if len(digits) < 4:
        return ""
    return f"XXXX XXXX {digits[-4:]}"


def format_aadhaar(number: str | None) -> str:
    digits = re.sub(r"\D", "", number or "")
    if len(digits) != 12:
        return digits
    return f"{digits[:4]} {digits[4:8]} {digits[8:]}"
