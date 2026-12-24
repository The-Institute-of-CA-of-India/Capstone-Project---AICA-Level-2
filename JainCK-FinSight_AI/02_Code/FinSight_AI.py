#!/usr/bin/env python3
"""FinSight AI | Local-first Capstone prototype, version 0.3.4.
Run: python FinSight_AI.py
Start with Start_FinSight_AI.bat (Windows) or python launch.py: the launcher installs every library on first run.
No records are loaded automatically. Separate synthetic example files are provided. Reads .xlsx uploads only.
SQLite is for single-host use. This loopback prototype is NOT a production server.
"""

from __future__ import annotations
import argparse, collections, contextlib, contextvars, shutil, datetime as dt, decimal, hashlib, hmac, html, io, json, os, re, secrets, sqlite3, sys, time, traceback, urllib.error, urllib.parse, urllib.request, uuid, webbrowser, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    from fastapi import FastAPI, Request
    from fastapi.responses import HTMLResponse, RedirectResponse, Response
    import uvicorn, openpyxl
except ImportError as e:
    print("Missing dependency:", e)
    print(
        "Start the program with Start_FinSight_AI.bat, or: python launch.py. It installs every library automatically."
    )
    raise SystemExit(1)

VERSION = "0.3.4"
D = decimal.Decimal
ZERO = D(0)
MAX_UPLOAD = 40 * 1024 * 1024
MAX_RAW = 300 * 1024 * 1024
MAX_ROWS = 100000
MAX_COLS = 400
TODAY = lambda: dt.date.today().isoformat()
NOW = lambda: dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
CONFIG = Path(os.environ.get("FINSIGHT_CONFIG", str(Path.home() / ".finsight_ai_v3" / "config.json"))).expanduser()
DATE_STYLE = contextvars.ContextVar("date_style", default="DMY")
ROOT: Path | None = None
DB: Path | None = None
app = FastAPI(title="FinSight AI", docs_url=None, redoc_url=None, openapi_url=None)


class InputError(Exception):
    pass


class Pct(decimal.Decimal):
    """A percentage (or percentage-point difference) kept numeric so that Excel receives a real number."""

    pp = False


def pct(v, pp=False):
    if v is None:
        return None
    x = Pct(v)
    x.pp = pp
    return x


def esc(x):
    return html.escape(str("" if x is None else x), quote=True)


def norm(x):
    return re.sub(r"[^a-z0-9]", "", str(x or "").lower())


def sval(x):
    if x is None:
        return ""
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    if isinstance(x, (dt.datetime, dt.date)):
        return x.isoformat()[:10]
    return str(x).strip()


def money(x, blank=False):
    if x is None or str(x).strip() == "":
        if blank:
            return ZERO
        raise InputError("Required amount is blank")
    if blank and str(x).strip() in ("-", "–", "—"):
        return ZERO  # accounting-format dash for nil
    try:
        s = str(x).strip().replace(",", "")
        s = "-" + s[1:-1] if s.startswith("(") and s.endswith(")") else s
        v = D(s)
        if not v.is_finite() or abs(v) > D("1000000000000000"):
            raise ValueError()
        return v
    except Exception:
        raise InputError("Invalid numeric amount: " + sval(x)[:60])


def iso(x, blank=False):
    if x is None or sval(x) == "":
        if blank:
            return ""
        raise InputError("Required date is blank")
    if isinstance(x, (dt.date, dt.datetime)):
        return x.isoformat()[:10]
    s = sval(x)
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    raise InputError("Invalid date: " + s[:40] + " (use ISO or day/month/year)")


def date_view(x):
    if isinstance(x, (dt.date, dt.datetime)):
        x = x.isoformat()[:10]
    if isinstance(x, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", x):
        try:
            return dt.date.fromisoformat(x).strftime("%d/%m/%Y") if DATE_STYLE.get() == "DMY" else x
        except ValueError:
            return x
    return x


def date_field(date):
    return inp("date", date_view(date), "text", 'placeholder="DD/MM/YYYY or YYYY-MM-DD" required')


def dec(x):
    return money(x, True)


def fmt(x, places=2):
    if x is None:
        return "N/A"
    if not isinstance(x, D):
        x = D(str(x))
    if isinstance(x, Pct):
        t = f"{abs(x):,.2f}" + (" pp" if x.pp else "%")
        return "(" + t + ")" if x < 0 else t
    return ("(" + f"{abs(x):,.{places}f}" + ")") if x < 0 else f"{x:,.{places}f}"


def ratio(a, b, mul=1):
    return a / b * mul if b > 0 else None


def varpct(a, b):
    return (a - b) / abs(b) * 100 if b else None


def js(obj):
    return json.dumps(obj, ensure_ascii=False, default=str)


def hashed(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 420000).hex()


def verify_pw(password, stored):
    try:
        return hmac.compare_digest(hashed(password, stored.split("$")[0]), stored)
    except Exception:
        return False


def mkdir(path):
    path.mkdir(parents=True, exist_ok=True)


def set_root(path):
    global ROOT, DB
    ROOT = Path(path).expanduser().resolve()
    mkdir(ROOT)
    for d in ("database", "imports", "staging", "backups", "exports"):
        mkdir(ROOT / d)
    DB = ROOT / "database" / "finsight.sqlite3"
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE,password TEXT NOT NULL,role TEXT NOT NULL,companies TEXT NOT NULL,bus TEXT NOT NULL,divs TEXT NOT NULL,employee TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1,forcechange INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER,csrf TEXT,expires INTEGER);
        CREATE TABLE IF NOT EXISTS master(entity TEXT,code TEXT,data TEXT,PRIMARY KEY(entity,code));
        CREATE TABLE IF NOT EXISTS batches(id TEXT PRIMARY KEY,kind TEXT,company TEXT,period TEXT,version TEXT,filename TEXT,checksum TEXT,created TEXT,created_by TEXT,active INTEGER,reason TEXT,warning TEXT,rows INTEGER);
        CREATE TABLE IF NOT EXISTS facts(batch TEXT,rownum INTEGER,data TEXT,PRIMARY KEY(batch,rownum));
        CREATE INDEX IF NOT EXISTS batches_find ON batches(kind,company,period,version,active);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,ts TEXT,user TEXT,action TEXT,detail TEXT);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS stages(id TEXT PRIMARY KEY,user TEXT,kind TEXT,filename TEXT,company TEXT,period TEXT,version TEXT,created TEXT,plan TEXT,control TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS mappings(signature TEXT PRIMARY KEY,data TEXT);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY,kind TEXT,identity TEXT,company TEXT,created TEXT,user TEXT,body TEXT);
        """)
        c.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", ("ageing", js([30, 60, 90, 120, 180, 365])))
        c.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", ("inventory_tolerance", "0.05"))
        c.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", ("ai_model", ""))
        c.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", ("ai_mode", "off"))
        c.execute(
            "INSERT OR IGNORE INTO settings VALUES (?,?)", ("n8n_url", "http://127.0.0.1:5678/webhook/finsight-brief")
        )
        cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
        if "date_format" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN date_format TEXT NOT NULL DEFAULT 'DMY'")
        if "control" not in {r["name"] for r in c.execute("PRAGMA table_info(stages)")}:
            c.execute("ALTER TABLE stages ADD COLUMN control TEXT NOT NULL DEFAULT ''")
        c.execute("INSERT OR IGNORE INTO settings VALUES ('environment','DEMO')")
        # The audit trail is append-only: the application never edits or deletes it, including on reset.
        for op in ("UPDATE", "DELETE"):
            c.execute(
                f"CREATE TRIGGER IF NOT EXISTS audit_no_{op.lower()} BEFORE {op} ON audit BEGIN SELECT RAISE(ABORT,'audit trail is append-only'); END"
            )
        if "ai_access" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN ai_access INTEGER NOT NULL DEFAULT 0")
        c.execute(
            "CREATE TABLE IF NOT EXISTS ai_usage(id INTEGER PRIMARY KEY,ts TEXT,user_id INTEGER,company TEXT,bu TEXT,division TEXT,outcome TEXT)"
        )


@contextlib.contextmanager
def conn():
    if DB is None:
        raise InputError("Complete first-run setup")
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=30000")
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def setting(k, default=""):
    with conn() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
    return r[0] if r else default


def audit(c, user, action, detail=""):
    c.execute("INSERT INTO audit(ts,user,action,detail) VALUES(?,?,?,?)", (NOW(), user, action, detail[:4000]))


def masters():
    out = collections.defaultdict(dict)
    with conn() as c:
        for r in c.execute("SELECT * FROM master"):
            out[r["entity"]][r["code"]] = json.loads(r["data"])
    return out


def user(req):
    if DB is None:
        return None
    token = req.cookies.get("fs_session", "")
    if not token:
        return None
    with conn() as c:
        r = c.execute(
            "SELECT u.*,s.csrf FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.active=1",
            (hashlib.sha256(token.encode()).hexdigest(), int(time.time())),
        ).fetchone()
        return dict(r) if r else None


def allow(u, roles):
    return u and u["role"] in roles


ADMIN = {"Administrator"}
IMPORTERS = {"Administrator", "CFO", "Finance User"}
ROLES = [
    "Administrator",
    "CFO",
    "CEO",
    "COO",
    "BU Head",
    "Division Manager",
    "Sales Executive",
    "Finance User",
    "Viewer",
]


def csvset(s):
    return {x.strip() for x in str(s or "").split(",") if x.strip()}


def company_ok(u, co):
    return bool(u and (u["role"] == "Administrator" or "*" in csvset(u["companies"]) or co in csvset(u["companies"])))


def scope(u, row, kind, m):
    co = row.get("company", "")
    dv = row.get("division", "")
    if not company_ok(u, co):
        return False
    if u["role"] in ("Administrator", "CFO", "CEO", "COO", "Finance User"):
        # Explicit BU/division restriction is honoured for broad roles, unless blank.
        b, d = csvset(u["bus"]), csvset(u["divs"])
        return (not b or "*" in b or m["division"].get(dv, {}).get("bu") in b) and (not d or "*" in d or dv in d)
    if u["role"] == "BU Head":
        return m["division"].get(dv, {}).get("bu") in csvset(u["bus"])
    if u["role"] == "Division Manager":
        return dv in csvset(u["divs"])
    if u["role"] == "Viewer":
        return dv in csvset(u["divs"]) or m["division"].get(dv, {}).get("bu") in csvset(u["bus"])
    if u["role"] == "Sales Executive" and kind in ("ar", "ap"):
        if not u["employee"] or m["employee"].get(u["employee"], {}).get("status", "").lower() != "active":
            return False
        e = row.get("employee", "")
        assignment = m["employee"].get(e, {}).get("assigned", e)
        if str(m["employee"].get(assignment, {}).get("status", "")).lower() != "active":
            assignment = e
        return e == u["employee"] or (kind == "ar" and assignment == u["employee"])
    return False


def csrf(u, f):
    if not u or not hmac.compare_digest(str(f.get("csrf", "")), u["csrf"]):
        raise InputError("Request expired; reload the page and try again.")


def csrf_html(u):
    return '<input type="hidden" name="csrf" value="' + esc(u["csrf"]) + '">' if u else ""


def redirect(path):
    return RedirectResponse(path, status_code=303)


def getlist(q, k):
    return q.getlist(k) if hasattr(q, "getlist") else []


# Canonical field names are schema identifiers, not preloaded master data.
MASTER = {
    "account": (
        "P&L Accounts",
        ["code", "name", "subgroup", "type", "group", "status"],
        ["code", "name", "subgroup", "group"],
    ),
    "subgroup": ("GL Sub Group", ["code", "name", "group", "group_name", "order"], ["code", "name", "group"]),
    "group": ("GL Main Group", ["code", "name", "order"], ["code", "name"]),
    "division": ("Division", ["code", "name", "type", "bu", "bu_name", "status"], ["code", "name", "bu"]),
    "bu": ("Business Unit", ["code", "name", "type", "status"], ["code", "name"]),
    "employee": (
        "Employee",
        ["code", "name", "short_name", "division", "division_name", "category", "status", "assigned"],
        ["code", "name", "division"],
    ),
    "customer": (
        "Customer",
        ["code", "name", "country", "type", "status", "credit_limit", "credit_days", "grade", "risk"],
        ["code", "name", "grade"],
    ),
    "supplier": (
        "Supplier",
        ["code", "name", "country", "type", "status", "credit_limit", "credit_days", "sensitivity"],
        ["code", "name"],
    ),
    "role": ("Role", ["code", "name", "description"], ["code", "name"]),
    "company": (
        "Company",
        ["code", "name", "currency", "fy_start", "country", "status"],
        ["code", "name", "currency", "fy_start"],
    ),
    "exchange": (
        "Exchange Rate",
        ["code", "iso", "name", "currency", "rate", "status", "effective"],
        ["code", "iso", "currency", "rate", "effective"],
    ),
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
SCHEMAS = {
    "budget": (
        ["division", "account", "annual"] + [m.lower() for m in MONTHS] + ["diff", "version", "year", "company"],
        ["division", "account", "annual"] + [m.lower() for m in MONTHS],
    ),
    "actual": (["account", "name", "subgroup", "date", "company"], ["account"]),
    "ar": (
        [
            "doc",
            "date",
            "customer",
            "currency",
            "po",
            "so",
            "amount",
            "outstanding",
            "due",
            "delay",
            "currency2",
            "rate",
            "amount_fc",
            "outstanding_fc",
            "employee",
            "division",
            "discrepancy",
            "mdr",
            "lc",
            "terms",
            "reference",
            "remarks",
            "followup",
            "grade",
            "company",
            "company2",
            "report_date",
        ],
        ["doc", "date", "customer", "outstanding", "division", "employee"],
    ),
    "ap": (
        [
            "doc",
            "date",
            "supplier",
            "currency",
            "po",
            "supplier_invoice",
            "supplier_date",
            "amount",
            "outstanding",
            "due",
            "delay",
            "currency2",
            "rate",
            "amount_fc",
            "outstanding_fc",
            "credit_days",
            "terms",
            "so",
            "employee",
            "division",
            "company",
            "report_date",
        ],
        ["doc", "date", "supplier", "outstanding", "division", "employee"],
    ),
    "inventory": (
        [
            "item",
            "name",
            "legacy",
            "division",
            "brand",
            "unit",
            "quantity",
            "value",
            "category",
            "type",
            "description",
            "company",
            "report_date",
        ],
        ["item", "name", "division", "quantity", "value", "unit"],
    ),
}
NAMES = {
    "master": "Master workbook",
    "budget": "Annual budget",
    "actual": "Cumulative actuals",
    "ar": "Accounts receivable",
    "ap": "Accounts payable",
    "inventory": "Inventory",
}
ALIASES = {
    "account": ["Account Code", "GL Account Code", "Code"],
    "name": [
        "Account Name",
        "Particulars",
        "Item Name",
        "Employee Name",
        "Customer Name",
        "Supplier Name",
        "Company Name",
        "Division Name",
        "BU Name",
        "Sub Group Name",
        "Main Group Name",
        "Role Name",
        "Currency Name",
    ],
    "subgroup": ["Sub Group Code", "Sub Group", "Group"],
    "group": ["Main Group Code", "Main Group"],
    "status": [
        "GL Status",
        "Account Status",
        "Division Status",
        "BU Status",
        "Company Status",
        "Employee Status",
        "Active Status",
    ],
    "type": ["Account Type", "Division Type", "BU Type", "Prod. Type", "Product Type"],
    "bu": ["BU Code", "Business Unit"],
    "bu_name": ["BU Name"],
    "group_name": ["Main Group Name"],
    "order": ["Display Order"],
    "short_name": ["Employee Short Name"],
    "division": ["Division Code", "Div Code"],
    "division_name": ["Division Name", "Div Name"],
    "category": ["Employee Category", "Prod. Category", "Product Category"],
    "assigned": ["Assigned Employee Code"],
    "credit_limit": ["Credit Limit"],
    "credit_days": ["Credit Period Days", "Credit Days"],
    "grade": ["Customer Grade", "Customer Group", "Account Classification"],
    "risk": ["Indicative Credit Risk"],
    "sensitivity": ["Payment Sensitivity", "Account Sensitiveness"],
    "currency": ["Base Currency", "Inv Curr", "Curr", "Invoice Currency", "Currency"],
    "iso": ["Currency ISO Code", "Currency Symbol"],
    "fy_start": ["FY Start Month"],
    "rate": ["Ex. Rate", "Exch. Rate", "Exchange Rate"],
    "effective": ["Effective Date"],
    "annual": ["Yearly Budget", "Annual Budget"],
    "year": ["Year Ended", "Financial Year"],
    "company": ["Company Code", "Company Copde", "Cmpany Code"],
    "company2": ["Second Company Code"],
    "doc": ["Doc. No.", "Document No.", "Document Number"],
    "date": ["As on Date", "Date", "Document Date", "Invoice Date"],
    "report_date": ["Reporting Date", "As on Date"],
    "customer": ["Customer Code"],
    "supplier": ["Supplier Code"],
    "po": ["Customer PO No", "Our PO No", "PO Number"],
    "so": ["SO No.", "SO Number"],
    "supplier_invoice": ["Supplier Inv. No.", "S.Inv. No."],
    "supplier_date": ["Supplier Inv. Date"],
    "amount": ["Invoice Amt (QAR)", "Invoice Amount", "Invoice Amount (Base Currency)"],
    "outstanding": ["Outstanding (QAR)", "Outstanding", "Outstanding Amount (Base Currency)"],
    "due": ["Due Date"],
    "currency2": ["Second Currency"],
    "amount_fc": ["Invoice Amt FC", "Invoice Amt in Foreign Currency"],
    "outstanding_fc": [
        "Outstanding FC",
        "Outstanding Amt in Foreign Currency",
        "Outstanding Amt in Foreign Currency",
        "Outstanding Amt in FC",
    ],
    "employee": ["Employee Code"],
    "discrepancy": ["Discrepancy Type"],
    "mdr": ["MDR Type"],
    "lc": ["LC No."],
    "terms": ["Agreed Payment Terms"],
    "reference": ["Your Reference"],
    "followup": ["Follow-up Remarks"],
    "item": ["Item Code"],
    "legacy": ["Focus7 Code"],
    "unit": ["Unit", "UOM"],
    "value": ["Stock Value"],
    "description": ["Detailed Description", "Detailed Descreption", "Description"],
}
CODE_ALIAS = {
    "account": ["Account Code"],
    "subgroup": ["Sub Group Code"],
    "group": ["Main Group Code"],
    "division": ["Division Code", "Div Code"],
    "bu": ["BU Code"],
    "employee": ["Employee Code"],
    "customer": ["Customer Code", "Account Code"],
    "supplier": ["Supplier Code", "Account Code"],
    "role": ["Role Code"],
    "company": ["Company Code"],
    "exchange": ["Currency Code"],
}


def bucket_field(s):
    s = str(s).strip()
    match = re.fullmatch(
        r"(?:bucket:)?\s*(\d+\s*[-–]\s*\d+|>\s*\d+|above\s*\d+)\s*(?:[: ]\s*)(qty|quantity|value|val)", s, re.I
    )
    if not match:
        return None
    ran = match[1].lower().replace("above", ">").replace("–", "-").replace(" ", "")
    typ = "qty" if match[2].lower() in ("qty", "quantity") else "val"
    return "bucket:" + ran + ":" + typ


def canonical(kind, header, used, m):
    h = norm(header)
    if not h:
        return ""
    if kind == "actual":
        for code in m["division"]:
            if norm(code) == h:
                return "div:" + code
        if re.fullmatch(r"div\d+", h):
            return "div:" + str(header).strip().upper()
    if kind == "inventory":
        b = bucket_field(header)
        if b:
            return b
    if kind.startswith("master:"):
        e = kind.split(":")[1]
        fields = MASTER[e][1]
        if h in map(norm, CODE_ALIAS[e]):
            return "code"
        secondary = {
            "subgroup": {"maingroupname": "group_name"},
            "division": {"buname": "bu_name"},
            "employee": {"divisionname": "division_name"},
        }
        if h in secondary.get(e, {}):
            return secondary[e][h]
        # Entity primary label before generic aliases
        if h == norm(MASTER[e][0] + " Name"):
            return "name"
    else:
        fields = SCHEMAS[kind][0]
    # Prioritise exact aliases specific to secondary dates/labels.
    if kind in ("ar", "ap", "inventory") and h in ("reportingdate", "asondate"):
        return "report_date"
    if kind in ("ar", "ap") and h in ("curr", "invcurr", "currency"):
        return "currency" if "currency" not in used else "currency2"
    if kind == "ar" and h in map(norm, ALIASES["company"]):
        return "company" if "company" not in used else "company2"
    if kind == "ap" and h == "delay":
        return "delay" if "delay" not in used else ""
    if kind == "ap" and h in ("delaydays", "paymentdelay"):
        return "delay" if "delay" not in used else ""
    for f in fields:
        if h == norm(f) or h in map(norm, ALIASES.get(f, [])):
            return f if f not in used else ""
    return ""


def open_book(path):
    try:
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_RAW:
                raise InputError("Workbook expands beyond safe limit.")
            if any(i.filename.startswith("xl/externalLinks/") or "vbaProject" in i.filename for i in z.infolist()):
                raise InputError("External links or macros are not accepted. Save a values-only .xlsx copy.")
        w = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
        # Some ERP exports declare a wrong sheet size, which would silently truncate rows or columns. Read actual cells instead.
        for s in w.worksheets:
            s.reset_dimensions()
        w.source_path = path
        return w
    except InputError:
        raise
    except Exception:
        raise InputError("Cannot read this workbook. Please upload a valid .xlsx file.")


def headers(w, sheet, headerrow):
    if sheet not in w.sheetnames:
        raise InputError("Worksheet not found.")
    s = w[sheet]
    h = [sval(x) for x in next(s.iter_rows(min_row=headerrow, max_row=headerrow, values_only=True), ())]
    if len(h) > MAX_COLS:
        raise InputError("Worksheet has too many columns.")
    return h


def uncalculated_formulas(w, sheet, headerrow, columns):
    """Cells holding a formula with no stored result. They read as blank, and blank means zero, so they must be rejected."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    found = []
    with zipfile.ZipFile(w.source_path) as z, z.open(w[sheet]._worksheet_path) as f:
        for _, row in ET.iterparse(f):
            if row.tag != ns + "row":
                continue
            for c in row.findall(ns + "c"):
                v = c.find(ns + "v")
                ref = re.match(r"([A-Z]+)(\d+)", c.get("r", ""))
                if c.find(ns + "f") is None or not ref or (v is not None and (v.text or c.get("t") == "str")):
                    continue
                if int(ref[2]) > headerrow and openpyxl.utils.column_index_from_string(ref[1]) - 1 in columns:
                    found.append(ref[0])
            row.clear()
    return found


def fingerprint(kind, h):
    return hashlib.sha256(js([kind, h]).encode()).hexdigest()


def infer_plan(w, kind):
    if kind == "master":
        return [
            {"kind": "master:" + e, "sheet": next((s for s in w.sheetnames if norm(s) == norm(v[0])), ""), "header": 1}
            for e, v in MASTER.items()
        ]
    choices = []
    m = masters()
    for s in w.sheetnames:
        try:
            h = headers(w, s, 1)
            used = set()
            score = 0
            for x in h:
                y = canonical(kind, x, used, m)
                used.add(y)
            score = len(set(SCHEMAS[kind][1]) & used)
            choices.append((score, s))
        except Exception:
            pass
    return [{"kind": kind, "sheet": max(choices, key=lambda x: x[0])[1] if choices else w.sheetnames[0], "header": 1}]


