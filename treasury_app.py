# -*- coding: utf-8 -*-
"""
=====================================================================================
 TREASURY INVESTMENT MONITOR  -  AICA Level 2 Capstone Project
=====================================================================================
 Purpose : Monitor treasury investments in Mutual Funds & Bonds at fair value,
           account for daily transactions (ERP-ready journals), pass month-end
           MTM (Ind AS 109 - FVTPL) entries and compute capital gains (FIFO)
           on redemption.

 How to run (IDLE):  Open this file in IDLE  ->  Run  ->  Run Module (F5)
           Missing libraries (pandas, matplotlib, openpyxl, pypdf) are installed
           automatically on first run (internet connection needed once).

 Data     : Stored in 'treasury.db' (SQLite) in the same folder as this file.

 Modules  : 1. Dashboard  - category-wise cost vs fair value, allocation, trend, KPIs
            2. Holdings   - security-wise valuation as on the valuation date
            3. Transactions - view / add / edit / delete
            4. Upload Statements - MF statements (CAS / RTA) & Demat statements
                                   in PDF, Excel (.xlsx) and CSV
            5. NAV / Prices - import price history, manual entry, AMFI NAV fetch
            6. Capital Gains - FIFO lot-wise STCG / LTCG with tax estimate
            7. ERP Journal - daily transaction JEs + month-end MTM JEs, export
            8. Masters & Settings - securities, categories & GL mapping, tax rates

 Disclaimer: Tax rules are coded as per the Income-tax law in force for FY 2026-27
           (rates unchanged by Budget 2026). Verify with your tax advisor before
           filing. Sample data shipped with this project is fictitious.
=====================================================================================
"""

# ---------------------------------------------------------------------------------
# 0. BOOTSTRAP - install missing third-party libraries automatically
# ---------------------------------------------------------------------------------
import sys
import subprocess
import importlib

REQUIRED = {"pandas": "pandas", "matplotlib": "matplotlib", "openpyxl": "openpyxl", "pypdf": "pypdf"}
for _mod, _pkg in REQUIRED.items():
    try:
        importlib.import_module(_mod)
    except ImportError:
        print(f"Installing missing package '{_pkg}' ... please wait")
        subprocess.check_call([sys.executable.replace("pythonw", "python"), "-m", "pip", "install", _pkg])

import os
import re
import csv
import math
import json
import sqlite3
import bisect
import calendar
import datetime as dt
import urllib.request
from collections import defaultdict, OrderedDict

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import pandas as pd
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from pypdf import PdfReader
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

APP_TITLE = "Treasury Investment Monitor"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "treasury.db")

# ---------------------------------------------------------------------------------
# 1. CONFIGURATION - categories, GL mapping, settings, tax rules
# ---------------------------------------------------------------------------------
# name, asset_class, tax_type, measurement, inv_gl, inv_gl_name, fv_gl, fv_gl_name
DEFAULT_CATEGORIES = [
    ("Liquid Fund", "MF", "DEBT_MF", "FVTPL", "150110", "Investment in Liquid Funds", "150111", "Fair Value Adj - Liquid Funds"),
    ("Debt Fund", "MF", "DEBT_MF", "FVTPL", "150120", "Investment in Debt Funds", "150121", "Fair Value Adj - Debt Funds"),
    ("Arbitrage Fund", "MF", "EQUITY_MF", "FVTPL", "150130", "Investment in Arbitrage Funds", "150131", "Fair Value Adj - Arbitrage Funds"),
    ("Equity Fund", "MF", "EQUITY_MF", "FVTPL", "150140", "Investment in Equity Funds", "150141", "Fair Value Adj - Equity Funds"),
    ("Hybrid Fund", "MF", "HYBRID_MF", "FVTPL", "150150", "Investment in Hybrid Funds", "150151", "Fair Value Adj - Hybrid Funds"),
    ("Government Securities", "BOND", "LISTED_BOND", "FVTPL", "150210", "Investment in Govt Securities", "150211", "Fair Value Adj - Govt Securities"),
    ("Corporate Bonds", "BOND", "LISTED_BOND", "FVTPL", "150220", "Investment in Corporate Bonds", "150221", "Fair Value Adj - Corporate Bonds"),
    ("Tax-Free Bonds", "BOND", "LISTED_BOND", "FVTPL", "150230", "Investment in Tax-Free Bonds", "150231", "Fair Value Adj - Tax-Free Bonds"),
]
TAX_TYPES = ["EQUITY_MF", "DEBT_MF", "HYBRID_MF", "LISTED_BOND", "UNLISTED_BOND"]
MEASUREMENTS = ["FVTPL", "AMORTISED_COST"]
TXN_TYPES = ["PURCHASE", "REDEMPTION", "INCOME"]

DEFAULT_SETTINGS = OrderedDict([
    ("company_name", "ABC Manufacturing Ltd"),
    ("bank_gl", "110100"), ("bank_gl_name", "Bank - Current Account (Treasury)"),
    ("realised_gain_gl", "410100"), ("realised_gain_gl_name", "Profit on Sale/Redemption of Investments"),
    ("realised_loss_gl", "510100"), ("realised_loss_gl_name", "Loss on Sale/Redemption of Investments"),
    ("mtm_gl", "410200"), ("mtm_gl_name", "Fair Value Gain/(Loss) on Investments at FVTPL"),
    ("dividend_gl", "410300"), ("dividend_gl_name", "Dividend Income on Investments"),
    ("interest_gl", "410400"), ("interest_gl_name", "Interest Income on Bonds"),
    ("tds_gl", "130500"), ("tds_gl_name", "TDS Receivable"),
    ("charges_gl", "520100"), ("charges_gl_name", "Investment Transaction Charges (Stamp duty/STT/Brokerage)"),
    ("cost_center", "TREASURY"), ("jv_prefix", "TRY"), ("doc_type", "SA"),
    ("capitalise_txn_costs", "N"),   # Ind AS 109: transaction costs of FVTPL assets are expensed
    ("mtm_method", "Incremental"),    # Incremental | Reversal
    ("normal_tax_rate", "22"),        # company under sec 115BAA (base rate %)
    ("surcharge_pct", "10"), ("cess_pct", "4"),
])
SETTING_LABELS = {
    "capitalise_txn_costs": "Capitalise transaction costs in book cost? (Y/N) - Ind AS 109 FVTPL = N",
    "mtm_method": "Default MTM method (Incremental / Reversal)",
    "normal_tax_rate": "Normal tax rate % for slab/normal-rate gains (base)",
    "surcharge_pct": "Surcharge % on tax", "cess_pct": "Health & Education Cess %",
}

FINANCE_ACT_2024_DATE = dt.date(2024, 7, 23)   # new capital gains regime date
DEBT_MF_CUTOFF = dt.date(2023, 4, 1)            # specified MF deemed STCG for units bought on/after


def classify_gain(tax_type, buy_date, sell_date, normal_rate):
    """Return (term, base_rate_% , rule_note) for a lot of units sold."""
    post = sell_date >= FINANCE_ACT_2024_DATE

    def held_more_than(months):
        return sell_date > add_months(buy_date, months)

    if tax_type == "EQUITY_MF":
        if held_more_than(12):
            return "LTCG", (12.5 if post else 10.0), "Equity-oriented MF: LT if held > 12 months (annual exemption applies)"
        return "STCG", (20.0 if post else 15.0), "Equity-oriented MF: ST if held <= 12 months"
    if tax_type == "DEBT_MF":
        if buy_date >= DEBT_MF_CUTOFF:
            return "STCG", normal_rate, "Specified (debt) MF bought on/after 01-Apr-2023: deemed short-term, normal rate"
        if post:
            return ("LTCG", 12.5, "Debt MF (pre-Apr-2023 units): LT if > 24 months, no indexation") if held_more_than(24) \
                else ("STCG", normal_rate, "Debt MF held <= 24 months: normal rate")
        return ("LTCG", 20.0, "Debt MF (old regime): LT if > 36 months, 20% with indexation (indexation not computed)") \
            if held_more_than(36) else ("STCG", normal_rate, "Debt MF held <= 36 months: normal rate")
    if tax_type == "HYBRID_MF":
        months = 24 if post else 36
        if held_more_than(months):
            return "LTCG", (12.5 if post else 20.0), f"Hybrid/Other MF: LT if > {months} months"
        return "STCG", normal_rate, f"Hybrid/Other MF held <= {months} months: normal rate"
    if tax_type == "LISTED_BOND":
        if held_more_than(12):
            return "LTCG", (12.5 if post else 10.0), "Listed bond/G-Sec: LT if > 12 months, no indexation"
        return "STCG", normal_rate, "Listed bond/G-Sec held <= 12 months: normal rate"
    if tax_type == "UNLISTED_BOND":
        if post:
            return "STCG", normal_rate, "Unlisted bond/debenture sold on/after 23-Jul-2024: deemed short-term"
        return ("LTCG", 20.0, "Unlisted bond (old regime): LT if > 36 months") if held_more_than(36) \
            else ("STCG", normal_rate, "Unlisted bond held <= 36 months")
    return "STCG", normal_rate, "Unknown tax type - treated as normal rate"


# ---------------------------------------------------------------------------------
# 2. UTILITIES
# ---------------------------------------------------------------------------------
DATE_FORMATS = ["%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d %b %Y", "%d-%b-%y", "%d/%m/%y",
                "%d.%m.%Y", "%d-%B-%Y", "%d %B %Y", "%Y/%m/%d", "%d/%b/%Y", "%b %d, %Y", "%d-%m-%y"]
ISIN_RE = re.compile(r"\bIN[A-Z0-9]{10}\b")
DATE_START_RE = re.compile(r"^\s*(\d{1,2}[-/ .](?:[A-Za-z]{3,9}|\d{1,2})[-/ .]\d{2,4}|\d{4}-\d{2}-\d{2})\b")
NUM_TOKEN_RE = re.compile(r"^\(?-?(?:Rs\.?|INR|₹)?[\d,]*\d(?:\.\d+)?\)?$")


def to_date(v):
    """Convert many date representations to datetime.date (or None)."""
    if v is None:
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.date()
    if isinstance(v, (int, float)):
        if isinstance(v, float) and math.isnan(v):
            return None
        if 20000 < v < 80000:                       # Excel serial date
            return (dt.datetime(1899, 12, 30) + dt.timedelta(days=float(v))).date()
        return None
    s = str(v).strip()
    if not s or s.lower() in ("nan", "nat", "none"):
        return None
    s = s.split(" 00:00")[0].strip()
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def to_num(v):
    """Parse numbers like '5,00,000.00', '(1,234.5)', 'Rs. 100', '-' -> float or None."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if (isinstance(v, float) and math.isnan(v)) else float(v)
    s = str(v).strip().replace("₹", "").replace("INR", "").replace("Rs.", "").replace("Rs", "").strip()
    if s in ("", "-", "--", "nan", "None"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "").replace(" ", "")
    if s.endswith("Cr") or s.endswith("Dr"):
        s = s[:-2]
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


def iso(d):
    return d.strftime("%Y-%m-%d") if d else ""


def dmy(d):
    return d.strftime("%d-%m-%Y") if d else ""


def from_iso(s):
    return dt.datetime.strptime(s, "%Y-%m-%d").date() if s else None


def add_months(d, m):
    y, mo = divmod(d.month - 1 + m, 12)
    y += d.year
    mo += 1
    return dt.date(y, mo, min(d.day, calendar.monthrange(y, mo)[1]))


def month_end(d):
    return dt.date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def month_ends_between(a, b):
    out, m = [], month_end(a)
    while m <= b:
        out.append(m)
        m = month_end(add_months(dt.date(m.year, m.month, 1), 1))
    return out


def fy_start(d):
    return dt.date(d.year if d.month >= 4 else d.year - 1, 4, 1)


def fy_label(d):
    s = fy_start(d).year
    return f"FY {s}-{str(s + 1)[2:]}"


def fmt(x, dec=2):
    """Indian number format: 12,34,56,789.00"""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ""
    neg = x < 0
    s = f"{abs(x):.{dec}f}"
    ip, fp = (s.split(".") + [""])[:2]
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ",".join(parts) + "," + tail
    r = ip + ("." + fp if dec else "")
    return "-" + r if neg else r


def fmt_cr(x):
    """Show in Crores / Lakhs for KPI cards."""
    if abs(x) >= 1e7:
        return f"₹ {x / 1e7:,.2f} Cr"
    if abs(x) >= 1e5:
        return f"₹ {x / 1e5:,.2f} L"
    return f"₹ {fmt(x)}"


def norm_type(text):
    """Map free-text transaction descriptions to PURCHASE / REDEMPTION / INCOME / STAMP."""
    t = (text or "").lower()
    if "stamp duty" in t:
        return "STAMP"
    if any(k in t for k in ["dividend", "idcw", "interest", "coupon"]):
        return "INCOME"
    if any(k in t for k in ["redemption", "redeem", "sell", "sale", "switch out", "switch-out", "switchout",
                            "maturity", "repurchase", "transfer out", "swo"]):
        return "REDEMPTION"
    if any(k in t for k in ["purchase", "buy", "sip", "subscription", "switch in", "switch-in", "switchin",
                            "allotment", "nfo", "transfer in", "swi", "bonus"]):
        return "PURCHASE"
    if re.search(r"\b(debit|dr)\b", t):
        return "REDEMPTION"
    if re.search(r"\b(credit|cr)\b", t):
        return "PURCHASE"
    return None


def guess_category(isin, name):
    n = (name or "").lower()
    if isin.startswith("INF"):
        if any(k in n for k in ["liquid", "overnight", "money market"]):
            return "Liquid Fund"
        if "arbitrage" in n:
            return "Arbitrage Fund"
        if any(k in n for k in ["hybrid", "balanced", "equity savings", "multi asset", "multi-asset"]):
            return "Hybrid Fund"
        if any(k in n for k in ["bond", "debt", "gilt", "psu", "credit", "duration", "sdl", "g-sec", "income",
                                "corporate", "banking", "floater", "money", "treasury"]):
            return "Debt Fund"
        if any(k in n for k in ["equity", "flexi", "large", "mid", "small", "elss", "index", "nifty", "sensex",
                                "focused", "value", "bluechip", "cap"]):
            return "Equity Fund"
        return "Debt Fund"
    if "tax free" in n or "tax-free" in n:
        return "Tax-Free Bonds"
    if any(k in n for k in ["goi", "g-sec", "gsec", "govt", "government", "t-bill", "tbill", "treasury bill", "sdl",
                            "state development"]) or re.match(r"^IN\d", isin):
        return "Government Securities"
    return "Corporate Bonds"


def parse_coupon_from_name(name):
    m = re.search(r"(\d{1,2}(?:\.\d{1,3})?)\s*%", name or "")
    return float(m.group(1)) if m else None


# ---------------------------------------------------------------------------------
# 3. DATABASE LAYER
# ---------------------------------------------------------------------------------
class DB:
    def __init__(self, path=None):
        self.path = path = path or DB_PATH
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.create()

    def create(self):
        c = self.con
        c.executescript("""
        CREATE TABLE IF NOT EXISTS securities(isin TEXT PRIMARY KEY, name TEXT, category TEXT,
            face_value REAL, coupon_rate REAL, coupon_freq INTEGER, maturity_date TEXT, listed TEXT DEFAULT 'Y');
        CREATE TABLE IF NOT EXISTS categories(name TEXT PRIMARY KEY, asset_class TEXT, tax_type TEXT,
            measurement TEXT, inv_gl TEXT, inv_gl_name TEXT, fv_gl TEXT, fv_gl_name TEXT, sort_order INTEGER);
        CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY AUTOINCREMENT, txn_date TEXT, isin TEXT,
            txn_type TEXT, units REAL DEFAULT 0, price REAL DEFAULT 0, amount REAL DEFAULT 0, accrued REAL DEFAULT 0,
            charges REAL DEFAULT 0, stt REAL DEFAULT 0, tds REAL DEFAULT 0, folio TEXT, narration TEXT,
            source TEXT, dedupe_key TEXT UNIQUE, created_at TEXT);
        CREATE TABLE IF NOT EXISTS prices(isin TEXT, price_date TEXT, price REAL, source TEXT,
            PRIMARY KEY(isin, price_date));
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS uploads(id INTEGER PRIMARY KEY AUTOINCREMENT, file_name TEXT, file_type TEXT,
            uploaded_at TEXT, rows_imported INTEGER, rows_skipped INTEGER);
        """)
        if c.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
            c.executemany("INSERT INTO categories VALUES(?,?,?,?,?,?,?,?,?)",
                          [r + (i,) for i, r in enumerate(DEFAULT_CATEGORIES)])
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (k, v))
        c.commit()

    def q(self, sql, args=()):
        return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    def x(self, sql, args=()):
        cur = self.con.execute(sql, args)
        self.con.commit()
        return cur

    def settings(self):
        return {r["key"]: r["value"] for r in self.q("SELECT * FROM settings")}

    def set_setting(self, k, v):
        self.x("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, v))

    def upsert_security(self, s):
        self.x("""INSERT INTO securities(isin,name,category,face_value,coupon_rate,coupon_freq,maturity_date,listed)
                  VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(isin) DO UPDATE SET name=excluded.name, category=excluded.category,
                  face_value=excluded.face_value, coupon_rate=excluded.coupon_rate, coupon_freq=excluded.coupon_freq,
                  maturity_date=excluded.maturity_date, listed=excluded.listed""",
               (s["isin"], s.get("name"), s.get("category"), s.get("face_value"), s.get("coupon_rate"),
                s.get("coupon_freq"), s.get("maturity_date"), s.get("listed", "Y")))

    @staticmethod
    def dedupe_key(t):
        return f"{t['txn_date']}|{t['isin']}|{t['txn_type']}|{round(t.get('units') or 0, 3)}|{round(t.get('amount') or 0, 2)}"

    def insert_txn(self, t):
        key = self.dedupe_key(t)
        try:
            self.con.execute("""INSERT INTO transactions(txn_date,isin,txn_type,units,price,amount,accrued,charges,stt,tds,
                                folio,narration,source,dedupe_key,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                             (t["txn_date"], t["isin"], t["txn_type"], t.get("units") or 0, t.get("price") or 0,
                              t.get("amount") or 0, t.get("accrued") or 0, t.get("charges") or 0, t.get("stt") or 0,
                              t.get("tds") or 0, t.get("folio") or "", t.get("narration") or "", t.get("source") or "",
                              key, dt.datetime.now().isoformat(timespec="seconds")))
            return True
        except sqlite3.IntegrityError:
            return False

    def update_txn(self, tid, t):
        self.x("""UPDATE transactions SET txn_date=?,isin=?,txn_type=?,units=?,price=?,amount=?,accrued=?,charges=?,
                  stt=?,tds=?,folio=?,narration=?,dedupe_key=? WHERE id=?""",
               (t["txn_date"], t["isin"], t["txn_type"], t["units"], t["price"], t["amount"], t["accrued"], t["charges"],
                t["stt"], t["tds"], t["folio"], t["narration"], self.dedupe_key(t) + f"|edit{tid}", tid))

    def add_prices(self, rows, source, replace=True):
        verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE"
        self.con.executemany(f"{verb} INTO prices VALUES(?,?,?,?)", [(i, d, p, source) for i, d, p in rows])
        self.con.commit()


