#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fixed Asset Audit - desktop application for the administrator.
Designed by Andaleeb Girkar

Run:   python FixedAssetAudit.py
Needs: pip install PyQt6 openpyxl reportlab
"""
import sys
import os
import re
import json
import uuid
import sqlite3
import hashlib
import datetime as dt
import traceback
import contextlib
from pathlib import Path
from collections import defaultdict, OrderedDict
from xml.sax.saxutils import escape as xml_escape

APP_NAME = "Fixed Asset Audit"
CREDIT = "Designed by Andaleeb Girkar"
PBKDF2_ITER = 50000
PKG_FORMAT = "FAA-PKG-1"
RES_FORMAT = "FAA-RESULTS-1"
FONT_FAMILY = "Trebuchet MS"


# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------
class UserError(Exception):
    """An error whose message is safe and friendly to show to the user."""


def data_dir():
    env = os.environ.get("FAA_DATA_DIR")
    base = Path(env) if env else Path(os.path.abspath(__file__)).resolve().parent / "FixedAssetAudit"
    base.mkdir(parents=True, exist_ok=True)
    return base


def now_iso():
    return dt.datetime.now().replace(microsecond=0).isoformat(sep=" ")


def today_iso():
    return dt.date.today().isoformat()


def hash_password(password, salt_hex=None):
    """PBKDF2-HMAC-SHA256, 50,000 iterations, random salt. Returns (salt_hex, hash_hex)."""
    if salt_hex is None:
        salt_hex = os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), PBKDF2_ITER)
    return salt_hex, h.hex()


def check_password(password, salt_hex, hash_hex):
    return hash_password(password, salt_hex)[1] == hash_hex


# ----------------------------------------------------------------------------
# Register field definitions (order = order in the Excel file)
# kind: int | text | date | money
# ----------------------------------------------------------------------------
FIELDS = [
    ("asset_no", "Asset", "int"),
    ("serial_number", "Serial Number", "text"),
    ("description", "Description", "text"),
    ("asset_class", "Class", "text"),
    ("sub_class", "Sub-class", "text"),
    ("category", "Category", "text"),
    ("branch", "Branch", "int"),
    ("department", "Department", "text"),
    ("department_desc", "Department Description", "text"),
    ("last_depr_date", "Date of Last Depreciation", "date"),
    ("depr_run_date", "Depreciation Run Date", "date"),
    ("location", "Location", "text"),
    ("emp_code", "Emp Code", "text"),
    ("keeper", "Keeper", "text"),
    ("in_use_from", "In Use from Date", "date"),
    ("acquired", "Acquired", "date"),
    ("status", "Status", "text"),
    ("susp", "Susp", "int"),
    ("disposed_date", "Disposed", "date"),
    ("sale_value", "Sale Value", "money"),
    ("original_cost", "Original Cost", "money"),
    ("depreciable_cost", "Depreciable Original Cost", "money"),
    ("additional_cost", "Additional Cost", "money"),
    ("appreciation_total", "Appreciation Total", "money"),
    ("depreciation_value", "Depreciation Value", "money"),
    ("depreciation_schedule", "Depreciation Schedule", "text"),
    ("asset_life", "Asset Life", "int"),
    ("accumulated_depr", "Accumulated Depreciation", "money"),
    ("net_book_value", "Net Book Value", "money"),
]
FIELD_KEYS = [f[0] for f in FIELDS]
FIELD_LABEL = {f[0]: f[1] for f in FIELDS}
FIELD_KIND = {f[0]: f[2] for f in FIELDS}
ROLL_FIELDS = ["last_depr_date", "depr_run_date", "depreciation_value", "accumulated_depr", "net_book_value"]
DEFAULT_APPROVAL_FIELDS = [k for k in FIELD_KEYS if k != "asset_no" and k not in ROLL_FIELDS]
DEFAULT_CONDITIONS = ["Good", "Fair", "Damaged", "Obsolete", "Not in use"]
DEFAULT_SCOPE = ["Active"]
DEFAULT_REGISTER_COLUMNS = ["asset_no", "description", "branch", "asset_class", "category", "location",
                            "status", "acquired", "original_cost", "net_book_value"]

# header text (lower case) -> field key. "description" appears twice in the file.
HEADER_MAP = {
    "asset": "asset_no", "serial number": "serial_number", "class": "asset_class",
    "sub-class": "sub_class", "category": "category", "branch": "branch", "department": "department",
    "date of last depreciation": "last_depr_date", "depreciation run date": "depr_run_date",
    "location": "location", "emp code": "emp_code", "keeper": "keeper",
    "in use from date": "in_use_from", "acquired": "acquired", "status": "status", "susp": "susp",
    "disposed": "disposed_date", "sale value": "sale_value", "original cost": "original_cost",
    "depreciable original cost": "depreciable_cost", "additional cost": "additional_cost",
    "appreciation total": "appreciation_total", "depreciation value": "depreciation_value",
    "depreciation schedule": "depreciation_schedule", "asset life": "asset_life",
    "accumulated depreciation": "accumulated_depr", "net book value": "net_book_value",
}
REQUIRED_HEADERS = ["asset_no", "description", "branch", "status"]


def parse_date(v):
    if v is None:
        return None
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    s = str(v).strip()
    if not s or not re.search(r"\d", s):
        return None
    for f in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return None


def parse_money(v):
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return round(float(v), 3)
    s = str(v).replace(",", "").strip()
    try:
        return round(float(s), 3)
    except ValueError:
        return 0.0


def parse_int(v, default=None):
    if v is None or v == "":
        return default
    try:
        return int(float(str(v).replace(",", "").strip()))
    except ValueError:
        return default


def parse_text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    return str(v).strip()


def convert_cell(kind, v):
    if kind == "date":
        return parse_date(v)
    if kind == "money":
        return parse_money(v)
    if kind == "int":
        return parse_int(v, None)
    return parse_text(v)


def values_equal(kind, a, b):
    if kind == "money":
        return abs((a or 0) - (b or 0)) < 0.0005
    a = "" if a is None else a
    b = "" if b is None else b
    return a == b


def fmt_money(v):
    try:
        return f"{float(v):,.3f}"
    except (TypeError, ValueError):
        return ""


def period_label(p):
    try:
        y, m = p.split("-")
        return dt.date(int(y), int(m), 1).strftime("%B %Y")
    except Exception:
        return p or ""


def int_tag(text):
    """Tag numbers are compared as integers: leading zeros are ignored."""
    s = str(text).strip()
    if not s.isdigit():
        return None
    return int(s)


# ----------------------------------------------------------------------------
# Excel parsing
# ----------------------------------------------------------------------------
def _open_rows(path):
    import openpyxl
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception:
        raise UserError("That file could not be opened as an Excel (.xlsx) file. "
                        "Please check it is a valid .xlsx file and is not open in another program.")
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    return rows


def parse_register(path):
    rows = _open_rows(path)
    if not rows:
        raise UserError("The register file is empty.")
    header = rows[0]
    colmap = {}
    seen_desc = 0
    for i, h in enumerate(header):
        t = str(h).strip().lower() if h is not None else ""
        if t == "description":
            seen_desc += 1
            colmap[i] = "description" if seen_desc == 1 else "department_desc"
        elif t in HEADER_MAP:
            colmap[i] = HEADER_MAP[t]
    have = set(colmap.values())
    missing = [FIELD_LABEL[k] for k in REQUIRED_HEADERS if k not in have]
    if missing:
        raise UserError("This does not look like the fixed asset register. Row 1 should be the header, "
                        "and these columns were not found: " + ", ".join(missing) + ".")
    assets = OrderedDict()
    skipped = 0
    duplicates = 0
    for r in rows[1:]:
        raw_no = r[[i for i, k in colmap.items() if k == "asset_no"][0]]
        no = None
        if isinstance(raw_no, (int, float)) and not isinstance(raw_no, bool):
            no = int(raw_no) if float(raw_no).is_integer() else None
        elif isinstance(raw_no, str) and raw_no.strip().isdigit():
            no = int(raw_no.strip())
        if no is None:  # totals row, blank row, text row
            if any(c not in (None, "") for c in r):
                skipped += 1
            continue
        rec = {k: ("" if FIELD_KIND[k] == "text" else (0.0 if FIELD_KIND[k] == "money" else None)) for k in FIELD_KEYS}
        for i, k in colmap.items():
            if k == "asset_no":
                continue
            rec[k] = convert_cell(FIELD_KIND[k], r[i] if i < len(r) else None)
        if rec["susp"] is None:
            rec["susp"] = 0
        if rec["asset_life"] is None:
            rec["asset_life"] = 0
        rec["asset_no"] = no
        if no in assets:
            duplicates += 1
        assets[no] = rec
    if not assets:
        raise UserError("No assets with a numeric asset number were found in this file.")
    absent = [FIELD_LABEL[k] for k in FIELD_KEYS if k not in have]
    return {"assets": list(assets.values()), "skipped": skipped, "duplicates": duplicates, "absent_columns": absent}


def parse_branch_file(path):
    rows = _open_rows(path)
    hdr_idx = None
    for i, r in enumerate(rows[:10]):
        cells = [str(c).strip().lower() if c is not None else "" for c in r]
        if "branch description" in cells:
            hdr_idx = i
            break
    if hdr_idx is None:
        raise UserError("This does not look like the branch mapping file. Row 2 should contain the headings "
                        "Branch, Branch, Branch Description.")
    cells = [str(c).strip().lower() if c is not None else "" for c in rows[hdr_idx]]
    desc_i = cells.index("branch description")
    branch_cols = [i for i, c in enumerate(cells) if c == "branch"]
    if len(branch_cols) < 2:
        raise UserError("The branch mapping file needs two 'Branch' columns (text code and integer code).")
    text_i, int_i = branch_cols[0], branch_cols[1]
    out = OrderedDict()
    for r in rows[hdr_idx + 1:]:
        code = parse_int(r[int_i] if int_i < len(r) else None)
        name = parse_text(r[desc_i] if desc_i < len(r) else None)
        if code is None or not name:
            continue
        out[code] = {"code": code, "text_code": parse_text(r[text_i]), "name": name}
    if not out:
        raise UserError("No branches were found in the branch mapping file.")
    return list(out.values())


def guess_period(filename):
    name = os.path.basename(filename).lower()
    months = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
              "october", "november", "december"]
    y = re.search(r"(20\d\d)", name)
    for i, m in enumerate(months):
        if m in name or re.search(r"(^|[^a-z])" + m[:3] + r"([^a-z]|$)", name):
            if y:
                return f"{int(y.group(1)):04d}-{i + 1:02d}"
            return f"{dt.date.today().year:04d}-{i + 1:02d}"
    m2 = re.search(r"(20\d\d)[-_ .]?(0[1-9]|1[0-2])", name)
    if m2:
        return f"{m2.group(1)}-{m2.group(2)}"
    return dt.date.today().strftime("%Y-%m")


# ----------------------------------------------------------------------------
# Database
# ----------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, full_name TEXT, role TEXT NOT NULL,
  salt TEXT NOT NULL, hash TEXT NOT NULL, active INTEGER DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS branches(code INTEGER PRIMARY KEY, text_code TEXT, name TEXT);
CREATE TABLE IF NOT EXISTS assets(
  asset_no INTEGER PRIMARY KEY, serial_number TEXT, description TEXT, asset_class TEXT, sub_class TEXT,
  category TEXT, branch INTEGER, department TEXT, department_desc TEXT, last_depr_date TEXT,
  depr_run_date TEXT, location TEXT, emp_code TEXT, keeper TEXT, in_use_from TEXT, acquired TEXT,
  status TEXT, susp INTEGER, disposed_date TEXT, sale_value REAL, original_cost REAL,
  depreciable_cost REAL, additional_cost REAL, appreciation_total REAL, depreciation_value REAL,
  depreciation_schedule TEXT, asset_life INTEGER, accumulated_depr REAL, net_book_value REAL,
  in_latest_upload INTEGER DEFAULT 1, first_period TEXT, last_period TEXT);
CREATE INDEX IF NOT EXISTS ix_assets_branch ON assets(branch);
CREATE TABLE IF NOT EXISTS uploads(
  id INTEGER PRIMARY KEY, kind TEXT, period TEXT, filename TEXT, uploaded_by TEXT, uploaded_at TEXT,
  status TEXT, n_rows INTEGER, n_new INTEGER, n_changed INTEGER, n_auto INTEGER, n_missing INTEGER,
  n_branch INTEGER, reviewed_at TEXT, meta_json TEXT);
CREATE TABLE IF NOT EXISTS staged_assets(
  id INTEGER PRIMARY KEY, upload_id INTEGER, asset_no INTEGER, change_type TEXT, data_json TEXT,
  diff_json TEXT, decision TEXT, decided_by TEXT, decided_at TEXT);
CREATE INDEX IF NOT EXISTS ix_sa_upload ON staged_assets(upload_id);
CREATE TABLE IF NOT EXISTS staged_branches(
  id INTEGER PRIMARY KEY, upload_id INTEGER, code INTEGER, text_code TEXT, change_type TEXT,
  old_name TEXT, new_name TEXT, assets_using INTEGER, decision TEXT, decided_by TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS cycles(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE, status TEXT, created_at TEXT, created_by TEXT,
  closed_at TEXT, scope_json TEXT, last_export TEXT);
CREATE TABLE IF NOT EXISTS scans(
  id INTEGER PRIMARY KEY, cycle_id INTEGER, scan_uid TEXT, auditor TEXT, auditor_name TEXT,
  asset_no INTEGER, found INTEGER, in_register INTEGER, location TEXT, condition TEXT, remarks TEXT,
  method TEXT, scanned_at TEXT, superseded INTEGER DEFAULT 0, imported_at TEXT, import_file TEXT,
  dup_state TEXT, UNIQUE(cycle_id, scan_uid));
CREATE INDEX IF NOT EXISTS ix_scans_cycle_asset ON scans(cycle_id, asset_no);
CREATE TABLE IF NOT EXISTS scan_imports(
  id INTEGER PRIMARY KEY, cycle_id INTEGER, filename TEXT, auditor TEXT, imported_by TEXT,
  imported_at TEXT, n_new INTEGER, n_updated INTEGER, n_skipped INTEGER);
CREATE TABLE IF NOT EXISTS activity(
  id INTEGER PRIMARY KEY, ts TEXT, user TEXT, action TEXT, detail TEXT);
"""


class DB:
    def __init__(self, path):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def q(self, sql, args=()):
        return self.conn.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self.conn.execute(sql, args).fetchone()

    def ex(self, sql, args=()):
        cur = self.conn.execute(sql, args)
        return cur

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    # settings
    def get_setting(self, key, default=None):
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        if r is None:
            return default
        try:
            return json.loads(r["value"])
        except Exception:
            return default

    def set_setting(self, key, value):
        self.ex("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, json.dumps(value)))
        self.commit()

    def approval_fields(self):
        return self.get_setting("approval_fields", DEFAULT_APPROVAL_FIELDS)

    def conditions(self):
        return self.get_setting("conditions", DEFAULT_CONDITIONS)

    def scope_statuses(self):
        return self.get_setting("scope_statuses", DEFAULT_SCOPE)

    # activity
    def log(self, user, action, detail=""):
        self.ex("INSERT INTO activity(ts,user,action,detail) VALUES(?,?,?,?)", (now_iso(), user or "", action, detail))
        self.commit()

    # users
    def user_count(self):
        return self.one("SELECT COUNT(*) c FROM users")["c"]

    def add_user(self, username, full_name, role, password):
        username = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9._-]{2,30}", username):
            raise UserError("The username must be 2 to 30 characters: letters, numbers, dot, dash or underscore (no spaces).")
        if len(password) < 6:
            raise UserError("The password must be at least 6 characters.")
        if self.one("SELECT 1 FROM users WHERE username=?", (username,)):
            raise UserError(f"The username '{username}' is already in use.")
        salt, h = hash_password(password)
        self.ex("INSERT INTO users(username,full_name,role,salt,hash,active,created_at) VALUES(?,?,?,?,?,1,?)",
                (username, full_name.strip() or username, role, salt, h, now_iso()))
        self.commit()

    def set_password(self, username, password):
        if len(password) < 6:
            raise UserError("The password must be at least 6 characters.")
        salt, h = hash_password(password)
        self.ex("UPDATE users SET salt=?, hash=? WHERE username=?", (salt, h, username))
        self.commit()

    def authenticate(self, username, password):
        r = self.one("SELECT * FROM users WHERE username=?", (username.strip().lower(),))
        if not r or not check_password(password, r["salt"], r["hash"]):
            return None
        return dict(r)

    # branches
    def branch_names(self):
        return {r["code"]: r["name"] for r in self.q("SELECT code,name FROM branches")}

    def branch_label(self, code, names=None):
        names = names if names is not None else self.branch_names()
        if code is None:
            return ""
        return names.get(code) or f"Unmapped ({code})"


# ----------------------------------------------------------------------------
# Upload processing: register
# ----------------------------------------------------------------------------
def pending_upload(db):
    return db.one("SELECT * FROM uploads WHERE status='PENDING' ORDER BY id DESC LIMIT 1")