def mapping_fields(kind, m, h):
    if kind.startswith("master:"):
        return MASTER[kind.split(":")[1]][1]
    fields = list(SCHEMAS[kind][0])
    if kind == "actual":
        fields += ["div:" + d for d in m["division"]]
    if kind == "inventory":
        fields += list(dict.fromkeys(b for v in h if (b := bucket_field(v))))
    return fields


def mapped_rows(w, plan, mp, spill=None):
    # spill collects the numeric total of each unmapped column, so ignored money is always disclosed.
    s = w[plan["sheet"]]
    hr = plan["header"]
    count = 0
    for n, raw in enumerate(s.iter_rows(min_row=hr + 1, values_only=True), hr + 1):
        if not any(v is not None and sval(v) != "" for v in raw):
            continue
        count += 1
        if count > MAX_ROWS:
            raise InputError("Row limit exceeded")
        d = {key: raw[i] if i < len(raw) else None for i, key in enumerate(mp) if key}
        if not any(v is not None and sval(v) != "" for v in d.values()):
            continue
        if spill is not None:
            for i, v in enumerate(raw):
                if (i >= len(mp) or not mp[i]) and isinstance(v, (int, float)) and not isinstance(v, bool):
                    spill[i] = spill.get(i, ZERO) + D(str(v))
        yield n, d


def validate_buckets(keys):
    paired = collections.defaultdict(set)
    ranges = []
    for k in keys:
        if k.startswith("bucket:"):
            b = bucket_field(k)
            if b != k:
                raise InputError("Invalid inventory target " + k + " (use bucket:0-30:qty or bucket:>360:val).")
            _, r, t = k.split(":")
            paired[r].add(t)
    if not paired:
        raise InputError("Map at least one paired inventory ageing range.")
    for r, p in paired.items():
        if p != {"qty", "val"}:
            raise InputError("Missing quantity/value partner for " + r)
        if r.startswith(">"):
            a = int(r[1:]) + 1
            b = 10**9
        else:
            a, b = map(int, r.split("-"))
        if a > b:
            raise InputError("Invalid bucket " + r)
        ranges.append((a, b, r))
    ranges.sort()
    if ranges[0][0] != 0 or ranges[-1][1] != 10**9:
        raise InputError("Ageing ranges must start at 0 and end open-ended.")
    for x, y in zip(ranges, ranges[1:]):
        if x[1] + 1 != y[0]:
            raise InputError("Ageing ranges overlap or have a gap: " + x[2] + " / " + y[2])
    return [x[2] for x in ranges]


def validate_import(w, plans, maps, stage):
    m = masters()
    newmaster = {e: dict(v) for e, v in m.items()}
    newmaster = collections.defaultdict(dict, newmaster)
    warnings = []
    errors = []
    records = []
    seen = set()
    total = ZERO
    dates = set()
    companies = set()
    versions = set()

    def warn(t):
        if len(warnings) < 200:
            warnings.append(t)

    def err(t):
        if len(errors) < 100:
            errors.append(t)

    for plan, mp in zip(plans, maps):
        if not plan["sheet"]:
            continue
        kind = plan["kind"]
        fields = set(x for x in mp if x)
        req = MASTER[kind.split(":")[1]][2] if kind.startswith("master:") else SCHEMAS[kind][1]
        if set(req) - fields:
            err(plan["sheet"] + ": missing mapped fields " + ", ".join(sorted(set(req) - fields)))
            continue
        if len(fields) != sum(bool(x) for x in mp):
            err(plan["sheet"] + ": duplicate target mapping")
            continue
        allowed = set(mapping_fields(kind, m, []))
        extra = [
            x
            for x in fields
            if x not in allowed
            and not (kind == "inventory" and x.startswith("bucket:"))
            and not (kind == "actual" and x.startswith("div:"))
        ]
        if extra:
            err(plan["sheet"] + ": unsupported targets " + ", ".join(extra))
            continue
        if kind == "actual":
            divs = [x[4:] for x in fields if x.startswith("div:")]
            if not divs:
                err("Map at least one actual division column")
                continue
            if set(divs) - m["division"].keys():
                err("Unknown divisions: " + ", ".join(sorted(set(divs) - m["division"].keys())))
                continue
            absent = set(m["division"]) - set(divs)
            if absent:
                warn("Actual columns absent: " + ", ".join(sorted(absent)) + "; coverage not assumed zero.")
        if kind == "inventory":
            try:
                bands = validate_buckets(fields)
            except InputError as ex:
                err(str(ex))
                continue
        gaps = uncalculated_formulas(w, plan["sheet"], plan["header"], {i for i, x in enumerate(mp) if x})
        if gaps:
            err(
                plan["sheet"]
                + ": "
                + str(len(gaps))
                + " formula cell(s) have no calculated value and would read as zero: "
                + ", ".join(gaps[:8])
                + ". Open and save the file in Excel, or paste as values."
            )
            continue
        hh = headers(w, plan["sheet"], plan["header"])
        spill = {}
        before = total
        if any(not x and (i < len(hh) and hh[i]) for i, x in enumerate(mp)):
            ignored = [(str(i + 1) + ": " + hh[i]) for i, x in enumerate(mp) if not x and i < len(hh) and hh[i]]
            warn(
                plan["sheet"]
                + ": ignored source columns "
                + ", ".join(ignored)[:500]
                + ". "
                + ("Verify any repeated Delay or currency field; " if kind in ("ar", "ap") else "")
                + "Original workbook retained."
            )
        for rn, raw in mapped_rows(w, plan, mp, spill):
            loc = f"{plan['sheet']} row {rn}"
            try:
                d = {k: sval(v) for k, v in raw.items()}
                if kind.startswith("master:"):
                    e = kind.split(":")[1]
                    for f in req:
                        if not d.get(f):
                            raise InputError("Missing " + f)
                    code = d["code"]
                    key = (e, code)
                    if key in seen:
                        raise InputError("Duplicate master code " + code)
                    seen.add(key)
                    for f in ("credit_limit", "credit_days", "rate", "order", "fy_start"):
                        if f in raw and sval(raw[f]) != "":
                            d[f] = str(money(raw[f]))
                    if e == "company" and d["fy_start"] != "1":
                        warn("Company " + code + ": non-calendar FY not supported by this prototype.")
                    if e == "exchange":
                        d["effective"] = iso(raw["effective"])
                    newmaster[e][code] = d
                    records.append(dict(d, _entity=e, _source=loc))
                    continue
                for f in req:
                    if (
                        f not in ("annual", "quantity", "value", "outstanding")
                        and f not in [x.lower() for x in MONTHS]
                        and not d.get(f)
                    ):
                        raise InputError("Missing " + f)
                co = d.get("company", "") or stage["company"]
                d["company"] = co
                if not co or co not in m["company"]:
                    raise InputError("Unknown company " + co + "; import master first.")
                if stage["company"] and co != stage["company"]:
                    raise InputError("Company differs from upload selection")
                if d.get("company2") and co != d["company2"]:
                    raise InputError("Conflicting company columns")
                if m["company"][co].get("fy_start", "1") != "1" and kind in ("actual", "budget"):
                    raise InputError("This version supports January–December only.")
                companies.add(co)
                for f, e in [
                    ("division", "division"),
                    ("account", "account"),
                    ("customer", "customer"),
                    ("supplier", "supplier"),
                    ("employee", "employee"),
                ]:
                    if f in d and (not d[f] or d[f] not in m[e]):
                        raise InputError("Unknown " + f + " " + d.get(f, ""))
                if kind == "budget":
                    yr = d.get("year") or stage["period"]
                    yr = yr[:4]
                    if not re.fullmatch(r"\d{4}", yr):
                        raise InputError("Enter financial year (YYYY).")
                    ver = d.get("version") or stage["version"]
                    if not ver:
                        raise InputError("Missing budget version")
                    if stage["period"] and yr != stage["period"][:4]:
                        raise InputError("Year differs from selection")
                    if stage["version"] and ver != stage["version"]:
                        raise InputError("Version differs from selection")
                    dates.add(yr)
                    versions.add(ver)
                    d["year"] = yr
                    d["version"] = ver
                    vals = [money(raw.get(x.lower()), True) for x in MONTHS]
                    annual = money(raw.get("annual"), True)
                    if abs(sum(vals, ZERO) - annual) > D(".01"):
                        raise InputError("Annual budget differs from monthly sum")
                    for x, v in zip(MONTHS, vals):
                        d[x.lower()] = str(v)
                    d["annual"] = str(annual)
                    total += annual
                    key = (co, d["division"], d["account"], yr, ver)
                    if key in seen:
                        raise InputError("Duplicate division/account/year/version")
                    seen.add(key)
                    records.append(dict(d, _source=loc))
                elif kind == "actual":
                    date = iso(raw.get("date") or stage["period"])
                    if stage["period"] and date != stage["period"]:
                        raise InputError("As-on date differs from selection")
                    dates.add(date)
                    ac = m["account"][d["account"]]
                    if d.get("subgroup") and d["subgroup"] != ac.get("subgroup"):
                        warn(loc + ": source subgroup differs from master; master used.")
                    for dv in divs:
                        key = (co, date, d["account"], dv)
                        if key in seen:
                            raise InputError("Duplicate account/division")
                        seen.add(key)
                        v = money(raw.get("div:" + dv), True)
                        total += v
                        records.append(
                            dict(company=co, division=dv, account=d["account"], date=date, amount=str(v), _source=loc)
                        )
                else:
                    date = iso(raw.get("report_date") or stage["period"])
                    if stage["period"] and date != stage["period"]:
                        raise InputError("Reporting date differs from selection")
                    dates.add(date)
                    d["report_date"] = date
                    if kind in ("ar", "ap"):
                        d["date"] = iso(raw["date"])
                        d["due"] = iso(raw.get("due"), True)
                        if d["date"] > date:
                            raise InputError("Document date after reporting date")
                        if not d["due"]:
                            warn(loc + ": missing due date; unknown overdue status.")
                        if d.get("currency2") and d.get("currency") and d["currency2"] != d["currency"]:
                            warn(loc + ": currency columns differ; first used.")
                        if kind == "ar" and d.get("grade") and d["grade"] != m["customer"][d["customer"]].get("grade"):
                            warn(loc + ": grade differs; master used.")
                        for f in ("outstanding", "amount", "amount_fc", "outstanding_fc", "rate"):
                            if f in raw:
                                d[f] = (
                                    str(money(raw[f], f != "outstanding")) if sval(raw[f]) or f == "outstanding" else ""
                                )
                        total += dec(d["outstanding"])
                        if kind == "ar":
                            key = (co, d["doc"], d["customer"], d["division"], d["employee"])
                            if key in seen:
                                warn(loc + ": repeated AR reference; separate lines preserved.")
                            seen.add(key)
                    else:
                        q = money(raw["quantity"], True)
                        v = money(raw["value"], True)
                        d["quantity"] = str(q)
                        d["value"] = str(v)
                        total += v
                        if q < 0 or v < 0:
                            warn(loc + ": negative inventory balance.")
                        key = (co, d["division"], d["item"])
                        if key in seen:
                            raise InputError("Duplicate inventory item/division.")
                        seen.add(key)
                        sq = sv = ZERO
                        for b in bands:
                            for typ in ("qty", "val"):
                                k = "bucket:" + b + ":" + typ
                                x = money(raw.get(k), True)
                                d[k] = str(x)
                                if typ == "qty":
                                    sq += x
                                else:
                                    sv += x
                        if abs(q - sq) > D(".0001"):
                            raise InputError("Quantity does not reconcile to ageing buckets")
                        diff = abs(v - sv)
                        if diff > dec(setting("inventory_tolerance", "0.05")):
                            err(loc + ": value ageing difference " + fmt(diff) + " exceeds tolerance")
                        elif diff:
                            warn(loc + ": value ageing rounding difference " + fmt(diff))
                    records.append(dict(d, _source=loc))
            except InputError as ex:
                err(loc + ": " + str(ex))
        if kind == "actual":
            for i, v in sorted(spill.items()):
                name = hh[i] if i < len(hh) and hh[i] else "(no heading)"
                if re.match(r"(?i)\s*(grand\s*)?total", name):
                    if abs(v - (total - before)) > D(".05"):
                        err(
                            plan["sheet"]
                            + f": source column '{name}' is {fmt(v)} but the mapped divisions add up to {fmt(total-before)}. A division column may be missing or unmapped."
                        )
                elif v:
                    warn(
                        plan["sheet"]
                        + f": UNMAPPED AMOUNT. Column {i+1} '{name}' holds {fmt(v)} that will NOT be reported. Map it to a division or confirm that it is not a division."
                    )
    if stage["kind"] == "master" or stage["kind"].startswith("master:"):
        for e, f, parent in [
            ("account", "subgroup", "subgroup"),
            ("account", "group", "group"),
            ("subgroup", "group", "group"),
            ("division", "bu", "bu"),
            ("employee", "division", "division"),
        ]:
            for code, d in newmaster[e].items():
                if d.get(f) not in newmaster[parent]:
                    err(e + " " + code + ": unknown " + f + " " + d.get(f, ""))
        for code, d in newmaster["account"].items():
            s = newmaster["subgroup"].get(d.get("subgroup"), {})
            if s and s.get("group") != d.get("group"):
                err("Account " + code + ": subgroup/main group mismatch")
        for code, d in newmaster["employee"].items():
            a = d.get("assigned")
            if a and (
                a not in newmaster["employee"] or newmaster["employee"][a].get("status", "Active").lower() != "active"
            ):
                err("Employee " + code + ": invalid assigned employee " + a)
        positions = group_positions(newmaster)
        for i in (1, 2):
            if newmaster["group"] and canon(i) not in positions.values():
                err(
                    "Main group for "
                    + GROUP_NAMES[i - 1]
                    + " is not identifiable by name or by code "
                    + canon(i)
                    + ". Gross Profit and every ratio would be wrong."
                )
        for i in range(3, 12):
            if canon(i) not in positions.values():
                warn(
                    "Main group for "
                    + GROUP_NAMES[i - 1]
                    + " not found; it will be treated as nil in the performance indicators."
                )
        for code, d in newmaster["group"].items():
            if code not in positions:
                warn(
                    "Main group "
                    + code
                    + " "
                    + d.get("name", "")
                    + " is not one of the 11 standard groups: included in Profit but in no performance indicator."
                )
            if not any(x.get("group") == code for x in newmaster["account"].values()):
                warn("Reporting group " + code + " has no mapped accounts.")
        return records, errors, warnings, "", "master", "", total
    if errors and not records:
        return records, errors, warnings, "", "", "", total
    if len(companies) != 1 or len(dates) != 1:
        err("Upload must contain exactly one company and reporting period.")
    if stage["kind"] == "budget" and len(versions) != 1:
        err("Upload must contain exactly one budget version.")
    if not records:
        err("No valid data rows found.")
    if stage["kind"] != "budget" and any(x > TODAY() for x in dates):
        warn("The reporting date is in the future. Check the year and the day/month order.")
    if str(stage.get("control") or "").strip():
        expected = money(stage["control"])
        if abs(expected - total) > D(".05"):
            err(
                "Control total mismatch: you entered "
                + fmt(expected)
                + ", the mapped file adds up to "
                + fmt(total)
                + ", difference "
                + fmt(expected - total)
                + "."
            )
    else:
        warn(
            "No ERP control total was entered, so completeness has not been checked against the ledger. File total: "
            + fmt(total)
            + "."
        )
    return records, errors, warnings, next(iter(companies), ""), next(iter(dates), ""), next(iter(versions), ""), total


def stage_info(sid, u):
    if not re.fullmatch(r"[a-f0-9]{32}", sid):
        raise InputError("Invalid upload reference")
    with conn() as c:
        r = c.execute("SELECT * FROM stages WHERE id=? AND user=?", (sid, u["username"])).fetchone()
    if not r:
        raise InputError("Upload session not found")
    return dict(r)


def stage_path(sid):
    return ROOT / "staging" / (sid + ".xlsx")


def preview_path(sid):
    return ROOT / "staging" / (sid + ".json")


def selected_batch(kind, co, date, ver=None, exact=False):
    with conn() as c:
        q = "SELECT * FROM batches WHERE kind=? AND company=? AND active=1"
        a = [kind, co]
        if kind == "budget":
            q += " AND period=?"
            a.append(date[:4])
        else:
            q += " AND period" + ("=?" if exact else "<=?")
            a.append(date)
        if ver:
            q += " AND version=?"
            a.append(ver)
        q += " ORDER BY period DESC,created DESC LIMIT 1"
        r = c.execute(q, a).fetchone()
        return dict(r) if r else None


def batch_rows(batch):
    if not batch:
        return []
    with conn() as c:
        return [
            dict(json.loads(r["data"]), _row=r["rownum"], _batch=batch["id"])
            for r in c.execute("SELECT rownum,data FROM facts WHERE batch=? ORDER BY rownum", (batch["id"],))
        ]


def load_rows(kind, co, date, ver, u, m, exact=False):
    b = selected_batch(kind, co, date, ver, exact)
    return b, [r for r in batch_rows(b) if scope(u, r, kind, m)]


def identity(kind, row):
    if kind == "inventory":
        parts = [row.get(k, "") for k in ("company", "division", "item")]
    else:
        parts = [
            row.get(k, "")
            for k in (
                "company",
                "customer",
                "supplier",
                "doc",
                "date",
                "supplier_invoice",
                "supplier_date",
                "po",
                "so",
                "division",
                "employee",
                "currency",
            )
        ]
    return hashlib.sha256(js(parts).encode()).hexdigest()


def line_id(kind, row, rows):
    k = identity(kind, row)
    return k if sum(identity(kind, r) == k for r in rows) == 1 else k + ":" + row["_batch"] + ":" + str(row["_row"])


def note_count(kind, k):
    with conn() as c:
        return c.execute(
            "SELECT count(*) FROM notes WHERE kind=? AND identity=?",
            (
                kind,
                k,
            ),
        ).fetchone()[0]


# Financial engine: decimal aggregation; codes use existing master hierarchy.
GROUP_NAMES = [
    "Sales",
    "Direct Costs",
    "Other Income",
    "Impairments",
    "Employee Costs",
    "Other Operating Expenses",
    "Depreciation",
    "Finance Cost",
    "Income Tax",
    "Departmental Costs Allocated",
    "Corporate Costs Allocated",
]
GROUP_ALIASES = [
    ["revenue", "salesrevenue"],
    ["directcost", "costofsales", "costofgoodssold"],
    ["otherincomes"],
    ["impairment"],
    ["employeecost", "staffcosts", "staffcost"],
    ["otheroperatingexpense", "otheropex", "operatingexpenses"],
    ["depreciationandamortisation", "depreciationandamortization"],
    ["financecosts"],
    ["tax"],
    ["departmentalcostallocated", "departmentalallocations"],
    ["corporatecostallocated", "corporateallocations"],
]


def canon(i):
    return "MGP%03d" % i


def group_positions(m):
    """Main-group code -> standard position. The name decides; the MGP001-MGP011 code is only the fallback."""
    names = {norm(n): canon(i) for i, n in enumerate(GROUP_NAMES, 1)}
    for i, al in enumerate(GROUP_ALIASES, 1):
        names.update({x: canon(i) for x in al})
    out = {}
    for code, d in m["group"].items():
        x = names.get(norm(d.get("name"))) or (code if code in names.values() else None)
        if x:
            out[code] = x
    return out


def standard(g, m):
    """Re-key group totals to the standard positions used by the indicators; unknown groups keep their own code."""
    pos = group_positions(m)
    out = collections.defaultdict(lambda: ZERO)
    for k, v in g.items():
        out[pos.get(k, "other:" + k)] += v
    return out


def sum_accounts(rows, field, m):
    a = collections.defaultdict(lambda: ZERO)
    for r in rows:
        a[m["account"].get(r["account"], {}).get("group", "Unmapped")] += dec(r.get(field))
    return a


def metrics(g, prior=None):
    x = lambda n: g.get("MGP%03d" % n, ZERO)
    gp = x(1) + x(2)
    ndc = -sum((x(i) for i in range(3, 11)), ZERO)
    net = ndc - x(11)
    np = sum(g.values(), ZERO)
    pgp = (prior.get("MGP001", ZERO) + prior.get("MGP002", ZERO)) if prior is not None else None
    ps = prior.get("MGP001", ZERO) if prior is not None else None
    return [
        gp,
        ndc,
        net,
        ratio(gp, x(1), 100),
        varpct(gp, pgp) if pgp else None,
        ratio(gp, abs(x(5))),
        ratio(gp, ndc),
        ratio(-x(11), x(1), 100),
        ratio(np, abs(x(5))),
        ratio(np, ndc),
        ratio(np, x(1), 100),
        varpct(x(1), ps) if ps else None,
    ]


KPI = [
    "Gross Profit",
    "Net Departmental Costs",
    "Net Costs including Corporate Costs",
    "GP as a % of Sales",
    "GP Growth",
    "GP / Employee Costs",
    "GP / Net Departmental Costs",
    "Corporate Costs as a % of Sales",
    "NP / Employee Costs",
    "NP / Net Departmental Costs",
    "NP as a % of Sales",
    "Sales Growth",
]
PCT = {3, 4, 7, 10, 11}
COST = {1, 2, 7}


def filtered(rows, m, q, kind):
    bu = q.get("bu", "")
    dv = q.get("division", "")
    emp = q.get("employee", "")
    search = q.get("search", "").strip().lower()
    mode = q.get("employee_basis", "assigned")
    out = []
    for r in rows:
        if bu and m["division"].get(r.get("division"), {}).get("bu") != bu:
            continue
        if dv and r.get("division") != dv:
            continue
        if emp and kind in ("ar", "ap"):
            e = r.get("employee", "")
            e = m["employee"].get(e, {}).get("assigned") or e if kind == "ar" and mode == "assigned" else e
            if e != emp:
                continue
        if search and not any(search in str(v).lower() for k, v in r.items() if not k.startswith("_")):
            continue
        out.append(r)
    return out


def month_share(end):
    """(day, days in month) when a reporting date falls before the month-end, otherwise None."""
    day = dt.date.fromisoformat(end)
    days = ((day.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)).day
    return (day.day, days) if day.day < days else None


def budget_by_days(rows, end, m):
    """Year-to-date budget by group, counting the reporting month by calendar days. An estimate, shown beside the full-month figure."""
    share = month_share(end)
    if not share:
        return None
    month = int(end[5:7])
    out = []
    for r in rows:
        values = [dec(r[x.lower()]) for x in MONTHS[:month]]
        out.append(dict(r, _by_days=str(sum(values[:-1], ZERO) + values[-1] * share[0] / share[1])))
    return sum_accounts(out, "_by_days", m)


def share_text(end):
    day, days = month_share(end)
    return f"{day} of {days} days of {dt.date.fromisoformat(end):%B}"


