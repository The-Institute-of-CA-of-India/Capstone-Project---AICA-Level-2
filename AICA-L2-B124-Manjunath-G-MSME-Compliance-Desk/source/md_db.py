"""MSME Compliance Desk - database, login, clients, backup and restore.

You do not need to open this file. Run app.py.

Where data is kept: a folder called MSMEDesk_Data inside your Windows user
folder. It is outside Documents and Desktop on purpose, because those are
often copied to OneDrive.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import time
import uuid
import zipfile
from datetime import date, datetime
from functools import wraps
from pathlib import Path

APP_VERSION = "5.2"
SCHEMA_VERSION = 5

CONSTITUTIONS = ["Company", "LLP", "Partnership firm", "Proprietorship", "HUF",
                 "Trust or society", "AOP or BOI", "Other"]
BOOKS_BASIS = ["Mercantile", "Cash"]
ITC_OPTIONS = ["Full", "Partial", "None"]
ROLES = ["Preparer", "Reviewer"]
BILLWISE, OLDEST = "Bill-wise", "Without bill references"
RECORDS = [BILLWISE, OLDEST]


class DeskError(Exception):
    """A problem that is explained to the user in plain words."""


LOCK_TEST = None        # set by md_lock.py: says what would change in a locked year


def guarded(work):
    """A change is allowed after a year is locked only if the locked figures stay the same.
    The change is made, the locked years are worked out again, and the change is undone if they differ."""
    @wraps(work)
    def run(client, *args, **kw):
        if client.guarding or not client.any_locked():
            return work(client, *args, **kw)
        if LOCK_TEST is None:
            raise DeskError("A year is locked for this client. Nothing was changed.")
        before = sqlite3.connect(":memory:")
        client.con.backup(before)
        client.guarding = True
        try:
            out = work(client, *args, **kw)
            client.con.commit()
            problem = LOCK_TEST(client)
            if problem:
                before.backup(client.con)
                raise DeskError(problem)
            return out
        finally:
            client.guarding = False
            before.close()
    return run


# ------------------------------------------------------------------ helpers
def data_dir():
    folder = Path(os.environ.get("MSMEDESK_DATA") or Path.home() / "MSMEDesk_Data")
    (folder / "clients").mkdir(parents=True, exist_ok=True)
    return folder


def now():
    return datetime.now().isoformat(timespec="seconds")


def rupees(paise, blank_zero=False):
    """123456700 -> 12,34,567.00 (Indian commas)."""
    if paise is None or (blank_zero and not paise):
        return ""
    sign = "-" if paise < 0 else ""
    whole, part = divmod(abs(int(paise)), 100)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while head:
            groups.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(groups + [tail])
    return f"{sign}{s}.{part:02d}"


def show_date(iso):
    if not iso:
        return ""
    return date.fromisoformat(iso).strftime("%d-%b-%Y")


def read_date(text):
    """Accepts 31-03-2026, 31/03/2026, 31-Mar-2026, 2026-03-31. Returns ISO text."""
    text = str(text or "").strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d-%b-%y",
                "%d-%m-%y", "%d/%m/%y", "%Y-%m-%d", "%d %b %Y", "%d-%B-%Y", "%d %B %Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise DeskError(f"'{text}' is not a date the app understands. Type it like 31-03-2026.")


def fy_of(iso):
    y, m = int(iso[:4]), int(iso[5:7])
    start = y if m >= 4 else y - 1
    return f"{start}-{str(start + 1)[2:]}"


def fy_start(fy):
    return f"{fy[:4]}-04-01"


def fy_end(fy):
    return f"{int(fy[:4]) + 1}-03-31"


def fy_label(fy):
    """The Income-tax Act 2025 uses 'Tax Year' from 2026-27."""
    return ("Tax Year " if int(fy[:4]) >= 2026 else "FY ") + fy


def year_choices():
    this = int(fy_of(date.today().isoformat())[:4])
    return [f"{y}-{str(y + 1)[2:]}" for y in range(this + 1, 2021, -1)]


PAN_RE = re.compile(r"^[A-Z]{3}[ABCFGHJLPT][A-Z][0-9]{4}[A-Z]$")
UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$")
_G = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def email_ok(text):
    return bool(re.fullmatch(r"[^@\s,;<>\"?&%]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", (text or "").strip()))


def mobile(text):
    """Digits with the country code, as WhatsApp needs them. '' if this is not a mobile number."""
    raw = (text or "").strip()
    n = re.sub(r"\D", "", raw)
    if raw.startswith("+") and not n.startswith("91"):
        return n if 8 <= len(n) <= 15 else ""
    n = re.sub(r"^(0091|91(?=\d{10}$)|0(?=\d{10}$))", "", n)
    return "91" + n if re.fullmatch(r"[6-9]\d{9}", n) else ""


def pan_ok(pan):
    return bool(PAN_RE.match(pan or ""))


def gstin_check_char(first14):
    total = 0
    for i, ch in enumerate(first14):
        v = _G.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return _G[(36 - total % 36) % 36]


def gstin_ok(g):
    return bool(GSTIN_RE.match(g or "")) and gstin_check_char(g[:14]) == g[14]


# ------------------------------------------------------------------ schemas
COMMON_SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  role TEXT NOT NULL, salt TEXT NOT NULL, hash TEXT NOT NULL,
  fails INTEGER NOT NULL DEFAULT 0, wait_until REAL NOT NULL DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS clients(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT);
CREATE TABLE IF NOT EXISTS std_rules(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL, from_date TEXT NOT NULL, to_date TEXT,
  value TEXT NOT NULL, note TEXT, confirmed INTEGER NOT NULL DEFAULT 0,
  UNIQUE(code, from_date));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""

CLIENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS profile(
  id INTEGER PRIMARY KEY CHECK(id=1), name TEXT, pan TEXT, gstin TEXT, constitution TEXT,
  books_basis TEXT, accounts_audited INTEGER, tax_audit INTEGER, presumptive INTEGER,
  itc TEXT, opening_date TEXT, creditor_groups TEXT);
CREATE TABLE IF NOT EXISTS years(
  fy TEXT PRIMARY KEY, tax_rate REAL, data_date TEXT, preparer TEXT, reviewer TEXT,
  locked INTEGER NOT NULL DEFAULT 0, locked_by TEXT, locked_at TEXT);
CREATE TABLE IF NOT EXISTS client_rules(
  id INTEGER PRIMARY KEY, fy TEXT REFERENCES years(fy), code TEXT, value TEXT,
  reason TEXT NOT NULL, user TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS imports(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, file_name TEXT, sha256 TEXT NOT NULL,
  first_date TEXT, last_date TEXT, as_on TEXT, summary TEXT, user TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS groups(name TEXT PRIMARY KEY COLLATE NOCASE, parent TEXT, import_id INTEGER);
CREATE TABLE IF NOT EXISTS voucher_types(name TEXT PRIMARY KEY COLLATE NOCASE, parent TEXT, import_id INTEGER);
CREATE TABLE IF NOT EXISTS ledgers(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, parent TEXT,
  opening INTEGER NOT NULL DEFAULT 0, pan TEXT, gstin TEXT, billwise INTEGER,
  credit_days INTEGER, tax_type TEXT, email TEXT, phone TEXT, msme_raw TEXT,
  in_masters INTEGER NOT NULL DEFAULT 1, import_id INTEGER REFERENCES imports(id));
CREATE TABLE IF NOT EXISTS opening_bills(
  id INTEGER PRIMARY KEY, ledger_id INTEGER NOT NULL REFERENCES ledgers(id),
  ref TEXT, bill_date TEXT, credit_days INTEGER, amount INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS vouchers(
  id INTEGER PRIMARY KEY, guid TEXT NOT NULL UNIQUE, alter_id TEXT, content_hash TEXT,
  number TEXT, date TEXT NOT NULL, vtype TEXT, base_type TEXT, party TEXT,
  reference TEXT, reference_date TEXT, narration TEXT,
  counts INTEGER NOT NULL DEFAULT 1, why_not TEXT, problem TEXT,
  import_id INTEGER REFERENCES imports(id), last_seen_import INTEGER, missing_since TEXT);
CREATE TABLE IF NOT EXISTS lines(
  id INTEGER PRIMARY KEY, voucher_id INTEGER NOT NULL REFERENCES vouchers(id) ON DELETE CASCADE,
  ledger_id INTEGER NOT NULL REFERENCES ledgers(id), amount INTEGER NOT NULL,
  instrument TEXT, instrument_date TEXT, bank_date TEXT, pay_mode TEXT);
CREATE TABLE IF NOT EXISTS line_refs(
  id INTEGER PRIMARY KEY, line_id INTEGER NOT NULL REFERENCES lines(id) ON DELETE CASCADE,
  ref_type TEXT, ref TEXT, amount INTEGER NOT NULL, credit_days INTEGER);
CREATE TABLE IF NOT EXISTS vendors(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, pan TEXT, gstin TEXT, udyam TEXT,
  udyam_date TEXT, activity TEXT, status TEXT NOT NULL DEFAULT 'Pending',
  email TEXT, phone TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS vendor_ledgers(
  ledger_id INTEGER PRIMARY KEY REFERENCES ledgers(id), vendor_id INTEGER NOT NULL REFERENCES vendors(id));
CREATE TABLE IF NOT EXISTS vendor_category(
  vendor_id INTEGER REFERENCES vendors(id), fy TEXT, category TEXT, source TEXT, PRIMARY KEY(vendor_id, fy));
CREATE TABLE IF NOT EXISTS vendor_terms(
  id INTEGER PRIMARY KEY, vendor_id INTEGER REFERENCES vendors(id), written INTEGER,
  credit_days INTEGER, from_date TEXT, to_date TEXT);
CREATE TABLE IF NOT EXISTS evidence(
  id INTEGER PRIMARY KEY, vendor_id INTEGER REFERENCES vendors(id), kind TEXT,
  received TEXT, file_name TEXT, stored_as TEXT, sha256 TEXT);
CREATE TABLE IF NOT EXISTS bills(
  id INTEGER PRIMARY KEY, bill_key TEXT NOT NULL UNIQUE,
  ledger_id INTEGER NOT NULL REFERENCES ledgers(id), voucher_id INTEGER REFERENCES vouchers(id) ON DELETE CASCADE,
  ref TEXT, bill_no TEXT, bill_date TEXT NOT NULL, book_date TEXT NOT NULL,
  gross INTEGER NOT NULL, expense INTEGER NOT NULL DEFAULT 0, gst INTEGER NOT NULL DEFAULT 0,
  capital INTEGER NOT NULL DEFAULT 0, other INTEGER NOT NULL DEFAULT 0,
  tally_credit_days INTEGER, no_ref INTEGER NOT NULL DEFAULT 0, is_opening INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS bill_inputs(
  bill_key TEXT PRIMARY KEY, accept_date TEXT, objection_date TEXT, objection_removed TEXT,
  disputed INTEGER, source TEXT);
CREATE TABLE IF NOT EXISTS settlements(
  id INTEGER PRIMARY KEY, ledger_id INTEGER NOT NULL REFERENCES ledgers(id),
  voucher_id INTEGER REFERENCES vouchers(id) ON DELETE CASCADE, kind TEXT NOT NULL,
  ref_type TEXT, ref TEXT, voucher_date TEXT NOT NULL, actual_date TEXT NOT NULL,
  date_basis TEXT, amount INTEGER NOT NULL, unused INTEGER NOT NULL DEFAULT 0, skey TEXT);
CREATE TABLE IF NOT EXISTS matches(
  id INTEGER PRIMARY KEY, bill_id INTEGER NOT NULL REFERENCES bills(id) ON DELETE CASCADE,
  settlement_id INTEGER NOT NULL REFERENCES settlements(id) ON DELETE CASCADE,
  amount INTEGER NOT NULL, basis TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bill_results(
  bill_id INTEGER REFERENCES bills(id) ON DELETE CASCADE, fy TEXT, due_date TEXT, mca_due TEXT,
  disallowed INTEGER, allowed_later INTEGER, interest INTEGER, rule_used TEXT, PRIMARY KEY(bill_id, fy));
CREATE TABLE IF NOT EXISTS register(
  bill_key TEXT, fy TEXT, opening INTEGER, added INTEGER, allowed INTEGER, closing INTEGER,
  PRIMARY KEY(bill_key, fy));
CREATE TABLE IF NOT EXISTS bp_rows(
  id INTEGER PRIMARY KEY, import_id INTEGER REFERENCES imports(id) ON DELETE CASCADE,
  party TEXT, ref TEXT, bill_date TEXT, amount INTEGER NOT NULL, row_no INTEGER);
CREATE TABLE IF NOT EXISTS exceptions(
  key TEXT PRIMARY KEY, code TEXT, severity TEXT, title TEXT, party TEXT, detail TEXT,
  amount INTEGER, voucher_id INTEGER, active INTEGER NOT NULL DEFAULT 1,
  cleared_note TEXT, cleared_by TEXT, cleared_at TEXT);
CREATE TABLE IF NOT EXISTS overrides(
  id INTEGER PRIMARY KEY, record TEXT, field TEXT, old TEXT, new TEXT,
  reason TEXT NOT NULL, user TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS reports_issued(
  id INTEGER PRIMARY KEY, fy TEXT, report TEXT, settings TEXT, sha256 TEXT, user TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS reminders(
  id INTEGER PRIMARY KEY, vendor_id INTEGER, channel TEXT, body TEXT, approved_by TEXT, approved_at TEXT);
CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, at TEXT, user TEXT, what TEXT);
CREATE TABLE IF NOT EXISTS vendor_links(
  ledger_name TEXT PRIMARY KEY COLLATE NOCASE, vendor_id INTEGER NOT NULL REFERENCES vendors(id));
CREATE TABLE IF NOT EXISTS opening_inputs(
  id INTEGER PRIMARY KEY, ledger_name TEXT NOT NULL COLLATE NOCASE, ref TEXT, bill_date TEXT NOT NULL, amount INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS bill_adjust(
  bill_key TEXT PRIMARY KEY, expense INTEGER, leave_out INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL, user TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS year_inputs(fy TEXT, key TEXT, value TEXT, user TEXT, at TEXT, PRIMARY KEY(fy, key));
CREATE TABLE IF NOT EXISTS delay_reasons(half TEXT, vendor_id INTEGER, reason TEXT, user TEXT, at TEXT, PRIMARY KEY(half, vendor_id));
CREATE TABLE IF NOT EXISTS treds(skey TEXT PRIMARY KEY, yes INTEGER NOT NULL, user TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS manual_matches(
  id INTEGER PRIMARY KEY, skey TEXT NOT NULL, bill_key TEXT NOT NULL, amount INTEGER NOT NULL,
  reason TEXT NOT NULL, user TEXT, at TEXT);
CREATE INDEX IF NOT EXISTS ix_lines_v ON lines(voucher_id);
CREATE INDEX IF NOT EXISTS ix_lines_l ON lines(ledger_id);
CREATE INDEX IF NOT EXISTS ix_refs_l ON line_refs(line_id);
CREATE INDEX IF NOT EXISTS ix_bills_l ON bills(ledger_id);
CREATE INDEX IF NOT EXISTS ix_sett_l ON settlements(ledger_id);
CREATE INDEX IF NOT EXISTS ix_match_b ON matches(bill_id);
CREATE INDEX IF NOT EXISTS ix_match_s ON matches(settlement_id);
"""

