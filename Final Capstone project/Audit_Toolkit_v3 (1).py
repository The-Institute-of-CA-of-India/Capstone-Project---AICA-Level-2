"""
AUDIT CONTROL TOOLKIT  -  GST reconciliation | TDS reconciliation (PAN) | High-value cash transactions
===========================================================================================================

HOW TO RUN (one step):  double-click this file.
   * First time only: it installs the libraries it needs (pandas, numpy, openpyxl, xlsxwriter, xlrd).
     Keep the internet on for about a minute.
   * A window opens. Upload your Excel / CSV sheets in the boxes under each tool, click Run,
     and the finished Excel report opens by itself.
   * Reports are saved in a folder called "Reports" next to this file.

Everything (reading files, the three reconciliation engines, the Excel report builder and the window)
is in this ONE file.
"""
from __future__ import annotations

import csv
import ctypes
import datetime as dt
import importlib
import importlib.util
import io
import math
import os
import queue
import re
import subprocess
import sys
import threading
import traceback
import tkinter as tk
from dataclasses import dataclass
from datetime import date, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, List, Optional, Sequence


# ============================================================================
# FIRST-RUN SETUP: install the libraries if they are missing
# ============================================================================
_NEEDED = [("pandas", "pandas"), ("numpy", "numpy"), ("openpyxl", "openpyxl"),
           ("xlsxwriter", "xlsxwriter"), ("xlrd", "xlrd")]


def _missing_packages():
    return [pip for mod, pip in _NEEDED if importlib.util.find_spec(mod) is None]


def _ensure_libraries():
    todo = _missing_packages()
    if not todo:
        return
    root = tk.Tk()
    root.title("Audit Control Toolkit - one-time setup")
    root.geometry("480x170")
    root.configure(bg="white")
    tk.Label(root, text="Setting up for first use (one time only)...", bg="white", fg="#174A94",
             font=("Segoe UI", 12, "bold")).pack(pady=(22, 4))
    tk.Label(root, text="Installing: " + ", ".join(todo) + "\nPlease keep the internet on. About a minute.",
             bg="white", fg="#55607A", font=("Segoe UI", 10)).pack()
    bar = ttk.Progressbar(root, mode="indeterminate", length=380)
    bar.pack(pady=18)
    bar.start(12)
    result = {}

    def work():
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            p = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *todo],
                               capture_output=True, text=True, creationflags=flags)
            result["rc"], result["msg"] = p.returncode, (p.stderr or p.stdout)[-700:]
        except Exception as exc:                                        # noqa: BLE001
            result["rc"], result["msg"] = 1, str(exc)

    threading.Thread(target=work, daemon=True).start()

    def poll():
        if "rc" in result:
            root.destroy()
        else:
            root.after(300, poll)

    root.after(300, poll)
    root.mainloop()
    importlib.invalidate_caches()
    if result.get("rc") != 0 or _missing_packages():
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("Setup could not finish",
                             "The required libraries could not be installed.\nPlease check the internet "
                             "connection and double-click the file again.\n\nDetails:\n" + str(result.get("msg", "")))
        sys.exit(1)


_ensure_libraries()

import numpy as np                                                       # noqa: E402
import pandas as pd                                                      # noqa: E402
import xlsxwriter                                                        # noqa: E402


# ============================================================================
# PART 1 - READING EXCEL / CSV FILES, AUTOMATIC HEADER AND COLUMN DETECTION
# ============================================================================

EXCEL_EXT = (".xlsx", ".xlsm", ".xls")


# --------------------------------------------------------------------------
# Reading files
# --------------------------------------------------------------------------
def list_sheets(data: bytes, filename: str) -> List[str]:
    """Sheet names of an Excel file ([] for CSV)."""
    if filename.lower().endswith(".csv"):
        return []
    return pd.ExcelFile(io.BytesIO(data)).sheet_names


