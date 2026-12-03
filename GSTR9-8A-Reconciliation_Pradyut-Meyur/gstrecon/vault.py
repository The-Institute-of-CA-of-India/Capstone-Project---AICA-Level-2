"""Encrypted credential vault.

A master password (never stored) is stretched with PBKDF2-HMAC-SHA256 into a
Fernet key. Only a random salt and an encrypted verification token are kept in
the database, so stored GST portal passwords cannot be decrypted without the
master password. "Logout" simply discards the in-memory key.
"""
from __future__ import annotations

import base64
import os

import hashlib

try:  # preferred: the compiled `cryptography` package
    from cryptography.fernet import Fernet, InvalidToken
    BACKEND = "cryptography"
except Exception:  # e.g. "DLL load failed while importing _rust" on some Windows PCs
    from .fernet_compat import Fernet, InvalidToken
    BACKEND = "built-in (pure Python, Fernet-compatible)"

from .db import Database

ITERATIONS = 600_000
_VERIFY_PLAINTEXT = b"GSTRECON-VAULT-OK"
MIN_MASTER_LEN = 8


class VaultError(Exception):
    pass


class InvalidMasterPassword(VaultError):
    pass


def _derive(master: str, salt: bytes, iterations: int) -> bytes:
    key = hashlib.pbkdf2_hmac("sha256", master.encode("utf-8"), salt, iterations, dklen=32)
    return base64.urlsafe_b64encode(key)


class UnlockedVault:
    """In-memory handle holding the derived key. Discard it to lock the vault."""

    def __init__(self, fernet: Fernet):
        self._f = fernet

    def encrypt(self, secret: str) -> str:
        return self._f.encrypt(secret.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        try:
            return self._f.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise VaultError("Stored credential cannot be decrypted with this master key") from exc

    def __repr__(self) -> str:  # never reveal key material
        return "<UnlockedVault>"


class Vault:
    def __init__(self, db: Database):
        self.db = db

    def is_initialized(self) -> bool:
        return self.db.get_meta("vault_salt") is not None

    def initialize(self, master: str) -> UnlockedVault:
        if self.is_initialized():
            raise VaultError("Vault already initialised")
        if len(master) < MIN_MASTER_LEN:
            raise VaultError(f"Master password must be at least {MIN_MASTER_LEN} characters")
        salt = os.urandom(16)
        fernet = Fernet(_derive(master, salt, ITERATIONS))
        self.db.set_meta("vault_salt", salt)
        self.db.set_meta("vault_iterations", str(ITERATIONS))
        self.db.set_meta("vault_verifier", fernet.encrypt(_VERIFY_PLAINTEXT))
        self.db.audit("VAULT_INITIALISED")
        return UnlockedVault(fernet)

    def unlock(self, master: str) -> UnlockedVault:
        if not self.is_initialized():
            raise VaultError("Vault not initialised")
        salt = self.db.get_meta("vault_salt")
        iterations = int(self.db.get_meta("vault_iterations") or ITERATIONS)
        fernet = Fernet(_derive(master, salt, iterations))
        try:
            ok = fernet.decrypt(self.db.get_meta("vault_verifier")) == _VERIFY_PLAINTEXT
        except InvalidToken:
            ok = False
        if not ok:
            self.db.audit("LOGIN_FAILED")
            raise InvalidMasterPassword("Incorrect master password")
        self.db.audit("LOGIN")
        return UnlockedVault(fernet)

    def change_master(self, old: str, new: str) -> UnlockedVault:
        if len(new) < MIN_MASTER_LEN:
            raise VaultError(f"Master password must be at least {MIN_MASTER_LEN} characters")
        old_v = self.unlock(old)
        salt = os.urandom(16)
        new_f = Fernet(_derive(new, salt, ITERATIONS))
        new_v = UnlockedVault(new_f)
        rows = self.db.query("SELECT id, password_enc FROM clients WHERE password_enc IS NOT NULL")
        re_encrypted = [(new_v.encrypt(old_v.decrypt(r["password_enc"])), r["id"]) for r in rows]
        for token, cid in re_encrypted:
            self.db.execute("UPDATE clients SET password_enc=? WHERE id=?", (token, cid))
        self.db.set_meta("vault_salt", salt)
        self.db.set_meta("vault_iterations", str(ITERATIONS))
        self.db.set_meta("vault_verifier", new_f.encrypt(_VERIFY_PLAINTEXT))
        self.db.audit("MASTER_PASSWORD_CHANGED", f"{len(re_encrypted)} credentials re-encrypted")
        return new_v
