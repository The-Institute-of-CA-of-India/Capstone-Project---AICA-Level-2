"""Database connection, schema creation, audit triggers and base seed data."""
import hashlib
import os
import sqlite3
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))

# Tables whose every change is written to the hash-chained audit_log.
AUDITED = [
    "company", "settings", "roles", "users", "accounts", "vat_codes", "vat_return_lines", "vat_periods", "suppliers",
    "customers", "payment_methods", "sales_channels", "pos_item_map", "attachments", "journal_entries",
    "journal_lines", "pos_import_batches", "pos_receipts", "pos_receipt_lines", "pos_receipt_payments",
    "pos_days", "daily_sales", "daily_sales_lines", "sales_invoices", "sales_invoice_lines", "credit_notes",
    "customer_receipts", "aggregator_statements", "purchase_invoices", "purchase_invoice_lines",
    "supplier_payments", "petty_cash_vouchers", "petty_cash_topups", "recurring_templates",
    "payroll_journals", "fixed_assets", "depreciation_runs", "bank_accounts", "bank_statement_lines",
    "cash_counts", "approvals", "exception_reviews", "close_checklist",
]
# Tables where rows may be removed (configuration only). Everything else: no hard deletes.
DELETABLE = {"pos_item_map", "exception_reviews"}


def _sha256(s):
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


class Ctx:
    def __init__(self):
        self.user = "system"


def connect(path):
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # sqlite3.Connection doesn't allow new attributes; keep the user context in a dict keyed by id
    _CTX[id(conn)] = Ctx()
    conn.create_function("app_user", 0, lambda: _CTX[id(conn)].user, deterministic=False)
    conn.create_function("sha256", 1, _sha256, deterministic=True)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


_CTX = {}


def set_user(conn, username):
    _CTX[id(conn)].user = username or "system"


def get_user(conn):
    return _CTX[id(conn)].user


@contextmanager
def tx(conn):
    """Explicit transaction. Nested use is a no-op (outer one commits)."""
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def _cols(conn, table):
    return [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]


def _json(prefix, cols):
    return "json_object(" + ", ".join(f"'{c}', {prefix}.{c}" for c in cols) + ")"


def create_triggers(conn):
    prev = "(SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1)"
    ts = "strftime('%Y-%m-%d %H:%M:%f','now')"
    for t in AUDITED:
        cols = _cols(conn, t)
        for action, before, after, rid in (
            ("INSERT", "NULL", _json("NEW", cols), "NEW.rowid"),
            ("UPDATE", _json("OLD", cols), _json("NEW", cols), "NEW.rowid"),
            ("DELETE", _json("OLD", cols), "NULL", "OLD.rowid"),
        ):
            payload = (f"coalesce({prev},'') || '|' || {ts} || '|' || app_user() || '|' || '{t}' || '|' || "
                       f"{rid} || '|' || '{action}' || '|' || coalesce({before},'') || '|' || coalesce({after},'')")
            conn.execute(f"DROP TRIGGER IF EXISTS audit_{t}_{action.lower()}")
            conn.execute(f"""
                CREATE TRIGGER audit_{t}_{action.lower()} AFTER {action} ON {t}
                BEGIN
                  INSERT INTO audit_log(ts, username, table_name, row_id, action, before_json, after_json, prev_hash, hash)
                  VALUES ({ts}, app_user(), '{t}', {rid}, '{action}', {before}, {after}, {prev}, sha256({payload}));
                END""")
        if t not in DELETABLE:
            conn.execute(f"DROP TRIGGER IF EXISTS nodelete_{t}")
            conn.execute(f"""CREATE TRIGGER nodelete_{t} BEFORE DELETE ON {t}
                BEGIN SELECT RAISE(ABORT, 'Deleting records is not allowed - void the document instead'); END""")
    conn.execute("DROP TRIGGER IF EXISTS audit_log_noupdate")
    conn.execute("""CREATE TRIGGER audit_log_noupdate BEFORE UPDATE ON audit_log
        BEGIN SELECT RAISE(ABORT, 'The audit log cannot be changed'); END""")
    conn.execute("DROP TRIGGER IF EXISTS audit_log_nodelete")
    conn.execute("""CREATE TRIGGER audit_log_nodelete BEFORE DELETE ON audit_log
        BEGIN SELECT RAISE(ABORT, 'The audit log cannot be changed'); END""")
    # Ledger: no posting into a filed (locked) VAT period; posted lines are never edited.
    conn.execute("DROP TRIGGER IF EXISTS je_period_lock")
    conn.execute("""CREATE TRIGGER je_period_lock BEFORE INSERT ON journal_entries
        WHEN EXISTS (SELECT 1 FROM vat_periods WHERE status='FILED' AND NEW.date BETWEEN start_date AND end_date)
        BEGIN SELECT RAISE(ABORT, 'This date is in a VAT period that has been filed and locked'); END""")
    conn.execute("DROP TRIGGER IF EXISTS jl_noupdate")
    conn.execute("""CREATE TRIGGER jl_noupdate BEFORE UPDATE ON journal_lines
        BEGIN SELECT RAISE(ABORT, 'Posted journal lines cannot be edited - reverse instead'); END""")
    conn.execute("DROP TRIGGER IF EXISTS jl_lock")
    conn.execute("""CREATE TRIGGER jl_lock BEFORE INSERT ON journal_lines
        WHEN EXISTS (SELECT 1 FROM journal_entries je JOIN vat_periods p
                     ON je.date BETWEEN p.start_date AND p.end_date
                     WHERE je.id = NEW.je_id AND p.status='FILED')
        BEGIN SELECT RAISE(ABORT, 'This date is in a VAT period that has been filed and locked'); END""")


