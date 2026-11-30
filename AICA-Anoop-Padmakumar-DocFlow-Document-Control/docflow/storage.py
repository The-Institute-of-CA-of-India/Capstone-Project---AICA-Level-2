"""File storage. Paths stored in the database are RELATIVE to the storage root, so the whole
storage folder can move between a local computer and the server by changing one setting."""
from __future__ import annotations

import hashlib
import os
import re
import stat
from pathlib import Path

from .config import Config
from .db import DMSError


def safe_name(s: str, limit: int = 80) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s or "file").strip("._") or "file"
    return s[-limit:]


def full_path(cfg: Config, rel: str) -> Path:
    root = cfg.storage_path.resolve()
    p = (root / rel).resolve()
    if root != p and root not in p.parents:
        raise DMSError("Invalid file path.")
    return p


def save(cfg: Config, rel: str, data: bytes, readonly: bool = False) -> str:
    p = full_path(cfg, rel)
    if p.exists():
        raise DMSError("A file with this name already exists in storage; nothing was overwritten.")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    if readonly:
        os.chmod(p, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    return hashlib.sha256(data).hexdigest()


def read(cfg: Config, rel: str) -> bytes:
    p = full_path(cfg, rel)
    if not p.exists():
        raise DMSError("The stored file is missing.")
    return p.read_bytes()


def sha256_of(cfg: Config, rel: str) -> str | None:
    p = full_path(cfg, rel)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def remove(cfg: Config, rel: str) -> bool:
    p = full_path(cfg, rel)
    if not p.exists():
        return False
    os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
    p.unlink()
    return True
