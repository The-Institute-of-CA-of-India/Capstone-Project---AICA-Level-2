"""Shared SQLite database with a lock file so several staff PCs can write safely.

SQLite's own locking is unreliable on Windows network shares, so every write
goes through `Database.write()`, which takes an exclusive lock file first
(with retries and a stale-lock timeout) and then a BEGIN IMMEDIATE transaction.
"""
from __future__ import annotations

import contextlib
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from .config import system_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS counters (
    name TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name TEXT,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('Admin','Staff')),
    verified INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    last_login TEXT,
    created_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS verification_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    purpose TEXT NOT NULL CHECK(purpose IN ('verify','reset')),
    token_hash TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    expires_on TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    father_name TEXT,
    relation TEXT,
    spouse_name TEXT,
    spouse_source TEXT,
    dob_enc TEXT,
    gender TEXT,
    address_enc TEXT,
    pan TEXT NOT NULL UNIQUE,
    aadhaar_enc TEXT,
    aadhaar_hash TEXT,
    aadhaar_last4 TEXT,
    mobile_enc TEXT,
    email_enc TEXT,
    folder_name TEXT NOT NULL,
    consent INTEGER NOT NULL DEFAULT 0,
    consent_date TEXT,
    status TEXT NOT NULL DEFAULT 'Incomplete',
    pending_flags TEXT NOT NULL DEFAULT '',
    deleted INTEGER NOT NULL DEFAULT 0,
    created_by TEXT,
    created_on TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_clients_name ON clients(full_name);
CREATE INDEX IF NOT EXISTS idx_clients_aadhaar ON clients(aadhaar_hash);
CREATE TABLE IF NOT EXISTS business_details (
    client_code TEXT PRIMARY KEY REFERENCES clients(code),
    gstin TEXT, udyam_no TEXT, fssai_no TEXT, shop_act_no TEXT,
    sansthan_aadhaar_no TEXT, trade_name TEXT, business_address TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_code TEXT NOT NULL REFERENCES clients(code),
    doc_type TEXT NOT NULL,
    description TEXT,
    doc_number TEXT,
    trade_name TEXT,
    page INTEGER,
    file_name TEXT NOT NULL,
    original_name TEXT,
    file_hash TEXT,
    issue_date TEXT,
    expiry_date TEXT,
    registration_date TEXT,
    source TEXT,
    uploaded_by TEXT,
    uploaded_on TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0,
    deleted INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_docs_client ON documents(client_code);
CREATE INDEX IF NOT EXISTS idx_docs_number ON documents(doc_number);
CREATE TABLE IF NOT EXISTS client_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_code TEXT NOT NULL,
    field TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    changed_by TEXT,
    changed_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    user_email TEXT,
    action TEXT NOT NULL,
    client_code TEXT,
    details TEXT
);
CREATE TABLE IF NOT EXISTS doc_labels (
    doc_type TEXT PRIMARY KEY,
    label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recycle_bin (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK(kind IN ('document','client')),
    ref_id INTEGER,
    client_code TEXT,
    original_path TEXT,
    bin_path TEXT,
    deleted_by TEXT,
    deleted_on TEXT NOT NULL,
    purge_after TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS export_templates (
    name TEXT PRIMARY KEY,
    columns TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rename_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch TEXT NOT NULL,
    document_id INTEGER,
    old_name TEXT,
    new_name TEXT,
    ts TEXT NOT NULL,
    undone INTEGER NOT NULL DEFAULT 0
);
"""

DEFAULT_SETTINGS = {
    "include_code_in_file_names": "1",
    "expiry_alert_days_1": "30",
    "expiry_alert_days_2": "90",
    "inactivity_lock_minutes": "15",
    "lockout_attempts": "5",
    "lockout_minutes": "15",
    "recycle_days": "30",
    "smtp_host": "",
    "smtp_port": "587",
    "smtp_user": "",
    "smtp_password_enc": "",
    "smtp_use_tls": "1",
    "smtp_sender": "",
    "firm_name": "",
    "last_backup": "",
}


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class LockTimeout(RuntimeError):
    pass


class Database:
    LOCK_STALE_SECONDS = 30

    def __init__(self, storage_root: str | Path):
        self.storage_root = Path(storage_root)
        self.sys_dir = system_dir(storage_root)
        for sub in ("", "BACKUP", "RECYCLE_BIN", "LOGS"):
            (self.sys_dir / sub).mkdir(parents=True, exist_ok=True)
        self.path = self.sys_dir / "kyc.db"
        self.lock_path = self.sys_dir / "kyc.db.lock"
        self._init_schema()

    # -- connections ---------------------------------------------------
    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=DELETE")  # WAL is unsafe on network shares
        conn.execute("PRAGMA busy_timeout=15000")
        return conn

    @contextlib.contextmanager
    def file_lock(self, timeout: float = 20.0):
        start = time.monotonic()
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {now()}".encode())
                os.close(fd)
                break
            except FileExistsError:
                try:
                    age = time.time() - self.lock_path.stat().st_mtime
                    if age > self.LOCK_STALE_SECONDS:
                        self.lock_path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() - start > timeout:
                    raise LockTimeout("The shared database is busy. Please try again in a moment.")
                time.sleep(0.2)
        try:
            yield
        finally:
            try:
                self.lock_path.unlink(missing_ok=True)
            except OSError:
                pass

    @contextlib.contextmanager
    def write(self):
        """Exclusive write transaction across all staff PCs."""
        with self.file_lock():
            conn = self.connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.close()

    @contextlib.contextmanager
    def read(self):
        conn = self.connect()
        try:
            yield conn
        finally:
            conn.close()

    # -- setup ---------------------------------------------------------
    def _init_schema(self) -> None:
        from .naming import DEFAULT_DOC_LABELS

        with self.file_lock():
            conn = self.connect()
            try:
                conn.executescript(SCHEMA)
                for k, v in DEFAULT_SETTINGS.items():
                    conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
                for k, v in DEFAULT_DOC_LABELS.items():
                    conn.execute("INSERT OR IGNORE INTO doc_labels(doc_type, label) VALUES(?, ?)", (k, v))
                conn.execute("INSERT OR IGNORE INTO counters(name, value) VALUES('client_code', 0)")
            finally:
                conn.close()

    # -- helpers -------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self.read() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row and row["value"] is not None else default

    def set_setting(self, key: str, value: str) -> None:
        with self.write() as conn:
            conn.execute("INSERT INTO settings(key, value) VALUES(?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    def labels(self) -> dict[str, str]:
        with self.read() as conn:
            return {r["doc_type"]: r["label"] for r in conn.execute("SELECT * FROM doc_labels")}

    def audit(self, user: str | None, action: str, client_code: str | None = None,
              details: str = "", conn: sqlite3.Connection | None = None) -> None:
        sql = "INSERT INTO audit_log(ts, user_email, action, client_code, details) VALUES(?,?,?,?,?)"
        args = (now(), user, action, client_code, details)
        if conn is not None:
            conn.execute(sql, args)
        else:
            with self.write() as c:
                c.execute(sql, args)
