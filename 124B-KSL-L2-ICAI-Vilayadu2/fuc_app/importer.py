"""Excel import with column mapping + error report, and blank template export."""
import re
from decimal import Decimal

import openpyxl

from .schema import (SYNONYMS, TABLES, DOC_TYPES, HEADS, HEAD_ADMIN)
from .util import D, is_number, to_date, iso


def numstr(v):
    d = D(v)
    s = f"{d:f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def read_grid(path, sheet):
    """Rows of cell values. Formula cells use the cached value, else a safe evaluation of the formula."""
    wbv = openpyxl.load_workbook(path, data_only=True, read_only=False)
    wbf = openpyxl.load_workbook(path, data_only=False, read_only=False)
    wv, wf = wbv[sheet], wbf[sheet]
    grid = []
    for rv, rf in zip(wv.iter_rows(), wf.iter_rows()):
        row = []
        for cv, cf in zip(rv, rf):
            v = cv.value
            if v is None and isinstance(cf.value, str) and cf.value.startswith("="):
                v = cf.value if is_number(cf.value) else None
            row.append(v)
        grid.append(row)
    return grid


def sheet_names(path):
    return openpyxl.load_workbook(path, read_only=True).sheetnames


def _clean(h):
    return re.sub(r"\s+", " ", str(h or "").strip().lower())


def auto_map(headers, kind):
    """headers: list of header strings -> {field_key: column_index}."""
    heads = [_clean(h) for h in headers]
    taken, mapping = set(), {}
    for key, syns in SYNONYMS[kind].items():
        done = False
        for syn in syns:
            rx = re.compile(r"(?<![a-z])" + re.escape(syn) + r"(?![a-z])")
            for i, h in enumerate(heads):
                if i not in taken and h and rx.search(h):
                    mapping[key] = i
                    taken.add(i)
                    done = True
                    break
            if done:
                break
    return mapping


def detect_header(grid, kind, scan=25):
    best = (0, -1, {})
    for ri, row in enumerate(grid[:scan]):
        m = auto_map(row, kind)
        if len(m) > best[0]:
            best = (len(m), ri, m)
    return best[1], best[2]


def _norm_doctype(v):
    s = str(v or "").strip()
    for d in DOC_TYPES:
        if s.lower() == d.lower():
            return d
    low = s.lower()
    if "hr" in low and "polic" in low:
        return "HR Cost Policy"
    if "mail" in low:
        return "Mail Confirmation"
    if "voucher" in low:
        return "Payment Voucher"
    if "cash" in low:
        return "Cash Memo"
    return s


def _text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def import_table(kind, grid, header_row, mapping):
    """kind: vouching | receipts. Returns (rows, report) where report = list of (excel_row, message)."""
    cols = {c[0]: c for c in TABLES[kind]}
    rows, report = [], []
    for ri in range(header_row + 1, len(grid)):
        raw = grid[ri]
        get = lambda k: raw[mapping[k]] if k in mapping and mapping[k] < len(raw) else None
        if all(v is None or str(v).strip() == "" for v in raw):
            continue
        row = {k: ("" if c[3] != "bool" else False) for k, c in cols.items()}
        for k in mapping:
            v = get(k)
            typ = cols[k][3] if k in cols else "text"
            if typ == "num":
                if v not in (None, "") and not is_number(v):
                    report.append((ri + 1, f"{cols[k][1]}: '{v}' is not a number"))
                row[k] = numstr(v) if is_number(v) else ""
            elif typ == "date":
                d = to_date(v)
                if v not in (None, "") and not d:
                    report.append((ri + 1, f"{cols[k][1]}: cannot read date '{v}'"))
                row[k] = d.isoformat() if d else ""
            else:
                row[k] = _text(v)
        if kind == "vouching":
            if not (D(row["taxable"]) or D(row["cgst"]) or D(row["sgst"]) or D(row["igst"])):
                continue  # totals / blank rows
            if not row["code"] and not row["party"]:
                continue
            row["doctype"] = _norm_doctype(row["doctype"])
            if row["doctype"] and row["doctype"] not in DOC_TYPES:
                report.append((ri + 1, f"Unknown document type '{row['doctype']}'"))
            m = re.search(r"\((\d+(?:\.\d+)?)\s*%\)", row["party"])
            if m:
                row["alloc_pct"] = m.group(1)
                if row["doctype"] in ("Mail Confirmation", "HR Cost Policy"):
                    row["alloc_basis"] = row["doctype"]
            if not row["date"]:
                report.append((ri + 1, "Invoice date missing"))
            if not row["code"]:
                report.append((ri + 1, "Code missing"))
        else:
            if not D(row.get("amount")):
                continue
        rows.append(row)
    return rows, report


