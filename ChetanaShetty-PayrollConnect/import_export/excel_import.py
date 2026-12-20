"""Reading client / CA salary sheets (.xlsx via openpyxl, legacy .xls via xlrd, .csv).

The reader locates the heading row automatically (the row with the most recognised payroll
terms), captures the group heading above each column (e.g. FIXED SALARY / EARNED SALARY),
stops at the TOTAL row, and converts Excel error cells (#N/A etc.) to blanks with a warning.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from core import column_mapping as cm
from core.fy import to_date, month_index_from_name, fy_of
from core.money import D

XL_ERRORS = {0x00: "#NULL!", 0x07: "#DIV/0!", 0x0F: "#VALUE!", 0x17: "#REF!", 0x1D: "#NAME?", 0x24: "#NUM!",
             0x2A: "#N/A"}


@dataclass
class Sheet:
    name: str
    cells: list            # list of rows (list of python values)
    errors: list = field(default_factory=list)   # (row, col, text)


@dataclass
class Table:
    sheet: str
    header_row: int
    headers: list
    groups: list
    rows: list             # list of dicts header_index -> value
    row_numbers: list
    warnings: list = field(default_factory=list)


def load_sheets(path: Path) -> list[Sheet]:
    path = Path(path)
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        out = []
        for ws in wb.worksheets:
            cells, errors = [], []
            for r_i, row in enumerate(ws.iter_rows(values_only=True)):
                vals = list(row)
                for c_i, v in enumerate(vals):
                    if isinstance(v, str) and v.startswith("#") and v.upper() in XL_ERRORS.values():
                        errors.append((r_i + 1, c_i + 1, v))
                        vals[c_i] = None
                cells.append(vals)
            out.append(Sheet(ws.title, cells, errors))
        wb.close()
        return out
    if ext == ".xls":
        import xlrd
        bk = xlrd.open_workbook(str(path))
        out = []
        for sh in bk.sheets():
            cells, errors = [], []
            for r in range(sh.nrows):
                row = []
                for c in range(sh.ncols):
                    cell = sh.cell(r, c)
                    if cell.ctype == xlrd.XL_CELL_ERROR:
                        errors.append((r + 1, c + 1, XL_ERRORS.get(cell.value, "#ERR")))
                        row.append(None)
                    elif cell.ctype == xlrd.XL_CELL_DATE:
                        row.append(xlrd.xldate_as_datetime(cell.value, bk.datemode))
                    elif cell.ctype == xlrd.XL_CELL_EMPTY:
                        row.append(None)
                    else:
                        row.append(cell.value)
                cells.append(row)
            out.append(Sheet(sh.name, cells, errors))
        return out
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as fh:
            cells = [list(r) for r in csv.reader(fh)]
        return [Sheet(path.stem, cells)]
    raise ValueError(f"Unsupported file type {ext}")


def _row_score(row: list) -> int:
    score = 0
    for v in row:
        if isinstance(v, str) and v.strip():
            if cm.suggest(v).target:
                score += 1
    return score


def find_table(sheet: Sheet, max_scan: int = 15) -> Table | None:
    best_i, best = -1, 2
    for i, row in enumerate(sheet.cells[:max_scan]):
        s = _row_score(row)
        if s > best:
            best_i, best = i, s
    if best_i < 0:
        return None
    header_cells = sheet.cells[best_i]
    width = len(header_cells)
    headers = [str(h).strip() if h is not None else "" for h in header_cells]
    # group heading = nearest non-blank cell to the left in the row above (merged group headings)
    groups = [""] * width
    if best_i > 0:
        above = sheet.cells[best_i - 1] + [None] * width
        current = ""
        for c in range(width):
            if above[c] not in (None, ""):
                current = str(above[c]).strip()
            groups[c] = current
    code_col = next((i for i, h in enumerate(headers) if cm.suggest(h).target == "emp_code"), None)
    name_col = next((i for i, h in enumerate(headers) if cm.suggest(h).target == "name"), None)
    rows, numbers, warnings = [], [], []
    skipped = []
    for r_i in range(best_i + 1, len(sheet.cells)):
        row = sheet.cells[r_i] + [None] * max(0, width - len(sheet.cells[r_i]))
        text = " ".join(str(v) for v in row[:width] if v is not None).strip().upper()
        if not text:
            continue
        if text.startswith("TOTAL") or (name_col is not None and str(row[name_col] or "").strip().upper() == "TOTAL") \
                or (code_col is not None and str(row[code_col] or "").strip().upper() == "TOTAL"):
            break
        key_vals = [row[c] for c in (code_col, name_col) if c is not None]
        if key_vals and all(v in (None, "") for v in key_vals):
            # numeric-only line (sub-totals, notes) - skip but warn if it carries numbers
            if any(isinstance(v, (int, float)) and v for v in row[:width]):
                skipped.append(r_i + 1)
            continue
        rows.append({i: row[i] for i in range(width)})
        numbers.append(r_i + 1)
    if skipped:
        sample = ", ".join(str(n) for n in skipped[:8]) + (" ..." if len(skipped) > 8 else "")
        warnings.append(f"{len(skipped)} row(s) carry amounts but have no employee code and name - skipped "
                        f"(rows {sample}). Add the employee code to import them.")
    errs = [e for e in sheet.errors if e[0] > best_i + 1]
    if errs:
        warnings.append(f"{len(errs)} Excel error cell(s) (e.g. {errs[0][2]} at row {errs[0][0]}) were read as blank.")
    return Table(sheet.name, best_i + 1, headers, groups, rows, numbers, warnings)


def apply_mapping(table: Table, mapping: dict[int, str]) -> tuple[list[dict], list[str]]:
    """mapping: column index -> target field. Returns standard records + per-row problems."""
    records, problems = [], []
    for row, rn in zip(table.rows, table.row_numbers):
        rec = {"_row": rn}
        for col, target in mapping.items():
            if not target or target in cm.DERIVED_OR_IGNORED:
                continue
            v = row.get(col)
            try:
                value = convert(target, v)
                if target in rec and target in cm.SUMMABLE and rec[target] is not None:
                    value = rec[target] + value
                rec[target] = value
            except ValueError as exc:
                problems.append(f"Row {rn}, column '{table.headers[col]}': {exc}")
                rec[target] = None
        records.append(rec)
    return records, problems


DATE_FIELDS = {"dob", "doj", "dor"}
TEXT_FIELDS = {"emp_code", "name", "designation", "department", "employment_type", "pan", "bank_name",
               "bank_account", "ifsc", "regime_declared"}


def convert(target: str, v):
    if target in DATE_FIELDS:
        d = to_date(v)
        return d.isoformat() if d else None
    if target in TEXT_FIELDS:
        if v is None:
            return ""
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        text = str(v).strip()
        if target == "pan":
            text = text.upper()
            return "" if text in ("-", "NA", "N/A") else text
        if target == "regime_declared":
            t = text.lower()
            return "new" if t.startswith("new") else "old" if t.startswith("old") else None
        return text
    if target == "incentive_eligible":
        return 1 if str(v or "").strip().lower() in ("yes", "y", "1", "true") else 0
    if target in ("month_days",):
        return int(D(v)) if v not in (None, "") else None
    return D(v)


def detect_month(sheet_name: str, title: str = "") -> tuple[int, int] | None:
    """'Nov 26' / 'Salary Sheet of Nov- 2026' -> (start_year, fy_index)."""
    import re
    for text in (sheet_name, title):
        m = re.search(r"([A-Za-z]{3,9})[\s\-]*'?(\d{2,4})", text or "")
        if not m:
            continue
        try:
            idx = month_index_from_name(m.group(1))
        except ValueError:
            continue
        yr = int(m.group(2))
        yr = yr + 2000 if yr < 100 else yr
        cal_month = (idx + 2) % 12 + 1
        return fy_of(date(yr, cal_month, 1)), idx
    return None


# ------------------------------------------------------------------ CA "Workings" history
@dataclass
class HistoryRecord:
    emp_code: str
    name: str
    pan: str
    month_index: int
    salary: object
    incentive: object
    tds: object
    holiday: object
    subsistence: object
    perquisites: object
    other: object


def read_workings_history(sheet: Sheet) -> tuple[int | None, list[HistoryRecord], list[str]]:
    """Parse the CA 'Workings' sheet: row 1 = month dates over column groups, row 2 = sub-headings."""
    if len(sheet.cells) < 3:
        return None, [], ["Sheet too small"]
    top, sub = sheet.cells[0], sheet.cells[1]
    width = max(len(top), len(sub))
    top = top + [None] * (width - len(top))
    sub = sub + [None] * (width - len(sub))
    month_cols: list[tuple[int, int]] = []          # (fy_index, col)
    fy = None
    for c, v in enumerate(top):
        d = None
        if isinstance(v, datetime):
            d = v.date()
        elif isinstance(v, (int, float)) and 40000 < v < 60000:
            d = to_date(v)
        if d:
            fy = fy if fy is not None else fy_of(d)
            month_cols.append((((d.month - 4) % 12) + 1, c))
    if not month_cols:
        return None, [], ["No month headings found in row 1"]
    end_of_months = next((c for c, v in enumerate(top) if isinstance(v, str) and "gross income" in v.lower()), width)
    bounds = [(idx, col, (month_cols[i + 1][1] if i + 1 < len(month_cols) else end_of_months))
              for i, (idx, col) in enumerate(month_cols)]
    code_col, name_col, pan_col = 0, 1, None
    for c, v in enumerate(sub[:6]):
        if isinstance(v, str) and v.strip().upper() == "PAN":
            pan_col = c
    records, warnings = [], []
    for r in range(2, len(sheet.cells)):
        row = sheet.cells[r] + [None] * width
        code = str(row[code_col] or "").strip()
        name = str(row[name_col] or "").strip()
        if not code and not name:
            continue
        if not code:
            warnings.append(f"Row {r + 1}: employee without code skipped.")
            continue
        for idx, start, end in bounds:
            vals = {"salary": None, "incentive": None, "tds": None, "holiday": None, "subsistence": None,
                    "perquisites": None, "other": None}
            for c in range(start, end):
                label = str(sub[c] or "").strip().lower()
                v = row[c]
                key = ("salary" if label == "salary" else "incentive" if label == "incentive" else
                       "tds" if label == "tds" else "holiday" if label.startswith("holiday") else
                       "subsistence" if "subsit" in label or "subsist" in label else
                       "perquisites" if "perk" in label else "other" if label else None)
                if key and v not in (None, ""):
                    vals[key] = D(v)
            if any(v not in (None, D(0)) for v in vals.values()):
                records.append(HistoryRecord(code, name, str(row[pan_col] or "") if pan_col is not None else "",
                                             idx, **vals))
    return fy, records, warnings