def financial(co, date, u, m, q):
    b, br = load_rows("budget", co, date, q.get("version") or None, u, m)
    a, ar = load_rows("actual", co, date, None, u, m)
    br = filtered(br, m, q, "budget")
    ar = filtered(ar, m, q, "actual")
    basis = q.get("period", "ytd")
    end = a["period"] if a else date
    month = int(end[5:7])
    # full selected month budget, no prorating. Do not mix different financial years.
    if a and a["period"][:4] != date[:4]:
        a = None
        ar = []
        end = date
        month = int(date[5:7])
    prev = None
    prior = None
    if basis == "month":
        if a and month > 1:
            prevdate = (dt.date.fromisoformat(end[:7] + "-01") - dt.timedelta(days=1)).isoformat()
            pb, p = load_rows("actual", co, prevdate, None, u, m, exact=True)
            if pb and pb["period"][:4] == end[:4]:
                prev = filtered(p, m, q, "actual")
            else:
                ar = []
                a_unavailable = True
        elif month == 1:
            prev = []
        if prev is not None:
            vals = collections.defaultdict(lambda: ZERO)
            for r in ar:
                vals[(r["division"], r["account"])] += dec(r["amount"])
            for r in prev:
                vals[(r["division"], r["account"])] -= dec(r["amount"])
            ar = [dict(division=d, account=ac, amount=str(v), company=co) for (d, ac), v in vals.items()]
    if basis == "month" and month > 1 and prev is None:
        available = False
    else:
        available = bool(a)
    for r in br:
        r["_comparison"] = str(
            sum((dec(r[MONTHS[i].lower()]) for i in ([month - 1] if basis == "month" else range(month))), ZERO)
        )
    # Comparable prior-year actual requires exact date (not nearest).
    if available and basis == "ytd":
        try:
            e = dt.date.fromisoformat(end)
            if (e + dt.timedelta(days=1)).day == 1:
                pd = (
                    dt.date(e.year - 1 + (e.month == 12), e.month % 12 + 1, 1) - dt.timedelta(days=1)
                ).isoformat()  # month-end to month-end
            else:
                pd = e.replace(year=e.year - 1).isoformat()
            p, pr = load_rows("actual", co, pd, None, u, m, exact=True)
            if p:
                prior = sum_accounts(filtered(pr, m, q, "actual"), "amount", m)
        except ValueError:
            pass
    return b, a, br, ar, sum_accounts(br, "_comparison", m), sum_accounts(ar, "amount", m), available, prior


def prior_month_revisions(co, period):
    prev = (dt.date.fromisoformat(period[:7] + "-01") - dt.timedelta(days=1)).isoformat()
    with conn() as c:
        return c.execute(
            "SELECT count(*) FROM batches WHERE kind='actual' AND company=? AND period=? AND active=0", (co, prev)
        ).fetchone()[0]


def ageing_ranges():
    return sorted(set(int(x) for x in json.loads(setting("ageing", "[30,60,90,120,180,365]"))))


def age_bucket(row, kind, basis, bounds):
    date = row.get("report_date")
    target = row.get("due") if basis == "overdue" else row.get("date")
    if not target:
        return "Unknown date"
    days = (dt.date.fromisoformat(date) - dt.date.fromisoformat(target)).days
    if basis == "overdue" and days < 0:
        return "Not due"
    if basis == "overdue" and days == 0:
        return "Due today"
    if days < 0:
        return "Future document"
    lower = 1 if basis == "overdue" else 0
    for bound in bounds:
        if days <= bound:
            return f"{lower}–{bound}"
        lower = bound + 1
    return f">{bounds[-1]}"


def row_label(r, group, kind, m):
    if group == "bu":
        return m["division"].get(r.get("division"), {}).get("bu", "Unmapped")
    if group == "division":
        return r.get("division", "")
    if group == "employee":
        return r.get("employee", "")
    if group == "assigned":
        e = r.get("employee", "")
        return m["employee"].get(e, {}).get("assigned") or e
    if group == "grade":
        return m["customer"].get(r.get("customer"), {}).get("grade", "U")
    if group == "sensitivity":
        return m["supplier"].get(r.get("supplier"), {}).get("sensitivity", "Unclassified")
    if group == "doc_type":
        return next(
            (
                name
                for prefix, name in [
                    ("JNX", "Journal"),
                    ("GIT", "Goods in transit"),
                    ("PMT", "Payment"),
                    ("PRT", "Purchase return"),
                ]
                if prefix in r.get("doc", "").upper()
            ),
            "Other",
        )
    return r.get(group, "Unknown") or "Unknown"


def group_name(code, group, m):
    e = {
        "bu": "bu",
        "division": "division",
        "employee": "employee",
        "assigned": "employee",
        "customer": "customer",
        "supplier": "supplier",
    }.get(group)
    if e:
        return code + " · " + m[e].get(code, {}).get("name", "")
    return code


CSS = """*{box-sizing:border-box}body{margin:0;background:#eef3f7;color:#21344a;font:14px 'Segoe UI',Arial,sans-serif}a{color:#176d83;text-decoration:none}a:hover{text-decoration:underline}aside{width:230px;position:fixed;top:0;bottom:0;left:0;background:#12283b;color:#cad9e3;padding:24px 15px;overflow:auto}aside strong{font-size:22px;color:#fff;letter-spacing:-.5px}aside small{display:block;margin:8px 0 30px;color:#89a8b8}aside a{display:block;color:#d4e1ea;padding:11px 14px;border-radius:8px;margin:4px 0}aside a:hover{background:#25445a;text-decoration:none;color:white}aside .navactive{background:#1e6071;color:#fff}main{margin-left:230px;padding:24px 32px 48px;max-width:1900px}.guest{max-width:680px;margin:45px auto;padding:20px}.top{display:flex;align-items:center;justify-content:space-between;margin-bottom:23px;gap:14px}.top span{font-weight:600;color:#506778}.eyebrow{color:#17758a;font-weight:700;font-size:11px;letter-spacing:1.4px;text-transform:uppercase}h1{margin:7px 0 5px;font-size:30px;letter-spacing:-.8px}h2{font-size:18px;margin:0 0 14px}h3{font-size:15px;margin:12px 0}p{line-height:1.55;margin:8px 0 14px}.muted{color:#617487;font-size:13px}.panel{background:white;border:1px solid #d7e1e8;border-radius:14px;padding:19px;margin:15px 0;box-shadow:0 3px 9px #183d5810}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:14px;margin:15px 0}.card{background:white;border:1px solid #dbe3ea;border-radius:13px;padding:17px;border-top:3px solid #19778c}.card b{display:block;font-size:25px;letter-spacing:-.6px;margin:9px 0 4px}.card label{font-size:12px;color:#576d7c;font-weight:600}.good{color:#13744d}.bad{color:#b63c35}.warn{padding:13px 15px;background:#fff6df;border:1px solid #eed79d;border-radius:9px;margin:12px 0;color:#795719}.error{background:#fff0ed;border:1px solid #efbcb7;color:#9e2c24;padding:14px;border-radius:9px}.ok{background:#e5f6ef;border:1px solid #a1d2bf;padding:14px;border-radius:9px;color:#175d45}form.filters{display:flex;align-items:end;gap:12px;flex-wrap:wrap}label{display:block;font-weight:600;margin:3px 0 6px}.field{margin:9px 0;min-width:135px}input,select,textarea{border:1px solid #bacbd5;padding:9px 11px;border-radius:7px;background:#fff;color:#21344a;font:inherit;max-width:100%}input[type=text],input[type=password],textarea{width:100%}textarea{min-height:85px}button,.btn{display:inline-block;border:none;cursor:pointer;background:#166e83;color:#fff;padding:11px 16px;border-radius:8px;font-weight:600;font-size:13px;white-space:nowrap}button:hover,.btn:hover{background:#0f5567;text-decoration:none}.secondary{background:#e7f0f4;color:#244e62}.secondary:hover{background:#dceaf0}.inline{display:inline-block}.tablebox{overflow:auto;max-height:640px;border:1px solid #e4e9ee;border-radius:9px}table{width:100%;border-collapse:collapse;font-size:13px;white-space:nowrap}th{position:sticky;top:0;background:#e6eef3;color:#354e60;text-align:left;padding:12px;font-weight:700;z-index:1}td{padding:10px 12px;border-bottom:1px solid #edf1f4}tr:nth-child(even){background:#f7fafc}td.num{text-align:right;font-variant-numeric:tabular-nums}tr:hover td{background:#edf5f8}.barline{display:grid;grid-template-columns:minmax(85px,170px) 1fr minmax(70px,115px);align-items:center;gap:10px;margin:12px 0;font-size:12px}.bar{height:12px;background:#edf1f5;border-radius:10px;overflow:hidden}.fill{display:block;height:100%;background:#2586a0;border-radius:10px}.two{display:grid;grid-template-columns:1.2fr 1fr;gap:15px}.small{font-size:12px;color:#647b8b}.stack{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.pill{display:inline-block;background:#e7f1f5;border-radius:12px;padding:4px 9px;font-size:11px;color:#286477}.login{display:grid;gap:13px}.mapinput{min-width:170px}.footer{color:#718698;font-size:11px;margin:22px 0} @media(max-width:900px){aside{position:static;width:auto;padding:12px;display:flex;gap:5px;flex-wrap:wrap}aside small{display:none}aside a{padding:8px;font-size:12px}main{margin-left:0;padding:15px}.two{grid-template-columns:1fr}h1{font-size:24px}}"""
NAV = [
    ("dashboard", "Overview"),
    ("financial", "Financial MIS"),
    ("ar", "Receivables"),
    ("ap", "Payables"),
    ("inventory", "Inventory"),
    ("working", "Working capital"),
    ("ai", "AI Insights"),
    ("upload", "Data Management"),
    ("masters", "Master records"),
    ("admin", "Administration"),
    ("audit", "Audit trail"),
]
CSS += "details{margin:12px 0}summary{cursor:pointer;color:#176d83;font-weight:600;margin-bottom:10px}"
CSS += "dialog.brief{width:min(1040px,94vw);max-height:92vh;padding:0;border:0;border-radius:16px;color:#21344a;box-shadow:0 24px 70px #0b1d2b66;overflow:hidden}dialog.brief[open]{display:flex;flex-direction:column}dialog.brief::backdrop{background:#0e2232a6}.brief header{display:flex;justify-content:space-between;align-items:flex-start;gap:18px;padding:20px 26px 12px;border-bottom:1px solid #dbe3ea}.brief header h2{font-size:22px;margin:4px 0}.brief header p{margin:0}.brief-body{padding:8px 26px 22px;overflow:auto}.brief-body .grid{grid-template-columns:repeat(auto-fit,minmax(215px,1fr))}.brief-part{margin:20px 0;font-size:15px}.brief-part h3{font-size:17px;color:#166e83;margin:0 0 8px}.brief-part p{max-width:82ch;margin:4px 0 10px}.point{padding:10px 14px;margin:8px 0;background:#f4f8fa;border-radius:9px}.point p{margin:3px 0 0}.point.sub{margin-left:26px}.act .point{background:#e9f5f1}.note{color:#51677a;font-size:14px}mark{background:#ffd9d3;color:#8f231b;padding:0 3px;border-radius:3px}"
CSS += "th.num,td.num{text-align:right;font-variant-numeric:tabular-nums}th.txt,td.txt{text-align:left}th{white-space:nowrap}.filters select{max-width:320px}div.ai-copy{overflow-wrap:anywhere}"


def page(title, body, u=None, section="", subtitle=""):
    links = ""
    if u:
        for k, name in NAV:
            if k in ("upload", "masters") and u["role"] not in IMPORTERS:
                continue
            if k == "audit" and u["role"] != "Administrator":
                continue
            if k == "admin" and u["role"] != "Administrator":
                continue
            if u["role"] == "Sales Executive" and k in ("financial", "inventory", "working", "masters"):
                continue
            links += f'<a class="{"navactive" if section==k else ""}" href="/{k}">{esc(name)}</a>'
        side = f'<aside><strong>FinSight<span style="color:#64c8dd"> AI</span></strong><small>Financial intelligence · Local workspace</small>{links}<a href="/preferences">My preferences</a><a href="/password">Change password</a><form method="post" action="/logout">{csrf_html(u)}<button class="secondary">Sign out</button></form></aside>'
        top = f'<div class="top"><span>Private workspace · {esc(setting("environment","DEMO"))}</span><span>{esc(u["username"])} · {esc(u["role"])}</span></div>'
        wrapper = f'{side}<main>{top}<h1>{esc(title)}</h1><p class="muted">{esc(subtitle)}</p>{body}<div class="footer">FinSight AI {VERSION} · Local Capstone prototype · amounts are management reporting figures, not independently audited.</div></main>'
    else:
        wrapper = f'<div class="guest"><div class="eyebrow">FinSight AI · Private workspace</div><h1>{esc(title)}</h1><p class="muted">{esc(subtitle)}</p>{body}</div>'
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'
        + esc(title)
        + " · FinSight AI</title><style>"
        + CSS
        + '</style><script src="/ui.js" defer></script></head><body>'
        + wrapper
        + "</body></html>"
    )


def msg(text, kind="warn"):
    return f'<div class="{kind}">{esc(text)}</div>'


def select(name, opts, value="", empty=None):
    o = f'<option value="">{esc(empty)}</option>' if empty is not None else ""
    for k, v in opts:
        o += f'<option value="{esc(k)}" {"selected" if str(k)==str(value) else ""}>{esc(v)}</option>'
    return f'<select name="{esc(name)}">{o}</select>'


def inp(name, value="", typ="text", extra=""):
    return f'<input name="{esc(name)}" type="{typ}" value="{esc(value)}" {extra}>'


def field(label, control):
    return '<div class="field"><label>' + esc(label) + "</label>" + control + "</div>"


def numeric_value(x):
    return (
        isinstance(x, (D, int, float))
        and not isinstance(x, bool)
        or isinstance(x, str)
        and bool(re.fullmatch(r"(?:[-+]?\d[\d,]*(?:\.\d+)?|\(\d[\d,]*(?:\.\d+)?\))(?:%| pp)?", x.strip()))
    )


def numeric_columns(headers, data, htmlcols):
    cols = set()
    for i, h in enumerate(headers):
        if i in htmlcols:
            continue
        values = [r[i] for r in data if i < len(r) and r[i] not in (None, "", "N/A", "Unknown")]
        # identifiers are text, even when represented by numeric-looking strings
        if i == 0 and not any(isinstance(v, (D, int, float)) for v in values):
            continue
        if re.search(
            r"(?i)code|date|year|document|party|employee|version|currency|supplier|customer|division|status|username|user|field|source|heading|reference|UOM|role|company|timestamp",
            str(h),
        ) and not any(isinstance(v, (D, int, float)) for v in values):
            continue
        if (
            values
            and all(numeric_value(v) for v in values)
            and (
                any(isinstance(v, (int, float, D)) for v in values)
                or re.search(
                    r"(?i)budget|actual|variance|difference|balance|percent|%|count|amount|quantity|value|target|period|column",
                    str(h),
                )
            )
        ):
            cols.add(i)
    return cols


def table(headers, data, limit=1000, htmlcols=()):
    nums = numeric_columns(headers, data, htmlcols)
    s = (
        '<div class="tablebox"><table><thead><tr>'
        + "".join(
            '<th class="' + ("num" if i in nums else "txt") + '">' + esc(h) + "</th>" for i, h in enumerate(headers)
        )
        + "</tr></thead><tbody>"
    )
    for row in data[:limit]:
        s += (
            "<tr>"
            + "".join(
                '<td class="'
                + ("num" if i in nums else "txt")
                + '">'
                + (
                    str(x)
                    if i in htmlcols
                    else esc(fmt(x) if isinstance(x, D) else ("N/A" if x is None else date_view(x)))
                )
                + "</td>"
                for i, x in enumerate(row)
            )
            + "</tr>"
        )
    s += "</tbody></table></div>"
    if len(data) > limit:
        s += f'<p class="small">Showing {limit:,} of {len(data):,} rows. Export full filtered report to Excel.</p>'
    return s


def panel(title, body):
    return f'<section class="panel"><h2>{esc(title)}</h2>{body}</section>'


def cards(items):
    return (
        '<div class="grid">'
        + "".join(
            f'<div class="card"><label>{esc(label)}</label><b>{esc(fmt(v,0) if isinstance(v,D) else v if v is not None else "N/A")}</b><span class="small">{esc(sub)}</span></div>'
            for label, v, sub in items
        )
        + "</div>"
    )


BAR_NOTE = '<p class="small">Teal bars are positive amounts; brown bars are negative amounts (in brackets). Bar length shows size only.</p>'


def bars(items):
    if not items:
        return '<p class="muted">No records in selected scope.</p>'
    maxv = max((abs(v) for _, v in items), default=ZERO) or D(1)
    return "".join(
        f'<div class="barline"><span>{esc(k)}</span><div class="bar"><span class="fill" style="width:{min(100,float(abs(v)/maxv*100)):.2f}%;background:{"#ad5a47" if v<0 else "#2586a0"}"></span></div><span style="text-align:right">{esc(fmt(v,0))}</span></div>'
        for k, v in items
    ) + (BAR_NOTE if any(v < 0 for _, v in items) else "")


def query_link(route, q, **kwargs):
    d = dict(q)
    d.update(kwargs)
    return "/" + route + "?" + urllib.parse.urlencode(d)


def dashboard_context(u, q):
    m = masters()
    cos = [(k, v.get("name", k)) for k, v in m["company"].items() if company_ok(u, k)]
    co = q.get("company") or (cos[0][0] if cos else "")
    if co and not company_ok(u, co):
        raise InputError("Company is outside your authorised scope")
    if co and co not in m["company"]:
        raise InputError("Unknown company")
    date = q.get("date", "")
    if not date and co:
        with conn() as c:
            r = c.execute(
                "SELECT max(period) FROM batches WHERE company=? AND kind!='budget' AND active=1", (co,)
            ).fetchone()
        date = r[0] or TODAY()
    date = iso(date or TODAY())
    return m, cos, co, date


def scoped_filters(u, q, m, co, date, kind):
    d = dict(q)
    divs = (
        []
        if u["role"] == "Sales Executive"
        else [
            (k, k + " · " + v.get("name", ""))
            for k, v in m["division"].items()
            if scope(u, {"company": co, "division": k}, "actual", m)
        ]
    )
    bus = [
        (k, k + " · " + v.get("name", ""))
        for k, v in m["bu"].items()
        if any(m["division"][dv].get("bu") == k for dv, _ in divs)
    ]
    if d.get("bu") and d["bu"] not in dict(bus):
        d["bu"] = ""
    if d.get("bu"):
        divs = [(k, v) for k, v in divs if m["division"][k].get("bu") == d["bu"]]
    if d.get("division") and d["division"] not in dict(divs):
        d["division"] = ""
    emps = []
    if kind in ("ar", "ap") and u["role"] != "Sales Executive":
        _, rr = load_rows(kind, co, date, None, u, m)
        rr = filtered(rr, m, {"bu": d.get("bu", ""), "division": d.get("division", "")}, kind)
        ek = {
            row_label(
                r,
                "assigned" if kind == "ar" and d.get("employee_basis", "assigned") == "assigned" else "employee",
                kind,
                m,
            )
            for r in rr
        }
        emps = [
            (e, e + " · " + m["employee"].get(e, {}).get("short_name", m["employee"].get(e, {}).get("name", "")))
            for e in sorted(ek)
            if e
        ]
    if d.get("employee") and d["employee"] not in dict(emps):
        d["employee"] = ""
    return d, bus, divs, emps


def filters(u, q, m, cos, co, date, kind):
    q, bus, divs, emps = scoped_filters(u, q, m, co, date, kind)
    s = (
        '<form class="filters cascade" method="get">'
        + field("Company", select("company", cos, co))
        + field("As-on date", date_field(date))
    )
    if bus:
        s += field("Business unit", select("bu", bus, q.get("bu", ""), "All Permitted"))
    if divs:
        s += field("Division", select("division", divs, q.get("division", ""), "All Permitted"))
    if kind == "financial":
        with conn() as c:
            vs = [
                (r[0], r[0])
                for r in c.execute(
                    "SELECT DISTINCT version FROM batches WHERE kind='budget' AND company=? AND period=? AND active=1 ORDER BY version",
                    (co, date[:4]),
                )
            ]
        s += (
            field("Budget version", select("version", vs, q.get("version", ""), "Latest published"))
            + field(
                "Period", select("period", [("ytd", "FY to date"), ("month", "Derived month")], q.get("period", "ytd"))
            )
            + field(
                "Breakdown",
                select(
                    "group",
                    [
                        ("group", "Main group"),
                        ("subgroup", "Subgroup"),
                        ("account", "GL account"),
                        ("division", "Division"),
                        ("bu", "Business unit"),
                    ],
                    q.get("group", "group"),
                ),
            )
        )
    if kind in ("ar", "ap"):
        if emps:
            s += field("Employee", select("employee", emps, q.get("employee", ""), "All Permitted"))
        if kind == "ar":
            s += field(
                "Employee basis",
                select(
                    "employee_basis",
                    [("assigned", "Collection assignment"), ("original", "Original employee")],
                    q.get("employee_basis", "assigned"),
                ),
            )
        groups = [
            ("bu", "Business unit"),
            ("division", "Division"),
            ("employee", "Original employee"),
            ("currency", "Currency"),
        ]
        groups += (
            [("customer", "Customer"), ("assigned", "Assigned employee"), ("grade", "Customer grade")]
            if kind == "ar"
            else [("supplier", "Supplier"), ("sensitivity", "Sensitivity"), ("doc_type", "Document type")]
        )
        s += (
            field("Group by", select("group", groups, q.get("group", "division")))
            + field(
                "Ageing basis",
                select("basis", [("overdue", "Due date"), ("document", "Document date")], q.get("basis", "overdue")),
            )
            + field(
                "Balance view",
                select(
                    "balance",
                    [("gross", "Gross only"), ("net", "Net (all lines)"), ("opposite", "Credits / debits only")],
                    q.get("balance", "gross"),
                ),
            )
            + field("Highlight", select("flag", AR_FLAGS if kind == "ar" else AP_FLAGS, q.get("flag", ""), "All lines"))
        )
    if kind == "inventory":
        s += (
            field(
                "Group by",
                select(
                    "group",
                    [
                        (k, v)
                        for k, v in [
                            ("bu", "Business unit"),
                            ("division", "Division"),
                            ("brand", "Brand"),
                            ("category", "Product category"),
                            ("type", "Product type"),
                            ("item", "Item"),
                        ]
                    ],
                    q.get("group", "division"),
                ),
            )
            + field(
                "Type", select("type", [("Goods", "Goods"), ("Non-Goods", "Non-Goods")], q.get("type", ""), "All types")
            )
            + field(
                "Valuation",
                select(
                    "valuation",
                    [("valued", "Valued"), ("zero", "Zero-value stock")],
                    q.get("valuation", ""),
                    "All stock",
                ),
            )
        )
    if kind in ("ar", "ap", "inventory"):
        s += field("Search", inp("search", q.get("search", "")))
    return panel("Report filters", s + "<button>Apply filters</button></form>")


def banner(b, kind):
    if not b:
        return msg(NAMES[kind] + ": no published data for this selection.")
    return (
        '<p class="muted">'
        + esc(NAMES[kind])
        + ": <b>"
        + esc(date_view(b["period"]))
        + "</b>"
        + (" · version " + esc(b["version"]) if b["version"] else "")
        + " · published "
        + esc(date_view(b["created"][:10]))
        + "</p>"
    )


def impact(v):
    return "Adverse" if v > 0 else "Favourable" if v < 0 else "On budget"


