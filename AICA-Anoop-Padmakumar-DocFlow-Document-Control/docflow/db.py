"""SQLite schema, request context, time helpers and the append-only audit log."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from datetime import timedelta, timezone as _tz
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import Config


class DMSError(Exception):
    """A business-rule violation. The message is shown to the user as is."""


class PermissionDenied(DMSError):
    pass


# ---------------------------------------------------------------- time helpers
def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------- schema
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  full_name TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  must_change INTEGER NOT NULL DEFAULT 1,
  division TEXT NOT NULL,
  manager_id INTEGER REFERENCES users(id),
  active INTEGER NOT NULL DEFAULT 1,
  stamp_code TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_roles(
  user_id INTEGER NOT NULL REFERENCES users(id),
  role TEXT NOT NULL,
  temp_until TEXT,
  PRIMARY KEY(user_id, role)
);
CREATE TABLE IF NOT EXISTS divisions(name TEXT PRIMARY KEY, business INTEGER NOT NULL DEFAULT 1, parent TEXT);
CREATE TABLE IF NOT EXISTS scan_log(
  id INTEGER PRIMARY KEY,
  file_name TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  status TEXT NOT NULL,            -- registered | refused
  document_id INTEGER,
  serial TEXT,
  handled_by INTEGER,
  handled_at TEXT NOT NULL,
  moved INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_scan_sha ON scan_log(sha256);
CREATE TABLE IF NOT EXISTS app_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sequences(name TEXT PRIMARY KEY, value INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS workflows(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  doc_types TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS workflow_versions(
  id INTEGER PRIMARY KEY,
  workflow_id INTEGER NOT NULL REFERENCES workflows(id),
  version_no INTEGER NOT NULL,
  steps_json TEXT NOT NULL,
  created_by INTEGER,
  created_at TEXT NOT NULL,
  note TEXT,
  UNIQUE(workflow_id, version_no)
);

CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY,
  serial TEXT NOT NULL UNIQUE,
  doc_type TEXT NOT NULL,
  package_id INTEGER REFERENCES documents(id),
  parent_id INTEGER REFERENCES documents(id),
  related_id INTEGER REFERENCES documents(id),
  supplier TEXT NOT NULL,
  supplier_key TEXT NOT NULL,
  po_number TEXT, invoice_number TEXT, doc_date TEXT, division TEXT, amount TEXT,
  grn_number TEXT, grn_date TEXT, grn_amount TEXT, voucher_number TEXT, paid_date TEXT, booking_ref TEXT, notes TEXT,
  registered_by INTEGER NOT NULL REFERENCES users(id),
  registered_at TEXT NOT NULL,
  workflow_version_id INTEGER REFERENCES workflow_versions(id),
  step_index INTEGER,
  step_visit_id INTEGER,
  state TEXT NOT NULL,
  payment_status TEXT,
  completed_at TEXT,
  close_reason TEXT,
  retention_year INTEGER NOT NULL,
  deletion_status TEXT NOT NULL DEFAULT 'retained'
);
CREATE INDEX IF NOT EXISTS ix_doc_supplier ON documents(supplier_key);
CREATE INDEX IF NOT EXISTS ix_doc_po ON documents(po_number);
CREATE INDEX IF NOT EXISTS ix_doc_inv ON documents(invoice_number);
CREATE INDEX IF NOT EXISTS ix_doc_pkg ON documents(package_id);

CREATE TABLE IF NOT EXISTS attachments(
  id INTEGER PRIMARY KEY,
  document_id INTEGER NOT NULL REFERENCES documents(id),
  kind TEXT NOT NULL,
  filename TEXT NOT NULL,
  rel_path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  pages INTEGER,
  added_by INTEGER NOT NULL,
  added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS step_visits(
  id INTEGER PRIMARY KEY,
  document_id INTEGER NOT NULL REFERENCES documents(id),
  step_index INTEGER NOT NULL,
  step_key TEXT NOT NULL,
  step_name TEXT NOT NULL,
  role TEXT,
  division TEXT,
  entered_at TEXT NOT NULL,
  claimed_by INTEGER,
  completed_at TEXT,
  completed_by INTEGER,
  acting_for INTEGER,
  outcome TEXT,
  overdue_notified_at TEXT,
  return_note TEXT,
  assigned_to INTEGER
);
CREATE INDEX IF NOT EXISTS ix_visit_doc ON step_visits(document_id);
CREATE TABLE IF NOT EXISTS ticks(
  id INTEGER PRIMARY KEY,
  document_id INTEGER NOT NULL REFERENCES documents(id),
  step_visit_id INTEGER NOT NULL REFERENCES step_visits(id),
  label TEXT NOT NULL,
  user_id INTEGER NOT NULL,
  acting_for INTEGER,
  stamp_code TEXT NOT NULL,
  ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rejections(
  id INTEGER PRIMARY KEY,
  document_id INTEGER NOT NULL REFERENCES documents(id),
  step_visit_id INTEGER NOT NULL,
  category TEXT NOT NULL,
  reason TEXT NOT NULL,
  rejected_by INTEGER NOT NULL,
  acting_for INTEGER,
  ts TEXT NOT NULL,
  supplier_note TEXT,
  resolved_at TEXT,
  resolution TEXT
);
CREATE TABLE IF NOT EXISTS delegations(
  id INTEGER PRIMARY KEY,
  delegator_id INTEGER NOT NULL REFERENCES users(id),
  delegate_id INTEGER NOT NULL REFERENCES users(id),
  start_date TEXT NOT NULL,
  end_date TEXT NOT NULL,
  created_at TEXT NOT NULL,
  revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS holds(
  id INTEGER PRIMARY KEY,
  scope TEXT NOT NULL,
  document_id INTEGER,
  supplier_key TEXT,
  supplier_label TEXT,
  reason TEXT NOT NULL,
  placed_by INTEGER NOT NULL,
  placed_at TEXT NOT NULL,
  released_by INTEGER,
  released_at TEXT,
  release_reason TEXT
);
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  ts TEXT NOT NULL,
  kind TEXT NOT NULL,
  message TEXT NOT NULL,
  document_id INTEGER,
  is_read INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS desk_refusals(
  id INTEGER PRIMARY KEY,
  ts TEXT NOT NULL,
  user_id INTEGER NOT NULL,
  doc_type TEXT NOT NULL,
  supplier TEXT,
  reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  user_id INTEGER,
  username TEXT,
  acting_for TEXT,
  action TEXT NOT NULL,
  document_id INTEGER,
  serial TEXT,
  detail TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL
);

-- Evidence tables are append-only at database level.
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'the audit log is append-only: entries cannot be edited'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'the audit log is append-only: entries cannot be deleted'); END;
CREATE TRIGGER IF NOT EXISTS ticks_no_update BEFORE UPDATE ON ticks
BEGIN SELECT RAISE(ABORT, 'ticks cannot be edited'); END;
CREATE TRIGGER IF NOT EXISTS ticks_no_delete BEFORE DELETE ON ticks
BEGIN SELECT RAISE(ABORT, 'ticks cannot be deleted'); END;
CREATE TRIGGER IF NOT EXISTS master_no_update BEFORE UPDATE ON attachments WHEN OLD.kind = 'master'
BEGIN SELECT RAISE(ABORT, 'the master copy is never altered'); END;
CREATE TRIGGER IF NOT EXISTS master_no_delete BEFORE DELETE ON attachments WHEN OLD.kind = 'master'
BEGIN SELECT RAISE(ABORT, 'the master copy is never deleted'); END;
"""