# Added after Stage 1. Older client files get these columns when they are opened.
NEW_COLUMNS = [
    ("settlements", "unused", "INTEGER NOT NULL DEFAULT 0"), ("settlements", "skey", "TEXT"),
    ("profile", "records", "TEXT NOT NULL DEFAULT 'Bill-wise'"), ("profile", "default_days", "INTEGER NOT NULL DEFAULT 15"),
    ("vendors", "records", "TEXT"),
    ("vendor_terms", "assumed", "INTEGER NOT NULL DEFAULT 0"),
    ("evidence", "note", "TEXT"), ("evidence", "user", "TEXT"), ("years", "frozen", "TEXT"),
    ("profile", "contact", "TEXT"), ("profile", "email", "TEXT"), ("profile", "phone", "TEXT"),
    *[("reminders", c, "TEXT") for c in ("kind", "name", "email", "phone", "subject", "made_by", "made_at", "opened_by", "opened_at", "state")],
]

# Loaded into the common file. They are used from Stage 3 and stay editable.
STD_RULES = [
    ("LIMIT_NO_AGREEMENT_DAYS", "2006-10-02", "15", "MSMED Act section 15", 1),
    ("LIMIT_MAX_DAYS", "2006-10-02", "45", "MSMED Act section 15", 1),
    ("MSME1_DAYS", "2019-01-22", "45", "MCA MSME Form 1", 1),
    ("INTEREST_MULTIPLE", "2006-10-02", "3", "MSMED Act section 16", 1),
    ("BANK_RATE", "2022-05-04", "4.65", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2022-06-08", "5.15", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2022-08-05", "5.65", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2022-09-30", "6.15", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2022-12-07", "6.50", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2023-02-08", "6.75", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2025-02-07", "6.50", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2025-04-09", "6.25", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2025-06-06", "5.75", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2025-12-05", "5.50", "Checked on dicgc.org.in/bank-rate", 1),
    ("BANK_RATE", "2026-10-07", "5.75", "RBI circular of 7 Oct 2026", 1),
    ("BANK_RATE", "2026-12-04", "6.25", "RBI circular of 4 Dec 2026", 1),
    ("FIRST_DAY", "2023-04-01", "2023-04-01", "Expenses from this day are covered by section 43B(h)", 1),
    ("TAX_SECTION", "2023-04-01", "43B(h)", "Income-tax Act 1961", 1),
    ("TAX_SECTION", "2026-04-01", "37(2)(g)", "Income-tax Act 2025", 1),
]


def _connect(path):
    con = sqlite3.connect(path, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


# ------------------------------------------------------------------ common
class Common:
    def __init__(self):
        self.con = _connect(data_dir() / "common.db")
        self.con.executescript(COMMON_SCHEMA)
        for code, frm, val, note, ok in STD_RULES:
            self.con.execute("INSERT OR IGNORE INTO std_rules(code,from_date,value,note,confirmed)"
                             " VALUES(?,?,?,?,?)", (code, frm, val, note, ok))
            self.con.execute("UPDATE std_rules SET note=?, confirmed=? WHERE code=? AND from_date=? AND value=? AND confirmed=0",
                             (note, ok, code, frm, val))
        self.con.commit()
        self._find_lost_clients()

    def _find_lost_clients(self):
        """If the login file was reset, client folders on the disk are listed again."""
        known = {r["id"] for r in self.clients()}
        for f in (data_dir() / "clients").glob("*/client.db"):
            cid = f.parent.name
            if cid in known or not re.fullmatch(r"[0-9a-f]{12}", cid):
                continue
            con = _connect(f)
            try:
                row = con.execute("SELECT name FROM profile").fetchone()
            except sqlite3.DatabaseError:
                row = None
            finally:
                con.close()
            if row:
                self.con.execute("INSERT INTO clients VALUES(?,?,?)", (cid, row["name"], now()))
        self.con.commit()

    # ---- small settings of the app itself
    def setting(self, key, default=""):
        r = self.con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def save_setting(self, key, value):
        self.con.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, value))
        self.con.commit()

    # ---- users
    def has_users(self):
        return bool(self.con.execute("SELECT 1 FROM users").fetchone())

    def users(self):
        return self.con.execute("SELECT name, role FROM users ORDER BY name").fetchall()

    @staticmethod
    def _hash(password, salt):
        return hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt),
                              n=2 ** 14, r=8, p=1).hex()

    def add_user(self, name, password, role):
        name = (name or "").strip()
        if not name:
            raise DeskError("Please enter a user name.")
        if len(password) < 8:
            raise DeskError("The password must have at least 8 characters.")
        if role not in ROLES:
            raise DeskError("Please choose a role.")
        salt = secrets.token_hex(16)
        try:
            self.con.execute("INSERT INTO users(name,role,salt,hash,created) VALUES(?,?,?,?,?)",
                             (name, role, salt, self._hash(password, salt), now()))
        except sqlite3.IntegrityError:
            raise DeskError(f"There is already a user called {name}.")
        self.con.commit()

    def login(self, name, password):
        row = self.con.execute("SELECT * FROM users WHERE name=?", ((name or "").strip(),)).fetchone()
        if row and row["wait_until"] > time.time():
            raise DeskError(f"Too many wrong tries. Wait {int(row['wait_until'] - time.time()) + 1} seconds.")
        if not row or not hmac.compare_digest(self._hash(password, row["salt"]), row["hash"]):
            if row:
                fails = row["fails"] + 1
                wait = time.time() + 60 if fails >= 5 else 0
                self.con.execute("UPDATE users SET fails=?, wait_until=? WHERE id=?",
                                 (0 if wait else fails, wait, row["id"]))
                self.con.commit()
            raise DeskError("The user name or password is not correct.")
        self.con.execute("UPDATE users SET fails=0, wait_until=0 WHERE id=?", (row["id"],))
        self.con.commit()
        return {"name": row["name"], "role": row["role"]}

    def change_password(self, name, old, new):
        self.login(name, old)
        if len(new) < 8:
            raise DeskError("The password must have at least 8 characters.")
        salt = secrets.token_hex(16)
        self.con.execute("UPDATE users SET salt=?, hash=? WHERE name=?",
                         (salt, self._hash(new, salt), name))
        self.con.commit()

    # ---- dated rules
    def rules(self):
        return self.con.execute("SELECT * FROM std_rules ORDER BY code, from_date").fetchall()

    def save_rule(self, code, from_date, value, note, user):
        from_date, value = read_date(from_date), (value or "").strip()
        if not from_date:
            raise DeskError("Please enter the date from which this applies.")
        if code == "FIRST_DAY":
            value = read_date(value)
        elif code != "TAX_SECTION":
            try:
                n = float(value)
            except ValueError:
                raise DeskError("The value must be a number.")
            if not 0 < n <= (20 if code == "BANK_RATE" else 365) or code != "BANK_RATE" and n != int(n):
                raise DeskError("This value is not possible. Please check it.")
        if not (note or "").strip():
            raise DeskError("Please write the source or reason.")
        self.con.execute("INSERT INTO std_rules(code,from_date,value,note,confirmed) VALUES(?,?,?,?,1) ON CONFLICT(code,from_date) "
                         "DO UPDATE SET value=excluded.value, note=excluded.note, confirmed=1",
                         (code, from_date, value, f"{note.strip()} ({user}, {show_date(date.today().isoformat())})"))
        self.con.commit()

    # ---- clients
    def clients(self):
        return self.con.execute("SELECT * FROM clients ORDER BY name COLLATE NOCASE").fetchall()

    def create_client(self, profile, user):
        profile = check_profile(profile)
        cid = uuid.uuid4().hex[:12]
        client = Client(cid)
        try:
            client.save_profile(profile, user)
        finally:
            client.close()
        self.con.execute("INSERT INTO clients VALUES(?,?,?)", (cid, profile["name"], now()))
        self.con.commit()
        return cid

    def rename_client(self, cid, name):
        self.con.execute("UPDATE clients SET name=? WHERE id=?", (name, cid))
        self.con.commit()


