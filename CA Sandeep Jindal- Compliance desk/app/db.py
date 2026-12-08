"""Database helpers: open/close the SQLite connection and create tables on first run.

Every web request gets its own connection (stored in Flask's `g`) which is closed
automatically when the request ends. All SQL elsewhere in the app must use
'?' placeholders, never string formatting, to prevent SQL injection.
"""
import sqlite3
from pathlib import Path

from flask import current_app, g

# Bump this number whenever schema.sql changes, and add a matching step in MIGRATIONS.
SCHEMA_VERSION = 5

# The dashboard boxes that exist out of the box (colours from CLAUDE.md section 4).
# The setup wizard (Phase 2) lets the admin switch each one on or off.
DEFAULT_MODULES = [
    # (code, name, box colour, text colour)
    ("gst_returns", "GST returns", "#0F766E", "#FFFFFF"),
    ("tds_returns", "TDS returns", "#1D4ED8", "#FFFFFF"),
    ("itr", "Income tax returns", "#7E22CE", "#FFFFFF"),
    ("advance_tax", "Advance tax", "#047857", "#FFFFFF"),
    ("tax_audits", "Tax audits", "#C2410C", "#FFFFFF"),
    ("stat_audits", "Statutory audits", "#BE185D", "#FFFFFF"),
    ("gst_notices", "GST notices", "#B91C1C", "#FFFFFF"),
    ("it_notices", "Income tax notices", "#FBBF24", "#1E1B3A"),
]



def _seed_default_rules(conn):
    """Version 2: add the standard compliance list (CLAUDE.md section 7), once.

    Every seeded rule starts with needs_verification = 1 until an admin checks it
    against the current CBIC/CBDT notifications.
    """
    from .duedates import DEFAULT_RULES  # imported here to avoid a circular import
    for rule in DEFAULT_RULES:
        module = conn.execute("SELECT id FROM modules WHERE code = ?", (rule["module"],)).fetchone()
        exists = conn.execute("SELECT 1 FROM compliance_rules WHERE name = ?", (rule["name"],)).fetchone()
        if module and not exists:
            conn.execute(
                "INSERT INTO compliance_rules (module_id, name, frequency, due_rule, applies_to, needs_verification) "
                "VALUES (?, ?, ?, ?, ?, 1)",
                (module["id"], rule["name"], rule["frequency"], rule["due_rule"], ",".join(rule["applies_to"])),
            )


def _advance_tax_instalments(conn):
    """Version 3: advance-tax dates fall INSIDE the year (15 Jun, 15 Sep, 15 Dec, 15 Mar),
    not after each quarter, so the rule gets its own 'instalments' code."""
    conn.execute(
        "UPDATE compliance_rules SET due_rule = 'instalments:06-15,09-15,12-15,03-15' "
        "WHERE name = 'Advance tax' AND due_rule = 'fixed:06-15,09-15,12-15,03-15'"
    )


def _seed_email_templates(conn):
    """Version 4: the 7 standard 'documents required' email templates (CLAUDE.md section 8, item 9)."""
    from .emails import seed_templates  # imported here to avoid a circular import
    seed_templates(conn)


RULES_TABLE_V5 = """
CREATE TABLE compliance_rules_new (
    id                 INTEGER PRIMARY KEY,
    module_id          INTEGER NOT NULL REFERENCES modules(id),
    name               TEXT NOT NULL,
    frequency          TEXT NOT NULL CHECK (frequency IN ('monthly', 'quarterly', 'half-yearly', 'yearly', 'one-off')),
    due_rule           TEXT NOT NULL,
    applies_to         TEXT,
    needs_verification INTEGER NOT NULL DEFAULT 1,
    active             INTEGER NOT NULL DEFAULT 1,
    notes              TEXT
);
"""


