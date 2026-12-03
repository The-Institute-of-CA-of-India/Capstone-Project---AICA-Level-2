"""SQLite storage: clients, settings, vault metadata, audit log, reconciliation runs."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from .config import db_path, merge_settings
from .logging_setup import get_logger, redact

log = get_logger("gstrecon.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value BLOB);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    gstin TEXT NOT NULL UNIQUE,
    portal_user_id TEXT,
    password_enc TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    client_id INTEGER,
    client_name TEXT,
    action TEXT NOT NULL,
    details TEXT
);
CREATE TABLE IF NOT EXISTS recon_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    client_id INTEGER,
    fy TEXT,
    summary_json TEXT,
    report_path TEXT
);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else db_path()
        self._lock = threading.RLock()
        with self.connect() as con:
            con.executescript(SCHEMA)

    def connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        con.row_factory = sqlite3.Row
        return con

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock, self.connect() as con:
            cur = con.execute(sql, params)
            con.commit()
            return cur

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock, self.connect() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    # ---- meta -------------------------------------------------------------
    def get_meta(self, key: str):
        rows = self.query("SELECT value FROM meta WHERE key=?", (key,))
        return rows[0]["value"] if rows else None

    def set_meta(self, key: str, value) -> None:
        self.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))

    # ---- settings ---------------------------------------------------------
    def load_settings(self) -> dict:
        rows = self.query("SELECT key, value FROM settings")
        stored = {r["key"]: json.loads(r["value"]) for r in rows}
        return merge_settings(stored)

    def save_settings(self, settings: dict) -> None:
        for key, value in settings.items():
            self.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)",
                         (key, json.dumps(value)))

    # ---- audit ------------------------------------------------------------
    def audit(self, action: str, details: str = "", client_id: int | None = None,
              client_name: str | None = None) -> None:
        details = redact(details or "")
        self.execute(
            "INSERT INTO audit_log(ts, client_id, client_name, action, details) VALUES (?,?,?,?,?)",
            (now(), client_id, client_name, action, details),
        )
        log.info("AUDIT %s | client=%s | %s", action, client_name or client_id or "-", details)

    def audit_entries(self, limit: int = 500) -> list[dict]:
        return self.query("SELECT ts, client_name, action, details FROM audit_log "
                          "ORDER BY id DESC LIMIT ?", (limit,))

    # ---- recon runs -------------------------------------------------------
    def record_run(self, client_id: int, fy: str, summary: dict, report_path: str | None) -> None:
        self.execute("INSERT INTO recon_runs(ts, client_id, fy, summary_json, report_path) "
                     "VALUES (?,?,?,?,?)",
                     (now(), client_id, fy, json.dumps(summary, default=str), report_path))

    def runs(self, client_id: int | None = None) -> list[dict]:
        if client_id is None:
            return self.query("SELECT * FROM recon_runs ORDER BY id DESC")
        return self.query("SELECT * FROM recon_runs WHERE client_id=? ORDER BY id DESC", (client_id,))
