"""Excel/CSV reading that mirrors SheetJS `sheet_to_json(ws, {header:1, raw:true, defval:''})`.

* every worksheet becomes an array of rows ("aoa"), row index = Excel row - 1
* raw values: numbers stay numbers, date cells become Excel serial numbers (like cellDates:false)
* the real used size is taken from the cells present (the GST portal writes a wrong sheet size)
* merged header cells are copied into every cell they cover (fill_merges)
"""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, datetime, time
from pathlib import Path

from .classic import fill_merges

_EXCEL_EPOCH = datetime(1899, 12, 30)


def _raw(v):
    if v is None:
        return ""
    if isinstance(v, datetime):
        return (v - _EXCEL_EPOCH).total_seconds() / 86400
    if isinstance(v, date):
        return float((v - _EXCEL_EPOCH.date()).days)
    if isinstance(v, time):
        return (v.hour * 3600 + v.minute * 60 + v.second) / 86400
    return v


def _read_xlsx(data: bytes) -> list[tuple[str, list[list]]]:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), data_only=True)   # not read-only: size from real cells
    out = []
    for ws in wb.worksheets:
        cells = getattr(ws, "_cells", {})
        if not cells:
            out.append((ws.title, []))
            continue
        max_r = max(r for r, _ in cells)
        max_c = max(c for _, c in cells)
        aoa = [["" for _ in range(max_c)] for _ in range(max_r)]
        for (r, c), cell in cells.items():
            aoa[r - 1][c - 1] = _raw(cell.value)
        merges = [(m.min_row - 1, m.min_col - 1, m.max_row - 1, m.max_col - 1) for m in ws.merged_cells.ranges]
        out.append((ws.title, fill_merges(aoa, merges)))
    return out


def _read_xls(data: bytes) -> list[tuple[str, list[list]]]:
    import xlrd
    try:
        book = xlrd.open_workbook(file_contents=data, formatting_info=True)
    except Exception:
        book = xlrd.open_workbook(file_contents=data)
    out = []
    for sh in book.sheets():
        aoa = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    row.append("")
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    row.append(bool(cell.value))
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    row.append("")
                else:
                    row.append(cell.value)
            aoa.append(row)
        merges = [(rlo, clo, rhi - 1, chi - 1) for rlo, rhi, clo, chi in getattr(sh, "merged_cells", [])]
        out.append((sh.name, fill_merges(aoa, merges)))
    return out


def _read_csv(data: bytes) -> list[tuple[str, list[list]]]:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    lines = [ln for ln in text.splitlines() if ln.strip()]
    delim = max([",", ";", "\t", "|"], key=lambda d: sum(ln.count(d) for ln in lines[:200]))
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    width = max((len(r) for r in rows), default=0)
    return [("CSV", [r + [""] * (width - len(r)) for r in rows])]


def read_workbook(data: bytes, filename: str) -> list[tuple[str, list[list]]]:
    name = filename.lower()
    if name.endswith(".csv"):
        return _read_csv(data)
    if name.endswith(".xls"):
        try:
            return _read_xls(data)
        except Exception as exc:
            if zipfile.is_zipfile(io.BytesIO(data)):      # an .xlsx saved with a .xls name
                return _read_xlsx(data)
            raise ValueError(f"Could not read {filename}: {exc}") from exc
    if name.endswith((".xlsx", ".xlsm")):
        return _read_xlsx(data)
    raise ValueError(f"Unsupported file type: {filename} (use XLSX, XLS or CSV)")


def safe_extract_zip(zip_path: Path, dest: Path) -> list[Path]:
    """Extract a ZIP while blocking path traversal ("zip slip")."""
    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    extracted = []
    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        if bad:
            raise ValueError(f"Corrupt entry in ZIP: {bad}")
        for member in zf.infolist():
            if member.is_dir():
                continue
            target = (dest / member.filename).resolve()
            if dest not in target.parents:
                raise ValueError(f"Unsafe path in ZIP: {member.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, open(target, "wb") as out:
                out.write(src.read())
            extracted.append(target)
            if target.suffix.lower() == ".zip":
                extracted.extend(safe_extract_zip(target, target.with_suffix("")))
    return extracted
