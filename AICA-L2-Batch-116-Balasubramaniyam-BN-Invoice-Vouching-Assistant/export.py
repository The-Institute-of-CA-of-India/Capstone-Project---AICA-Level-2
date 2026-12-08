"""Build the Excel vouching sheet."""
from datetime import date, datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from checks import CHECKS, FLAGGED, PASSED, REVIEW

NAVY = "1F3A5F"
FILLS = {
    "Pass": "E6F4EA", PASSED: "E6F4EA",
    "Warning": "FFF4E0", REVIEW: "FFF4E0",
    "Fail": "FDE8E8", FLAGGED: "FDE8E8",
    "Not run": "EEEEEE",
}
FONT_COLOURS = {
    "Pass": "1E7B34", PASSED: "1E7B34",
    "Warning": "9A5B00", REVIEW: "9A5B00",
    "Fail": "B42318", FLAGGED: "B42318",
    "Not run": "555555",
}
INR = '#,##,##0.00'  # Indian digit grouping
THIN = Side(style="thin", color="D0D5DD")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor=NAVY)


def _date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return value


def _style_header(ws, row: int, ncols: int) -> None:
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER


def _colour(cell, key: str) -> None:
    if key in FILLS:
        cell.fill = PatternFill("solid", fgColor=FILLS[key])
        cell.font = Font(bold=True, color=FONT_COLOURS[key])
        cell.alignment = Alignment(horizontal="center", vertical="top")


def build_workbook(invoices: list[dict]) -> bytes:
    """`invoices` are the dicts served by GET /invoices (status and checks included)."""
    wb = Workbook()
    generated = datetime.now()

    # ---------------- Vouching sheet ----------------
    ws = wb.active
    ws.title = "Vouching Sheet"
    ws["A1"] = "GST Purchase Invoice Vouching Sheet"
    ws["A1"].font = Font(bold=True, size=14, color=NAVY)
    ws["A2"] = (f"Generated {generated:%d-%m-%Y %H:%M}. Demo uses synthetic data only. "
                f"AI output is reviewed by the auditor.")
    ws["A2"].font = Font(italic=True, color="666666")

    fixed = ["S. No.", "File", "Vendor", "Vendor GSTIN", "Buyer GSTIN", "Invoice No.",
             "Invoice Date", "Taxable Value (Rs)", "CGST (Rs)", "SGST (Rs)", "IGST (Rs)",
             "Total (Rs)", "Description"]
    check_cols = [label for _, label, _ in CHECKS]
    tail = ["Status", "Flags", "Audit Remark", "Reviewed by / Date"]
    headers = fixed + check_cols + tail
    header_row = 4
    for col, h in enumerate(headers, 1):
        ws.cell(row=header_row, column=col, value=h)
    _style_header(ws, header_row, len(headers))
    ws.row_dimensions[header_row].height = 45

    money_cols = {fixed.index(h) + 1 for h in fixed if "(Rs)" in h}
    first_check_col = len(fixed) + 1
    status_col = first_check_col + len(check_cols)

    for i, inv in enumerate(invoices, 1):
        r = header_row + i
        failed = inv["status_detail"] == "extraction_error"
        flags_text = "\n".join(f"[{f['code']}] {f['message']}" for f in inv["flags"])
        if failed:
            flags_text = f"Extraction failed: {inv.get('error')}"
        values = [
            i, inv["filename"], inv.get("vendor_name"), inv.get("vendor_gstin"),
            inv.get("buyer_gstin"), inv.get("invoice_no"), _date(inv.get("invoice_date")),
            inv.get("taxable_value"), inv.get("cgst"), inv.get("sgst"), inv.get("igst"),
            inv.get("total"), inv.get("description"),
        ]
        values += [c["result"] for c in inv["checks"]]
        values += [inv["status"], flags_text, inv.get("audit_remark") or "", ""]
        for col, v in enumerate(values, 1):
            cell = ws.cell(row=r, column=col, value=v)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if col in money_cols:
                cell.number_format = INR
            elif col == 7 and isinstance(v, date):
                cell.number_format = "DD-MM-YYYY"
            elif first_check_col <= col <= status_col:
                _colour(cell, v)

    widths = [6, 13, 28, 18, 18, 20, 12, 14, 12, 12, 12, 14, 34] + [14] * len(check_cols) \
        + [11, 48, 52, 18]
    for col, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(col)].width = w
    last_row = header_row + len(invoices)
    ws.freeze_panes = ws.cell(row=header_row + 1, column=4)
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(headers))}{max(last_row, header_row)}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    # ---------------- Summary sheet ----------------
    s = wb.create_sheet("Summary", 0)
    s["A1"] = "Vouching Summary"
    s["A1"].font = Font(bold=True, size=14, color=NAVY)
    s["A2"] = f"Generated {generated:%d-%m-%Y %H:%M}"
    s["A2"].font = Font(italic=True, color="666666")

    counts = {k: sum(inv["status"] == k for inv in invoices) for k in (PASSED, REVIEW, FLAGGED)}
    value = sum(inv.get("total") or 0 for inv in invoices
                if inv["status_detail"] != "extraction_error")
    rows = [("Total invoices", len(invoices)), (PASSED, counts[PASSED]),
            (REVIEW, counts[REVIEW]), (FLAGGED, counts[FLAGGED]),
            ("Total invoice value (Rs)", value)]
    s.cell(row=4, column=1, value="Measure")
    s.cell(row=4, column=2, value="Value")
    _style_header(s, 4, 2)
    for i, (label, v) in enumerate(rows, 5):
        a, b = s.cell(row=i, column=1, value=label), s.cell(row=i, column=2, value=v)
        a.border = b.border = BORDER
        if label in FILLS:
            _colour(a, label)
            a.alignment = Alignment(horizontal="left")
        if "Rs" in label:
            b.number_format = INR

    s.cell(row=11, column=1, value="Check")
    s.cell(row=11, column=2, value="Severity")
    s.cell(row=11, column=3, value="Exceptions")
    _style_header(s, 11, 3)
    for i, (code, label, severity) in enumerate(CHECKS, 12):
        n = sum(any(f["code"] == code for f in inv["flags"]) for inv in invoices)
        for col, v in enumerate((label, "Error" if severity == "error" else "Warning", n), 1):
            s.cell(row=i, column=col, value=v).border = BORDER

    s.cell(row=20, column=1, value="Status rules: Passed = no exceptions; Review = "
                                   "warnings only (Sunday date, round-figure total); "
                                   "Flagged = any error or failed extraction.")
    s.cell(row=20, column=1).font = Font(italic=True, color="666666")
    s.column_dimensions["A"].width = 46
    s.column_dimensions["B"].width = 22
    s.column_dimensions["C"].width = 14

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