DEFAULT_SETTINGS = {
    "serial_format": "DOC-{year}-{seq:06d}",
    "ageing_days": "3",
}
DEFAULT_DIVISIONS = [
    ("civil", 1), ("electrical", 1), ("mechanical", 1), ("SIP", 1), ("admin", 1), ("SCM", 1), ("HR", 1),
    ("finance", 0), ("stores", 0), ("procurement", 0), ("management", 0), ("IT", 0),
]
DEFAULT_PARENTS = {"procurement": "SCM", "stores": "SCM"}


def connect(cfg: Config) -> sqlite3.Connection:
    # isolation_level=None: we control transactions explicitly (BEGIN IMMEDIATE) so that the
    # audit hash chain cannot fork under concurrent writers.
    conn = sqlite3.connect(str(cfg.db_path), timeout=30, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(cfg: Config) -> None:
    conn = connect(cfg)
    conn.executescript(SCHEMA)
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO app_settings(key,value) VALUES(?,?)", (k, v))
    fresh = conn.execute("SELECT COUNT(*) FROM divisions").fetchone()[0] == 0
    cols = {r[1] for r in conn.execute("PRAGMA table_info(divisions)")}
    if "parent" not in cols:                      # database made by an earlier build
        conn.execute("ALTER TABLE divisions ADD COLUMN parent TEXT")
    if fresh:
        for name, biz in DEFAULT_DIVISIONS:
            conn.execute("INSERT OR IGNORE INTO divisions(name,business,parent) VALUES(?,?,?)",
                         (name, biz, DEFAULT_PARENTS.get(name)))
    conn.close()
    from .patches import apply_patches            # upgrades of an existing database
    apply_patches(cfg)


class Ctx:
    """Everything a service function needs: config, connection, clock, transaction helper."""

    def __init__(self, cfg: Config, conn: sqlite3.Connection | None = None, now_fn=None):
        self.cfg = cfg
        self.conn = conn or connect(cfg)
        self.now_fn = now_fn
        self._depth = 0

    def now(self) -> datetime:
        return self.now_fn() if self.now_fn else utcnow()

    def now_iso(self) -> str:
        return iso(self.now())

    def tz(self):
        try:
            return ZoneInfo(self.cfg.timezone)
        except ZoneInfoNotFoundError:
            # Windows has no timezone database unless 'tzdata' is installed.
            # Oman has no daylight saving, so a fixed UTC+4 offset is exact.
            if self.cfg.timezone == "Asia/Muscat":
                return _tz(timedelta(hours=4), "Asia/Muscat")
            raise

    def local_date(self, s: str | datetime) -> date:
        dt = parse(s) if isinstance(s, str) else s
        return dt.astimezone(self.tz()).date()

    def today(self) -> date:
        return self.local_date(self.now())

    def fmt(self, s: str | None, with_time: bool = True) -> str:
        """Format a stored UTC timestamp in the local time zone for display."""
        if not s:
            return ""
        dt = parse(s).astimezone(self.tz())
        return dt.strftime("%d %b %Y %H:%M" if with_time else "%d %b %Y")

    def setting(self, key: str) -> str:
        r = self.conn.execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else DEFAULT_SETTINGS[key]

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute("INSERT INTO app_settings(key,value) VALUES(?,?) "
                          "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    @contextmanager
    def tx(self):
        if self._depth == 0:
            self.conn.execute("BEGIN IMMEDIATE")
        self._depth += 1
        try:
            yield self.conn
        except BaseException:
            self._depth -= 1
            if self._depth == 0:
                self.conn.execute("ROLLBACK")
            raise
        else:
            self._depth -= 1
            if self._depth == 0:
                self.conn.execute("COMMIT")

    def q(self, sql: str, params=()):
        return self.conn.execute(sql, params).fetchall()

    def q1(self, sql: str, params=()):
        return self.conn.execute(sql, params).fetchone()

    def x(self, sql: str, params=()):
        return self.conn.execute(sql, params)


# ------------------------------------------------------------------- audit log
GENESIS = "GENESIS"


def _digest(prev: str, row: dict) -> str:
    payload = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev + payload).encode("utf-8")).hexdigest()