def financial_report(u, m, co, date, q):
    # Standard MIS always shows annual/YTD. Selected month adds an independent table.
    yq = dict(q, period="ytd")
    b, a, br, ar, bg, ag, avail, prior = financial(co, date, u, m, yq)
    mode = q.get("period", "ytd")
    body = banner(b, "budget") + banner(a, "actual")
    if not avail:
        body += msg("YTD actual period unavailable; do not assume zero.")
    if a and a["period"] != date:
        body += msg(
            "Actuals use latest available snapshot " + str(date_view(a["period"])) + " on or before selected date."
        )
    body += msg(
        "YTD budget covers full months through the actual reporting month. When the date is not a month-end, a second comparison counts that month's budget by days. Budget less Actual is the signed variance; with signed income and expenses, a positive variance is adverse to profit and a negative variance is favourable. Balance to annual target is also signed."
    )
    missing = sorted({r["division"] for r in br} - {r["division"] for r in ar})
    if missing and avail:
        body += msg(
            "Budget divisions with no actual rows: " + ", ".join(missing) + ". Missing coverage is not certified zero."
        )
    annual = sum_accounts(br, "annual", m)
    groups = sorted(m["group"], key=lambda k: (dec(m["group"][k].get("order", "0")), k))
    groups += sorted((set(bg) | set(ag) | set(annual)) - set(groups))
    hdr = [
        "Particulars",
        "Yearly Budget",
        "YTD Budget",
        "YTD Actual",
        "YTD Variance",
        "Variance %",
        "Impact",
        "Balance to Yearly Target",
    ]
    rows = []

    def moneyrow(name, y, bb, aa):
        return [
            name,
            y if b else None,
            bb if b else None,
            aa if avail else None,
            bb - aa if avail and b else None,
            pct((bb - aa) / abs(bb) * 100) if avail and b and bb else None,
            impact(bb - aa) if avail and b else "N/A",
            y - aa if avail and b else None,
        ]

    def visible(y, bb, aa):
        return not (b and avail and y == bb == aa == ZERO)

    for k in groups:
        y, bb, aa = annual.get(k, ZERO), bg.get(k, ZERO), ag.get(k, ZERO)
        if visible(y, bb, aa):
            rows.append(moneyrow(m["group"].get(k, {}).get("name", k), y, bb, aa))
    rows.append(moneyrow("Profit / (Loss)", sum(annual.values(), ZERO), sum(bg.values(), ZERO), sum(ag.values(), ZERO)))
    sp = standard(prior, m) if prior is not None else None
    bk = metrics(standard(bg, m), sp)
    ak = metrics(standard(ag, m), sp)
    krows = []
    for i, name in enumerate(KPI):
        bb = bk[i] if b else None
        aa = ak[i] if avail else None
        v = (bb - aa) if aa is not None and bb is not None else None
        direction = (
            "N/A"
            if v is None
            else "Neutral" if v == 0 else "Favourable" if (v > 0 if i in COST else v < 0) else "Adverse"
        )
        show = lambda x: (None if x is None else pct(x) if i in PCT else x.quantize(D(".01")))
        krows.append(
            [
                name,
                show(bb),
                show(aa),
                (None if v is None else pct(v, True) if i in PCT else v.quantize(D(".01"))),
                direction,
            ]
        )
    body += cards(
        [
            ("YTD Sales", standard(ag, m)["MGP001"] if avail else None, "Actual"),
            ("YTD Gross profit", ak[0] if avail else None, "Actual"),
            ("YTD Profit / (Loss)", sum(ag.values(), ZERO) if avail else None, "Actual"),
            (
                "YTD Profit variance",
                sum(bg.values(), ZERO) - sum(ag.values(), ZERO) if avail and b else None,
                (
                    "Budget less actual · " + impact(sum(bg.values(), ZERO) - sum(ag.values(), ZERO))
                    if avail and b
                    else "Budget less actual"
                ),
            ),
        ]
    )
    by_days = budget_by_days(br, a["period"], m) if avail and b else None
    if by_days is not None:
        full, est, act = sum(bg.values(), ZERO), sum(by_days.values(), ZERO), sum(ag.values(), ZERO)
        dh = [
            "Particulars",
            "Budget, full months",
            "Budget, by days",
            "Actual",
            "Variance, full months",
            "Variance, by days",
            "By days %",
            "Impact",
        ]

        def dayrow(name, x, y, z):
            return [name, x, y, z, x - z, y - z, pct((y - z) / abs(y) * 100) if y else None, impact(y - z)]

        drows = [
            dayrow(m["group"].get(k, {}).get("name", k), bg.get(k, ZERO), by_days.get(k, ZERO), ag.get(k, ZERO))
            for k in groups
            if visible(annual.get(k, ZERO), bg.get(k, ZERO), ag.get(k, ZERO))
        ]
        drows.append(dayrow("Profit / (Loss)", full, est, act))
        day_panel = panel(
            "Part-month comparison: full months and by days",
            msg(
                "By days counts "
                + share_text(a["period"])
                + " in the budget. It is an estimate: it assumes that income and costs arise evenly each day."
            )
            + table(dh, drows),
        )
    if avail and prior is None:
        body += msg("Sales and GP growth are shown as N/A: no actuals are published for the same date last year.")
    kheaders = ["Indicator", "YTD Budget", "YTD Actual", "Difference (B−A)", "Impact"]
    body += panel("Standard financial MIS", table(hdr, rows)) + (day_panel if by_days is not None else "")
    body += panel("Performance indicators", table(kheaders, krows))
    sheets = [("Financial MIS", hdr, rows), ("Performance indicators", kheaders, krows)]
    if by_days is not None:
        sheets.append(("Part-month comparison", dh, drows))
    if avail and b:
        body += panel(
            "Main-group variance contributions (Budget − Actual)",
            bars(
                [
                    (m["group"].get(k, {}).get("name", k), bg.get(k, ZERO) - ag.get(k, ZERO))
                    for k in groups
                    if visible(annual.get(k, ZERO), bg.get(k, ZERO), ag.get(k, ZERO))
                ]
            ),
        )
    breakdown = q.get("group", "group")
    if breakdown in ("bu", "division", "subgroup", "account"):

        def key(r):
            if breakdown == "bu":
                return m["division"].get(r["division"], {}).get("bu", "Unknown")
            if breakdown == "division":
                return r["division"]
            if breakdown == "subgroup":
                return m["account"].get(r["account"], {}).get("subgroup", "Unknown")
            return r["account"]

        ys = collections.defaultdict(lambda: ZERO)
        bs = collections.defaultdict(lambda: ZERO)
        ats = collections.defaultdict(lambda: ZERO)
        for r in br:
            ys[key(r)] += dec(r["annual"])
            bs[key(r)] += dec(r["_comparison"])
        for r in ar:
            ats[key(r)] += dec(r["amount"])
        detail = []
        for k in sorted(set(ys) | set(bs) | set(ats)):
            if visible(ys[k], bs[k], ats[k]):
                detail.append(
                    moneyrow(
                        (
                            group_name(k, breakdown, m)
                            if breakdown not in ("account", "subgroup")
                            else k + " · " + m[breakdown].get(k, {}).get("name", "")
                        ),
                        ys[k],
                        bs[k],
                        ats[k],
                    )
                )
        body += panel("Selected drill-down", table(hdr, detail))
        sheets.append(("Breakdown", hdr, detail))
    if mode == "month":
        mb, ma, mbr, mar, mbg, mag, mavail, _ = financial(co, date, u, m, dict(q, period="month"))
        mh = ["Particulars", "Full-month Budget", "Derived Month Actual", "Variance (B−A)", "Variance %"]
        mr = []

        def monthrow(n, bb, aa):
            return [
                n,
                bb if mb else None,
                aa if mavail else None,
                bb - aa if mavail and mb else None,
                pct((bb - aa) / abs(bb) * 100) if mavail and mb and bb else None,
            ]

        for k in groups:
            bb, aa = mbg.get(k, ZERO), mag.get(k, ZERO)
            if not (mb and mavail and bb == aa == ZERO):
                mr.append(monthrow(m["group"].get(k, {}).get("name", k), bb, aa))
        mr.append(monthrow("Profit / (Loss)", sum(mbg.values(), ZERO), sum(mag.values(), ZERO)))
        if not mavail:
            body += msg("Derived month unavailable. Prior month-end snapshot is required except January.")
        revised = prior_month_revisions(co, ma["period"]) if ma else 0
        body += panel(
            "Derived monthly comparison",
            msg(
                "Movement = current cumulative actual less the previous reported month-end. Postings back-dated into earlier months therefore appear here. Compared with the full month budget."
                + (
                    f" The previous month-end file has been replaced {revised} time(s), so this movement differs from what was first reported."
                    if revised
                    else ""
                )
            )
            + table(mh, mr),
        )
        sheets.append(("Monthly comparison", mh, mr))
    return body, sheets


AR_FLAGS = [
    ("lc", "LC"),
    ("mdr", "MDR"),
    ("nodue", "No due date"),
    ("zerolimit", "Zero credit limit"),
    ("graded", "Grade D"),
    ("gradeu", "Unclassified"),
    ("credit", "Credit balance"),
]
AP_FLAGS = [
    ("nodue", "No due date"),
    ("git", "Goods in transit"),
    ("jnx", "Journal"),
    ("pmt", "Payment"),
    ("prt", "Purchase return"),
    ("debit", "Debit balance"),
]


def row_flags(r, kind, m):
    f = set()
    v = dec(r.get("outstanding"))
    if not r.get("due"):
        f.add("nodue")
    if kind == "ar":
        p = m["customer"].get(r.get("customer"), {})
        g = (p.get("grade") or "U").upper()
        if r.get("lc"):
            f.add("lc")
        if r.get("mdr"):
            f.add("mdr")
        if p.get("credit_limit") not in ("", None) and dec(p["credit_limit"]) == 0:
            f.add("zerolimit")
        if g == "D":
            f.add("graded")
        if g == "U":
            f.add("gradeu")
        if v < 0:
            f.add("credit")
    else:
        f |= {k for k in ("git", "jnx", "pmt", "prt") if k.upper() in r.get("doc", "").upper()}
        if v > 0:
            f.add("debit")
    return f


def ageing_report(kind, u, m, co, date, q, links=True):
    b, allrows = load_rows(kind, co, date, None, u, m)
    rr = filtered(allrows, m, q, kind)
    flagnames = dict(AR_FLAGS if kind == "ar" else AP_FLAGS)
    flag = q.get("flag", "")
    if flag in flagnames:
        rr = [r for r in rr if flag in row_flags(r, kind, m)]
    fname = "customer" if kind == "ar" else "supplier"
    sign = 1 if kind == "ar" else -1
    gross = sum((dec(r["outstanding"]) for r in rr if dec(r["outstanding"]) * sign > 0), ZERO)
    opp = sum((dec(r["outstanding"]) for r in rr if dec(r["outstanding"]) * sign < 0), ZERO)
    basis = q.get("basis", "overdue")
    basis = basis if basis in ("overdue", "document") else "overdue"
    bal = q.get("balance", "gross")
    rows = [
        r
        for r in rr
        if bal == "net" or (dec(r["outstanding"]) * sign > 0 if bal != "opposite" else dec(r["outstanding"]) * sign < 0)
    ]
    overdue = sum(
        (
            dec(r["outstanding"])
            for r in rr
            if dec(r["outstanding"]) * sign > 0 and r.get("due") and r["due"] < r["report_date"]
        ),
        ZERO,
    )
    group = q.get("group", "division")
    allowed = (
        ["bu", "division", "employee", "currency", "customer", "assigned", "grade"]
        if kind == "ar"
        else ["bu", "division", "employee", "currency", "supplier", "sensitivity", "doc_type"]
    )
    if group not in allowed:
        group = "division"
    bounds = ageing_ranges()
    by = collections.defaultdict(lambda: collections.defaultdict(lambda: ZERO))
    accum = collections.defaultdict(lambda: ZERO)
    for r in rows:
        buck = age_bucket(r, kind, basis, bounds)
        amount = dec(r["outstanding"])
        by[row_label(r, group, kind, m)][buck] += amount
        accum[buck] += amount
    labels = (
        (["Not due", "Due today"] if basis == "overdue" else ["Future document"])
        + [
            (str(lo) + "–" + str(hi))
            for lo, hi in zip(([1 if basis == "overdue" else 0] + [x + 1 for x in bounds[:-1]]), bounds)
        ]
        + [">" + str(bounds[-1]), "Unknown date"]
    )
    hdr = ["Group", "Total signed"] + labels
    data = [[group_name(k, group, m), sum(v.values(), ZERO)] + [v[x] for x in labels] for k, v in sorted(by.items())]
    data.append(["TOTAL", sum(accum.values(), ZERO)] + [accum[x] for x in labels])
    body = (
        banner(b, kind)
        + (
            msg("Showing only lines flagged: " + flagnames[flag] + ". All totals on this page are for those lines.")
            if flag in flagnames
            else ""
        )
        + cards(
            [
                (
                    "Gross " + ("receivables" if kind == "ar" else "payable liability"),
                    abs(gross) if b else None,
                    "Normal-sign balances",
                ),
                ("Opposite-sign balances", opp if b else None, "Signed credits / debits"),
                ("Net balance", gross + opp if b else None, "Signed base currency"),
                (
                    "Overdue gross",
                    abs(overdue) if b else None,
                    ("N/A" if not gross else fmt(abs(overdue) / abs(gross) * 100) + "% of gross"),
                ),
            ]
        )
    )
    body += panel("Ageing distribution · selected balance view", bars([(k, accum[k]) for k in labels])) + panel(
        "Ageing analysis · " + group, table(hdr, data)
    )
    dh = [
        "Document",
        "Date",
        "Due",
        "Party",
        "Division",
        "Employee",
        "Outstanding",
        "Flags",
        "Currency",
        "Grade / sensitivity",
        "LC / document type",
        "Discrepancy / MDR",
        "Follow-up",
    ]
    detail = []
    export = []
    # All rows in authorised batch for cross-snapshot note identity; no names or values leaked.
    counts = collections.Counter(identity(kind, r) for r in batch_rows(b))
    for r in rows:
        party = r.get(fname, "")
        p = m[fname].get(party, {})
        key = identity(kind, r)
        key = key if counts[key] == 1 else key + ":" + r["_batch"] + ":" + str(r["_row"])
        x = [
            r.get("doc"),
            r.get("date"),
            r.get("due") or "Unknown",
            party + " · " + p.get("name", ""),
            r.get("division"),
            r.get("employee"),
            dec(r.get("outstanding")),
            ", ".join(n for k, n in flagnames.items() if k in row_flags(r, kind, m)),
            r.get("currency"),
            p.get("grade", p.get("sensitivity", "")),
            r.get("lc", "") if kind == "ar" else row_label(r, "doc_type", kind, m),
            (" / ".join([r.get("discrepancy", ""), r.get("mdr", "")]) if kind == "ar" else ""),
            r.get("followup", ""),
        ]
        export.append(x)
        url = "/note?" + urllib.parse.urlencode(
            {
                "batch": r["_batch"],
                "row": r["_row"],
                "kind": kind,
                "return_to": query_link(kind, q, company=co, date=date),
            }
        )
        detail.append(x[:-1] + [f'<a href="{esc(url)}">View / comment</a>' if links else x[-1]])
    body += panel("Transaction details", table(dh, detail, 400, htmlcols=(12,)))
    if kind == "ar":
        risks = collections.defaultdict(lambda: ZERO)
        for r in rr:
            p = m["customer"].get(r["customer"], {})
            if p.get("grade") in ("D", "X", "U"):
                risks["Grade " + p.get("grade")] += max(ZERO, dec(r["outstanding"]))
            if p.get("credit_limit") not in ("", None) and dec(p.get("credit_limit")) == 0:
                risks["No standard credit approval"] += max(ZERO, dec(r["outstanding"]))
        body += panel(
            "Credit risk indicators · selected scope",
            bars(list(risks.items()))
            + '<p class="small">Risk categories overlap. Zero limit can have special approval; no inference of unauthorised credit.</p>',
        )
    else:
        sens = collections.defaultdict(lambda: ZERO)
        for r in rr:
            if dec(r["outstanding"]) < 0 and r.get("due") and r["due"] < r["report_date"]:
                sens[m["supplier"].get(r["supplier"], {}).get("sensitivity", "Unclassified")] -= dec(r["outstanding"])
        body += panel("Overdue liabilities by supplier sensitivity", bars(sorted(sens.items())))
    return body, [("Ageing", hdr, data), ("Transactions", dh, export)]


def inventory_report(u, m, co, date, q, links=True):
    b, base = load_rows("inventory", co, date, None, u, m)
    rr = filtered(base, m, q, "inventory")
    if q.get("type"):
        rr = [r for r in rr if r.get("type") == q["type"]]
    if q.get("valuation") == "zero":
        rr = [r for r in rr if dec(r["quantity"]) > 0 and dec(r["value"]) == 0]
    if q.get("valuation") == "valued":
        rr = [r for r in rr if dec(r["value"]) > 0]
    keys = set(k for r in rr for k in r if k.startswith("bucket:"))
    labels = validate_buckets(keys) if keys else []
    v = sum((dec(r["value"]) for r in rr), ZERO)
    z = sum(dec(r["quantity"]) > 0 and dec(r["value"]) == 0 for r in rr)
    old = sum((dec(r.get("bucket:" + labels[-1] + ":val")) for r in rr), ZERO) if labels else ZERO
    group = q.get("group", "division")
    if group not in ("bu", "division", "brand", "category", "type", "item"):
        group = "division"
    totals = collections.defaultdict(lambda: collections.defaultdict(lambda: ZERO))
    acc = collections.defaultdict(lambda: ZERO)
    counts = collections.Counter()
    for r in rr:
        k = row_label(r, group, "inventory", m)
        counts[k] += 1
        totals[k]["value"] += dec(r["value"])
        for band in labels:
            x = dec(r.get("bucket:" + band + ":val"))
            totals[k][band] += x
            acc[band] += x
    hdr = ["Group", "Item count", "Stock value"] + labels
    data = [
        [group_name(k, group, m), counts[k], x["value"]] + [x[l] for l in labels] for k, x in sorted(totals.items())
    ]
    data.append(["TOTAL", len(rr), v] + [acc[l] for l in labels])
    body = banner(b, "inventory") + cards(
        [
            ("Stock carrying value", v if b else None, "Includes non-Goods"),
            ("Item lines", len(rr) if b else None, "No mixed-UOM totals"),
            ("Zero-value items", z if b else None, "Positive quantity"),
            ("Oldest bucket", old if b else None, labels[-1] if labels else "Unavailable"),
        ]
    )
    body += panel("Inventory value by ageing range", bars([(l, acc[l]) for l in labels])) + panel(
        "Inventory ageing by " + group, table(hdr, data)
    )
    dh = (
        ["Item", "Description", "Division", "Brand", "Type", "UOM", "Quantity", "Value"]
        + [l + " qty" for l in labels]
        + [l + " value" for l in labels]
        + ["Action"]
    )
    details = []
    exports = []
    for r in rr:
        x = (
            [
                r.get("item"),
                r.get("name"),
                r.get("division"),
                r.get("brand"),
                r.get("type"),
                r.get("unit"),
                dec(r.get("quantity")),
                dec(r.get("value")),
            ]
            + [dec(r.get("bucket:" + l + ":qty")) for l in labels]
            + [dec(r.get("bucket:" + l + ":val")) for l in labels]
        )
        exports.append(x + [""])
        url = "/note?" + urllib.parse.urlencode(
            {
                "batch": r["_batch"],
                "row": r["_row"],
                "kind": "inventory",
                "return_to": query_link("inventory", q, company=co, date=date),
            }
        )
        details.append(x + [f'<a href="{esc(url)}">View / comment</a>'])
    body += (
        panel("Item details", table(dh, details, 300, htmlcols=(len(dh) - 1,)))
        + '<p class="muted">Quantity is only shown at item/UOM level. Inventory header ranges are retained for each snapshot; older ranges are not interpolated. Non-Goods are not physical liquidation candidates.</p>'
    )
    return body, [("Inventory ageing", hdr, data), ("Inventory detail", dh, exports)]


def overview_report(u, m, co, date, q, working=False):
    info = {}
    allrr = {}
    for k in ("ar", "ap", "inventory"):
        if k == "inventory" and u["role"] == "Sales Executive":
            continue
        b, r = load_rows(k, co, date, None, u, m)
        info[k] = b
        allrr[k] = filtered(r, m, q, k)
    b, a, br, ar, bg, ag, avail, prior = (
        financial(co, date, u, m, dict(q, period="ytd"))
        if u["role"] != "Sales Executive"
        else (None, None, [], [], {}, {}, False, None)
    )
    signed = {
        k: sum((dec(r["value"] if k == "inventory" else r["outstanding"]) for r in rr), ZERO) for k, rr in allrr.items()
    }
    aligned = len(info) == 3 and all(info.values()) and len({x["period"] for x in info.values()}) == 1
    wc = sum(signed.values(), ZERO) if aligned else None
    by_days = budget_by_days(br, a["period"], m) if avail and b else None
    body = cards(
        [
            ("Sales", standard(ag, m)["MGP001"] if avail else None, "Cumulative actuals"),
            ("Gross profit", metrics(standard(ag, m))[0] if avail else None, "Cumulative actuals"),
            ("Profit / (Loss)", sum(ag.values(), ZERO) if avail else None, "Cumulative actuals"),
            (
                "Profit variance",
                sum(bg.values(), ZERO) - sum(ag.values(), ZERO) if avail and b else None,
                "Budget less actual" + (", full months" if by_days is not None else ""),
            ),
            *(
                [
                    (
                        "Profit variance by days",
                        sum(by_days.values(), ZERO) - sum(ag.values(), ZERO),
                        "Estimate, " + share_text(a["period"]),
                    )
                ]
                if by_days is not None
                else []
            ),
            ("Net AR", signed.get("ar") if info.get("ar") else None, "Signed"),
            ("Net AP", signed.get("ap") if info.get("ap") else None, "Signed"),
            ("Inventory", signed.get("inventory") if info.get("inventory") else None, "Carrying value"),
            ("Operating working capital", wc, "Aligned available components"),
        ]
    )
    freshness = [
        [NAMES[k], info[k]["period"] if info[k] else "Not uploaded", signed[k] if info[k] else None] for k in info
    ]
    body += panel(
        "Data freshness and balance reconciliation",
        table(["Dataset", "Published as-on date", "Signed balance"], freshness),
    )
    if not aligned:
        body += msg(
            "Working capital is unavailable until AR, AP and inventory have matching reporting dates in the selected scope."
        )
    if aligned:
        by = collections.defaultdict(lambda: collections.defaultdict(lambda: ZERO))
        for k, rr in allrr.items():
            for r in rr:
                by[r["division"]][k] += dec(r.get("value") if k == "inventory" else r.get("outstanding"))
        data = [
            [group_name(k, "division", m), v["ar"], v["ap"], v["inventory"], sum(v.values(), ZERO)]
            for k, v in sorted(by.items())
        ]
        data.append(["TOTAL", signed["ar"], signed["ap"], signed["inventory"], wc])
        body += panel(
            "Operating working capital by division",
            table(["Division", "Net AR", "Signed net AP", "Inventory", "Available OWC"], data),
        ) + panel("Working capital components", bars([(NAMES[k], v) for k, v in signed.items()]))
    else:
        data = []
    if not working and avail and b:
        body += panel(
            "Largest main-group budget variances (Budget − Actual)",
            bars(
                sorted(
                    [
                        (m["group"].get(k, {}).get("name", k), bg.get(k, ZERO) - ag.get(k, ZERO))
                        for k in set(bg) | set(ag)
                    ],
                    key=lambda x: abs(x[1]),
                    reverse=True,
                )[:8]
            ),
        )
    body += '<p class="muted">Available operating working capital is inventory + signed AR + signed AP; this is not a complete balance-sheet working capital or cash-flow statement.</p>'
    return body, [("Freshness", ["Dataset", "Date", "Signed balance"], freshness)] + (
        [("Working capital", ["Division", "AR", "AP", "Inventory", "OWC"], data)] if data else []
    )