def register_counts(db):
    n = db.one("SELECT COUNT(*) c FROM assets")["c"]
    pend = db.one("SELECT COUNT(*) c FROM staged_assets s JOIN uploads u ON u.id=s.upload_id "
                  "WHERE u.status='PENDING' AND s.change_type IN ('NEW','CHANGED') AND s.decision IS NULL")["c"]
    last = db.one("SELECT * FROM uploads WHERE kind='REGISTER' AND status!='DISCARDED' ORDER BY id DESC LIMIT 1")
    return n, pend, last


def branch_counts(db):
    n = db.one("SELECT COUNT(*) c FROM branches")["c"]
    pend = db.one("SELECT COUNT(*) c FROM staged_branches s JOIN uploads u ON u.id=s.upload_id "
                  "WHERE u.status='PENDING' AND s.decision IS NULL")["c"]
    last = db.one("SELECT * FROM uploads WHERE kind='BRANCH' AND status!='DISCARDED' ORDER BY id DESC LIMIT 1")
    return n, pend, last


def unmapped_branch_codes(db, parsed_assets):
    names = db.branch_names()
    codes = sorted({a["branch"] for a in parsed_assets if a["branch"] is not None and a["branch"] not in names})
    return codes


def period_uploaded_before(db, period):
    return db.one("SELECT * FROM uploads WHERE kind='REGISTER' AND period=? AND status!='DISCARDED' "
                  "ORDER BY id DESC LIMIT 1", (period,))


def stage_register_upload(db, parsed, filename, period, user):
    """Compare a parsed register to the current register and stage NEW / CHANGED assets.
    Valuation roll-forward fields (and any field not marked as needing approval) refresh automatically."""
    approval = set(db.approval_fields())
    existing = {r["asset_no"]: dict(r) for r in db.q("SELECT * FROM assets")}
    new_nos = set()
    n_new = n_changed = n_auto = 0
    cur = db.ex("INSERT INTO uploads(kind,period,filename,uploaded_by,uploaded_at,status,n_rows) "
                "VALUES('REGISTER',?,?,?,?,'PENDING',?)", (period, os.path.basename(filename), user, now_iso(),
                                                          len(parsed["assets"])))
    uid = cur.lastrowid
    flag_changes = []
    for rec in parsed["assets"]:
        no = rec["asset_no"]
        new_nos.add(no)
        old = existing.get(no)
        if old is None:
            db.ex("INSERT INTO staged_assets(upload_id,asset_no,change_type,data_json) VALUES(?,?,'NEW',?)",
                  (uid, no, json.dumps(rec)))
            n_new += 1
            continue
        ctrl, auto = [], []
        for k in FIELD_KEYS:
            if k == "asset_no":
                continue
            if not values_equal(FIELD_KIND[k], old.get(k), rec.get(k)):
                (ctrl if k in approval else auto).append([k, old.get(k), rec.get(k)])
        if auto:
            sets = ", ".join(f"{k}=?" for k, _, _ in auto)
            db.ex(f"UPDATE assets SET {sets}, last_period=? WHERE asset_no=?",
                  [v for _, _, v in auto] + [period, no])
            db.ex("INSERT INTO staged_assets(upload_id,asset_no,change_type,diff_json,decision) "
                  "VALUES(?,?,'AUTO',?,'AUTO')", (uid, no, json.dumps(auto)))
            n_auto += 1
        if ctrl:
            db.ex("INSERT INTO staged_assets(upload_id,asset_no,change_type,data_json,diff_json) "
                  "VALUES(?,?,'CHANGED',?,?)", (uid, no, json.dumps(rec), json.dumps(ctrl)))
            n_changed += 1
        if old.get("in_latest_upload") != 1:
            flag_changes.append([no, old.get("in_latest_upload")])
            db.ex("UPDATE assets SET in_latest_upload=1 WHERE asset_no=?", (no,))
    # assets missing from the new file are kept and flagged
    n_missing = 0
    for no, old in existing.items():
        if no not in new_nos and old.get("in_latest_upload") != 0:
            flag_changes.append([no, old.get("in_latest_upload")])
            db.ex("UPDATE assets SET in_latest_upload=0 WHERE asset_no=?", (no,))
            n_missing += 1
        elif no not in new_nos:
            n_missing += 1
    status = "PENDING" if (n_new or n_changed) else "REVIEWED"
    db.ex("UPDATE uploads SET n_new=?,n_changed=?,n_auto=?,n_missing=?,status=?,meta_json=?,reviewed_at=? WHERE id=?",
          (n_new, n_changed, n_auto, n_missing, status, json.dumps({"flag_changes": flag_changes}),
           now_iso() if status == "REVIEWED" else None, uid))
    db.commit()
    db.log(user, "Register uploaded", f"{os.path.basename(filename)} for {period_label(period)}: "
           f"{n_new} new, {n_changed} changed, {n_auto} refreshed automatically, {n_missing} not in this upload")
    return uid


def stage_branch_upload(db, parsed, filename, user):
    current = {r["code"]: dict(r) for r in db.q("SELECT * FROM branches")}
    usage = {r["branch"]: r["c"] for r in db.q("SELECT branch, COUNT(*) c FROM assets GROUP BY branch")}
    cur = db.ex("INSERT INTO uploads(kind,period,filename,uploaded_by,uploaded_at,status,n_rows) "
                "VALUES('BRANCH',NULL,?,?,?,'PENDING',?)", (os.path.basename(filename), user, now_iso(), len(parsed)))
    uid = cur.lastrowid
    seen = set()
    n = 0
    for b in parsed:
        seen.add(b["code"])
        old = current.get(b["code"])
        if old is None:
            ct, oname = "NEW", None
        elif old["name"] != b["name"] or (old["text_code"] or "") != b["text_code"]:
            ct, oname = "CHANGED", old["name"]
        else:
            continue
        db.ex("INSERT INTO staged_branches(upload_id,code,text_code,change_type,old_name,new_name,assets_using) "
              "VALUES(?,?,?,?,?,?,?)", (uid, b["code"], b["text_code"], ct, oname, b["name"], usage.get(b["code"], 0)))
        n += 1
    for code, old in current.items():
        if code not in seen:
            db.ex("INSERT INTO staged_branches(upload_id,code,text_code,change_type,old_name,new_name,assets_using) "
                  "VALUES(?,?,?,'REMOVED',?,NULL,?)", (uid, code, old["text_code"], old["name"], usage.get(code, 0)))
            n += 1
    status = "PENDING" if n else "REVIEWED"
    db.ex("UPDATE uploads SET n_branch=?, status=?, reviewed_at=? WHERE id=?",
          (n, status, now_iso() if status == "REVIEWED" else None, uid))
    db.commit()
    db.log(user, "Branch mapping uploaded", f"{os.path.basename(filename)}: {n} difference(s) staged")
    return uid


def discard_upload(db, upload_id, user):
    u = db.one("SELECT * FROM uploads WHERE id=?", (upload_id,))
    if not u or u["status"] != "PENDING":
        raise UserError("There is no unreviewed upload to discard.")
    # undo automatic refreshes made by this upload
    for r in db.q("SELECT * FROM staged_assets WHERE upload_id=? AND change_type='AUTO'", (upload_id,)):
        for k, old, new in json.loads(r["diff_json"]):
            cur = db.one(f"SELECT {k} v FROM assets WHERE asset_no=?", (r["asset_no"],))
            if cur is not None and values_equal(FIELD_KIND[k], cur["v"], new):
                db.ex(f"UPDATE assets SET {k}=? WHERE asset_no=?", (old, r["asset_no"]))
    meta = json.loads(u["meta_json"] or "{}")
    for no, oldflag in meta.get("flag_changes", []):
        db.ex("UPDATE assets SET in_latest_upload=? WHERE asset_no=?", (oldflag if oldflag is not None else 1, no))
    db.ex("DELETE FROM staged_assets WHERE upload_id=?", (upload_id,))
    db.ex("DELETE FROM staged_branches WHERE upload_id=?", (upload_id,))
    db.ex("UPDATE uploads SET status='DISCARDED', reviewed_at=? WHERE id=?", (now_iso(), upload_id))
    db.commit()
    db.log(user, "Upload discarded", f"{u['kind']} upload '{u['filename']}' was discarded without review")


def _finish_if_done(db, upload_id):
    a = db.one("SELECT COUNT(*) c FROM staged_assets WHERE upload_id=? AND change_type IN ('NEW','CHANGED') "
               "AND decision IS NULL", (upload_id,))["c"]
    b = db.one("SELECT COUNT(*) c FROM staged_branches WHERE upload_id=? AND decision IS NULL", (upload_id,))["c"]
    if a == 0 and b == 0:
        db.ex("UPDATE uploads SET status='REVIEWED', reviewed_at=? WHERE id=? AND status='PENDING'",
              (now_iso(), upload_id))


def decide_assets(db, staged_ids, approve, user):
    if not staged_ids:
        return 0
    when = now_iso()
    n = 0
    uploads = set()
    for sid in staged_ids:
        r = db.one("SELECT s.*, u.period FROM staged_assets s JOIN uploads u ON u.id=s.upload_id WHERE s.id=?", (sid,))
        if not r or r["decision"] is not None or r["change_type"] not in ("NEW", "CHANGED"):
            continue
        if approve:
            if r["change_type"] == "NEW":
                rec = json.loads(r["data_json"])
                cols = FIELD_KEYS + ["in_latest_upload", "first_period", "last_period"]
                vals = [rec.get(k) for k in FIELD_KEYS] + [1, r["period"], r["period"]]
                db.ex(f"INSERT OR REPLACE INTO assets({','.join(cols)}) VALUES({','.join('?' * len(cols))})", vals)
            else:
                diff = json.loads(r["diff_json"])
                sets = ", ".join(f"{k}=?" for k, _, _ in diff)
                db.ex(f"UPDATE assets SET {sets}, last_period=? WHERE asset_no=?",
                      [v for _, _, v in diff] + [r["period"], r["asset_no"]])
        db.ex("UPDATE staged_assets SET decision=?, decided_by=?, decided_at=? WHERE id=?",
              ("APPROVED" if approve else "REJECTED", user, when, sid))
        uploads.add(r["upload_id"])
        n += 1
    for uid in uploads:
        _finish_if_done(db, uid)
    db.commit()
    db.log(user, "Assets approved" if approve else "Assets rejected", f"{n} asset change(s) {'approved' if approve else 'rejected'}")
    return n


def decide_branches(db, staged_ids, approve, user):
    when = now_iso()
    n = 0
    uploads = set()
    for sid in staged_ids:
        r = db.one("SELECT * FROM staged_branches WHERE id=?", (sid,))
        if not r or r["decision"] is not None:
            continue
        if approve:
            if r["change_type"] == "REMOVED":
                db.ex("DELETE FROM branches WHERE code=?", (r["code"],))
            else:
                db.ex("INSERT OR REPLACE INTO branches(code,text_code,name) VALUES(?,?,?)",
                      (r["code"], r["text_code"], r["new_name"]))
        db.ex("UPDATE staged_branches SET decision=?, decided_by=?, decided_at=? WHERE id=?",
              ("APPROVED" if approve else "REJECTED", user, when, sid))
        uploads.add(r["upload_id"])
        n += 1
    for uid in uploads:
        _finish_if_done(db, uid)
    db.commit()
    db.log(user, "Branch changes approved" if approve else "Branch changes rejected", f"{n} branch change(s)")
    return n


def clear_register_data(db, user):
    if db.one("SELECT COUNT(*) c FROM scans")["c"] > 0:
        raise UserError("Audit scans already exist, so the register cannot be cleared. "
                        "Clearing it would break the audit results.")
    for t in ("assets", "branches", "staged_assets", "staged_branches", "uploads"):
        db.ex(f"DELETE FROM {t}")
    db.commit()
    db.log(user, "Register data cleared", "Register, branch mapping and upload history were removed")


# ----------------------------------------------------------------------------
# Audit cycles, packages, scan import
# ----------------------------------------------------------------------------
def create_cycle(db, name, user):
    name = name.strip()
    if not name:
        raise UserError("Please type a name for the audit cycle, for example 'FY2026 Audit'.")
    if db.one("SELECT 1 FROM cycles WHERE name=?", (name,)):
        raise UserError(f"There is already a cycle called '{name}'.")
    cur = db.ex("INSERT INTO cycles(name,status,created_at,created_by,scope_json) VALUES(?, 'OPEN', ?, ?, ?)",
                (name, now_iso(), user, json.dumps(db.scope_statuses())))
    db.commit()
    db.log(user, "Cycle created", f"{name} (scope: {', '.join(db.scope_statuses())})")
    return cur.lastrowid


def cycle_scope(cyc):
    try:
        return json.loads(cyc["scope_json"]) or DEFAULT_SCOPE
    except Exception:
        return DEFAULT_SCOPE


def set_cycle_status(db, cycle_id, status, user):
    c = db.one("SELECT * FROM cycles WHERE id=?", (cycle_id,))
    db.ex("UPDATE cycles SET status=?, closed_at=? WHERE id=?",
          (status, now_iso() if status == "CLOSED" else None, cycle_id))
    db.commit()
    db.log(user, "Cycle closed" if status == "CLOSED" else "Cycle re-opened", c["name"])


def last_audit_map(db):
    """asset_no -> latest counted scan (any cycle)."""
    out = {}
    for r in db.q("SELECT asset_no, scanned_at, found, auditor_name, auditor, cycle_id FROM scans "
                  "WHERE superseded=0 AND (dup_state IS NULL OR dup_state='COUNTED') ORDER BY scanned_at"):
        out[r["asset_no"]] = dict(r)
    return out


def build_package(db, cycle_id, user):
    cyc = db.one("SELECT * FROM cycles WHERE id=?", (cycle_id,))
    if not cyc:
        raise UserError("Please select an audit cycle first.")
    if db.one("SELECT COUNT(*) c FROM assets")["c"] == 0:
        raise UserError("The register is empty. Upload and approve the register first.")
    scope = [s.lower() for s in cycle_scope(cyc)]
    names = db.branch_names()
    last = last_audit_map(db)
    assets = []
    locations = set()
    for r in db.q("SELECT * FROM assets ORDER BY asset_no"):
        insc = 1 if (r["status"] or "").lower() in scope else 0
        la = last.get(r["asset_no"])
        loc = r["location"] or ""
        if insc and loc:
            locations.add(loc)
        assets.append({"n": r["asset_no"], "d": r["description"] or "", "l": loc, "s": r["status"] or "",
                       "b": db.branch_label(r["branch"], names), "dp": r["department_desc"] or "",
                       "sn": r["serial_number"] or "", "in": insc,
                       "la": (la["scanned_at"][:10] if la else ""), "lr": (("F" if la["found"] else "N") if la else "")})
    auditors = []
    for u in db.q("SELECT * FROM users WHERE role='auditor' AND active=1 ORDER BY username"):
        auditors.append({"u": u["username"], "name": u["full_name"], "salt": u["salt"], "iter": PBKDF2_ITER, "hash": u["hash"]})
    if not auditors:
        raise UserError("There are no active auditor accounts. Add at least one on the Users page first.")
    pkg = {"format": PKG_FORMAT, "package_id": uuid.uuid4().hex, "cycle_id": cycle_id, "cycle_name": cyc["name"],
           "generated": now_iso(), "generated_by": user, "scope": cycle_scope(cyc), "conditions": db.conditions(),
           "locations": sorted(locations, key=str.casefold), "auditors": auditors, "assets": assets}
    return pkg


def mark_exported(db, cycle_id, user, path, n_assets, n_auditors):
    db.ex("UPDATE cycles SET last_export=? WHERE id=?", (now_iso(), cycle_id))
    db.commit()
    c = db.one("SELECT name FROM cycles WHERE id=?", (cycle_id,))
    db.log(user, "Phone package exported", f"{c['name']}: {n_assets} assets, {n_auditors} auditor(s) -> {os.path.basename(path)}")


def recompute_dups(db, cycle_id, asset_nos=None):
    rows = db.q("SELECT id, asset_no, auditor, scanned_at, dup_state FROM scans WHERE cycle_id=? AND superseded=0", (cycle_id,))
    groups = defaultdict(list)
    for r in rows:
        if asset_nos is None or r["asset_no"] in asset_nos:
            groups[r["asset_no"]].append(r)
    for no, lst in groups.items():
        auditors = {r["auditor"] for r in lst}
        if len(auditors) <= 1:
            for r in lst:
                if r["dup_state"] is not None:
                    db.ex("UPDATE scans SET dup_state=NULL WHERE id=?", (r["id"],))
            continue
        counted = [r for r in lst if r["dup_state"] == "COUNTED"]
        unresolved = [r for r in lst if r["dup_state"] is None or r["dup_state"] == "PENDING"]
        if len(counted) == 1 and not unresolved:
            continue  # already resolved by the administrator
        for r in lst:
            db.ex("UPDATE scans SET dup_state='PENDING' WHERE id=?", (r["id"],))
    db.commit()


