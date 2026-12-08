"""SQLite storage for extracted invoices and their check flags."""
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "invoices.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    filename      TEXT NOT NULL,
    media_type    TEXT,
    uploaded_at   TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('extracted', 'error')),
    error         TEXT,
    vendor_name   TEXT,
    vendor_gstin  TEXT,
    buyer_gstin   TEXT,
    invoice_no    TEXT,
    invoice_date  TEXT,
    taxable_value REAL,
    cgst          REAL,
    sgst          REAL,
    igst          REAL,
    total         REAL,
    description   TEXT,
    flag_count    INTEGER NOT NULL DEFAULT 0,
    audit_remark  TEXT,
    remark_error  TEXT
);
CREATE TABLE IF NOT EXISTS flags (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id  INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    code        TEXT NOT NULL,
    message     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_flags_invoice ON flags(invoice_id);
"""

FIELD_COLUMNS = [
    "vendor_name", "vendor_gstin", "buyer_gstin", "invoice_no", "invoice_date",
    "taxable_value", "cgst", "sgst", "igst", "total", "description",
]


@contextmanager
def connect(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Open a connection; commit on success, roll back on error, and always close.

    (sqlite3's own `with conn:` only commits - it leaves the file open.)
    """
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


# Columns added after the first release; init_db adds them to older databases.
ADDED_COLUMNS = {
    "flag_count": "INTEGER NOT NULL DEFAULT 0",
    "audit_remark": "TEXT",
    "remark_error": "TEXT",
}


def init_db(db_path: Path | str | None = None) -> None:
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(invoices)")}
        for name, decl in ADDED_COLUMNS.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE invoices ADD COLUMN {name} {decl}")


def save_result(filename: str, media_type: str | None, fields: dict | None = None,
                error: str | None = None, db_path: Path | str | None = None) -> int:
    """Insert one row: extracted fields, or an error message. Returns the row id."""
    fields = fields or {}
    columns = ["filename", "media_type", "uploaded_at", "status", "error"] + FIELD_COLUMNS
    values = [filename, media_type, datetime.now(timezone.utc).isoformat(),
              "error" if error else "extracted", error]
    values += [fields.get(c) for c in FIELD_COLUMNS]
    sql = (f"INSERT INTO invoices ({', '.join(columns)}) "
           f"VALUES ({', '.join('?' * len(columns))})")
    with connect(db_path) as conn:
        return conn.execute(sql, values).lastrowid


def earlier_invoices(exclude_id: int, db_path: Path | str | None = None) -> list[dict]:
    """Successfully extracted invoices other than `exclude_id`, for the duplicate check."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, vendor_gstin, invoice_no FROM invoices "
            "WHERE status = 'extracted' AND id < ? ORDER BY id", (exclude_id,)).fetchall()
    return [dict(r) for r in rows]


def save_flags(invoice_id: int, flags: list[dict],
               db_path: Path | str | None = None) -> None:
    with connect(db_path) as conn:
        conn.executemany(
            "INSERT INTO flags (invoice_id, code, message) VALUES (?, ?, ?)",
            [(invoice_id, f["code"], f["message"]) for f in flags])
        conn.execute("UPDATE invoices SET flag_count = ? WHERE id = ?",
                     (len(flags), invoice_id))


def list_invoices(db_path: Path | str | None = None) -> list[dict]:
    """All invoices in upload order, each with a `flags` list of {code, message}."""
    with connect(db_path) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM invoices ORDER BY id")]
        flags: dict[int, list[dict]] = {}
        for f in conn.execute("SELECT invoice_id, code, message FROM flags ORDER BY id"):
            flags.setdefault(f["invoice_id"], []).append(
                {"code": f["code"], "message": f["message"]})
    for row in rows:
        row["flags"] = flags.get(row["id"], [])
    return rows


def reset(db_path: Path | str | None = None) -> None:
    """Delete every invoice and flag and restart the id counter."""
    with connect(db_path) as conn:
        conn.execute("DELETE FROM flags")
        conn.execute("DELETE FROM invoices")
        conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('invoices', 'flags')")


def save_remark(invoice_id: int, remark: str | None = None, error: str | None = None,
                db_path: Path | str | None = None) -> None:
    with connect(db_path) as conn:
        conn.execute("UPDATE invoices SET audit_remark = ?, remark_error = ? WHERE id = ?",
                     (remark, error, invoice_id))