def check_profile(p):
    p = dict(p)
    p["name"] = (p.get("name") or "").strip()
    p["pan"] = re.sub(r"\s", "", p.get("pan") or "").upper()
    p["gstin"] = re.sub(r"\s", "", p.get("gstin") or "").upper()
    if not p["name"]:
        raise DeskError("Please enter the client name.")
    if not pan_ok(p["pan"]):
        raise DeskError("The client PAN is not in the right form. Example: ABCPK1234F.")
    if p["gstin"]:
        if not gstin_ok(p["gstin"]):
            raise DeskError("The client GSTIN is not valid. Please check each character, or leave it blank.")
        if p["gstin"][2:12] != p["pan"]:
            raise DeskError("The GSTIN does not contain the client's PAN. Please check both.")
    p["opening_date"] = read_date(p["opening_date"]) if p.get("opening_date") else None
    p["creditor_groups"] = (p.get("creditor_groups") or "").strip() or "Sundry Creditors"
    p["records"] = p.get("records") or BILLWISE
    p["default_days"] = int(p.get("default_days") or 15)
    if p["records"] not in RECORDS or p["default_days"] not in (15, 45):
        raise DeskError("Please choose the record type, and 15 or 45 days.")
    for k in ("contact", "email", "phone"):
        p[k] = re.sub(r"\s+", " ", p.get(k) or "").strip()
    if p["email"] and not email_ok(p["email"]):
        raise DeskError("The client's e-mail address does not look right.")
    if p["phone"] and not mobile(p["phone"]):
        raise DeskError("The client's mobile number should have 10 digits. Add the country code only if it is outside India.")
    return p