# HTTP endpoints; server-side sessions and CSRF tokens. Localhost only.
@app.middleware("http")
async def guard(req, call):
    host = req.headers.get("host", "").split(":")[0].lower()
    if host not in ("localhost", "127.0.0.1"):
        return Response("Local access only", 403)
    if req.method == "POST":
        origin = req.headers.get("origin")
        if origin and urllib.parse.urlparse(origin).netloc != req.headers.get("host"):
            return Response("Invalid request origin", 403)
        try:
            if int(req.headers.get("content-length", "0")) > MAX_UPLOAD + 1024 * 1024:
                return Response("Upload too large", 413)
        except ValueError:
            return Response("Invalid length", 400)
    pref = user(req)
    token = DATE_STYLE.set(pref.get("date_format", "DMY") if pref else "DMY")
    try:
        res = await call(req)
    except InputError as ex:
        res = page(
            "Action could not be completed",
            msg(str(ex), "error") + '<p><a href="/">Return to dashboard</a></p>',
            user(req),
        )
    except Exception:
        # Do not print financial rows or credentials in error traces.
        res = page(
            "Unexpected error",
            msg(
                "The operation failed. No further changes were made by this request. Check the file or contact the application administrator.",
                "error",
            ),
            user(req),
        )
        print("Application request error:", sys.exc_info()[0].__name__, file=sys.stderr)
    DATE_STYLE.reset(token)
    res.headers["Cache-Control"] = "no-store"
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["X-Frame-Options"] = "DENY"
    res.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    )
    return res


@app.get("/ui.js")
async def ui_script():
    return Response(
        """document.addEventListener('DOMContentLoaded',()=>{for(const f of document.querySelectorAll('form.cascade')){for(const name of ['company','bu','division','employee_basis','date']){const el=f.elements.namedItem(name);if(!el)continue;el.addEventListener('change',()=>{const children=name==='company'?['bu','division','employee','version']:name==='bu'?['division','employee']:name==='date'?['employee','version']:name==='division'||name==='employee_basis'?['employee']:[];for(const child of children){const c=f.elements.namedItem(child);if(c)c.value='';}if(f.method.toLowerCase()==='get')f.requestSubmit();});}}const show=d=>{d.removeAttribute('open');d.showModal();};for(const d of document.querySelectorAll('dialog[data-popup]')){show(d);d.querySelector('[data-close]').addEventListener('click',()=>d.close());}for(const f of document.querySelectorAll('form[action="/ai"]'))f.addEventListener('submit',()=>{const b=f.querySelector('button');b.disabled=true;b.textContent='Preparing the brief. This can take up to a minute...';});for(const b of document.querySelectorAll('[data-open]'))b.addEventListener('click',()=>show(document.getElementById(b.dataset.open)));});""",
        media_type="application/javascript",
    )


def auth(req, roles=None):
    u = user(req)
    if not u:
        raise InputError("Sign in first.")
    if u["forcechange"] and req.url.path not in ("/password", "/logout"):
        raise InputError("Change your temporary password before using reports. Visit Change password.")
    if roles and u["role"] not in roles:
        raise InputError("Access denied.")
    return u


def setup_exists():
    if DB is None:
        return False
    with conn() as c:
        return bool(c.execute("SELECT 1 FROM users LIMIT 1").fetchone())


@app.get("/")
async def home(req: Request):
    if not setup_exists():
        return redirect("/setup")
    u = user(req)
    return redirect("/password" if u and u["forcechange"] else "/dashboard" if u else "/login")


@app.get("/setup")
async def setup_page(req: Request):
    if setup_exists():
        return redirect("/")
    d = str(Path.home() / "FinSightAI_V3_Work")
    return page(
        "Initial setup",
        panel(
            "Create private workspace",
            '<form method="post" class="login">'
            + field("Local work folder (absolute path)", inp("folder", d, extra="required"))
            + field("Administrator username", inp("username", "admin", extra="required"))
            + field("Password (at least 12 characters)", inp("password", "", "password", 'required minlength="12"'))
            + field("Confirm password", inp("confirm", "", "password", "required"))
            + "<button>Create empty workspace</button></form>",
        )
        + msg("No master or financial data is installed. Only the local database schema and settings will be created."),
        subtitle="Select a folder on the computer running this application. Avoid cloud-synchronised folders.",
    )


@app.post("/setup")
async def setup_submit(req: Request):
    if setup_exists():
        raise InputError("Initial setup completed already.")
    f = await req.form()
    folder = Path(str(f.get("folder", ""))).expanduser()
    pw = str(f.get("password", ""))
    name = str(f.get("username", "")).strip()
    if not folder.is_absolute() or not name or len(pw) < 12 or pw != f.get("confirm"):
        raise InputError("Enter an absolute folder, username and matching password (12+ characters).")
    set_root(folder)
    with conn() as c:
        if c.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise InputError("Folder already contains an existing FinSight database; use that configuration instead.")
        c.execute(
            "INSERT INTO users(username,password,role,companies,bus,divs,employee) VALUES(?,?,?,?,?,?,?)",
            (name, hashed(pw), "Administrator", "*", "", "", ""),
        )
        audit(c, name, "setup", "Empty workspace created")
    mkdir(CONFIG.parent)
    CONFIG.write_text(js({"root": str(ROOT)}), encoding="utf-8")
    try:
        os.chmod(CONFIG, 0o600)
    except OSError:
        pass
    return redirect("/login")


@app.get("/login")
async def login(req: Request):
    if not setup_exists():
        return redirect("/setup")
    return page(
        "Sign in",
        panel(
            "Your account",
            '<form method="post" class="login">'
            + field("Username", inp("username", extra="required"))
            + field("Password", inp("password", "", "password", "required"))
            + "<button>Sign in</button></form>",
        ),
        subtitle="Management reporting on your private computer.",
    )


LOCK_AFTER = 5
LOCK_MINUTES = 15


@app.post("/login")
async def login_post(req: Request):
    if not setup_exists():
        return redirect("/setup")
    f = await req.form()
    name = str(f.get("username", ""))
    password = str(f.get("password", ""))
    with conn() as c:
        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=LOCK_MINUTES)).isoformat(timespec="seconds")
        last = c.execute(
            "SELECT coalesce(max(id),0) FROM audit WHERE action='login' AND lower(user)=lower(?)", (name[:80],)
        ).fetchone()[0]
        if (
            c.execute(
                "SELECT count(*) FROM audit WHERE action='login_failed' AND lower(user)=lower(?) AND ts>=? AND id>?",
                (name[:80], since, last),
            ).fetchone()[0]
            >= LOCK_AFTER
        ):
            audit(c, name[:80], "login_locked")
            return page(
                "Sign in",
                msg(
                    f"Too many failed attempts. Sign-in for this username is paused for up to {LOCK_MINUTES} minutes.",
                    "error",
                ),
            )
        r = c.execute("SELECT * FROM users WHERE username=? AND active=1", (name,)).fetchone()
        if not r or not verify_pw(password, r["password"]):
            audit(c, name[:80], "login_failed")
            return page("Sign in", msg("Invalid credentials.", "error") + '<a href="/login">Try again</a>')
        raw = secrets.token_urlsafe(40)
        token = hashlib.sha256(raw.encode()).hexdigest()
        c.execute("DELETE FROM sessions WHERE expires<?", (int(time.time()),))
        c.execute(
            "INSERT INTO sessions VALUES(?,?,?,?)",
            (token, r["id"], secrets.token_urlsafe(32), int(time.time()) + 8 * 3600),
        )
        audit(c, r["username"], "login")
    resp = redirect("/password" if r["forcechange"] else "/dashboard")
    resp.set_cookie("fs_session", raw, httponly=True, samesite="strict", max_age=8 * 3600, path="/")
    return resp


@app.post("/logout")
async def logout(req: Request):
    u = auth(req)
    f = await req.form()
    csrf(u, f)
    with conn() as c:
        c.execute(
            "DELETE FROM sessions WHERE token=?", (hashlib.sha256(req.cookies["fs_session"].encode()).hexdigest(),)
        )
        audit(c, u["username"], "logout")
    r = redirect("/login")
    r.delete_cookie("fs_session")
    return r


@app.get("/password")
async def password_page(req: Request):
    u = auth(req)
    return page(
        "Change password",
        panel(
            "Password",
            '<form method="post">'
            + csrf_html(u)
            + field("Current password", inp("old", "", "password", "required"))
            + field("New password (12+ characters)", inp("new", "", "password", 'required minlength="12"'))
            + field("Confirm", inp("confirm", "", "password", "required"))
            + "<button>Save password</button></form>",
        ),
        u,
    )


@app.post("/password")
async def password_save(req: Request):
    u = auth(req)
    f = await req.form()
    csrf(u, f)
    p = str(f.get("new", ""))
    if not verify_pw(str(f.get("old", "")), u["password"]) or p != f.get("confirm") or len(p) < 12:
        raise InputError("Current password or new password confirmation is invalid.")
    with conn() as c:
        c.execute("UPDATE users SET password=?,forcechange=0 WHERE id=?", (hashed(p), u["id"]))
        c.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))
        audit(c, u["username"], "password_changed")
    return redirect("/login")


@app.get("/preferences")
async def preferences(req: Request):
    u = auth(req)
    return page(
        "My preferences",
        panel(
            "Date display",
            '<form method="post">'
            + csrf_html(u)
            + field(
                "Date format",
                select("date_format", [("DMY", "DD/MM/YYYY"), ("ISO", "YYYY-MM-DD")], u.get("date_format", "DMY")),
            )
            + "<button>Save preferences</button></form>",
        ),
        u,
    )


@app.post("/preferences")
async def preferences_save(req: Request):
    u = auth(req)
    f = await req.form()
    csrf(u, f)
    v = str(f.get("date_format", ""))
    if v not in ("DMY", "ISO"):
        raise InputError("Invalid date format")
    with conn() as c:
        c.execute("UPDATE users SET date_format=? WHERE id=?", (v, u["id"]))
        audit(c, u["username"], "preferences_changed")
    return redirect("/preferences")


@app.get("/upload")
async def upload_page(req: Request):
    u = auth(req, IMPORTERS)
    m = masters()
    cos = [(k, v["name"]) for k, v in m["company"].items() if company_ok(u, k)]
    choices = [(k, v) for k, v in NAMES.items() if k != "master" or u["role"] == "Administrator"]
    if u["role"] == "Administrator":
        choices += [("master:" + e, "Master: " + v[0]) for e, v in MASTER.items()]
    body = panel(
        "Upload Excel workbook",
        '<form method="post" enctype="multipart/form-data">'
        + csrf_html(u)
        + field("Dataset", select("kind", choices))
        + field("Company (leave blank if supplied in file)", select("company", cos, "", "From file / master workbook"))
        + field(
            "Reporting date or budget year (if missing in file)",
            inp("period", extra='placeholder="DD/MM/YYYY, YYYY-MM-DD or YYYY (budget)"'),
        )
        + field("Budget version (if missing in file)", inp("version"))
        + field(
            "ERP control total (signed; compared with the file before publishing)",
            inp("control", extra='placeholder="e.g. 80,000.00 or (34,500.00)"'),
        )
        + field("Excel file (.xlsx)", '<input type="file" name="file" accept=".xlsx" required>')
        + "<button>Upload and map fields</button></form>",
    )
    with conn() as c:
        rr = c.execute("SELECT * FROM batches ORDER BY created DESC LIMIT 300").fetchall()
    rows = [
        [
            r["kind"],
            r["company"],
            r["period"],
            r["version"],
            r["filename"],
            r["rows"],
            "Published" if r["active"] else "Superseded",
            r["created"][:19],
            r["created_by"],
        ]
        for r in rr
        if not r["company"] and u["role"] == "Administrator" or company_ok(u, r["company"])
    ]
    return page(
        "Data management",
        body
        + panel(
            "Upload history",
            table(["Dataset", "Company", "Date/year", "Version", "File", "Rows", "Status", "Uploaded", "User"], rows),
        ),
        u,
        "upload",
        "Import → select sheet → map columns → validate → publish. Original data remains unchanged.",
    )


@app.post("/upload")
async def upload_post(req: Request):
    u = auth(req, IMPORTERS)
    f = await req.form()
    csrf(u, f)
    kind = str(f.get("kind", ""))
    co = str(f.get("company", ""))
    if kind not in SCHEMAS and kind != "master" and kind not in ["master:" + e for e in MASTER]:
        raise InputError("Unknown dataset")
    if kind.startswith("master") and u["role"] != "Administrator":
        raise InputError("Only Administrator can import masters.")
    if co and not company_ok(u, co):
        raise InputError("Company outside scope")
    if u["role"] != "Administrator" and not co:
        raise InputError("Select an authorised company")
    if u["role"] != "Administrator" and (csvset(u["bus"]) or csvset(u["divs"])):
        raise InputError("Company-wide import requires unscoped Finance/CFO access.")
    file = f.get("file")
    if not file or not hasattr(file, "read"):
        raise InputError("Select an Excel file")
    name = Path(str(file.filename).replace("\\", "/")).name
    if not name.lower().endswith(".xlsx"):
        raise InputError("Only .xlsx accepted, not macro-enabled files.")
    raw = await file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise InputError("File beyond upload size limit")
    period = str(f.get("period", "")).strip()
    if period and kind in ("actual", "ar", "ap", "inventory"):
        period = iso(period)
    control = str(f.get("control", "")).strip()
    if control and not kind.startswith("master"):
        control = str(money(control))
    sid = uuid.uuid4().hex
    path = stage_path(sid)
    path.write_bytes(raw)
    try:
        w = open_book(path)
        if kind.startswith("master:"):
            p = [
                dict(
                    kind=kind,
                    sheet=next(
                        (s for s in w.sheetnames if norm(s) == norm(MASTER[kind.split(":")[1]][0])), w.sheetnames[0]
                    ),
                    header=1,
                )
            ]
        else:
            p = infer_plan(w, kind)
        w.close()
        with conn() as c:
            c.execute(
                "INSERT INTO stages(id,user,kind,filename,company,period,version,created,plan,control) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (sid, u["username"], kind, name, co, period, str(f.get("version", "")).strip(), NOW(), js(p), control),
            )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return redirect("/sheets?sid=" + sid)


@app.get("/sheets")
async def sheets(req: Request):
    u = auth(req, IMPORTERS)
    sid = req.query_params.get("sid", "")
    s = stage_info(sid, u)
    w = open_book(stage_path(sid))
    p = json.loads(s["plan"])
    body = '<form method="post">' + csrf_html(u) + inp("sid", sid, "hidden")
    for i, d in enumerate(p):
        label = MASTER[d["kind"].split(":")[1]][0] if d["kind"].startswith("master:") else NAMES[d["kind"]]
        body += (
            '<div class="stack">'
            + field(
                label,
                select(
                    "sheet" + str(i),
                    [(x, x) for x in w.sheetnames],
                    d["sheet"],
                    "Skip / not present" if s["kind"] == "master" else None,
                ),
            )
            + field("Header row", inp("header" + str(i), d["header"], "number", 'min="1" max="100" required'))
            + "</div>"
        )
    w.close()
    return page(
        "Select workbook sheets",
        panel("Worksheet mapping", body + "<button>Continue to field mapping</button></form>"),
        u,
        "upload",
        "Select a different worksheet or header row if the ERP format has changed.",
    )


@app.post("/sheets")
async def sheets_post(req: Request):
    u = auth(req, IMPORTERS)
    f = await req.form()
    csrf(u, f)
    sid = str(f.get("sid", ""))
    s = stage_info(sid, u)
    p = json.loads(s["plan"])
    w = open_book(stage_path(sid))
    for i, d in enumerate(p):
        d["sheet"] = str(f.get("sheet" + str(i), ""))
        try:
            d["header"] = int(f.get("header" + str(i), 1))
        except ValueError:
            raise InputError("Invalid header row")
        if not 1 <= d["header"] <= 100 or (d["sheet"] and d["sheet"] not in w.sheetnames):
            raise InputError("Invalid worksheet or header")
    w.close()
    if not any(x["sheet"] for x in p):
        raise InputError("Select at least one worksheet")
    if len({x["sheet"] for x in p if x["sheet"]}) != sum(bool(x["sheet"]) for x in p):
        raise InputError("A worksheet cannot map to two master entities")
    with conn() as c:
        c.execute("UPDATE stages SET plan=? WHERE id=?", (js(p), sid))
    return redirect("/mapping?sid=" + sid)


@app.get("/mapping")
async def mapping(req: Request):
    u = auth(req, IMPORTERS)
    sid = req.query_params.get("sid", "")
    s = stage_info(sid, u)
    w = open_book(stage_path(sid))
    plans = json.loads(s["plan"])
    m = masters()
    body = '<form method="post" action="/validate">' + csrf_html(u) + inp("sid", sid, "hidden")
    for i, p in enumerate(plans):
        if not p["sheet"]:
            continue
        h = headers(w, p["sheet"], p["header"])
        fields = mapping_fields(p["kind"], m, h)
        used = set()
        with conn() as c:
            old = c.execute("SELECT data FROM mappings WHERE signature=?", (fingerprint(p["kind"], h),)).fetchone()
        saved = json.loads(old[0]) if old else None
        if preview_path(sid).exists():
            try:
                prev = json.loads(preview_path(sid).read_text(encoding="utf-8"))
                if prev["plans"] == plans:
                    saved = prev["maps"][i]
            except (OSError, ValueError, KeyError, IndexError):
                pass
        ls = "".join(f'<option value="{esc(x)}">' for x in fields)
        rr = []
        sample = next(w[p["sheet"]].iter_rows(min_row=p["header"] + 1, max_row=p["header"] + 1, values_only=True), ())
        for j, x in enumerate(h):
            target = saved[j] if saved and j < len(saved) else canonical(p["kind"], x, used, m)
            used.add(target)
            # Blank target deliberately ignores the source; each source position is distinct.
            rr.append(
                [
                    j + 1,
                    x or "(unlabelled)",
                    sval(sample[j])[:90] if j < len(sample) else "",
                    f'<input class="mapinput" name="m_{i}_{j}" list="targets{i}" value="{esc(target)}" placeholder="Ignore">',
                ]
            )
        reqs = MASTER[p["kind"].split(":")[1]][2] if p["kind"].startswith("master:") else SCHEMAS[p["kind"]][1]
        body += panel(
            p["sheet"] + " → " + p["kind"],
            '<p class="small">Required targets: '
            + esc(", ".join(reqs))
            + '</p><datalist id="targets'
            + str(i)
            + '">'
            + ls
            + "</datalist>"
            + table(
                ["Column", "Source heading", "Example from first row", "Target field (editable)"],
                rr,
                MAX_COLS,
                htmlcols=(3,),
            ),
        )
    w.close()
    body += (
        msg(
            "Blank target = ignore. Repeated Delay headers: keep the correct delay column; verify the second and map a different meaning only if confirmed. Actual division target: div:DIVCODE. Inventory range target: bucket:0-30:qty and bucket:0-30:val (or bucket:>360:qty/val). Confirm all mappings. Saved successful mappings are reused for identical headers."
        )
        + "<button>Validate mapped upload</button></form>"
    )
    return page(
        "Field mapping",
        body,
        u,
        "upload",
        "Every column is identified by position. Change or clear individual mappings before validation.",
    )


@app.post("/validate")
async def validate(req: Request):
    u = auth(req, IMPORTERS)
    f = await req.form()
    csrf(u, f)
    sid = str(f.get("sid", ""))
    s = stage_info(sid, u)
    w = open_book(stage_path(sid))
    plans = json.loads(s["plan"])
    maps = []
    for i, p in enumerate(plans):
        h = headers(w, p["sheet"], p["header"]) if p["sheet"] else []
        mp = []
        for j in range(len(h)):
            t = str(f.get(f"m_{i}_{j}", "")).strip()
            if t.startswith("bucket:"):
                t = bucket_field(t) or t
            mp.append(t)
        maps.append(mp)
    rec, errs, warns, co, period, ver, total = validate_import(w, plans, maps, s)
    w.close()
    if not s["kind"].startswith("master") and not company_ok(u, co):
        errs.append("Company outside scope.")
    payload = dict(
        records=rec,
        errors=errs,
        warnings=warns,
        company=co,
        period=period,
        version=ver,
        total=str(total),
        maps=maps,
        plans=plans,
        checksum=hashlib.sha256(stage_path(sid).read_bytes()).hexdigest(),
    )
    preview_path(sid).write_text(js(payload), encoding="utf-8")
    body = cards(
        [
            ("Canonical rows", len(rec), "Prepared records"),
            ("Control total", total, "Signed amount, where applicable"),
            ("Errors", len(errs), "Must resolve"),
            ("Warnings", len(warns), "Review before publish"),
        ]
    )
    body += panel(
        "Detected issues",
        (
            table(["Severity", "Issue"], [["ERROR", x] for x in errs] + [["WARNING", x] for x in warns])
            if errs or warns
            else msg("Validation passed.", "ok")
        ),
    )
    body += panel("Upload details", table(["Company", "Reporting period", "Version"], [[co, period, ver]]))
    if rec and not errs:
        with conn() as c:
            old = c.execute(
                "SELECT id FROM batches WHERE kind=? AND company=? AND period=? AND version=? AND active=1",
                (s["kind"], co, period, ver),
            ).fetchone()
        body += panel(
            "Publish",
            '<form method="post" action="/publish">'
            + csrf_html(u)
            + inp("sid", sid, "hidden")
            + (msg("An active version exists. It will be superseded, never deleted.") if old else "")
            + field(
                "Reason / acknowledgement",
                inp("reason", extra='required placeholder="Initial upload / correction and warnings reviewed"'),
            )
            + '<label><input type="checkbox" name="confirm" value="yes" required> I confirm this complete upload and have reviewed warnings.</label><button>Publish data</button></form>',
        )
    body += '<p><a class="btn secondary" href="/mapping?sid=' + sid + '">Return to field mapping</a></p>'
    return page("Validation preview", body, u, "upload")