def resolve_duplicate(db, scan_id, user):
    s = db.one("SELECT * FROM scans WHERE id=?", (scan_id,))
    if not s or s["superseded"]:
        raise UserError("Please select a duplicate scan to count.")
    db.ex("UPDATE scans SET dup_state='EXCLUDED' WHERE cycle_id=? AND asset_no=? AND superseded=0",
          (s["cycle_id"], s["asset_no"]))
    db.ex("UPDATE scans SET dup_state='COUNTED' WHERE id=?", (scan_id,))
    db.commit()
    db.log(user, "Duplicate resolved", f"Asset {s['asset_no']}: counted the scan by {s['auditor_name'] or s['auditor']}")


def import_results_file(db, path, user, expected_cycle_id=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        raise UserError(f"'{os.path.basename(path)}' is not a valid results file. Please use the file exported "
                        "from the phone page (Results tab).")
    if not isinstance(data, dict) or data.get("format") != RES_FORMAT or "scans" not in data:
        raise UserError(f"'{os.path.basename(path)}' is not an audit results file from the phone page.")
    cyc = db.one("SELECT * FROM cycles WHERE id=?", (data.get("cycle_id"),))
    if not cyc or cyc["name"] != data.get("cycle_name"):
        raise UserError(f"'{os.path.basename(path)}' belongs to the cycle '{data.get('cycle_name')}', "
                        "which does not exist in this desktop database.")
    if expected_cycle_id is not None and cyc["id"] != expected_cycle_id:
        raise UserError(f"'{os.path.basename(path)}' belongs to the cycle '{cyc['name']}', not the cycle you selected.")
    if cyc["status"] != "OPEN":
        raise UserError(f"The cycle '{cyc['name']}' is closed. Re-open it before importing scans.")
    auditor = str(data.get("auditor", "")).strip().lower()
    urow = db.one("SELECT * FROM users WHERE username=? AND role='auditor'", (auditor,))
    if not urow:
        raise UserError(f"The auditor '{auditor}' in this file has no account on this desktop.")
    n_new = n_upd = n_skip = 0
    touched = set()
    when = now_iso()
    for s in data["scans"]:
        try:
            no = int(s["asset_no"])
            uid = str(s["uid"])
            found = 1 if s.get("found") else 0
        except Exception:
            n_skip += 1
            continue
        reg = db.one("SELECT 1 FROM assets WHERE asset_no=?", (no,)) is not None
        ex = db.one("SELECT id, superseded FROM scans WHERE cycle_id=? AND scan_uid=?", (cyc["id"], uid))
        sup = 1 if s.get("superseded") else 0
        if ex:
            if sup and not ex["superseded"]:
                db.ex("UPDATE scans SET superseded=1, dup_state=NULL WHERE id=?", (ex["id"],))
                n_upd += 1
                touched.add(no)
            else:
                n_skip += 1
            continue
        db.ex("INSERT INTO scans(cycle_id,scan_uid,auditor,auditor_name,asset_no,found,in_register,location,condition,"
              "remarks,method,scanned_at,superseded,imported_at,import_file) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (cyc["id"], uid, auditor, urow["full_name"], no, found, 1 if reg else 0, str(s.get("location", "")),
               str(s.get("condition", "")), str(s.get("remarks", "")), "camera" if s.get("method") == "camera" else "typed",
               str(s.get("scanned_at", when)).replace("T", " ")[:19], sup, when, os.path.basename(path)))
        n_new += 1
        touched.add(no)
    # one active scan per auditor per asset: the latest wins
    for no in touched:
        rows = db.q("SELECT id, scanned_at FROM scans WHERE cycle_id=? AND asset_no=? AND auditor=? AND superseded=0 "
                    "ORDER BY scanned_at, id", (cyc["id"], no, auditor))
        for r in rows[:-1]:
            db.ex("UPDATE scans SET superseded=1, dup_state=NULL WHERE id=?", (r["id"],))
    db.ex("INSERT INTO scan_imports(cycle_id,filename,auditor,imported_by,imported_at,n_new,n_updated,n_skipped) "
          "VALUES(?,?,?,?,?,?,?,?)", (cyc["id"], os.path.basename(path), auditor, user, when, n_new, n_upd, n_skip))
    db.commit()
    recompute_dups(db, cyc["id"], touched)
    db.log(user, "Scans imported", f"{os.path.basename(path)} ({urow['full_name']}, cycle {cyc['name']}): "
           f"{n_new} new, {n_upd} updated, {n_skip} already imported")
    return {"cycle": cyc["name"], "auditor": urow["full_name"], "new": n_new, "updated": n_upd, "skipped": n_skip}


# ----------------------------------------------------------------------------
# Cycle statistics
# ----------------------------------------------------------------------------
def norm_loc(s):
    return re.sub(r"\s+", " ", (s or "").strip()).casefold()


class CycleStats:
    """Everything the dashboard, exceptions and reports need for one audit cycle."""

    def __init__(self, db, cycle_id):
        self.db = db
        self.cycle = dict(db.one("SELECT * FROM cycles WHERE id=?", (cycle_id,)))
        self.scope = [s.lower() for s in cycle_scope(self.cycle)]
        self.names = db.branch_names()
        self.assets = {r["asset_no"]: dict(r) for r in db.q("SELECT * FROM assets")}
        scans = [dict(r) for r in db.q("SELECT * FROM scans WHERE cycle_id=? AND superseded=0 ORDER BY scanned_at, id", (cycle_id,))]
        self.all_scans = scans
        self.eff = {}
        self.pending = defaultdict(list)
        for s in scans:
            if s["dup_state"] == "PENDING":
                self.pending[s["asset_no"]].append(s)
            elif s["dup_state"] in (None, "COUNTED"):
                self.eff[s["asset_no"]] = s
        self.in_scope = [a for a in self.assets.values() if (a["status"] or "").lower() in self.scope]
        self._build()

    def bname(self, code):
        return self.db.branch_label(code, self.names)

    def state(self, no):
        if no in self.pending:
            return "NEEDS_REVIEW"
        s = self.eff.get(no)
        if s is None:
            return "NOT_AUDITED"
        return "FOUND" if s["found"] else "NOT_FOUND"

    def _scan_row(self, s):
        a = self.assets.get(s["asset_no"])
        return {"asset_no": s["asset_no"], "description": a["description"] if a else "(not in register)",
                "branch": self.bname(a["branch"]) if a else "", "status": a["status"] if a else "",
                "reg_location": a["location"] if a else "", "location": s["location"], "condition": s["condition"],
                "remarks": s["remarks"], "auditor": s["auditor_name"] or s["auditor"], "scanned_at": s["scanned_at"],
                "method": s["method"], "result": "Found" if s["found"] else "Not found", "scan_id": s["id"],
                "dup_state": s["dup_state"] or ""}

    def _build(self):
        k = defaultdict(int)
        k["in_scope"] = len(self.in_scope)
        prog = {}
        for a in self.in_scope:
            st = self.state(a["asset_no"])
            bn = self.bname(a["branch"])
            p = prog.setdefault(bn, {"branch": bn, "in_scope": 0, "found": 0, "not_found": 0, "needs_review": 0, "not_audited": 0})
            p["in_scope"] += 1
            key = st.lower()
            p[key] += 1
            k[key] += 1
        k["audited"] = k["found"] + k["not_found"]
        k["pct"] = (100.0 * k["audited"] / k["in_scope"]) if k["in_scope"] else 0.0
        for p in prog.values():
            p["audited"] = p["found"] + p["not_found"]
            p["pct"] = (100.0 * p["audited"] / p["in_scope"]) if p["in_scope"] else 0.0
        self.progress = sorted(prog.values(), key=lambda x: x["branch"].casefold())
        not_reg, locdiff, soldfound, notfound = [], [], [], []
        for no, s in self.eff.items():
            a = self.assets.get(no)
            if a is None:
                not_reg.append(self._scan_row(s))
                continue
            if not s["found"]:
                notfound.append(self._scan_row(s))
                continue
            if (a["status"] or "").lower() in ("sold", "disposed"):
                soldfound.append(self._scan_row(s))
            if norm_loc(a["location"]) and norm_loc(s["location"]) != norm_loc(a["location"]):
                locdiff.append(self._scan_row(s))
        dups = []
        for no, lst in self.pending.items():
            for s in lst:
                dups.append(self._scan_row(s))
        dups.sort(key=lambda r: (r["asset_no"], r["scanned_at"]))
        self.exc = {"not_in_register": sorted(not_reg, key=lambda r: r["asset_no"]),
                    "location": sorted(locdiff, key=lambda r: r["asset_no"]),
                    "not_found": sorted(notfound, key=lambda r: r["asset_no"]),
                    "sold_found": sorted(soldfound, key=lambda r: r["asset_no"]), "duplicates": dups}
        k["not_in_register"] = len(not_reg)
        k["location_diff"] = len(locdiff)
        k["sold_found"] = len(soldfound)
        k["duplicates"] = len(self.pending)
        self.kpi = dict(k)
        for key in ("found", "not_found", "needs_review", "not_audited"):
            self.kpi.setdefault(key, 0)

    def result_rows(self):
        """One row per in-scope asset with its audit result."""
        out = []
        label = {"FOUND": "Found", "NOT_FOUND": "Not found", "NEEDS_REVIEW": "Needs review (duplicate)", "NOT_AUDITED": "Not yet audited"}
        for a in sorted(self.in_scope, key=lambda x: x["asset_no"]):
            st = self.state(a["asset_no"])
            s = self.eff.get(a["asset_no"])
            out.append({"asset_no": a["asset_no"], "description": a["description"], "branch": self.bname(a["branch"]),
                        "status": a["status"], "reg_location": a["location"], "result": label[st],
                        "location": s["location"] if s else "", "condition": s["condition"] if s else "",
                        "remarks": s["remarks"] if s else "", "auditor": (s["auditor_name"] or s["auditor"]) if s else "",
                        "scanned_at": s["scanned_at"] if s else "", "method": s["method"] if s else "", "state": st})
        return out

# ----------------------------------------------------------------------------
# Reports: Excel and PDF
# ----------------------------------------------------------------------------
def _style_sheet(ws, headers, rows, widths=None):
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    hfill = PatternFill("solid", fgColor="0B1F3A")
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF", name="Trebuchet MS")
        c.fill = hfill
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = Font(name="Trebuchet MS", size=10)
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    for i, h in enumerate(headers, 1):
        w = (widths or {}).get(h)
        if not w:
            sample = [len(str(r[i - 1])) for r in rows[:300] if i - 1 < len(r) and r[i - 1] is not None]
            w = min(max([len(h)] + sample) + 2, 50)
        ws.column_dimensions[get_column_letter(i)].width = w


def export_audit_excel(db, cycle_id, path, prepared_by):
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    st = CycleStats(db, cycle_id)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Summary"
    k = st.kpi
    info = [("Fixed Asset Audit report", ""), ("Cycle", st.cycle["name"]), ("Status", st.cycle["status"]),
            ("Report date", today_iso()), ("Prepared by", prepared_by),
            ("Scope (asset statuses)", ", ".join(cycle_scope(st.cycle))), ("", ""),
            ("Assets in scope", k["in_scope"]), ("Found", k["found"]), ("Not found", k["not_found"]),
            ("Needs review (duplicate scans)", k["needs_review"]), ("Not yet audited", k["not_audited"]),
            ("% audited", round(k["pct"], 1)), ("Scanned but not in register", k["not_in_register"]),
            ("Location differences", k["location_diff"]), ("Sold / disposed found on site", k["sold_found"]),
            ("Duplicate assets pending", k["duplicates"]), ("", ""), (CREDIT, "")]
    for r in info:
        ws.append(list(r))
    ws["A1"].font = Font(bold=True, size=16, name="Trebuchet MS", color="0B1F3A")
    for r in range(2, len(info) + 1):
        ws.cell(r, 1).font = Font(bold=True, name="Trebuchet MS")
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 30
    start = len(info) + 3
    ws.cell(start - 1, 1, "Progress by branch").font = Font(bold=True, size=12, name="Trebuchet MS")
    hdr = ["Branch", "In scope", "Found", "Not found", "Needs review", "Not yet audited", "% audited"]
    for j, h in enumerate(hdr, 1):
        c = ws.cell(start, j, h)
        c.font = Font(bold=True, color="FFFFFF", name="Trebuchet MS")
        c.fill = PatternFill("solid", fgColor="0B1F3A")
    for i, p in enumerate(st.progress, 1):
        for j, v in enumerate([p["branch"], p["in_scope"], p["found"], p["not_found"], p["needs_review"],
                               p["not_audited"], round(p["pct"], 1)], 1):
            ws.cell(start + i, j, v)
    for col in "CDEFG":
        ws.column_dimensions[col].width = 16

    res = st.result_rows()
    ws = wb.create_sheet("Audit Results")
    _style_sheet(ws, ["Asset", "Description", "Branch", "Status", "Register location", "Result", "Confirmed location",
                      "Condition", "Remarks", "Auditor", "Scanned at", "Entry method"],
                 [[r["asset_no"], r["description"], r["branch"], r["status"], r["reg_location"], r["result"],
                   r["location"], r["condition"], r["remarks"], r["auditor"], r["scanned_at"], r["method"]] for r in res])
    ws = wb.create_sheet("Not Yet Audited")
    _style_sheet(ws, ["Asset", "Description", "Branch", "Status", "Register location"],
                 [[r["asset_no"], r["description"], r["branch"], r["status"], r["reg_location"]] for r in res if r["state"] == "NOT_AUDITED"])
    scan_hdr = ["Asset", "Description", "Branch", "Register status", "Register location", "Confirmed location",
                "Condition", "Remarks", "Auditor", "Scanned at", "Entry method"]

    def scan_rows(lst):
        return [[r["asset_no"], r["description"], r["branch"], r["status"], r["reg_location"], r["location"],
                 r["condition"], r["remarks"], r["auditor"], r["scanned_at"], r["method"]] for r in lst]
    for title, key in (("Not Found", "not_found"), ("Location Differences", "location"),
                       ("Not In Register", "not_in_register"), ("Sold-Disposed Found", "sold_found")):
        ws = wb.create_sheet(title)
        _style_sheet(ws, scan_hdr, scan_rows(st.exc[key]))
    ws = wb.create_sheet("Duplicate Scans")
    _style_sheet(ws, ["Asset", "Description", "Auditor", "Result", "Confirmed location", "Condition", "Remarks",
                      "Scanned at", "Entry method", "Duplicate state"],
                 [[r["asset_no"], r["description"], r["auditor"], r["result"], r["location"], r["condition"],
                   r["remarks"], r["scanned_at"], r["method"], r["dup_state"]] for r in st.exc["duplicates"]])
    ws = wb.create_sheet("Audit Trail")
    _style_sheet(ws, *trail_table(db, cycle_id))
    ws = wb.create_sheet("Admin Activity")
    _style_sheet(ws, ["When", "User", "Action", "Detail"],
                 [[r["ts"], r["user"], r["action"], r["detail"]] for r in db.q("SELECT * FROM activity ORDER BY id DESC")])
    wb.save(path)
    db.log(prepared_by, "Excel audit report created", f"{st.cycle['name']} -> {os.path.basename(path)}")


def trail_table(db, cycle_id=None):
    names = db.branch_names()
    sql = ("SELECT s.*, c.name cname, a.description adesc FROM scans s JOIN cycles c ON c.id=s.cycle_id "
           "LEFT JOIN assets a ON a.asset_no=s.asset_no")
    args = ()
    if cycle_id:
        sql += " WHERE s.cycle_id=?"
        args = (cycle_id,)
    sql += " ORDER BY s.scanned_at DESC, s.id DESC"
    hdr = ["Scanned at", "Cycle", "Asset", "Description", "Auditor", "Result", "Confirmed location", "Condition",
           "Remarks", "Entry method", "Superseded", "Duplicate state", "Imported from"]
    rows = []
    for r in db.q(sql, args):
        rows.append([r["scanned_at"], r["cname"], r["asset_no"], r["adesc"] or "(not in register)",
                     r["auditor_name"] or r["auditor"], "Found" if r["found"] else "Not found", r["location"],
                     r["condition"], r["remarks"], r["method"], "Yes" if r["superseded"] else "No",
                     r["dup_state"] or "", r["import_file"]])
    return hdr, rows


def export_register_excel(db, path, user, rows=None):
    import openpyxl
    names = db.branch_names()
    last = last_audit_map(db)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Fixed Asset Register"
    hdr = [FIELD_LABEL[k] for k in FIELD_KEYS]
    hdr[FIELD_KEYS.index("branch")] = "Branch"
    hdr += ["Branch code", "In latest upload", "Last audited", "Last audit result", "Auditor"]
    out = []
    for r in db.q("SELECT * FROM assets ORDER BY asset_no"):
        la = last.get(r["asset_no"])
        row = [r[k] for k in FIELD_KEYS]
        row[FIELD_KEYS.index("branch")] = db.branch_label(r["branch"], names)
        row += [r["branch"], "Yes" if r["in_latest_upload"] else "No", la["scanned_at"][:10] if la else "",
                ("Found" if la["found"] else "Not found") if la else "", (la["auditor_name"] or la["auditor"]) if la else ""]
        out.append(row)
    _style_sheet(ws, hdr, out)
    wb.save(path)
    db.log(user, "Register exported", f"{len(out)} assets -> {os.path.basename(path)}")


