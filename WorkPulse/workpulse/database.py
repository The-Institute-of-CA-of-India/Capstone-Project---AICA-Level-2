"""SQLite database layer: schema, migrations, transactions, backup/restore."""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from .logger import get_logger

log = get_logger("db")

SCHEMA_VERSION = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS application_categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    kind        TEXT NOT NULL CHECK (kind IN ('productive','neutral','entertainment')),
    color       TEXT NOT NULL DEFAULT '#60A5FA',
    builtin     INTEGER NOT NULL DEFAULT 0,
    created_ts  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    exe           TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL,
    exe_path      TEXT,
    category      TEXT NOT NULL DEFAULT 'Neutral',
    excluded      INTEGER NOT NULL DEFAULT 0,
    first_seen    REAL NOT NULL,
    last_seen     REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS site_categories (
    domain      TEXT PRIMARY KEY,
    category    TEXT NOT NULL,
    updated_ts  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS activity_sessions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id     TEXT NOT NULL,
    app_id        INTEGER REFERENCES applications(id),
    app_name      TEXT NOT NULL,
    exe           TEXT NOT NULL,
    pid           INTEGER,
    window_title  TEXT,
    start_ts      REAL NOT NULL,
    end_ts        REAL NOT NULL,
    duration      REAL NOT NULL DEFAULT 0 CHECK (duration >= 0),
    category      TEXT NOT NULL,
    day           TEXT NOT NULL,
    is_open       INTEGER NOT NULL DEFAULT 1,
    end_reason    TEXT
);
CREATE INDEX IF NOT EXISTS ix_sessions_day   ON activity_sessions(day);
CREATE INDEX IF NOT EXISTS ix_sessions_start ON activity_sessions(start_ts);
CREATE INDEX IF NOT EXISTS ix_sessions_exe   ON activity_sessions(exe, day);

CREATE TABLE IF NOT EXISTS activity_segments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    INTEGER NOT NULL REFERENCES activity_sessions(id) ON DELETE CASCADE,
    exe           TEXT NOT NULL,
    app_name      TEXT NOT NULL,
    window_title  TEXT,
    site          TEXT,
    new_visit     INTEGER NOT NULL DEFAULT 0,
    start_ts      REAL NOT NULL,
    end_ts        REAL NOT NULL,
    duration      REAL NOT NULL DEFAULT 0 CHECK (duration >= 0),
    category      TEXT NOT NULL,
    day           TEXT NOT NULL,
    is_open       INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_segments_day   ON activity_segments(day);
CREATE INDEX IF NOT EXISTS ix_segments_start ON activity_segments(start_ts);
CREATE INDEX IF NOT EXISTS ix_segments_site  ON activity_segments(site, day);
CREATE INDEX IF NOT EXISTS ix_segments_sess  ON activity_segments(session_id);

CREATE TABLE IF NOT EXISTS idle_periods (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    kind      TEXT NOT NULL CHECK (kind IN ('idle','locked','paused')),
    start_ts  REAL NOT NULL,
    end_ts    REAL NOT NULL,
    duration  REAL NOT NULL DEFAULT 0 CHECK (duration >= 0),
    day       TEXT NOT NULL,
    is_open   INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_idle_day ON idle_periods(day);

CREATE TABLE IF NOT EXISTS reminder_logs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ts            REAL NOT NULL,
    day           TEXT NOT NULL,
    kind          TEXT NOT NULL DEFAULT 'app',
    app_name      TEXT,
    exe           TEXT,
    elapsed       REAL NOT NULL DEFAULT 0,
    modes         TEXT,
    message       TEXT,
    suppressed    INTEGER NOT NULL DEFAULT 0,
    acknowledged  INTEGER NOT NULL DEFAULT 0,
    ack_ts        REAL
);
CREATE INDEX IF NOT EXISTS ix_reminders_day ON reminder_logs(day);

