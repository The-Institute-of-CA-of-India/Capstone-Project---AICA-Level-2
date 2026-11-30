"""Data protection controls.

Designed around Oman's Personal Data Protection Law (Royal Decree 6/2022)
and its Executive Regulations (Ministerial Decision 34/2024), and the
general expectation of GCC corporates that master data stays in-house.

Controls:
  1. Offline guard     - blocks all outbound network connections while the engine runs.
  2. Data minimisation - only mapped columns are loaded; everything else is dropped.
  3. Pseudonymisation  - keyed HMAC-SHA256 tokens replace names, emails and phones
                         in any output meant for sharing (consultants, AI prompts, demos).
  4. Masking           - VATIN and CR shown as OM******1234 in shared outputs.
  5. Audit trail       - who ran what, when, on which file (by hash), with which options.
                         The audit log never contains record-level data.

Not legal advice. Confirm your lawful basis, retention period and any
cross-border transfer with your Data Protection Officer.
"""

import getpass
import hashlib
import hmac
import json
import os
import platform
import secrets
import socket
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class NetworkBlockedError(RuntimeError):
    pass


@contextmanager
def offline_guard():
    """Refuse every outbound socket connection inside this block."""
    original_connect = socket.socket.connect
    original_create = socket.create_connection

    def _blocked(*_args, **_kwargs):
        raise NetworkBlockedError(
            "Network access is disabled: master data must not leave this machine."
        )

    socket.socket.connect = _blocked
    socket.create_connection = _blocked
    try:
        yield
    finally:
        socket.socket.connect = original_connect
        socket.create_connection = original_create


def load_or_create_key(key_path: Path) -> bytes:
    """Per-installation secret for pseudonymisation. Keep it out of shared folders."""
    key_path = Path(key_path)
    if key_path.exists():
        return key_path.read_bytes()
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    key_path.write_bytes(key)
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    return key


class Pseudonymiser:
    """Stable, irreversible tokens: the same input always gives the same token
    with the same key, so duplicates stay visible after masking."""

    def __init__(self, key: bytes):
        self._key = key

    def token(self, value, prefix: str) -> str:
        if value is None or str(value).strip() == "":
            return ""
        digest = hmac.new(self._key, str(value).strip().upper().encode("utf-8"), hashlib.sha256)
        return f"{prefix}-{digest.hexdigest()[:10].upper()}"


def mask_identifier(value) -> str:
    """OM1100012379 -> OM******2379"""
    if value is None:
        return ""
    s = str(value).strip()
    if len(s) <= 4:
        return "*" * len(s)
    head = s[:2] if s[:2].isalpha() else ""
    return head + "*" * (len(s) - len(head) - 4) + s[-4:]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class AuditLog:
    """Append-only JSON-lines log of runs. Holds metadata only."""

    def __init__(self, log_path: Path):
        self.path = Path(log_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = str(uuid.uuid4())

    def write(self, event: str, **details):
        entry = {
            "run_id": self.run_id,
            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "user": getpass.getuser(),
            "host": platform.node(),
            "event": event,
            **details,
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry
