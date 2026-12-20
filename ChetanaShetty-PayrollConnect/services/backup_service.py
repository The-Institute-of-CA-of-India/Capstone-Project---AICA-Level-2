"""Encrypted backup & restore of the application database, and data-retention purge."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from core.security import aead_decrypt, aead_encrypt, b64d, b64e, derive_kek, new_salt, password_problems, SecurityError
from database import audit
from database.connection import Database, now_iso

MAGIC = b"PCBACKUP1\n"


class BackupError(Exception):
    pass


def create_backup(db: Database, target: Path, password: str, username: str, app_name: str) -> Path:
    problems = password_problems(password)
    if problems:
        raise BackupError("Backup password must contain " + " and ".join(problems) + ".")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = Path(tmp) / "snapshot.db"
        db.backup_to(tmp_db)
        raw = tmp_db.read_bytes()
    salt = new_salt()
    meta = {"app": app_name, "schema_version": db.schema_version, "created_at": now_iso(), "created_by": username,
            "salt": salt, "size": len(raw)}
    header = json.dumps(meta).encode("utf-8")
    blob = aead_encrypt(derive_kek(password, salt), raw, header)
    target = Path(target)
    with open(target, "wb") as fh:
        fh.write(MAGIC + len(header).to_bytes(4, "big") + header + blob)
    audit.log(db, username, "backup", "create", new={"file": target.name, "size": len(raw)})
    return target


def read_backup_meta(path: Path) -> dict:
    data = Path(path).read_bytes()
    if not data.startswith(MAGIC):
        raise BackupError("Not a Payroll Connect backup file.")
    n = int.from_bytes(data[len(MAGIC):len(MAGIC) + 4], "big")
    return json.loads(data[len(MAGIC) + 4:len(MAGIC) + 4 + n].decode("utf-8"))


def restore_backup(db: Database, source: Path, password: str, username: str, app_name: str) -> Path:
    data = Path(source).read_bytes()
    if not data.startswith(MAGIC):
        raise BackupError("Not a Payroll Connect backup file.")
    n = int.from_bytes(data[len(MAGIC):len(MAGIC) + 4], "big")
    header = data[len(MAGIC) + 4:len(MAGIC) + 4 + n]
    meta = json.loads(header.decode("utf-8"))
    if meta.get("app") != app_name:
        raise BackupError(f"This backup belongs to the {meta.get('app')} application, not {app_name}.")
    try:
        raw = aead_decrypt(derive_kek(password, meta["salt"]), data[len(MAGIC) + 4 + n:], header)
    except SecurityError as exc:
        raise BackupError("Wrong backup password, or the backup file is damaged/tampered.") from exc
    # safety copy of the current database before replacing it
    safety = db.path.with_name(f"{db.path.stem}_before_restore_{datetime.now():%Y%m%d_%H%M%S}.db")
    db.backup_to(safety)
    fd, tmp_name = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        tmp.write_bytes(raw)
        check = sqlite3.connect(str(tmp))
        ok = check.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        check.close()
        if ok != "ok" or "app_users" not in tables:
            raise BackupError("Backup database failed the integrity check.")
        db.replace_with(tmp)
    finally:
        tmp.unlink(missing_ok=True)
    audit.log(db, username, "backup", "restore", new={"file": Path(source).name, "safety_copy": safety.name})
    return safety


def purge_older_than(db: Database, keep_years: int, username: str) -> int:
    """Data retention: delete payroll runs older than the retention period (secure_delete is ON).
    Approved runs within the statutory retention period are never purged by default."""
    if keep_years < 8:
        raise BackupError("Retention below 8 years is not permitted (statutory record-keeping).")
    cutoff = datetime.now().year - keep_years
    ids = [r["id"] for r in db.query("SELECT id FROM payroll_runs WHERE fy < ?", (cutoff,))]
    with db.transaction():
        for rid in ids:
            db.execute("DELETE FROM payroll_approvals WHERE run_id=?", (rid,))
            db.execute("UPDATE payroll_submissions SET run_id=NULL WHERE run_id=?", (rid,))
            db.execute("DELETE FROM payroll_runs WHERE id=?", (rid,))
    audit.log(db, username, "retention", "purge", new={"before_fy": cutoff, "runs": len(ids)})
    return len(ids)