def audit(ctx: Ctx, actor, action: str, doc=None, acting_for: str | None = None, **detail) -> int:
    """Append one entry. `actor` is a User, or None for system actions.
    Every entry carries the hash of the previous one, so any later tampering is detectable."""
    with ctx.tx():
        last = ctx.q1("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1")
        prev = last["hash"] if last else GENESIS
        row = {
            "ts": ctx.now_iso(),
            "user_id": actor.id if actor else None,
            "username": actor.username if actor else "system",
            "acting_for": acting_for,
            "action": action,
            "document_id": doc["id"] if doc is not None else None,
            "serial": doc["serial"] if doc is not None else None,
            "detail": json.dumps(detail, sort_keys=True, ensure_ascii=False, default=str),
        }
        h = _digest(prev, row)
        cur = ctx.x(
            "INSERT INTO audit_log(ts,user_id,username,acting_for,action,document_id,serial,detail,prev_hash,hash)"
            " VALUES(:ts,:user_id,:username,:acting_for,:action,:document_id,:serial,:detail,:prev,:hash)",
            {**row, "prev": prev, "hash": h},
        )
        return cur.lastrowid


def verify_audit_chain(ctx: Ctx) -> tuple[bool, int | None, int]:
    """Re-compute the whole chain. Returns (ok, first_bad_id, entries_checked)."""
    prev = GENESIS
    n = 0
    for r in ctx.conn.execute("SELECT * FROM audit_log ORDER BY id"):
        row = {k: r[k] for k in ("ts", "user_id", "username", "acting_for", "action",
                                 "document_id", "serial", "detail")}
        if r["prev_hash"] != prev or _digest(prev, row) != r["hash"]:
            return False, r["id"], n
        prev = r["hash"]
        n += 1
    return True, None, n