def export_table_excel(path, title, headers, rows):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title[:31]
    _style_sheet(ws, headers, rows)
    wb.save(path)


def export_audit_pdf(db, cycle_id, path, prepared_by):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
    st = CycleStats(db, cycle_id)
    k = st.kpi
    cname = st.cycle["name"]
    navy = colors.HexColor("#0B1F3A")
    title = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=22, leading=30, textColor=navy, spaceAfter=10)
    h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=13, leading=18, textColor=navy, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=14)
    small = ParagraphStyle("s", fontName="Helvetica", fontSize=7.5, leading=9.5)
    smallb = ParagraphStyle("sb", parent=small, fontName="Helvetica-Bold", textColor=colors.white)

    def P(t, s=small):
        return Paragraph(xml_escape(str(t if t is not None else "")), s)

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.drawCentredString(landscape(A4)[0] / 2, 10 * mm,
                                 f"Fixed Asset Audit - {cname} | {CREDIT} | Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(path, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=18 * mm, title=f"Fixed Asset Audit - {cname}", author=prepared_by)
    W = landscape(A4)[0] - 28 * mm
    el = [Paragraph("Fixed Asset Audit Report", title), Spacer(1, 4)]
    meta = [["Cycle", cname, "Status", st.cycle["status"]],
            ["Report date", today_iso(), "Prepared by", prepared_by],
            ["Scope", "Asset status: " + ", ".join(cycle_scope(st.cycle)), "Assets in scope", f"{k['in_scope']:,}"]]
    t = Table([[P(c, body) for c in r] for r in meta], colWidths=[W * .14, W * .36, W * .14, W * .36])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#CBD5E1")),
                           ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F8")),
                           ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EEF2F8")),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    el += [t, Spacer(1, 10)]
    tiles = [("Assets in scope", k["in_scope"], "#2563EB"), ("Found", k["found"], "#16A34A"),
             ("Not found", k["not_found"], "#DC2626"), ("Needs review", k["needs_review"], "#D97706"),
             ("Not yet audited", k["not_audited"], "#64748B"), ("% audited", f"{k['pct']:.1f}%", "#0891B2"),
             ("Not in register", k["not_in_register"], "#7C3AED"), ("Location differences", k["location_diff"], "#EA580C"),
             ("Sold/disposed found", k["sold_found"], "#BE185D"), ("Duplicates pending", k["duplicates"], "#B45309")]
    def tile(label, val, col):
        return Table([[Paragraph(f"<font color='white' size=17><b>{xml_escape(str(val if not isinstance(val, int) else format(val, ',')))}</b></font>", body)],
                      [Paragraph(f"<font color='white' size=8>{xml_escape(label)}</font>", body)]],
                     colWidths=[W / 5 - 4], style=[("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(col)),
                                                 ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)])
    grid = [[tile(*tiles[i]) for i in range(0, 5)], [tile(*tiles[i]) for i in range(5, 10)]]
    tg = Table(grid, colWidths=[W / 5] * 5)
    tg.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3)]))
    el += [Paragraph("Key figures", h2), tg]

    def data_table(headers, rows, widths, limit=250):
        shown = rows[:limit]
        data = [[Paragraph(xml_escape(h), smallb) for h in headers]] + [[P(c) for c in r] for r in shown]
        tb = Table(data, colWidths=[W * w for w in widths], repeatRows=1)
        tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), navy),
                                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                                ("GRID", (0, 0), (-1, -1), .25, colors.HexColor("#CBD5E1")),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        out = [tb]
        if len(rows) > limit:
            out.append(Paragraph(f"Showing the first {limit} of {len(rows)} rows. The full list is in the Excel audit report.", small))
        return out

    el.append(Paragraph("Progress by branch", h2))
    el += data_table(["Branch", "In scope", "Found", "Not found", "Needs review", "Not yet audited", "% audited"],
                     [[p["branch"], p["in_scope"], p["found"], p["not_found"], p["needs_review"], p["not_audited"],
                       f"{p['pct']:.1f}%"] for p in st.progress], [.28, .12, .12, .12, .12, .12, .12])
    sections = [("Not found", "not_found"), ("Location differences", "location"), ("Scanned but not in register", "not_in_register"),
                ("Sold or disposed assets found on site", "sold_found"), ("Duplicate scans pending", "duplicates")]
    for title_, key in sections:
        rows = st.exc[key]
        block = [Paragraph(f"{title_} ({len(rows)})", h2)]
        if not rows:
            block.append(Paragraph("None.", body))
            el += block
            continue
        el += block
        el += data_table(["Asset", "Description", "Branch", "Register location", "Confirmed location", "Condition", "Auditor", "Scanned at"],
                         [[r["asset_no"], r["description"], r["branch"], r["reg_location"], r["location"], r["condition"],
                           r["auditor"], r["scanned_at"]] for r in rows], [.07, .25, .10, .15, .15, .08, .10, .10])
    sign = Table([[P("Prepared by", body), P("Reviewed by", body), P("Approved by", body)],
                  [P("Name: ______________________", body), P("Name: ______________________", body), P("Name: ______________________", body)],
                  [P("Signature: ___________________", body), P("Signature: ___________________", body), P("Signature: ___________________", body)],
                  [P("Date: ______________________", body), P("Date: ______________________", body), P("Date: ______________________", body)]],
                 colWidths=[W / 3] * 3, rowHeights=[16, 28, 28, 28])
    el += [KeepTogether([Paragraph("Sign-off", h2), sign])]
    doc.build(el, onFirstPage=on_page, onLaterPages=on_page)
    db.log(prepared_by, "PDF audit report created", f"{cname} -> {os.path.basename(path)}")

# ----------------------------------------------------------------------------
# UI foundation (PyQt6)
# ----------------------------------------------------------------------------
from PyQt6.QtCore import (Qt, QAbstractTableModel, QModelIndex, QSortFilterProxyModel, QSize, QRectF, QTimer,
                          pyqtSignal)
from PyQt6.QtGui import QColor, QFont, QPainter, QBrush, QPen, QIcon, QAction
from PyQt6.QtWidgets import (QApplication, QWidget, QMainWindow, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QLabel, QPushButton, QLineEdit, QComboBox, QTableView, QHeaderView, QAbstractItemView,
                             QFrame, QStackedWidget, QTabWidget, QMessageBox, QFileDialog, QCheckBox, QListWidget,
                             QListWidgetItem, QFormLayout, QDialogButtonBox, QSplitter, QScrollArea, QToolButton,
                             QMenu, QWidgetAction, QInputDialog, QStyledItemDelegate, QSizePolicy, QStatusBar,
                             QStyle, QSpacerItem)

NAVY = "#0B1F3A"
NAVY_HOVER = "#16345E"
BLUE = "#2563EB"
BG = "#F3F6FB"

QSS = f"""
* {{ font-family: '{FONT_FAMILY}', 'Trebuchet MS', 'DejaVu Sans', sans-serif; font-size: 10pt; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#content {{ background: {BG}; }}
QWidget#sidebar {{ background: {NAVY}; }}
QLabel#brand {{ color: white; font-size: 15pt; font-weight: bold; }}
QLabel#brandSub {{ color: #8FA6C7; font-size: 8.5pt; }}
QLabel#credit {{ color: #8FA6C7; font-size: 8pt; }}
QLabel#signed {{ color: #D5E0F0; font-size: 9pt; }}
QPushButton#nav {{ background: transparent; color: #C9D6EA; border: none; text-align: left; padding: 11px 16px;
   border-radius: 8px; font-size: 10.5pt; }}
QPushButton#nav:hover {{ background: {NAVY_HOVER}; color: white; }}
QPushButton#nav:checked {{ background: {BLUE}; color: white; font-weight: bold; }}
QPushButton#signout {{ background: transparent; color: #FCA5A5; border: 1px solid #3B557D; border-radius: 8px; padding: 7px; }}
QPushButton#signout:hover {{ background: #3B1D2A; }}
QLabel#badge {{ background: #F59E0B; color: #111; border-radius: 9px; font-size: 8.5pt; font-weight: bold; padding: 1px 7px; }}
QLabel#pageTitle {{ font-size: 19pt; font-weight: bold; color: {NAVY}; }}
QLabel#pageSub {{ color: #64748B; }}
QLabel#h3 {{ font-size: 12pt; font-weight: bold; color: {NAVY}; }}
QLabel#muted {{ color: #64748B; }}
QFrame#card {{ background: white; border: 1px solid #E2E8F0; border-radius: 12px; }}
QFrame#banner {{ background: #FEF3C7; border: 1px solid #F59E0B; border-radius: 10px; }}
QFrame#note {{ background: #E8F0FE; border: 1px solid #BFD3F7; border-radius: 10px; }}
QFrame#kpi {{ border-radius: 12px; }}
QLabel#kpiVal {{ color: white; font-size: 22pt; font-weight: bold; }}
QLabel#kpiLbl {{ color: rgba(255,255,255,0.92); font-size: 9pt; }}
QPushButton {{ background: white; border: 1px solid #CBD5E1; border-radius: 8px; padding: 7px 14px; color: {NAVY}; }}
QPushButton:hover {{ background: #EEF3FB; }}
QPushButton:disabled {{ color: #9AA7BA; background: #F1F5F9; }}
QPushButton#primary {{ background: {BLUE}; color: white; border: 1px solid {BLUE}; font-weight: bold; }}
QPushButton#primary:hover {{ background: #1D4ED8; }}
QPushButton#primary:disabled {{ background: #9DB7EE; border-color: #9DB7EE; color: white; }}
QPushButton#danger {{ background: #DC2626; color: white; border: 1px solid #DC2626; font-weight: bold; }}
QPushButton#danger:hover {{ background: #B91C1C; }}
QPushButton#danger:disabled {{ background: #F0A5A5; border-color: #F0A5A5; color: white; }}
QPushButton#good {{ background: #16A34A; color: white; border: 1px solid #16A34A; font-weight: bold; }}
QPushButton#good:hover {{ background: #15803D; }}
QPushButton#good:disabled {{ background: #9BD5AE; border-color: #9BD5AE; color: white; }}
QLineEdit, QComboBox, QSpinBox {{ background: white; border: 1px solid #CBD5E1; border-radius: 8px; padding: 6px 9px; min-height: 20px; }}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {BLUE}; }}
QTableView {{ background: white; alternate-background-color: #F4F8FD; border: 1px solid #E2E8F0; border-radius: 8px;
   gridline-color: transparent; selection-background-color: #CFE0FC; selection-color: {NAVY}; }}
QTableView::item {{ padding: 3px 6px; }}
QHeaderView::section {{ background: #E8EEF7; color: {NAVY}; font-weight: bold; padding: 7px 8px; border: none;
   border-right: 1px solid #D5DEEC; }}
QTabWidget::pane {{ border: none; background: transparent; top: -1px; }}
QTabBar::tab {{ background: #E3EAF5; color: #35507A; padding: 9px 18px; margin-right: 4px; border-top-left-radius: 8px;
   border-top-right-radius: 8px; }}
QTabBar::tab:selected {{ background: white; color: {NAVY}; font-weight: bold; }}
QListWidget {{ background: white; border: 1px solid #E2E8F0; border-radius: 8px; }}
QScrollArea {{ border: none; background: transparent; }}
QStatusBar {{ background: white; color: #475569; }}
QMenu {{ background: white; border: 1px solid #CBD5E1; }}
QToolTip {{ background: {NAVY}; color: white; border: none; padding: 5px; }}
"""


@contextlib.contextmanager
def busy(window, message):
    """Busy cursor + a clear status message while a long action runs."""
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        if window is not None and hasattr(window, "statusBar"):
            window.statusBar().showMessage(message + " ... please wait")
        QApplication.processEvents()
        yield
    finally:
        QApplication.restoreOverrideCursor()
        if window is not None and hasattr(window, "statusBar"):
            window.statusBar().showMessage("Ready", 4000)


def log_error():
    try:
        with open(data_dir() / "error.log", "a", encoding="utf-8") as f:
            f.write(f"--- {now_iso()}\n{traceback.format_exc()}\n")
    except Exception:
        pass


def show_error(parent, action, exc):
    if isinstance(exc, UserError):
        QMessageBox.warning(parent, APP_NAME, str(exc))
        return
    log_error()
    msg = (f"Sorry, something went wrong while {action}.\n\nNothing has been damaged. Please try again. "
           f"If it keeps happening, send the file 'error.log' (in the FixedAssetAudit folder) to the person who supports this program.")
    if isinstance(exc, PermissionError):
        msg = f"The program could not write or read a file while {action}. Please close the file if it is open in Excel and try again."
    QMessageBox.critical(parent, APP_NAME, msg)


def guard(action):
    """Decorator for button handlers: friendly message instead of a traceback."""
    def deco(fn):
        def wrapper(self, *a, **kw):
            try:
                n = fn.__code__.co_argcount - 1
                return fn(self, *a[:n])
            except Exception as e:  # noqa
                try:
                    self.db.rollback()
                except Exception:
                    pass
                show_error(self, action, e)
        return wrapper
    return deco


def ask(parent, text, title=APP_NAME, yes="Yes", no="No"):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Question)
    y = box.addButton(yes, QMessageBox.ButtonRole.YesRole)
    box.addButton(no, QMessageBox.ButtonRole.NoRole)
    box.exec()
    return box.clickedButton() is y


def info(parent, text):
    QMessageBox.information(parent, APP_NAME, text)


# ----------------------------------------------------------------------------
# Table model with sort keys, background hook and fast search
# ----------------------------------------------------------------------------
class TableModel(QAbstractTableModel):
    def __init__(self, cols, rows=None, bg=None, parent=None):
        """cols: list of (key, title, kind) with kind in text/int/money/date/pct/bar"""
        super().__init__(parent)
        self.cols = cols
        self.rows = rows or []
        self.bg = bg
        self.blobs = []
        self._blob()

    def _blob(self):
        keys = [c[0] for c in self.cols]
        self.blobs = [" ".join(str(r.get(k, "")) for k in keys).casefold() for r in self.rows]

    def set_cols(self, cols):
        self.beginResetModel()
        self.cols = cols
        self._blob()
        self.endResetModel()

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self._blob()
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.cols)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.cols[section][1]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r = self.rows[index.row()]
        key, _, kind = self.cols[index.column()][:3]
        v = r.get(key)
        if role == Qt.ItemDataRole.DisplayRole:
            if v is None:
                return ""
            if kind == "money":
                return fmt_money(v)
            if kind == "pct":
                return f"{v:.1f}%"
            if kind == "int" and isinstance(v, (int, float)):
                return str(int(v))
            if kind == "num" and isinstance(v, (int, float)):
                return f"{int(v):,}"
            if kind == "bar":
                return ""
            return str(v)
        if role == Qt.ItemDataRole.UserRole:
            if kind in ("int", "num", "money", "pct", "bar"):
                return float(v) if isinstance(v, (int, float)) else 0.0
            return "" if v is None else str(v).casefold()
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if kind in ("int", "num", "money", "pct"):
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.BackgroundRole and self.bg:
            c = self.bg(r, key)
            if c:
                return QBrush(QColor(c))
        if role == Qt.ItemDataRole.ToolTipRole and kind == "text" and v:
            return str(v)
        return None


class Proxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = ""
        self.extra = None
        self.setSortRole(Qt.ItemDataRole.UserRole)
        self.setDynamicSortFilter(False)

    def set_text(self, t):
        self.text = t.strip().casefold()
        self.invalidateFilter()

    def set_extra(self, fn):
        self.extra = fn
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        m = self.sourceModel()
        if self.extra and not self.extra(m.rows[row]):
            return False
        if self.text:
            b = m.blobs[row]
            for tok in self.text.split():
                if tok not in b:
                    return False
        return True


class BarDelegate(QStyledItemDelegate):
    """Draws a progress bar for the 'bar' columns (value 0-100)."""

    def paint(self, painter, option, index):
        v = index.data(Qt.ItemDataRole.UserRole) or 0.0
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor("#CFE0FC"))
        r = option.rect.adjusted(8, 9, -8, -9)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#E2E8F0"))
        painter.drawRoundedRect(QRectF(r), 5, 5)
        w = r.width() * max(0.0, min(100.0, v)) / 100.0
        if w > 0:
            col = "#16A34A" if v >= 99.9 else ("#2563EB" if v >= 50 else "#F59E0B")
            painter.setBrush(QColor(col))
            painter.drawRoundedRect(QRectF(r.x(), r.y(), w, r.height()), 5, 5)
        painter.setPen(QColor("#0B1F3A"))
        painter.drawText(option.rect, int(Qt.AlignmentFlag.AlignCenter), f"{v:.0f}%")
        painter.restore()


