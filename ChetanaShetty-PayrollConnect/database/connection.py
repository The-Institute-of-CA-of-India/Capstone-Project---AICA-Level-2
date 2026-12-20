"""SQLite connection, application data directory and schema migrations."""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

APP_VENDOR = "PayrollConnect"


def app_data_dir(app_name: str) -> Path:
    """Writable per-user data folder (never inside the executable).

    %LOCALAPPDATA%\\PayrollConnect\\<app_name>  - overridable with PAYROLLCONNECT_HOME.
    """
    base = os.environ.get("PAYROLLCONNECT_HOME")
    if base:
        root = Path(base)
    else:
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        root = Path(local) / APP_VENDOR
    path = root / app_name
    for sub in ("", "exports", "backups", "logs"):
        (path / sub).mkdir(parents=True, exist_ok=True)
    return path


def migrations_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "database" / "migrations"


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = self._connect()
        self.migrate()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    # -- schema versioning -------------------------------------------------
    @property
    def schema_version(self) -> int:
        return self.conn.execute("PRAGMA user_version").fetchone()[0]

    def migrate(self) -> None:
        files = sorted(migrations_dir().glob("*.sql"))
        current = self.schema_version
        for f in files:
            number = int(f.name.split("_")[0])
            if number <= current:
                continue
            script = f.read_text(encoding="utf-8")
            try:
                self.conn.executescript("BEGIN;\n" + script + f"\nPRAGMA user_version = {number};\nCOMMIT;")
            except sqlite3.Error:
                if self.conn.in_transaction:
                    self.conn.execute("ROLLBACK")
                raise
        self._seed()

    def _seed(self) -> None:
        roles = [
            ("admin", "Administrator - all functions incl. user management",
             '["*"]'),
            ("reviewer", "CA / reviewer - compute, override, approve, reopen",
             '["view","edit","compute","override","approve","reopen","export","view_sensitive","config"]'),
            ("preparer", "Preparer - enter, import, compute, submit",
             '["view","edit","compute","export","submit"]'),
            ("viewer", "Read-only access", '["view"]'),
        ]
        for role in roles:
            self.conn.execute("INSERT OR IGNORE INTO user_roles(role, description, permissions) VALUES (?,?,?)", role)

    # -- helpers --------------------------------------------------------------
    @contextmanager
    def transaction(self):
        in_tx = self.conn.in_transaction
        if not in_tx:
            self.conn.execute("BEGIN")
        try:
            yield self.conn
            if not in_tx:
                self.conn.execute("COMMIT")
        except Exception:
            if not in_tx:
                self.conn.execute("ROLLBACK")
            raise

    def execute(self, sql: str, params=()) -> sqlite3.Cursor:
        return self.conn.execute(sql, params)

    def query(self, sql: str, params=()) -> list[dict]:
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params=()) -> dict | None:
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def scalar(self, sql: str, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return row[0] if row else None

    def backup_to(self, target: Path) -> None:
        dest = sqlite3.connect(str(target))
        with dest:
            self.conn.backup(dest)
        dest.close()

    def close(self) -> None:
        try:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass
        self.conn.close()

    def replace_with(self, source: Path) -> None:
        """Replace this database with another SQLite file (used by restore)."""
        self.close()
        for suffix in ("-wal", "-shm"):
            p = Path(str(self.path) + suffix)
            if p.exists():
                p.unlink()
        shutil.copyfile(source, self.path)
        self.conn = self._connect()
        self.migrate()
