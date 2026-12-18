"""Optional login password. Only a salted hash is stored (never the password itself)."""
from __future__ import annotations

import hashlib
import hmac
import secrets

ITERATIONS = 200_000
MIN_LENGTH = 4


def hash_password(password: str) -> str:
    """'pbkdf2_sha256$<iterations>$<salt hex>$<hash hex>'."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, AttributeError):
        return False


def password_problem(new: str, confirm: str) -> str:
    """Friendly reason why a new password cannot be used ('' = fine)."""
    if len(new) < MIN_LENGTH:
        return f"The password must have at least {MIN_LENGTH} characters."
    if new != confirm:
        return "The two passwords do not match."
    if new.strip() != new:
        return "The password should not start or end with a space."
    return ""