def verify_audit_chain(conn):
    """Recompute every hash. Returns (ok, rows_checked, first_bad_id)."""
    prev = None
    n = 0
    for r in conn.execute("SELECT * FROM audit_log ORDER BY id"):
        n += 1
        if (r["prev_hash"] or None) != prev:
            return False, n, r["id"]
        payload = "|".join([prev or "", r["ts"], r["username"], r["table_name"], str(r["row_id"]), r["action"],
                            r["before_json"] or "", r["after_json"] or ""])
        if _sha256(payload) != r["hash"]:
            return False, n, r["id"]
        prev = r["hash"]
    return True, n, None


def init_db(conn, seed=True):
    with open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    create_triggers(conn)
    if seed and not conn.execute("SELECT 1 FROM company").fetchone():
        from . import seed as seedmod
        with tx(conn):
            seedmod.seed_base(conn)
    elif conn.execute("SELECT 1 FROM company").fetchone():
        upgrade(conn)


def upgrade(conn):
    """Bring a database created by an earlier build up to date (new settings, roles, user columns)."""
    from . import seed as seedmod
    from .permissions import seed_roles
    with tx(conn):
        have = {r["key"] for r in conn.execute("SELECT key FROM settings")}
        for key, value, desc in seedmod.SETTINGS:
            if key not in have:
                conn.execute("INSERT INTO settings(key, value, description) VALUES (?,?,?)", (key, value, desc))
        seed_roles(conn)
        cols = _cols(conn, "users")
        for col, ddl in (("email", "TEXT"), ("last_login", "TEXT"), ("failed_logins", "INTEGER DEFAULT 0"),
                         ("locked_until", "TEXT")):
            if col not in cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
        conn.execute("UPDATE users SET role='CASHIER' WHERE role='ENTRY'")
        conn.execute("UPDATE users SET role='MANAGER' WHERE role='APPROVER'")
        for code, name, typ, cap, sys_ in seedmod.CORE_ACCOUNTS:
            conn.execute("INSERT OR IGNORE INTO accounts(code, name, type, is_capital, is_system) VALUES (?,?,?,?,?)",
                         (code, name, typ, cap, sys_))
    if _cols(conn, "users") != cols:
        create_triggers(conn)        # audit triggers list the columns, so rebuild them after ALTER TABLE
