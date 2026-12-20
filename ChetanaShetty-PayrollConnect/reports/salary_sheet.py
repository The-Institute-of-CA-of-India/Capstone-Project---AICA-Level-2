"""Final monthly salary sheet in the client's existing format (column order and terminology)."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from core.fy import MONTH_ABBR, calendar_year, month_label
from core.money import D, ZERO
from database.repository import Repository
from database.models import RUN_STATUS_LABELS
from . import common as c

# (key, heading, group) in the client's order; keys starting with '=' are derived
BASE_COLUMNS = [
    ("sr", "SR", "info"), ("emp_code", "Emp. Code", "info"), ("name", "NAME OF EMPLOYEE", "info"),
    ("designation", "DESIGNATION", "info"), ("department", "DEPARTMENT", "info"),
    ("employment_type", "Empl. Status", "info"), ("pan", "PAN", "info"), ("dob", "DOB", "info"),
    ("doj", "D. O. J", "info"), ("bank_account", "Bank Account no.", "info"),
    ("month_days", "MONTH DAYS", "info"), ("paid_days", "PAID DAYS", "info"), ("holiday_days", "Holiday Days", "info"),
    ("fixed_gross", "FIXED GROSS", "fixed"), ("fixed_basic", "Basic", "fixed"), ("fixed_hra", "HRA", "fixed"),
    ("fixed_supplementary", "Supplementary allowance", "fixed"), ("fixed_conveyance", "Conveyance", "fixed"),
    ("fixed_medical", "Medical Allowance", "fixed"), ("fixed_other_allowance", "Other Allowances", "fixed?"),
    ("monthly_gross", "Monthly Gross Salary", "fixed"),
    ("earned_basic", "Basic", "earned"), ("earned_hra", "HRA", "earned"),
    ("earned_supplementary", "Supplementary allowance", "earned"), ("earned_conveyance", "Conveyance", "earned"),
    ("earned_medical", "Medical Allowance", "earned"), ("earned_other_allowance", "Other Allowances", "earned?"),
    ("holiday_payment", "Holiday Payment", "earned"), ("incentives", "INCENTIVES", "earned"),
    ("commission", "Commission", "earned?"), ("bonus", "Bonus", "earned?"), ("overtime", "Overtime", "earned?"),
    ("arrears", "Salary Arrears", "earned?"), ("other_earnings", "Other Earnings", "earned?"),
    ("subsistence_allowance", "Subsitence Allowance", "earned"), ("earned_gross", "Earned Gross Salary", "earned"),
    ("tds_normal", "TDS", "ded"), ("tds_incentive", "TDS on Incentives", "ded"), ("pf", "PF", "ded"),
    ("vpf", "VPF", "ded"), ("esi", "ESI", "ded"), ("professional_tax", "Professional Tax", "ded?"),
    ("advance_recovery", "Advance", "ded"), ("lwf", "LWF", "ded"), ("loan_recovery", "Loan Recovery", "ded?"),
    ("other_deductions", "Other Deductions", "ded?"), ("total_deductions", "Total Deduction", "ded"),
    ("net_pay", "Net in hand Salary", "net"), ("incentive_eligible", "Eligible for Commission", "net"),
]
GROUP_TITLES = {"info": "EMPLOYEE INFORMATION", "fixed": "FIXED SALARY", "earned": "EARNED SALARY",
                "ded": "DEDUCTION DETAIL FROM SALARY", "net": ""}
TEXT_KEYS = {"sr", "emp_code", "name", "designation", "department", "employment_type", "pan", "dob", "doj",
             "bank_account", "incentive_eligible"}


def columns_for(rows: list[dict]) -> list[tuple]:
    """Client columns always; optional ('?') columns only when used in this payroll."""
    out = []
    for key, head, grp in BASE_COLUMNS:
        if grp.endswith("?"):
            if not any(D(r.get(key)) != 0 for r in rows):
                continue
            grp = grp[:-1]
        out.append((key, head, grp))
    return out


def _fmt_date(v):
    if not v:
        return None
    from core.fy import to_date
    try:
        return to_date(v)
    except ValueError:
        return v


def export(repo: Repository, run_id: int, path: Path, reveal: bool = False, title_suffix: str = "") -> Path:
    run = repo.get_run(run_id)
    company = repo.get_company(run["company_id"])
    rows = repo.run_rows(run_id, reveal=reveal)
    cols = columns_for(rows)
    wb = Workbook()
    ws = wb.active
    mon = f"{MONTH_ABBR[run['month_index'] - 1]}- {calendar_year(run['fy'], run['month_index'])}"
    ws.title = f"{MONTH_ABBR[run['month_index'] - 1]} {str(calendar_year(run['fy'], run['month_index']))[-2:]}"
    ws.cell(1, 1, f"{company['name']} - Salary Sheet of {mon}{title_suffix}").font = Font(bold=True, size=13,
                                                                                          color=c.NAVY)
    status = RUN_STATUS_LABELS.get(run["status"], run["status"])
    note = f"Version {run['version']} | Status: {status}"
    if run.get("approved_by"):
        note += f" | Approved by {run['approved_by']} on {run['approved_at']}"
    if run.get("calc_version"):
        note += f" | Tax calc: {run['calc_version']}"
    ws.cell(2, 1, note).font = Font(italic=True, size=8, color="555555")
    # group headings (row 3) and column headings (row 4) as in the client workbook
    group_start: dict[str, int] = {}
    for i, (key, head, grp) in enumerate(cols, start=1):
        group_start.setdefault(grp, i)
    for grp, start in group_start.items():
        end = max(i for i, (_, _, g) in enumerate(cols, start=1) if g == grp)
        if GROUP_TITLES.get(grp):
            ws.cell(3, start, GROUP_TITLES[grp])
            if end > start:
                ws.merge_cells(start_row=3, start_column=start, end_row=3, end_column=end)
            cell = ws.cell(3, start)
            cell.font = c.HEADER_FONT
            cell.fill = c.GROUP_FILL
            cell.alignment = Alignment(horizontal="center")
    c.header_row(ws, 4, [h for _, h, _ in cols])
    money_cols = {i for i, (k, _, _) in enumerate(cols, start=1) if k not in TEXT_KEYS and k not in
                  ("month_days", "paid_days", "holiday_days")}
    first = 5
    r = first
    for n, row in enumerate(rows, start=1):
        fixed_gross = sum((row[f"fixed_{x}"] for x in ("basic", "hra", "supplementary", "conveyance", "medical",
                                                       "other_allowance")), ZERO)
        derived = {"sr": n, "fixed_gross": fixed_gross, "monthly_gross": fixed_gross,
                   "incentive_eligible": "Yes" if row.get("incentive_eligible") else "No",
                   "dob": _fmt_date(row.get("dob")), "doj": _fmt_date(row.get("doj"))}
        for ci, (key, _, _) in enumerate(cols, start=1):
            v = derived.get(key, row.get(key))
            cell = ws.cell(r, ci, c.num(v) if v is not None else None)
            cell.border = c.BORDER
            if ci in money_cols:
                cell.number_format = c.INR_FORMAT_NEG
            if key in ("dob", "doj") and v:
                cell.number_format = "dd-mm-yyyy"
        r += 1
    last = r - 1
    if rows:
        c.total_row(ws, r, first, last, money_cols, label_col=3)
        # reconciliation check: Earned gross - Total deduction - Net = 0
        idx = {k: i for i, (k, _, _) in enumerate(cols, start=1)}
        L = get_column_letter
        chk = f"={L(idx['earned_gross'])}{r}-{L(idx['total_deductions'])}{r}-{L(idx['net_pay'])}{r}"
        ws.cell(r + 1, 3, "Reconciliation check (should be 0)").font = Font(italic=True)
        ws.cell(r + 1, idx["net_pay"], chk).number_format = c.INR_FORMAT_NEG
        ws.cell(r + 2, 3, f"Count: {len(rows)}").font = Font(italic=True)
    ws.freeze_panes = "D5"
    c.autosize(ws, max_width=24)
    c.footer(ws, r + 4, "PAN and bank account numbers are masked." if not reveal else
             "CONFIDENTIAL - contains PAN and bank account numbers.")
    wb.save(path)
    return Path(path)