def make_table(model, sortable=True, multi=True):
    view = QTableView()
    proxy = Proxy(view)
    proxy.setSourceModel(model)
    view.setModel(proxy)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if multi else QAbstractItemView.SelectionMode.SingleSelection)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.setWordWrap(False)
    view.setShowGrid(False)
    view.verticalHeader().setVisible(False)
    view.verticalHeader().setDefaultSectionSize(30)
    view.horizontalHeader().setHighlightSections(False)
    view.horizontalHeader().setStretchLastSection(True)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    if sortable:
        view.setSortingEnabled(True)
        view.horizontalHeader().setSortIndicatorShown(True)
        view.sortByColumn(-1, Qt.SortOrder.AscendingOrder)
    for i, c in enumerate(model.cols):
        if c[2] == "bar":
            view.setItemDelegateForColumn(i, BarDelegate(view))
    return view, proxy


def autosize(view, model, sample=150, maxw=360, minw=70):
    fm = view.fontMetrics()
    hdr_extra = 34
    for i, c in enumerate(model.cols):
        w = fm.horizontalAdvance(c[1]) + hdr_extra
        for r in model.rows[:sample]:
            v = r.get(c[0])
            if v is None:
                continue
            s = fmt_money(v) if c[2] == "money" else str(v)
            w = max(w, fm.horizontalAdvance(s) + 24)
        view.setColumnWidth(i, max(minw, min(maxw, w)))


def selected_rows(view):
    proxy = view.model()
    src = proxy.sourceModel()
    out = []
    for idx in view.selectionModel().selectedRows():
        out.append(src.rows[proxy.mapToSource(idx).row()])
    return out


def card(layout=None, margins=(16, 14, 16, 14)):
    f = QFrame()
    f.setObjectName("card")
    if layout is None:
        layout = QVBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(8)
    f.setLayout(layout)
    return f


