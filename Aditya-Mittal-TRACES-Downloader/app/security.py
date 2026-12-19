"""Credential encryption.

Passwords are encrypted with Fernet (AES-128-CBC + HMAC-SHA256). The Fernet
master key itself is stored in the operating-system credential vault
(Windows Credential Manager via ``keyring``). If no vault is available the
key falls back to a file protected by Windows DPAPI when possible, otherwise a
plain key file with a logged warning.
"""
from __future__ import annotations

import base64
import sys
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from . import paths
from .log_setup import log, register_secret

_SERVICE = "TRACESDownloader"
_KEY_NAME = "master_key_v1"


def _dpapi(data: bytes, encrypt: bool) -> bytes | None:
    if not sys.platform.startswith("win"):
        return None
    try:  # pragma: no cover - Windows only
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = DATA_BLOB()
        fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
        if not fn(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
            return None
        out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        return out
    except Exception:
        return None


class Vault:
    def __init__(self, key_file: Path | None = None):
        self.key_file = Path(key_file or (paths.CONFIG_DIR / "master.key"))
        self.backend = "unknown"
        self._fernet = Fernet(self._load_or_create_key())

    # -- key management -------------------------------------------------------
    def _load_or_create_key(self) -> bytes:
        key = self._keyring_get()
        if key:
            self.backend = "OS credential vault"
            return key
        key = self._file_get()
        if key:
            return key
        key = Fernet.generate_key()
        if self._keyring_set(key):
            self.backend = "OS credential vault"
        else:
            self._file_set(key)
        return key

    def _keyring_get(self) -> bytes | None:
        try:
            import keyring

            val = keyring.get_password(_SERVICE, _KEY_NAME)
            return val.encode() if val else None
        except Exception:
            return None

    def _keyring_set(self, key: bytes) -> bool:
        try:
            import keyring

            keyring.set_password(_SERVICE, _KEY_NAME, key.decode())
            return keyring.get_password(_SERVICE, _KEY_NAME) == key.decode()
        except Exception:
            return False

    def _file_get(self) -> bytes | None:
        if not self.key_file.exists():
            return None
        raw = self.key_file.read_bytes()
        if raw.startswith(b"DPAPI:"):
            dec = _dpapi(base64.b64decode(raw[6:]), encrypt=False)
            if dec:
                self.backend = "Windows DPAPI key file"
                return dec
            raise RuntimeError("Could not unlock DPAPI-protected key (different Windows user?)")
        self.backend = "local key file (unprotected)"
        return raw.strip()

    def _file_set(self, key: bytes) -> None:
        self.key_file.parent.mkdir(parents=True, exist_ok=True)
        prot = _dpapi(key, encrypt=True)
        if prot:
            self.key_file.write_bytes(b"DPAPI:" + base64.b64encode(prot))
            self.backend = "Windows DPAPI key file"
        else:
            self.key_file.write_bytes(key)
            self.backend = "local key file (unprotected)"
            log.warning("No OS credential vault available - master key stored in %s", self.key_file)

    # -- public API -------------------------------------------------------------
    def encrypt(self, plaintext: str) -> str:
        register_secret(plaintext)
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str | None) -> str:
        if not token:
            return ""
        try:
            value = self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise RuntimeError("Stored password cannot be decrypted (master key changed?)") from exc
        register_secret(value)
        return value