# ---------------------------------------------------------------------------------
# 4. STATEMENT PARSERS  (PDF / Excel / CSV  ->  standard transaction records)
# ---------------------------------------------------------------------------------
class NeedPassword(Exception):
    pass


# field -> header patterns (priority order), excluded words
COLUMN_SPEC = [
    ("tds", ["tds"], []),
    ("stt", ["stt"], []),
    ("accrued", ["accrued interest", "accrued int", "accrued"], []),
    ("charges", ["stamp duty", "brokerage & charges", "brokerage", "charges", "stamp"], []),
    ("isin", ["isin", "isin code"], []),
    ("date", ["transaction date", "trade date", "txn date", "date of transaction", "date", "value date",
              "price date", "nav date", "settlement date"], []),
    ("units", ["units", "quantity", "qty", "no. of units", "no of units"], ["balance"]),
    ("price", ["nav", "rate", "price", "clean price", "nav / price", "nav/price", "close", "closing price"], []),
    ("amount", ["amount", "trade value", "net value", "value", "consideration", "gross amount"], ["balance", "market"]),
    ("type", ["transaction type", "txn type", "buy/sell", "transaction", "txn description", "description",
              "particulars", "type", "nature of transaction"], []),
    ("name", ["scheme name", "security name", "instrument", "security description", "scheme", "security",
              "name of security", "name"], []),
    ("folio", ["folio no", "folio", "client id", "account no"], []),
]


def _norm_header(h):
    h = str(h or "").lower().strip()
    h = re.sub(r"\((rs\.?|inr|₹|in rs\.?)\)", "", h)
    h = h.replace("rs.", "").replace("(inr)", "")
    return re.sub(r"\s+", " ", h).strip(" .:")


def map_columns(header_row, wanted=None):
    """Return {field: column_index} using exact match first, then 'contains' match."""
    headers = [_norm_header(h) for h in header_row]
    spec = [s for s in COLUMN_SPEC if wanted is None or s[0] in wanted]
    used, out = set(), {}
    for exact in (True, False):
        for field, pats, excl in spec:
            if field in out:
                continue
            for p in pats:
                hit = None
                for i, h in enumerate(headers):
                    if i in used or not h or any(e in h for e in excl):
                        continue
                    if (h == p) if exact else (len(p) > 2 and p in h):
                        hit = i
                        break
                if hit is not None:
                    out[field] = hit
                    used.add(hit)
                    break
    return out