CREATE TABLE IF NOT EXISTS daily_summaries (
    day             TEXT PRIMARY KEY,
    device_id       TEXT NOT NULL,
    active          REAL NOT NULL DEFAULT 0,
    idle            REAL NOT NULL DEFAULT 0,
    productive      REAL NOT NULL DEFAULT 0,
    neutral         REAL NOT NULL DEFAULT 0,
    entertainment   REAL NOT NULL DEFAULT 0,
    sessions        INTEGER NOT NULL DEFAULT 0,
    switches        INTEGER NOT NULL DEFAULT 0,
    top_app         TEXT,
    score           REAL NOT NULL DEFAULT 0,
    focus_minutes   REAL NOT NULL DEFAULT 0,
    apps_json       TEXT,
    updated_ts      REAL NOT NULL,
    synced_ts       REAL
);

CREATE TABLE IF NOT EXISTS user_settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS focus_sessions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    label          TEXT,
    start_ts       REAL NOT NULL,
    end_ts         REAL,
    planned        REAL NOT NULL,
    actual         REAL NOT NULL DEFAULT 0,
    status         TEXT NOT NULL DEFAULT 'running',
    interruptions  INTEGER NOT NULL DEFAULT 0,
    primary_app    TEXT,
    day            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_focus_day ON focus_sessions(day);

CREATE TABLE IF NOT EXISTS sync_logs (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        REAL NOT NULL,
    status    TEXT NOT NULL,
    message   TEXT,
    records   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      REAL NOT NULL,
    event   TEXT NOT NULL,
    detail  TEXT
);

CREATE TABLE IF NOT EXISTS mood_logs (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    ts    REAL NOT NULL,
    day   TEXT NOT NULL,
    mood  TEXT NOT NULL,
    note  TEXT
);