def client_folder(cid):
    if not re.fullmatch(r"[0-9a-f]{12}", cid or ""):
        raise DeskError("This client's folder name is not valid.")
    return data_dir() / "clients" / cid


class Client:
    PROFILE = ["name", "pan", "gstin", "constitution", "books_basis", "accounts_audited",
               "tax_audit", "presumptive", "itc", "opening_date", "creditor_groups", "records", "default_days", "contact", "email", "phone"]

    def __init__(self, cid, folder=None):
        self.id, self.guarding = cid, False
        folder = folder or client_folder(cid)       # the self-test uses a temporary folder
        (folder / "evidence").mkdir(parents=True, exist_ok=True)
        self.path = folder / "client.db"
        self.con = _connect(self.path)
        found = self.con.execute("PRAGMA user_version").fetchone()[0]
        if found > SCHEMA_VERSION:
            self.con.close()
            raise DeskError("This client was opened in a newer version of the app. Please use that version.")
        if 0 < found < SCHEMA_VERSION:
            self._keep_copy(folder, found)
        self.con.executescript(CLIENT_SCHEMA)
        for table, col, kind in NEW_COLUMNS:
            have = {r[1] for r in self.con.execute(f"PRAGMA table_info({table})")}
            if col not in have:
                self.con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")
        self.con.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        self.con.commit()
        self.upgraded = 0 < found < SCHEMA_VERSION      # the app then re-works bills and checks

    def _keep_copy(self, folder, found):
        keep = data_dir() / "before_upgrade"
        keep.mkdir(exist_ok=True)
        target = keep / f"{folder.name}_version{found}.db"
        if not target.exists():
            copy = sqlite3.connect(target)
            try:
                self.con.backup(copy)
            finally:
                copy.close()

    def close(self):
        self.con.close()

    def q(self, sql, args=()):
        return self.con.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self.con.execute(sql, args).fetchone()

    def log(self, user, what):
        self.con.execute("INSERT INTO activity(at,user,what) VALUES(?,?,?)", (now(), user, what))

    def profile(self):
        row = self.one("SELECT * FROM profile WHERE id=1")
        return dict(row) if row else None

    @guarded
    def save_profile(self, p, user):
        p = check_profile(p)
        old = self.profile()
        cols = self.PROFILE
        self.con.execute("DELETE FROM profile")
        self.con.execute(f"INSERT INTO profile(id,{','.join(cols)}) VALUES(1,{','.join('?' * len(cols))})",
                         [p.get(c) for c in cols])
        if old:
            for c in cols:
                if (old[c] or "") != (p.get(c) or ""):
                    self.log(user, f"Client detail '{c}' changed from '{old[c]}' to '{p.get(c)}'")
        else:
            self.log(user, "Client created")
        self.con.commit()

    def use_year(self, fy):
        self.con.execute("INSERT OR IGNORE INTO years(fy) VALUES(?)", (fy,))
        self.con.commit()

    def any_locked(self):
        return bool(self.one("SELECT 1 FROM years WHERE locked=1"))


