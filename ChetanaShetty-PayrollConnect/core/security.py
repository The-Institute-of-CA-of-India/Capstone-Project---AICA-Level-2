"""Security primitives for Payroll Connect.

* Passwords: scrypt (memory-hard) with a per-user salt; constant-time verification.
* Data at rest: a random 256-bit data-encryption key (DEK) encrypts sensitive fields
  (PAN, bank account) with AES-256-GCM. The DEK is never stored in clear - it is wrapped
  separately for every user with a key derived from that user's password (envelope encryption).
* Transfer files: X25519 (ECDH) + HKDF-SHA256 + AES-256-GCM, signed with Ed25519
  (see import_export/payroll_exchange.py). No password or key is embedded in source code.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 1
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
TAN_RE = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


class SecurityError(Exception):
    pass


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


# ------------------------------------------------------------------ passwords
def password_problems(password: str) -> list[str]:
    problems = []
    if len(password) < 8:
        problems.append("at least 8 characters")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        problems.append("letters and digits")
    return problems


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${b64e(salt)}${b64e(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode("utf-8"), salt=b64d(salt), n=int(n), r=int(r), p=int(p),
                              dklen=len(b64d(digest)))
        return hmac.compare_digest(calc, b64d(digest))
    except Exception:
        return False


def derive_kek(password: str, salt_b64: str) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=b64d(salt_b64), n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P,
                          dklen=32)


def new_salt() -> str:
    return b64e(os.urandom(16))


# ------------------------------------------------------------------ AEAD helpers
def aead_encrypt(key: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def aead_decrypt(key: bytes, blob: bytes, aad: bytes = b"") -> bytes:
    try:
        return AESGCM(key).decrypt(blob[:12], blob[12:], aad)
    except Exception as exc:
        raise SecurityError("Decryption failed - wrong key or data has been tampered with.") from exc


def wrap_key(kek: bytes, dek: bytes) -> str:
    return b64e(aead_encrypt(kek, dek, b"PayrollConnect-DEK"))


def unwrap_key(kek: bytes, wrapped: str) -> bytes:
    return aead_decrypt(kek, b64d(wrapped), b"PayrollConnect-DEK")


class FieldCipher:
    """Encrypts individual sensitive fields with the unlocked data-encryption key."""
    PREFIX = "enc1:"

    def __init__(self, dek: bytes):
        if len(dek) != 32:
            raise SecurityError("Invalid data key")
        self._dek = dek
        self._index_key = hashlib.sha256(b"PayrollConnect-blind-index" + dek).digest()

    @staticmethod
    def generate_dek() -> bytes:
        return secrets.token_bytes(32)

    @property
    def dek(self) -> bytes:
        return self._dek

    def encrypt(self, value: str | None) -> str | None:
        if value in (None, ""):
            return None
        return self.PREFIX + b64e(aead_encrypt(self._dek, value.encode("utf-8"), b"field"))

    def decrypt(self, token: str | None) -> str:
        if not token:
            return ""
        if not token.startswith(self.PREFIX):
            raise SecurityError("Unexpected field format")
        return aead_decrypt(self._dek, b64d(token[len(self.PREFIX):]), b"field").decode("utf-8")

    def blind_index(self, value: str | None) -> str | None:
        if not value:
            return None
        return hmac.new(self._index_key, value.strip().upper().encode("utf-8"), hashlib.sha256).hexdigest()

    def encrypt_bytes(self, data: bytes, aad: bytes = b"blob") -> bytes:
        return aead_encrypt(self._dek, data, aad)

    def decrypt_bytes(self, data: bytes, aad: bytes = b"blob") -> bytes:
        return aead_decrypt(self._dek, data, aad)


# ------------------------------------------------------------------ masking / validation
def mask_pan(pan: str | None) -> str:
    if not pan:
        return ""
    pan = pan.strip().upper()
    if len(pan) < 6:
        return "X" * len(pan)
    return pan[:2] + "X" * (len(pan) - 5) + pan[-3:]


def mask_account(acct: str | None) -> str:
    if not acct:
        return ""
    acct = re.sub(r"\s", "", str(acct))
    if len(acct) <= 4:
        return "X" * len(acct)
    return "X" * (len(acct) - 4) + acct[-4:]


def valid_pan(pan: str | None) -> bool:
    return bool(pan) and bool(PAN_RE.match(pan.strip().upper()))


def valid_tan(tan: str | None) -> bool:
    return bool(tan) and bool(TAN_RE.match(tan.strip().upper()))


def valid_ifsc(ifsc: str | None) -> bool:
    return bool(ifsc) and bool(IFSC_RE.match(ifsc.strip().upper()))


# ------------------------------------------------------------------ key pairs
class KeyPair:
    """X25519 (encryption) + Ed25519 (signing) identity of one installation."""

    def __init__(self, enc_private: X25519PrivateKey, sign_private: Ed25519PrivateKey):
        self.enc_private = enc_private
        self.sign_private = sign_private

    @classmethod
    def generate(cls) -> "KeyPair":
        return cls(X25519PrivateKey.generate(), Ed25519PrivateKey.generate())

    def to_private_json(self) -> str:
        raw = lambda k: b64e(k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                             serialization.NoEncryption()))
        return json.dumps({"enc": raw(self.enc_private), "sign": raw(self.sign_private)})

    @classmethod
    def from_private_json(cls, text: str) -> "KeyPair":
        data = json.loads(text)
        return cls(X25519PrivateKey.from_private_bytes(b64d(data["enc"])),
                   Ed25519PrivateKey.from_private_bytes(b64d(data["sign"])))

    @property
    def enc_public_b64(self) -> str:
        return public_b64(self.enc_private.public_key())

    @property
    def sign_public_b64(self) -> str:
        return public_b64(self.sign_private.public_key())

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.sign_public_b64, self.enc_public_b64)


def public_b64(key) -> str:
    return b64e(key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def load_x25519_public(b64: str) -> X25519PublicKey:
    return X25519PublicKey.from_public_bytes(b64d(b64))


def load_ed25519_public(b64: str) -> Ed25519PublicKey:
    return Ed25519PublicKey.from_public_bytes(b64d(b64))


def fingerprint(sign_pub_b64: str, enc_pub_b64: str) -> str:
    h = hashlib.sha256((sign_pub_b64 + "|" + enc_pub_b64).encode("ascii")).hexdigest().upper()[:24]
    return " ".join(h[i:i + 4] for i in range(0, len(h), 4))


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")