def _decode_csv(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def read_table(data: bytes, filename: str, sheet: Optional[str] = None,
               header_row: int = 1, header_span: int = 1) -> pd.DataFrame:
    """Read a CSV / Excel file into a clean all-text DataFrame.

    header_row is 1-based (row 1 = first row of the sheet). header_span=2 merges two stacked
    heading rows (as in the GSTR-2B file from the GST portal) into one set of column names.
    """
    h = max(int(header_row) - 1, 0)
    name = filename.lower()
    if name.endswith(".csv"):
        raw = pd.read_csv(io.StringIO(_decode_csv(data)), header=None, dtype=str,
                          sep=None, engine="python", skip_blank_lines=False)
    elif name.endswith(EXCEL_EXT):
        raw = pd.read_excel(io.BytesIO(data), sheet_name=sheet if sheet is not None else 0,
                            header=None, dtype=str)
    else:
        raise ValueError("Unsupported file type. Please use .xlsx, .xlsm, .xls or .csv")
    rows = raw.fillna("").astype(str).values.tolist()
    top = rows[h] if h < len(rows) else []
    if header_span == 2 and h + 1 < len(rows):
        low = rows[h + 1]
        names = [(low[i].strip() or top[i].strip()) for i in range(len(top))]
    else:
        names = [c.strip() for c in top]
    body = rows[h + header_span:]
    df = pd.DataFrame(body, columns=[n if n and n.lower() != "nan" else f"Column {i + 1}"
                                     for i, n in enumerate(names)], dtype=str)
    df = df.replace(r"^\s*(nan|NaN|None)?\s*$", np.nan, regex=True)
    return _clean(df)


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    cols, seen = [], {}
    for c in df.columns:
        c = re.sub(r"\s+", " ", str(c)).strip()
        if c in seen:                       # de-duplicate repeated headers
            seen[c] += 1
            c = f"{c}.{seen[c]}"
        else:
            seen[c] = 0
        cols.append(c)
    df.columns = cols
    df = df.dropna(how="all").dropna(axis=1, how="all").reset_index(drop=True)
    for c in df.columns:
        df[c] = df[c].str.strip()
    return df


def _head_rows(data: bytes, filename: str, n: int = 40):
    """First rows of every sheet (or of the CSV) as lists of text, for header detection."""
    if filename.lower().endswith(".csv"):
        text = _decode_csv(data)
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = []
        for i, row in enumerate(csv.reader(io.StringIO(text), dialect)):
            if i >= n:
                break
            rows.append(row)
        return [(None, rows)]
    xl = pd.ExcelFile(io.BytesIO(data))
    out = []
    for s in xl.sheet_names[:12]:
        head = xl.parse(s, header=None, dtype=str, nrows=n)
        out.append((s, head.fillna("").values.tolist()))
    return out


def load_file(path: str, fields: Dict[str, dict]) -> dict:
    """Open an Excel/CSV file, automatically pick the sheet and header row that best match
    the expected fields, and return the raw table plus the auto-detected column mapping."""
    name = os.path.basename(path)
    with open(path, "rb") as fh:
        data = fh.read()
    best_score, best_sheet, best_row, best_span = -1, None, 1, 1
    for sheet, rows in _head_rows(data, name):
        rows = [[str(c).strip() for c in row] for row in rows]
        for i, row in enumerate(rows):
            for span in (1, 2):
                if span == 2:
                    if i + 1 >= len(rows):
                        continue
                    low = rows[i + 1]
                    width = max(len(row), len(low))
                    row2 = row + [""] * (width - len(row))
                    low = low + [""] * (width - len(low))
                    cells = [(low[k] or row2[k]) for k in range(width)]
                else:
                    cells = row
                cells = [c for c in cells if c and c.lower() != "nan"]
                found = guess_mapping(cells, fields)
                score = sum(2 if fields[f]["required"] else 1 for f in found)
                if score > best_score:          # a single row wins ties (strictly greater needed)
                    best_score, best_sheet, best_row, best_span = score, sheet, i + 1, span
    raw = read_table(data, name, best_sheet, best_row, best_span)
    return {"raw": raw, "guess": guess_mapping(list(raw.columns), fields),
            "sheet": best_sheet, "header_row": best_row, "filename": name}


# --------------------------------------------------------------------------
# Type conversion
# --------------------------------------------------------------------------
def to_number(s: pd.Series) -> pd.Series:
    """'1,23,456.50', '₹ 500', '(250.00)' -> floats ((x) means negative). Blank -> 0."""
    s = s.fillna("").astype(str).str.strip()
    negative = s.str.match(r"^\(.*\)$")
    s = s.str.replace(r"(?i)rs\.?|inr|₹", "", regex=True)
    s = s.str.replace(r"[,\s()]", "", regex=True)
    out = pd.to_numeric(s, errors="coerce").fillna(0.0)
    return out.where(~negative, -out)


def to_date(s: pd.Series) -> pd.Series:
    """Parse day-first dates (Indian convention); unparseable -> NaT."""
    return pd.to_datetime(s, errors="coerce", dayfirst=True, format="mixed")


# --------------------------------------------------------------------------
# Column mapping
# --------------------------------------------------------------------------
def _n(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def guess_mapping(columns: List[str], fields: Dict[str, dict]) -> Dict[str, str]:
    """Auto-suggest which uploaded column feeds each standard field."""
    norm = {c: _n(c) for c in columns}
    result: Dict[str, str] = {}
    used = set()
    for name, spec in fields.items():                       # pass 1: exact
        for alias in spec["aliases"]:
            hit = next((c for c in columns if c not in used and norm[c] == _n(alias)), None)
            if hit:
                result[name] = hit
                used.add(hit)
                break
    for name, spec in fields.items():                       # pass 2: contains
        if name in result:
            continue
        for alias in spec["aliases"]:
            a = _n(alias)
            if len(a) < 4:
                continue
            hit = next((c for c in columns if c not in used and a in norm[c]), None)
            if hit:
                result[name] = hit
                used.add(hit)
                break
    return result


def standardize(raw: pd.DataFrame, mapping: Dict[str, Optional[str]],
                fields: Dict[str, dict]) -> pd.DataFrame:
    """Rename/convert the mapped columns into the engine's standard layout."""
    out = pd.DataFrame(index=raw.index)
    for name, spec in fields.items():
        col = mapping.get(name)
        kind = spec.get("kind", "text")
        if col and col in raw.columns:
            s = raw[col]
            if kind == "num":
                out[name] = to_number(s)
            elif kind == "date":
                out[name] = to_date(s)
            else:
                out[name] = s.fillna("").astype(str).str.strip()
        else:
            out[name] = 0.0 if kind == "num" else (pd.NaT if kind == "date" else "")
    return out.reset_index(drop=True)


# --------------------------------------------------------------------------
# Number formatting
# --------------------------------------------------------------------------
def format_inr(x, decimals: int = 2) -> str:
    """12345678.5 -> '₹1,23,45,678.50' (Indian digit grouping)."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "-"
    neg, x = x < 0, abs(x)
    whole, _, frac = f"{x:.{decimals}f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        whole = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head) + "," + tail
    out = "₹" + whole + (("." + frac) if decimals else "")
    return "-" + out if neg else out


# ============================================================================
# PART 2 - GST RECONCILIATION ENGINE  (Purchase Register vs GSTR-2B)
# ============================================================================

GSTIN_PATTERN = r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"
TAX_HEADS = ["igst", "cgst", "sgst"]

# Standard fields every uploaded file is mapped onto.
GST_FIELDS: Dict[str, dict] = {
    "gstin": {"label": "Supplier GSTIN", "required": True, "kind": "text",
              "aliases": ["gstin", "gstinofsupplier", "suppliergstin", "partygstin", "gstinuin", "gstno"]},
    "party": {"label": "Supplier name", "required": False, "kind": "text",
              "aliases": ["tradename", "tradelegalname", "legalname", "suppliername", "partyname", "vendor", "name"]},
    "invoice_no": {"label": "Invoice number", "required": True, "kind": "text",
                   "aliases": ["invoicenumber", "invoiceno", "invno", "billno", "documentnumber", "docno", "invoice"]},
    "taxable_value": {"label": "Taxable value", "required": True, "kind": "num",
                      "aliases": ["taxablevalue", "taxableamount", "taxable", "basicvalue", "assessablevalue"]},
    "igst": {"label": "IGST", "required": False, "kind": "num",
             "aliases": ["integratedtax", "igst", "igstamount"]},
    "cgst": {"label": "CGST", "required": False, "kind": "num",
             "aliases": ["centraltax", "cgst", "cgstamount"]},
    "sgst": {"label": "SGST / UTGST", "required": False, "kind": "num",
             "aliases": ["stateuttax", "statetax", "sgst", "sgstutgst", "sgstamount", "utgst"]},
}

GST_STATUS_ORDER = ["Value Mismatch", "In Books Only", "In GSTR-2B Only",
                "Probable Match (Invoice No. differs)", "Matched"]


def _flag(s: pd.Series) -> pd.Series:
    """Object column with NaN (from an outer merge) -> clean bool."""
    return s.map(lambda v: bool(v) if pd.notna(v) else False)


NAME_STOP = {"PVT", "PRIVATE", "LTD", "LIMITED", "LLP", "CO", "COMPANY", "M", "S", "MS", "THE", "AND", "OF"}
NAME_MATCH = 0.80        # supplier names this similar are treated as the same supplier


def _name_key(s) -> str:
    s = str(s or "").upper()
    s = re.sub(r"\(.*?\)", " ", s)                       # drop (bracketed) text
    s = re.sub(r"[^A-Z0-9 ]", " ", s.replace("&", " AND "))
    return " ".join(t for t in s.split() if t not in NAME_STOP)


def _name_sim(a: str, b: str) -> Optional[float]:
    """Similarity 0..1 of two supplier names; None when either is blank."""
    a, b = _name_key(a), _name_key(b)
    if not a or not b:
        return None
    if a == b:
        return 1.0
    ta, tb = set(a.split()), set(b.split())
    if ta <= tb or tb <= ta:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy().reset_index(drop=True)
    d["gstin"] = d["gstin"].fillna("").str.upper().str.replace(r"\s+", "", regex=True)
    inv = (d["invoice_no"].fillna("").str.upper().str.replace(r"\.0+$", "", regex=True)
           .str.replace(r"[^A-Z0-9]", "", regex=True))
    # drop leading zeros inside digit runs: INV0007 -> INV7
    inv = inv.str.replace(r"(?<![0-9])0+(?=[0-9])", "", regex=True)
    blank = inv == ""
    inv = inv.where(~blank, "~ROW" + d.index.to_series().astype(str))   # never auto-match blanks
    d["inv_key"] = inv
    d["total_tax"] = d[TAX_HEADS].sum(axis=1)
    d["is_dup"] = d.duplicated(["gstin", "inv_key"], keep=False)
    d["dup_n"] = d.groupby(["gstin", "inv_key"]).cumcount()       # pair 1st-with-1st, 2nd-with-2nd
    d["key"] = d["gstin"] + "|" + d["inv_key"] + "|" + d["dup_n"].astype(str)
    d["bad_gstin"] = (d["gstin"] != "") & ~d["gstin"].str.match(GSTIN_PATTERN)
    return d


def reconcile_gst(books: pd.DataFrame, gstr2b: pd.DataFrame, tolerance: float = 1.0) -> dict:
    """Match on GSTIN + invoice number (supplier name used as a fallback and as a check),
    then compare taxable value, IGST, CGST and SGST. Invoice DATE is never used."""
    b = _prep(books).add_suffix("_b")
    g = _prep(gstr2b).add_suffix("_g")
    m = b.merge(g, left_on="key_b", right_on="key_g", how="outer", indicator=True)
    m["_merge"] = m["_merge"].astype(str)
    g_cols = [c for c in m.columns if c.endswith("_g")]

    def pair_up(condition, label):
        left = list(m.index[m["_merge"] == "left_only"])
        right = list(m.index[m["_merge"] == "right_only"])
        used, pairs = set(), []
        for i in left:
            for j in right:
                if j not in used and condition(i, j):
                    pairs.append((i, j))
                    used.add(j)
                    break
        for i, j in pairs:
            for c in g_cols:
                m.at[i, c] = m.at[j, c]
            m.at[i, "_merge"] = label
        m.drop(index=[j for _, j in pairs], inplace=True)
        m.reset_index(drop=True, inplace=True)

    def same_supplier(i, j):
        s = _name_sim(m.at[i, "party_b"], m.at[j, "party_g"])
        return s is not None and s >= NAME_MATCH

    # ---- pass 2: same invoice number (or the same number with a prefix such as INV-1895 vs 1895)
    #      and the same supplier by GSTIN or by name (GSTIN missing / mistyped in books)
    def inv_related(i, j):
        a, c = m.at[i, "inv_key_b"], m.at[j, "inv_key_g"]
        if a.startswith("~ROW") or c.startswith("~ROW"):
            return False
        short, long_ = sorted([a, c], key=len)
        return a == c or (len(short) >= 3 and long_.endswith(short))

    def same_party(i, j):
        return (m.at[i, "gstin_b"] != "" and m.at[i, "gstin_b"] == m.at[j, "gstin_g"]) or same_supplier(i, j)

    pair_up(lambda i, j: inv_related(i, j) and same_party(i, j), "both")

    # ---- pass 3: invoice number differs, but same supplier and same values -> probable match
    def probable(i, j):
        same = (m.at[i, "gstin_b"] != "" and m.at[i, "gstin_b"] == m.at[j, "gstin_g"]) or same_supplier(i, j)
        return (same and abs(m.at[i, "taxable_value_b"] - m.at[j, "taxable_value_g"]) <= tolerance
                and abs(m.at[i, "total_tax_b"] - m.at[j, "total_tax_g"]) <= tolerance)
    pair_up(probable, "probable")

    def num(s):
        return pd.to_numeric(s, errors="coerce").fillna(0.0)

    heads = [("Taxable", "taxable_value"), ("IGST", "igst"), ("CGST", "cgst"), ("SGST", "sgst")]
    vals, diffs = {}, {}
    for label, col in heads:
        vb, vg = num(m[col + "_b"]), num(m[col + "_g"])
        vals[label] = (vb, vg)
        diffs[label] = (vb - vg).round(2)
    xb, xg = num(m["total_tax_b"]), num(m["total_tax_g"])
    d_tax = (xb - xg).round(2)
    state = m["_merge"]
    both = state.isin(["both", "probable"])
    any_diff = pd.concat([diffs[h].abs() > tolerance for h, _ in heads], axis=1).any(axis=1)
    status = np.select(
        [state == "left_only", state == "right_only", state == "probable", any_diff],
        ["In Books Only", "In GSTR-2B Only", GST_STATUS_ORDER[3], "Value Mismatch"],
        default="Matched")

    # ---- the three identity checks ----------------------------------------------
    gb, gg = m["gstin_b"].fillna(""), m["gstin_g"].fillna("")
    gstin_chk = np.select(
        [~both, (gb != "") & (gb == gg), (gb == "") & (gg != ""), (gb != "") & (gg == ""), gb != gg],
        ["-", "Match", "Missing in books", "Missing in GSTR-2B", "Differs"], default="-")
    sims = [(_name_sim(a, c) if bt else None) for a, c, bt in zip(m["party_b"], m["party_g"], both)]
    name_chk = ["-" if not bt else "Not available" if s is None else "Match" if s >= 0.85
                else "Similar" if s >= 0.6 else "Differs" for s, bt in zip(sims, both)]
    ib, ig = m["invoice_no_b"].fillna(""), m["invoice_no_g"].fillna("")
    inv_chk = np.where(~both, "-", np.where(state == "probable", "Differs",
                       np.where(ib.str.upper() == ig.str.upper(), "Match", "Match (format differs)")))

    # ---- remarks ----------------------------------------------------------------
    parts = []

    def add(mask, text):
        parts.append(np.where(mask, text, ""))

    for label, _ in heads:
        add(both & (diffs[label].abs() > tolerance), f"{label} {'value ' if label == 'Taxable' else ''}differs")
    add(gstin_chk == "Missing in books", "GSTIN missing in books (taken from GSTR-2B)")
    add(gstin_chk == "Differs", "GSTIN differs between books and GSTR-2B")
    add(np.array(name_chk) == "Differs", "Supplier name differs")
    add(_flag(m["bad_gstin_b"]) | _flag(m["bad_gstin_g"]), "GSTIN format invalid")
    add(_flag(m["is_dup_b"]), "Duplicate invoice in books")
    add(_flag(m["is_dup_g"]), "Duplicate invoice in GSTR-2B")
    remarks = ["; ".join(p for p in row if p) for row in zip(*parts)]

    def pick(a, b_):
        a = a.fillna("")
        return a.where(a != "", b_.fillna(""))

    cols = {"Status": status,
            "GSTIN": pick(m["gstin_b"], m["gstin_g"]),
            "Supplier": pick(m["party_b"], m["party_g"]),
            "GSTIN Check": gstin_chk, "Name Check": name_chk,
            "Invoice No (Books)": ib, "Invoice No (GSTR-2B)": ig, "Invoice Check": inv_chk}
    for label, _ in heads:
        cols[f"{label} (Books)"], cols[f"{label} (GSTR-2B)"] = vals[label]
        cols[f"{label} Diff"] = diffs[label]
    cols.update({"Tax (Books)": xb, "Tax (GSTR-2B)": xg, "Tax Diff": d_tax, "Remarks": remarks})
    detail = pd.DataFrame(cols)
    order = {s: i for i, s in enumerate(GST_STATUS_ORDER)}
    detail = (detail.assign(_o=detail["Status"].map(order))
              .sort_values(["_o", "Supplier", "Invoice No (Books)"], kind="stable")
              .drop(columns="_o").reset_index(drop=True))

    summary = (detail.groupby("Status", sort=False)
               .agg(Invoices=("Status", "size"),
                    **{"Taxable (Books)": ("Taxable (Books)", "sum"),
                       "Taxable (GSTR-2B)": ("Taxable (GSTR-2B)", "sum"),
                       "Tax (Books)": ("Tax (Books)", "sum"),
                       "Tax (GSTR-2B)": ("Tax (GSTR-2B)", "sum"),
                       "Tax Diff": ("Tax Diff", "sum")})
               .reset_index())
    summary["_o"] = summary["Status"].map(order)
    summary = summary.sort_values("_o").drop(columns="_o").reset_index(drop=True)

    supplier = (detail.assign(Exception=detail["Status"] != "Matched")
                .groupby(["GSTIN", "Supplier"], as_index=False)
                .agg(Invoices=("Status", "size"), Exceptions=("Exception", "sum"),
                     **{"Tax (Books)": ("Tax (Books)", "sum"),
                        "Tax (GSTR-2B)": ("Tax (GSTR-2B)", "sum"),
                        "Tax Diff": ("Tax Diff", "sum")})
                .sort_values(["Exceptions", "Tax Diff"], ascending=[False, False])
                .reset_index(drop=True))

    st_ = detail["Status"]
    in_books = st_ != "In GSTR-2B Only"
    ok = st_.isin(["Matched", GST_STATUS_ORDER[3]])
    kpis = {
        "ITC as per books": float(detail.loc[in_books, "Tax (Books)"].sum()),
        "ITC as per GSTR-2B": float(detail.loc[st_ != "In Books Only", "Tax (GSTR-2B)"].sum()),
        "ITC at risk (books > 2B)": float(
            detail.loc[st_ == "In Books Only", "Tax (Books)"].sum()
            + detail.loc[st_ == "Value Mismatch", "Tax Diff"].clip(lower=0).sum()),
        "ITC in 2B not booked": float(
            detail.loc[st_ == "In GSTR-2B Only", "Tax (GSTR-2B)"].sum()
            + (-detail.loc[st_ == "Value Mismatch", "Tax Diff"]).clip(lower=0).sum()),
        "Match rate (% of book invoices)": float(100.0 * ok.sum() / max(in_books.sum(), 1)),
    }
    return {"detail": detail, "summary": summary, "supplier": supplier, "kpis": kpis}


# ============================================================================
# PART 3 - TDS RECONCILIATION ENGINE  (Books vs Form 26AS / AIS, matched on PAN only)
# ============================================================================

PAN_PATTERN = r"^[A-Z]{5}[0-9]{4}[A-Z]$"

TDS_FIELDS: Dict[str, dict] = {
    "pan": {"label": "PAN", "required": True, "kind": "text",
            "aliases": ["pan", "panno", "pannumber", "panofdeductee", "panofparty",
                        "panofvendor", "permanentaccountnumber"]},
    "party_name": {"label": "Party name", "required": False, "kind": "text",
                   "aliases": ["partyname", "nameofdeductee", "deducteename", "nameofdeductor",
                               "deductorname", "vendorname", "name"]},
    "section": {"label": "TDS section", "required": False, "kind": "text",
                "aliases": ["section", "sec", "tdssection", "natureofpayment"]},
    "amount": {"label": "Gross amount paid / credited", "required": True, "kind": "num",
               "aliases": ["grossamount", "amountpaidcredited", "amountpaid", "grossamt",
                           "paymentamount", "amount"]},
    "tds": {"label": "TDS amount", "required": True, "kind": "num",
            "aliases": ["tdsamount", "taxdeducted", "tdsdeducted", "tds", "taxdeductedamt"]},
}

TDS_STATUS_ORDER = ["Short Credit in 26AS", "In Books Only", "In 26AS Only", "Excess in 26AS",
                "Amount Mismatch (TDS agrees)", "Section Differs (TDS agrees)", "Matched"]


def normalise_section(s: pd.Series) -> pd.Series:
    """'Sec 194 C', '194-C', '194c' -> '194C'."""
    s = s.fillna("").astype(str).str.upper().str.replace(r"SECTION|SEC", "", regex=True)
    return s.str.replace(r"[^A-Z0-9]", "", regex=True)


def _aggregate(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy().reset_index(drop=True)
    d["pan"] = d["pan"].fillna("").str.upper().str.replace(r"\s+", "", regex=True)
    blank = d["pan"] == ""
    # rows without a PAN can never match anything, so give each its own key
    d["key"] = d["pan"].where(~blank, "~NOPAN" + d.index.to_series().astype(str))
    d["section_key"] = normalise_section(d["section"])
    sections = lambda s: ", ".join(sorted({x for x in s if x}))        # noqa: E731
    return (d.groupby("key", as_index=False)
            .agg(pan=("pan", "first"), party_name=("party_name", "first"),
                 sections=("section_key", sections), amount=("amount", "sum"),
                 tds=("tds", "sum"), entries=("tds", "size")))


def reconcile_tds(books: pd.DataFrame, ais: pd.DataFrame, tol_tds: float = 1.0,
                  tol_amount: float = 1.0) -> dict:
    """Both inputs must already be in the standard layout (see TDS_FIELDS)."""
    b, a = _aggregate(books), _aggregate(ais)
    m = b.merge(a, on="key", how="outer", suffixes=("_b", "_a"), indicator=True)
    m["_merge"] = m["_merge"].astype(str)

    amt_b, amt_a = m["amount_b"].fillna(0.0), m["amount_a"].fillna(0.0)
    tds_b, tds_a = m["tds_b"].fillna(0.0), m["tds_a"].fillna(0.0)
    d_amt, d_tds = (amt_b - amt_a).round(2), (tds_b - tds_a).round(2)
    sec_b, sec_a = m["sections_b"].fillna(""), m["sections_a"].fillna("")
    sec_diff = (sec_b != "") & (sec_a != "") & (sec_b != sec_a)
    both = m["_merge"] == "both"
    tds_ok, amt_ok = d_tds.abs() <= tol_tds, d_amt.abs() <= tol_amount

    status = np.select(
        [m["_merge"] == "left_only", m["_merge"] == "right_only",
         both & tds_ok & amt_ok & sec_diff,
         both & tds_ok & amt_ok,
         both & tds_ok,
         both & (d_tds > tol_tds),
         both & (d_tds < -tol_tds)],
        ["In Books Only", "In 26AS Only", "Section Differs (TDS agrees)", "Matched",
         "Amount Mismatch (TDS agrees)", "Short Credit in 26AS", "Excess in 26AS"],
        default="Matched")

    pan = m["pan_b"].fillna("")
    pan = pan.where(pan != "", m["pan_a"].fillna(""))
    notes = []
    for p, sd, sb, sa in zip(pan, sec_diff, sec_b, sec_a):
        n = []
        if p == "":
            n.append("PAN missing")
        elif not pd.Series([p]).str.match(PAN_PATTERN).iloc[0]:
            n.append("PAN format invalid")
        if sd:
            n.append(f"Section differs: Books {sb} vs 26AS {sa}")
        notes.append("; ".join(n))

    eff_rate = np.where(amt_b > 0, (tds_b / amt_b.where(amt_b > 0, 1)) * 100, np.nan).round(3)
    name = m["party_name_b"].fillna("")
    name = name.where(name != "", m["party_name_a"].fillna(""))

    detail = pd.DataFrame({
        "Status": status, "PAN": pan, "Party": name,
        "Section (Books)": sec_b, "Section (26AS)": sec_a,
        "Gross (Books)": amt_b, "Gross (26AS)": amt_a, "Gross Diff": d_amt,
        "TDS (Books)": tds_b, "TDS (26AS)": tds_a, "TDS Diff": d_tds,
        "Entries (Books)": m["entries_b"].fillna(0).astype(int),
        "Entries (26AS)": m["entries_a"].fillna(0).astype(int),
        "Effective Rate % (Books)": eff_rate,
        "Remarks": notes,
    })
    order = {s: i for i, s in enumerate(TDS_STATUS_ORDER)}
    detail = (detail.assign(_o=detail["Status"].map(order))
              .sort_values(["_o", "PAN"], kind="stable")
              .drop(columns="_o").reset_index(drop=True))

    summary = (detail.groupby("Status", sort=False)
               .agg(Lines=("Status", "size"),
                    **{"Gross (Books)": ("Gross (Books)", "sum"),
                       "Gross (26AS)": ("Gross (26AS)", "sum"),
                       "TDS (Books)": ("TDS (Books)", "sum"),
                       "TDS (26AS)": ("TDS (26AS)", "sum"),
                       "TDS Diff": ("TDS Diff", "sum")})
               .reset_index())
    summary["_o"] = summary["Status"].map(order)
    summary = summary.sort_values("_o").drop(columns="_o").reset_index(drop=True)

    kpis = {
        "TDS as per books": float(detail["TDS (Books)"].sum()),
        "TDS as per 26AS": float(detail["TDS (26AS)"].sum()),
        "Credit at risk (books > 26AS)": float(detail["TDS Diff"].clip(lower=0).sum()),
        "In 26AS, not in books": float((-detail["TDS Diff"]).clip(lower=0).sum()),
        "Match rate (% of PANs)": float(100.0 * (detail["Status"] == "Matched").sum() / max(len(detail), 1)),
    }
    return {"detail": detail, "summary": summary, "kpis": kpis}


# ============================================================================
# PART 4 - HIGH-VALUE CASH TRANSACTION ENGINE
# ============================================================================

CASH_FIELDS: Dict[str, dict] = {
    "date": {"label": "Transaction date", "required": True, "kind": "date",
             "aliases": ["date", "transactiondate", "voucherdate", "txndate", "postingdate"]},
    "party": {"label": "Party / ledger name", "required": True, "kind": "text",
              "aliases": ["particulars", "partyname", "party", "ledger", "accountname", "name"]},
    "amount": {"label": "Amount (single column)", "required": False, "kind": "num",
               "aliases": ["amount", "amt", "transactionamount", "cashamount"]},
    "debit": {"label": "Debit (receipt) - if separate", "required": False, "kind": "num",
              "aliases": ["debit", "debitamount", "dr"]},
    "credit": {"label": "Credit (payment) - if separate", "required": False, "kind": "num",
               "aliases": ["credit", "creditamount", "cr"]},
    "txn_type": {"label": "Type (Receipt / Payment)", "required": False, "kind": "text",
                 "aliases": ["type", "transactiontype", "txntype", "receiptpayment"]},
    "mode": {"label": "Mode (Cash / Bank ...)", "required": False, "kind": "text",
             "aliases": ["mode", "paymentmode", "modeofpayment", "paymentmethod"]},
    "narration": {"label": "Narration", "required": False, "kind": "text",
                  "aliases": ["narration", "remarks", "description", "details"]},
    "pan": {"label": "PAN", "required": False, "kind": "text",
            "aliases": ["pan", "panno", "panofparty"]},
    "voucher": {"label": "Voucher no.", "required": False, "kind": "text",
                "aliases": ["voucherno", "vchno", "voucher", "refno", "vouchernumber"]},
}

SEVERITY_RANK = {"Low": 1, "Medium": 2, "High": 3}
RANK_LABEL = {v: k for k, v in SEVERITY_RANK.items()}


@dataclass
class CashRules:
    high_value_limit: float = 200000.0     # R1  any single cash transaction >=
    daily_receipt_limit: float = 200000.0  # R2  cash received from one party in a day >=  (s.269ST)
    daily_payment_limit: float = 10000.0   # R3  cash paid to one party in a day >         (s.40A(3))
    loan_deposit_limit: float = 20000.0    # R4  cash loan/deposit (keyword based) >=       (s.269SS/269T)
    annual_party_limit: float = 1000000.0  # R5  total cash with one party in the FY >=
    round_figure_min: float = 50000.0      # R6  round (multiple of 10,000) cash txn >=
    near_threshold_pct: float = 90.0       # R7  receipt between this % of the daily limit and the limit
    default_type: str = "Payment"          # used when no type/debit/credit information is mapped


def rule_labels(r: CashRules) -> Dict[str, tuple]:
    f = lambda x: format_inr(x, 0)  # noqa: E731
    return {
        "R1": (f"Single cash transaction >= {f(r.high_value_limit)}", "High"),
        "R2": (f"Cash received from one party in a day >= {f(r.daily_receipt_limit)} (s.269ST)", "High"),
        "R3": (f"Cash paid to one party in a day > {f(r.daily_payment_limit)} (s.40A(3))", "Medium"),
        "R4": (f"Cash loan/deposit/repayment (keyword match) >= {f(r.loan_deposit_limit)} (s.269SS/269T)", "Medium"),
        "R5": (f"Total cash with one party in the FY >= {f(r.annual_party_limit)}", "Medium"),
        "R6": (f"Round-figure cash transaction >= {f(r.round_figure_min)}", "Low"),
        "R7": (f"Receipt just below the {f(r.daily_receipt_limit)} limit (possible splitting)", "Medium"),
        "R8": ("Missing party name or date (data quality)", "Low"),
    }


def _prepare(df: pd.DataFrame, rules: CashRules) -> pd.DataFrame:
    d = df.copy().reset_index(drop=True)

    # --- cash only (when a mode column is mapped) ---
    mode = d["mode"].fillna("").str.lower()
    if (mode != "").any():
        d = d[mode.str.contains("cash")].copy()

    # --- amount and direction ---
    if d["amount"].abs().sum() > 0:
        d["amt"] = d["amount"].abs()
        t = d["txn_type"].fillna("").str.lower()
        d["type"] = np.select([t.str.contains("rec|inflow"), t.str.contains("pay|outflow|exp")],
                              ["Receipt", "Payment"], default=rules.default_type)
    else:   # cash-book convention: Debit = receipt, Credit = payment
        is_dr = d["debit"].abs() > 0
        d["amt"] = np.where(is_dr, d["debit"].abs(), d["credit"].abs())
        d["type"] = np.where(is_dr, "Receipt", "Payment")
    d = d[d["amt"] > 0].copy().reset_index(drop=True)

    d["party"] = d["party"].fillna("").str.strip()
    d["pan"] = d["pan"].fillna("").str.upper().str.strip()
    name_key = d["party"].str.upper().str.replace(r"\s+", " ", regex=True)
    d["party_key"] = d["pan"].where(d["pan"] != "", name_key)
    d["day"] = d["date"].dt.normalize()
    start = d["date"].dt.year.where(d["date"].dt.month >= 4, d["date"].dt.year - 1)
    d["fy"] = start.map(lambda v: "" if pd.isna(v) else f"FY {int(v)}-{str(int(v) + 1)[-2:]}")
    return d


def _empty() -> dict:
    cols = ["Date", "Party", "PAN", "Voucher No", "Type", "Amount", "Narration",
            "Rules Triggered", "Severity", "Party-Day Total", "Party FY Total", "FY", "Party Key"]
    return {"flagged": pd.DataFrame(columns=cols), "rule_summary": pd.DataFrame(), "labels": {},
            "party_day": pd.DataFrame(), "party_fy": pd.DataFrame(),
            "kpis": {"Cash transactions screened": 0, "Cash value screened": 0.0,
                     "Flagged transactions": 0, "High severity": 0, "Flagged value": 0.0}}


def run_cash_check(df: pd.DataFrame, rules: CashRules | None = None) -> dict:
    rules = rules or CashRules()
    d = _prepare(df, rules)
    if d.empty:
        return _empty()

    amt, typ = d["amt"], d["type"]
    has_party = d["party_key"] != ""
    has_day = d["day"].notna()
    d["party_day_total"] = d.groupby(["party_key", "day", "type"], dropna=False)["amt"].transform("sum")
    d["party_fy_total"] = d.groupby(["party_key", "fy"], dropna=False)["amt"].transform("sum")

    text = (d["narration"].fillna("") + " " + d["party"]).str.lower()
    masks = {
        "R1": amt >= rules.high_value_limit,
        "R2": (typ == "Receipt") & has_party & has_day & (d["party_day_total"] >= rules.daily_receipt_limit),
        "R3": (typ == "Payment") & has_party & has_day & (d["party_day_total"] > rules.daily_payment_limit),
        "R4": text.str.contains(r"loan|deposit|borrow|repay", regex=True) & (amt >= rules.loan_deposit_limit),
        "R5": has_party & (d["fy"] != "") & (d["party_fy_total"] >= rules.annual_party_limit),
        "R6": (amt >= rules.round_figure_min) & ((amt % 10000) == 0),
        "R7": (typ == "Receipt") & (amt >= rules.daily_receipt_limit * rules.near_threshold_pct / 100)
              & (amt < rules.daily_receipt_limit),
        "R8": ~has_party | ~has_day,
    }
    labels = rule_labels(rules)
    triggered = pd.Series([""] * len(d), index=d.index)
    rank = pd.Series(0, index=d.index)
    for code, mask in masks.items():
        triggered = triggered.where(~mask, triggered + code + "; ")
        rank = np.maximum(rank, np.where(mask, SEVERITY_RANK[labels[code][1]], 0))
    d["Rules Triggered"] = triggered.str.rstrip("; ")
    d["rank"] = rank
    d["Severity"] = d["rank"].map(RANK_LABEL).fillna("")

    flagged = d[d["rank"] > 0].sort_values(["rank", "amt"], ascending=[False, False])
    flagged_out = pd.DataFrame({
        "Date": flagged["date"], "Party": flagged["party"], "PAN": flagged["pan"],
        "Voucher No": flagged["voucher"], "Type": flagged["type"], "Amount": flagged["amt"],
        "Narration": flagged["narration"], "Rules Triggered": flagged["Rules Triggered"],
        "Severity": flagged["Severity"], "Party-Day Total": flagged["party_day_total"],
        "Party FY Total": flagged["party_fy_total"], "FY": flagged["fy"],
        "Party Key": flagged["party_key"],
    }).reset_index(drop=True)

    rule_summary = pd.DataFrame([
        {"Rule": code, "Description": labels[code][0], "Severity": labels[code][1],
         "Transactions": int(mask.sum()), "Amount": float(amt[mask].sum())}
        for code, mask in masks.items()])

    day_mask = masks["R2"] | masks["R3"]
    party_day = (d[day_mask].groupby(["party_key", "day", "type"], as_index=False)
                 .agg(Party=("party", "first"), Transactions=("amt", "size"), Total=("amt", "sum"))
                 .rename(columns={"day": "Date", "type": "Type", "party_key": "Party Key"})
                 .sort_values("Total", ascending=False).reset_index(drop=True))
    party_day = party_day[["Party", "Date", "Type", "Transactions", "Total", "Party Key"]]

    party_fy = (d[has_party].groupby(["party_key", "fy"], as_index=False)
                .agg(Party=("party", "first"), Transactions=("amt", "size"),
                     Receipts=("amt", lambda s: s[d.loc[s.index, "type"] == "Receipt"].sum()),
                     Payments=("amt", lambda s: s[d.loc[s.index, "type"] == "Payment"].sum()),
                     Total=("amt", "sum"), Largest=("amt", "max"))
                .rename(columns={"fy": "FY", "party_key": "Party Key"})
                .sort_values("Total", ascending=False).reset_index(drop=True))
    party_fy = party_fy[["Party", "FY", "Transactions", "Receipts", "Payments", "Total", "Largest", "Party Key"]]

    kpis = {
        "Cash transactions screened": int(len(d)),
        "Cash value screened": float(amt.sum()),
        "Flagged transactions": int(len(flagged_out)),
        "High severity": int((d["rank"] == SEVERITY_RANK["High"]).sum()),
        "Flagged value": float(flagged["amt"].sum()),
    }
    return {"flagged": flagged_out, "rule_summary": rule_summary, "labels": labels,
            "party_day": party_day, "party_fy": party_fy, "kpis": kpis}


# ============================================================================
# PART 5 - INTERACTIVE EXCEL REPORT BUILDER (dashboard, hyperlinks, charts)
# ============================================================================

BLUE, DARK, OFF, LINE, LINK = "#1F5FBF", "#174A94", "#F4F6FA", "#DDE3EE", "#0563C1"
HEADER_IDX = 3                       # 0-based row of the table header on data sheets
FIRST_DATA_EXCEL_ROW = HEADER_IDX + 2  # 1-based Excel row number of the first data row
MAX_LINKS = 65000                    # Excel allows ~65,530 hyperlinks per sheet
NCOL = 12                            # dashboard width in columns

STATUS_COLOR = {
    "Matched": "#2E9E5B", "Value Mismatch": "#E6A700", "In Books Only": "#D64545",
    "In GSTR-2B Only": "#8E5BD1", "Probable Match (Invoice No. differs)": "#2F80ED",
    "Short Credit in 26AS": "#D64545", "In 26AS Only": "#8E5BD1", "Excess in 26AS": "#E6A700",
    "Amount Mismatch (TDS agrees)": "#F2994A", "Section Differs (TDS agrees)": "#2F80ED",
    "High": "#D64545", "Medium": "#E6A700", "Low": "#2F80ED",
}
GREEN = ("#DFF3E4", "#146C2E")
AMBER = ("#FFF3CD", "#7A5B00")
RED = ("#FBE0E0", "#9B1C1C")
SKY = ("#E1ECFB", "#174A94")
STATUS_RULES = [("Matched", GREEN), ("Only", RED), ("Short", RED), ("Mismatch", AMBER),
                ("Excess", AMBER), ("Probable", SKY), ("Differs", SKY)]
SEVERITY_RULES = [("High", RED), ("Medium", AMBER), ("Low", SKY)]


class _Formats:
    """Small cache so identical formats are created once."""

    def __init__(self, wb):
        self.wb, self.cache = wb, {}

    def __call__(self, **kw):
        key = tuple(sorted(kw.items()))
        if key not in self.cache:
            self.cache[key] = self.wb.add_format({"font_name": "Calibri", "font_size": 11, **kw})
        return self.cache[key]


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _url(sheet: str, row: int, col: str = "A") -> str:
    return f"internal:'{sheet}'!{col}{row}"


def _blank(v) -> bool:
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _put(ws, r, c, v, fmt):
    if _blank(v):
        ws.write_blank(r, c, None, fmt)
    elif isinstance(v, (pd.Timestamp, dt.datetime, dt.date)):
        ws.write_datetime(r, c, v.to_pydatetime() if isinstance(v, pd.Timestamp) else v, fmt)
    elif isinstance(v, (bool, np.bool_)):
        ws.write_boolean(r, c, bool(v), fmt)
    elif isinstance(v, (int, float, np.integer, np.floating)):
        if isinstance(v, float) and (math.isinf(v)):
            ws.write_blank(r, c, None, fmt)
        else:
            ws.write_number(r, c, float(v), fmt)
    else:
        ws.write_string(r, c, str(v), fmt)


def _col_format(f, name: str, series: pd.Series):
    if pd.api.types.is_datetime64_any_dtype(series):
        return f(num_format="dd-mmm-yyyy", align="center", valign="vcenter")
    if "%" in name:
        return f(num_format="0.000", valign="vcenter")
    if pd.api.types.is_float_dtype(series):
        return f(num_format="#,##0.00;[Red]-#,##0.00", valign="vcenter")
    if pd.api.types.is_integer_dtype(series):
        return f(num_format="#,##0", valign="vcenter")
    return f(valign="vcenter")


def _width(name: str, series: pd.Series, wrap: bool) -> float:
    if wrap:
        return 62
    if pd.api.types.is_datetime64_any_dtype(series):
        return 13
    sample = series.head(300).astype(str).str.len()
    longest = int(sample.max()) if len(sample) and not pd.isna(sample.max()) else 0
    if pd.api.types.is_float_dtype(series):
        longest = max(longest, 12) + 3
    return float(min(max(len(name) * 0.8, longest + 2, 11), 40))


# --------------------------------------------------------------------------
# a data sheet (table with title bar, back link, linked description column)
# --------------------------------------------------------------------------
def write_data_sheet(f, ws, df: pd.DataFrame, *, title: str, subtitle: str, tab_color: str,
                     link_col: Optional[str] = None, link_targets: Optional[Dict[int, str]] = None,
                     wrap_cols: Sequence[str] = (), table_name: str = "tbl"):
    """df must be reset-indexed; link_targets maps df row position -> 'internal:...' URL."""
    n = len(df.columns)
    ws.hide_gridlines(2)
    ws.set_zoom(90)
    ws.set_tab_color(tab_color)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    ws.merge_range(0, 0, 0, max(n - 1, 2), title,
                   f(bold=True, font_size=16, font_color="#FFFFFF", bg_color=BLUE,
                     valign="vcenter", indent=1))
    ws.set_row(0, 32)
    back = f(bold=True, font_color=LINK, underline=1, bg_color=OFF, valign="vcenter", indent=1)
    ws.merge_range(1, 0, 1, 1, "◄ Back to Dashboard", back)
    ws.write_url(1, 0, _url("Dashboard", 1), back, string="◄ Back to Dashboard")
    ws.merge_range(1, 2, 1, max(n - 1, 3), subtitle,
                   f(italic=True, font_color="#55607A", bg_color=OFF, valign="vcenter"))
    ws.set_row(1, 22)
    ws.set_row(HEADER_IDX, 34)

    if df.empty:
        ws.write(HEADER_IDX, 0, "No records.", f(italic=True))
        return

    link_idx = list(df.columns).index(link_col) if link_col in df.columns else None
    wrap_idx = {list(df.columns).index(c) for c in wrap_cols if c in df.columns}
    col_formats = []
    for i, c in enumerate(df.columns):
        if i in wrap_idx:
            col_formats.append(f(text_wrap=True, valign="vcenter"))
        else:
            col_formats.append(_col_format(f, c, df[c]))
        ws.set_column(i, i, _width(c, df[c], i in wrap_idx))
    link_fmt = f(font_color=LINK, underline=1, text_wrap=True, valign="vcenter")

    hdr = f(bold=True, font_color="#FFFFFF", bg_color=BLUE, border=1, border_color="#FFFFFF",
            text_wrap=True, valign="vcenter", align="center")
    last = HEADER_IDX + len(df)
    ws.add_table(HEADER_IDX, 0, last, n - 1, {
        "name": table_name, "style": "Table Style Medium 2",
        "columns": [{"header": str(c), "header_format": hdr} for c in df.columns]})

    values = df.astype(object).where(df.notna(), None).values.tolist()
    links = 0
    for i, row in enumerate(values):
        r = HEADER_IDX + 1 + i
        if wrap_idx:
            lines = max((math.ceil(len(str(row[c])) / 58) if not _blank(row[c]) else 1) for c in wrap_idx)
            if lines > 1:
                ws.set_row(r, 15 * lines + 2)
        for c, v in enumerate(row):
            if c == link_idx and not _blank(v) and v != "":
                target = (link_targets or {}).get(i)
                if target and links < MAX_LINKS:
                    ws.write_url(r, c, target, link_fmt, string=str(v),
                                 tip="Click to open the detail")
                    links += 1
                    continue
            _put(ws, r, c, v, col_formats[c])

    ws.freeze_panes(HEADER_IDX + 1, 0)
    ws.repeat_rows(HEADER_IDX)
    # colour-coded status / severity, red differences
    for i, c in enumerate(df.columns):
        rng = (HEADER_IDX + 1, i, last, i)
        if c == "Status":
            rules = STATUS_RULES
        elif c == "Severity":
            rules = SEVERITY_RULES
        else:
            rules = []
        for text, (bg, fg) in rules:
            ws.conditional_format(*rng, {"type": "text", "criteria": "containing", "value": text,
                                         "format": f(bg_color=bg, font_color=fg, bold=True)})
        if "Diff" in str(c):
            ws.conditional_format(*rng, {"type": "cell", "criteria": "!=", "value": 0,
                                         "format": f(font_color="#C0392B", bold=True)})


# --------------------------------------------------------------------------
# dashboard
# --------------------------------------------------------------------------
def write_dashboard(f, ws, wb, *, title: str, subtitle: str, kpis: List[tuple], summary_title: str,
                    spec: List[tuple], rows: List[list], link_sheets: Dict[str, str],
                    total_idx: Sequence[int], colors: List[str], chart1: dict,
                    chart2: Optional[dict], nav: List[tuple], inputs: List[dict], tip: str):
    ws.hide_gridlines(2)
    ws.set_zoom(95)
    ws.set_tab_color(DARK)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
    ws.set_column(0, NCOL - 1, 17)

    ws.merge_range(0, 0, 1, NCOL - 1, title,
                   f(bold=True, font_size=22, font_color="#FFFFFF", bg_color=BLUE,
                     valign="vcenter", indent=1))
    ws.set_row(0, 24)
    ws.set_row(1, 24)
    ws.merge_range(2, 0, 2, NCOL - 1, subtitle,
                   f(font_color="#55607A", bg_color=OFF, valign="vcenter", indent=1))
    ws.set_row(2, 22)

    sec = f(bold=True, font_size=13, font_color=DARK, bottom=2, bottom_color=BLUE)
    ws.merge_range(4, 0, 4, NCOL - 1, "Key figures", sec)
    card_l = f(font_size=10, font_color="#55607A", bg_color=OFF, border=1, border_color=LINE,
               align="center", valign="vcenter", text_wrap=True)
    card_v = f(bold=True, font_size=18, font_color=BLUE, bg_color=OFF, border=1, border_color=LINE,
               align="center", valign="vcenter")
    ws.set_row(5, 30)
    ws.set_row(6, 40)
    for k, (label, value) in enumerate(kpis[: NCOL // 2]):
        c0 = 2 * k
        ws.merge_range(5, c0, 5, c0 + 1, label, card_l)
        ws.merge_range(6, c0, 6, c0 + 1, value, card_v)

    ws.merge_range(8, 0, 8, NCOL - 1, summary_title, sec)
    hdr = f(bold=True, font_color="#FFFFFF", bg_color=BLUE, border=1, border_color="#FFFFFF",
            align="center", valign="vcenter", text_wrap=True)
    starts, c = [], 0
    for _, span, _k in spec:
        starts.append(c)
        c += span
    r = 9
    ws.set_row(r, 30)
    for (h, span, _k), c0 in zip(spec, starts):
        (ws.merge_range(r, c0, r, c0 + span - 1, h, hdr) if span > 1 else ws.write(r, c0, h, hdr))
    first_row = r + 1
    link_f = f(font_color=LINK, underline=1, bold=True, bg_color=OFF, border=1, border_color=LINE,
               valign="vcenter")
    txt_f = f(bg_color=OFF, border=1, border_color=LINE, valign="vcenter", text_wrap=True)
    int_f = f(bg_color=OFF, border=1, border_color=LINE, num_format="#,##0", valign="vcenter")
    mon_f = f(bg_color=OFF, border=1, border_color=LINE, num_format="#,##0.00;[Red]-#,##0.00",
              valign="vcenter")
    for row in rows:
        r += 1
        ws.set_row(r, 22)
        for (h, span, kind), c0, v in zip(spec, starts, row):
            fm = {"link": link_f, "text": txt_f, "int": int_f, "money": mon_f}[kind]
            if span > 1:
                ws.merge_range(r, c0, r, c0 + span - 1, "" if kind not in ("text", "link") else v, fm)
                if kind in ("int", "money"):
                    _put(ws, r, c0, v, fm)
            else:
                _put(ws, r, c0, v, fm)
            if kind == "link" and str(v) in link_sheets:
                ws.write_url(r, c0, _url(link_sheets[str(v)], FIRST_DATA_EXCEL_ROW), fm, string=str(v),
                             tip=f"Open the '{link_sheets[str(v)]}' sheet")
    last_row = r
    # totals
    if total_idx and rows:
        r += 1
        tot_f = f(bold=True, bg_color="#E1ECFB", border=1, border_color=LINE, valign="vcenter")
        tot_i = f(bold=True, bg_color="#E1ECFB", border=1, border_color=LINE, num_format="#,##0")
        tot_m = f(bold=True, bg_color="#E1ECFB", border=1, border_color=LINE,
                  num_format="#,##0.00;[Red]-#,##0.00")
        for j, ((h, span, kind), c0) in enumerate(zip(spec, starts)):
            if j == 0:
                v, fm = "Total", tot_f
            elif j in total_idx:
                v, fm = float(sum(row[j] for row in rows)), (tot_i if kind == "int" else tot_m)
            else:
                v, fm = "", tot_f
            if span > 1:
                ws.merge_range(r, c0, r, c0 + span - 1, v if isinstance(v, str) else "", fm)
                if not isinstance(v, str):
                    _put(ws, r, c0, v, fm)
            else:
                _put(ws, r, c0, v, fm)

    # charts
    r += 2
    sheet = ws.get_name()

    def rng(col_idx):
        c0 = starts[col_idx]
        return [sheet, first_row, c0, last_row, c0]

    ch1 = wb.add_chart({"type": chart1.get("type", "doughnut")})
    ch1.add_series({"name": chart1["title"], "categories": rng(chart1["cat"]),
                    "values": rng(chart1["val"]),
                    "points": [{"fill": {"color": col}} for col in colors],
                    "data_labels": {"value": True}})
    ch1.set_title({"name": chart1["title"], "name_font": {"size": 12, "color": DARK}})
    ch1.set_legend({"position": "right", "font": {"size": 9}})
    ch1.set_size({"width": 560, "height": 300})
    ch1.set_chartarea({"border": {"color": LINE}})
    ws.insert_chart(r, 0, ch1)
    if chart2:
        ch2 = wb.add_chart({"type": "column"})
        palette = [BLUE, "#9DB7E8", "#E6A700"]
        for k, vi in enumerate(chart2["vals"]):
            ch2.add_series({"name": [sheet, first_row - 1, starts[vi], first_row - 1, starts[vi]],
                            "categories": rng(chart2["cat"]), "values": rng(vi),
                            "fill": {"color": palette[k % 3]}})
        ch2.set_title({"name": chart2["title"], "name_font": {"size": 12, "color": DARK}})
        ch2.set_legend({"position": "bottom", "font": {"size": 9}})
        ch2.set_y_axis({"num_format": "#,##0", "major_gridlines": {"visible": True,
                                                                    "line": {"color": LINE}}})
        ch2.set_size({"width": 560, "height": 300})
        ch2.set_chartarea({"border": {"color": LINE}})
        ws.insert_chart(r, 5, ch2, {"x_offset": 30})
    r += 16

    # navigation
    ws.merge_range(r, 0, r, NCOL - 1, "Go to a sheet (click)", sec)
    nav_l = f(bold=True, font_color=LINK, underline=1, bg_color=OFF, border=1, border_color=LINE,
              valign="vcenter", indent=1)
    nav_t = f(font_color="#55607A", border=1, border_color=LINE, valign="vcenter", indent=1)
    for name, desc in nav:
        r += 1
        ws.set_row(r, 22)
        ws.merge_range(r, 0, r, 1, name, nav_l)
        ws.write_url(r, 0, _url(name, 1), nav_l, string=name)
        ws.merge_range(r, 2, r, NCOL - 1, desc, nav_t)

    # inputs used
    r += 2
    ws.merge_range(r, 0, r, NCOL - 1, "Input files and columns used (audit trail)", sec)
    in_h = f(bold=True, valign="vcenter")
    in_t = f(font_color="#55607A", text_wrap=True, valign="top")
    for info in inputs:
        r += 1
        ws.merge_range(r, 0, r, NCOL - 1,
                       f"{info['label']}: {info['filename']}  -  sheet '{info['sheet'] or 'CSV'}', "
                       f"header row {info['header_row']}, {info['rows']:,} rows", in_h)
        r += 1
        ws.set_row(r, 34)
        cols = "   |   ".join(f"{k} → {v}" for k, v in info["mapping"].items())
        ws.merge_range(r, 0, r, NCOL - 1, "Columns used:  " + cols, in_t)
    r += 2
    ws.merge_range(r, 0, r, NCOL - 1, tip, f(italic=True, font_color="#55607A", text_wrap=True))
    ws.set_row(r, 32)


# --------------------------------------------------------------------------
# generic reconciliation workbook (GST and TDS share it)
# --------------------------------------------------------------------------
def _build_recon(path, *, title, files_line, detail, status_sheet, summary, summary_spec,
                 summary_first_header, kpis, chart2_vals, extra_sheets, inputs, count_col):
    wb = xlsxwriter.Workbook(path, {"nan_inf_to_errors": True})
    wb.set_properties({"title": title, "author": "Audit Control Toolkit",
                       "comments": "Generated automatically"})
    f = _Formats(wb)
    main = "Reconciliation"
    present = [s for s in status_sheet if s != "Matched" and (detail["Status"] == s).any()]
    ws_dash = wb.add_worksheet("Dashboard")
    ws_main = wb.add_worksheet(main)
    ws_cat = {s: wb.add_worksheet(status_sheet[s]) for s in present}
    ws_extra = {name: wb.add_worksheet(name) for name, *_ in extra_sheets}

    # main-sheet row (Excel) for each detail row, and its row inside the status sheet
    pos_main = {i: FIRST_DATA_EXCEL_ROW + i for i in range(len(detail))}
    cat_frames, main_links = {}, {}
    cat_links = {s: {} for s in present}
    for s in present:
        sub = detail[detail["Status"] == s]
        cat_frames[s] = sub.reset_index(drop=True)
        for k, orig in enumerate(sub.index):
            main_links[orig] = _url(status_sheet[s], FIRST_DATA_EXCEL_ROW + k)
            cat_links[s][k] = _url(main, pos_main[orig])

    exceptions = int((detail["Status"] != "Matched").sum())
    write_data_sheet(f, ws_main, detail, title=f"{title}: all lines",
                     subtitle=f"{len(detail):,} lines, {exceptions:,} with discrepancies. Click a "
                              "Description to open its detail; use the ▼ arrows to filter or sort.",
                     tab_color=BLUE, link_col="Description", link_targets=main_links,
                     wrap_cols=["Description"], table_name="tbl_all")
    for s in present:
        write_data_sheet(f, ws_cat[s], cat_frames[s], title=f"{title}: {s}",
                         subtitle=f"{len(cat_frames[s]):,} {'entry' if len(cat_frames[s]) == 1 else 'entries'}. Click a Description to jump back "
                                  "to the same line on the Reconciliation sheet.",
                         tab_color=STATUS_COLOR.get(s, BLUE), link_col="Description",
                         link_targets=cat_links[s], wrap_cols=["Description"],
                         table_name="tbl_" + "".join(ch for ch in status_sheet[s] if ch.isalnum()))
    for name, df, sub in extra_sheets:
        write_data_sheet(f, ws_extra[name], df, title=f"{title}: {name}", subtitle=sub,
                         tab_color="#7D8FB3", table_name="tbl_" + "".join(ch for ch in name if ch.isalnum()))

    link_sheets = {s: status_sheet[s] for s in present}
    link_sheets["Matched"] = main
    rows = summary.values.tolist()
    colors = [STATUS_COLOR.get(s, BLUE) for s in summary["Status"]]
    nav = [("Reconciliation", "Every line with its status; click a Description to open the detail")]
    nav += [(status_sheet[s], f"{len(cat_frames[s]):,} {'entry' if len(cat_frames[s]) == 1 else 'entries'}: {s}")
            for s in present]
    nav += [(name, sub) for name, _df, sub in extra_sheets]
    write_dashboard(
        f, ws_dash, wb, title=title,
        subtitle=f"Generated {dt.datetime.now():%d-%b-%Y %H:%M}   •   {files_line}",
        kpis=kpis, summary_title="Result by status (click a status to open its sheet)",
        spec=summary_spec, rows=rows, link_sheets=link_sheets,
        total_idx=list(range(1, len(summary_spec))), colors=colors,
        chart1={"type": "doughnut", "title": "Lines by status", "cat": 0, "val": 1},
        chart2={"title": chart2_vals[0], "cat": 0, "vals": chart2_vals[1]},
        nav=nav, inputs=inputs,
        tip="Tip: on the Reconciliation sheet, click any Description to jump to that entry. Each detail "
            "sheet has a link back. Use the filter arrows in the table headers to sort and filter.   "
            "Thank you for using Audit Control Toolkit  ☺")
    ws_dash.activate()
    wb.close()


def _inr(x):
    return format_inr(x)


# --------------------------------------------------------------------------
# GST
# --------------------------------------------------------------------------
GST_SHEETS = {"Value Mismatch": "Value Mismatch", "In Books Only": "In Books Only",
              "In GSTR-2B Only": "In GSTR-2B Only",
              "Probable Match (Invoice No. differs)": "Probable Match", "Matched": "Reconciliation"}


def describe_gst(r) -> str:
    s = r["Status"]
    heads = [("taxable value", "Taxable Diff"), ("IGST", "IGST Diff"), ("CGST", "CGST Diff"), ("SGST", "SGST Diff")]
    extra = [x for x in str(r["Remarks"]).split("; ")
             if x and not x.endswith("differs") or x in ("GSTIN differs between books and GSTR-2B", "Supplier name differs")]
    if s == "Matched":
        return " | ".join(["GSTIN, invoice number and amounts agree."] + extra)
    if s == "In Books Only":
        base = (f"Booked in the purchase register but NOT found in GSTR-2B (checked on GSTIN, supplier name and "
                f"invoice number). ITC of {_inr(r['Tax (Books)'])} is at risk - follow up with the supplier.")
    elif s == "In GSTR-2B Only":
        base = (f"Reported by the supplier in GSTR-2B but NOT booked. ITC of "
                f"{_inr(r['Tax (GSTR-2B)'])} is available - verify the invoice and book it.")
    elif s.startswith("Probable"):
        base = (f"Same supplier and same amounts, but the invoice number differs "
                f"(Books: {r['Invoice No (Books)']} / GSTR-2B: {r['Invoice No (GSTR-2B)']}) - "
                f"confirm and correct.")
    else:
        parts = [f"{n} differs by {_inr(r[c])}" for n, c in heads if abs(r[c]) > 0]
        base = "Invoice found in both, but " + ", ".join(parts or ["values differ"]) + " (Books minus GSTR-2B)."
    return " | ".join([base] + extra)


def write_gst_report(path: str, res: dict, inputs: List[dict]):
    d = res["detail"].copy()
    d["Description"] = d.apply(describe_gst, axis=1)
    d = d.drop(columns="Remarks")
    k = res["kpis"]
    kpis = [("ITC as per books", format_inr(k["ITC as per books"], 0)),
            ("ITC as per GSTR-2B", format_inr(k["ITC as per GSTR-2B"], 0)),
            ("ITC at risk (books > 2B)", format_inr(k["ITC at risk (books > 2B)"], 0)),
            ("ITC in 2B not booked", format_inr(k["ITC in 2B not booked"], 0)),
            ("Match rate", f"{k['Match rate (% of book invoices)']:.1f}%")]
    spec = [("Status", 2, "link"), ("Invoices", 1, "int"), ("Taxable (Books)", 1, "money"),
            ("Taxable (GSTR-2B)", 1, "money"), ("Tax (Books)", 1, "money"),
            ("Tax (GSTR-2B)", 1, "money"), ("Tax Diff", 1, "money")]
    sup = res["supplier"]
    _build_recon(
        path, title="GST Reconciliation: Purchase Register vs GSTR-2B",
        files_line=" vs ".join(i["filename"] for i in inputs), detail=d, status_sheet=GST_SHEETS,
        summary=res["summary"], summary_spec=spec, summary_first_header="Status", kpis=kpis,
        chart2_vals=("Tax: Books vs GSTR-2B", [4, 5]),
        extra_sheets=[("Supplier Summary", sup,
                       "Supplier-wise totals - use this list to chase suppliers with the most exceptions.")],
        inputs=inputs, count_col="Invoices")


# --------------------------------------------------------------------------
# TDS
# --------------------------------------------------------------------------
TDS_SHEETS = {"Short Credit in 26AS": "Short Credit", "In Books Only": "In Books Only",
              "In 26AS Only": "In 26AS Only", "Excess in 26AS": "Excess in 26AS",
              "Amount Mismatch (TDS agrees)": "Amount Mismatch",
              "Section Differs (TDS agrees)": "Section Differs", "Matched": "Reconciliation"}


def describe_tds(r) -> str:
    s = r["Status"]
    if s == "Matched":
        return r["Remarks"]
    if s == "Short Credit in 26AS":
        base = (f"Books show TDS {_inr(r['TDS (Books)'])} but 26AS credits only {_inr(r['TDS (26AS)'])} "
                f"(short by {_inr(r['TDS Diff'])}). The deductor may not have deposited or reported "
                f"it - follow up.")
    elif s == "In Books Only":
        base = (f"This PAN is not in 26AS, but TDS of {_inr(r['TDS (Books)'])} is booked. "
                f"Verify with the deductor / TRACES before claiming credit.")
    elif s == "In 26AS Only":
        base = (f"26AS shows TDS of {_inr(r['TDS (26AS)'])} for this PAN but nothing is booked - "
                f"check for unbooked income or a missing entry.")
    elif s == "Excess in 26AS":
        base = (f"26AS credit exceeds books by {_inr(-r['TDS Diff'])} - check for unbooked income.")
    elif s.startswith("Amount"):
        base = (f"TDS agrees, but gross amount differs (Books {_inr(r['Gross (Books)'])} vs "
                f"26AS {_inr(r['Gross (26AS)'])}) - check timing or GST treatment.")
    else:
        base = (f"Totals agree, but the section differs (Books {r['Section (Books)']} vs "
                f"26AS {r['Section (26AS)']}) - check the classification.")
    extra = [x for x in str(r["Remarks"]).split("; ") if x and not x.startswith("Section differs")]
    return " | ".join([base] + extra)


def write_tds_report(path: str, res: dict, inputs: List[dict]):
    d = res["detail"].copy()
    d["Description"] = d.apply(describe_tds, axis=1)
    d = d.drop(columns="Remarks")
    k = res["kpis"]
    kpis = [("TDS as per books", format_inr(k["TDS as per books"], 0)),
            ("TDS as per 26AS", format_inr(k["TDS as per 26AS"], 0)),
            ("Credit at risk (books > 26AS)", format_inr(k["Credit at risk (books > 26AS)"], 0)),
            ("In 26AS, not in books", format_inr(k["In 26AS, not in books"], 0)),
            ("Match rate", f"{k['Match rate (% of PANs)']:.1f}%")]
    spec = [("Status", 2, "link"), ("PANs", 1, "int"), ("Gross (Books)", 1, "money"),
            ("Gross (26AS)", 1, "money"), ("TDS (Books)", 1, "money"),
            ("TDS (26AS)", 1, "money"), ("TDS Diff", 1, "money")]
    _build_recon(
        path, title="TDS Reconciliation: Books vs Form 26AS / AIS (matched on PAN)",
        files_line=" vs ".join(i["filename"] for i in inputs), detail=d, status_sheet=TDS_SHEETS,
        summary=res["summary"], summary_spec=spec, summary_first_header="Status", kpis=kpis,
        chart2_vals=("TDS: Books vs 26AS", [4, 5]), extra_sheets=[], inputs=inputs, count_col="PANs")


# --------------------------------------------------------------------------
# Cash
# --------------------------------------------------------------------------
def write_cash_report(path: str, res: dict, inputs: List[dict]):
    labels = res.get("labels", {})
    flagged = res["flagged"].reset_index(drop=True)
    pday = res["party_day"].reset_index(drop=True)
    pfy = res["party_fy"].reset_index(drop=True)
    rules = res["rule_summary"].reset_index(drop=True)

    day_row = {(r["Party Key"], pd.Timestamp(r["Date"]), r["Type"]): FIRST_DATA_EXCEL_ROW + i
               for i, r in pday.iterrows() if not _blank(r["Date"])}
    fy_row = {(r["Party Key"], r["FY"]): FIRST_DATA_EXCEL_ROW + i for i, r in pfy.iterrows()}
    rule_row = {r["Rule"]: FIRST_DATA_EXCEL_ROW + i for i, r in rules.iterrows()}

    desc, targets = [], {}
    for i, r in flagged.iterrows():
        codes = [c for c in str(r["Rules Triggered"]).split("; ") if c]
        desc.append("; ".join(f"{c}: {labels.get(c, ('', ''))[0]}" for c in codes))
        tgt = None
        if ("R2" in codes or "R3" in codes) and not _blank(r["Date"]):
            row = day_row.get((r["Party Key"], pd.Timestamp(r["Date"]).normalize(), r["Type"]))
            tgt = _url("Party-Day Aggregates", row) if row else None
        if tgt is None and "R5" in codes:
            row = fy_row.get((r["Party Key"], r["FY"]))
            tgt = _url("Party FY Totals", row) if row else None
        if tgt is None and codes:
            tgt = _url("Rule Guide", rule_row.get(codes[0], FIRST_DATA_EXCEL_ROW))
        if tgt:
            targets[i] = tgt
    show = flagged.drop(columns=["Party Key", "Party-Day Total", "Party FY Total", "FY"])
    show["Description"] = desc

    wb = xlsxwriter.Workbook(path, {"nan_inf_to_errors": True})
    wb.set_properties({"title": "High-Value Cash Transaction Screening", "author": "Audit Control Toolkit"})
    f = _Formats(wb)
    ws_d = wb.add_worksheet("Dashboard")
    ws_f = wb.add_worksheet("Flagged Transactions")
    ws_p = wb.add_worksheet("Party-Day Aggregates")
    ws_y = wb.add_worksheet("Party FY Totals")
    ws_r = wb.add_worksheet("Rule Guide")

    write_data_sheet(f, ws_f, show, title="High-value cash: flagged transactions",
                     subtitle=f"{len(show):,} flagged. Click a Description to open the supporting "
                              "party-day / party-year totals or the rule guide.",
                     tab_color="#D64545", link_col="Description", link_targets=targets,
                     wrap_cols=["Description", "Narration"], table_name="tbl_flagged")
    write_data_sheet(f, ws_p, pday.drop(columns="Party Key"),
                     title="Cash by party and day (rules R2 / R3)",
                     subtitle="Days on which one party's cash total crossed the daily limit.",
                     tab_color=BLUE, table_name="tbl_partyday")
    write_data_sheet(f, ws_y, pfy.drop(columns="Party Key"), title="Cash by party and financial year",
                     subtitle="All parties, largest first.", tab_color=BLUE, table_name="tbl_partyfy")
    write_data_sheet(f, ws_r, rules, title="Rule guide and results",
                     subtitle="What each rule tests and how many transactions it caught.",
                     tab_color="#7D8FB3", wrap_cols=["Description"], table_name="tbl_rules")

    k = res["kpis"]
    kpis = [("Cash transactions screened", f"{k['Cash transactions screened']:,}"),
            ("Cash value screened", format_inr(k["Cash value screened"], 0)),
            ("Flagged transactions", f"{k['Flagged transactions']:,}"),
            ("High severity", f"{k['High severity']:,}"),
            ("Flagged value", format_inr(k["Flagged value"], 0))]
    spec = [("Rule", 1, "link"), ("What it tests", 5, "text"), ("Severity", 1, "text"),
            ("Transactions", 1, "int"), ("Amount", 2, "money")]
    palette = ["#D64545", "#E6A700", "#F2994A", "#2F80ED", "#8E5BD1", "#2E9E5B", "#7D8FB3", "#55607A"]
    rows = rules[["Rule", "Description", "Severity", "Transactions", "Amount"]].values.tolist()
    write_dashboard(
        f, ws_d, wb, title="High-Value Cash Transaction Screening",
        subtitle=f"Generated {dt.datetime.now():%d-%b-%Y %H:%M}   •   " + ", ".join(i["filename"] for i in inputs),
        kpis=kpis, summary_title="Rules triggered (click a rule to open the rule guide)", spec=spec,
        rows=rows, link_sheets={r[0]: "Rule Guide" for r in rows}, total_idx=[3, 4],
        colors=palette[: len(rows)],
        chart1={"type": "doughnut", "title": "Flagged transactions by rule", "cat": 0, "val": 3},
        chart2={"title": "Cash amount caught by rule", "cat": 0, "vals": [4]},
        nav=[("Flagged Transactions", "Every flagged transaction; click a Description for its supporting detail"),
             ("Party-Day Aggregates", "Parties whose same-day cash total crossed the daily limit"),
             ("Party FY Totals", "Cash totals per party per financial year"),
             ("Rule Guide", "Meaning of each rule and its results")],
        inputs=inputs,
        tip="Tip: click a Description on the Flagged Transactions sheet to jump to its supporting totals. "
            "Use the filter arrows to sort by severity, party or amount.")
    ws_d.activate()
    wb.close()


# ============================================================================
# PART 6 - PIPELINE: read files -> reconcile -> write report
# ============================================================================

DEFAULT_SETTINGS = {
    "gst_tol": 1.0, "tds_tol": 1.0, "tds_amt_tol": 1.0,
    "hv": 200000.0, "dr": 200000.0, "dp": 10000.0, "ld": 20000.0,
    "ap": 1000000.0, "rf": 50000.0, "nt": 90.0, "dt": "Payment",
}

Resolver = Callable[[str, list, dict, dict], Optional[dict]]


def prepare_input(path: str, fields: dict, label: str, resolver: Optional[Resolver] = None,
                  force_review: bool = False) -> Optional[dict]:
    """Open a file, detect sheet/header/columns, let the user fix the mapping if needed.

    Returns None if the user cancelled the mapping dialog.
    """
    try:
        info = load_file(path, fields)
    except ImportError as exc:
        raise ValueError(f"{label}: this file type needs an extra component ({exc}). "
                         "Please save the file as .xlsx and try again.") from exc
    except Exception as exc:                                              # noqa: BLE001
        raise ValueError(f"{label}: could not open '{os.path.basename(path)}'. "
                         f"Is it open in another program, or damaged?\n\n{exc}") from exc
    if info["raw"].empty:
        raise ValueError(f"{label}: no data rows were found in '{info['filename']}'.")
    mapping = dict(info["guess"])
    missing = [n for n, s in fields.items() if s["required"] and not mapping.get(n)]
    if (missing or force_review) and resolver is not None:
        mapping = resolver(label, list(info["raw"].columns), fields, mapping)
        if mapping is None:
            return None
        missing = [n for n, s in fields.items() if s["required"] and not mapping.get(n)]
    if missing:
        names = ", ".join(fields[n]["label"] for n in missing)
        raise ValueError(f"{label}: could not find the column(s): {names}.")
    raw = info["raw"]
    is_total = raw.apply(lambda r: any(str(v).strip().lower() in ("total", "grand total", "totals", "sub total")
                                       for v in r), axis=1)
    df = standardize(raw[~is_total], mapping, fields)
    return {"label": label, "df": df, "filename": info["filename"], "sheet": info["sheet"],
            "header_row": info["header_row"], "rows": len(df),
            "mapping": {fields[n]["label"]: c for n, c in mapping.items() if c}}


def _out_path(out_dir: str, stem: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    return os.path.join(out_dir, f"{stem}_{dt.datetime.now():%Y%m%d_%H%M%S}.xlsx")


def make_report(kind: str, inputs: list, settings: dict, out_dir: str) -> str:
    """kind: 'gst' | 'tds' | 'cash'. Returns the path of the finished Excel report."""
    s = {**DEFAULT_SETTINGS, **settings}
    meta = [{k: v for k, v in i.items() if k != "df"} for i in inputs]
    if kind == "gst":
        res = reconcile_gst(inputs[0]["df"], inputs[1]["df"], s["gst_tol"])
        path = _out_path(out_dir, "GST_Reconciliation")
        write_gst_report(path, res, meta)
    elif kind == "tds":
        res = reconcile_tds(inputs[0]["df"], inputs[1]["df"], s["tds_tol"], s["tds_amt_tol"])
        path = _out_path(out_dir, "TDS_Reconciliation")
        write_tds_report(path, res, meta)
    elif kind == "cash":
        rules = CashRules(s["hv"], s["dr"], s["dp"], s["ld"], s["ap"], s["rf"], s["nt"], s["dt"])
        res = run_cash_check(inputs[0]["df"], rules)
        if res["kpis"]["Cash transactions screened"] == 0:
            raise ValueError("No cash transactions with an amount were found in the file. Check the "
                             "Amount / Debit / Credit columns and the Mode column (rows must say 'cash').")
        path = _out_path(out_dir, "HighValue_Cash_Report")
        write_cash_report(path, res, meta)
    else:
        raise ValueError(f"Unknown report type: {kind}")
    return path


# ============================================================================
# PART 7 - SAMPLE DATA (for the 'Load sample files' button)
# ============================================================================

SUPPLIERS = [
    ("27AABCU9603R1ZM", "Apex Steel Pvt Ltd"), ("29AAACB1234F1Z5", "Bharat Components"),
    ("07AAECS4455K1ZP", "Sigma Packaging"), ("33AAHCT7788M1Z2", "Tamil Tools Ltd"),
    ("24AAACR5055K1ZB", "Reliable Chemicals"), ("06AABCD3344E1ZQ", "Delta Logistics"),
    ("09AAFCG6677H1ZA", "Gangetic Foods"), ("19AAECK8899L1ZR", "Kolkata Textiles"),
]
HOME_STATE = "27"


def _tax(gstin: str, taxable: float):
    if gstin.startswith(HOME_STATE):
        half = round(taxable * 0.09, 2)
        return 0.0, half, half
    return round(taxable * 0.18, 2), 0.0, 0.0


def gst_samples():
    rows = []
    for i in range(60):
        gstin, name = SUPPLIERS[i % len(SUPPLIERS)]
        taxable = float(12000 + 2713 * i + (i % 7) * 100)
        igst, cgst, sgst = _tax(gstin, taxable)
        rows.append({"gstin": gstin, "name": name, "inv": f"INV-{i + 1:04d}",
                     "date": date(2026, 4, 1) + timedelta(days=4 * i),
                     "taxable": taxable, "igst": igst, "cgst": cgst, "sgst": sgst})
    books = [dict(r) for r in rows]
    books[13]["gstin"] = ""                                          # GSTIN missing in books
    books.append(dict(rows[20]))                                    # duplicate booking
    books.append({"gstin": "27AABCU9603R1Z", "name": "Typo GSTIN Co", "inv": "TY-1",
                  "date": date(2026, 11, 2), "taxable": 9999.0, "igst": 0.0,
                  "cgst": 899.91, "sgst": 899.91})                  # invalid GSTIN

    g2b = []
    for i, r in enumerate(rows):
        if i in range(0, 5):                                        # not in 2B -> books only
            continue
        r = dict(r)
        if i in range(5, 9):                                        # value mismatch
            r["taxable"] -= 1000.0
            r["igst"], r["cgst"], r["sgst"] = _tax(r["gstin"], r["taxable"])
        if i in (9, 10, 11):                                        # format differs, still matches
            r["inv"] = f"INV{i + 1}"
        if i in (14, 15):                                           # name in capitals
            r["name"] = r["name"].upper()
        if i == 12:                                                 # different number -> probable
            r["inv"] = "XYZ/12/2026"
        g2b.append(r)
    for k, (gstin, name) in enumerate(SUPPLIERS[:3]):               # in 2B only
        taxable = 77777.0 + k * 1111
        igst, cgst, sgst = _tax(gstin, taxable)
        g2b.append({"gstin": gstin, "name": name, "inv": f"NEW-{k + 1}",
                    "date": date(2026, 10, 5), "taxable": taxable,
                    "igst": igst, "cgst": cgst, "sgst": sgst})

    books_df = pd.DataFrame(books).rename(columns={
        "gstin": "Supplier GSTIN", "name": "Supplier Name", "inv": "Invoice No", "date": "Invoice Date",
        "taxable": "Taxable Value", "igst": "IGST", "cgst": "CGST", "sgst": "SGST"})
    g2b_df = pd.DataFrame(g2b).rename(columns={
        "gstin": "GSTIN of supplier", "name": "Trade/Legal name", "inv": "Invoice number",
        "date": "Invoice Date", "taxable": "Taxable Value (₹)", "igst": "Integrated Tax (₹)",
        "cgst": "Central Tax (₹)", "sgst": "State/UT Tax (₹)"})
    g2b_df["Invoice Date"] = pd.to_datetime(g2b_df["Invoice Date"]).dt.strftime("%d-%m-%Y")
    return books_df, g2b_df


def tds_samples():
    books = [
        ("AABCA1234A", "Alpha Infra Ltd", "194C", 500000, 10000),
        ("AABCB2345B", "Beta Services", "194J", 300000, 30000),
        ("AABCG3456C", "Gamma Traders", "194H", 200000, 4000),
        ("AABCD4567D", "Delta Tech", "194J", 150000, 7500),
        ("AABCE5678E", "Epsilon Rentals", "194I", 240000, 24000),
        ("AABCZ6789F", "Zeta Logistics", "194C", 100000, 2000),
        ("AABCT7890H", "Theta Pharma", "194Q", 1000000, 1000),
        ("AABCI8901J", "Iota Foods", "194C", 120000, 2400),
        ("ABC123", "Kappa Co (bad PAN)", "194C", 50000, 1000),
    ]
    ais = [
        ("AABCA1234A", "ALPHA INFRA LTD", "194C", 500000, 10000),
        ("AABCB2345B", "BETA SERVICES", "194J", 300000, 27000),      # short credit
        ("AABCG3456C", "GAMMA TRADERS", "194H", 200000, 4000),
        ("AABCE5678E", "EPSILON RENTALS", "194J", 240000, 24000),    # same totals, different section
        ("AABCZ6789F", "ZETA LOGISTICS", "194C", 60000, 1200),       # two entries, same total
        ("AABCZ6789F", "ZETA LOGISTICS", "194C", 40000, 800),
        ("AABCE9012G", "ETA CONSULTANTS", "194J", 80000, 8000),      # only in 26AS
        ("AABCT7890H", "THETA PHARMA", "194Q", 1000000, 1500),       # excess in 26AS
        ("AABCI8901J", "IOTA FOODS", "194C", 125000, 2400),          # amount differs only
    ]
    books_df = pd.DataFrame(books, columns=["PAN", "Party Name", "Section", "Gross Amount", "TDS Amount"])
    ais_df = pd.DataFrame(ais, columns=["PAN of Deductee", "Name", "Section",
                                        "Amount Paid/Credited", "Tax Deducted"])
    return books_df, ais_df


def cash_samples():
    rows = []
    start = date(2026, 4, 1)
    for i in range(80):                                             # clean small payments
        rows.append((start + timedelta(days=i), f"Vendor {i % 30 + 1:02d}", "", f"V{i + 1:04d}",
                     "Payment", "Cash", 500 + (i * 377) % 8500, "Petty expenses"))
    extra = [
        (date(2026, 6, 10), "Sharma Enterprises", "ABCPS1234D", "R001", "Receipt", "Cash", 250000, "Sale of goods"),
        (date(2026, 7, 15), "Kumar & Sons", "", "R002", "Receipt", "Cash", 79500, "Sale - part 1"),
        (date(2026, 7, 15), "Kumar & Sons", "", "R003", "Receipt", "Cash", 80250, "Sale - part 2"),
        (date(2026, 7, 15), "Kumar & Sons", "", "R004", "Receipt", "Cash", 81000, "Sale - part 3"),
        (date(2026, 8, 2), "Verma Traders", "", "R005", "Receipt", "Cash", 195000, "Sale of goods"),
        (date(2026, 9, 5), "Raj Contractors", "", "P101", "Payment", "Cash", 45000, "Labour charges"),
        (date(2026, 9, 20), "Mehta Finance", "", "P102", "Payment", "Cash", 100000, "Repayment of loan"),
        (date(2026, 10, 3), "Director Mr. A", "", "R006", "Receipt", "Cash", 60000, "Cash deposit from director - loan"),
        (date(2026, 10, 9), "", "", "P103", "Payment", "Cash", 5000, "Unknown payee"),
    ]
    rows += extra
    for k in range(12):                                             # many mid-size receipts, FY total > 10 lakh
        rows.append((date(2026, 4, 10) + timedelta(days=15 * k), "Big Retail Co", "", f"R2{k:02d}",
                     "Receipt", "Cash", 95000, "Retail sales"))
    for k in range(5):                                              # bank rows - must be ignored
        rows.append((date(2026, 11, 1) + timedelta(days=k), "Bank Customer", "", f"B{k}",
                     "Receipt", "NEFT", 500000, "NEFT receipt"))
    return pd.DataFrame(rows, columns=["Date", "Particulars", "PAN", "Voucher No", "Type", "Mode",
                                       "Amount", "Narration"])


def make_samples() -> Dict[str, bytes]:
    """filename -> file bytes (mix of .xlsx and .csv on purpose)."""
    def xlsx(df):
        buf = io.BytesIO()
        df.to_excel(buf, index=False)
        return buf.getvalue()

    gb, g2 = gst_samples()
    tb, ta = tds_samples()
    return {
        "gst_purchase_register.xlsx": xlsx(gb),
        "gstr2b_download.csv": g2.to_csv(index=False).encode("utf-8"),
        "tds_books.xlsx": xlsx(tb),
        "form26as.csv": ta.to_csv(index=False).encode("utf-8"),
        "cash_book.xlsx": xlsx(cash_samples()),
    }




# ============================================================================
# PART 8 - THE WINDOW (front page with upload boxes under each tool)
# ============================================================================

TEXT, MUTED, OK_GREEN = "#1B2430", "#55607A", "#146C2E"
FONT = "Segoe UI"
FILETYPES = [("Excel or CSV", "*.xlsx *.xlsm *.xls *.csv"), ("All files", "*.*")]
NONE_OPTION = "— not in my file —"


def reports_folder() -> Path:
    base = Path(__file__).resolve().parent / "Reports"
    try:
        base.mkdir(parents=True, exist_ok=True)
        probe = base / ".write_test"
        probe.write_text("x")
        probe.unlink()
        return base
    except OSError:
        alt = Path.home() / "Audit_Toolkit_Reports"
        alt.mkdir(parents=True, exist_ok=True)
        return alt


def open_path(path) -> None:
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)                                    # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def make_button(parent, text, command, primary=True, **kw):
    bg, fg = (BLUE, "white") if primary else ("white", BLUE)
    hover = DARK if primary else OFF
    b = tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=hover,
                  activeforeground="white" if primary else DARK, font=(FONT, 10, "bold"),
                  relief="flat" if primary else "solid", bd=0 if primary else 1, cursor="hand2",
                  padx=14, pady=8, **kw)
    b.bind("<Enter>", lambda _e: b.config(bg=hover) if str(b["state"]) != "disabled" else None)
    b.bind("<Leave>", lambda _e: b.config(bg=bg))
    return b


# --------------------------------------------------------------------------
# dialogs
# --------------------------------------------------------------------------
class MappingDialog(tk.Toplevel):
    """Shown only when a required column could not be recognised (or the user asked to review)."""

    def __init__(self, parent, label, columns, fields, guess):
        super().__init__(parent)
        self.title(f"Match the columns: {label}")
        self.configure(bg="white", padx=22, pady=18)
        self.transient(parent)
        self.result = None
        tk.Label(self, text=f"{label}: which column is which?", bg="white", fg=DARK,
                 font=(FONT, 13, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        tk.Label(self, text="Fields marked * are required. Pick the matching column from your file.",
                 bg="white", fg=MUTED, font=(FONT, 9)).grid(row=1, column=0, columnspan=2, sticky="w",
                                                           pady=(0, 10))
        options = [NONE_OPTION] + list(columns)
        self.vars = {}
        for i, (name, spec) in enumerate(fields.items(), start=2):
            tk.Label(self, text=spec["label"] + (" *" if spec["required"] else ""), bg="white",
                     fg=TEXT, font=(FONT, 10), anchor="w").grid(row=i, column=0, sticky="w", pady=4)
            var = tk.StringVar(value=guess.get(name) or NONE_OPTION)
            ttk.Combobox(self, textvariable=var, values=options, state="readonly",
                         width=38).grid(row=i, column=1, sticky="w", padx=(14, 0), pady=4)
            self.vars[name] = var
        self.fields = fields
        bar = tk.Frame(self, bg="white")
        bar.grid(row=len(fields) + 2, column=0, columnspan=2, sticky="e", pady=(16, 0))
        make_button(bar, "Cancel", self.destroy, primary=False).pack(side="right", padx=(8, 0))
        make_button(bar, "Continue", self._ok).pack(side="right")
        self.grab_set()
        self.focus_set()

    def _ok(self):
        mapping = {n: (None if v.get() == NONE_OPTION else v.get()) for n, v in self.vars.items()}
        missing = [self.fields[n]["label"] for n, spec in self.fields.items()
                   if spec["required"] and not mapping[n]]
        if missing:
            messagebox.showwarning("Required column", "Please choose: " + ", ".join(missing), parent=self)
            return
        self.result = mapping
        self.destroy()

    def show(self):
        self.wait_window(self)
        return self.result


class SettingsDialog(tk.Toplevel):
    ROWS = [
        ("GST reconciliation", None),
        ("gst_tol", "Rounding tolerance (₹)"),
        ("TDS reconciliation", None),
        ("tds_tol", "TDS tolerance (₹)"),
        ("tds_amt_tol", "Gross amount tolerance (₹)"),
        ("High-value cash thresholds", None),
        ("hv", "R1  Single cash transaction ≥ (₹)"),
        ("dr", "R2  Cash received per party per day ≥ (₹)"),
        ("dp", "R3  Cash paid per party per day > (₹)"),
        ("ld", "R4  Cash loan / deposit ≥ (₹)"),
        ("ap", "R5  Cash per party per financial year ≥ (₹)"),
        ("rf", "R6  Round-figure cash transaction ≥ (₹)"),
        ("nt", "R7  'Just below limit' starts at (% of R2)"),
    ]

    def __init__(self, parent, settings):
        super().__init__(parent)
        self.title("Settings")
        self.configure(bg="white", padx=22, pady=18)
        self.transient(parent)
        self.settings, self.vars = settings, {}
        r = 0
        for key, label in self.ROWS:
            if label is None:
                tk.Label(self, text=key, bg="white", fg=DARK, font=(FONT, 11, "bold")
                         ).grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 2))
            else:
                tk.Label(self, text=label, bg="white", fg=TEXT, font=(FONT, 10)
                         ).grid(row=r, column=0, sticky="w", pady=3)
                var = tk.StringVar(value=f"{settings[key]:.10g}")
                tk.Entry(self, textvariable=var, width=16, relief="solid", bd=1
                         ).grid(row=r, column=1, padx=(14, 0), pady=3)
                self.vars[key] = var
            r += 1
        tk.Label(self, text="Direction when the cash file has no Type / Debit / Credit", bg="white",
                 fg=TEXT, font=(FONT, 10)).grid(row=r, column=0, sticky="w", pady=3)
        self.dir_var = tk.StringVar(value=settings["dt"])
        ttk.Combobox(self, textvariable=self.dir_var, values=["Payment", "Receipt"], state="readonly",
                     width=14).grid(row=r, column=1, padx=(14, 0))
        tk.Label(self, text="Defaults follow the Income-tax Act, 1961 limits. Confirm the provisions that "
                            "apply to your period before relying on a report.", bg="white", fg=MUTED,
                 font=(FONT, 9), wraplength=430, justify="left"
                 ).grid(row=r + 1, column=0, columnspan=2, sticky="w", pady=(12, 0))
        bar = tk.Frame(self, bg="white")
        bar.grid(row=r + 2, column=0, columnspan=2, sticky="e", pady=(14, 0))
        make_button(bar, "Cancel", self.destroy, primary=False).pack(side="right", padx=(8, 0))
        make_button(bar, "Save", self._save).pack(side="right")
        self.grab_set()

    def _save(self):
        try:
            new = {k: float(v.get().replace(",", "")) for k, v in self.vars.items()}
        except ValueError:
            messagebox.showwarning("Settings", "Please enter numbers only.", parent=self)
            return
        self.settings.update(new)
        self.settings["dt"] = self.dir_var.get()
        self.destroy()


# --------------------------------------------------------------------------
# main window
# --------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Audit Control Toolkit")
        self.geometry("1320x820")
        self.minsize(1240, 740)
        self.configure(bg="white")
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Blue.Horizontal.TProgressbar", troughcolor=LINE, background=BLUE,
                        bordercolor=LINE, lightcolor=BLUE, darkcolor=BLUE)
        self.paths, self.name_labels, self.run_buttons = {}, {}, []
        self.settings = dict(DEFAULT_SETTINGS)
        self.review = tk.BooleanVar(value=False)
        self.reports_dir = reports_folder()
        self.last_report = None
        self._build_header()
        self._build_footer()
        self._build_body()

    # ---------------- layout ----------------
    def _build_header(self):
        hour = dt.datetime.now().hour
        hello = ("Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening")
        sun = "☀" if hour < 17 else "☾"
        bar = tk.Frame(self, bg=BLUE)
        bar.pack(fill="x")
        tk.Label(bar, text=f"{sun}  {hello}!  Welcome to your Audit Control Toolkit", bg=BLUE, fg="white",
                 font=(FONT, 22, "bold"), anchor="w", padx=26).pack(fill="x", pady=(16, 0))
        tk.Label(bar, text="GST reconciliation   ✦   TDS reconciliation   ✦   High-value cash transactions"
                           "   ✦   Fewer hours of ticking, more time for a cup of tea  ☺",
                 bg=BLUE, fg="#DCE8FF", font=(FONT, 11), anchor="w", padx=28).pack(fill="x", pady=(2, 8))
        tk.Frame(bar, bg="#F5B83D", height=4).pack(fill="x")          # warm accent line

    def _build_body(self):
        body = tk.Frame(self, bg="white")
        body.pack(fill="both", expand=True)

        # ---- LEFT-HAND SIDE PANEL: the three buttons, stacked from the top-left corner ----
        side = tk.Frame(body, bg=DARK, width=220)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="MENU", bg=DARK, fg="#DCE8FF", font=(FONT, 10, "bold"), anchor="w",
                 padx=18).pack(fill="x", pady=(18, 6))
        for text, command in (("Load sample files", self.load_samples),
                              ("Settings", self.open_settings),
                              ("Open reports folder", lambda: open_path(self.reports_dir))):
            make_button(side, text, command, primary=False).pack(fill="x", padx=16, pady=6)
        tips = ["Tip: tick 'Review column matching' if your sheet has unusual headings.",
                "Tip: click any blue Description in the report to jump straight to the entry.",
                "Tip: GST matching uses GSTIN, supplier name and invoice number - never the date.",
                "Tip: try 'Load sample files' to see how the report looks in one click.",
                "Fun fact: a well-kept ledger is the best friend of every auditor  ☺"]
        tk.Label(side, text="✦  " + tips[dt.date.today().toordinal() % len(tips)], bg=DARK, fg="#DCE8FF",
                 font=(FONT, 9), wraplength=185, justify="left", anchor="w").pack(side="bottom", fill="x",
                                                                                  padx=18, pady=18)

        # ---- right-hand side: how-it-works line, then the three tools with their upload boxes ----
        main = tk.Frame(body, bg="white")
        main.pack(side="left", fill="both", expand=True)
        tip = tk.Frame(main, bg=OFF, highlightbackground=LINE, highlightthickness=1)
        tip.pack(fill="x", padx=18, pady=(14, 4))
        tk.Label(tip, text="Three easy steps:   ①  Upload your Excel / CSV sheets under a tool    "
                           "②  Click the big blue button    ③  Sit back - your finished Excel report opens by itself  ☺",
                 bg=OFF, fg=TEXT, font=(FONT, 10), anchor="w", padx=14, pady=9).pack(fill="x")
        self._build_cards(main)

    def _build_cards(self, parent):
        wrap = tk.Frame(parent, bg="white")
        wrap.pack(fill="both", expand=True, padx=8, pady=4)
        for c in range(3):
            wrap.grid_columnconfigure(c, weight=1, uniform="cards")
        wrap.grid_rowconfigure(0, weight=1)

        c1 = self._card(wrap, 0, "GST Reconciliation",
                        "Purchase register vs GSTR-2B. Finds ITC booked but missing in 2B, value "
                        "mismatches, probable matches, duplicates and invalid GSTINs.")
        self._run_button(c1, "Match my GST now  ▶", self.run_gst)
        self._slot(c1, "1.  Purchase register (your books)", "gst_books")
        self._slot(c1, "2.  GSTR-2B / GSTR-2A (GST portal)", "gst_2b")

        c2 = self._card(wrap, 1, "TDS Reconciliation",
                        "Books vs Form 26AS / AIS, matched on PAN. Finds short credit, excess credit, "
                        "unbooked entries, amount and section differences.")
        self._run_button(c2, "Match my TDS now  ▶", self.run_tds)
        self._slot(c2, "1.  TDS as per your books", "tds_books")
        self._slot(c2, "2.  Form 26AS / AIS data", "tds_26as")

        c3 = self._card(wrap, 2, "High-Value Cash Transactions",
                        "Screens a cash book or ledger for large single transactions, same-day totals, "
                        "loans / deposits in cash, round figures and splitting.")
        self._run_button(c3, "Screen my cash entries  ▶", self.run_cash)
        self._slot(c3, "1.  Cash book / cash ledger", "cash")
        make_button(c3, "Change thresholds…", self.open_settings, primary=False).pack(
            anchor="w", padx=14, pady=(8, 0))

    def _card(self, parent, col, title, blurb):
        card = tk.Frame(parent, bg=OFF, highlightbackground=LINE, highlightthickness=1)
        card.grid(row=0, column=col, sticky="nsew", padx=10, pady=8)
        tk.Frame(card, bg=["#F5B83D", "#2E9E5B", "#D64545"][col], height=5).pack(fill="x")   # colour stripe
        tk.Label(card, text=["₹  ", "✔  ", "★  "][col] + title, bg=BLUE, fg="white", font=(FONT, 15, "bold"),
                 anchor="w", padx=16, pady=11).pack(fill="x")
        tk.Label(card, text=blurb, bg=OFF, fg=MUTED, font=(FONT, 10), justify="left", wraplength=280,
                 anchor="w", padx=16, pady=10).pack(fill="x")
        tk.Frame(card, bg=LINE, height=1).pack(fill="x", padx=16)
        tk.Label(card, text="DROP YOUR SHEETS IN THE BOXES BELOW  ▼", bg=OFF, fg=DARK, font=(FONT, 9, "bold"),
                 anchor="w", padx=16).pack(fill="x", pady=(10, 2))
        return card

    def _run_button(self, card, text, command):
        b = make_button(card, text, command)
        b.pack(side="bottom", fill="x", padx=16, pady=(8, 16))
        self.run_buttons.append(b)

    def _slot(self, card, label, key):
        box = tk.Frame(card, bg="white", highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="x", padx=16, pady=6)
        tk.Label(box, text=label, bg="white", fg=TEXT, font=(FONT, 10, "bold"), anchor="w"
                 ).pack(fill="x", padx=12, pady=(10, 0))
        name = tk.Label(box, text="Waiting for your file…", bg="white", fg=MUTED, font=(FONT, 9),
                        anchor="w", justify="left", wraplength=270)
        name.pack(fill="x", padx=12, pady=(2, 4))
        make_button(box, "Browse…  (Excel / CSV)", lambda k=key: self.browse(k), primary=False
                    ).pack(anchor="w", padx=12, pady=(0, 12))
        self.name_labels[key] = name

    def _build_footer(self):
        foot = tk.Frame(self, bg=OFF, highlightbackground=LINE, highlightthickness=1)
        foot.pack(fill="x", side="bottom")
        left = tk.Frame(foot, bg=OFF)
        left.pack(side="left", fill="x", expand=True, padx=16, pady=10)
        self.status = tk.Label(left, text=f"Reports are saved in: {self.reports_dir}", bg=OFF, fg=MUTED,
                               font=(FONT, 9), anchor="w")
        self.status.pack(fill="x")
        self.progress = ttk.Progressbar(left, mode="indeterminate", style="Blue.Horizontal.TProgressbar")
        right = tk.Frame(foot, bg=OFF)
        right.pack(side="right", padx=12, pady=8)
        tk.Checkbutton(right, text="Review column matching before running", variable=self.review,
                       bg=OFF, activebackground=OFF, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=8)

    # ---------------- actions ----------------
    def browse(self, key):
        path = filedialog.askopenfilename(title="Choose your Excel or CSV file", filetypes=FILETYPES)
        if path:
            self._set_path(key, path)

    def _set_path(self, key, path):
        self.paths[key] = path
        self.name_labels[key].config(text="✓  " + os.path.basename(path), fg=OK_GREEN)

    def open_settings(self):
        SettingsDialog(self, self.settings)

    def load_samples(self):
        folder = self.reports_dir / "Sample_Files"
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in make_samples().items():
            (folder / name).write_bytes(data)
        for key, fname in {"gst_books": "gst_purchase_register.xlsx", "gst_2b": "gstr2b_download.csv",
                           "tds_books": "tds_books.xlsx", "tds_26as": "form26as.csv",
                           "cash": "cash_book.xlsx"}.items():
            self._set_path(key, str(folder / fname))
        messagebox.showinfo("Sample files loaded  ☺",
                            "Demo files are now in every upload box.\nClick the big blue button under any tool and watch the magic.")

    def _resolver(self, label, columns, fields, guess):
        return MappingDialog(self, label, columns, fields, guess).show()

    def _need(self, *keys):
        for k in keys:
            p = self.paths.get(k)
            if not p or not os.path.exists(p):
                messagebox.showwarning("Upload needed",
                                       "Please upload all the sheets for this tool first "
                                       "(use the Browse buttons in the box).")
                return False
        return True

    def _load(self, key, fields, label):
        return prepare_input(self.paths[key], fields, label, self._resolver, self.review.get())

    def run_gst(self):
        if self._need("gst_books", "gst_2b"):
            self._launch("gst", [("gst_books", GST_FIELDS, "Purchase register"),
                                 ("gst_2b", GST_FIELDS, "GSTR-2B")], "GST reconciliation")

    def run_tds(self):
        if self._need("tds_books", "tds_26as"):
            self._launch("tds", [("tds_books", TDS_FIELDS, "TDS as per books"),
                                 ("tds_26as", TDS_FIELDS, "Form 26AS / AIS")], "TDS reconciliation")

    def run_cash(self):
        if self._need("cash"):
            self._launch("cash", [("cash", CASH_FIELDS, "Cash book")], "cash screening")

    def _launch(self, kind, specs, name):
        self._busy(True, "Opening your files and finding the right columns…")
        try:
            inputs = []
            for key, fields, label in specs:
                item = self._load(key, fields, label)
                if item is None:                                   # cancelled in the mapping dialog
                    self._busy(False)
                    return
                inputs.append(item)
        except Exception as exc:                                   # noqa: BLE001
            self._fail(exc)
            return
        self._busy(True, f"Crunching the numbers for your {name} - one moment…")
        q: queue.Queue = queue.Queue()

        def work():
            try:
                q.put(("ok", make_report(kind, inputs, dict(self.settings), str(self.reports_dir))))
            except Exception as exc:                               # noqa: BLE001
                q.put(("err", exc, traceback.format_exc()))

        threading.Thread(target=work, daemon=True).start()
        self.after(150, lambda: self._poll(q))

    def _poll(self, q):
        try:
            msg = q.get_nowait()
        except queue.Empty:
            self.after(150, lambda: self._poll(q))
            return
        if msg[0] == "ok":
            self.last_report = msg[1]
            self._busy(False, f"✔  All done! Your report is opening now - well done!   ({msg[1]})")
            try:
                open_path(msg[1])
            except Exception:                                      # noqa: BLE001
                messagebox.showinfo("Report ready", f"Your report is saved at:\n{msg[1]}")
        else:
            self._fail(msg[1], msg[2])

    def _busy(self, on, text=None):
        if text:
            self.status.config(text=text)
        for b in self.run_buttons:
            b.config(state="disabled" if on else "normal")
        if on:
            self.progress.pack(fill="x", pady=(4, 0))
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.pack_forget()
        self.update_idletasks()

    def _fail(self, exc, details=None):
        self._busy(False, "Oops - something needs your attention. Please read the message.")
        if isinstance(exc, ValueError):
            messagebox.showerror("Please check your file", str(exc))
            return
        log = self.reports_dir / "error_log.txt"
        try:
            log.write_text(details or "".join(traceback.format_exception(exc)), encoding="utf-8")
        except OSError:
            pass
        messagebox.showerror("Something went wrong",
                             f"{type(exc).__name__}: {exc}\n\nDetails were saved to:\n{log}")

    def report_callback_exception(self, exc, val, tb):
        self._fail(val, "".join(traceback.format_exception(exc, val, tb)))




# ============================================================================
# START
# ============================================================================
def main():
    try:                                    # crisp text on high-DPI Windows screens
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:                       # noqa: BLE001
        pass
    App().mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:                       # noqa: BLE001
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("Audit Control Toolkit",
                                 "The program could not start:\n\n" + traceback.format_exc()[-900:])
        except Exception:                   # noqa: BLE001
            pass