def _allow_half_yearly(conn):
    """SQLite cannot change a CHECK rule in place, so the compliance_rules table is rebuilt the
    standard SQLite way: make the new table, copy every row (same ids), drop the old one, rename."""
    current = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'compliance_rules'").fetchone()[0]
    if "half-yearly" in current:
        return                                         # new databases already have it
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")          # other tables point at these ids; they are kept as they are
    try:
        conn.executescript(
            "BEGIN;" + RULES_TABLE_V5 +
            "INSERT INTO compliance_rules_new (id, module_id, name, frequency, due_rule, applies_to, "
            "needs_verification, active, notes) SELECT id, module_id, name, frequency, due_rule, applies_to, "
            "needs_verification, active, notes FROM compliance_rules;"
            "DROP TABLE compliance_rules;"
            "ALTER TABLE compliance_rules_new RENAME TO compliance_rules;"
            "COMMIT;")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    if conn.execute("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Upgrade check failed: links between tables no longer match.")


def _add_extra_boxes(conn):
    """ROC filings, EPF & ESIC and FCRA boxes. A custom box the firm already made with a matching
    name (e.g. 'ROC filings') is reused - its name and colour are kept - instead of adding a twin."""
    from .duedates import EXTRA_MODULES  # imported here to avoid a circular import
    for code, (name, colour, words) in EXTRA_MODULES.items():
        if conn.execute("SELECT 1 FROM modules WHERE code = ?", (code,)).fetchone():
            continue
        existing = None
        for row in conn.execute("SELECT id, name FROM modules WHERE is_custom = 1 ORDER BY id"):
            tokens = set(row["name"].lower().replace("&", " ").replace("/", " ").split())
            if tokens & set(words):
                existing = row
                break
        if existing:
            conn.execute("UPDATE modules SET code = ?, is_custom = 0 WHERE id = ?", (code, existing["id"]))
        else:
            order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM modules").fetchone()[0]
            conn.execute("INSERT INTO modules (code, name, colour, text_colour, enabled, is_custom, sort_order) "
                         "VALUES (?, ?, ?, '#FFFFFF', 1, 0, ?)", (code, name, colour, order))


def _roc_epf_fcra(conn):
    """Version 5: allow half-yearly rules, add the ROC / EPF & ESIC / FCRA boxes and their compliances."""
    _allow_half_yearly(conn)
    _add_extra_boxes(conn)
    _seed_default_rules(conn)          # adds only the rules that are missing (by name)


# Upgrades for databases created by an older version of the app: {new_version: function}.
# Each runs once, in order, and the version number inside the file is then raised.
MIGRATIONS = {
    2: _seed_default_rules,
    3: _advance_tax_instalments,
    4: _seed_email_templates,
    5: _roc_epf_fcra,
}


def connect(db_path):
    """Open a connection with the settings this app relies on."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row            # lets us write row["name"] instead of row[0]
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite does not enforce links between tables unless told to
    return conn


def get_db():
    """Return this request's database connection, opening it the first time it is needed."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def get_setting(key, default=None):
    """Read one value from the settings table (e.g. 'whatsapp_country_code')."""
    row = get_db().execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def close_db(_error=None):
    """Close the connection at the end of each request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(db_path):
    """Create the tables on first run, and apply any pending migrations afterwards.

    SQLite keeps a free integer called 'user_version' inside the file; we use it to
    remember which version of the structure the database already has.
    """
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]

        if version == 0:
            schema = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
            conn.executescript(schema)
            _seed_modules(conn)
            version = 1
            conn.execute(f"PRAGMA user_version = {version}")  # PRAGMA cannot use '?' placeholders; value is our own integer

        # Apply later upgrades one version at a time (a brand-new database runs them all).
        while version < SCHEMA_VERSION:
            version += 1
            MIGRATIONS[version](conn)
            conn.execute(f"PRAGMA user_version = {version}")

        conn.commit()
    finally:
        conn.close()


def _seed_modules(conn):
    """Insert the default dashboard boxes (skips any that already exist)."""
    for order, (code, name, colour, text_colour) in enumerate(DEFAULT_MODULES, start=1):
        conn.execute(
            "INSERT OR IGNORE INTO modules (code, name, colour, text_colour, sort_order) "
            "VALUES (?, ?, ?, ?, ?)",
            (code, name, colour, text_colour, order),
        )


def init_app(app):
    """Connect the database to the Flask app: create tables now, close connections after each request."""
    init_db(app.config["DATABASE"])
    app.teardown_appcontext(close_db)
