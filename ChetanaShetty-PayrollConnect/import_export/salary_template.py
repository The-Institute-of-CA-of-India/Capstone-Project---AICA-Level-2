"""Fixed Excel template for monthly salary input (simple data entry).

The application writes a ready-made workbook for one company and one month, pre-filled with the employees
and their fixed salary. The client fills in the month's figures and imports it back with one click: the
headings are fixed, so no column mapping screen is needed.

Layout of the 'Salary input' sheet:
    row 1  title (identifies the file as a Payroll Connect template)
    row 2  company and month in words
    row 3  template code  PCT1|<start year>|<FY month index>|<company code>   (used on import)
    row 4  headings (do not change)
    row 5+ one row per employee
"""
from __future__ import annotations

from pathlib import Path

from core.fy import MONTH_NAMES, calendar_year, fy_label, month_days
from core.money import D
from import_export.excel_import import Table, load_sheets

TITLE = "Payroll Connect - Salary input template"
CODE_PREFIX = "PCT1"
HEADER_ROW = 4

# (heading in the sheet, field, column width, help text)
COLUMNS = [
    ("Employee Code", "emp_code", 14, "Required. Unique code of the employee."),
    ("Employee Name", "name", 26, "Required for a new employee."),
    ("PAN", "pan", 13, "Leave blank to keep the PAN already saved in the app."),
    ("Date of Joining", "doj", 14, "DD-MM-YYYY. Needed for a new employee."),
    ("Date of Leaving", "dor", 14, "DD-MM-YYYY, only if the employee left."),
    ("Bank Name", "bank_name", 16, ""),
    ("Bank Account No.", "bank_account", 18, "Leave blank to keep the account already saved in the app."),
    ("IFSC", "ifsc", 13, ""),
    ("Paid Days", "paid_days", 10, "Days paid this month (month days minus unpaid leave)."),
    ("Fixed Basic", "fixed_basic", 12, "Full-month amounts. The app prorates them by paid days."),
    ("Fixed HRA", "fixed_hra", 12, ""),
    ("Fixed Supplementary", "fixed_supplementary", 14, ""),
    ("Fixed Conveyance", "fixed_conveyance", 13, ""),
    ("Fixed Medical", "fixed_medical", 12, ""),
    ("Fixed Other Allowances", "fixed_other_allowance", 15, ""),
    ("Incentives", "incentives", 12, "Amounts paid this month only."),
    ("Commission", "commission", 12, ""),
    ("Bonus", "bonus", 11, ""),
    ("Overtime", "overtime", 11, ""),
    ("Arrears", "arrears", 11, ""),
    ("Other Earnings", "other_earnings", 12, ""),
    ("PF", "pf", 10, "Employee contribution."),
    ("VPF", "vpf", 10, ""),
    ("ESI", "esi", 10, ""),
    ("Professional Tax", "professional_tax", 12, ""),
    ("LWF", "lwf", 9, ""),
    ("Advance Recovery", "advance_recovery", 12, ""),
    ("Loan Recovery", "loan_recovery", 12, ""),
    ("Other Deductions", "other_deductions", 13, ""),
]
LABEL_TO_FIELD = {label.lower(): f for label, f, _w, _h in COLUMNS}
TEXT_FIELDS = {"emp_code", "name", "pan", "doj", "dor", "bank_name", "bank_account", "ifsc"}


class TemplateError(Exception):
    pass


def sheet_name(start_year: int, month_index: int) -> str:
    return f"{MONTH_NAMES[month_index - 1][:3]} {calendar_year(start_year, month_index)}"


def prefill_rows(repo, company_id: int, start_year: int, month_index: int) -> list[dict]:
    """One row per employee employed in the month: the month's figures if the month already exists in the app,
    otherwise the fixed salary from the salary structure (or the previous month)."""
    from services import payroll_service as ps
    run = repo.latest_run(company_id, start_year, month_index)
    if run:
        rows = repo.run_rows(run["id"])
        if rows:
            return [{**r, "doj": r.get("doj"), "dor": r.get("dor")} for r in rows]
    prev_m, prev_fy = (month_index - 1, start_year) if month_index > 1 else (12, start_year - 1)
    prev_run = repo.latest_run(company_id, prev_fy, prev_m)
    prev = {r["employee_id"]: r for r in repo.run_rows(prev_run["id"])} if prev_run else {}
    days = month_days(start_year, month_index)
    out = []
    for emp in repo.list_employees(company_id, include_inactive=True):
        if emp["status"] == "Inactive" or not ps.employed_in_month(emp, start_year, month_index):
            continue
        row = {"emp_code": emp["emp_code"], "name": emp["name"], "doj": emp.get("doj"), "dor": emp.get("dor"),
               "bank_name": emp.get("bank_name"), "ifsc": emp.get("ifsc"), "paid_days": days}
        st = repo.structure_as_of(emp["id"], ps.ym(start_year, month_index))
        p = prev.get(emp["id"])
        for c in ("basic", "hra", "supplementary", "conveyance", "medical", "other_allowance"):
            row[f"fixed_{c}"] = D(st.get(c)) if st else (p[f"fixed_{c}"] if p else 0)
        if st:
            row["pf"], row["professional_tax"] = D(st.get("pf_monthly")), D(st.get("pt_monthly"))
        elif p:
            row["pf"], row["professional_tax"] = p["pf"], p["professional_tax"]
        if p:
            for k in ("vpf", "esi", "lwf", "loan_recovery"):
                row[k] = p[k]
        out.append(row)
    return out


def write_template(repo, company_id: int, start_year: int, month_index: int, path: Path) -> Path:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    from reports import common as c

    company = repo.get_company(company_id)
    month_text = f"{MONTH_NAMES[month_index - 1]} {calendar_year(start_year, month_index)}"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name(start_year, month_index)
    ws.cell(1, 1, TITLE).font = Font(bold=True, size=13, color=c.NAVY)
    ws.cell(2, 1, f"Company: {company['code']} - {company['name']}   |   Month: {month_text} "
                  f"(FY {fy_label(start_year)})   |   Fill one row per employee. Do not change the headings.")
    ws.cell(3, 1, f"{CODE_PREFIX}|{start_year}|{month_index}|{company['code']}").font = Font(size=8,
                                                                                               color="999999")
    for i, (label, _f, width, help_text) in enumerate(COLUMNS, start=1):
        cell = ws.cell(HEADER_ROW, i, label)
        cell.font = c.HEADER_FONT
        cell.fill = c.HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        cell.border = c.BORDER
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = width
    ws.row_dimensions[HEADER_ROW].height = 32
    rows = prefill_rows(repo, company_id, start_year, month_index)
    input_fill = PatternFill("solid", fgColor="FFF9E5")
    for r_i, row in enumerate(rows, start=HEADER_ROW + 1):
        for c_i, (_label, f, _w, _h) in enumerate(COLUMNS, start=1):
            v = row.get(f)
            if f in ("pan", "bank_account"):
                v = None                      # never written to the file: blank keeps the saved value
            elif f in ("doj", "dor"):
                v = _ddmmyyyy(v)
            elif f not in TEXT_FIELDS:
                v = float(D(v)) if v not in (None, "") and D(v) != 0 else None
            cell = ws.cell(r_i, c_i, v)
            cell.border = c.BORDER
            if f not in TEXT_FIELDS:
                cell.number_format = "#,##0.##"
                cell.fill = input_fill
    last = HEADER_ROW + max(len(rows), 1) + 200
    dv = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True,
                        error="Enter a number (0 or more).", errorTitle="Payroll Connect")
    ws.add_data_validation(dv)
    first_num = next(i for i, (_l, f, _w, _h) in enumerate(COLUMNS, start=1) if f not in TEXT_FIELDS)
    dv.add(f"{openpyxl.utils.get_column_letter(first_num)}{HEADER_ROW + 1}:"
           f"{openpyxl.utils.get_column_letter(len(COLUMNS))}{last}")
    ws.freeze_panes = ws.cell(HEADER_ROW + 1, 3)
    help_ws = wb.create_sheet("How to fill")
    help_ws.column_dimensions["A"].width = 26
    help_ws.column_dimensions["B"].width = 90
    help_ws.cell(1, 1, "How to fill this template").font = Font(bold=True, size=13, color=c.NAVY)
    steps = [f"1. One row per employee for {month_text}. The employees and their fixed salary are already filled in.",
             "2. Change any figure that is different this month (paid days, incentives, deductions, etc.).",
             "3. To add a new employee, add a row with code, name, date of joining and the fixed salary.",
             "4. Leave PAN and bank account blank to keep what is already saved in the app. They are never "
             "written into this file.",
             "5. Do not change the headings or rows 1-4. Save the file, then in the app click "
             "'Import filled template'.",
             "6. Earned salary, gross, deductions and net pay are calculated by the app. TDS is calculated by the CA."]
    for i, s in enumerate(steps, start=3):
        help_ws.cell(i, 1, s)
    help_ws.cell(len(steps) + 4, 1, "Column").font = Font(bold=True)
    help_ws.cell(len(steps) + 4, 2, "What to enter").font = Font(bold=True)
    for i, (label, _f, _w, help_text) in enumerate(COLUMNS, start=len(steps) + 5):
        help_ws.cell(i, 1, label)
        help_ws.cell(i, 2, help_text)
    path = Path(path)
    wb.save(path)
    return path