@app.post("/publish")
async def publish(req: Request):
    u = auth(req, IMPORTERS)
    f = await req.form()
    csrf(u, f)
    sid = str(f.get("sid", ""))
    s = stage_info(sid, u)
    if f.get("confirm") != "yes" or not str(f.get("reason", "")).strip():
        raise InputError("Confirm complete upload and reason")
    p = json.loads(preview_path(sid).read_text(encoding="utf-8"))
    if p["errors"] or hashlib.sha256(stage_path(sid).read_bytes()).hexdigest() != p["checksum"]:
        raise InputError("Validation failed or file changed")
    if not s["kind"].startswith("master") and not company_ok(u, p["company"]):
        raise InputError("Forbidden company")
    if s["kind"].startswith("master") and u["role"] != "Administrator":
        raise InputError("Master permission denied")
    # Revalidate against latest master to prevent stale preview publishing.
    w = open_book(stage_path(sid))
    re, errors, warnings, co, period, ver, total = validate_import(w, p["plans"], p["maps"], s)
    w.close()
    if errors or js(re) != js(p["records"]):
        raise InputError("Master data changed or validation failed. Validate again.")
    if set(warnings) != set(p["warnings"]):
        raise InputError("Warnings changed; validate again.")
    bid = uuid.uuid4().hex
    dest = ROOT / "imports" / bid
    mkdir(dest)
    (dest / "source.xlsx").write_bytes(stage_path(sid).read_bytes())
    (dest / "mapping.json").write_text(js({"plans": p["plans"], "maps": p["maps"]}), encoding="utf-8")
    with conn() as c:
        old = c.execute(
            "SELECT id,checksum FROM batches WHERE kind=? AND company=? AND period=? AND version=? AND active=1",
            (s["kind"], co, period, ver),
        ).fetchone()
        # Include mapping signature: same source bytes with different mapping can legally replace.
        map_hash = hashlib.sha256(js([p["plans"], p["maps"]]).encode()).hexdigest()
        checksum = p["checksum"] + ":" + map_hash
        if old and old["checksum"] == checksum:
            c.execute("DELETE FROM stages WHERE id=?", (sid,))
            shutil.rmtree(dest)
            stage_path(sid).unlink(missing_ok=True)
            preview_path(sid).unlink(missing_ok=True)
            return page(
                "Already published",
                msg("Identical workbook and mapping already active; no duplicate rows created.", "ok")
                + '<a href="/upload">Upload another file</a>',
                u,
                "upload",
            )
        if old:
            c.execute("UPDATE batches SET active=0 WHERE id=?", (old["id"],))
        c.execute(
            "INSERT INTO batches VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                bid,
                s["kind"],
                co,
                period,
                ver,
                s["filename"],
                checksum,
                NOW(),
                u["username"],
                1,
                str(f["reason"])[:1000],
                js(warnings),
                len(re),
            ),
        )
        c.executemany("INSERT INTO facts VALUES(?,?,?)", [(bid, i, js(r)) for i, r in enumerate(re, 1)])
        if s["kind"].startswith("master"):
            for r in re:
                e = r["_entity"]
                d = {k: v for k, v in r.items() if not k.startswith("_")}
                prev = c.execute("SELECT data FROM master WHERE entity=? AND code=?", (e, d["code"])).fetchone()
                if prev:
                    d = {**json.loads(prev[0]), **d}  # columns absent from this file keep their existing values
                c.execute(
                    "INSERT INTO master VALUES(?,?,?) ON CONFLICT(entity,code) DO UPDATE SET data=excluded.data",
                    (e, d["code"], js(d)),
                )
        for plan, mp in zip(p["plans"], p["maps"]):
            if not plan["sheet"]:
                continue
            w = open_book(stage_path(sid))
            h = headers(w, plan["sheet"], plan["header"])
            w.close()
            c.execute(
                "INSERT INTO mappings VALUES(?,?) ON CONFLICT(signature) DO UPDATE SET data=excluded.data",
                (fingerprint(plan["kind"], h), js(mp)),
            )
        audit(
            c,
            u["username"],
            "publish",
            f"{s['kind']} {co} {period} {ver}; {len(re)} rows; replaced {old['id'] if old else 'none'}; reason: {f['reason']}",
        )
        c.execute("DELETE FROM stages WHERE id=?", (sid,))
    stage_path(sid).unlink(missing_ok=True)
    preview_path(sid).unlink(missing_ok=True)
    return page(
        "Upload published",
        msg(f"{len(re):,} canonical records published. Original workbook and audit history retained.", "ok")
        + '<div class="stack"><a class="btn" href="/upload">Upload another dataset</a><a class="btn secondary" href="/dashboard">Open dashboard</a></div>',
        u,
        "upload",
    )


@app.get("/masters")
async def master_page(req: Request):
    u = auth(req, IMPORTERS)
    if u["role"] != "Administrator":
        return page("Master records", msg("Master data maintenance is restricted to Administrator."), u, "masters")
    m = masters()
    e = req.query_params.get("entity", "account")
    if e not in MASTER:
        e = "account"
    fields = MASTER[e][1]
    r = [[d.get(f, "") for f in fields] for d in m[e].values()]
    return page(
        "Master records",
        panel(
            "Master tables",
            '<form class="filters">'
            + field("Master", select("entity", [(k, v[0]) for k, v in MASTER.items()], e))
            + "<button>View</button></form>"
            + table(fields, r, 500),
        )
        + '<p class="muted">Update through validated Master workbook or individual master uploads. Changes are upserts; existing codes remain for historical use.</p>',
        u,
        "masters",
    )


@app.get("/admin")
async def admin(req: Request):
    u = auth(req, ADMIN)
    with conn() as c:
        users = c.execute(
            "SELECT id,username,role,companies,bus,divs,employee,active,ai_access FROM users ORDER BY id"
        ).fetchall()
    rows = [
        [r[k] for k in ("username", "role", "companies", "bus", "divs", "employee", "active", "ai_access")]
        + [f'<a href="/useredit?id={r["id"]}">Edit / reset</a>']
        for r in users
    ]
    body = panel(
        "Users and scope",
        table(
            ["Username", "Role", "Companies", "BU codes", "Division codes", "Employee", "Active", "Cloud AI", "Manage"],
            rows,
            htmlcols=(8,),
        ),
    ) + panel(
        "Create user",
        '<form method="post" action="/useredit">'
        + csrf_html(u)
        + inp("id", "", "hidden")
        + field("Username", inp("username", extra="required"))
        + field("Temporary password (12+ characters)", inp("password", "", "password", 'required minlength="12"'))
        + field("Role", select("role", [(r, r) for r in ROLES], "Viewer"))
        + field("Company codes (comma-separated; * = all)", inp("companies", extra="required"))
        + field("BU codes (comma-separated)", inp("bus"))
        + field("Division codes (comma-separated)", inp("divs"))
        + field("Employee code", inp("employee"))
        + '<label><input type="checkbox" name="active" checked> Active user</label><label><input type="checkbox" name="ai_access"> Permit cloud AI</label><button>Create user</button></form>',
    )
    body += panel(
        "Local configuration",
        "<p>Working folder: <code>"
        + esc(str(ROOT))
        + '</code></p><form method="post" action="/settings">'
        + csrf_html(u)
        + field(
            "AR/AP ageing boundaries (comma-separated, ascending)", inp("ageing", ",".join(map(str, ageing_ranges())))
        )
        + field("Inventory value reconciliation tolerance", inp("tolerance", setting("inventory_tolerance")))
        + field(
            "AI mode",
            select("ai_mode", [("off", "Rules only (no cloud)"), ("n8n", "n8n + Claude")], setting("ai_mode", "off")),
        )
        + field("n8n webhook URL (this computer or n8n Cloud)", inp("n8n_url", setting("n8n_url")))
        + '<p class="small">API key stays in n8n; set FINSIGHT_N8N_TOKEN in the app process environment. Cloud transmission requires each request’s consent and the user’s AI permission. With an n8n Cloud address, the figures also pass through n8n’s servers. Do not use company data without approval.</p><button>Save settings</button></form>',
    )
    env = setting("environment", "DEMO")
    body += panel(
        "Workspace environment · " + env,
        (
            (
                '<p>This workspace is marked DEMO. Mark it PRODUCTION before loading company data; data reset is then locked.</p><form method="post" action="/environment">'
                + csrf_html(u)
                + field("Current administrator password", inp("password", "", "password", "required"))
                + "<button>Mark as PRODUCTION</button></form>"
            )
            if env != "PRODUCTION"
            else "<p>Data reset is locked. " + esc(UNLOCK_HELP) + "</p>"
        ),
    )
    body += panel(
        "Backup",
        '<form method="post" action="/backup">'
        + csrf_html(u)
        + '<button>Create local backup</button></form><p class="small">Creates one ZIP with the database and every original workbook. It is not encrypted: store it on a restricted, IT-approved location. To restore, stop FinSight, extract the ZIP to a new empty folder and start with --work-dir pointing to that folder.</p>',
    )
    body += panel(
        "Initialise reporting data",
        '<p>Remove periodic data only, or all master and periodic records, before go-live. Requires administrator password and typed confirmation. A backup is offered first, and the audit trail is always kept.</p><a class="btn secondary" href="/reset-data">Reset reporting data</a>',
    )
    return page("Administration", body, u, "admin")


@app.get("/useredit")
async def useredit(req: Request):
    u = auth(req, ADMIN)
    with conn() as c:
        r = c.execute("SELECT * FROM users WHERE id=?", (req.query_params.get("id"),)).fetchone()
    if not r:
        raise InputError("User not found")
    return page(
        "Edit user",
        panel(
            "User permissions",
            '<form method="post">'
            + csrf_html(u)
            + inp("id", r["id"], "hidden")
            + field("Username", inp("username", r["username"], extra="required"))
            + field("New temporary password (blank keeps existing)", inp("password", "", "password"))
            + field("Role", select("role", [(x, x) for x in ROLES], r["role"]))
            + field("Companies", inp("companies", r["companies"]))
            + field("BU codes", inp("bus", r["bus"]))
            + field("Division codes", inp("divs", r["divs"]))
            + field("Employee code", inp("employee", r["employee"]))
            + '<label><input type="checkbox" name="active" '
            + ("checked" if r["active"] else "")
            + '> Active</label><label><input type="checkbox" name="ai_access" '
            + ("checked" if r["ai_access"] else "")
            + "> Permit cloud AI</label><button>Save user</button></form>",
        ),
        u,
        "admin",
    )


@app.post("/useredit")
async def user_save(req: Request):
    u = auth(req, ADMIN)
    f = await req.form()
    csrf(u, f)
    uid = str(f.get("id", ""))
    name = str(f.get("username", "")).strip()
    role = str(f.get("role", ""))
    pw = str(f.get("password", ""))
    m = masters()
    co = str(f.get("companies", "")).strip()
    bu = str(f.get("bus", "")).strip()
    dv = str(f.get("divs", "")).strip()
    emp = str(f.get("employee", "")).strip()
    active = int("active" in f)
    ai_access = int("ai_access" in f)
    if role not in ROLES or not name or not co:
        raise InputError("Username, role and company access required")
    if (
        csvset(co) - set(m["company"]) - {"*"}
        or csvset(bu) - set(m["bu"])
        or csvset(dv) - set(m["division"])
        or (emp and emp not in m["employee"])
    ):
        raise InputError("Unknown scope code")
    if role == "BU Head" and not bu or role == "Division Manager" and not dv or role == "Sales Executive" and not emp:
        raise InputError("Specific role requires scope code")
    if role == "Sales Executive" and m["employee"].get(emp, {}).get("status", "").lower() != "active":
        raise InputError("Sales Executive requires an active employee.")
    if pw and len(pw) < 12 or not uid and len(pw) < 12:
        raise InputError("Password must be at least 12 characters")
    if uid and int(uid) == u["id"] and (not active or role != "Administrator"):
        raise InputError("Cannot remove your own administrator access")
    with conn() as c:
        keys = ("username", "role", "companies", "bus", "divs", "employee", "active", "ai_access")
        old = c.execute("SELECT " + ",".join(keys) + " FROM users WHERE id=?", (uid or -1,)).fetchone()
        try:
            if uid:
                c.execute(
                    "UPDATE users SET username=?,role=?,companies=?,bus=?,divs=?,employee=?,active=?,ai_access=? WHERE id=?",
                    (name, role, co, bu, dv, emp, active, ai_access, uid),
                )
                if pw:
                    c.execute("UPDATE users SET password=?,forcechange=1 WHERE id=?", (hashed(pw), uid))
                c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
            else:
                c.execute(
                    "INSERT INTO users(username,password,role,companies,bus,divs,employee,active,forcechange,ai_access) VALUES(?,?,?,?,?,?,?,?,1,?)",
                    (name, hashed(pw), role, co, bu, dv, emp, active, ai_access),
                )
        except sqlite3.IntegrityError:
            raise InputError("Username already exists")
        new = dict(zip(keys, (name, role, co, bu, dv, emp, active, ai_access)))
        changes = (
            [f"{k}: {old[k]} -> {v}" for k, v in new.items() if str(old[k]) != str(v)]
            if old
            else [f"{k}: {v}" for k, v in new.items()]
        )
        audit(
            c,
            u["username"],
            "user_change" if old else "user_created",
            name + " | " + ("; ".join(changes) or "no field changed") + (" | password reset" if pw and old else ""),
        )
    return redirect("/admin")


@app.post("/settings")
async def settings_post(req: Request):
    u = auth(req, ADMIN)
    f = await req.form()
    csrf(u, f)
    try:
        bounds = [int(x.strip()) for x in str(f.get("ageing", "")).split(",")]
        tol = money(f.get("tolerance"))
        assert bounds and bounds == sorted(set(bounds)) and min(bounds) > 0 and max(bounds) < 100000 and tol >= 0
    except Exception:
        raise InputError("Enter ascending positive ageing boundaries and non-negative tolerance")
    mode = str(f.get("ai_mode", "off"))
    url = str(f.get("n8n_url", "")).strip()
    if mode not in ("off", "n8n"):
        raise InputError("Invalid AI mode")
    url = n8n_endpoint(url)
    with conn() as c:
        new = [("ageing", js(bounds)), ("inventory_tolerance", str(tol)), ("ai_mode", mode), ("n8n_url", url)]
        changes = [f"{k}: {setting(k)} -> {v}" for k, v in new if setting(k) != v]
        for k, v in new:
            c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, v))
        audit(c, u["username"], "settings_changed", "; ".join(changes) or "no field changed")
    return redirect("/admin")


UNLOCK_FILE = "ALLOW_PRODUCTION_RESET.txt"
UNLOCK_TEXT = "ALLOW PRODUCTION RESET"
UNLOCK_HELP = f"To unlock one reset, a person with access to the work folder must create the file {UNLOCK_FILE} there containing the words {UNLOCK_TEXT}. The file is removed after use."


def reset_locked():
    """Production needs a second control outside the application: a file placed in the work folder."""
    if setting("environment", "DEMO") != "PRODUCTION":
        return False
    try:
        return (ROOT / UNLOCK_FILE).read_text(encoding="utf-8-sig").strip() != UNLOCK_TEXT
    except (OSError, ValueError):
        return True


@app.post("/environment")
async def environment(req: Request):
    u = auth(req, ADMIN)
    f = await req.form()
    csrf(u, f)
    if not verify_pw(str(f.get("password", "")), u["password"]):
        raise InputError("Incorrect password.")
    with conn() as c:
        c.execute("UPDATE settings SET value='PRODUCTION' WHERE key='environment'")
        audit(c, u["username"], "environment_changed", "PRODUCTION")
    return redirect("/admin")


RESET_PHRASE = {"periodic": "RESET PERIODIC DATA", "all": "RESET ALL DATA"}


@app.get("/reset-data")
async def reset_data_page(req: Request):
    u = auth(req, ADMIN)
    if reset_locked():
        return page(
            "Reset reporting data",
            msg("This workspace is marked PRODUCTION and reset is locked. " + UNLOCK_HELP, "error")
            + '<a href="/admin">Administration</a>',
            u,
            "admin",
        )
    with conn() as c:
        counts = [
            (label, c.execute("SELECT count(*) FROM " + k).fetchone()[0])
            for k, label in (
                ("master", "Master records"),
                ("batches", "Published uploads (all versions)"),
                ("facts", "Data rows"),
                ("notes", "Comments"),
                ("stages", "Uploads in progress"),
            )
        ]
    return page(
        "Reset reporting data",
        msg(
            'This cannot be undone in the active workspace. "Periodic data" removes all budgets, actuals, AR, AP and inventory uploads with their versions and comments. "All data" also removes master records and field mappings, deactivates non-administrator users and switches cloud AI off. The audit trail and existing backups are kept.',
            "error",
        )
        + panel("Current records", table(["Dataset", "Rows"], counts))
        + panel(
            "Confirm reset",
            '<form method="post">'
            + csrf_html(u)
            + field(
                "What to reset",
                select(
                    "scope", [("periodic", "Periodic data only"), ("all", "All data (master and periodic)")], "periodic"
                ),
            )
            + field("Current administrator password", inp("password", "", "password", "required"))
            + field(
                "Type RESET PERIODIC DATA or RESET ALL DATA, matching your choice",
                inp("confirmation", extra='required autocomplete="off"'),
            )
            + '<label><input type="checkbox" name="backup" value="yes" checked> Create a full backup first (recommended)</label><label><input type="checkbox" name="confirm" value="yes" required> I understand that the selected data will be removed.</label><button>Reset data</button></form>',
        )
        + '<p><a class="btn secondary" href="/admin">Cancel / Administration</a></p>',
        u,
        "admin",
    )


@app.post("/reset-data")
async def reset_data(req: Request):
    u = auth(req, ADMIN)
    f = await req.form()
    csrf(u, f)
    what = str(f.get("scope", ""))
    if reset_locked():
        raise InputError("Reset is locked for a PRODUCTION workspace. " + UNLOCK_HELP)
    if (
        what not in RESET_PHRASE
        or f.get("confirm") != "yes"
        or f.get("confirmation") != RESET_PHRASE[what]
        or not verify_pw(str(f.get("password", "")), u["password"])
    ):
        raise InputError("Incorrect password or reset confirmation.")
    saved = make_backup(u).name if f.get("backup") == "yes" else ""
    BRIEFS.clear()
    with conn() as c:
        ids = [
            r["id"]
            for r in c.execute(
                "SELECT id FROM batches" + (" WHERE kind NOT LIKE 'master%'" if what == "periodic" else "")
            )
        ]
    # Move application-owned files aside before clearing the database, so a failure can be rolled back. Do not follow symlinks.
    quarantine = ROOT / ("reset-pending-" + uuid.uuid4().hex)
    quarantine.mkdir()
    moved = []
    try:
        for name in ("imports", "staging", "exports"):
            src = ROOT / name
            if src.is_symlink():
                raise InputError("Reset aborted: application subdirectory is a symlink")
            mkdir(src)
            mkdir(quarantine / name)
            for item in list(src.iterdir()):
                if name == "imports" and what == "periodic" and item.name not in ids:
                    continue
                target = quarantine / name / item.name
                item.rename(target)
                moved.append((target, item))
        with conn() as c:
            c.execute("PRAGMA secure_delete=ON")
            c.execute("BEGIN IMMEDIATE")
            counts = {
                k: c.execute("SELECT count(*) FROM " + k).fetchone()[0]
                for k in ("master", "batches", "facts", "notes", "stages", "mappings")
            }
            c.executemany("DELETE FROM facts WHERE batch=?", [(x,) for x in ids])
            c.executemany("DELETE FROM batches WHERE id=?", [(x,) for x in ids])
            for k in ("notes", "stages"):
                c.execute("DELETE FROM " + k)
            if what == "all":
                for k in ("master", "mappings"):
                    c.execute("DELETE FROM " + k)
                c.execute("UPDATE users SET active=0,ai_access=0 WHERE role!='Administrator'")
                c.execute("DELETE FROM sessions WHERE user_id!=?", (u["id"],))
                c.execute("UPDATE settings SET value='off' WHERE key='ai_mode'")
            audit(
                c,
                u["username"],
                "data_reset",
                what + "; backup: " + (saved or "declined") + "; rows before: " + js(counts),
            )
    except Exception:
        for target, item in reversed(moved):
            try:
                target.rename(item)
            except OSError:
                pass
        shutil.rmtree(quarantine, ignore_errors=True) if not any(t.exists() for t, _ in moved) else None
        raise
    (ROOT / UNLOCK_FILE).unlink(missing_ok=True)
    left = ""
    try:
        shutil.rmtree(quarantine)
    except OSError:
        left = " Some old files remain in " + quarantine.name + "; an administrator must remove them manually."
    return page(
        "Reporting data reset",
        msg(
            (
                "Periodic data removed. Master records and users are unchanged."
                if what == "periodic"
                else "Reporting workspace is empty. Reimport master and monthly files; reassign and reactivate users."
            )
            + (" Backup: " + saved + "." if saved else " No backup was taken.")
            + " The audit trail was kept."
            + left
            + " This is logical deletion, not certified physical erasure.",
            "ok",
        )
        + '<a href="/admin">Administration</a>',
        u,
        "admin",
    )


