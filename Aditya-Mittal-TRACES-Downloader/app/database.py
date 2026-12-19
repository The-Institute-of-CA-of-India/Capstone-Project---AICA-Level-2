"""SQLite persistence: clients, KYC data, selections, tasks, history, runs."""
from __future__ import annotations

import datetime as _dt
import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from . import paths

# Task status values -----------------------------------------------------------
QUEUED = "QUEUED"                # selected, nothing done yet on portal
REQUESTED = "REQUESTED"          # request submitted on TRACES, waiting for file
AVAILABLE = "AVAILABLE"          # TRACES says file is available
DOWNLOADED = "DOWNLOADED"        # ZIP saved locally, awaiting PDF conversion
COMPLETED = "COMPLETED"          # PDFs generated and filed
FAILED = "FAILED"
MANUAL = "MANUAL"                # needs user attention (KYC / conversion / portal msg)
NO_DATA = "NO_DATA"              # portal reports no statement/certificate for period
SKIPPED = "SKIPPED"
NOT_APPLICABLE = "N/A"

PENDING_STATES = (QUEUED, REQUESTED, AVAILABLE, DOWNLOADED)
ALL_STATES = (QUEUED, REQUESTED, AVAILABLE, DOWNLOADED, COMPLETED, FAILED, MANUAL,
              NO_DATA, SKIPPED, NOT_APPLICABLE)

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    tan TEXT NOT NULL,
    user_id TEXT NOT NULL,
    enc_password TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    form130 INTEGER NOT NULL DEFAULT 1,
    form131 INTEGER NOT NULL DEFAULT 1,
    form133 INTEGER NOT NULL DEFAULT 0,
    form131_statements TEXT DEFAULT '',
    default_fy TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    deleted INTEGER NOT NULL DEFAULT 0,
    last_login_ok TEXT,
    last_login_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_clients_tan ON clients(tan);

CREATE TABLE IF NOT EXISTS kyc (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    fy TEXT NOT NULL, quarter TEXT NOT NULL, statement TEXT NOT NULL,
    token_no TEXT, data TEXT,
    UNIQUE(client_id, fy, quarter, statement)
);

CREATE TABLE IF NOT EXISTS selections (
    scope TEXT PRIMARY KEY,           -- 'common' or 'client:<id>'
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    fy TEXT NOT NULL, quarter TEXT NOT NULL, form TEXT NOT NULL, statement TEXT NOT NULL,
    status TEXT NOT NULL,
    request_no TEXT, requested_at TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT, zip_path TEXT, output_dir TEXT,
    pdf_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    UNIQUE(client_id, fy, quarter, form, statement)
);
CREATE INDEX IF NOT EXISTS ix_tasks_status ON tasks(status);

CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    client_id INTEGER, task_id INTEGER,
    event TEXT NOT NULL, detail TEXT
);
CREATE INDEX IF NOT EXISTS ix_history_task ON history(task_id);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL, ended_at TEXT,
    mode TEXT, summary TEXT
);
"""


def now() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    def __init__(self, path: Path | str | None = None):
        self.path = str(path or paths.DB_PATH)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(SCHEMA)
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(clients)")}
        if "form133" not in cols:   # databases created before Form 133 support
            self._conn.execute("ALTER TABLE clients ADD COLUMN form133 INTEGER NOT NULL DEFAULT 0")

    # -- low level ------------------------------------------------------------
    @contextmanager
    def tx(self):
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def q(self, sql: str, args: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, tuple(args)).fetchall()

    def one(self, sql: str, args: Iterable[Any] = ()) -> sqlite3.Row | None:
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args: Iterable[Any] = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, tuple(args))
            return cur.lastrowid or cur.rowcount

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- clients ----------------------------------------------------------------
    def clients(self, include_inactive: bool = True, include_deleted: bool = False,
                search: str = "") -> list[sqlite3.Row]:
        sql = "SELECT * FROM clients WHERE 1=1"
        args: list[Any] = []
        if not include_deleted:
            sql += " AND deleted=0"
        if not include_inactive:
            sql += " AND active=1"
        if search:
            sql += " AND (name LIKE ? OR tan LIKE ? OR client_code LIKE ?)"
            s = f"%{search}%"
            args += [s, s, s]
        sql += " ORDER BY name COLLATE NOCASE"
        return self.q(sql, args)

    def client(self, client_id: int) -> sqlite3.Row | None:
        return self.one("SELECT * FROM clients WHERE id=?", (client_id,))

    def client_by_code(self, code: str) -> sqlite3.Row | None:
        return self.one("SELECT * FROM clients WHERE client_code=?", (code,))

    def upsert_client(self, rec: dict[str, Any]) -> tuple[int, bool]:
        """Insert or update by client_code. Returns (id, created)."""
        existing = self.client_by_code(rec["client_code"])
        fields = ["name", "tan", "user_id", "active", "form130", "form131", "form133",
                  "form131_statements", "default_fy", "notes"]
        if "enc_password" in rec and rec["enc_password"]:
            fields.append("enc_password")
        if existing:
            sets = ", ".join(f"{f}=?" for f in fields) + ", deleted=0, updated_at=?"
            self.x(f"UPDATE clients SET {sets} WHERE id=?",
                   [rec.get(f) for f in fields] + [now(), existing["id"]])
            return existing["id"], False
        cols = ["client_code"] + fields + ["created_at", "updated_at"]
        vals = [rec["client_code"]] + [rec.get(f) for f in fields] + [now(), now()]
        cid = self.x(f"INSERT INTO clients ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
        return cid, True

    def set_client_flag(self, client_id: int, **flags: Any) -> None:
        if not flags:
            return
        sets = ", ".join(f"{k}=?" for k in flags)
        self.x(f"UPDATE clients SET {sets}, updated_at=? WHERE id=?", list(flags.values()) + [now(), client_id])

    # -- KYC -----------------------------------------------------------------------
    def upsert_kyc(self, client_id: int, fy: str, quarter: str, statement: str,
                   token_no: str, data: dict[str, Any]) -> None:
        self.x("""INSERT INTO kyc(client_id, fy, quarter, statement, token_no, data)
                  VALUES (?,?,?,?,?,?)
                  ON CONFLICT(client_id, fy, quarter, statement)
                  DO UPDATE SET token_no=excluded.token_no, data=excluded.data""",
               (client_id, fy, quarter, statement, token_no, json.dumps(data)))

    def kyc(self, client_id: int, fy: str, quarter: str, statement: str) -> dict[str, Any] | None:
        row = self.one("SELECT * FROM kyc WHERE client_id=? AND fy=? AND quarter=? AND statement=?",
                       (client_id, fy, quarter, statement))
        if not row:
            return None
        d = json.loads(row["data"] or "{}")
        d["token_no"] = row["token_no"]
        return d

    # -- selections -----------------------------------------------------------------
    def save_selection(self, scope: str, data: dict[str, Any]) -> None:
        self.x("""INSERT INTO selections(scope, data, updated_at) VALUES (?,?,?)
                  ON CONFLICT(scope) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at""",
               (scope, json.dumps(data), now()))

    def load_selection(self, scope: str) -> dict[str, Any] | None:
        row = self.one("SELECT data FROM selections WHERE scope=?", (scope,))
        return json.loads(row["data"]) if row else None

    def delete_selection(self, scope: str) -> None:
        self.x("DELETE FROM selections WHERE scope=?", (scope,))

    def all_selections(self) -> dict[str, dict[str, Any]]:
        return {r["scope"]: json.loads(r["data"]) for r in self.q("SELECT * FROM selections")}

    # -- tasks -----------------------------------------------------------------------
    def ensure_task(self, client_id: int, fy: str, quarter: str, form: str, statement: str,
                    status: str = QUEUED) -> sqlite3.Row:
        self.x("""INSERT OR IGNORE INTO tasks(client_id, fy, quarter, form, statement, status,
                  created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)""",
               (client_id, fy, quarter, form, statement, status, now(), now()))
        return self.one("""SELECT * FROM tasks WHERE client_id=? AND fy=? AND quarter=? AND form=?
                           AND statement=?""", (client_id, fy, quarter, form, statement))  # type: ignore

    def task(self, task_id: int) -> sqlite3.Row | None:
        return self.one("SELECT * FROM tasks WHERE id=?", (task_id,))

    def update_task(self, task_id: int, event: str | None = None, detail: str = "", **fields: Any) -> None:
        if fields:
            sets = ", ".join(f"{k}=?" for k in fields)
            self.x(f"UPDATE tasks SET {sets}, updated_at=? WHERE id=?", list(fields.values()) + [now(), task_id])
        if event:
            t = self.task(task_id)
            self.add_history(event, detail, client_id=t["client_id"] if t else None, task_id=task_id)

    def tasks_view(self, statuses: Iterable[str] | None = None, client_id: int | None = None,
                   search: str = "") -> list[sqlite3.Row]:
        sql = """SELECT t.*, c.name AS client_name, c.tan, c.client_code FROM tasks t
                 JOIN clients c ON c.id=t.client_id WHERE 1=1"""
        args: list[Any] = []
        if statuses:
            st = list(statuses)
            sql += f" AND t.status IN ({','.join('?' * len(st))})"
            args += st
        if client_id:
            sql += " AND t.client_id=?"
            args.append(client_id)
        if search:
            sql += " AND (c.name LIKE ? OR c.tan LIKE ? OR t.request_no LIKE ?)"
            args += [f"%{search}%"] * 3
        sql += " ORDER BY c.name COLLATE NOCASE, t.fy, t.quarter, t.form, t.statement"
        return self.q(sql, args)

    # -- history / runs ---------------------------------------------------------------
    def add_history(self, event: str, detail: str = "", client_id: int | None = None,
                    task_id: int | None = None) -> None:
        self.x("INSERT INTO history(ts, client_id, task_id, event, detail) VALUES (?,?,?,?,?)",
               (now(), client_id, task_id, event, detail))

    def history_view(self, limit: int = 2000, search: str = "") -> list[sqlite3.Row]:
        sql = """SELECT h.*, c.name AS client_name, c.tan, t.fy, t.quarter, t.form, t.statement, t.request_no
                 FROM history h LEFT JOIN clients c ON c.id=h.client_id
                 LEFT JOIN tasks t ON t.id=h.task_id WHERE 1=1"""
        args: list[Any] = []
        if search:
            sql += " AND (c.name LIKE ? OR c.tan LIKE ? OR h.event LIKE ? OR h.detail LIKE ?)"
            args += [f"%{search}%"] * 4
        sql += " ORDER BY h.id DESC LIMIT ?"
        args.append(limit)
        return self.q(sql, args)

    def start_run(self, mode: str) -> int:
        return self.x("INSERT INTO runs(started_at, mode) VALUES (?,?)", (now(), mode))

    def end_run(self, run_id: int, summary: dict[str, Any]) -> None:
        self.x("UPDATE runs SET ended_at=?, summary=? WHERE id=?", (now(), json.dumps(summary), run_id))

    # -- housekeeping -----------------------------------------------------------------------
    def clear_history(self) -> int:
        """Remove all download records (periods, events, sessions). Clients and settings are kept;
        files already saved in the client folders are not touched."""
        n = self.one("SELECT COUNT(*) FROM tasks")[0]
        with self.tx() as c:
            c.execute("DELETE FROM history")
            c.execute("DELETE FROM tasks")
            c.execute("DELETE FROM runs")
        return int(n)

    def clear_pending(self) -> int:
        st = list(PENDING_STATES) + [MANUAL, FAILED]
        n = self.one(f"SELECT COUNT(*) FROM tasks WHERE status IN ({','.join('?' * len(st))})", st)[0]
        with self.tx() as c:
            c.execute(f"DELETE FROM history WHERE task_id IN (SELECT id FROM tasks WHERE status IN "
                      f"({','.join('?' * len(st))}))", st)
            c.execute(f"DELETE FROM tasks WHERE status IN ({','.join('?' * len(st))})", st)
        return int(n)

    # -- dashboard -----------------------------------------------------------------------
    def stats(self) -> dict[str, int]:
        def count(sql: str, args: Iterable[Any] = ()) -> int:
            r = self.one(sql, args)
            return int(r[0]) if r and r[0] is not None else 0

        pending = ",".join(f"'{s}'" for s in PENDING_STATES)
        return {
            "total_clients": count("SELECT COUNT(*) FROM clients WHERE deleted=0"),
            "active_clients": count("SELECT COUNT(*) FROM clients WHERE deleted=0 AND active=1"),
            "completed_clients": count(
                f"""SELECT COUNT(DISTINCT client_id) FROM tasks t WHERE NOT EXISTS (
                     SELECT 1 FROM tasks t2 WHERE t2.client_id=t.client_id
                     AND t2.status IN ({pending},'FAILED','MANUAL'))"""),
            "certificates": count("SELECT COALESCE(SUM(pdf_count),0) FROM tasks WHERE status='COMPLETED'"),
            "completed_tasks": count("SELECT COUNT(*) FROM tasks WHERE status='COMPLETED'"),
            "pending": count(f"SELECT COUNT(*) FROM tasks WHERE status IN ({pending})"),
            "failed": count("SELECT COUNT(*) FROM tasks WHERE status='FAILED'"),
            "manual": count("SELECT COUNT(*) FROM tasks WHERE status='MANUAL'"),
        }