def _ddmmyyyy(v) -> str | None:
    if not v:
        return None
    s = str(v)[:10]
    try:
        y, m, d = s.split("-")
        return f"{d}-{m}-{y}"
    except ValueError:
        return s


def read_template(path: Path) -> tuple[Table, dict[int, str], int, int, str]:
    """Return (table, mapping column -> field, start_year, month_index, company_code)."""
    for sh in load_sheets(Path(path)):
        cells = sh.cells
        if not cells or not cells[0] or str(cells[0][0] or "").strip() != TITLE:
            continue
        code = str((cells[2][0] if len(cells) > 2 and cells[2] else "") or "")
        parts = code.split("|")
        if len(parts) != 4 or parts[0] != CODE_PREFIX:
            raise TemplateError("The template code in row 3 has been changed or removed.")
        start_year, month_index, company_code = int(parts[1]), int(parts[2]), parts[3]
        if len(cells) < HEADER_ROW:
            raise TemplateError("The template has no heading row.")
        headers = [str(h).strip() if h is not None else "" for h in cells[HEADER_ROW - 1]]
        mapping = {i: LABEL_TO_FIELD[h.lower()] for i, h in enumerate(headers) if h.lower() in LABEL_TO_FIELD}
        if "emp_code" not in mapping.values():
            raise TemplateError("The 'Employee Code' heading is missing - do not change the headings in row 4.")
        code_col = next(i for i, f in mapping.items() if f == "emp_code")
        rows, numbers = [], []
        width = len(headers)
        for r_i in range(HEADER_ROW, len(cells)):
            row = list(cells[r_i]) + [None] * max(0, width - len(cells[r_i]))
            if str(row[code_col] or "").strip() == "":
                continue
            rows.append({i: row[i] for i in range(width)})
            numbers.append(r_i + 1)
        if not rows:
            raise TemplateError("The template has no employee rows.")
        return (Table(sh.name, HEADER_ROW, headers, [""] * width, rows, numbers), mapping, start_year, month_index,
                company_code)
    raise TemplateError("This file is not a Payroll Connect salary template. Use 'Download Excel template' "
                        "first, or use 'Import from Excel' for your own salary sheet.")