def make_backup(u):
    path = (
        ROOT
        / "backups"
        / ("finsight-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6] + ".zip")
    )
    tmp = path.with_suffix(".sqlite3")
    try:
        with conn() as c:
            target = sqlite3.connect(tmp)
            try:
                c.backup(target)
            finally:
                target.close()
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(tmp, "database/finsight.sqlite3")
            for item in sorted((ROOT / "imports").rglob("*")):
                if item.is_file() and not item.is_symlink():
                    z.write(item, item.relative_to(ROOT).as_posix())
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        tmp.unlink(missing_ok=True)
    with conn() as c:
        audit(c, u["username"], "backup", path.name)
    return path


@app.post("/backup")
async def backup(req: Request):
    u = auth(req, ADMIN)
    f = await req.form()
    csrf(u, f)
    path = make_backup(u)
    return page(
        "Backup created",
        msg("Database and original workbooks saved to: " + str(path), "ok") + '<a href="/admin">Administration</a>',
        u,
        "admin",
    )


@app.get("/audit")
async def audit_page(req: Request):
    u = auth(req, ADMIN)
    with conn() as c:
        r = c.execute("SELECT ts,user,action,detail FROM audit ORDER BY id DESC LIMIT 1000").fetchall()
    return page(
        "Audit trail",
        panel("Recent actions", table(["Timestamp UTC", "User", "Action", "Detail"], [list(x) for x in r])),
        u,
        "audit",
    )


def safe_return(kind, value):
    fallback = "/" + kind
    if kind not in ("ar", "ap", "inventory"):
        return "/dashboard"
    try:
        p = urllib.parse.urlsplit(str(value or ""))
        if not p.scheme and not p.netloc and p.path == fallback and len(p.query) < 2500 and not p.fragment:
            return fallback + ("?" + p.query if p.query else "")
    except ValueError:
        pass
    return fallback


def get_note_row(u, bid, num, kind):
    with conn() as c:
        b = c.execute("SELECT * FROM batches WHERE id=? AND kind=?", (bid, kind)).fetchone()
        r = c.execute("SELECT * FROM facts WHERE batch=? AND rownum=?", (bid, num)).fetchone()
    if not b or not r:
        raise InputError("Record unavailable")
    d = dict(json.loads(r["data"]), _batch=bid, _row=r["rownum"])
    m = masters()
    if not scope(u, d, kind, m):
        raise InputError("Record unavailable")
    k = line_id(kind, d, batch_rows(dict(b)))
    return dict(b), d, k


@app.get("/note")
async def notes_page(req: Request):
    u = auth(req)
    kind = req.query_params.get("kind", "")
    bid = req.query_params.get("batch", "")
    num = req.query_params.get("row", "")
    if kind not in ("ar", "ap", "inventory"):
        raise InputError("Invalid note type")
    b, d, k = get_note_row(u, bid, num, kind)
    back = safe_return(kind, req.query_params.get("return_to"))
    with conn() as c:
        rr = c.execute(
            "SELECT created,user,body FROM notes WHERE kind=? AND identity=? ORDER BY id DESC", (kind, k)
        ).fetchall()
    body = (
        '<p><a class="btn secondary" href="'
        + esc(back)
        + '">← Back to filtered report</a></p>'
        + panel(
            "Record",
            table(
                ["Field", "Value"],
                [[a, v] for a, v in d.items() if not a.startswith("_") and not a.startswith("bucket:")],
            ),
        )
        + panel("Comment history", table(["Date UTC", "User", "Comment"], [list(r) for r in rr]))
    )
    if (
        u["role"] in ("Administrator", "CFO", "Finance User", "BU Head", "Division Manager", "Sales Executive")
        and b["active"]
    ):
        body += panel(
            "Add follow-up comment",
            '<form method="post">'
            + csrf_html(u)
            + inp("batch", bid, "hidden")
            + inp("row", num, "hidden")
            + inp("kind", kind, "hidden")
            + inp("return_to", back, "hidden")
            + '<textarea name="body" required maxlength="2000" placeholder="Record follow-up, action or explanation"></textarea><p><button>Save comment</button></p></form>',
        )
    if ":" in k:
        body += msg(
            "Repeated transaction identity: comments attached to this upload line only to avoid an incorrect automatic match."
        )
    return page("Transaction / item follow-up", body, u, kind)


@app.post("/note")
async def note_save(req: Request):
    u = auth(req)
    f = await req.form()
    csrf(u, f)
    kind = str(f.get("kind", ""))
    bid = str(f.get("batch", ""))
    num = str(f.get("row", ""))
    body = str(f.get("body", "")).strip()
    if (
        kind not in ("ar", "ap", "inventory")
        or u["role"] not in ("Administrator", "CFO", "Finance User", "BU Head", "Division Manager", "Sales Executive")
        or not body
        or len(body) > 2000
    ):
        raise InputError("Comment not permitted")
    b, d, k = get_note_row(u, bid, num, kind)
    if not b["active"]:
        raise InputError("Historical upload is read-only")
    with conn() as c:
        c.execute(
            "INSERT INTO notes(kind,identity,company,created,user,body) VALUES(?,?,?,?,?,?)",
            (kind, k, d["company"], NOW(), u["username"], body),
        )
        audit(c, u["username"], "comment", kind + " " + k)
    return redirect(
        "/note?"
        + urllib.parse.urlencode(
            {"batch": bid, "row": num, "kind": kind, "return_to": safe_return(kind, f.get("return_to"))}
        )
    )


def build_report(section, u, q):
    if section in ("financial", "inventory", "working") and u["role"] == "Sales Executive":
        raise InputError("Access denied")
    m, cos, co, date = dashboard_context(u, q)
    if not co:
        return m, cos, co, date, msg("No accessible company master. Administrator must import the master workbook."), []
    original = dict(q)
    q, _, _, _ = scoped_filters(u, original, m, co, date, section)
    if any(original.get(k) and original.get(k) != q.get(k) for k in ("bu", "division", "employee")):
        raise InputError("Selected child filter is not permitted for the parent. Return to report and select again.")
    q["date"] = date
    q["company"] = co
    if section == "financial":
        body, sheets = financial_report(u, m, co, date, q)
    elif section in ("ar", "ap"):
        body, sheets = ageing_report(section, u, m, co, date, q)
    elif section == "inventory":
        body, sheets = inventory_report(u, m, co, date, q)
    else:
        body, sheets = overview_report(u, m, co, date, q, section == "working")
    cur = m["company"][co].get("currency", "")
    body = '<p class="pill">Amounts in ' + esc(cur) + " · selected cut-off " + esc(date_view(date)) + "</p>" + body
    return m, cos, co, date, body, sheets


def excel_value(x):
    if isinstance(x, Pct) and not x.pp:
        return float(x) / 100
    if isinstance(x, D):
        return float(x)
    if isinstance(x, str) and x.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + x
    return x


def excel_table(wb, name, h, data, u):
    """Add one formatted sheet; numbers stay numeric and text that looks like a formula is neutralised."""
    ws = wb.create_sheet(name[:31])
    ws.append([excel_value(x) for x in h])
    for row in data:
        ws.append([excel_value(x) for x in row])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    nums = numeric_columns(h, data, ())
    for i, cell in enumerate(ws[1]):
        cell.alignment = openpyxl.styles.Alignment(horizontal="right" if i in nums else "left")
    columns = list(ws.columns)
    for i, header in enumerate(h):
        for cell in columns[i][1:]:
            raw = cell.value
            if isinstance(raw, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
                try:
                    cell.value = dt.date.fromisoformat(raw)
                    cell.number_format = "dd/mm/yyyy" if u.get("date_format", "DMY") == "DMY" else "yyyy-mm-dd"
                except ValueError:
                    pass
            cell.alignment = openpyxl.styles.Alignment(horizontal="right" if i in nums else "left")
    for cell in ws[1]:
        cell.font = openpyxl.styles.Font(name="Calibri", bold=True, color="FFFFFF")
        cell.fill = openpyxl.styles.PatternFill("solid", fgColor="166E83")
    for col in columns:
        width = min(36, max(12, max(len(str(c.value or "")) for c in list(col)[:100]) + 2))
        ws.column_dimensions[col[0].column_letter].width = width
        for c in list(col)[1:]:
            if isinstance(c.value, (int, float)):
                c.number_format = "#,##0.00;(#,##0.00);0.00"
    for y, row in enumerate(data, 2):
        for i, x in enumerate(row):
            if isinstance(x, Pct):
                ws.cell(y, i + 1).number_format = '0.00" pp";(0.00" pp")' if x.pp else "0.00%;(0.00%)"
            elif x is None and i in nums:
                ws.cell(y, i + 1, "N/A").alignment = openpyxl.styles.Alignment(horizontal="right")
    return ws


@app.get("/export")
async def export(req: Request):
    u = auth(req)
    section = req.query_params.get("section", "dashboard")
    if section not in ("dashboard", "financial", "ar", "ap", "inventory", "working"):
        raise InputError("Unknown report")
    m, cos, co, date, body, sheets = build_report(section, u, req.query_params)
    if not sheets:
        raise InputError("No report available")
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    meta = wb.create_sheet("Report basis")
    for a in [
        ("FinSight AI", VERSION),
        ("Company", co),
        ("Selected date", date),
        ("Currency", m["company"][co].get("currency", "")),
        ("User", u["username"]),
        ("Filters", str(dict(req.query_params))),
        ("Generated UTC", NOW()),
    ]:
        meta.append(a)

    for name, h, data in sheets:
        excel_table(wb, name, h, data, u)
    buff = io.BytesIO()
    wb.save(buff)
    with conn() as c:
        audit(c, u["username"], "export", section + " " + co + " " + date)
    return Response(
        buff.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="FinSight_' + section + "_" + date + '.xlsx"'},
    )


def ai_allowed(u):
    return u["role"] == "Administrator" or bool(u.get("ai_access"))


COMMON = set(
    """about above action actual actuals advice aged ageing amount analysis annual balance bank best brief budget building business cash central china city client collection commercial companies company construction consulting contracting contractors corporate cost costs credit customer customers demo department development division doha double dubai east eastern electric electrical electronics employee energy engineering english enterprise equipment export facilities factory fictional finance financial first focus food general german global golden good great group growth gulf high holding home hotel house income indian industrial industries industry international inventory investment junior kuwait large long management manager manufacturing marine market marketing materials mechanical medical middle modern national north northern office officer oman overdue paper payable payables performance period petroleum piping plant plastic power private profit project projects properties public qatar quality real receivable receivables report risk risks safety sales saudi security senior services short should simple small solutions south southern special standard star state steel stock strong structure summary supplier suppliers supply support systems target technical technology their there these three total trade trading transport united value variance water west western where which working world would year yearly""".split()
)


def question_identifiers(q, m):
    """Names or codes of real parties found in the free-text question. A safeguard, not a guarantee."""
    text = " " + re.sub(r"[^a-z0-9]+", " ", q.lower()) + " "
    hits = set()
    for e in ("customer", "supplier", "employee", "company"):
        for code, d in m[e].items():
            cw = re.sub(r"[^a-z0-9]+", " ", str(code).lower()).strip()
            if len(cw) > 2 and " " + cw + " " in text and cw not in COMMON:
                hits.add(code)
            for n in (d.get("name"), d.get("short_name")):
                w = re.sub(r"[^a-z0-9]+", " ", str(n or "").lower()).split()
                if len(w) > 1 and " " + " ".join(w[:2]) + " " in text:
                    hits.add(" ".join(w[:2]))
                for x in (w if e == "employee" else w[:1]):
                    if len(x) >= (4 if e == "employee" else 5) and x not in COMMON and " " + x + " " in text:
                        hits.add(x)
    hits |= (
        set(re.findall(r"[\w.+-]+@[\w-]+\.\w+", q))
        | set(re.findall(r"\b[A-Z]{2,}[-/][\w/-]*\d[\w/-]*", q))
        | set(re.findall(r"\b\d{8,}\b", q))
    )
    return sorted(hits)


def untraceable_figures(answer, evidence):
    """Figures quoted by the model that match no evidence value or simple ratio, allowing for the rounding shown."""
    known = []

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, (int, str)) and re.fullmatch(r"-?\d+(\.\d+)?", str(x)):
            known.append(abs(D(str(x))))

    walk(evidence)
    ratios = []
    for e in evidence:
        base = e.get("gross_normal_balance") or e.get("sales") or e.get("value")
        try:
            base = abs(D(str(base)))
        except decimal.InvalidOperation:
            continue
        if base:
            vals = []
            for k, v in e.items():
                vals += list(v.values()) if isinstance(v, dict) else [v]
            for v in vals:
                if re.fullmatch(r"-?\d+(\.\d+)?", str(v)):
                    ratios.append(abs(D(str(v))) / base * 100)
        for g in e.get("main_groups", []):
            b = D(g["budget"])
            if b:
                ratios.append(abs(D(g["variance_budget_less_actual"]) / b * 100))
    text = re.sub(
        r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|\b\d{1,2}(?:st|nd|rd|th)?\s+[A-Z][a-z]{2,8}\s+\d{4}|[A-Z][a-z]{2,8}\s+\d{1,2},\s*\d{4}",
        " ",
        answer,
    )
    text = re.sub(r"(?:>|over |above )?\d+(?:\s*(?:–|-|to)\s*\d+)?[\s-]*(?:days?|months?)", " ", text)
    text = re.sub(r"(?m)^\s*\d+[.)]\s", " ", text)
    bad = []
    for t in re.finditer(
        r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(%|percent|per cent|million|mn|m\b|thousand|k\b)?", text, re.I
    ):
        raw = t[1].rstrip(",").replace(",", "")
        x = D(raw)
        u = (t[2] or "").lower()
        pc = u in ("%", "percent", "per cent")
        if not pc and not u and x == x.to_integral_value() and (x <= 12 or 2000 <= x <= 2100):
            continue
        mult = D(1000000) if u in ("million", "mn", "m") else D(1000) if u in ("thousand", "k") else D(1)
        step = D(1).scaleb(-(len(raw.split(".")[1]) if "." in raw else 0)) * mult
        if not u and x >= 10000 and x % 1000 == 0:
            step = D(1000)  # rounded to thousands in the text
        if not any(abs(v - x * mult) <= step / 2 + D(".005") for v in (known + ratios if pc else known)):
            bad.append(re.sub(r",(?=\D*$)", "", t[0]).strip())
    return list(dict.fromkeys(bad))


MODULE_NAMES = {
    "financial_ytd": "Financial (year to date)",
    "ar": "Receivables",
    "ap": "Payables",
    "inventory": "Inventory",
    "available_operating_working_capital": "Operating working capital",
    "working_capital": "Operating working capital",
}


def evidence_rows(evidence):
    """Lists every value in the evidence, with text values shown beside the measure so that amounts stay right aligned."""
    rows = []
    for e in evidence:
        name = MODULE_NAMES.get(e["module"], e["module"])
        for k, v in e.items():
            label = k.replace("_", " ").capitalize()
            if k in ("module", "as_on", "currency"):
                continue
            if isinstance(v, list):
                items = [
                    (x["label"] + " · " + n.replace("_", " "), x[n])
                    for x in v
                    for n in ("budget", "actual", "variance_budget_less_actual")
                ]
            elif isinstance(v, dict):
                items = [(label + " · " + a, b) for a, b in v.items()]
            else:
                items = [(label, v)]
            for a, b in items:
                numeric = re.fullmatch(r"-?\d+(\.\d+)?", str(b))
                rows.append([name, e.get("as_on", ""), a if numeric else f"{a}: {b}", D(str(b)) if numeric else None])
    return rows


EVIDENCE_HEADINGS = ["Module", "As on", "Measure", "Value"]


def evidence_table(evidence):
    return table(EVIDENCE_HEADINGS, evidence_rows(evidence))


# Added to the question so that Claude's answer arrives in sections. The n8n workflow needs no change.
LAYOUT_REQUEST = (
    "Layout: use the headings Summary, Observations, Next actions and Limitations. "
    "Start each point with a short bold title. Write plainly for a board member."
)
# Added only when the reporting date is not a month-end. The budget itself is not prorated.
BUDGET_BASIS = "Budget basis: it includes the whole of the as-on month, while actuals stop at the as-on date. Say so."
QUESTION_LIMIT = 500  # with the two texts above, stays within the 800 characters the workflow accepts


def part_month(evidence):
    """The reporting date, if a full month's budget is being compared with part of a month's actuals."""
    for e in evidence:
        if e["module"] == "financial_ytd" and "ytd_budget_profit" in e:
            day = dt.date.fromisoformat(e["as_on"])
            return day if (day + dt.timedelta(days=1)).day != 1 else None
    return None


def budget_note(evidence):
    day = part_month(evidence)
    if not day:
        return ""
    return (
        "The budget includes the whole of "
        + day.strftime("%B %Y")
        + ", but actuals stop at "
        + date_view(day.isoformat())
        + ". Part of the variance may therefore be timing. The variance by days counts "
        + share_text(day.isoformat())
        + "; it is an estimate that assumes income and costs arise evenly."
    )


def fixed_instruction(evidence):
    return LAYOUT_REQUEST + (" " + BUDGET_BASIS if part_month(evidence) else "")


SECTION_NAMES = r"(?:key |main |recommended |practical )?(?:executive summary|summary|observations?|findings?|next actions?|next steps|actions?|recommendations?|limitations?|caveats?|notes?|basis)"


def parse_brief(text):
    """Turn the model's Markdown into sections of paragraphs, points and tables. Unknown text is kept as a paragraph."""
    sections = [{"title": "", "blocks": []}]
    gap = True

    def titled(raw, level):
        m = re.match(r"\*\*(.{2,120}?)\*\*[\s:.–-]*(.*)$", raw, re.S)
        lead, rest = (m[1].strip(" .:"), m[2]) if m else ("", raw)
        return {"type": "point", "lead": lead, "text": rest.strip(), "level": level}

    for line in str(text).replace("\r", "").split("\n"):
        bare = line.strip()
        blocks = sections[-1]["blocks"]
        if not bare or re.fullmatch(r"[-*_]{3,}", bare):
            gap = True
            continue
        head = re.match(r"#{1,6}\s+(.+)", bare) or re.fullmatch(r"\*\*([^*]{2,80})\*\*:?", bare)
        if not head:
            head = re.fullmatch("(?i)(" + SECTION_NAMES + "):?", bare)
        item = re.match(r"(\s*)(?:[-*•]|\d+[.)])\s+(.+)", line)
        if head:
            title = re.sub(r"^\d+[.)]\s*", "", head[1].replace("**", "")).strip(" :#")
            sections.append({"title": title, "blocks": []})
        elif bare.startswith("|") and bare.endswith("|"):
            cells = [c.strip() for c in bare.strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells):
                pass
            elif blocks and blocks[-1]["type"] == "table" and not gap:
                blocks[-1]["rows"].append(cells)
            else:
                blocks.append({"type": "table", "rows": [cells]})
        elif item:
            blocks.append(titled(item[2], 1 if len(item[1].expandtabs(4)) >= 2 else 0))
        elif blocks and blocks[-1]["type"] != "table" and (not gap or line.startswith("  ")):
            blocks[-1]["text"] = (blocks[-1]["text"] + " " + bare).strip()
        else:
            point = titled(bare, 0)
            blocks.append(point if point["lead"] and point["text"] else {"type": "text", "text": bare})
        gap = False
    return [x for x in sections if x["blocks"]]


def plain_text(text):
    return re.sub(r"\*\*(.+?)\*\*|(?<!\*)\*([^*\s][^*]*)\*|`([^`]+)`", lambda m: m[1] or m[2] or m[3], str(text))


def rich_text(text, flagged=()):
    """Escape first, then allow bold and italic, and highlight figures that failed the figure check."""
    out = esc(text)
    if flagged:
        names = "|".join(re.escape(esc(x)) for x in sorted(flagged, key=len, reverse=True))
        out = re.sub(
            r"(?<![\w.,#])(" + names + r")(?![\d])", r'<mark title="Not traced to the evidence">\1</mark>', out
        )
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<!\*)\*([^*\s][^*]*)\*", r"<em>\1</em>", out)
    return re.sub(r"`([^`]+)`", r"\1", out)


def section_kind(title):
    if re.search(r"(?i)action|next step|recommend", title):
        return "act"
    return "note" if re.search(r"(?i)limit|caveat|note|basis", title) else ""


def sections_html(sections, flagged=()):
    out = ""
    for x in sections:
        body = ""
        for b in x["blocks"]:
            if b["type"] == "table":
                rows = b["rows"]
                body += (
                    '<div class="tablebox"><table><thead><tr>'
                    + "".join("<th>" + rich_text(c, flagged) + "</th>" for c in rows[0])
                    + "</tr></thead><tbody>"
                    + "".join(
                        "<tr>" + "".join("<td>" + rich_text(c, flagged) + "</td>" for c in y) + "</tr>"
                        for y in rows[1:]
                    )
                    + "</tbody></table></div>"
                )
            elif b["type"] == "text":
                body += "<p>" + rich_text(b["text"], flagged) + "</p>"
            else:
                body += (
                    '<div class="point'
                    + (" sub" if b["level"] else "")
                    + '">'
                    + ("<b>" + rich_text(b["lead"], flagged) + "</b>" if b["lead"] else "")
                    + ("<p>" + rich_text(b["text"], flagged) + "</p>" if b["text"] else "")
                    + "</div>"
                )
        out += '<section class="brief-part ' + section_kind(x["title"]) + '">'
        out += ("<h3>" + rich_text(x["title"], flagged) + "</h3>" if x["title"] else "") + body + "</section>"
    return out


def key_figures(evidence, by_days=None):
    """Headline figures calculated by Python: (label, amount, explanation). The by-days figures are not sent to Claude."""
    out = []
    for e in evidence:
        on = "as on " + date_view(e["as_on"]) if e.get("as_on") else ""
        kind = e["module"]
        if kind == "financial_ytd":
            if "ytd_budget_profit" in e:
                out.append(
                    ("Profit to date", D(e["net_profit"]), "Budget " + fmt(D(e["ytd_budget_profit"]), 0) + ", " + on)
                )
                v = D(e["profit_variance_budget_less_actual"])
                share = e.get("profit_variance_pct")
                out.append(
                    (
                        "Variance, full-month budget" if by_days else "Variance from budget",
                        abs(v),
                        impact(v) + (", " + fmt(abs(D(share))) + "% of budget" if share else ""),
                    )
                )
                if by_days:
                    out.append(
                        (
                            "Variance, budget by days",
                            abs(by_days["variance"]),
                            impact(by_days["variance"])
                            + ", estimate against "
                            + fmt(by_days["budget"], 0)
                            + ", "
                            + share_text(e["as_on"]),
                        )
                    )
            else:
                out.append(("Profit to date", D(e["net_profit"]), "No budget loaded, " + on))
        elif kind in ("ar", "ap"):
            gross, over = D(e["gross_normal_balance"]), D(e["gross_overdue"])
            out.append(
                (
                    "Overdue receivables" if kind == "ar" else "Overdue payables",
                    over,
                    (fmt(over / gross * 100, 1) + "% of " + fmt(gross, 0) + " gross, " if gross else "") + on,
                )
            )
        elif kind == "inventory":
            out.append(("Inventory", D(e["value"]), on))
        elif kind == "available_operating_working_capital":
            out.append(("Operating working capital", D(e["value"]), "Receivables less payables plus inventory, " + on))
    return out


# Generated briefs stay in memory only, for the same signed-in session, so that Excel export needs no second Claude call.
BRIEFS = collections.OrderedDict()
BRIEF_LIFE = 3600


def keep_brief(u, brief):
    now = time.time()
    for k in [k for k, v in BRIEFS.items() if now - v["created"] > BRIEF_LIFE]:
        BRIEFS.pop(k, None)
    while len(BRIEFS) >= 50:
        BRIEFS.popitem(last=False)
    key = secrets.token_urlsafe(18)
    BRIEFS[key] = dict(brief, owner=(u["id"], u["csrf"]), created=now)
    return key


def brief_status(b):
    """One sentence on how far the text was checked, and the message style for it."""
    if not b["model"]:
        return b["notice"] or "Prepared by FinSight's own rules. No AI was used.", "warn" if b["notice"] else "ok"
    if b["flagged"]:
        return (
            "Figure check: "
            + ", ".join(b["flagged"][:20])
            + " could not be traced to the evidence. The model may have calculated or invented them. Do not rely on them until recomputed.",
            "error",
        )
    return (
        "Figure check: every amount and percentage quoted was matched to the evidence. This does not confirm the reasoning; review it before use.",
        "ok",
    )


def brief_popup(key, b):
    text, style = brief_status(b)
    return (
        '<dialog id="brief" class="brief" open data-popup aria-labelledby="brief-title"><header><div><div class="eyebrow">Management brief</div><h2 id="brief-title">'
        + esc(b["company"])
        + " · "
        + esc(date_view(b["date"]))
        + '</h2><p class="small">'
        + esc(b["scope"] + " · amounts in " + b["currency"] + " · " + b["source"])
        + '</p></div><div class="stack"><a class="btn" href="/ai/export?id='
        + esc(key)
        + '">Export to Excel</a><button type="button" class="secondary" data-close>Close</button></div></header><div class="brief-body">'
        + msg(text, style)
        + cards(key_figures(b["evidence"], b["by_days"]))
        + (msg(budget_note(b["evidence"])) if budget_note(b["evidence"]) else "")
        + sections_html(b["sections"], b["flagged"])
        + '<p class="small">Advisory only. Management reporting figures, not audited. A person must verify the brief before any decision.</p></div></dialog>'
    )