# ------------------------------------------------------------------ backup
def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def backup(client_ids, target):
    """Writes one zip with a safe snapshot of each client and its evidence files."""
    target = Path(target)
    manifest = {"app": "MSME Compliance Desk", "schema": SCHEMA_VERSION, "made": now(), "clients": []}
    with tempfile.TemporaryDirectory() as tmp:
        part = target.with_name(target.name + ".part")
        try:
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
                for cid in client_ids:
                    folder = client_folder(cid)
                    snap = Path(tmp) / f"{cid}.db"
                    src, dst = _connect(folder / "client.db"), sqlite3.connect(snap)
                    try:
                        src.backup(dst)
                        name = src.execute("SELECT name FROM profile").fetchone()[0]
                    finally:
                        dst.close()
                        src.close()
                    files = [(snap, f"clients/{cid}/client.db")]
                    files += [(f, f"clients/{cid}/evidence/{f.name}")
                              for f in sorted((folder / "evidence").iterdir()) if f.is_file()]
                    entry = {"id": cid, "name": name, "files": {}}
                    for path, arc in files:
                        z.write(path, arc)
                        entry["files"][arc] = _sha(path)
                    manifest["clients"].append(entry)
                z.writestr("manifest.json", json.dumps(manifest, indent=1))
            os.replace(part, target)
        finally:
            if part.exists():
                part.unlink()
    return manifest