def read_table_file(path):
    """Read CSV/Excel into a list of rows (lists), keeping preamble lines."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm", ".xls"):
        rows = []
        sheets = pd.read_excel(path, header=None, sheet_name=None, dtype=object)
        for _, df in sheets.items():
            rows.extend(df.where(pd.notna(df), None).values.tolist())
            rows.append([])
        return rows
    for enc in ("utf-8-sig", "latin-1"):
        try:
            with open(path, newline="", encoding=enc) as f:
                sample = f.read(4096)
                f.seek(0)
                delim = ";" if sample.count(";") > sample.count(",") else ("\t" if sample.count("\t") > sample.count(",") else ",")
                return [r for r in csv.reader(f, delimiter=delim)]
        except UnicodeDecodeError:
            continue
    return []


def find_header(rows, must=("date",), any_of=("units", "amount")):
    for i, r in enumerate(rows[:60]):
        if not r:
            continue
        m = map_columns(r)
        if all(k in m for k in must) and any(k in m for k in any_of) and len(m) >= 3:
            return i, m
    return None, None


def build_txn(raw, source):
    """Normalise one raw record into a standard transaction dict (with status)."""
    d = to_date(raw.get("date"))
    isin = (str(raw.get("isin") or "").strip().upper())
    isin = isin if ISIN_RE.fullmatch(isin or "") else ""
    ttxt = str(raw.get("type") or "")
    units = to_num(raw.get("units"))
    price = to_num(raw.get("price"))
    amount = to_num(raw.get("amount"))
    ttype = norm_type(ttxt)
    if ttype is None and units is not None:
        ttype = "PURCHASE" if units > 0 else "REDEMPTION"
    t = dict(txn_date=iso(d), isin=isin, name=str(raw.get("name") or "").strip(), txn_type=ttype, raw_type=ttxt.strip(),
             units=abs(units) if units is not None else None, price=abs(price) if price is not None else None,
             amount=abs(amount) if amount is not None else None,
             accrued=abs(to_num(raw.get("accrued")) or 0), charges=abs(to_num(raw.get("charges")) or 0),
             stt=abs(to_num(raw.get("stt")) or 0), tds=abs(to_num(raw.get("tds")) or 0),
             folio=str(raw.get("folio") or "").strip(), source=source, narration=ttxt.strip())
    if ttype in ("PURCHASE", "REDEMPTION"):
        u, p, a = t["units"], t["price"], t["amount"]
        if a is None and u and p:
            t["amount"] = round(u * p, 2)
        if (p is None or p == 0) and u and a:
            t["price"] = round(a / u, 6)
        if ttype == "PURCHASE" and t["charges"] and u and p and a:
            # Some RTAs report gross amount (incl. stamp duty). Convert to net trade value.
            if abs(u * p - (a - t["charges"])) < abs(u * p - a):
                t["amount"] = round(a - t["charges"], 2)
    elif ttype == "INCOME":
        t["units"], t["price"] = 0.0, 0.0
    t["status"] = validate_txn(t)
    return t


def validate_txn(t):
    probs = []
    if not t.get("txn_date"):
        probs.append("date")
    if not t.get("isin"):
        probs.append("ISIN")
    if t.get("txn_type") not in TXN_TYPES:
        probs.append("type")
    if t.get("txn_type") in ("PURCHASE", "REDEMPTION") and not t.get("units"):
        probs.append("units")
    if not t.get("amount"):
        probs.append("amount")
    return "OK" if not probs else "CHECK: " + ", ".join(probs)


def parse_tabular(path):
    rows = read_table_file(path)
    src = os.path.basename(path)
    hi, cmap = find_header(rows)
    if hi is None:
        raise ValueError("Could not locate a header row with Date and Units/Amount columns.")
    txns, prices, msgs = [], [], [f"{src}: header found on row {hi + 1}; columns mapped -> " +
                                    ", ".join(f"{k}={rows[hi][v]}" for k, v in cmap.items())]
    preamble_folio = ""
    for r in rows[:hi]:
        m = re.search(r"folio\s*(?:no\.?)?\s*[:\-]?\s*([\w/]+)", " ".join(str(c or "") for c in r), re.I)
        if m:
            preamble_folio = m.group(1)
    for r in rows[hi + 1:]:
        if not r or all(c in (None, "") for c in r):
            continue
        raw = {f: (r[i] if i < len(r) else None) for f, i in cmap.items()}
        if to_date(raw.get("date")) is None:
            continue
        raw["folio"] = raw.get("folio") or preamble_folio
        t = build_txn(raw, src)
        if t["txn_type"] == "STAMP":
            _attach_stamp(txns, t)
            continue
        txns.append(t)
        if t["txn_type"] in ("PURCHASE", "REDEMPTION") and t["isin"] and t["price"] and t["txn_date"]:
            prices.append((t["isin"], t["txn_date"], t["price"]))
    msgs.append(f"{src}: {len(txns)} transactions parsed")
    return txns, prices, msgs


def _attach_stamp(txns, stamp):
    for t in reversed(txns):
        if t["isin"] == stamp["isin"] and t["txn_date"] == stamp["txn_date"] and t["txn_type"] == "PURCHASE":
            t["charges"] = round((t["charges"] or 0) + (stamp["amount"] or 0), 2)
            return


def _header_order(line):
    l = line.lower()
    pos = {}
    for field, pat in [("amount", r"\bamount\b|\b(trade |net )?value\b"), ("units", r"\bunits\b|\bquantity\b|\bqty\b"),
                       ("price", r"\bnav\b|\brate\b|\bprice\b"), ("balance", r"\bbalance\b"),
                       ("accrued", r"\baccrued\b"), ("charges", r"\bcharges\b|\bbrokerage\b|stamp duty"),
                       ("stt", r"\bstt\b"), ("tds", r"\btds\b")]:
        m = re.search(pat, l)
        if m:
            pos[field] = m.start()
    if "date" not in l or len({"amount", "units", "price"} & set(pos)) < 2:
        return None
    return [f for f, _ in sorted(pos.items(), key=lambda kv: kv[1])]


def parse_pdf(path, password=None):
    src = os.path.basename(path)
    reader = PdfReader(path)
    if reader.is_encrypted:
        try:
            ok = reader.decrypt(password or "")
        except Exception as e:
            raise NeedPassword(str(e))
        if not ok:
            raise NeedPassword("Password required")
    lines = []
    for pg in reader.pages:
        lines.extend((pg.extract_text() or "").splitlines())
    txns, prices, msgs = [], [], []
    cur_isin, cur_name, cur_folio, order = "", "", "", None
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        mf = re.search(r"folio\s*(?:no\.?)?\s*[:\-]?\s*([\w/]+)", s, re.I)
        if mf and not DATE_START_RE.match(s):
            cur_folio = mf.group(1)
        ho = _header_order(s)
        if ho and not DATE_START_RE.match(s):
            order = ho
            continue
        isins = [x for x in ISIN_RE.findall(s) if re.search(r"\d", x)]
        if isins and not DATE_START_RE.match(s):
            cur_isin = isins[0]
            m = re.search(r"(?:scheme|security)\s*(?:name)?\s*[:\-]\s*(.+?)\s*(?:-\s*)?ISIN", s, re.I)
            cur_name = m.group(1).strip(" -") if m else re.sub(r"ISIN\s*[:\-]?\s*" + cur_isin, "", s).strip(" -:")
        mn = re.search(r"NAV\s+(?:as\s+)?on\s+(\S+)\s*:?\s*(?:INR|Rs\.?)?\s*([\d,]+\.?\d*)", s, re.I)
        if mn and cur_isin and to_date(mn.group(1)):
            prices.append((cur_isin, iso(to_date(mn.group(1))), to_num(mn.group(2))))
        md = DATE_START_RE.match(s)
        if not md or order is None:
            continue
        d = to_date(md.group(1))
        if not d:
            continue
        rest = s[md.end():].strip()
        isin = cur_isin
        rl = [x for x in ISIN_RE.findall(rest) if re.search(r"\d", x)]
        if rl:
            isin = rl[0]
            rest = rest.replace(isin, " ", 1).strip()
        toks = rest.split()
        nums = []
        while toks and NUM_TOKEN_RE.match(toks[-1]):
            nums.insert(0, toks.pop())
        text = " ".join(toks)
        ttype = norm_type(text)
        if not nums or ttype is None:
            continue
        raw = {"date": d, "isin": isin, "type": text, "folio": cur_folio}
        if rl:
            words = text.split()
            raw["name"] = " ".join(words[:-1]) if len(words) > 1 else text
        else:
            raw["name"] = cur_name
        if ttype in ("STAMP", "INCOME") and len(nums) == 1:
            raw["amount"] = nums[0]
        else:
            for f, v in zip(order, nums):
                if f != "balance":
                    raw[f] = v
        if raw.get("units") and str(raw["units"]).startswith("(") and ttype is None:
            raw["type"] = "Redemption"
        t = build_txn(raw, src)
        if t["txn_type"] == "STAMP":
            _attach_stamp(txns, t)
            continue
        txns.append(t)
        if t["txn_type"] in ("PURCHASE", "REDEMPTION") and t["isin"] and t["price"]:
            prices.append((t["isin"], t["txn_date"], t["price"]))
    if not txns:
        msgs.append(f"{src}: no transactions recognised. If this is a scanned PDF, convert it with OCR first.")
    msgs.append(f"{src}: {len(txns)} transactions parsed from PDF text; {len(prices)} NAV/price points captured")
    return txns, prices, msgs


def parse_statement(path, password=None):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return parse_pdf(path, password)
    if ext in (".csv", ".txt", ".xlsx", ".xls", ".xlsm"):
        return parse_tabular(path)
    raise ValueError(f"Unsupported file type: {ext}")


def parse_price_file(path):
    rows = read_table_file(path)
    for i, r in enumerate(rows[:60]):
        m = map_columns(r, wanted={"isin", "date", "price", "name"})
        if {"isin", "date", "price"} <= set(m):
            out = []
            for rr in rows[i + 1:]:
                if not rr or len(rr) <= max(m.values()):
                    continue
                isin = str(rr[m["isin"]] or "").strip().upper()
                d, p = to_date(rr[m["date"]]), to_num(rr[m["price"]])
                if ISIN_RE.fullmatch(isin) and d and p:
                    out.append((isin, iso(d), p))
            return out
    raise ValueError("Price file needs columns: ISIN, Date, NAV/Price")


def parse_security_master(path):
    rows = read_table_file(path)
    for i, r in enumerate(rows[:30]):
        h = [_norm_header(x) for x in r]
        if "isin" in h:
            def col(*keys):
                for k in keys:
                    for j, x in enumerate(h):
                        if k in x:
                            return j
                return None
            ci = dict(isin=col("isin"), name=col("name"), category=col("category"), face=col("face"),
                      coupon=col("coupon %", "coupon rate", "coupon"), freq=col("frequency", "freq"),
                      mat=col("maturity"), listed=col("listed"))
            out = []
            for rr in rows[i + 1:]:
                if not rr or ci["isin"] is None or ci["isin"] >= len(rr):
                    continue
                isin = str(rr[ci["isin"]] or "").strip().upper()
                if not ISIN_RE.fullmatch(isin):
                    continue
                g = lambda k: rr[ci[k]] if ci[k] is not None and ci[k] < len(rr) else None
                md = to_date(g("mat"))
                out.append(dict(isin=isin, name=str(g("name") or isin), category=str(g("category") or ""),
                                face_value=to_num(g("face")), coupon_rate=to_num(g("coupon")),
                                coupon_freq=int(to_num(g("freq")) or 0), maturity_date=iso(md) if md else None,
                                listed=str(g("listed") or "Y")[:1].upper()))
            return out
    raise ValueError("Security master needs an ISIN column")


# ---------------------------------------------------------------------------------
# 5. PORTFOLIO ENGINE  (FIFO lots, valuation, capital gains, accrued interest)
# ---------------------------------------------------------------------------------
class Engine:
    def __init__(self, db):
        self.db = db
        self.load()

    def load(self):
        self.settings = self.db.settings()
        self.cats = OrderedDict((c["name"], c) for c in self.db.q("SELECT * FROM categories ORDER BY sort_order, name"))
        self.sec = {s["isin"]: s for s in self.db.q("SELECT * FROM securities")}
        order = {"PURCHASE": 0, "INCOME": 1, "REDEMPTION": 2}
        self.txns = sorted(self.db.q("SELECT * FROM transactions"),
                           key=lambda t: (t["txn_date"], order.get(t["txn_type"], 3), t["id"]))
        for t in self.txns:
            t["d"] = from_iso(t["txn_date"])
        self.prices = defaultdict(lambda: ([], []))
        tmp = defaultdict(list)
        for r in self.db.q("SELECT isin, price_date, price FROM prices ORDER BY isin, price_date"):
            tmp[r["isin"]].append((from_iso(r["price_date"]), r["price"]))
        self.prices = {k: ([a for a, _ in v], [b for _, b in v]) for k, v in tmp.items()}
        self.cap_costs = self.settings.get("capitalise_txn_costs", "N").upper().startswith("Y")

    # ---- helpers
    def cat_of(self, isin):
        s = self.sec.get(isin)
        c = s["category"] if s and s.get("category") in self.cats else None
        return c or guess_category(isin, s["name"] if s else "")

    def cat_info(self, cat):
        return self.cats.get(cat) or dict(name=cat, asset_class="MF", tax_type="DEBT_MF", measurement="FVTPL",
                                          inv_gl="150199", inv_gl_name="Investments - Others",
                                          fv_gl="150198", fv_gl_name="Fair Value Adj - Others")

    def name_of(self, isin):
        s = self.sec.get(isin)
        return s["name"] if s else isin

    def price(self, isin, d):
        if isin not in self.prices:
            return None, None
        ds, ps = self.prices[isin]
        i = bisect.bisect_right(ds, d) - 1
        return (ps[i], ds[i]) if i >= 0 else (None, None)

    def tax_rate_effective(self, base):
        s = self.settings
        return base * (1 + float(s.get("surcharge_pct", 0)) / 100) * (1 + float(s.get("cess_pct", 0)) / 100)

    # ---- FIFO replay
    def replay(self, upto, record_from=None):
        lots = defaultdict(list)
        realised, warnings = [], []
        for t in self.txns:
            if t["d"] > upto:
                break
            if t["txn_type"] == "PURCHASE":
                acct = t["amount"] + (t["charges"] if self.cap_costs else 0)
                lots[t["isin"]].append(dict(date=t["d"], units=t["units"], acct=acct,
                                            tax=t["amount"] + t["charges"], tid=t["id"]))
            elif t["txn_type"] == "REDEMPTION":
                remaining, parts = t["units"], []
                q = lots[t["isin"]]
                while remaining > 1e-9 and q:
                    lot = q[0]
                    take = min(lot["units"], remaining)
                    f = take / lot["units"] if lot["units"] else 0
                    a, x = lot["acct"] * f, lot["tax"] * f
                    parts.append(dict(buy_date=lot["date"], units=take, acct=a, tax=x))
                    lot["units"] -= take
                    lot["acct"] -= a
                    lot["tax"] -= x
                    remaining -= take
                    if lot["units"] <= 1e-6:
                        q.pop(0)
                if remaining > 1e-4:
                    warnings.append(f"{t['txn_date']} {t['isin']}: redemption of {remaining:,.3f} units exceeds holdings "
                                    f"(opening balance missing?) - cost taken as nil")
                    parts.append(dict(buy_date=t["d"], units=remaining, acct=0.0, tax=0.0, missing=True))
                if record_from is None or t["d"] >= record_from:
                    realised.append(dict(txn=t, parts=parts))
        return lots, realised, warnings

    # ---- accrued interest on bonds
    def accrued_interest(self, isin, units, d):
        s = self.sec.get(isin) or {}
        cpn, freq, mat = s.get("coupon_rate"), s.get("coupon_freq"), from_iso(s.get("maturity_date") or "")
        if not cpn or not freq or not mat or d >= mat:
            return 0.0
        step = 12 // int(freq)
        c = mat
        while c > d:
            c = add_months(c, -step)
        face = s.get("face_value") or 100
        return units * face * cpn / 100 * (d - c).days / 365

    # ---- valuation as on date
    def valuation(self, d, asset_filter="All"):
        lots, _, warns = self.replay(d)
        rows = []
        for isin, ls in lots.items():
            units = sum(l["units"] for l in ls)
            if units < 1e-6:
                continue
            cat = self.cat_of(isin)
            ci = self.cat_info(cat)
            if asset_filter == "Mutual Funds" and ci["asset_class"] != "MF":
                continue
            if asset_filter == "Bonds" and ci["asset_class"] != "BOND":
                continue
            acct = sum(l["acct"] for l in ls)
            tax = sum(l["tax"] for l in ls)
            p, pd_ = self.price(isin, d)
            flag = ""
            if p is None:
                p, flag = (acct / units if units else 0), "No price - at cost"
            elif (d - pd_).days > 7:
                flag = f"Stale price ({(d - pd_).days} days)"
            fv = units * p
            rows.append(dict(isin=isin, name=self.name_of(isin), category=cat, asset_class=ci["asset_class"],
                             measurement=ci["measurement"], units=units, cost=acct, tax_cost=tax,
                             avg_cost=acct / units, price=p, price_date=pd_, fv=fv, unreal=fv - acct,
                             unreal_pct=(fv - acct) / acct * 100 if acct else 0,
                             accrued=self.accrued_interest(isin, units, d), flag=flag))
        tot = sum(r["fv"] for r in rows) or 1
        for r in rows:
            r["weight"] = r["fv"] / tot * 100
        rows.sort(key=lambda r: (list(self.cats).index(r["category"]) if r["category"] in self.cats else 99, -r["fv"]))
        return rows, warns

    def category_summary(self, rows):
        agg = OrderedDict()
        for c in list(self.cats) + sorted({r["category"] for r in rows} - set(self.cats)):
            agg[c] = dict(category=c, asset_class=self.cat_info(c)["asset_class"],
                          measurement=self.cat_info(c)["measurement"], n=0, cost=0.0, fv=0.0, accrued=0.0)
        for r in rows:
            a = agg[r["category"]]
            a["n"] += 1
            a["cost"] += r["cost"]
            a["fv"] += r["fv"]
            a["accrued"] += r["accrued"]
        out = [a for a in agg.values() if a["n"]]
        tot = sum(a["fv"] for a in out) or 1
        for a in out:
            a["unreal"] = a["fv"] - a["cost"]
            a["unreal_pct"] = a["unreal"] / a["cost"] * 100 if a["cost"] else 0
            a["weight"] = a["fv"] / tot * 100
        return out

    def trend(self, d, months=12, asset_filter="All"):
        pts = month_ends_between(add_months(dt.date(d.year, d.month, 1), -(months - 1)), d)
        if not pts or pts[-1] != d:
            pts.append(d)
        first = self.txns[0]["d"] if self.txns else d
        out = []
        for p in pts:
            if p < month_end(first) and p != d:
                continue
            rows, _ = self.valuation(p, asset_filter)
            out.append((p, sum(r["cost"] for r in rows), sum(r["fv"] for r in rows)))
        return out

    # ---- capital gains
    def capital_gains(self, d_from, d_to):
        _, realised, warns = self.replay(d_to, record_from=d_from)
        normal = float(self.settings.get("normal_tax_rate", 22))
        lines = []
        for r in realised:
            t = r["txn"]
            cat = self.cat_of(t["isin"])
            ci = self.cat_info(cat)
            units_total = t["units"] or 1
            consideration_total = t["amount"] - t["charges"]          # STT not deductible
            for p in r["parts"]:
                share = p["units"] / units_total
                cons = consideration_total * share
                term, rate, note = classify_gain(ci["tax_type"], p["buy_date"], t["d"], normal)
                gain = cons - p["tax"]
                lines.append(dict(sale_date=t["d"], isin=t["isin"], name=self.name_of(t["isin"]), category=cat,
                                  tax_type=ci["tax_type"], buy_date=p["buy_date"], units=p["units"],
                                  tax_cost=p["tax"], book_cost=p["acct"], consideration=cons,
                                  book_gain=t["amount"] * share - p["acct"], gain=gain,
                                  days=(t["d"] - p["buy_date"]).days, term=term, base_rate=rate,
                                  eff_rate=self.tax_rate_effective(rate), note=note, fy=fy_label(t["d"]),
                                  missing=p.get("missing", False)))
        # Summary buckets
        buckets = OrderedDict()
        for l in lines:
            k = (l["fy"], l["tax_type"], l["term"], l["base_rate"])
            b = buckets.setdefault(k, dict(fy=l["fy"], tax_type=l["tax_type"], term=l["term"], base_rate=l["base_rate"],
                                           eff_rate=l["eff_rate"], consideration=0.0, cost=0.0, gain=0.0, n=0))
            b["consideration"] += l["consideration"]
            b["cost"] += l["tax_cost"]
            b["gain"] += l["gain"]
            b["n"] += 1
        summary = []
        for b in buckets.values():
            exemption = 0.0
            if b["tax_type"] == "EQUITY_MF" and b["term"] == "LTCG" and b["gain"] > 0:
                exemption = min(b["gain"], 125000.0)
            b["exemption"] = exemption
            b["taxable"] = max(b["gain"] - exemption, 0.0)
            b["tax"] = b["taxable"] * b["eff_rate"] / 100
            summary.append(b)
        return lines, summary, warns


# ---------------------------------------------------------------------------------
# 6. ACCOUNTING - journal entries for daily transactions & month-end MTM
# ---------------------------------------------------------------------------------
class Accounting:
    def __init__(self, engine):
        self.e = engine

    def _gl(self, key):
        s = self.e.settings
        return s.get(key + "_gl", ""), s.get(key + "_gl_name", "")

    def generate(self, d_from, d_to, include_txn=True, include_mtm=True, method="Incremental"):
        e, s = self.e, self.e.settings
        prefix = s.get("jv_prefix", "TRY")
        lines, workings = [], []
        seq = defaultdict(int)

        def jv(d, kind):
            k = (d.year, d.month, kind)
            seq[k] += 1
            return f"{prefix}{kind}{d:%y%m}-{seq[k]:04d}"

        def add(jvno, d, gl, debit, credit, narr, header, isin="", cat=""):
            debit, credit = float(round(debit, 2)), float(round(credit, 2))
            if abs(debit) < 0.005 and abs(credit) < 0.005:
                return
            if debit < 0 or credit < 0:          # flip negatives to the other side
                debit, credit = (abs(credit) if credit < 0 else 0) + max(debit, 0), (abs(debit) if debit < 0 else 0) + max(credit, 0)
            lines.append(dict(jv=jvno, date=d, gl=gl[0], gl_name=gl[1], debit=debit, credit=credit, narration=narr,
                              header=header, isin=isin, category=cat))

        bank = self._gl("bank")
        if include_txn:
            _, realised, _ = e.replay(d_to, record_from=d_from)
            red_cost = {r["txn"]["id"]: sum(p["acct"] for p in r["parts"]) for r in realised}
            for t in e.txns:
                if not (d_from <= t["d"] <= d_to):
                    continue
                cat = e.cat_of(t["isin"])
                ci = e.cat_info(cat)
                inv = (ci["inv_gl"], ci["inv_gl_name"])
                nm = e.name_of(t["isin"])
                amt, chg, stt, tds, acc = (round(t[k] or 0, 2) for k in ("amount", "charges", "stt", "tds", "accrued"))
                if t["txn_type"] == "PURCHASE":
                    j = jv(t["d"], "P")
                    hdr = f"Purchase {nm} {fmt(t['units'], 3)} units @ {t['price']:.4f}"
                    book = amt + (chg if e.cap_costs else 0)
                    add(j, t["d"], inv, book, 0, f"Investment at cost - {nm}", hdr, t["isin"], cat)
                    if chg and not e.cap_costs:
                        add(j, t["d"], self._gl("charges"), chg, 0, "Transaction costs expensed (Ind AS 109 - FVTPL)", hdr, t["isin"], cat)
                    if acc:
                        add(j, t["d"], self._gl("interest"), acc, 0, "Broken-period interest paid on purchase", hdr, t["isin"], cat)
                    add(j, t["d"], bank, 0, amt + chg + acc, "Payment for investment", hdr, t["isin"], cat)
                elif t["txn_type"] == "REDEMPTION":
                    j = jv(t["d"], "R")
                    hdr = f"Redemption {nm} {fmt(t['units'], 3)} units @ {t['price']:.4f}"
                    cost = round(red_cost.get(t["id"], 0.0), 2)
                    gain = round(amt - cost, 2)
                    add(j, t["d"], bank, amt - chg - stt - tds + acc, 0, "Redemption / sale proceeds received", hdr, t["isin"], cat)
                    if chg or stt:
                        add(j, t["d"], self._gl("charges"), chg + stt, 0, "STT / brokerage on sale", hdr, t["isin"], cat)
                    if tds:
                        add(j, t["d"], self._gl("tds"), tds, 0, "TDS deducted", hdr, t["isin"], cat)
                    add(j, t["d"], inv, 0, cost, "Investment cost derecognised (FIFO)", hdr, t["isin"], cat)
                    if gain >= 0:
                        add(j, t["d"], self._gl("realised_gain"), 0, gain, "Realised gain on redemption (vs book cost)", hdr, t["isin"], cat)
                    else:
                        add(j, t["d"], self._gl("realised_loss"), -gain, 0, "Realised loss on redemption (vs book cost)", hdr, t["isin"], cat)
                    if acc:
                        add(j, t["d"], self._gl("interest"), 0, acc, "Accrued interest received on sale", hdr, t["isin"], cat)
                elif t["txn_type"] == "INCOME":
                    j = jv(t["d"], "I")
                    is_mf = ci["asset_class"] == "MF"
                    hdr = f"{'Dividend (IDCW)' if is_mf else 'Coupon interest'} - {nm}"
                    add(j, t["d"], bank, amt - tds, 0, "Income received in bank", hdr, t["isin"], cat)
                    if tds:
                        add(j, t["d"], self._gl("tds"), tds, 0, "TDS deducted at source", hdr, t["isin"], cat)
                    add(j, t["d"], self._gl("dividend" if is_mf else "interest"), 0, amt, hdr, hdr, t["isin"], cat)

        if include_mtm:
            mtm = self._gl("mtm")
            for me in month_ends_between(d_from, d_to):
                prev = month_end(add_months(dt.date(me.year, me.month, 1), -1))
                cur_rows, _ = e.valuation(me)
                prv_rows, _ = e.valuation(prev)
                prv = {r["isin"]: r for r in prv_rows}
                cur = {r["isin"]: r for r in cur_rows}
                per_cat = defaultdict(lambda: [0.0, 0.0])
                for isin in sorted(set(cur) | set(prv)):
                    c, p = cur.get(isin), prv.get(isin)
                    cat = (c or p)["category"]
                    if e.cat_info(cat)["measurement"] != "FVTPL":
                        continue
                    cu = c["unreal"] if c else 0.0
                    pu = p["unreal"] if p else 0.0
                    per_cat[cat][0] += cu
                    per_cat[cat][1] += pu
                    workings.append(dict(month_end=me, isin=isin, name=e.name_of(isin), category=cat,
                                         units=c["units"] if c else 0, cost=c["cost"] if c else 0,
                                         price=c["price"] if c else None, price_date=c["price_date"] if c else None,
                                         fv=c["fv"] if c else 0, cum_unreal=cu, prev_unreal=pu, movement=cu - pu))
                for cat, (cu, pu) in per_cat.items():
                    ci = e.cat_info(cat)
                    fvgl = (ci["fv_gl"], ci["fv_gl_name"])
                    if method == "Reversal":
                        amt = round(cu, 2)
                        j = jv(me, "M")
                        hdr = f"MTM {cat} as at {me:%d-%m-%Y} (full FV - cost)"
                        if amt >= 0:
                            add(j, me, fvgl, amt, 0, hdr, hdr, "", cat)
                            add(j, me, mtm, 0, amt, f"Unrealised gain on FVTPL - {cat}", hdr, "", cat)
                        else:
                            add(j, me, mtm, -amt, 0, f"Unrealised loss on FVTPL - {cat}", hdr, "", cat)
                            add(j, me, fvgl, 0, -amt, hdr, hdr, "", cat)
                        rd = me + dt.timedelta(days=1)
                        if rd <= d_to:
                            j2 = jv(rd, "V")
                            h2 = f"Reversal of MTM {cat} booked on {me:%d-%m-%Y}"
                            if amt >= 0:
                                add(j2, rd, mtm, amt, 0, h2, h2, "", cat)
                                add(j2, rd, fvgl, 0, amt, h2, h2, "", cat)
                            else:
                                add(j2, rd, fvgl, -amt, 0, h2, h2, "", cat)
                                add(j2, rd, mtm, 0, -amt, h2, h2, "", cat)
                    else:
                        amt = round(cu - pu, 2)
                        if abs(amt) < 0.005:
                            continue
                        j = jv(me, "M")
                        hdr = (f"MTM {cat} as at {me:%d-%m-%Y}: cum. unrealised {fmt(cu)} less "
                               f"previous month-end {fmt(pu)}")
                        if amt >= 0:
                            add(j, me, fvgl, amt, 0, "Fair value adjustment - increase", hdr, "", cat)
                            add(j, me, mtm, 0, amt, f"Fair value gain on FVTPL - {cat}", hdr, "", cat)
                        else:
                            add(j, me, mtm, -amt, 0, f"Fair value loss on FVTPL - {cat}", hdr, "", cat)
                            add(j, me, fvgl, 0, -amt, "Fair value adjustment - decrease", hdr, "", cat)
        # Reversal method: also reverse prior month-end MTM on the first day of range
        if include_mtm and method == "Reversal" and d_from.day == 1:
            pme = d_from - dt.timedelta(days=1)
            rows, _ = e.valuation(pme)
            per_cat = defaultdict(float)
            for r in rows:
                if e.cat_info(r["category"])["measurement"] == "FVTPL":
                    per_cat[r["category"]] += r["unreal"]
            for cat, u in per_cat.items():
                ci = e.cat_info(cat)
                fvgl = (ci["fv_gl"], ci["fv_gl_name"])
                amt = round(u, 2)
                j2 = jv(d_from, "V")
                h2 = f"Reversal of MTM {cat} booked on {pme:%d-%m-%Y}"
                if amt >= 0:
                    add(j2, d_from, mtm, amt, 0, h2, h2, "", cat)
                    add(j2, d_from, fvgl, 0, amt, h2, h2, "", cat)
                else:
                    add(j2, d_from, fvgl, -amt, 0, h2, h2, "", cat)
                    add(j2, d_from, mtm, 0, -amt, h2, h2, "", cat)
        lines.sort(key=lambda l: (l["date"], l["jv"]))
        return lines, workings


# ---------------------------------------------------------------------------------
# 7. EXCEL EXPORT HELPER
# ---------------------------------------------------------------------------------
HDR_FILL = PatternFill("solid", fgColor="1F3A5F")
HDR_FONT = Font(bold=True, color="FFFFFF")


def write_sheet(ws, headers, rows, money_cols=(), date_cols=(), widths=None, title=None):
    r0 = 1
    if title:
        ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=13, color="1F3A5F")
        r0 = 3
    for j, h in enumerate(headers, 1):
        c = ws.cell(row=r0, column=j, value=h)
        c.fill, c.font = HDR_FILL, HDR_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, row in enumerate(rows, r0 + 1):
        for j, v in enumerate(row, 1):
            c = ws.cell(row=i, column=j, value=v)
            if headers[j - 1] in money_cols:
                c.number_format = "#,##0.00"
            if headers[j - 1] in date_cols:
                c.number_format = "DD-MM-YYYY"
    for j, h in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(j)].width = (widths or {}).get(h, max(12, min(45, len(h) + 4)))
    ws.freeze_panes = ws.cell(row=r0 + 1, column=1)


# ---------------------------------------------------------------------------------
# 8. GUI
# ---------------------------------------------------------------------------------
NAVY, TEAL, BG, CARD, MUTED = "#1F3A5F", "#0F766E", "#EEF2F7", "#FFFFFF", "#64748B"
GREEN, RED, AMBER = "#15803D", "#B91C1C", "#B45309"
PALETTE = ["#0F766E", "#1F3A5F", "#F59E0B", "#7C3AED", "#DB2777", "#0284C7", "#65A30D", "#EA580C", "#475569", "#9333EA"]
FONT = "Segoe UI"


def make_tree(parent, cols, height=12):
    """cols: list of (id, heading, width, anchor)."""
    fr = ttk.Frame(parent)
    tv = ttk.Treeview(fr, columns=[c[0] for c in cols], show="headings", height=height)
    for cid, head, w, anc in cols:
        tv.heading(cid, text=head, command=lambda c=cid: sort_tree(tv, c, False))
        tv.column(cid, width=w, anchor=anc, stretch=True)
    vs = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
    hs = ttk.Scrollbar(fr, orient="horizontal", command=tv.xview)
    tv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
    tv.grid(row=0, column=0, sticky="nsew")
    vs.grid(row=0, column=1, sticky="ns")
    hs.grid(row=1, column=0, sticky="ew")
    fr.rowconfigure(0, weight=1)
    fr.columnconfigure(0, weight=1)
    tv.tag_configure("odd", background="#F8FAFC")
    tv.tag_configure("total", background="#DBEAFE", font=(FONT, 9, "bold"))
    tv.tag_configure("sub", background="#E2E8F0", font=(FONT, 9, "bold"))
    tv.tag_configure("loss", foreground=RED)
    tv.tag_configure("gain", foreground=GREEN)
    tv.tag_configure("warn", background="#FEF3C7")
    return fr, tv


def sort_tree(tv, col, reverse):
    data = [(tv.set(k, col), k) for k in tv.get_children("")]

    def key(v):
        s = v[0].replace(",", "").replace("%", "").strip()
        try:
            return (0, float(s))
        except ValueError:
            d = to_date(v[0])
            return (1, d.toordinal()) if d else (2, v[0].lower())
    data.sort(key=key, reverse=reverse)
    for i, (_, k) in enumerate(data):
        tv.move(k, "", i)
    tv.heading(col, command=lambda: sort_tree(tv, col, not reverse))


def fill_tree(tv, rows, tags_fn=None):
    tv.delete(*tv.get_children())
    for i, r in enumerate(rows):
        tags = list(tags_fn(i, r) if tags_fn else [])
        if i % 2 and not tags:
            tags.append("odd")
        tv.insert("", "end", iid=str(i), values=r, tags=tags)


class FormDialog(tk.Toplevel):
    """Generic edit form. fields: list of (key, label, value, options|None)."""

    def __init__(self, parent, title, fields):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=BG)
        self.resizable(False, False)
        self.result = None
        self.vars = {}
        frm = ttk.Frame(self, padding=14)
        frm.pack(fill="both", expand=True)
        for i, (k, lbl, val, opts) in enumerate(fields):
            ttk.Label(frm, text=lbl).grid(row=i, column=0, sticky="w", pady=3, padx=(0, 10))
            v = tk.StringVar(value="" if val is None else str(val))
            w = ttk.Combobox(frm, textvariable=v, values=opts, width=48) if opts else ttk.Entry(frm, textvariable=v, width=51)
            w.grid(row=i, column=1, sticky="w", pady=3)
            self.vars[k] = v
        bf = ttk.Frame(frm)
        bf.grid(row=len(fields), column=0, columnspan=2, pady=(12, 0))
        ttk.Button(bf, text="Save", style="Accent.TButton", command=self.ok).pack(side="left", padx=5)
        ttk.Button(bf, text="Cancel", command=self.destroy).pack(side="left", padx=5)
        self.transient(parent)
        self.grab_set()
        self.wait_window(self)

    def ok(self):
        self.result = {k: v.get().strip() for k, v in self.vars.items()}
        self.destroy()


class NewSecuritiesDialog(tk.Toplevel):
    def __init__(self, parent, items, categories):
        super().__init__(parent)
        self.title("New securities found - confirm category")
        self.configure(bg=BG)
        self.result = None
        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="These ISINs are not in the security master. Confirm the name and category "
                            "(category drives dashboard grouping, GL mapping and tax treatment).",
                  wraplength=760).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        for j, h in enumerate(["ISIN", "Security name", "Category"]):
            ttk.Label(frm, text=h, font=(FONT, 9, "bold")).grid(row=1, column=j, sticky="w")
        self.rows = []
        for i, (isin, name) in enumerate(items, 2):
            ttk.Label(frm, text=isin).grid(row=i, column=0, sticky="w", padx=(0, 8))
            nv = tk.StringVar(value=name)
            cv = tk.StringVar(value=guess_category(isin, name))
            ttk.Entry(frm, textvariable=nv, width=55).grid(row=i, column=1, sticky="w", pady=2)
            ttk.Combobox(frm, textvariable=cv, values=categories, width=24, state="readonly").grid(row=i, column=2, padx=6)
            self.rows.append((isin, nv, cv))
        ttk.Button(frm, text="Confirm & Import", style="Accent.TButton", command=self.ok).grid(
            row=len(items) + 3, column=0, columnspan=3, pady=10)
        self.transient(parent)
        self.grab_set()
        self.wait_window(self)

    def ok(self):
        self.result = {i: (n.get().strip(), c.get()) for i, n, c in self.rows}
        self.destroy()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} - AICA Capstone")
        self.geometry("1440x900")
        self.minsize(1200, 760)
        self.configure(bg=BG)
        try:
            self.state("zoomed")
        except tk.TclError:
            pass
        self.db = DB()
        self.engine = Engine(self.db)
        self.acct = Accounting(self.engine)
        self.preview = []
        self.je_lines, self.je_work = [], []
        self.cg_lines, self.cg_summary = [], []
        self._style()
        self._header()
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(6, 4))
        self.tab_dashboard()
        self.tab_holdings()
        self.tab_transactions()
        self.tab_upload()
        self.tab_prices()
        self.tab_capgains()
        self.tab_erp()
        self.tab_masters()
        self.status = tk.StringVar(value="Ready")
        tk.Label(self, textvariable=self.status, bg=NAVY, fg="white", anchor="w", padx=10,
                 font=(FONT, 9)).pack(fill="x", side="bottom")
        last = self.db.q("SELECT MAX(price_date) m FROM prices")[0]["m"]
        self.val_var.set(dmy(min(from_iso(last), dt.date.today())) if last else dmy(dt.date.today()))
        self.refresh_all()

    # ---------------- look & feel
    def _style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=BG, font=(FONT, 10))
        st.configure("TFrame", background=BG)
        st.configure("Card.TFrame", background=CARD)
        st.configure("TLabel", background=BG)
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", padding=(16, 7), font=(FONT, 10, "bold"), background="#D9E2EC", foreground=NAVY)
        st.map("TNotebook.Tab", background=[("selected", NAVY)], foreground=[("selected", "white")])
        st.configure("Treeview", rowheight=24, font=(FONT, 9), fieldbackground="white")
        st.configure("Treeview.Heading", background=NAVY, foreground="white", font=(FONT, 9, "bold"), relief="flat")
        st.map("Treeview.Heading", background=[("active", TEAL)])
        st.configure("TButton", padding=(10, 5))
        st.configure("Accent.TButton", background=TEAL, foreground="white", font=(FONT, 10, "bold"))
        st.map("Accent.TButton", background=[("active", "#115E59")])
        st.configure("TLabelframe", background=BG)
        st.configure("TLabelframe.Label", background=BG, foreground=NAVY, font=(FONT, 10, "bold"))

    def _header(self):
        h = tk.Frame(self, bg=NAVY, height=64)
        h.pack(fill="x")
        left = tk.Frame(h, bg=NAVY)
        left.pack(side="left", padx=16, pady=8)
        tk.Label(left, text="▣ " + APP_TITLE, bg=NAVY, fg="white", font=(FONT, 17, "bold")).pack(anchor="w")
        self.company_lbl = tk.Label(left, text="", bg=NAVY, fg="#BFDBFE", font=(FONT, 10))
        self.company_lbl.pack(anchor="w")
        right = tk.Frame(h, bg=NAVY)
        right.pack(side="right", padx=16)
        tk.Label(right, text="Valuation date (DD-MM-YYYY)", bg=NAVY, fg="#BFDBFE", font=(FONT, 9)).grid(row=0, column=0, columnspan=6, sticky="w")
        self.val_var = tk.StringVar()
        e = ttk.Entry(right, textvariable=self.val_var, width=13, font=(FONT, 11, "bold"))
        e.grid(row=1, column=0, padx=(0, 4))
        e.bind("<Return>", lambda _e: self.refresh_all())
        ttk.Button(right, text="◀ Month-end", command=lambda: self.step_me(-1)).grid(row=1, column=1, padx=2)
        ttk.Button(right, text="Month-end ▶", command=lambda: self.step_me(1)).grid(row=1, column=2, padx=2)
        ttk.Button(right, text="Today", command=lambda: (self.val_var.set(dmy(dt.date.today())), self.refresh_all())).grid(row=1, column=3, padx=2)
        tk.Label(right, text="  View", bg=NAVY, fg="#BFDBFE").grid(row=1, column=4)
        self.filter_var = tk.StringVar(value="All")
        cb = ttk.Combobox(right, textvariable=self.filter_var, values=["All", "Mutual Funds", "Bonds"], width=12, state="readonly")
        cb.grid(row=1, column=5, padx=4)
        cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_all())
        ttk.Button(right, text="⟳ Refresh", style="Accent.TButton", command=self.refresh_all).grid(row=1, column=6, padx=(6, 0))

    def val_date(self):
        d = to_date(self.val_var.get())
        if not d:
            messagebox.showerror("Valuation date", "Enter a valid date as DD-MM-YYYY")
            return dt.date.today()
        return d

    def step_me(self, k):
        """Jump to previous / next month-end so the valuation can be compared across month-ends."""
        d = self.val_date()
        first = dt.date(d.year, d.month, 1)
        if k < 0:
            t = month_end(add_months(first, -1))
        else:
            t = month_end(add_months(first, 1)) if d == month_end(d) else month_end(d)
        self.val_var.set(dmy(t))
        self.refresh_all()

    def refresh_all(self):
        self.engine.load()
        s = self.engine.settings
        self.company_lbl.config(text=f"{s.get('company_name', '')}  |  Ind AS 109 - FVTPL  |  Data file: {os.path.basename(DB_PATH)}")
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            self.refresh_dashboard()
            self.refresh_holdings()
            self.refresh_txns()
            self.refresh_prices()
            self.refresh_masters()
        finally:
            self.config(cursor="")

    # =========================== DASHBOARD
    def tab_dashboard(self):
        t = ttk.Frame(self.nb)
        self.nb.add(t, text="  Dashboard  ")
        kf = ttk.Frame(t)
        kf.pack(fill="x", pady=(8, 4))
        self.kpi = {}
        specs = [("cost", "BOOK COST"), ("fv", "FAIR VALUE"), ("unreal", "UNREALISED GAIN / (LOSS)"),
                 ("real", "REALISED GAIN - FY TO DATE"), ("acc", "ACCRUED INTEREST (BONDS)"), ("cnt", "HOLDINGS")]
        for i, (k, title) in enumerate(specs):
            c = tk.Frame(kf, bg=CARD, highlightbackground="#CBD5E1", highlightthickness=1)
            c.grid(row=0, column=i, sticky="nsew", padx=5)
            kf.columnconfigure(i, weight=1)
            tk.Frame(c, bg=PALETTE[i % len(PALETTE)], height=4).pack(fill="x")
            tk.Label(c, text=title, bg=CARD, fg=MUTED, font=(FONT, 8, "bold")).pack(anchor="w", padx=12, pady=(8, 0))
            v = tk.Label(c, text="-", bg=CARD, fg=NAVY, font=(FONT, 17, "bold"))
            v.pack(anchor="w", padx=12)
            sub = tk.Label(c, text="", bg=CARD, fg=MUTED, font=(FONT, 9))
            sub.pack(anchor="w", padx=12, pady=(0, 8))
            self.kpi[k] = (v, sub)
        cf = tk.Frame(t, bg=CARD, highlightbackground="#CBD5E1", highlightthickness=1)
        cf.pack(fill="x", padx=5, pady=4)
        self.fig = Figure(figsize=(13, 3.55), dpi=96, facecolor="white")
        self.canvas = FigureCanvasTkAgg(self.fig, master=cf)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        bf = ttk.Frame(t)
        bf.pack(fill="both", expand=True, padx=5, pady=(4, 6))
        lf = ttk.LabelFrame(bf, text="Category-wise Cost & Fair Value", padding=4)
        lf.pack(side="left", fill="both", expand=True, padx=(0, 5))
        fr, self.cat_tv = make_tree(lf, [("cat", "Category", 170, "w"), ("ac", "Asset", 55, "center"),
                                         ("n", "No.", 40, "center"), ("cost", "Book Cost", 125, "e"),
                                         ("fv", "Fair Value", 125, "e"), ("ug", "Unrealised G/(L)", 120, "e"),
                                         ("up", "Unreal. %", 70, "e"), ("acc", "Accrued Int.", 100, "e"),
                                         ("w", "Weight %", 70, "e")], height=8)
        fr.pack(fill="both", expand=True)
        rf = ttk.LabelFrame(bf, text="Top Holdings by Fair Value", padding=4)
        rf.pack(side="left", fill="both", expand=True)
        fr2, self.top_tv = make_tree(rf, [("n", "Security", 230, "w"), ("fv", "Fair Value", 120, "e"),
                                          ("ug", "Unrealised", 110, "e"), ("w", "Wt %", 55, "e")], height=8)
        fr2.pack(fill="both", expand=True)

    def refresh_dashboard(self):
        d, flt = self.val_date(), self.filter_var.get()
        rows, warns = self.engine.valuation(d, flt)
        cats = self.engine.category_summary(rows)
        cost, fv = sum(r["cost"] for r in rows), sum(r["fv"] for r in rows)
        un = fv - cost
        lines, _, _ = self.engine.capital_gains(fy_start(d), d)
        real = sum(l["book_gain"] for l in lines if flt == "All" or
                   (self.engine.cat_info(l["category"])["asset_class"] == ("MF" if flt == "Mutual Funds" else "BOND")))
        acc = sum(r["accrued"] for r in rows)
        k = self.kpi
        k["cost"][0].config(text=fmt_cr(cost))
        k["cost"][1].config(text=f"as on {dmy(d)}")
        k["fv"][0].config(text=fmt_cr(fv))
        k["fv"][1].config(text=f"{flt} | prices on or before {dmy(d)}")
        k["unreal"][0].config(text=fmt_cr(un), fg=GREEN if un >= 0 else RED)
        k["unreal"][1].config(text=f"{(un / cost * 100 if cost else 0):+.2f}% on book cost")
        k["real"][0].config(text=fmt_cr(real), fg=GREEN if real >= 0 else RED)
        k["real"][1].config(text=f"{fy_label(d)} (vs book cost)")
        k["acc"][0].config(text=fmt_cr(acc))
        k["acc"][1].config(text="info only - not in fair value")
        k["cnt"][0].config(text=str(len(rows)))
        k["cnt"][1].config(text=f"{len(cats)} categories | {len(warns)} warnings")
        # tables
        out = []
        tags = []
        for ac, lbl in (("MF", "Mutual Funds"), ("BOND", "Bonds & G-Secs")):
            grp = [c for c in cats if c["asset_class"] == ac]
            if not grp:
                continue
            for c in grp:
                out.append((c["category"], ac, c["n"], fmt(c["cost"]), fmt(c["fv"]), fmt(c["unreal"]),
                            f"{c['unreal_pct']:.2f}", fmt(c["accrued"]), f"{c['weight']:.2f}"))
                tags.append(["loss"] if c["unreal"] < 0 else [])
            gc, gf = sum(c["cost"] for c in grp), sum(c["fv"] for c in grp)
            out.append((f"Sub-total: {lbl}", "", sum(c["n"] for c in grp), fmt(gc), fmt(gf), fmt(gf - gc),
                        f"{((gf - gc) / gc * 100 if gc else 0):.2f}", fmt(sum(c["accrued"] for c in grp)),
                        f"{sum(c['weight'] for c in grp):.2f}"))
            tags.append(["sub"])
        out.append(("TOTAL PORTFOLIO", "", len(rows), fmt(cost), fmt(fv), fmt(un),
                    f"{(un / cost * 100 if cost else 0):.2f}", fmt(acc), "100.00"))
        tags.append(["total"])
        fill_tree(self.cat_tv, out, lambda i, r: tags[i])
        top = sorted(rows, key=lambda r: -r["fv"])[:10]
        fill_tree(self.top_tv, [(r["name"], fmt(r["fv"]), fmt(r["unreal"]), f"{r['weight']:.1f}") for r in top],
                  lambda i, r: ["loss"] if top[i]["unreal"] < 0 else [])
        # charts
        self.fig.clear()
        gs = self.fig.add_gridspec(1, 3, width_ratios=[1.35, 0.95, 1.35], wspace=0.35)
        ax1, ax2, ax3 = (self.fig.add_subplot(gs[0, i]) for i in range(3))
        for ax in (ax1, ax3):
            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(labelsize=8)
        if cats:
            names = [c["category"] for c in cats][::-1]
            cv = [c["cost"] / 1e7 for c in cats][::-1]
            fvv = [c["fv"] / 1e7 for c in cats][::-1]
            y = range(len(names))
            ax1.barh([i + 0.2 for i in y], cv, height=0.38, color="#94A3B8", label="Book cost")
            ax1.barh([i - 0.2 for i in y], fvv, height=0.38, color=TEAL, label="Fair value")
            ax1.set_yticks(list(y))
            ax1.set_yticklabels(names, fontsize=8)
            for i, (a, b) in enumerate(zip(cv, fvv)):
                ax1.text(b, i - 0.2, f" {b:,.2f}", va="center", fontsize=7, color=NAVY)
            ax1.set_xlabel("INR Crore", fontsize=8)
            ax1.legend(fontsize=7, frameon=False, loc="lower right")
            ax1.set_xlim(0, max(cv + fvv) * 1.22)
            vals = [c["fv"] for c in cats]
            wedges, _t, _a = ax2.pie(vals, colors=PALETTE[:len(vals)], startangle=90, autopct=lambda p: f"{p:.0f}%" if p >= 4 else "",
                                     pctdistance=0.78, wedgeprops=dict(width=0.42, edgecolor="white"),
                                     textprops=dict(fontsize=7, color="white", weight="bold"))
            ax2.text(0, 0.08, f"{fv / 1e7:,.2f}", ha="center", fontsize=12, weight="bold", color=NAVY)
            ax2.text(0, -0.18, "INR Cr", ha="center", fontsize=8, color=MUTED)
            ax2.legend(wedges, [c["category"] for c in cats], fontsize=6.5, frameon=False, loc="upper center",
                       bbox_to_anchor=(0.5, 0.02), ncol=2)
        else:
            for ax in (ax1, ax2, ax3):
                ax.axis("off")
            ax2.text(0.5, 0.5, "No holdings as on this date.\nUpload statements in the 'Upload Statements' tab\n"
                               "and NAV/price history in the 'NAV / Prices' tab.", ha="center", va="center",
                     transform=ax2.transAxes, color=MUTED, fontsize=10)
        if cats:
            ax1.set_title("Category-wise Book Cost vs Fair Value", fontsize=10, color=NAVY, weight="bold", loc="left")
            ax2.set_title("Allocation at Fair Value", fontsize=10, color=NAVY, weight="bold")
        tr = self.engine.trend(d, 12, flt) if rows else []
        if tr:
            xs = [p[0].strftime("%b-%y") if p[0] == month_end(p[0]) else p[0].strftime("%d-%b") for p in tr]
            c_ = [p[1] / 1e7 for p in tr]
            f_ = [p[2] / 1e7 for p in tr]
            ax3.plot(xs, f_, color=TEAL, marker="o", ms=4, lw=2, label="Fair value")
            ax3.plot(xs, c_, color="#94A3B8", ls="--", lw=1.6, label="Book cost")
            ax3.fill_between(range(len(xs)), c_, f_, where=[a >= b for a, b in zip(f_, c_)], color=GREEN, alpha=.12, interpolate=True)
            ax3.fill_between(range(len(xs)), c_, f_, where=[a < b for a, b in zip(f_, c_)], color=RED, alpha=.12, interpolate=True)
            ax3.tick_params(axis="x", rotation=45)
            ax3.legend(fontsize=7, frameon=False)
            ax3.set_ylabel("INR Crore", fontsize=8)
            ax3.grid(axis="y", alpha=.25)
            ax3.set_title("Portfolio Trend (month-ends)", fontsize=10, color=NAVY, weight="bold", loc="left")
        self.fig.subplots_adjust(left=0.1, right=0.98, top=0.9, bottom=0.22)
        self.canvas.draw_idle()
        self.status.set(f"Valuation as on {dmy(d)} | {len(rows)} holdings | Fair value {fmt(fv)} | "
                        + (warns[0] if warns else "No warnings"))

    # =========================== HOLDINGS
    def tab_holdings(self):
        t = ttk.Frame(self.nb, padding=6)
        self.nb.add(t, text="  Holdings  ")
        bar = ttk.Frame(t)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Security-wise valuation (FIFO book cost; fair value = units × latest price on/before valuation date)",
                  foreground=NAVY, font=(FONT, 10, "bold")).pack(side="left")
        ttk.Button(bar, text="Export to Excel", command=self.export_holdings).pack(side="right")
        cols = [("isin", "ISIN", 110, "w"), ("name", "Security", 290, "w"), ("cat", "Category", 140, "w"),
                ("units", "Units / Qty", 110, "e"), ("avg", "Avg Cost", 95, "e"), ("cost", "Book Cost", 120, "e"),
                ("px", "Price/NAV", 95, "e"), ("pd", "Price Date", 85, "center"), ("fv", "Fair Value", 120, "e"),
                ("ug", "Unrealised", 110, "e"), ("up", "Unr. %", 60, "e"), ("acc", "Accrued Int.", 95, "e"),
                ("w", "Wt %", 55, "e"), ("tc", "Tax Cost", 115, "e"), ("flag", "Remarks", 130, "w")]
        fr, self.hold_tv = make_tree(t, cols, 25)
        fr.pack(fill="both", expand=True)

    def refresh_holdings(self):
        self.hold_rows, _ = self.engine.valuation(self.val_date(), self.filter_var.get())
        rows = [(r["isin"], r["name"], r["category"], fmt(r["units"], 3), fmt(r["avg_cost"], 4), fmt(r["cost"]),
                 fmt(r["price"], 4), dmy(r["price_date"]), fmt(r["fv"]), fmt(r["unreal"]), f"{r['unreal_pct']:.2f}",
                 fmt(r["accrued"]), f"{r['weight']:.2f}", fmt(r["tax_cost"]), r["flag"]) for r in self.hold_rows]
        fill_tree(self.hold_tv, rows, lambda i, r: (["warn"] if self.hold_rows[i]["flag"] else []) +
                  (["loss"] if self.hold_rows[i]["unreal"] < 0 else []))

    def export_holdings(self):
        d = self.val_date()
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile=f"Holdings_{d:%Y%m%d}.xlsx",
                                         filetypes=[("Excel", "*.xlsx")])
        if not p:
            return
        wb = Workbook()
        ws = wb.active
        ws.title = "Holdings"
        hd = ["ISIN", "Security", "Category", "Asset Class", "Units", "Avg Cost", "Book Cost", "Price", "Price Date",
              "Fair Value", "Unrealised G/(L)", "Unrealised %", "Accrued Interest", "Weight %", "Tax Cost", "Remarks"]
        write_sheet(ws, hd, [(r["isin"], r["name"], r["category"], r["asset_class"], round(r["units"], 3),
                              round(r["avg_cost"], 4), round(r["cost"], 2), r["price"], r["price_date"], round(r["fv"], 2),
                              round(r["unreal"], 2), round(r["unreal_pct"], 2), round(r["accrued"], 2),
                              round(r["weight"], 2), round(r["tax_cost"], 2), r["flag"]) for r in self.hold_rows],
                    money_cols={"Book Cost", "Fair Value", "Unrealised G/(L)", "Accrued Interest", "Tax Cost"},
                    date_cols={"Price Date"}, widths={"Security": 48, "Category": 22},
                    title=f"{self.engine.settings.get('company_name')} - Investment Holdings as on {dmy(d)}")
        ws2 = wb.create_sheet("Category Summary")
        cats = self.engine.category_summary(self.hold_rows)
        write_sheet(ws2, ["Category", "Asset Class", "Measurement", "No.", "Book Cost", "Fair Value", "Unrealised G/(L)",
                          "Unrealised %", "Accrued Interest", "Weight %"],
                    [(c["category"], c["asset_class"], c["measurement"], c["n"], round(c["cost"], 2), round(c["fv"], 2),
                      round(c["unreal"], 2), round(c["unreal_pct"], 2), round(c["accrued"], 2), round(c["weight"], 2)) for c in cats],
                    money_cols={"Book Cost", "Fair Value", "Unrealised G/(L)", "Accrued Interest"},
                    title=f"Category-wise summary as on {dmy(d)}")
        wb.save(p)
        messagebox.showinfo("Export", f"Saved:\n{p}")

    # =========================== TRANSACTIONS
    def tab_transactions(self):
        t = ttk.Frame(self.nb, padding=6)
        self.nb.add(t, text="  Transactions  ")
        bar = ttk.Frame(t)
        bar.pack(fill="x", pady=(0, 6))
        for txt, cmd in [("➕ Add", self.add_txn), ("✎ Edit", self.edit_txn), ("Delete selected", self.del_txn),
                         ("Export to Excel", self.export_txns)]:
            ttk.Button(bar, text=txt, command=cmd).pack(side="left", padx=3)
        ttk.Label(bar, text="   Filter:").pack(side="left")
        self.txn_filter = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.txn_filter, width=30)
        e.pack(side="left", padx=4)
        e.bind("<KeyRelease>", lambda _e: self.refresh_txns())
        self.txn_count = ttk.Label(bar, text="", foreground=MUTED)
        self.txn_count.pack(side="right")
        cols = [("id", "ID", 50, "center"), ("date", "Date", 90, "center"), ("isin", "ISIN", 110, "w"),
                ("name", "Security", 270, "w"), ("type", "Type", 95, "center"), ("units", "Units", 110, "e"),
                ("px", "Price", 95, "e"), ("amt", "Amount", 125, "e"), ("acc", "Accrued", 90, "e"),
                ("chg", "Charges", 80, "e"), ("stt", "STT", 60, "e"), ("tds", "TDS", 80, "e"),
                ("folio", "Folio/A/c", 95, "w"), ("src", "Source", 220, "w")]
        fr, self.txn_tv = make_tree(t, cols, 25)
        fr.pack(fill="both", expand=True)
        self.txn_tv.bind("<Double-1>", lambda _e: self.edit_txn())

    def refresh_txns(self):
        f = self.txn_filter.get().lower() if hasattr(self, "txn_filter") else ""
        e = self.engine
        rows = []
        for t in sorted(e.txns, key=lambda x: (x["txn_date"], x["id"]), reverse=True):
            inc = t["txn_type"] == "INCOME"
            r = (t["id"], dmy(t["d"]), t["isin"], e.name_of(t["isin"]), t["txn_type"], "" if inc else fmt(t["units"], 3),
                 "" if inc else fmt(t["price"], 4), fmt(t["amount"]), fmt(t["accrued"]), fmt(t["charges"]), fmt(t["stt"]),
                 fmt(t["tds"]), t["folio"], t["source"])
            if not f or f in " ".join(str(x).lower() for x in r):
                rows.append(r)
        fill_tree(self.txn_tv, rows, lambda i, r: ["gain"] if r[4] == "INCOME" else (["loss"] if r[4] == "REDEMPTION" else []))
        self.txn_count.config(text=f"{len(rows)} of {len(e.txns)} transactions")

    def _txn_form(self, title, t):
        isins = sorted(self.engine.sec)
        f = FormDialog(self, title, [
            ("txn_date", "Date (DD-MM-YYYY)", dmy(from_iso(t.get("txn_date"))) if t.get("txn_date") else dmy(dt.date.today()), None),
            ("isin", "ISIN", t.get("isin", ""), isins),
            ("txn_type", "Type", t.get("txn_type", "PURCHASE"), TXN_TYPES),
            ("units", "Units / Quantity", t.get("units", ""), None),
            ("price", "NAV / Price per unit", t.get("price", ""), None),
            ("amount", "Amount (units × price; gross income for INCOME)", t.get("amount", ""), None),
            ("accrued", "Accrued interest (bonds)", t.get("accrued", 0), None),
            ("charges", "Charges (stamp duty / brokerage)", t.get("charges", 0), None),
            ("stt", "STT", t.get("stt", 0), None), ("tds", "TDS", t.get("tds", 0), None),
            ("folio", "Folio / Demat a/c", t.get("folio", ""), None),
            ("narration", "Narration", t.get("narration", ""), None)])
        if not f.result:
            return None
        r = f.result
        d = to_date(r["txn_date"])
        if not d or not ISIN_RE.fullmatch(r["isin"].upper()):
            messagebox.showerror("Invalid", "Valid date and 12-character ISIN are required.")
            return None
        out = dict(txn_date=iso(d), isin=r["isin"].upper(), txn_type=r["txn_type"])
        for k in ("units", "price", "amount", "accrued", "charges", "stt", "tds"):
            out[k] = abs(to_num(r[k]) or 0)
        if out["txn_type"] != "INCOME" and not out["amount"] and out["units"] and out["price"]:
            out["amount"] = round(out["units"] * out["price"], 2)
        if out["txn_type"] != "INCOME" and not out["price"] and out["units"]:
            out["price"] = out["amount"] / out["units"]
        out["folio"], out["narration"] = r["folio"], r["narration"]
        if out["isin"] not in self.engine.sec and not self.ensure_securities({out["isin"]: out["isin"]}):
            return None
        return out

    def add_txn(self):
        t = self._txn_form("Add transaction", {})
        if t:
            t["source"] = "Manual entry"
            if not self.db.insert_txn(t):
                messagebox.showwarning("Duplicate", "An identical transaction already exists.")
            self.refresh_all()

    def edit_txn(self):
        sel = self.txn_tv.selection()
        if not sel:
            return
        tid = int(self.txn_tv.set(sel[0], "id"))
        t = next(x for x in self.engine.txns if x["id"] == tid)
        new = self._txn_form(f"Edit transaction #{tid}", t)
        if new:
            self.db.update_txn(tid, new)
            self.refresh_all()

    def del_txn(self):
        sel = self.txn_tv.selection()
        if not sel or not messagebox.askyesno("Delete", f"Delete {len(sel)} transaction(s)?"):
            return
        for s in sel:
            self.db.con.execute("DELETE FROM transactions WHERE id=?", (int(self.txn_tv.set(s, "id")),))
        self.db.con.commit()
        self.refresh_all()

    def export_txns(self):
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="Transactions.xlsx", filetypes=[("Excel", "*.xlsx")])
        if not p:
            return
        wb = Workbook()
        e = self.engine
        write_sheet(wb.active, ["ID", "Date", "ISIN", "Security", "Category", "Type", "Units", "Price", "Amount", "Accrued",
                                "Charges", "STT", "TDS", "Folio", "Source"],
                    [(t["id"], t["d"], t["isin"], e.name_of(t["isin"]), e.cat_of(t["isin"]), t["txn_type"], t["units"],
                      t["price"], t["amount"], t["accrued"], t["charges"], t["stt"], t["tds"], t["folio"], t["source"])
                     for t in e.txns], money_cols={"Amount", "Accrued", "Charges", "TDS"}, date_cols={"Date"},
                    widths={"Security": 45, "Source": 36}, title="Investment transaction register")
        wb.save(p)
        messagebox.showinfo("Export", f"Saved:\n{p}")

    # =========================== UPLOAD
    def tab_upload(self):
        t = ttk.Frame(self.nb, padding=6)
        self.nb.add(t, text="  Upload Statements  ")
        info = ttk.LabelFrame(t, text="Upload Mutual Fund (CAS / RTA) and Demat statements - PDF, Excel (.xlsx) or CSV", padding=8)
        info.pack(fill="x")
        ttk.Label(info, text="1) Select one or more files  2) Review the parsed rows (double-click to correct)  "
                             "3) Import. Duplicates are skipped automatically. NAVs found in statements are saved as prices.",
                  foreground=MUTED).pack(anchor="w")
        bar = ttk.Frame(info)
        bar.pack(fill="x", pady=(6, 0))
        ttk.Button(bar, text="Select statement files...", style="Accent.TButton", command=self.select_files).pack(side="left", padx=3)
        ttk.Button(bar, text="✎ Edit selected row", command=self.edit_preview).pack(side="left", padx=3)
        ttk.Button(bar, text="Remove selected", command=self.remove_preview).pack(side="left", padx=3)
        ttk.Button(bar, text="Clear", command=lambda: (self.preview.clear(), self.render_preview())).pack(side="left", padx=3)
        ttk.Button(bar, text="✔ Import into portfolio", style="Accent.TButton", command=self.import_preview).pack(side="right", padx=3)
        self.prev_lbl = ttk.Label(bar, text="", foreground=NAVY)
        self.prev_lbl.pack(side="right", padx=10)
        cols = [("st", "Status", 110, "w"), ("date", "Date", 90, "center"), ("isin", "ISIN", 110, "w"),
                ("name", "Security (from statement)", 260, "w"), ("raw", "Description", 160, "w"), ("type", "Type", 95, "center"),
                ("units", "Units", 105, "e"), ("px", "Price", 95, "e"), ("amt", "Amount", 120, "e"),
                ("acc", "Accrued", 85, "e"), ("chg", "Charges", 75, "e"), ("stt", "STT", 55, "e"), ("tds", "TDS", 75, "e"),
                ("src", "File", 210, "w")]
        fr, self.prev_tv = make_tree(t, cols, 16)
        fr.pack(fill="both", expand=True, pady=6)
        self.prev_tv.bind("<Double-1>", lambda _e: self.edit_preview())
        lf = ttk.LabelFrame(t, text="Parser log", padding=4)
        lf.pack(fill="x")
        self.log = tk.Text(lf, height=6, font=("Consolas", 9), bg="#0F172A", fg="#E2E8F0", relief="flat")
        self.log.pack(fill="x")

    def logmsg(self, m):
        self.log.insert("end", m + "\n")
        self.log.see("end")

    def select_files(self):
        paths = filedialog.askopenfilenames(title="Select MF / Demat statements",
                                            filetypes=[("Statements", "*.pdf *.xlsx *.xls *.csv"), ("All files", "*.*")])
        for p in paths:
            pwd = None
            for _attempt in range(3):
                try:
                    txns, prices, msgs = parse_statement(p, pwd)
                    for m in msgs:
                        self.logmsg(m)
                    self.preview.extend(txns)
                    self.preview_prices = getattr(self, "preview_prices", []) + prices
                    break
                except NeedPassword:
                    pwd = simpledialog.askstring("Password", f"{os.path.basename(p)} is password protected.\n"
                                                 "(CAS password is usually the PAN in capitals)", show="*")
                    if pwd is None:
                        break
                except Exception as ex:
                    self.logmsg(f"ERROR {os.path.basename(p)}: {ex}")
                    break
        self.render_preview()

    def render_preview(self):
        rows = [(t["status"], dmy(from_iso(t["txn_date"])) if t["txn_date"] else "", t["isin"], t["name"], t["raw_type"],
                 t["txn_type"] or "?", fmt(t["units"], 3) if t["units"] else "",
                 fmt(t["price"], 4) if t["price"] else "", fmt(t["amount"]) if t["amount"] else "", fmt(t["accrued"]),
                 fmt(t["charges"]), fmt(t["stt"]), fmt(t["tds"]), t["source"]) for t in self.preview]
        fill_tree(self.prev_tv, rows, lambda i, r: ["warn"] if r[0] != "OK" else [])
        ok = sum(1 for t in self.preview if t["status"] == "OK")
        self.prev_lbl.config(text=f"{len(self.preview)} rows parsed | {ok} ready | {len(self.preview) - ok} need attention")

    def edit_preview(self):
        sel = self.prev_tv.selection()
        if not sel:
            return
        i = int(sel[0])
        t = self.preview[i]
        f = FormDialog(self, "Correct parsed row", [
            ("txn_date", "Date (DD-MM-YYYY)", dmy(from_iso(t["txn_date"])) if t["txn_date"] else "", None),
            ("isin", "ISIN", t["isin"], None), ("name", "Security name", t["name"], None),
            ("txn_type", "Type", t["txn_type"] or "", TXN_TYPES), ("units", "Units", t["units"], None),
            ("price", "Price", t["price"], None), ("amount", "Amount", t["amount"], None),
            ("accrued", "Accrued interest", t["accrued"], None), ("charges", "Charges", t["charges"], None),
            ("stt", "STT", t["stt"], None), ("tds", "TDS", t["tds"], None)])
        if f.result:
            r = f.result
            t["txn_date"] = iso(to_date(r["txn_date"]))
            t["isin"], t["name"], t["txn_type"] = r["isin"].upper(), r["name"], r["txn_type"]
            for k in ("units", "price", "amount", "accrued", "charges", "stt", "tds"):
                t[k] = abs(to_num(r[k]) or 0)
            if t["txn_type"] != "INCOME" and t["units"] and t["price"] and not t["amount"]:
                t["amount"] = round(t["units"] * t["price"], 2)
            t["status"] = validate_txn(t)
            self.render_preview()

    def remove_preview(self):
        for i in sorted((int(s) for s in self.prev_tv.selection()), reverse=True):
            self.preview.pop(i)
        self.render_preview()

    def ensure_securities(self, isin_names):
        new = [(i, n) for i, n in isin_names.items() if i not in self.engine.sec]
        if not new:
            return True
        dlg = NewSecuritiesDialog(self, new, list(self.engine.cats))
        if not dlg.result:
            return False
        for isin, (name, cat) in dlg.result.items():
            s = dict(isin=isin, name=name, category=cat, listed="Y")
            if self.engine.cat_info(cat)["asset_class"] == "BOND":
                s["coupon_rate"] = parse_coupon_from_name(name)
                s["face_value"] = 100 if isin.startswith("IN0") else None
            self.db.upsert_security(s)
        self.engine.load()
        return True

    def import_preview(self):
        good = [t for t in self.preview if t["status"] == "OK"]
        if not good:
            messagebox.showinfo("Import", "Nothing ready to import.")
            return
        names = {}
        for t in good:
            names.setdefault(t["isin"], t["name"] or t["isin"])
        if not self.ensure_securities(names):
            return
        ins = dup = 0
        for t in good:
            if self.db.insert_txn(t):
                ins += 1
            else:
                dup += 1
        pr = [p for p in getattr(self, "preview_prices", []) if p[2]]
        self.db.add_prices(pr, "Statement", replace=False)
        for src in sorted({t["source"] for t in good}):
            self.db.x("INSERT INTO uploads(file_name,file_type,uploaded_at,rows_imported,rows_skipped) VALUES(?,?,?,?,?)",
                      (src, os.path.splitext(src)[1], dt.datetime.now().isoformat(timespec="seconds"),
                       sum(1 for t in good if t["source"] == src), 0))
        skipped = len(self.preview) - len(good)
        self.logmsg(f"IMPORTED {ins} | duplicates skipped {dup} | rows needing attention left out {skipped} | "
                    f"{len(pr)} statement NAV/price points saved")
        self.preview = [t for t in self.preview if t["status"] != "OK"]
        self.preview_prices = []
        self.render_preview()
        self.refresh_all()
        messagebox.showinfo("Import complete", f"Imported: {ins}\nDuplicates skipped: {dup}\nLeft for correction: {skipped}")

    # =========================== PRICES
    def tab_prices(self):
        t = ttk.Frame(self.nb, padding=6)
        self.nb.add(t, text="  NAV / Prices  ")
        bar = ttk.Frame(t)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="Import price file (CSV/Excel)", style="Accent.TButton", command=self.import_prices).pack(side="left", padx=3)
        ttk.Button(bar, text="➕ Add / update price", command=self.add_price).pack(side="left", padx=3)
        ttk.Button(bar, text="Fetch latest NAV from AMFI", command=self.fetch_amfi).pack(side="left", padx=3)
        ttk.Button(bar, text="Delete selected", command=self.del_price).pack(side="left", padx=3)
        ttk.Label(bar, text="   Security:").pack(side="left")
        self.px_isin = tk.StringVar(value="(latest per security)")
        self.px_cb = ttk.Combobox(bar, textvariable=self.px_isin, width=60, state="readonly")
        self.px_cb.pack(side="left", padx=4)
        self.px_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_prices())
        ttk.Label(t, text="Price file format: columns ISIN, Date, NAV/Price (one row per security per date). "
                          "Valuation uses the latest price on or before the valuation date.", foreground=MUTED).pack(anchor="w")
        fr, self.px_tv = make_tree(t, [("isin", "ISIN", 120, "w"), ("name", "Security", 360, "w"),
                                       ("date", "Price Date", 110, "center"), ("px", "NAV / Price", 130, "e"),
                                       ("src", "Source", 160, "w"), ("n", "Points held", 100, "e")], 24)
        fr.pack(fill="both", expand=True, pady=4)

    def refresh_prices(self):
        e = self.engine
        opts = ["(latest per security)"] + [f"{i} | {e.name_of(i)}" for i in sorted(e.prices)]
        self.px_cb.config(values=opts)
        sel = self.px_isin.get()
        if sel.startswith("(") or "|" not in sel:
            rows = self.db.q("""SELECT p.isin, p.price_date, p.price, p.source, c.n FROM prices p JOIN
                                (SELECT isin, MAX(price_date) m, COUNT(*) n FROM prices GROUP BY isin) c
                                ON p.isin=c.isin AND p.price_date=c.m ORDER BY p.isin""")
        else:
            isin = sel.split("|")[0].strip()
            rows = self.db.q("SELECT isin, price_date, price, source, '' n FROM prices WHERE isin=? ORDER BY price_date DESC", (isin,))
        fill_tree(self.px_tv, [(r["isin"], e.name_of(r["isin"]), dmy(from_iso(r["price_date"])), fmt(r["price"], 4),
                                r["source"], r["n"]) for r in rows])

    def import_prices(self):
        paths = filedialog.askopenfilenames(filetypes=[("Price files", "*.csv *.xlsx *.xls"), ("All", "*.*")])
        n = 0
        for p in paths:
            try:
                rows = parse_price_file(p)
                self.db.add_prices(rows, os.path.basename(p), replace=True)
                n += len(rows)
            except Exception as ex:
                messagebox.showerror("Price import", f"{os.path.basename(p)}: {ex}")
        if paths:
            messagebox.showinfo("Price import", f"{n:,} price points imported.")
            self.refresh_all()

    def add_price(self):
        f = FormDialog(self, "Add / update price", [("isin", "ISIN", "", sorted(self.engine.sec)),
                                                     ("date", "Date (DD-MM-YYYY)", self.val_var.get(), None),
                                                     ("price", "NAV / Price", "", None)])
        if f.result:
            d, p = to_date(f.result["date"]), to_num(f.result["price"])
            if d and p:
                self.db.add_prices([(f.result["isin"].upper(), iso(d), p)], "Manual", replace=True)
                self.refresh_all()

    def del_price(self):
        sel = self.px_tv.selection()
        if sel and messagebox.askyesno("Delete", f"Delete {len(sel)} price point(s)?"):
            for s in sel:
                v = self.px_tv.item(s, "values")
                self.db.con.execute("DELETE FROM prices WHERE isin=? AND price_date=?", (v[0], iso(to_date(v[2]))))
            self.db.con.commit()
            self.refresh_all()

    def fetch_amfi(self):
        """Download today's NAV file published by AMFI and update prices for MF ISINs held."""
        url = "https://www.amfiindia.com/spages/NAVAll.txt"
        self.config(cursor="watch")
        self.update()
        try:
            data = urllib.request.urlopen(url, timeout=40).read().decode("utf-8", "ignore")
        except Exception as ex:
            self.config(cursor="")
            messagebox.showerror("AMFI", f"Could not download NAV file:\n{ex}")
            return
        self.config(cursor="")
        wanted = {i for i in self.engine.sec if i.startswith("INF")}
        rows = []
        for ln in data.splitlines():
            parts = ln.split(";")
            if len(parts) < 6:
                continue
            d, nav = to_date(parts[5]), to_num(parts[4])
            for i in (parts[1].strip(), parts[2].strip()):
                if i in wanted and d and nav:
                    rows.append((i, iso(d), nav))
        self.db.add_prices(rows, "AMFI", replace=True)
        messagebox.showinfo("AMFI", f"{len(rows)} NAVs updated for {len(wanted)} MF ISINs in master.\n"
                                    "(Fictitious sample ISINs will not be found on AMFI.)")
        self.refresh_all()

    # =========================== CAPITAL GAINS
    def tab_capgains(self):
        t = ttk.Frame(self.nb, padding=6)
        self.nb.add(t, text="  Capital Gains  ")
        bar = ttk.Frame(t)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="Period from").pack(side="left")
        self.cg_from = tk.StringVar(value=dmy(fy_start(dt.date.today())))
        self.cg_to = tk.StringVar(value=dmy(dt.date.today()))
        ttk.Entry(bar, textvariable=self.cg_from, width=12).pack(side="left", padx=4)
        ttk.Label(bar, text="to").pack(side="left")
        ttk.Entry(bar, textvariable=self.cg_to, width=12).pack(side="left", padx=4)
        ttk.Label(bar, text="  Quick FY:").pack(side="left")
        y0 = fy_start(dt.date.today()).year
        self.cg_fy = ttk.Combobox(bar, values=[f"FY {y}-{str(y + 1)[2:]}" for y in range(y0, y0 - 6, -1)], width=11, state="readonly")
        self.cg_fy.pack(side="left", padx=4)
        self.cg_fy.bind("<<ComboboxSelected>>", self._cg_pick_fy)
        ttk.Button(bar, text="Compute (FIFO)", style="Accent.TButton", command=self.compute_cg).pack(side="left", padx=8)
        ttk.Button(bar, text="Export to Excel", command=self.export_cg).pack(side="left")
        lf = ttk.LabelFrame(t, text="Summary by tax bucket (estimated tax incl. surcharge & cess as per Settings)", padding=4)
        lf.pack(fill="x")
        fr, self.cgs_tv = make_tree(lf, [("fy", "FY", 80, "center"), ("tt", "Tax Type", 110, "w"), ("term", "Term", 60, "center"),
                                         ("n", "Lots", 50, "e"), ("cons", "Sale Consideration", 140, "e"), ("cost", "Cost of Acquisition", 140, "e"),
                                         ("gain", "Gain / (Loss)", 125, "e"), ("ex", "Exemption", 100, "e"), ("taxable", "Taxable", 120, "e"),
                                         ("rate", "Base %", 60, "e"), ("eff", "Eff. %", 65, "e"), ("tax", "Est. Tax", 115, "e")], 7)
        fr.pack(fill="x")
        lf2 = ttk.LabelFrame(t, text="Lot-wise detail (FIFO)", padding=4)
        lf2.pack(fill="both", expand=True, pady=(6, 0))
        fr2, self.cgd_tv = make_tree(lf2, [("sd", "Sale Date", 85, "center"), ("isin", "ISIN", 105, "w"), ("name", "Security", 230, "w"),
                                           ("bd", "Purchase Date", 90, "center"), ("units", "Units", 100, "e"),
                                           ("cons", "Consideration", 115, "e"), ("cost", "Tax Cost", 115, "e"), ("gain", "Tax Gain", 105, "e"),
                                           ("bg", "Book Gain", 105, "e"), ("days", "Days", 55, "e"), ("term", "Term", 55, "center"),
                                           ("rate", "Base %", 55, "e"), ("note", "Rule applied", 380, "w")], 14)
        fr2.pack(fill="both", expand=True)
        ttk.Label(t, text="Note: Estimate only. Loss set-off across buckets, indexation (pre-23-Jul-2024 sales), grandfathering "
                          "(31-Jan-2018) and Income-tax Act 2025 section mapping are outside scope - verify with tax advisor.",
                  foreground=AMBER).pack(anchor="w", pady=(4, 0))

    def _cg_pick_fy(self, _e=None):
        y = int(self.cg_fy.get()[3:7])
        self.cg_from.set(f"01-04-{y}")
        self.cg_to.set(f"31-03-{y + 1}")
        self.compute_cg()

    def compute_cg(self):
        a, b = to_date(self.cg_from.get()), to_date(self.cg_to.get())
        if not a or not b:
            messagebox.showerror("Dates", "Enter valid dates")
            return
        self.cg_lines, self.cg_summary, warns = self.engine.capital_gains(a, b)
        fill_tree(self.cgs_tv, [(s["fy"], s["tax_type"], s["term"], s["n"], fmt(s["consideration"]), fmt(s["cost"]),
                                 fmt(s["gain"]), fmt(s["exemption"]), fmt(s["taxable"]), f"{s['base_rate']:.2f}",
                                 f"{s['eff_rate']:.3f}", fmt(s["tax"])) for s in self.cg_summary] +
                  [("TOTAL", "", "", sum(s["n"] for s in self.cg_summary), fmt(sum(s["consideration"] for s in self.cg_summary)),
                    fmt(sum(s["cost"] for s in self.cg_summary)), fmt(sum(s["gain"] for s in self.cg_summary)),
                    fmt(sum(s["exemption"] for s in self.cg_summary)), fmt(sum(s["taxable"] for s in self.cg_summary)), "", "",
                    fmt(sum(s["tax"] for s in self.cg_summary)))],
                  lambda i, r: ["total"] if r[0] == "TOTAL" else [])
        fill_tree(self.cgd_tv, [(dmy(l["sale_date"]), l["isin"], l["name"], dmy(l["buy_date"]), fmt(l["units"], 3),
                                 fmt(l["consideration"]), fmt(l["tax_cost"]), fmt(l["gain"]), fmt(l["book_gain"]), l["days"],
                                 l["term"], f"{l['base_rate']:.2f}", l["note"]) for l in self.cg_lines],
                  lambda i, r: (["warn"] if self.cg_lines[i]["missing"] else []) + (["loss"] if self.cg_lines[i]["gain"] < 0 else []))
        self.status.set(f"Capital gains {dmy(a)} to {dmy(b)}: {len(self.cg_lines)} lots | " + (warns[0] if warns else "no warnings"))

    def export_cg(self):
        if not self.cg_lines:
            self.compute_cg()
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="Capital_Gains.xlsx", filetypes=[("Excel", "*.xlsx")])
        if not p:
            return
        wb = Workbook()
        write_sheet(wb.active, ["FY", "Tax Type", "Term", "Lots", "Sale Consideration", "Cost of Acquisition", "Gain/(Loss)",
                                "Exemption", "Taxable", "Base Rate %", "Effective Rate %", "Estimated Tax"],
                    [(s["fy"], s["tax_type"], s["term"], s["n"], round(s["consideration"], 2), round(s["cost"], 2),
                      round(s["gain"], 2), round(s["exemption"], 2), round(s["taxable"], 2), s["base_rate"],
                      round(s["eff_rate"], 3), round(s["tax"], 2)) for s in self.cg_summary],
                    money_cols={"Sale Consideration", "Cost of Acquisition", "Gain/(Loss)", "Exemption", "Taxable", "Estimated Tax"},
                    title=f"Capital gains summary {self.cg_from.get()} to {self.cg_to.get()}")
        wb.active.title = "Summary"
        ws = wb.create_sheet("Lot-wise FIFO")
        write_sheet(ws, ["Sale Date", "ISIN", "Security", "Category", "Tax Type", "Purchase Date", "Units", "Sale Consideration",
                         "Tax Cost", "Capital Gain", "Book Cost", "Book Gain (P&L)", "Holding Days", "Term", "Base Rate %",
                         "Rule Applied"],
                    [(l["sale_date"], l["isin"], l["name"], l["category"], l["tax_type"], l["buy_date"], round(l["units"], 3),
                      round(l["consideration"], 2), round(l["tax_cost"], 2), round(l["gain"], 2), round(l["book_cost"], 2),
                      round(l["book_gain"], 2), l["days"], l["term"], l["base_rate"], l["note"]) for l in self.cg_lines],
                    money_cols={"Sale Consideration", "Tax Cost", "Capital Gain", "Book Cost", "Book Gain (P&L)"},
                    date_cols={"Sale Date", "Purchase Date"}, widths={"Security": 42, "Rule Applied": 70})
        wb.save(p)
        messagebox.showinfo("Export", f"Saved:\n{p}")

    # =========================== ERP JOURNAL
    def tab_erp(self):
        t = ttk.Frame(self.nb, padding=6)
        self.nb.add(t, text="  ERP Journal  ")
        bar = ttk.Frame(t)
        bar.pack(fill="x")
        today = dt.date.today()
        pm = month_end(add_months(dt.date(today.year, today.month, 1), -1))
        self.je_from = tk.StringVar(value=dmy(dt.date(pm.year, pm.month, 1)))
        self.je_to = tk.StringVar(value=dmy(pm))
        ttk.Label(bar, text="Posting period from").pack(side="left")
        ttk.Entry(bar, textvariable=self.je_from, width=12).pack(side="left", padx=4)
        ttk.Label(bar, text="to").pack(side="left")
        ttk.Entry(bar, textvariable=self.je_to, width=12).pack(side="left", padx=4)
        self.je_txn = tk.BooleanVar(value=True)
        self.je_mtm = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Daily transaction JEs", variable=self.je_txn).pack(side="left", padx=6)
        ttk.Checkbutton(bar, text="Month-end MTM JEs", variable=self.je_mtm).pack(side="left", padx=6)
        ttk.Label(bar, text="MTM method").pack(side="left", padx=(8, 2))
        self.je_method = tk.StringVar(value=self.engine.settings.get("mtm_method", "Incremental"))
        ttk.Combobox(bar, textvariable=self.je_method, values=["Incremental", "Reversal"], width=11, state="readonly").pack(side="left")
        ttk.Button(bar, text="Generate", style="Accent.TButton", command=self.gen_je).pack(side="left", padx=8)
        ttk.Button(bar, text="Export Excel", command=lambda: self.export_je("xlsx")).pack(side="left", padx=3)
        ttk.Button(bar, text="Export CSV", command=lambda: self.export_je("csv")).pack(side="left", padx=3)
        ttk.Label(t, text="Incremental: month-end entry = cumulative unrealised (FV - book cost) at month-end less previous "
                          "month-end.  Reversal: full MTM booked at month-end and reversed on the 1st of next month.",
                  foreground=MUTED).pack(anchor="w", pady=4)
        fr, self.je_tv = make_tree(t, [("jv", "JV No", 125, "w"), ("date", "Posting Date", 90, "center"), ("gl", "GL", 70, "center"),
                                       ("gln", "GL Description", 260, "w"), ("dr", "Debit", 125, "e"), ("cr", "Credit", 125, "e"),
                                       ("isin", "Ref ISIN", 105, "w"), ("cat", "Category", 140, "w"), ("narr", "Line Narration", 300, "w"),
                                       ("hdr", "Header Text", 380, "w")], 24)
        fr.pack(fill="both", expand=True)
        self.je_tot = ttk.Label(t, text="", font=(FONT, 10, "bold"), foreground=NAVY)
        self.je_tot.pack(anchor="e", pady=4)

    def gen_je(self):
        a, b = to_date(self.je_from.get()), to_date(self.je_to.get())
        if not a or not b or a > b:
            messagebox.showerror("Dates", "Enter a valid period")
            return
        self.je_lines, self.je_work = self.acct.generate(a, b, self.je_txn.get(), self.je_mtm.get(), self.je_method.get())
        out, tags, grp, prev = [], [], -1, None
        for l in self.je_lines:
            if l["jv"] != prev:
                grp, prev = grp + 1, l["jv"]
            out.append((l["jv"], dmy(l["date"]), l["gl"], l["gl_name"], fmt(l["debit"]) if l["debit"] else "",
                        fmt(l["credit"]) if l["credit"] else "", l["isin"], l["category"], l["narration"], l["header"]))
            tags.append(["odd"] if grp % 2 else [])
        fill_tree(self.je_tv, out, lambda i, r: tags[i])
        dr, cr = sum(l["debit"] for l in self.je_lines), sum(l["credit"] for l in self.je_lines)
        unbal = [j for j, g in self._jv_groups().items() if abs(g) > 0.01]
        self.je_tot.config(text=f"{len({l['jv'] for l in self.je_lines})} journals | Total Debit {fmt(dr)} | Total Credit {fmt(cr)} | "
                                + ("✔ All journals balanced" if not unbal else f"✖ Unbalanced: {', '.join(unbal[:5])}"),
                           foreground=GREEN if not unbal else RED)

    def _jv_groups(self):
        g = defaultdict(float)
        for l in self.je_lines:
            g[l["jv"]] += l["debit"] - l["credit"]
        return g

    def export_je(self, kind):
        if not self.je_lines:
            self.gen_je()
        if not self.je_lines:
            return
        s = self.engine.settings
        a, b = to_date(self.je_from.get()), to_date(self.je_to.get())
        p = filedialog.asksaveasfilename(defaultextension="." + kind, initialfile=f"ERP_Journal_{a:%Y%m%d}_{b:%Y%m%d}.{kind}",
                                         filetypes=[("Excel" if kind == "xlsx" else "CSV", "*." + kind)])
        if not p:
            return
        hd = ["JV No", "Posting Date", "Document Date", "Doc Type", "GL Account", "GL Description", "Debit (INR)", "Credit (INR)",
              "Currency", "Cost Center", "Reference (ISIN)", "Category", "Line Narration", "Header Text"]
        rows = [(l["jv"], l["date"], l["date"], s.get("doc_type", "SA"), l["gl"], l["gl_name"], l["debit"], l["credit"], "INR",
                 s.get("cost_center", ""), l["isin"], l["category"], l["narration"], l["header"][:120]) for l in self.je_lines]
        if kind == "csv":
            with open(p, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(hd)
                for r in rows:
                    w.writerow([dmy(x) if isinstance(x, dt.date) else (f"{x:.2f}" if isinstance(x, float) else x) for x in r])
        else:
            wb = Workbook()
            ws = wb.active
            ws.title = "ERP_Upload"
            write_sheet(ws, hd, rows, money_cols={"Debit (INR)", "Credit (INR)"}, date_cols={"Posting Date", "Document Date"},
                        widths={"GL Description": 40, "Line Narration": 45, "Header Text": 60, "JV No": 16})
            ws2 = wb.create_sheet("MTM_Workings")
            write_sheet(ws2, ["Month End", "ISIN", "Security", "Category", "Units", "Book Cost", "Price", "Price Date",
                              "Fair Value", "Cum. Unrealised (this ME)", "Cum. Unrealised (prev ME)", "MTM Movement"],
                        [(w["month_end"], w["isin"], w["name"], w["category"], round(w["units"], 3), round(w["cost"], 2),
                          w["price"], w["price_date"], round(w["fv"], 2), round(w["cum_unreal"], 2), round(w["prev_unreal"], 2),
                          round(w["movement"], 2)) for w in self.je_work],
                        money_cols={"Book Cost", "Fair Value", "Cum. Unrealised (this ME)", "Cum. Unrealised (prev ME)", "MTM Movement"},
                        date_cols={"Month End", "Price Date"}, widths={"Security": 42})
            ws3 = wb.create_sheet("JV_Control")
            g = self._jv_groups()
            first = {}
            for l in self.je_lines:
                first.setdefault(l["jv"], l)
            write_sheet(ws3, ["JV No", "Posting Date", "Header Text", "Total Debit", "Total Credit", "Difference"],
                        [(j, first[j]["date"], first[j]["header"],
                          round(sum(l["debit"] for l in self.je_lines if l["jv"] == j), 2),
                          round(sum(l["credit"] for l in self.je_lines if l["jv"] == j), 2), round(g[j], 2)) for j in first],
                        money_cols={"Total Debit", "Total Credit", "Difference"}, date_cols={"Posting Date"}, widths={"Header Text": 70})
            wb.save(p)
        messagebox.showinfo("Export", f"Saved {len(rows)} lines:\n{p}")

    # =========================== MASTERS & SETTINGS
    def tab_masters(self):
        t = ttk.Frame(self.nb, padding=6)
        self.nb.add(t, text="  Masters & Settings  ")
        nb = ttk.Notebook(t)
        nb.pack(fill="both", expand=True)
        # securities
        s = ttk.Frame(nb, padding=6)
        nb.add(s, text="Security Master")
        bar = ttk.Frame(s)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="Import security master (CSV/Excel)", command=self.import_master).pack(side="left", padx=3)
        ttk.Button(bar, text="➕ Add", command=lambda: self.edit_security(None)).pack(side="left", padx=3)
        ttk.Button(bar, text="✎ Edit selected", command=lambda: self.edit_security(self.sec_tv.selection())).pack(side="left", padx=3)
        ttk.Label(bar, text="Bond coupon, frequency and maturity drive the accrued-interest calculation.", foreground=MUTED).pack(side="left", padx=10)
        fr, self.sec_tv = make_tree(s, [("isin", "ISIN", 115, "w"), ("name", "Security name", 380, "w"), ("cat", "Category", 170, "w"),
                                        ("face", "Face Value", 100, "e"), ("cpn", "Coupon %", 80, "e"), ("freq", "Freq/yr", 60, "e"),
                                        ("mat", "Maturity", 95, "center"), ("lst", "Listed", 55, "center")], 22)
        fr.pack(fill="both", expand=True)
        self.sec_tv.bind("<Double-1>", lambda _e: self.edit_security(self.sec_tv.selection()))
        # categories
        c = ttk.Frame(nb, padding=6)
        nb.add(c, text="Categories & GL Mapping")
        bar2 = ttk.Frame(c)
        bar2.pack(fill="x", pady=(0, 6))
        ttk.Button(bar2, text="➕ Add category", command=lambda: self.edit_category(None)).pack(side="left", padx=3)
        ttk.Button(bar2, text="✎ Edit selected", command=lambda: self.edit_category(self.cat2_tv.selection())).pack(side="left", padx=3)
        ttk.Label(bar2, text="Tax type drives capital-gains rules; measurement FVTPL generates month-end MTM entries.",
                  foreground=MUTED).pack(side="left", padx=10)
        fr, self.cat2_tv = make_tree(c, [("name", "Category", 170, "w"), ("ac", "Asset Class", 80, "center"),
                                         ("tt", "Tax Type", 120, "w"), ("ms", "Measurement", 120, "w"),
                                         ("ig", "Investment GL", 90, "center"), ("ign", "Investment GL Name", 240, "w"),
                                         ("fg", "FV Adj GL", 90, "center"), ("fgn", "FV Adj GL Name", 260, "w")], 14)
        fr.pack(fill="both", expand=True)
        self.cat2_tv.bind("<Double-1>", lambda _e: self.edit_category(self.cat2_tv.selection()))
        # settings
        g = ttk.Frame(nb, padding=6)
        nb.add(g, text="Settings (GL, Tax, Company)")
        bar3 = ttk.Frame(g)
        bar3.pack(fill="x", pady=(0, 6))
        ttk.Button(bar3, text="✎ Edit selected", command=self.edit_setting).pack(side="left", padx=3)
        ttk.Button(bar3, text="⚠ Reset database (delete all data)", command=self.reset_db).pack(side="right", padx=3)
        fr, self.set_tv = make_tree(g, [("k", "Key", 200, "w"), ("lbl", "Description", 480, "w"), ("v", "Value", 380, "w")], 22)
        fr.pack(fill="both", expand=True)
        self.set_tv.bind("<Double-1>", lambda _e: self.edit_setting())

    def refresh_masters(self):
        e = self.engine
        secs = sorted(e.sec.values(), key=lambda s: (s.get("category") or "", s["name"] or ""))
        fill_tree(self.sec_tv, [(s["isin"], s["name"], s["category"], fmt(s["face_value"]) if s["face_value"] else "",
                                 s["coupon_rate"] or "", s["coupon_freq"] or "", dmy(from_iso(s["maturity_date"])) if s["maturity_date"] else "",
                                 s["listed"]) for s in secs])
        fill_tree(self.cat2_tv, [(c["name"], c["asset_class"], c["tax_type"], c["measurement"], c["inv_gl"], c["inv_gl_name"],
                                  c["fv_gl"], c["fv_gl_name"]) for c in e.cats.values()])
        fill_tree(self.set_tv, [(k, SETTING_LABELS.get(k, k.replace("_", " ").title()), v) for k, v in e.settings.items()])

    def import_master(self):
        p = filedialog.askopenfilename(filetypes=[("CSV/Excel", "*.csv *.xlsx"), ("All", "*.*")])
        if not p:
            return
        try:
            rows = parse_security_master(p)
        except Exception as ex:
            messagebox.showerror("Import", str(ex))
            return
        for r in rows:
            old = self.engine.sec.get(r["isin"], {})
            if not r["category"] or r["category"] not in self.engine.cats:
                r["category"] = old.get("category") or guess_category(r["isin"], r["name"])
            self.db.upsert_security(r)
        messagebox.showinfo("Import", f"{len(rows)} securities updated.")
        self.refresh_all()

    def edit_security(self, sel):
        s = self.engine.sec.get(self.sec_tv.set(sel[0], "isin")) if sel else {}
        f = FormDialog(self, "Security master", [
            ("isin", "ISIN", s.get("isin", ""), None), ("name", "Name", s.get("name", ""), None),
            ("category", "Category", s.get("category", ""), list(self.engine.cats)),
            ("face_value", "Face value per unit (bonds)", s.get("face_value") or "", None),
            ("coupon_rate", "Coupon % p.a.", s.get("coupon_rate") or "", None),
            ("coupon_freq", "Coupons per year (1/2/4, 0 = zero coupon)", s.get("coupon_freq") or "", None),
            ("maturity_date", "Maturity date (DD-MM-YYYY)", dmy(from_iso(s.get("maturity_date"))) if s.get("maturity_date") else "", None),
            ("listed", "Listed (Y/N)", s.get("listed", "Y"), ["Y", "N"])])
        if f.result:
            r = f.result
            if not ISIN_RE.fullmatch(r["isin"].upper()):
                messagebox.showerror("ISIN", "Invalid ISIN")
                return
            md = to_date(r["maturity_date"])
            self.db.upsert_security(dict(isin=r["isin"].upper(), name=r["name"], category=r["category"],
                                         face_value=to_num(r["face_value"]), coupon_rate=to_num(r["coupon_rate"]),
                                         coupon_freq=int(to_num(r["coupon_freq"]) or 0), maturity_date=iso(md) if md else None,
                                         listed=r["listed"] or "Y"))
            self.refresh_all()

    def edit_category(self, sel):
        c = self.engine.cats.get(self.cat2_tv.set(sel[0], "name")) if sel else {}
        f = FormDialog(self, "Category & GL mapping", [
            ("name", "Category name", c.get("name", ""), None), ("asset_class", "Asset class", c.get("asset_class", "MF"), ["MF", "BOND"]),
            ("tax_type", "Tax type", c.get("tax_type", "DEBT_MF"), TAX_TYPES),
            ("measurement", "Measurement (Ind AS 109)", c.get("measurement", "FVTPL"), MEASUREMENTS),
            ("inv_gl", "Investment GL code", c.get("inv_gl", ""), None), ("inv_gl_name", "Investment GL name", c.get("inv_gl_name", ""), None),
            ("fv_gl", "Fair value adj. GL code", c.get("fv_gl", ""), None), ("fv_gl_name", "Fair value adj. GL name", c.get("fv_gl_name", ""), None)])
        if f.result and f.result["name"]:
            r = f.result
            self.db.x("INSERT OR REPLACE INTO categories VALUES(?,?,?,?,?,?,?,?,?)",
                      (r["name"], r["asset_class"], r["tax_type"], r["measurement"], r["inv_gl"], r["inv_gl_name"],
                       r["fv_gl"], r["fv_gl_name"], c.get("sort_order", 99)))
            if c and c.get("name") != r["name"]:
                self.db.x("UPDATE securities SET category=? WHERE category=?", (r["name"], c["name"]))
                self.db.x("DELETE FROM categories WHERE name=?", (c["name"],))
            self.refresh_all()

    def edit_setting(self):
        sel = self.set_tv.selection()
        if not sel:
            return
        k = self.set_tv.set(sel[0], "k")
        v = simpledialog.askstring("Setting", SETTING_LABELS.get(k, k), initialvalue=self.engine.settings.get(k, ""))
        if v is not None:
            self.db.set_setting(k, v.strip())
            self.refresh_all()

    def reset_db(self):
        if not messagebox.askyesno("Reset", "Delete ALL transactions, prices and masters and start afresh?"):
            return
        self.db.con.close()
        os.remove(DB_PATH)
        self.db = DB()
        self.engine = Engine(self.db)
        self.acct = Accounting(self.engine)
        self.refresh_all()


# ---------------------------------------------------------------------------------
# 9. MAIN
# ---------------------------------------------------------------------------------
if __name__ == "__main__":
    app = App()
    app.mainloop()