CREATE TABLE IF NOT EXISTS project_rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project     TEXT NOT NULL,
    client      TEXT NOT NULL DEFAULT '',
    field       TEXT NOT NULL DEFAULT 'any' CHECK (field IN ('any','title','app','site')),
    pattern     TEXT NOT NULL,
    color       TEXT NOT NULL DEFAULT '#A855F7',
    active      INTEGER NOT NULL DEFAULT 1,
    created_ts  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS achievements (
    code         TEXT PRIMARY KEY,
    unlocked_ts  REAL NOT NULL,
    detail       TEXT
);
"""

DEFAULT_CATEGORIES = [
    ("Productive", "productive", "#34D399"),
    ("Neutral", "neutral", "#60A5FA"),
    ("Entertainment", "entertainment", "#F472B6"),
    ("Communication", "neutral", "#FBBF24"),
    ("Learning", "productive", "#A78BFA"),
]


class Database:
    """Thread-safe wrapper around a single SQLite connection."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.conn: sqlite3.Connection | None = None
        # Readers get their own connection per thread, so a long write or report build on one
        # thread never makes the window thread wait (WAL lets readers run beside one writer).
        self._local = threading.local()
        self._readers: list[sqlite3.Connection] = []
        self._rlock = threading.Lock()   # guards only the reader list, never held during I/O
        self._epoch = 0
        self.open()

    # connection lifecycle
    def open(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(self.path), check_same_thread=False,
                                        timeout=30, isolation_level=None)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self._migrate()
            log.info("Database opened at %s", self.path)

    def _reader(self) -> sqlite3.Connection | None:
        """This thread's own read connection (None for in-memory databases)."""
        if str(self.path) in (":memory:", ""):
            return None
        cur = getattr(self._local, "conn", None)
        if cur is not None and getattr(self._local, "epoch", -1) == self._epoch:
            return cur
        conn = sqlite3.connect(str(self.path), check_same_thread=False, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        with self._rlock:
            self._readers.append(conn)
        self._local.conn, self._local.epoch = conn, self._epoch
        return conn

    def _close_readers(self) -> None:
        with self._rlock:
            self._epoch += 1
            for c in self._readers:
                try:
                    c.close()
                except sqlite3.Error:
                    pass
            self._readers.clear()

    def close(self) -> None:
        self._close_readers()
        with self._lock:
            if self.conn is not None:
                try:
                    self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                except sqlite3.Error:
                    pass
                self.conn.close()
                self.conn = None
                log.info("Database closed")

    def _migrate(self) -> None:
        assert self.conn is not None
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        self.conn.executescript(SCHEMA)
        now = time.time()
        for name, kind, color in DEFAULT_CATEGORIES:
            self.conn.execute(
                "INSERT OR IGNORE INTO application_categories(name, kind, color, builtin, created_ts) "
                "VALUES (?,?,?,1,?)", (name, kind, color, now))
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(idle_periods)")}
        if "reason" not in cols:  # v3: what the user was doing while away from the keyboard
            self.conn.execute("ALTER TABLE idle_periods ADD COLUMN reason TEXT")
        if version < SCHEMA_VERSION:
            self.conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            log.info("Schema migrated %s -> %s", version, SCHEMA_VERSION)

    # query helpers
    @contextmanager
    def transaction(self):
        with self._lock:
            assert self.conn is not None, "database is closed"
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except Exception:
                self.conn.execute("ROLLBACK")
                raise
            else:
                self.conn.execute("COMMIT")

    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            assert self.conn is not None, "database is closed"
            return self.conn.execute(sql, tuple(params))

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict]:
        assert self.conn is not None, "database is closed"
        rc = self._reader()
        if rc is not None:
            try:
                return [dict(r) for r in rc.execute(sql, tuple(params)).fetchall()]
            except sqlite3.OperationalError as exc:  # e.g. a write statement sent through query()
                if "readonly" not in str(exc).lower():
                    raise
        with self._lock:
            assert self.conn is not None, "database is closed"
            return [dict(r) for r in self.conn.execute(sql, tuple(params)).fetchall()]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: Iterable[Any] = (), default: Any = None) -> Any:
        assert self.conn is not None, "database is closed"
        rc = self._reader()
        if rc is not None:
            row = rc.execute(sql, tuple(params)).fetchone()
        else:
            with self._lock:
                row = self.conn.execute(sql, tuple(params)).fetchone()
        if row is None or row[0] is None:
            return default
        return row[0]

    # settings
    def get_setting(self, key: str, default: Any = None) -> Any:
        raw = self.scalar("SELECT value FROM user_settings WHERE key=?", (key,))
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except ValueError:
            return default

    def set_setting(self, key: str, value: Any) -> None:
        self.execute("INSERT INTO user_settings(key, value) VALUES(?,?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (key, json.dumps(value)))

    def all_settings(self) -> dict:
        out = {}
        for row in self.query("SELECT key, value FROM user_settings"):
            try:
                out[row["key"]] = json.loads(row["value"])
            except ValueError:
                pass
        return out

    def audit(self, event: str, detail: str = "") -> None:
        try:
            self.execute("INSERT INTO audit_logs(ts, event, detail) VALUES(?,?,?)",
                         (time.time(), event, detail))
        except sqlite3.Error as exc:  # never let auditing crash the app
            log.warning("audit failed: %s", exc)

    # backup / restore
    def backup(self, dest: Path) -> Path:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            assert self.conn is not None
            target = sqlite3.connect(str(dest))
            try:
                self.conn.backup(target)
            finally:
                target.close()
        log.info("Backup written to %s", dest)
        return dest

    def restore(self, src: Path) -> None:
        src = Path(src)
        # validate the file first
        test = sqlite3.connect(str(src))
        try:
            ok = test.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {r[0] for r in test.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            test.close()
        if ok != "ok" or "activity_sessions" not in tables:
            raise ValueError("The selected file is not a valid WorkPulse backup.")
        with self._lock:
            self.close()
            for suffix in ("-wal", "-shm"):
                p = Path(str(self.path) + suffix)
                if p.exists():
                    p.unlink()
            shutil.copy2(src, self.path)
            self.open()
        log.info("Database restored from %s", src)

    def move_to(self, new_path: Path) -> None:
        """Move the live database to a new location."""
        new_path = Path(new_path)
        with self._lock:
            self.backup(new_path)
            self.close()
            self.path = new_path
            self.open()