def read_backup(path):
    try:
        with zipfile.ZipFile(path) as z:
            m = json.loads(z.read("manifest.json"))
        if m.get("app") != "MSME Compliance Desk":
            raise KeyError
        if m["schema"] > SCHEMA_VERSION:
            raise DeskError("This backup was made by a newer version of the app.")
        return m
    except DeskError:
        raise
    except Exception:
        raise DeskError("This file is not a backup made by MSME Compliance Desk, or it is damaged.")


def restore(path, common, user):
    """Checks every file first. The present copy of each client is kept before it is replaced."""
    m = read_backup(path)
    kept = []
    with tempfile.TemporaryDirectory(dir=data_dir()) as tmp, zipfile.ZipFile(path) as z:
        for c in m["clients"]:
            client_folder(c["id"])
            for arc, sha in c["files"].items():
                if not re.fullmatch(rf"clients/{c['id']}/(client\.db|evidence/[^/\\:]+)", arc) or ".." in arc:
                    raise DeskError("The backup contains an unexpected file name, so nothing was restored.")
                out = Path(tmp) / arc
                out.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with z.open(arc) as src, open(out, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                except (KeyError, zipfile.BadZipFile):
                    raise DeskError("The backup is damaged, so nothing was restored.")
                if _sha(out) != sha:
                    raise DeskError("The backup is damaged, so nothing was restored.")
        for c in m["clients"]:
            live = client_folder(c["id"])
            if live.exists():
                old = data_dir() / "before_restore" / f"{c['id']}_{datetime.now():%Y%m%d_%H%M%S_%f}"
                old.parent.mkdir(exist_ok=True)
                shutil.move(str(live), str(old))
                kept.append(str(old))
            shutil.move(str(Path(tmp) / "clients" / c["id"]), str(live))
            common.con.execute("INSERT INTO clients VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name",
                               (c["id"], c["name"], now()))
            common.con.commit()
            restored = Client(c["id"])
            restored.log(user, f"Restored from backup made {m['made']}")
            restored.con.commit()
            restored.close()
    return m, kept