def brief_workbook(b, u):
    st = openpyxl.styles
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Management brief"
    ws.sheet_view.showGridLines = False
    for col, width in zip("ABCD", (26, 34, 78, 26)):
        ws.column_dimensions[col].width = width
    teal, wrap = st.PatternFill("solid", fgColor="166E83"), st.Alignment(wrap_text=True, vertical="top")

    def put(row, col, value, **style):
        cell = ws.cell(row, col)
        if isinstance(value, D):
            cell.value, cell.number_format = float(value), "#,##0.00;(#,##0.00);0.00"
        else:
            # Always text: the model's words must never become a formula.
            cell.value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", plain_text(value))[:32000]
            cell.data_type = "s"
        cell.alignment = style.get("alignment", wrap)
        if "font" in style:
            cell.font = style["font"]
        if "fill" in style:
            cell.fill = style["fill"]
        return cell

    def heading(row, names):
        for i, x in enumerate(names, 1):
            side = st.Alignment(horizontal="right" if x == "Amount" else "left")
            put(row, i, x, font=st.Font(name="Calibri", bold=True, color="FFFFFF"), fill=teal, alignment=side)

    def height(row, text, width):
        ws.row_dimensions[row].height = max(16, 15 * sum(len(x) // width + 1 for x in str(text).split("\n")))

    put(
        1,
        1,
        "Management brief",
        font=st.Font(name="Calibri", bold=True, size=16, color="17324D"),
        alignment=st.Alignment(),
    )
    n = 2
    status = brief_status(b)[0]
    for label, value in (
        ("Company", b["company"]),
        ("As on", date_view(b["date"])),
        ("Scope", b["scope"]),
        ("Currency", b["currency"]),
        ("Prepared by", b["source"]),
        ("Question", b["question"] or "None"),
        ("Check", status),
        ("Budget basis", budget_note(b["evidence"]) or "Full months to the reporting date"),
        ("Generated UTC", b["generated"]),
        ("Exported by", u["username"]),
    ):
        put(n, 1, label, font=st.Font(name="Calibri", bold=True))
        put(n, 2, value)
        ws.merge_cells(start_row=n, start_column=2, end_row=n, end_column=4)
        height(n, value, 125)
        n += 1
    n += 1
    heading(n, ("Key figure", "Amount", "Explanation", ""))
    for label, amount, note in key_figures(b["evidence"], b["by_days"]):
        n += 1
        put(n, 1, label)
        put(n, 2, amount)
        put(n, 3, note, alignment=st.Alignment(horizontal="left", wrap_text=True, vertical="top", indent=1))
    n += 2
    heading(n, ("Section", "Point", "Detail", "Figures not traced"))
    for x in b["sections"]:
        for block in x["blocks"]:
            for lead, text in (
                [(row[0], " | ".join(row[1:])) for row in block["rows"]]
                if block["type"] == "table"
                else [(block.get("lead", ""), block["text"])]
            ):
                n += 1
                put(n, 1, x["title"] or "Brief")
                put(n, 2, lead, font=st.Font(name="Calibri", bold=True))
                put(n, 3, text)
                bad = [
                    f for f in b["flagged"] if re.search(r"(?<![\w.,])" + re.escape(f) + r"(?!\d)", lead + " " + text)
                ]
                put(n, 4, ", ".join(bad), font=st.Font(name="Calibri", color="B63C35", bold=True))
                ws.row_dimensions[n].height = 15 * max(1, len(text) // 80 + 1, len(lead) // 34 + 1)
    n += 2
    put(
        n,
        1,
        "Advisory only. Management reporting figures, not audited. A person must verify the brief before any decision.",
    )
    ws.merge_cells(start_row=n, start_column=1, end_row=n, end_column=4)
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    excel_table(wb, "Evidence", EVIDENCE_HEADINGS, evidence_rows(b["evidence"]), u).column_dimensions["C"].width = 60
    rules = excel_table(
        wb, "Rule-based insights", ["No.", "Insight"], [[str(i), x] for i, x in enumerate(b["rules"], 1)], u
    )
    rules.column_dimensions["B"].width = 120
    for row in rules.iter_rows(min_row=2, min_col=2, max_col=2):
        row[0].alignment = wrap
    return wb


N8N_CLOUD_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.app\.n8n\.cloud")


def n8n_is_cloud(url):
    return str(url).startswith("https://")


def n8n_endpoint(url):
    """Accept n8n on this computer over http, or an n8n Cloud account over https. Nothing else."""
    try:
        p = urllib.parse.urlsplit(url)
        if p.username or p.password or p.query or p.fragment:
            raise ValueError()
        if not re.fullmatch(r"/webhook(?:-test)?/finsight-brief", p.path):
            raise ValueError()
        if p.scheme == "https" and N8N_CLOUD_HOST.fullmatch(p.hostname or "") and p.port in (None, 443):
            return "https://" + p.hostname + p.path
        if p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost") and 1 <= (p.port or 0) <= 65535:
            # Use numeric loopback even for localhost to avoid unusual DNS resolution.
            return "http://127.0.0.1:" + str(p.port) + p.path
        raise ValueError()
    except ValueError:
        raise InputError(
            "Enter http://127.0.0.1:5678/webhook/finsight-brief for n8n on this computer, "
            "or https://YOUR-ACCOUNT.app.n8n.cloud/webhook/finsight-brief for n8n Cloud."
        )


def n8n_failure_hint(error):
    """Plain-language cause for the user. Never includes the token, URL or response body."""
    if isinstance(error, urllib.error.HTTPError):
        return {
            403: "n8n refused the webhook token. Enter the same token in FinSight and in the Header Auth credential.",
            404: "n8n did not find the webhook. Publish the workflow and check the address in Administration.",
            500: "The workflow stopped. Open the Claude API node in n8n and check the API key, credit and model.",
            524: "Claude took too long to answer and n8n Cloud ended the request. Try again or lower the effort setting.",
        }.get(error.code, "n8n returned status " + str(error.code) + ".")
    if isinstance(error, InputError):
        return str(error)
    return "n8n could not be reached or gave no usable answer. Check the address, the connection and the workflow."


def n8n_call(evidence, question):
    url = n8n_endpoint(setting("n8n_url"))
    secret = os.environ.get("FINSIGHT_N8N_TOKEN", "").strip()
    if len(secret) < 24 or any(x in secret for x in ("\r", "\n")):
        raise InputError("Configure FINSIGHT_N8N_TOKEN (24+ characters) before starting FinSight.")

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    payload = js({"schema_version": "1", "question": question, "evidence": evidence}).encode("utf-8")
    if len(payload) > 60000:
        raise InputError("Evidence too large for this prototype")
    # Local n8n is called directly. n8n Cloud uses the computer's own proxy settings, if any.
    proxies = urllib.request.ProxyHandler() if n8n_is_cloud(url) else urllib.request.ProxyHandler({})
    opener = urllib.request.build_opener(proxies, NoRedirect())
    with opener.open(
        urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "X-FinSight-Token": secret, "User-Agent": "FinSight-AI"},
            method="POST",
        ),
        timeout=150,
    ) as response:
        raw = response.read(1000001)
    if len(raw) > 1000000:
        raise InputError("n8n response exceeded limit")
    obj = json.loads(raw)
    if not isinstance(obj, dict) or not isinstance(obj.get("answer"), str) or not obj["answer"].strip():
        raise InputError("Invalid n8n response; expected JSON answer")
    return obj["answer"][:12000], str(obj.get("model") or "model not reported")[:60]


def get_ai_evidence(u, m, co, date, q):
    ev = []
    rules = []
    by_days = None
    info = {}
    signed = {}
    currency = m["company"][co].get("currency", "")
    # Only a simple ISO-style currency code may leave the host.
    currency = currency if re.fullmatch(r"[A-Z]{3}", currency) else "BASE"
    if u["role"] != "Sales Executive":
        b, a, br, ar, bg, ag, av, prior = financial(co, date, u, m, dict(q, period="ytd"))
        if av:
            sg = standard(ag, m)
            sb = standard(bg, m)
            gp = metrics(sg)[0]
            np = sum(ag.values(), ZERO)
            e = {
                "module": "financial_ytd",
                "as_on": a["period"],
                "currency": currency,
                "sales": str(sg["MGP001"]),
                "gross_profit": str(gp),
                "net_profit": str(np),
            }
            if b:
                bp = sum(bg.values(), ZERO)
                v = bp - np
                e.update(
                    {
                        "ytd_budget_profit": str(bp),
                        "profit_variance_budget_less_actual": str(v),
                        "annual_budget_profit": str(sum((dec(r["annual"]) for r in br), ZERO)),
                        "missing_actual_division_count": len({r["division"] for r in br} - {r["division"] for r in ar}),
                    }
                )
                e["profit_variance_pct"] = str((v / abs(bp) * 100).quantize(D(".01"))) if bp else None
                # Fixed labels only, not master names/codes or customer-level rows.
                labels = [
                    "Sales",
                    "Direct costs",
                    "Other income",
                    "Impairments",
                    "Employee costs",
                    "Operating expenses",
                    "Depreciation",
                    "Finance cost",
                    "Income tax",
                    "Departmental allocations",
                    "Corporate allocations",
                ]
                e["main_groups"] = [
                    {
                        "label": label,
                        "budget": str(sb[canon(i)]),
                        "actual": str(sg[canon(i)]),
                        "variance_budget_less_actual": str(sb[canon(i)] - sg[canon(i)]),
                    }
                    for i, label in enumerate(labels, 1)
                ]
                rules.append(
                    "Profit to date is "
                    + fmt(np)
                    + " against a year-to-date budget of "
                    + fmt(bp)
                    + ": variance "
                    + fmt(v)
                    + " ("
                    + impact(v).lower()
                    + ")."
                )
                estimate = budget_by_days(br, a["period"], m)
                if estimate is not None:
                    est = sum(estimate.values(), ZERO)
                    by_days = {"budget": est, "variance": est - np}
                    rules.append(
                        "That budget includes the whole month. Counting only "
                        + share_text(a["period"])
                        + ", the budget is "
                        + fmt(est)
                        + " and the variance "
                        + fmt(est - np)
                        + " ("
                        + impact(est - np).lower()
                        + "). This is an estimate."
                    )
                worst = max(e["main_groups"], key=lambda x: D(x["variance_budget_less_actual"]))
                if D(worst["variance_budget_less_actual"]) > 0:
                    rules.append(
                        "Largest adverse line: "
                        + worst["label"]
                        + ", "
                        + fmt(D(worst["variance_budget_less_actual"]))
                        + " short of budget in profit terms. Ask the responsible head for the reason and a recovery plan."
                    )
            if sg["MGP001"] > 0:
                rules.append(
                    "Gross margin is "
                    + fmt(pct(gp / sg["MGP001"] * 100))
                    + " of sales"
                    + (
                        ", against " + fmt(pct(metrics(sb)[0] / sb["MGP001"] * 100)) + " budgeted."
                        if b and sb["MGP001"] > 0
                        else "."
                    )
                )
            ev.append(e)
    for k in ("ar", "ap", "inventory"):
        if k == "inventory" and u["role"] == "Sales Executive":
            continue
        b, rr = load_rows(k, co, date, None, u, m)
        if not b:
            continue
        rr = filtered(rr, m, q, k)
        info[k] = b["period"]
        if k == "inventory":
            val = sum((dec(r["value"]) for r in rr), ZERO)
            zero = sum(dec(r["quantity"]) > 0 and dec(r["value"]) == 0 for r in rr)
            signed[k] = val
            bands = collections.defaultdict(lambda: ZERO)
            for r in rr:
                for key, v in r.items():
                    if key.startswith("bucket:") and key.endswith(":val"):
                        bands[key.split(":")[1]] += dec(v)
            ev.append(
                {
                    "module": k,
                    "as_on": b["period"],
                    "currency": currency,
                    "value": str(val),
                    "zero_value_item_count": zero,
                    "ageing_values": {key: str(val) for key, val in sorted(bands.items())},
                }
            )
            rules.append(
                "Inventory is "
                + fmt(val)
                + ". "
                + str(zero)
                + " line(s) hold quantity at zero value: confirm whether they were written down or are saleable, and keep non-Goods cost items separate."
            )
            if bands and val > 0:
                old = max(bands, key=lambda x: int(re.search(r"\d+", x)[0]) + (10**6 if x.startswith(">") else 0))
                rules.append(
                    fmt(pct(bands[old] / val * 100))
                    + " of inventory value ("
                    + fmt(bands[old])
                    + ") is in the oldest band, "
                    + old
                    + " days. Review for disposal or provision."
                )
        else:
            sgn = 1 if k == "ar" else -1
            net = sum((dec(r["outstanding"]) for r in rr), ZERO)
            signed[k] = net
            gross = sum((abs(dec(r["outstanding"])) for r in rr if dec(r["outstanding"]) * sgn > 0), ZERO)
            over = sum(
                (
                    abs(dec(r["outstanding"]))
                    for r in rr
                    if dec(r["outstanding"]) * sgn > 0 and r.get("due") and r["due"] < r["report_date"]
                ),
                ZERO,
            )
            unknown = sum(
                (abs(dec(r["outstanding"])) for r in rr if dec(r["outstanding"]) * sgn > 0 and not r.get("due")), ZERO
            )
            bands = collections.defaultdict(lambda: ZERO)
            for r in rr:
                if dec(r["outstanding"]) * sgn > 0:
                    bands[age_bucket(r, k, "overdue", ageing_ranges())] += abs(dec(r["outstanding"]))
            ev.append(
                {
                    "module": k,
                    "as_on": b["period"],
                    "currency": currency,
                    "signed_net": str(net),
                    "gross_normal_balance": str(gross),
                    "gross_overdue": str(over),
                    "gross_unknown_due_date": str(unknown),
                    "ageing_gross": {key: str(val) for key, val in bands.items()},
                }
            )
            rules.append(
                ("Receivables: " if k == "ar" else "Payables: ")
                + fmt(over)
                + " is past its due date"
                + (", " + fmt(pct(over / gross * 100)) + " of the gross balance. " if gross else ". ")
                + (
                    "Prioritise collection by oldest due date."
                    if k == "ar"
                    else "Finance decides payment; employees only follow up with suppliers."
                )
            )
            if unknown:
                rules.append(
                    ("Receivables" if k == "ar" else "Payables")
                    + " of "
                    + fmt(unknown)
                    + " have no due date and are not counted as overdue. Obtain the dates."
                )
    if set(info) == {"ar", "ap", "inventory"} and len(set(info.values())) == 1:
        ev.append(
            {
                "module": "available_operating_working_capital",
                "as_on": info["ar"],
                "currency": currency,
                "value": str(sum(signed.values(), ZERO)),
                "basis": "signed net AR + signed net AP + inventory; excludes other balances",
            }
        )
    else:
        ev.append(
            {"module": "working_capital", "status": "Unavailable: missing or mismatched dates or restricted scope."}
        )
    return ev, rules, by_days


def ai_form(u, m, cos, co, date, q):
    q, bus, divs, _ = scoped_filters(u, q, m, co, date, "ai")
    mode = setting("ai_mode", "off")
    body = (
        '<form class="cascade" method="get">'
        + field("Company", select("company", cos, co))
        + field("As-on date", date_field(date))
    )
    if bus:
        body += field("Business unit", select("bu", bus, q.get("bu", ""), "All Permitted"))
    if divs:
        body += field("Division", select("division", divs, q.get("division", ""), "All Permitted"))
    body += "<button>Apply scope</button></form>"
    body += (
        '<form method="post" action="/ai">'
        + csrf_html(u)
        + "".join(
            inp(k, v, "hidden")
            for k, v in [("company", co), ("date", date), ("bu", q.get("bu", "")), ("division", q.get("division", ""))]
        )
        + field(
            "Question / context (optional; do not enter names, document numbers or confidential free text)",
            '<textarea name="question" maxlength="500" placeholder="Summarise performance, overdue receivables and working capital risks"></textarea>',
        )
    )
    if ai_allowed(u) and mode == "n8n":
        body += msg(
            "Cloud AI: only scoped aggregate figures, dates, generic group labels, currency and your question are sent to n8n/Claude. Figures can still be confidential. Do not enter names or identifiers. Claude API charges and data retention apply."
            + (
                " This setup uses n8n Cloud, so the figures also pass through n8n’s servers. Use fictional data unless the company has approved both services."
                if n8n_is_cloud(setting("n8n_url"))
                else ""
            )
        )
        body += '<label><input type="checkbox" name="cloud_consent" value="yes"> I approve sending these scoped aggregates and my question to Claude for this request.</label>'
    body += "<button>Generate management brief</button></form>"
    evidence, _, _ = get_ai_evidence(u, m, co, date, q)
    preview = (
        "<details><summary>Show the exact figures that would be sent ("
        + str(len(evidence))
        + " summaries, no names or codes)</summary>"
        + evidence_table(evidence)
        + '<p class="small">Also sent: your question, and this fixed instruction. '
        + esc(fixed_instruction(evidence))
        + "</p>"
        + "</details>"
        if ai_allowed(u) and mode == "n8n"
        else ""
    )
    return panel("Authorised analysis", body + preview) + msg(
        "AI mode: "
        + (mode if ai_allowed(u) else "rule-based only (AI permission not granted)")
        + ". Without consent, configured credentials and authorisation, no cloud call is made."
    )


@app.get("/ai")
async def ai_page(req: Request):
    u = auth(req)
    m, cos, co, date = dashboard_context(u, req.query_params)
    return page(
        "AI insights",
        ai_form(u, m, cos, co, date, req.query_params) if co else msg("Import master and data first"),
        u,
        "ai",
    )


@app.post("/ai")
async def ai_generate(req: Request):
    u = auth(req)
    f = await req.form()
    csrf(u, f)
    m, cos, co, date = dashboard_context(u, f)
    if not co:
        raise InputError("Import master and data first")
    q, _, _, _ = scoped_filters(u, f, m, co, date, "ai")
    if any(f.get(k) and f.get(k) != q.get(k) for k in ("bu", "division")):
        raise InputError("Invalid reporting scope.")
    question = str(f.get("question", "")).strip()[:QUESTION_LIMIT]
    evidence, rules, by_days = get_ai_evidence(u, m, co, date, q)
    mode = setting("ai_mode", "off")
    outcome = "rules_only"
    wanted = mode == "n8n" and ai_allowed(u) and f.get("cloud_consent") == "yes"
    named = question_identifiers(question, m) if wanted else []
    answer, model, notice, flagged = "", "", "", []
    if named:
        outcome = "blocked_identifier"
        notice = (
            "Not sent to Claude: the question appears to contain a name or identifier ("
            + ", ".join(named)
            + "). Reword it without names, codes or document numbers. FinSight's own rules are shown instead."
        )
    elif wanted and any(x.get("as_on") for x in evidence):
        # Local quota controls to protect the user's API budget. Audit metadata only.
        cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).isoformat(timespec="seconds")
        with conn() as c:
            count = c.execute(
                "SELECT count(*) FROM ai_usage WHERE user_id=? AND ts>=? AND outcome!='rules_only'", (u["id"], cutoff)
            ).fetchone()[0]
            if count >= 10:
                raise InputError("AI limit: 10 attempted requests per user per hour; use rule-based mode.")
            cur = c.execute(
                "INSERT INTO ai_usage(ts,user_id,company,bu,division,outcome) VALUES(?,?,?,?,?,?)",
                (NOW(), u["id"], co, q.get("bu", ""), q.get("division", ""), "attempted"),
            )
            run_id = cur.lastrowid
        try:
            import asyncio

            answer, model = await asyncio.to_thread(
                n8n_call, evidence, (question + "\n\n" + fixed_instruction(evidence)).strip()
            )
            outcome = "n8n_success"
            flagged = untraceable_figures(answer, evidence)
        except Exception as error:
            outcome = "n8n_failed"
            notice = (
                "n8n/Claude response unavailable. "
                + n8n_failure_hint(error)
                + " The verified local calculations and rules remain available. No automatic retry."
            )
        with conn() as c:
            c.execute("UPDATE ai_usage SET outcome=? WHERE id=?", (outcome, run_id))
    with conn() as c:
        audit(c, u["username"], "ai_brief", co + " " + date + " " + outcome)
    sections = parse_brief(answer) if answer else []
    if not sections:
        model = ""
        sections = [
            (
                {"title": "Observations", "blocks": [{"type": "text", "text": x} for x in rules]}
                if rules
                else {"title": "", "blocks": [{"type": "text", "text": "No authorised financial evidence available."}]}
            )
        ]
    names = [
        m[k].get(q.get(f_), {}).get("name", q[f_]) for k, f_ in (("bu", "bu"), ("division", "division")) if q.get(f_)
    ]
    brief = {
        "company": m["company"][co].get("name", co),
        "date": date,
        "scope": " / ".join(names) or "All permitted divisions",
        "currency": m["company"][co].get("currency", "") or "company currency",
        "source": "Claude interpretation through n8n, answered by " + model if model else "FinSight rules, no AI",
        "model": model,
        "question": question,
        "sections": sections,
        "evidence": evidence,
        "by_days": by_days,
        "rules": rules,
        "flagged": flagged,
        "notice": notice,
        "generated": NOW(),
    }
    key = keep_brief(u, brief)
    body = (
        '<p class="stack"><button type="button" data-open="brief">Open the brief</button><a class="btn secondary" href="/ai/export?id='
        + esc(key)
        + '">Export to Excel</a><a class="btn secondary" href="'
        + esc(query_link("ai", {k: q.get(k, "") for k in ("bu", "division")}, company=co, date=date))
        + '">Back to AI scope</a></p>'
        + (msg(notice) if notice else "" if model else msg("Rule-based mode. No cloud AI request was made."))
        + '<p class="small">The brief is kept for one hour or until you sign out or close FinSight. Export it to keep a copy.</p>'
        + brief_popup(key, brief)
        + panel("Rule-based insights", "".join("<p>" + esc(x) + "</p>" for x in rules) or "<p>None.</p>")
        # With a Claude answer the figures are left to the Excel export; without one they support the local rules.
        + ("" if model else panel("Verified evidence (local)", evidence_table(evidence)))
    )
    return page("Management brief", body, u, "ai")


@app.get("/ai/export")
async def ai_export(req: Request):
    u = auth(req)
    b = BRIEFS.get(req.query_params.get("id", ""))
    if not b or b["owner"] != (u["id"], u["csrf"]) or time.time() - b["created"] > BRIEF_LIFE:
        raise InputError("This brief is no longer available. Generate it again, then export.")
    buff = io.BytesIO()
    brief_workbook(b, u).save(buff)
    with conn() as c:
        audit(c, u["username"], "ai_brief_export", b["company"] + " " + b["date"] + " " + (b["model"] or "rules only"))
    return Response(
        buff.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="FinSight_Management_Brief_' + b["date"] + '.xlsx"'},
    )


@app.get("/{section}")
async def reports(section: str, req: Request):
    if section not in ("dashboard", "financial", "ar", "ap", "inventory", "working"):
        return Response("Not found", 404)
    if not setup_exists():
        return redirect("/setup")
    if not user(req):
        return redirect("/login")
    u = auth(req)
    q = req.query_params
    m, cos, co, date, body, sheets = build_report(section, u, q)
    title = {
        "dashboard": "Executive overview",
        "financial": "Financial performance",
        "ar": "Accounts receivable",
        "ap": "Accounts payable",
        "inventory": "Inventory intelligence",
        "working": "Operating working capital",
    }[section]
    if co:
        body = (
            filters(u, q, m, cos, co, date, section)
            + (
                '<div class="stack"><a class="btn secondary" href="'
                + esc(query_link("ai", {k: q.get(k, "") for k in ("bu", "division")}, company=co, date=date))
                + '">Ask FinSight AI</a>'
            )
            + (
                '<a class="btn secondary" href="'
                + esc(query_link("export", q, section=section, company=co, date=date))
                + '">Export Excel</a>'
                if sheets
                else ""
            )
            + "</div>"
            + body
        )
    return page(title, body, u, section, "Verified local data · authorised scope · cloud AI only by explicit request.")


def init():
    if CONFIG.exists():
        try:
            root = json.loads(CONFIG.read_text(encoding="utf-8"))["root"]
            set_root(root)
        except Exception as e:
            print("Configuration cannot be loaded:", type(e).__name__, file=sys.stderr)
            raise


def main():
    parser = argparse.ArgumentParser(description="FinSight AI local prototype")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--work-dir", help="Open an existing or new dedicated workspace; initial setup still required for new workspace"
    )
    args = parser.parse_args()
    if args.work_dir:
        set_root(args.work_dir)
    else:
        init()
    url = f"http://127.0.0.1:{args.port}"
    print(
        f'FinSight AI {VERSION} | {url}\nLocal work folder: {ROOT or "select during first run"}\nPress Ctrl+C to stop.'
    )
    if not args.no_browser:
        import threading

        threading.Timer(1.3, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