def default_head(code, name):
    n = f"{code} {name}".lower()
    rules = [("admin", HEAD_ADMIN), ("props", "Material - Props"), ("design", "Material - Program Design"),
             ("event", "Material - Events"), ("travel", "Travel and conveyance"),
             ("m&e", "Monitoring cost"), ("monitor", "Monitoring cost"), ("evaluation", "Monitoring cost"),
             ("manager", "Resource cost"), ("resource", "Resource cost"), ("salar", "Resource cost"),
             ("print", "Printing & Stationery"), ("stationer", "Printing & Stationery"),
             ("communic", "Communication cost")]
    for kw, h in rules:
        if kw in n:
            return h
    return ""


def import_budget(grid):
    """Budget-vs-Actual sheet: rows whose first cell is a code such as A.1 / B.2 / E.1."""
    hdr, mp = detect_header(grid, "budget")
    if hdr < 0 or "budget" not in mp:
        raise ValueError("Could not find a 'Total Budget' column in this sheet.")
    rem_col = next((i for i, h in enumerate(grid[hdr]) if _clean(h) == "remarks"), None)
    rows, category, report = [], "", []
    for ri in range(hdr + 1, len(grid)):
        raw = grid[ri]
        code = _text(raw[mp["code"]]) if mp["code"] < len(raw) else ""
        name = _text(raw[mp["name"]]) if "name" in mp and mp["name"] < len(raw) else ""
        if re.fullmatch(r"[A-Z]", code):
            category = name
            continue
        if not re.fullmatch(r"[A-Z]\.\d+", code):
            continue
        g = lambda k: numstr(raw[mp[k]]) if k in mp and mp[k] < len(raw) and is_number(raw[mp[k]]) else ""
        rows.append({"code": code, "category": category, "name": name, "budget": g("budget"),
                     "q1": g("q1"), "q2": g("q2"), "q3": g("q3"), "q4": g("q4"),
                     "head": default_head(code, name),
                     "remark": _text(raw[rem_col]) if rem_col is not None and rem_col < len(raw) else "",
                     "reply": ""})
        if not rows[-1]["head"]:
            report.append((ri + 1, f"No Statement B head could be inferred for {code} {name}; set it in the Budget tab."))
    return rows, report


def write_template(path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    notes = {"budget": "One row per budget code; q1..q4 = actual spend per quarter (Annexure 2).",
             "receipts": "One row per credit in the project bank account.",
             "vouching": "One row per expense line; Total = taxable + CGST + SGST + IGST (computed by the app)."}
    cols = {"budget": ["code", "category", "name", "budget", "q1", "q2", "q3", "q4", "head"],
            "receipts": ["date", "amount", "bank", "utr", "tranche"],
            "vouching": ["code", "party", "gstin", "pan", "date", "inv_no", "taxable", "cgst", "sgst", "igst",
                         "nature", "desc", "doctype", "paid_amt", "paid_date", "paid_acc", "paid_by", "remarks"]}
    for kind in ("budget", "receipts", "vouching"):
        ws = wb.create_sheet(kind.capitalize())
        lab = {c[0]: c[1] for c in TABLES[kind]}
        ws.append([lab[k] for k in cols[kind]])
        for c in ws[1]:
            c.font = openpyxl.styles.Font(bold=True)
        ws.append([notes[kind]])
        for i, k in enumerate(cols[kind], 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(14, len(lab[k]) + 2)
    wb.save(path)