def label(text, name=None, wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


def btn(text, kind=None, tip=None):
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def page_header(title, sub=""):
    box = QVBoxLayout()
    box.setSpacing(2)
    box.addWidget(label(title, "pageTitle"))
    if sub:
        box.addWidget(label(sub, "pageSub"))
    return box


class KpiTile(QFrame):
    def __init__(self, title, color):
        super().__init__()
        self.setObjectName("kpi")
        self.setStyleSheet(f"QFrame#kpi {{ background: {color}; border-radius: 12px; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(0)
        self.val = label("0", "kpiVal")
        self.val.setStyleSheet("background: transparent;")
        self.lbl = label(title, "kpiLbl")
        self.lbl.setStyleSheet("background: transparent;")
        lay.addWidget(self.val)
        lay.addWidget(self.lbl)
        self.setMinimumHeight(86)

    def set(self, v):
        self.val.setText(v if isinstance(v, str) else f"{v:,}")


# ----------------------------------------------------------------------------
# Dialogs
# ----------------------------------------------------------------------------
class FirstRunDialog(QDialog):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle(f"{APP_NAME} - Create administrator account")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(10)
        lay.addWidget(label("Welcome", "pageTitle"))
        lay.addWidget(label("This is the first time the program is used. Create the administrator account.", "muted", True))
        form = QFormLayout()
        self.user = QLineEdit()
        self.name = QLineEdit()
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Username", self.user)
        form.addRow("Full name", self.name)
        form.addRow("Password (6+ characters)", self.pw)
        form.addRow("Confirm password", self.pw2)
        lay.addLayout(form)
        self.err = label("", None, True)
        self.err.setStyleSheet("color:#B91C1C;")
        lay.addWidget(self.err)
        ok = btn("Create account", "primary")
        ok.clicked.connect(self.create)
        lay.addWidget(ok)
        lay.addWidget(label(CREDIT, "muted"))

    def create(self):
        try:
            if self.pw.text() != self.pw2.text():
                raise UserError("The two passwords do not match.")
            if not self.user.text().strip():
                raise UserError("Please type a username.")
            self.db.add_user(self.user.text(), self.name.text(), "admin", self.pw.text())
            self.db.log(self.user.text().strip().lower(), "Administrator account created", "")
            self.accept()
        except UserError as e:
            self.err.setText(str(e))


class LoginDialog(QDialog):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.user = None
        self.setWindowTitle(f"{APP_NAME} - Sign in")
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(10)
        lay.addWidget(label(APP_NAME, "pageTitle"))
        lay.addWidget(label("Sign in with your desktop account.", "muted"))
        form = QFormLayout()
        self.u = QLineEdit()
        self.p = QLineEdit()
        self.p.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Username", self.u)
        form.addRow("Password", self.p)
        lay.addLayout(form)
        self.err = label("", None, True)
        self.err.setStyleSheet("color:#B91C1C;")
        lay.addWidget(self.err)
        b = btn("Sign in", "primary")
        b.setDefault(True)
        b.clicked.connect(self.go)
        self.p.returnPressed.connect(self.go)
        lay.addWidget(b)
        lay.addWidget(label(CREDIT, "muted"))

    def go(self):
        u = self.db.authenticate(self.u.text(), self.p.text())
        if not u:
            self.err.setText("The username or password is not correct.")
            return
        if u["role"] == "auditor":
            self.err.setText("Auditor accounts are for the phone page only. They cannot sign in on the desktop.")
            return
        if not u["active"]:
            self.err.setText("This account has been deactivated. Please contact the administrator.")
            return
        self.user = u
        self.db.log(u["username"], "Signed in", "")
        self.accept()


class AddUserDialog(QDialog):
    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Add user")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.role = QComboBox()
        self.role.addItem("Auditor (phone page only)", "auditor")
        self.role.addItem("Staff (desktop: view and upload)", "staff")
        self.user = QLineEdit()
        self.name = QLineEdit()
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Account type", self.role)
        form.addRow("Username", self.user)
        form.addRow("Full name", self.name)
        form.addRow("Password (6+ characters)", self.pw)
        lay.addLayout(form)
        self.err = label("", None, True)
        self.err.setStyleSheet("color:#B91C1C;")
        lay.addWidget(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.go)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def go(self):
        try:
            self.db.add_user(self.user.text(), self.name.text(), self.role.currentData(), self.pw.text())
            self.accept()
        except UserError as e:
            self.err.setText(str(e))


class AssetDialog(QDialog):
    def __init__(self, parent, db, asset_no):
        super().__init__(parent)
        self.setWindowTitle(f"Asset {asset_no}")
        self.resize(820, 700)
        a = db.one("SELECT * FROM assets WHERE asset_no=?", (asset_no,))
        names = db.branch_names()
        lay = QVBoxLayout(self)
        lay.addWidget(label(f"{a['asset_no']} - {a['description']}", "h3"))
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        inner = QWidget()
        form = QFormLayout(inner)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        for k, lab, kind in FIELDS:
            v = a[k]
            if k == "branch":
                v = f"{db.branch_label(v, names)} (code {v})"
            elif kind == "money":
                v = fmt_money(v)
            elif v is None:
                v = ""
            l = QLabel(str(v))
            l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            l.setWordWrap(True)
            form.addRow(lab + ":", l)
        form.addRow("In latest upload:", QLabel("Yes" if a["in_latest_upload"] else "No - not in the latest upload"))
        form.addRow("First / last period:", QLabel(f"{period_label(a['first_period'])} / {period_label(a['last_period'])}"))
        sc.setWidget(inner)
        lay.addWidget(sc, 3)
        lay.addWidget(label("Scan history", "h3"))
        rows = []
        for r in db.q("SELECT s.*, c.name cname FROM scans s JOIN cycles c ON c.id=s.cycle_id WHERE s.asset_no=? "
                      "ORDER BY s.scanned_at DESC", (asset_no,)):
            rows.append({"when": r["scanned_at"], "cycle": r["cname"], "auditor": r["auditor_name"] or r["auditor"],
                         "result": "Found" if r["found"] else "Not found", "location": r["location"], "condition": r["condition"],
                         "remarks": r["remarks"], "method": r["method"],
                         "note": "superseded" if r["superseded"] else (r["dup_state"] or "counted")})
        m = TableModel([("when", "When", "text"), ("cycle", "Cycle", "text"), ("auditor", "Auditor", "text"),
                        ("result", "Result", "text"), ("location", "Location", "text"), ("condition", "Condition", "text"),
                        ("remarks", "Remarks", "text"), ("method", "Method", "text"), ("note", "State", "text")], rows)
        v, _ = make_table(m)
        autosize(v, m)
        lay.addWidget(v, 2)
        c = btn("Close")
        c.clicked.connect(self.accept)
        lay.addWidget(c, 0, Qt.AlignmentFlag.AlignRight)

# ----------------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------------
class CycleCombo(QComboBox):
    def __init__(self, db, include_all=False):
        super().__init__()
        self.db = db
        self.include_all = include_all
        self.setMinimumWidth(220)

    def reload(self):
        cur = self.currentData()
        self.blockSignals(True)
        self.clear()
        if self.include_all:
            self.addItem("All cycles", None)
        rows = self.db.q("SELECT * FROM cycles ORDER BY (status='OPEN') DESC, id DESC")
        for r in rows:
            self.addItem(f"{r['name']}  [{r['status']}]", r["id"])
        idx = self.findData(cur)
        self.setCurrentIndex(idx if idx >= 0 else 0)
        self.blockSignals(False)

    def cid(self):
        return self.currentData()


class Page(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.db = win.db
        self.setObjectName("content")

    def can(self, what):
        return self.win.can(what)

    def refresh(self):
        pass


def no_cycle_note():
    f = QFrame()
    f.setObjectName("note")
    l = QVBoxLayout(f)
    l.addWidget(label("There is no audit cycle yet. Go to Audit Cycles and create one, for example 'FY2026 Audit'.", None, True))
    return f


# ---------------------------------------------------------------- Dashboard
class DashboardPage(Page):
    TILES = [("in_scope", "Assets in scope", "#2563EB"), ("found", "Found", "#16A34A"), ("not_found", "Not found", "#DC2626"),
             ("needs_review", "Needs review", "#D97706"), ("not_audited", "Not yet audited", "#64748B"),
             ("pct", "% audited", "#0891B2"), ("not_in_register", "Scanned, not in register", "#7C3AED"),
             ("location_diff", "Location differences", "#EA580C"), ("sold_found", "Sold / disposed found", "#BE185D"),
             ("duplicates", "Duplicates pending", "#B45309")]

    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(12)
        top = QHBoxLayout()
        top.addLayout(page_header("Dashboard", "Audit progress at a glance"))
        top.addStretch()
        top.addWidget(label("Cycle:", "muted"))
        self.combo = CycleCombo(self.db)
        self.combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.combo)
        lay.addLayout(top)
        self.note = no_cycle_note()
        lay.addWidget(self.note)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.tiles = {}
        for i, (k, t, c) in enumerate(self.TILES):
            tile = KpiTile(t, c)
            self.tiles[k] = tile
            grid.addWidget(tile, i // 5, i % 5)
        lay.addLayout(grid)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        c1 = card()
        c1.layout().addWidget(label("Progress by branch", "h3"))
        self.pm = TableModel([("branch", "Branch", "text"), ("in_scope", "In scope", "num"), ("found", "Found", "num"),
                              ("not_found", "Not found", "num"), ("needs_review", "Review", "num"),
                              ("not_audited", "Not yet", "num"), ("pct", "Progress", "bar")])
        self.pv, _ = make_table(self.pm, multi=False)
        c1.layout().addWidget(self.pv)
        c2 = card()
        c2.layout().addWidget(label("Recent activity", "h3"))
        self.am = TableModel([("ts", "When", "text"), ("user", "User", "text"), ("action", "Action", "text")])
        self.av, _ = make_table(self.am, multi=False)
        c2.layout().addWidget(self.av)
        bottom.addWidget(c1, 3)
        bottom.addWidget(c2, 2)
        lay.addLayout(bottom, 1)

    def refresh(self):
        self.combo.reload()
        cid = self.combo.cid()
        self.note.setVisible(cid is None)
        if cid is not None:
            st = CycleStats(self.db, cid)
            k = st.kpi
            for key, tile in self.tiles.items():
                tile.set(f"{k.get(key, 0):.1f}%" if key == "pct" else int(k.get(key, 0)))
            self.pm.set_rows(st.progress)
            fm = self.pv.fontMetrics()
            for i, w in enumerate([150, 75, 62, 82, 66, 62]):
                self.pv.setColumnWidth(i, w)
        else:
            for t in self.tiles.values():
                t.set(0)
            self.pm.set_rows([])
        self.am.set_rows([dict(r) for r in self.db.q("SELECT * FROM activity ORDER BY id DESC LIMIT 15")])
        autosize(self.av, self.am)


# ---------------------------------------------------------------- Register
class ColumnsDialog(QDialog):
    def __init__(self, parent, catalog, visible):
        super().__init__(parent)
        self.setWindowTitle("Choose the columns to display")
        self.catalog = catalog
        lay = QVBoxLayout(self)
        lay.addWidget(label("Tick the columns you want to see in the register table.", "muted"))
        grid = QGridLayout()
        self.boxes = {}
        for i, (k, t, kind) in enumerate(catalog):
            cb = QCheckBox(t)
            cb.setChecked(k in visible)
            self.boxes[k] = cb
            grid.addWidget(cb, i % 12, i // 12)
        lay.addLayout(grid)
        row = QHBoxLayout()
        for text, fn in (("Select all", lambda: [b.setChecked(True) for b in self.boxes.values()]),
                         ("Clear all", lambda: [b.setChecked(False) for b in self.boxes.values()]),
                         ("Default", self.default)):
            b = btn(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def default(self):
        d = set(REGISTER_DEFAULT_VISIBLE)
        for k, b in self.boxes.items():
            b.setChecked(k in d)

    def chosen(self):
        return [k for k, _, _ in self.catalog if self.boxes[k].isChecked()]


def register_catalog():
    cat = []
    for k, t, kind in FIELDS:
        if k == "branch":
            cat.append(("branch_name", "Branch", "text"))
            cat.append(("branch", "Branch code", "int"))
        else:
            cat.append((k, t, {"int": "int", "money": "money"}.get(kind, "text")))
    cat += [("in_latest", "In latest upload", "text"), ("last_audited", "Last audited", "text"),
            ("last_result", "Last audit result", "text"), ("last_auditor", "Auditor", "text"),
            ("audit_state", "Audit state (selected cycle)", "text")]
    return cat


REGISTER_DEFAULT_VISIBLE = ["asset_no", "description", "branch_name", "asset_class", "category", "location", "status",
                            "acquired", "original_cost", "net_book_value", "in_latest", "last_audited", "last_result", "last_auditor"]


class RegisterPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(10)
        top = QHBoxLayout()
        top.addLayout(page_header("Fixed Asset Register", "Double-click an asset to see all its details and scan history"))
        top.addStretch()
        lay.addLayout(top)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search any text or number...")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(250)
        self.branch = QComboBox()
        self.status = QComboBox()
        self.state = QComboBox()
        for t, v in (("All audit states", "all"), ("Never audited", "never"), ("Audited in this cycle", "audited"),
                     ("Not yet audited in this cycle", "not_audited"), ("Found in this cycle", "found"),
                     ("Not found in this cycle", "not_found"), ("Needs review (duplicate)", "needs_review")):
            self.state.addItem(t, v)
        self.cycle = CycleCombo(self.db)
        self.branch.setMinimumWidth(150)
        self.status.setMinimumWidth(150)
        self.cols_btn = btn("Columns...")
        self.export_btn = btn("Export to Excel", "primary")
        for w in (self.search, self.branch, self.status, self.state, self.cycle, self.cols_btn, self.export_btn):
            bar.addWidget(w)
        bar.addStretch()
        lay.addLayout(bar)
        self.count = label("", "muted")
        lay.addWidget(self.count)
        self.catalog = register_catalog()
        self.catmap = {c[0]: c for c in self.catalog}
        vis = self.db.get_setting("register_columns", REGISTER_DEFAULT_VISIBLE)
        self.visible = [k for k in vis if k in self.catmap] or REGISTER_DEFAULT_VISIBLE
        self.model = TableModel([self.catmap[k] for k in self._ordered()])
        self.view, self.proxy = make_table(self.model, multi=False)
        self.view.doubleClicked.connect(self.open_asset)
        lay.addWidget(self.view, 1)
        self.search.textChanged.connect(self._filter)
        for c in (self.branch, self.status, self.state):
            c.currentIndexChanged.connect(self._filter)
        self.cycle.currentIndexChanged.connect(self.refresh)
        self.cols_btn.clicked.connect(self.pick_columns)
        self.export_btn.clicked.connect(self.export)
        self._loading = False

    def _ordered(self):
        return [c[0] for c in self.catalog if c[0] in self.visible]

    def refresh(self):
        self._loading = True
        self.cycle.reload()
        db = self.db
        names = db.branch_names()
        last = last_audit_map(db)
        cid = self.cycle.cid()
        st = CycleStats(db, cid) if cid else None
        rows = []
        for r in db.q("SELECT * FROM assets ORDER BY asset_no"):
            d = dict(r)
            d["branch_name"] = db.branch_label(d["branch"], names)
            d["in_latest"] = "Yes" if d["in_latest_upload"] else "No"
            la = last.get(d["asset_no"])
            d["last_audited"] = la["scanned_at"][:10] if la else ""
            d["last_result"] = ("Found" if la["found"] else "Not found") if la else ""
            d["last_auditor"] = (la["auditor_name"] or la["auditor"]) if la else ""
            d["_never"] = la is None
            if st and (d["status"] or "").lower() in st.scope:
                d["audit_state"] = {"FOUND": "Found", "NOT_FOUND": "Not found", "NEEDS_REVIEW": "Needs review",
                                    "NOT_AUDITED": "Not yet audited"}[st.state(d["asset_no"])]
            else:
                d["audit_state"] = "Out of scope" if st else ""
            rows.append(d)
        self.model.set_rows(rows)
        for combo, key, first in ((self.branch, "branch_name", "All branches"), (self.status, "status", "All statuses")):
            cur = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(first, None)
            for v in sorted({r[key] for r in rows if r[key]}, key=str.casefold):
                combo.addItem(v, v)
            i = combo.findData(cur)
            combo.setCurrentIndex(i if i >= 0 else 0)
            combo.blockSignals(False)
        self._loading = False
        autosize(self.view, self.model)
        self._filter()

    def _filter(self):
        if self._loading:
            return
        b, s, a = self.branch.currentData(), self.status.currentData(), self.state.currentData()
        wanted = {"audited": ("Found", "Not found"), "not_audited": ("Not yet audited",), "found": ("Found",),
                  "not_found": ("Not found",), "needs_review": ("Needs review",)}

        def ok(r):
            if b and r["branch_name"] != b:
                return False
            if s and r["status"] != s:
                return False
            if a == "never":
                return r["_never"]
            if a in wanted:
                return r["audit_state"] in wanted[a]
            return True
        self.proxy.set_extra(ok)
        self.proxy.set_text(self.search.text())
        self.count.setText(f"Showing {self.proxy.rowCount():,} of {len(self.model.rows):,} assets")

    def pick_columns(self):
        dlg = ColumnsDialog(self, self.catalog, self.visible)
        if dlg.exec():
            self.visible = dlg.chosen() or REGISTER_DEFAULT_VISIBLE
            self.db.set_setting("register_columns", self.visible)
            self.model.set_cols([self.catmap[k] for k in self._ordered()])
            autosize(self.view, self.model)

    def open_asset(self, idx):
        src = self.proxy.mapToSource(idx).row()
        AssetDialog(self, self.db, self.model.rows[src]["asset_no"]).exec()

    @guard("exporting the register")
    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export register", f"Fixed_Asset_Register_{today_iso()}.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        with busy(self.win, "Exporting the register to Excel"):
            export_register_excel(self.db, path, self.win.user["username"])
        info(self, f"The register was exported to:\n{path}")


# ---------------------------------------------------------------- Uploads & approvals
def fmt_diff_val(db, names, field, v):
    if field == "branch":
        return f"{db.branch_label(v, names)} (code {v})" if v is not None else "(empty)"
    if FIELD_KIND.get(field) == "money":
        return fmt_money(v)
    if v is None or v == "":
        return "(empty)"
    return str(v)


class PeriodDialog(QDialog):
    def __init__(self, parent, default):
        super().__init__(parent)
        self.setWindowTitle("Which month does this register cover?")
        lay = QVBoxLayout(self)
        lay.addWidget(label("Choose the month and year this register file covers. It was suggested from the file name.", "muted", True))
        row = QHBoxLayout()
        self.month = QComboBox()
        for i in range(1, 13):
            self.month.addItem(dt.date(2000, i, 1).strftime("%B"), i)
        self.year = QComboBox()
        y0 = dt.date.today().year
        for y in range(y0 - 8, y0 + 2):
            self.year.addItem(str(y), y)
        try:
            yy, mm = default.split("-")
            self.month.setCurrentIndex(int(mm) - 1)
            self.year.setCurrentIndex(self.year.findData(int(yy)))
        except Exception:
            pass
        row.addWidget(self.month)
        row.addWidget(self.year)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def period(self):
        return f"{self.year.currentData():04d}-{self.month.currentData():02d}"


class UploadsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(10)
        lay.addLayout(page_header("Uploads && Approvals".replace("&&", "&"), "Monthly register and branch mapping - every upload is reviewed before it changes the register"))
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.reg_card, self.reg_lbl, self.reg_last, self.reg_btn = self._upload_card("Monthly fixed asset register", "Upload register...")
        self.br_card, self.br_lbl, self.br_last, self.br_btn = self._upload_card("Branch mapping", "Upload branch mapping...")
        cards.addWidget(self.reg_card)
        cards.addWidget(self.br_card)
        lay.addLayout(cards)
        self.reg_btn.clicked.connect(self.upload_register)
        self.br_btn.clicked.connect(self.upload_branch)
        # banner / note
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        self.banner_lbl = label("", None, True)
        bl.addWidget(self.banner_lbl, 1)
        self.discard_btn = btn("Discard unreviewed upload", "danger")
        self.discard_btn.clicked.connect(self.discard)
        bl.addWidget(self.discard_btn)
        lay.addWidget(self.banner)
        self.nothing = QFrame()
        self.nothing.setObjectName("note")
        nl = QHBoxLayout(self.nothing)
        nl.addWidget(label("Nothing is waiting for approval.", None))
        nl.addStretch()
        self.clear_btn = btn("Clear register data...", "danger", "Removes the register, branch mapping and upload history")
        self.clear_btn.clicked.connect(self.clear_data)
        nl.addWidget(self.clear_btn)
        lay.addWidget(self.nothing)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        # new assets
        self.new_model = TableModel([("asset_no", "Asset", "int"), ("description", "Description", "text"),
                                     ("branch_name", "Branch", "text"), ("asset_class", "Class", "text"),
                                     ("category", "Category", "text"), ("location", "Location", "text"),
                                     ("status", "Status", "text"), ("acquired", "Acquired", "text"),
                                     ("original_cost", "Original cost", "money"), ("net_book_value", "Net book value", "money")])
        self.new_view, _ = make_table(self.new_model)
        self.tabs.addTab(self._with_buttons(self.new_view, "new"), "New assets")
        # changed
        self.chg_model = TableModel([("asset_no", "Asset", "int"), ("description", "Description", "text"),
                                     ("branch_name", "Branch", "text"), ("n", "Fields changed", "num"), ("summary", "Summary", "text")])
        self.chg_view, _ = make_table(self.chg_model)
        self.diff_model = TableModel([("label", "Field", "text"), ("old", "Old value", "text"), ("new", "New value", "text")],
                                     bg=lambda r, k: "#FECACA" if k == "old" else ("#BBF7D0" if k == "new" else None))
        self.diff_view, _ = make_table(self.diff_model, multi=False)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.chg_view)
        w = QWidget()
        wl = QVBoxLayout(w)
        wl.setContentsMargins(0, 4, 0, 0)
        wl.addWidget(label("Differences for the selected asset (red = old value, green = new value)", "muted"))
        wl.addWidget(self.diff_view)
        split.addWidget(w)
        split.setSizes([330, 200])
        self.tabs.addTab(self._with_buttons(split, "chg"), "Changed assets")
        self.chg_view.selectionModel().selectionChanged.connect(self.show_diff)
        # branches
        self.brm = TableModel([("change", "Change", "text"), ("code", "Code", "int"), ("text_code", "Text code", "text"),
                               ("old_name", "Old name", "text"), ("new_name", "New name", "text"),
                               ("assets_using", "Assets using this branch", "num")],
                              bg=lambda r, k: "#FECACA" if r["change"] == "REMOVED" else None)
        self.br_view, _ = make_table(self.brm)
        self.tabs.addTab(self._with_buttons(self.br_view, "br"), "Branch mapping changes")
        # history
        self.hm = TableModel([("id", "#", "int"), ("kind", "Type", "text"), ("period", "Month", "text"), ("filename", "File", "text"),
                              ("uploaded_by", "Uploaded by", "text"), ("uploaded_at", "When", "text"), ("status", "Status", "text"),
                              ("summary", "Result", "text")])
        self.hv, _ = make_table(self.hm, multi=False)
        self.tabs.addTab(self.hv, "Upload history")
        self.btns = []

    def _upload_card(self, title, button):
        c = card()
        c.layout().addWidget(label(title, "h3"))
        l1 = label("", None, True)
        l2 = label("", "muted", True)
        b = btn(button, "primary")
        c.layout().addWidget(l1)
        c.layout().addWidget(l2)
        c.layout().addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        return c, l1, l2, b

    def _with_buttons(self, widget, kind):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        row = QHBoxLayout()
        b1, b2 = btn("Approve selected", "good"), btn("Reject selected", "danger")
        b3, b4 = btn("Approve all", "good"), btn("Reject all", "danger")
        for b in (b1, b2, b3, b4):
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        v.addWidget(widget, 1)
        b1.clicked.connect(lambda: self.decide(kind, True, False))
        b2.clicked.connect(lambda: self.decide(kind, False, False))
        b3.clicked.connect(lambda: self.decide(kind, True, True))
        b4.clicked.connect(lambda: self.decide(kind, False, True))
        setattr(self, f"_btns_{kind}", (b1, b2, b3, b4))
        return w

    # -- data
    def refresh(self):
        db = self.db
        n, pend, last = register_counts(db)
        self.reg_lbl.setText(f"{n:,} assets in the register, {pend:,} waiting for approval")
        self.reg_last.setText(self._last_text(last))
        bn, bpend, blast = branch_counts(db)
        self.br_lbl.setText(f"{bn:,} branches in the mapping, {bpend:,} waiting for approval")
        self.br_last.setText(self._last_text(blast))
        pu = pending_upload(db)
        self.banner.setVisible(pu is not None)
        self.nothing.setVisible(pu is None)
        names = db.branch_names()
        nrows, crows, brows = [], [], []
        if pu is not None:
            what = "Register for " + period_label(pu["period"]) if pu["kind"] == "REGISTER" else "Branch mapping"
            self.banner_lbl.setText(f"<b>Waiting for review:</b> {what} ({pu['filename']}), uploaded by {pu['uploaded_by']} on "
                                    f"{pu['uploaded_at']}.  Review the tabs below, then approve or reject.")
            for r in db.q("SELECT * FROM staged_assets WHERE upload_id=? AND decision IS NULL AND change_type='NEW' ORDER BY asset_no", (pu["id"],)):
                d = json.loads(r["data_json"])
                d["sid"] = r["id"]
                d["branch_name"] = db.branch_label(d["branch"], names)
                nrows.append(d)
            for r in db.q("SELECT * FROM staged_assets WHERE upload_id=? AND decision IS NULL AND change_type='CHANGED' ORDER BY asset_no", (pu["id"],)):
                d = json.loads(r["data_json"])
                diff = json.loads(r["diff_json"])
                cur = db.one("SELECT description, branch FROM assets WHERE asset_no=?", (r["asset_no"],))
                parts = [f"{FIELD_LABEL[k]}: {fmt_diff_val(db, names, k, o)} -> {fmt_diff_val(db, names, k, nw)}" for k, o, nw in diff[:2]]
                if len(diff) > 2:
                    parts.append(f"+{len(diff) - 2} more")
                crows.append({"sid": r["id"], "asset_no": r["asset_no"], "description": cur["description"] if cur else d["description"],
                              "branch_name": db.branch_label(cur["branch"] if cur else d["branch"], names), "n": len(diff),
                              "summary": "; ".join(parts), "diff": diff})
            for r in db.q("SELECT * FROM staged_branches WHERE upload_id=? AND decision IS NULL ORDER BY change_type, code", (pu["id"],)):
                brows.append({"sid": r["id"], "change": r["change_type"], "code": r["code"], "text_code": r["text_code"],
                              "old_name": r["old_name"] or "", "new_name": r["new_name"] or "", "assets_using": r["assets_using"]})
        self.new_model.set_rows(nrows)
        self.chg_model.set_rows(crows)
        self.brm.set_rows(brows)
        self.diff_model.set_rows([])
        for v, m in ((self.new_view, self.new_model), (self.chg_view, self.chg_model), (self.br_view, self.brm)):
            autosize(v, m)
        self.diff_view.setColumnWidth(0, 200)
        self.diff_view.setColumnWidth(1, 300)
        self.tabs.setTabText(0, f"New assets ({len(nrows):,})")
        self.tabs.setTabText(1, f"Changed assets ({len(crows):,})")
        self.tabs.setTabText(2, f"Branch mapping changes ({len(brows):,})")
        hist = []
        for r in db.q("SELECT * FROM uploads ORDER BY id DESC"):
            d = dict(r)
            if r["kind"] == "REGISTER":
                d["summary"] = (f"{r['n_new'] or 0} new, {r['n_changed'] or 0} changed, {r['n_auto'] or 0} refreshed automatically, "
                                f"{r['n_missing'] or 0} not in this file")
                d["period"] = period_label(r["period"])
            else:
                d["summary"] = f"{r['n_branch'] or 0} branch difference(s)"
                d["period"] = ""
            d["kind"] = "Register" if r["kind"] == "REGISTER" else "Branch mapping"
            d["status"] = {"PENDING": "Waiting for review", "REVIEWED": "Reviewed", "DISCARDED": "Discarded"}[r["status"]]
            hist.append(d)
        self.hm.set_rows(hist)
        autosize(self.hv, self.hm)
        allowed = self.can("approve")
        for kind in ("new", "chg", "br"):
            for b in getattr(self, f"_btns_{kind}"):
                b.setEnabled(allowed)
                b.setToolTip("" if allowed else "Only the administrator can approve or reject")
        self.discard_btn.setEnabled(allowed)
        self.clear_btn.setEnabled(allowed)
        self.win.update_badge()

    @staticmethod
    def _last_text(u):
        if not u:
            return "No upload yet."
        t = f"Last upload: {u['uploaded_at']} by {u['uploaded_by']} - {u['filename']}"
        if u["period"]:
            t += f" ({period_label(u['period'])})"
        return t

    def show_diff(self):
        rows = selected_rows(self.chg_view)
        if not rows:
            self.diff_model.set_rows([])
            return
        names = self.db.branch_names()
        out = [{"label": FIELD_LABEL[k], "old": fmt_diff_val(self.db, names, k, o), "new": fmt_diff_val(self.db, names, k, nw)}
               for k, o, nw in rows[0]["diff"]]
        self.diff_model.set_rows(out)

    # -- decisions
    @guard("saving the decision")
    def decide(self, kind, approve, everything):
        view, model = {"new": (self.new_view, self.new_model), "chg": (self.chg_view, self.chg_model),
                       "br": (self.br_view, self.brm)}[kind]
        rows = list(model.rows) if everything else selected_rows(view)
        if not rows:
            info(self, "Please select at least one row first." if not everything else "There is nothing to decide in this tab.")
            return
        word = "approve" if approve else "reject"
        if len(rows) > 1 or everything:
            if not ask(self, f"Are you sure you want to {word} {'ALL ' if everything else ''}{len(rows):,} item(s)?\n\n"
                             + ("They will be added to / applied to the register." if approve else "The register will stay unchanged for these items."),
                       yes=word.capitalize(), no="Cancel"):
                return
        ids = [r["sid"] for r in rows]
        with busy(self.win, f"{'Approving' if approve else 'Rejecting'} {len(ids):,} item(s)"):
            if kind == "br":
                decide_branches(self.db, ids, approve, self.win.user["username"])
            else:
                decide_assets(self.db, ids, approve, self.win.user["username"])
        self.win.refresh_all()
        info(self, f"{len(ids):,} item(s) {'approved' if approve else 'rejected'}. The decision was recorded with your name and the time.")

    @guard("discarding the upload")
    def discard(self):
        pu = pending_upload(self.db)
        if not pu:
            return
        if ask(self, "Discard the unreviewed upload?\n\nNothing from it will be added to the register. Valuation refreshes "
                     "that were applied automatically will be put back.", yes="Discard", no="Cancel"):
            with busy(self.win, "Discarding the upload"):
                discard_upload(self.db, pu["id"], self.win.user["username"])
            self.win.refresh_all()

    @guard("clearing the register data")
    def clear_data(self):
        if self.db.one("SELECT COUNT(*) c FROM scans")["c"] > 0:
            info(self, "Audit scans already exist, so the register cannot be cleared.")
            return
        if ask(self, "Clear ALL register data?\n\nThis removes the register, the branch mapping and the upload history. "
                     "Users and settings are kept. This cannot be undone.", yes="Clear everything", no="Cancel"):
            with busy(self.win, "Clearing the register data"):
                clear_register_data(self.db, self.win.user["username"])
            self.win.refresh_all()

    # -- uploads
    def _resolve_pending(self):
        pu = pending_upload(self.db)
        if not pu:
            return True
        if not self.can("approve"):
            info(self, "An earlier upload is still waiting for review. Please ask the administrator to review or discard it first.")
            return False
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Icon.Question)
        box.setText("An earlier upload is still waiting for review.\n\nDo you want to review it first, or discard it and continue with the new file?")
        r = box.addButton("Review it first", QMessageBox.ButtonRole.AcceptRole)
        d = box.addButton("Discard it and continue", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is d:
            discard_upload(self.db, pu["id"], self.win.user["username"])
            self.win.refresh_all()
            return True
        return False

    @guard("uploading the register")
    def upload_register(self):
        if not self._resolve_pending():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose the monthly fixed asset register", "", "Excel files (*.xlsx)")
        if not path:
            return
        with busy(self.win, "Reading the register file"):
            parsed = parse_register(path)
        dlg = PeriodDialog(self, guess_period(path))
        if not dlg.exec():
            return
        period = dlg.period()
        notes = []
        prev = period_uploaded_before(self.db, period)
        if prev:
            notes.append(f"A register for {period_label(period)} was already uploaded on {prev['uploaded_at']} ({prev['filename']}).")
        unm = unmapped_branch_codes(self.db, parsed["assets"])
        if unm:
            notes.append("These branch codes have no branch mapping: " + ", ".join(map(str, unm)) +
                         ". They will show as 'Unmapped'. Upload and approve the branch mapping first if needed.")
        if parsed["duplicates"]:
            notes.append(f"{parsed['duplicates']} asset number(s) appear more than once in the file; the last one is used.")
        if parsed["absent_columns"]:
            notes.append("Columns not found in the file (left empty): " + ", ".join(parsed["absent_columns"]) + ".")
        text = (f"File: {os.path.basename(path)}\nMonth: {period_label(period)}\nAssets found: {len(parsed['assets']):,}\n"
                f"Rows skipped (totals or no asset number): {parsed['skipped']}")
        if notes:
            text += "\n\nPlease note:\n- " + "\n- ".join(notes)
        text += "\n\nProcess this file now? Nothing changes in the register until you approve it."
        if not ask(self, text, yes="Process file", no="Cancel"):
            return
        with busy(self.win, "Comparing the file with the register"):
            uid = stage_register_upload(self.db, parsed, path, period, self.win.user["username"])
        u = self.db.one("SELECT * FROM uploads WHERE id=?", (uid,))
        self.win.refresh_all()
        if u["status"] == "PENDING":
            self.tabs.setCurrentIndex(0 if (u["n_new"] or 0) else 1)
            info(self, f"The file was processed.\n\n{u['n_new']:,} new asset(s) and {u['n_changed']:,} changed asset(s) are waiting for "
                       f"your approval. {u['n_auto']:,} asset(s) had valuation figures refreshed automatically, and "
                       f"{u['n_missing']:,} asset(s) are not in this file.")
        else:
            info(self, f"The file was processed. No new or changed assets need approval. {u['n_auto']:,} asset(s) had valuation "
                       f"figures refreshed automatically, and {u['n_missing']:,} asset(s) are not in this file.")

    @guard("uploading the branch mapping")
    def upload_branch(self):
        if not self._resolve_pending():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose the branch mapping file", "", "Excel files (*.xlsx)")
        if not path:
            return
        with busy(self.win, "Reading the branch mapping file"):
            parsed = parse_branch_file(path)
            uid = stage_branch_upload(self.db, parsed, path, self.win.user["username"])
        u = self.db.one("SELECT * FROM uploads WHERE id=?", (uid,))
        self.win.refresh_all()
        if u["status"] == "PENDING":
            self.tabs.setCurrentIndex(2)
            info(self, f"The file was processed. {u['n_branch']} branch difference(s) are waiting for your approval.")
        else:
            info(self, "The file was processed. It is identical to the current branch mapping, so nothing needs approval.")

# ---------------------------------------------------------------- Audit cycles
class CyclesPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(10)
        lay.addLayout(page_header("Audit Cycles", "Create a cycle, send the phone package to the auditors, import their results"))
        row = QHBoxLayout()
        self.b_new = btn("New cycle...", "primary")
        self.b_export = btn("Export phone package...")
        self.b_import = btn("Import scan files...")
        self.b_close = btn("Close cycle")
        for b in (self.b_new, self.b_export, self.b_import, self.b_close):
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        self.model = TableModel([("name", "Cycle", "text"), ("status", "Status", "text"), ("created_at", "Created", "text"),
                                 ("in_scope", "In scope", "num"), ("audited", "Audited", "num"), ("found", "Found", "num"),
                                 ("not_found", "Not found", "num"), ("needs_review", "Needs review", "num"),
                                 ("pct", "Progress", "bar"), ("last_export", "Last package export", "text"), ("files", "Scan files", "num")])
        self.view, _ = make_table(self.model, multi=False)
        lay.addWidget(self.view, 2)
        lay.addWidget(label("Scan files imported into the selected cycle", "h3"))
        self.im = TableModel([("filename", "File", "text"), ("auditor", "Auditor", "text"), ("imported_at", "Imported", "text"),
                              ("imported_by", "By", "text"), ("n_new", "New scans", "num"), ("n_updated", "Updated", "num"),
                              ("n_skipped", "Already imported", "num")])
        self.iv, _ = make_table(self.im, multi=False)
        lay.addWidget(self.iv, 1)
        self.view.selectionModel().selectionChanged.connect(self.sel_changed)
        self.b_new.clicked.connect(self.new_cycle)
        self.b_export.clicked.connect(self.export_package)
        self.b_import.clicked.connect(self.import_files)
        self.b_close.clicked.connect(self.toggle)

    def selected(self):
        r = selected_rows(self.view)
        return r[0] if r else None

    def refresh(self):
        sel = self.selected()
        rows = []
        for c in self.db.q("SELECT * FROM cycles ORDER BY id DESC"):
            st = CycleStats(self.db, c["id"])
            k = st.kpi
            d = dict(c)
            d.update({"in_scope": k["in_scope"], "audited": k["audited"], "found": k["found"], "not_found": k["not_found"],
                      "needs_review": k["needs_review"], "pct": k["pct"], "last_export": c["last_export"] or "never",
                      "files": self.db.one("SELECT COUNT(*) c FROM scan_imports WHERE cycle_id=?", (c["id"],))["c"]})
            rows.append(d)
        self.model.set_rows(rows)
        autosize(self.view, self.model)
        self.view.setColumnWidth(8, 170)
        if rows:
            want = 0
            if sel:
                for i, r in enumerate(rows):
                    if r["id"] == sel["id"]:
                        want = i
            self.view.selectRow(want)
        self.sel_changed()

    def sel_changed(self):
        s = self.selected()
        admin = self.can("cycles")
        for b in (self.b_new, self.b_export, self.b_import, self.b_close):
            b.setEnabled(admin)
            b.setToolTip("" if admin else "Only the administrator can do this")
        if s:
            self.b_close.setText("Re-open cycle" if s["status"] == "CLOSED" else "Close cycle")
            rows = [dict(r) for r in self.db.q("SELECT * FROM scan_imports WHERE cycle_id=? ORDER BY id DESC", (s["id"],))]
            self.im.set_rows(rows)
            autosize(self.iv, self.im)
        else:
            self.im.set_rows([])
        self.b_export.setEnabled(admin and s is not None)
        self.b_import.setEnabled(admin and s is not None)
        self.b_close.setEnabled(admin and s is not None)

    @guard("creating the cycle")
    def new_cycle(self):
        name, ok = QInputDialog.getText(self, "New audit cycle", "Name of the cycle (for example FY2026 Audit):")
        if not ok:
            return
        create_cycle(self.db, name, self.win.user["username"])
        self.win.refresh_all()
        info(self, f"The cycle '{name.strip()}' was created.\n\nThe audit scope is: {', '.join(self.db.scope_statuses())} "
                   "(change it in Settings before creating a cycle).\nNext: add the auditors on the Users page, then export the phone package.")

    @guard("exporting the phone package")
    def export_package(self):
        s = self.selected()
        if s["status"] != "OPEN":
            if not ask(self, "This cycle is closed. Export a package anyway?"):
                return
        with busy(self.win, "Building the phone package"):
            pkg = build_package(self.db, s["id"], self.win.user["username"])
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", s["name"])
        path, _ = QFileDialog.getSaveFileName(self, "Save the phone package", f"FA_Package_{safe}_{dt.date.today():%Y%m%d}.json", "Package (*.json)")
        if not path:
            return
        with busy(self.win, "Saving the phone package"):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(pkg, f, ensure_ascii=False, separators=(",", ":"))
            mark_exported(self.db, s["id"], self.win.user["username"], path, len(pkg["assets"]), len(pkg["auditors"]))
        self.win.refresh_all()
        n_scope = sum(a["in"] for a in pkg["assets"])
        info(self, f"The phone package was saved:\n{path}\n\n{n_scope:,} assets in scope, {len(pkg['auditors'])} auditor login(s).\n\n"
                   "Send this file to each auditor (WhatsApp or email). They load it once on the phone page.")

    @guard("importing the scan files")
    def import_files(self):
        s = self.selected()
        if s["status"] != "OPEN":
            info(self, "This cycle is closed. Re-open it before importing scan files.")
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose one or more results files", "", "Results (*.json)")
        if not paths:
            return
        ok_msgs, bad_msgs = [], []
        with busy(self.win, f"Importing {len(paths)} results file(s)"):
            for p in paths:
                try:
                    r = import_results_file(self.db, p, self.win.user["username"], s["id"])
                    ok_msgs.append(f"{os.path.basename(p)} ({r['auditor']}): {r['new']} new, {r['updated']} updated, {r['skipped']} already imported")
                except UserError as e:
                    bad_msgs.append(str(e))
        self.win.refresh_all()
        text = ""
        if ok_msgs:
            text += "Imported:\n- " + "\n- ".join(ok_msgs)
        if bad_msgs:
            text += ("\n\n" if text else "") + "Not imported:\n- " + "\n- ".join(bad_msgs)
        pend = CycleStats(self.db, s["id"]).kpi["duplicates"]
        if pend:
            text += f"\n\n{pend} asset(s) have duplicate scans waiting for your decision on the Exceptions page."
        info(self, text or "Nothing was imported.")

    @guard("changing the cycle")
    def toggle(self):
        s = self.selected()
        if s["status"] == "OPEN":
            if ask(self, f"Close the cycle '{s['name']}'?\n\nScans can no longer be imported until you re-open it.", yes="Close cycle", no="Cancel"):
                set_cycle_status(self.db, s["id"], "CLOSED", self.win.user["username"])
        else:
            set_cycle_status(self.db, s["id"], "OPEN", self.win.user["username"])
        self.win.refresh_all()


# ---------------------------------------------------------------- Exceptions
EXC_COLS = [("asset_no", "Asset", "int"), ("description", "Description", "text"), ("branch", "Branch", "text"),
            ("status", "Register status", "text"), ("reg_location", "Register location", "text"),
            ("location", "Confirmed location", "text"), ("condition", "Condition", "text"), ("remarks", "Remarks", "text"),
            ("auditor", "Auditor", "text"), ("scanned_at", "Scanned at", "text"), ("method", "Method", "text")]


class ExceptionsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(10)
        top = QHBoxLayout()
        top.addLayout(page_header("Exceptions", "Items that need the administrator's attention"))
        top.addStretch()
        top.addWidget(label("Cycle:", "muted"))
        self.combo = CycleCombo(self.db)
        self.combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.combo)
        lay.addLayout(top)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self.defs = [("duplicates", "Duplicate scans"), ("not_in_register", "Not in register"), ("location", "Location differences"),
                     ("not_found", "Not found"), ("sold_found", "Sold / disposed found")]
        self.models, self.views = {}, {}
        for key, title in self.defs:
            cols = EXC_COLS + ([("result", "Result", "text"), ("dup_state", "State", "text")] if key == "duplicates" else [])
            m = TableModel(cols, bg=(lambda r, k: "#FEF3C7" if r.get("_grp", 0) % 2 else None) if key == "duplicates" else None)
            v, _ = make_table(m, multi=False)
            self.models[key], self.views[key] = m, v
            if key == "duplicates":
                w = QWidget()
                wl = QVBoxLayout(w)
                wl.setContentsMargins(0, 8, 0, 0)
                row = QHBoxLayout()
                self.count_btn = btn("Count the selected scan", "primary", "Counts this scan for the asset and excludes the other copies")
                self.count_btn.clicked.connect(self.count_selected)
                row.addWidget(self.count_btn)
                row.addWidget(label("Every duplicate stays out of the results until you choose one scan to count.", "muted"))
                row.addStretch()
                wl.addLayout(row)
                wl.addWidget(v)
                self.tabs.addTab(w, title)
            else:
                self.tabs.addTab(v, title)

    def refresh(self):
        self.combo.reload()
        cid = self.combo.cid()
        if cid is None:
            for m in self.models.values():
                m.set_rows([])
            return
        st = CycleStats(self.db, cid)
        for i, (key, title) in enumerate(self.defs):
            rows = st.exc[key]
            if key == "duplicates":
                g, last = 0, None
                for r in rows:
                    if r["asset_no"] != last:
                        g += 1
                        last = r["asset_no"]
                    r["_grp"] = g
            self.models[key].set_rows(rows)
            autosize(self.views[key], self.models[key])
            self.tabs.setTabText(i, f"{title} ({len(rows)})")
        self.count_btn.setEnabled(self.can("approve"))

    @guard("counting the scan")
    def count_selected(self):
        r = selected_rows(self.views["duplicates"])
        if not r:
            info(self, "Please select the scan you want to count first.")
            return
        resolve_duplicate(self.db, r[0]["scan_id"], self.win.user["username"])
        self.win.refresh_all()


# ---------------------------------------------------------------- Audit trail
class TrailPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(10)
        top = QHBoxLayout()
        top.addLayout(page_header("Audit Trail", "Every scan, and everything the administrator has done"))
        top.addStretch()
        top.addWidget(label("Cycle:", "muted"))
        self.combo = CycleCombo(self.db, include_all=True)
        self.combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.combo)
        lay.addLayout(top)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search...")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(260)
        bar.addWidget(self.search)
        self.export = btn("Export this table to Excel", "primary")
        bar.addWidget(self.export)
        bar.addStretch()
        lay.addLayout(bar)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self.sm = TableModel([("c0", "Scanned at", "text"), ("c1", "Cycle", "text"), ("c2", "Asset", "int"), ("c3", "Description", "text"),
                              ("c4", "Auditor", "text"), ("c5", "Result", "text"), ("c6", "Location", "text"), ("c7", "Condition", "text"),
                              ("c8", "Remarks", "text"), ("c9", "Entry method", "text"), ("c10", "Superseded", "text"),
                              ("c11", "Duplicate state", "text"), ("c12", "Imported from", "text")],
                             bg=lambda r, k: "#F1F5F9" if r.get("c10") == "Yes" else None)
        self.sv, self.sp = make_table(self.sm, multi=False)
        self.tabs.addTab(self.sv, "Scans")
        self.am = TableModel([("ts", "When", "text"), ("user", "User", "text"), ("action", "Action", "text"), ("detail", "Detail", "text")])
        self.av, self.ap = make_table(self.am, multi=False)
        self.tabs.addTab(self.av, "Admin activity")
        self.search.textChanged.connect(lambda t: (self.sp.set_text(t), self.ap.set_text(t)))
        self.export.clicked.connect(self.do_export)

    def refresh(self):
        self.combo.reload()
        hdr, rows = trail_table(self.db, self.combo.cid())
        self.sm.set_rows([{f"c{i}": v for i, v in enumerate(r)} for r in rows])
        autosize(self.sv, self.sm)
        self.am.set_rows([dict(r) for r in self.db.q("SELECT * FROM activity ORDER BY id DESC LIMIT 5000")])
        autosize(self.av, self.am)
        self.tabs.setTabText(0, f"Scans ({len(rows):,})")

    @guard("exporting the audit trail")
    def do_export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export", f"Audit_Trail_{today_iso()}.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        with busy(self.win, "Exporting to Excel"):
            if self.tabs.currentIndex() == 0:
                hdr, rows = trail_table(self.db, self.combo.cid())
                export_table_excel(path, "Audit Trail", hdr, rows)
            else:
                export_table_excel(path, "Admin Activity", ["When", "User", "Action", "Detail"],
                                   [[r["ts"], r["user"], r["action"], r["detail"]] for r in self.db.q("SELECT * FROM activity ORDER BY id DESC")])
            self.db.log(self.win.user["username"], "Audit trail exported", os.path.basename(path))
        info(self, f"Saved:\n{path}")


# ---------------------------------------------------------------- Reports
class ReportsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(12)
        top = QHBoxLayout()
        top.addLayout(page_header("Reports", "Excel, PDF and export files"))
        top.addStretch()
        top.addWidget(label("Cycle:", "muted"))
        self.combo = CycleCombo(self.db)
        top.addWidget(self.combo)
        lay.addLayout(top)
        for title, text, label_, fn in (
                ("Excel audit report", "Summary, results, not yet audited, not found, location differences, not in register, "
                                       "sold/disposed found, duplicates, audit trail and admin activity.", "Create Excel report...", self.excel),
                ("PDF audit report", "Landscape A4 with key figures, progress by branch, exception sections and sign-off lines.",
                 "Create PDF report...", self.pdf),
                ("Register export", "The whole register with last audited date, result and auditor.", "Export register...", self.reg),
                ("Audit trail export", "Every scan with who, when, result, location, condition, remarks and entry method.",
                 "Export audit trail...", self.trail)):
            c = card(QHBoxLayout())
            v = QVBoxLayout()
            v.addWidget(label(title, "h3"))
            v.addWidget(label(text, "muted", True))
            c.layout().addLayout(v, 1)
            b = btn(label_, "primary")
            b.clicked.connect(fn)
            c.layout().addWidget(b)
            lay.addWidget(c)
        lay.addStretch()

    def refresh(self):
        self.combo.reload()

    def _cycle(self):
        cid = self.combo.cid()
        if cid is None:
            raise UserError("Please create an audit cycle first (Audit Cycles page).")
        return cid

    @guard("creating the Excel report")
    def excel(self):
        cid = self._cycle()
        name = self.db.one("SELECT name FROM cycles WHERE id=?", (cid,))["name"]
        path, _ = QFileDialog.getSaveFileName(self, "Save Excel report", f"Audit_Report_{re.sub(r'[^A-Za-z0-9]+', '_', name)}_{today_iso()}.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        with busy(self.win, "Creating the Excel audit report"):
            export_audit_excel(self.db, cid, path, self.win.user["full_name"])
        info(self, f"The Excel report was saved:\n{path}")

    @guard("creating the PDF report")
    def pdf(self):
        cid = self._cycle()
        name = self.db.one("SELECT name FROM cycles WHERE id=?", (cid,))["name"]
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF report", f"Audit_Report_{re.sub(r'[^A-Za-z0-9]+', '_', name)}_{today_iso()}.pdf", "PDF (*.pdf)")
        if not path:
            return
        with busy(self.win, "Creating the PDF audit report"):
            export_audit_pdf(self.db, cid, path, self.win.user["full_name"])
        info(self, f"The PDF report was saved:\n{path}")

    @guard("exporting the register")
    def reg(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export register", f"Fixed_Asset_Register_{today_iso()}.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        with busy(self.win, "Exporting the register"):
            export_register_excel(self.db, path, self.win.user["username"])
        info(self, f"Saved:\n{path}")

    @guard("exporting the audit trail")
    def trail(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export audit trail", f"Audit_Trail_{today_iso()}.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        with busy(self.win, "Exporting the audit trail"):
            hdr, rows = trail_table(self.db, None)
            export_table_excel(path, "Audit Trail", hdr, rows)
            self.db.log(self.win.user["username"], "Audit trail exported", os.path.basename(path))
        info(self, f"Saved:\n{path}")


# ---------------------------------------------------------------- Users
class UsersPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(10)
        lay.addLayout(page_header("Users", "Auditors sign in on the phone page; staff and the administrator sign in here"))
        row = QHBoxLayout()
        self.b_add = btn("Add user...", "primary")
        self.b_reset = btn("Reset password...")
        self.b_toggle = btn("Activate / deactivate")
        for b in (self.b_add, self.b_reset, self.b_toggle):
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        f = QFrame()
        f.setObjectName("banner")
        fl = QHBoxLayout(f)
        fl.addWidget(label("<b>Reminder:</b> after adding an auditor, resetting a password or deactivating an account, "
                           "export a new phone package (Audit Cycles) and send it to the auditors. Phones only know the logins in their package.", None, True))
        lay.addWidget(f)
        self.model = TableModel([("username", "Username", "text"), ("full_name", "Full name", "text"), ("role_label", "Account type", "text"),
                                 ("status", "Status", "text"), ("created_at", "Created", "text")],
                                bg=lambda r, k: "#F1F5F9" if r["status"] != "Active" else None)
        self.view, _ = make_table(self.model, multi=False)
        lay.addWidget(self.view, 1)
        self.b_add.clicked.connect(self.add)
        self.b_reset.clicked.connect(self.reset)
        self.b_toggle.clicked.connect(self.toggle)

    def refresh(self):
        rows = []
        for r in self.db.q("SELECT * FROM users ORDER BY role, username"):
            d = dict(r)
            d["role_label"] = {"admin": "Administrator", "staff": "Staff (desktop)", "auditor": "Auditor (phone)"}[r["role"]]
            d["status"] = "Active" if r["active"] else "Deactivated"
            rows.append(d)
        self.model.set_rows(rows)
        autosize(self.view, self.model)
        ok = self.can("users")
        for b in (self.b_add, self.b_reset, self.b_toggle):
            b.setEnabled(ok)

    def _sel(self):
        r = selected_rows(self.view)
        if not r:
            raise UserError("Please select a user in the table first.")
        return r[0]

    @guard("adding the user")
    def add(self):
        dlg = AddUserDialog(self, self.db)
        if dlg.exec():
            self.db.log(self.win.user["username"], "User added", f"{dlg.user.text().strip().lower()} ({dlg.role.currentData()})")
            self.win.refresh_all()
            info(self, "The user was added.\n\nRemember to export a new phone package so the phones get the new login.")

    @guard("resetting the password")
    def reset(self):
        u = self._sel()
        pw, ok = QInputDialog.getText(self, "Reset password", f"New password for {u['username']} (6+ characters):", QLineEdit.EchoMode.Password)
        if not ok:
            return
        self.db.set_password(u["username"], pw)
        self.db.log(self.win.user["username"], "Password reset", u["username"])
        info(self, "The password was reset.\n\nExport a new phone package so the phones get the new password.")

    @guard("changing the account")
    def toggle(self):
        u = self._sel()
        if u["username"] == self.win.user["username"]:
            raise UserError("You cannot deactivate the account you are signed in with.")
        new = 0 if u["active"] else 1
        self.db.ex("UPDATE users SET active=? WHERE username=?", (new, u["username"]))
        self.db.commit()
        self.db.log(self.win.user["username"], "User activated" if new else "User deactivated", u["username"])
        self.win.refresh_all()
        info(self, f"The account '{u['username']}' is now {'active' if new else 'deactivated'}.\n\nExport a new phone package so phones are updated.")


# ---------------------------------------------------------------- Settings
class SettingsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 20, 26, 18)
        outer.addLayout(page_header("Settings", "Approval rules, condition choices, audit scope and your password"))
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("content")
        grid = QGridLayout(inner)
        grid.setSpacing(12)
        # approval fields
        self.c_appr = card()
        self.c_appr.layout().addWidget(label("Fields that need approval when they change", "h3"))
        self.c_appr.layout().addWidget(label("Tick the fields. A difference in a ticked field is staged for your approval. "
                                             "Unticked fields (such as the valuation figures) refresh automatically.", "muted", True))
        self.appr = QListWidget()
        for k in FIELD_KEYS:
            if k == "asset_no":
                continue
            it = QListWidgetItem(FIELD_LABEL[k] + ("   (valuation roll-forward)" if k in ROLL_FIELDS else ""))
            it.setData(Qt.ItemDataRole.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            self.appr.addItem(it)
        self.c_appr.layout().addWidget(self.appr)
        r = QHBoxLayout()
        b1, b2 = btn("Save", "primary"), btn("Reset to default")
        b1.clicked.connect(self.save_appr)
        b2.clicked.connect(self.reset_appr)
        r.addWidget(b1)
        r.addWidget(b2)
        r.addStretch()
        self.c_appr.layout().addLayout(r)
        self.admin_widgets = [self.c_appr]
        grid.addWidget(self.c_appr, 0, 0, 2, 1)
        # conditions
        self.c_cond = card()
        self.c_cond.layout().addWidget(label("Condition choices (phone page)", "h3"))
        self.cond = QListWidget()
        self.cond.setMaximumHeight(170)
        self.c_cond.layout().addWidget(self.cond)
        r = QHBoxLayout()
        self.cond_new = QLineEdit()
        self.cond_new.setPlaceholderText("New condition...")
        a, d, s, rs = btn("Add"), btn("Remove selected"), btn("Save", "primary"), btn("Reset to default")
        a.clicked.connect(self.cond_add)
        d.clicked.connect(lambda: [self.cond.takeItem(self.cond.row(i)) for i in self.cond.selectedItems()])
        s.clicked.connect(self.save_cond)
        rs.clicked.connect(self.reset_cond)
        r.addWidget(self.cond_new, 1)
        for b in (a, d, s, rs):
            r.addWidget(b)
        self.c_cond.layout().addLayout(r)
        grid.addWidget(self.c_cond, 0, 1)
        # scope
        self.c_scope = card()
        self.c_scope.layout().addWidget(label("Audit scope - asset statuses included", "h3"))
        self.c_scope.layout().addWidget(label("Applies to cycles created from now on (existing cycles keep their scope).", "muted", True))
        self.scope = QListWidget()
        self.scope.setMaximumHeight(130)
        self.c_scope.layout().addWidget(self.scope)
        b = btn("Save", "primary")
        b.clicked.connect(self.save_scope)
        self.c_scope.layout().addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        grid.addWidget(self.c_scope, 1, 1)
        self.admin_widgets += [self.c_cond, self.c_scope]
        # password
        c = card()
        c.layout().addWidget(label("Change my password", "h3"))
        form = QFormLayout()
        self.old = QLineEdit()
        self.new1 = QLineEdit()
        self.new2 = QLineEdit()
        for e in (self.old, self.new1, self.new2):
            e.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Current password", self.old)
        form.addRow("New password (6+ characters)", self.new1)
        form.addRow("Confirm new password", self.new2)
        c.layout().addLayout(form)
        b = btn("Change password", "primary")
        b.clicked.connect(self.change_pw)
        c.layout().addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        grid.addWidget(c, 2, 0, 1, 2)
        grid.setRowStretch(3, 1)
        sc.setWidget(inner)
        outer.addWidget(sc, 1)

    def refresh(self):
        admin = self.can("settings")
        for w in self.admin_widgets:
            w.setVisible(admin)
        chosen = set(self.db.approval_fields())
        for i in range(self.appr.count()):
            it = self.appr.item(i)
            it.setCheckState(Qt.CheckState.Checked if it.data(Qt.ItemDataRole.UserRole) in chosen else Qt.CheckState.Unchecked)
        self.cond.clear()
        for c in self.db.conditions():
            it = QListWidgetItem(c)
            self.cond.addItem(it)
        self.scope.clear()
        cur = set(s.lower() for s in self.db.scope_statuses())
        statuses = sorted({r["status"] for r in self.db.q("SELECT DISTINCT status FROM assets WHERE status<>''")} |
                          set(self.db.scope_statuses()), key=str.casefold)
        for s in statuses:
            it = QListWidgetItem(s)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if s.lower() in cur else Qt.CheckState.Unchecked)
            self.scope.addItem(it)

    @guard("saving the settings")
    def save_appr(self):
        fields = [self.appr.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.appr.count())
                  if self.appr.item(i).checkState() == Qt.CheckState.Checked]
        self.db.set_setting("approval_fields", fields)
        self.db.log(self.win.user["username"], "Settings changed", f"Fields needing approval: {len(fields)} selected")
        info(self, "Saved.")

    @guard("resetting the settings")
    def reset_appr(self):
        self.db.set_setting("approval_fields", DEFAULT_APPROVAL_FIELDS)
        self.db.log(self.win.user["username"], "Settings changed", "Fields needing approval reset to default")
        self.refresh()
        info(self, "The list was reset to the default.")

    def cond_add(self):
        t = self.cond_new.text().strip()
        if t:
            self.cond.addItem(QListWidgetItem(t))
            self.cond_new.clear()

    @guard("saving the conditions")
    def save_cond(self):
        items = [self.cond.item(i).text().strip() for i in range(self.cond.count()) if self.cond.item(i).text().strip()]
        if not items:
            raise UserError("There must be at least one condition choice.")
        self.db.set_setting("conditions", items)
        self.db.log(self.win.user["username"], "Settings changed", "Condition choices: " + ", ".join(items))
        info(self, "Saved. Export a new phone package so the phones get the new choices.")

    @guard("resetting the conditions")
    def reset_cond(self):
        self.db.set_setting("conditions", DEFAULT_CONDITIONS)
        self.refresh()

    @guard("saving the audit scope")
    def save_scope(self):
        sel = [self.scope.item(i).text() for i in range(self.scope.count()) if self.scope.item(i).checkState() == Qt.CheckState.Checked]
        if not sel:
            raise UserError("Please tick at least one status.")
        self.db.set_setting("scope_statuses", sel)
        self.db.log(self.win.user["username"], "Settings changed", "Audit scope: " + ", ".join(sel))
        info(self, "Saved. It applies to cycles you create from now on.")

    @guard("changing the password")
    def change_pw(self):
        u = self.db.authenticate(self.win.user["username"], self.old.text())
        if not u:
            raise UserError("The current password is not correct.")
        if self.new1.text() != self.new2.text():
            raise UserError("The two new passwords do not match.")
        self.db.set_password(u["username"], self.new1.text())
        self.db.log(u["username"], "Password changed", "")
        for e in (self.old, self.new1, self.new2):
            e.clear()
        info(self, "Your password was changed.")


# ---------------------------------------------------------------- Main window
PAGES = [("Dashboard", DashboardPage), ("Fixed Asset Register", RegisterPage), ("Uploads && Approvals", UploadsPage),
         ("Audit Cycles", CyclesPage), ("Exceptions", ExceptionsPage), ("Audit Trail", TrailPage),
         ("Reports", ReportsPage), ("Users", UsersPage), ("Settings", SettingsPage)]


class MainWindow(QMainWindow):
    def __init__(self, db, user):
        super().__init__()
        self.db = db
        self.user = user
        self.signed_out = False
        self.setWindowTitle(APP_NAME)
        self.resize(1480, 900)
        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(250)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 14)
        sl.setSpacing(4)
        sl.addWidget(label("Fixed Asset Audit", "brand"))
        sl.addWidget(label("Administrator desktop", "brandSub"))
        sl.addSpacing(14)
        self.stack = QStackedWidget()
        self.navs = []
        self.pages = {}
        for i, (name, cls) in enumerate(PAGES):
            if name == "Users" and not self.can("users"):
                self.pages[name] = None
                continue
            b = QPushButton(name)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, n=name: self.go(n))
            sl.addWidget(b)
            self.navs.append((name, b))
            p = cls(self)
            self.pages[name] = p
            self.stack.addWidget(p)
            if name == "Uploads && Approvals":
                self.badge = QLabel("0", b)
                self.badge.setObjectName("badge")
                self.badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                self.badge.hide()
                self.nav_up = b
        sl.addStretch()
        sl.addWidget(label(f"Signed in as <b>{user['full_name']}</b><br><span style='color:#8FA6C7'>{user['role'].capitalize()}</span>", "signed"))
        so = QPushButton("Sign out")
        so.setObjectName("signout")
        so.setCursor(Qt.CursorShape.PointingHandCursor)
        so.clicked.connect(self.sign_out)
        sl.addWidget(so)
        sl.addSpacing(6)
        sl.addWidget(label(CREDIT, "credit"))
        h.addWidget(side)
        h.addWidget(self.stack, 1)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready")
        self.go("Dashboard")

    def can(self, what):
        role = self.user["role"]
        if role == "admin":
            return True
        return what in ("view", "upload")  # staff: view and upload only

    def go(self, name):
        for n, b in self.navs:
            b.setChecked(n == name)
        p = self.pages[name]
        self.stack.setCurrentWidget(p)
        try:
            with busy(self, f"Opening {name.replace('&&', '&')}"):
                p.refresh()
        except Exception as e:
            self.db.rollback()
            show_error(self, "opening this page", e)

    def refresh_all(self):
        cur = self.stack.currentWidget()
        with busy(self, "Refreshing"):
            for p in self.pages.values():
                if p is not None and (p is cur or p.isVisible() or p is self.pages["Uploads && Approvals"]):
                    p.refresh()
        self.update_badge()

    def update_badge(self):
        _, a, _ = register_counts(self.db)
        _, b, _ = branch_counts(self.db)
        n = a + b
        if hasattr(self, "badge"):
            self.badge.setText(f"{n:,}")
            self.badge.setVisible(n > 0)
            self.badge.adjustSize()
            self.badge.move(self.nav_up.width() - self.badge.width() - 12, (self.nav_up.height() - self.badge.height()) // 2)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.update_badge()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.update_badge)

    def sign_out(self):
        self.db.log(self.user["username"], "Signed out", "")
        self.signed_out = True
        self.close()


def main():
    sys.excepthook = lambda t, v, tb: (log_error(), QMessageBox.critical(None, APP_NAME,
                                       "Sorry, something unexpected went wrong. Nothing has been damaged. "
                                       "Please try again; if it keeps happening, send the file 'error.log' to your support person."))
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    f = QFont(FONT_FAMILY, 10)
    app.setFont(f)
    db = DB(data_dir() / "fixed_asset_audit.db")
    if db.user_count() == 0:
        dlg = FirstRunDialog(db)
        if not dlg.exec():
            return 0
    while True:
        dlg = LoginDialog(db)
        if not dlg.exec():
            return 0
        win = MainWindow(db, dlg.user)
        win.show()
        app.exec()
        if not win.signed_out:
            return 0


if __name__ == "__main__":
    sys.exit(main())
