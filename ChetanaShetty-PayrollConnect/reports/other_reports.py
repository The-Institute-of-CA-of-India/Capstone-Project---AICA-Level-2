"""Bank payout statement, annual salary register and payroll reconciliation reports."""
from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from core.fy import MONTH_ABBR, fy_label, month_label
from core.money import D, ZERO
from core.payroll_engine import FIXED_COMPONENTS
from database.models import APPROVED_STATUSES, MONTHLY_KEYS
from database.repository import Repository
from . import common as c

# ------------------------------------------------------------------ bank payout
BANK_FORMATS = {
    "Generic (Excel)": {"type": "xlsx", "columns": ["emp_code", "name", "bank_name", "bank_account", "ifsc",
                                                    "net_pay", "narration"]},
    "NEFT bulk upload (CSV)": {"type": "csv", "columns": ["ifsc", "bank_account", "name", "net_pay", "narration"],
                               "headers": ["Beneficiary IFSC", "Beneficiary Account No", "Beneficiary Name",
                                           "Amount", "Remarks"]},
    "Same-bank transfer (CSV)": {"type": "csv", "columns": ["bank_account", "net_pay", "narration"],
                                 "headers": ["Account Number", "Amount", "Narration"]},
}
LABELS = {"emp_code": "Employee Code", "name": "Employee Name", "bank_name": "Bank", "bank_account": "Bank Account No.",
          "ifsc": "IFSC", "net_pay": "Net Salary Payable", "narration": "Payment Narration"}


def bank_payout(repo: Repository, run_id: int, path: Path, fmt: str, narration_template: str = "SALARY {MON} {YYYY}") -> Path:
    run = repo.get_run(run_id)
    if run["status"] not in ("approved", "approved_received"):
        raise ValueError("Bank payout statements can be generated only for an approved payroll.")
    company = repo.get_company(run["company_id"])
    spec = BANK_FORMATS[fmt]
    from core.fy import calendar_year
    narr = narration_template.replace("{MON}", MONTH_ABBR[run["month_index"] - 1].upper()) \
        .replace("{YYYY}", str(calendar_year(run["fy"], run["month_index"])))
    rows = [r for r in repo.run_rows(run_id, reveal=True) if r["net_pay"] > 0]
    data = []
    for r in rows:
        rec = {**r, "narration": narr, "net_pay": r["net_pay"]}
        data.append([rec.get(k) or "" for k in spec["columns"]])
    if spec["type"] == "csv":
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(spec.get("headers") or [LABELS[k] for k in spec["columns"]])
            for d in data:
                w.writerow([str(x) for x in d])
        return Path(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Bank Payout"
    r0 = c.title_block(ws, company, f"Bank Salary Payout Statement - {month_label(run['fy'], run['month_index'])}",
                       "CONFIDENTIAL. This statement does not initiate any payment.")
    c.header_row(ws, r0, [LABELS[k] for k in spec["columns"]])
    end = c.write_rows(ws, r0 + 1, data, {spec["columns"].index("net_pay") + 1})
    c.total_row(ws, end, r0 + 1, end - 1, {spec["columns"].index("net_pay") + 1}, label_col=2)
    missing = [r["emp_code"] for r in rows if not r.get("bank_account") or not r.get("ifsc")]
    if missing:
        ws.cell(end + 2, 1, "Missing bank details: " + ", ".join(missing)).font = Font(color="C0392B", bold=True)
    c.autosize(ws)
    wb.save(path)
    return Path(path)


# ------------------------------------------------------------------ annual salary register
def salary_register(repo: Repository, company_id: int, start_year: int, path: Path) -> Path:
    company = repo.get_company(company_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Salary Register"
    r0 = c.title_block(ws, company, f"Annual Salary Register (April-March) - {fy_label(start_year)}",
                       "A = actual (approved / historical months). Months without approved payroll are blank.")
    heads = ["Emp. Code", "Name"] + [f"{m} gross" for m in MONTH_ABBR] + ["Total gross"] + \
            [f"{m} TDS" for m in MONTH_ABBR] + ["Total TDS", "Total net paid"]
    c.header_row(ws, r0, heads)
    rows = []
    for emp in repo.list_employees(company_id):
        hist = repo.employee_year_history(emp["id"], start_year)
        if not hist:
            continue
        gross = [hist[i]["earned_gross"] if i in hist else None for i in range(1, 13)]
        tds = [(hist[i]["tds_normal"] + hist[i]["tds_incentive"]) if i in hist else None for i in range(1, 13)]
        net = sum((hist[i]["net_pay"] for i in hist), ZERO)
        rows.append([emp["emp_code"], emp["name"]] + gross + [sum((g or ZERO for g in gross), ZERO)] + tds +
                    [sum((t or ZERO for t in tds), ZERO), net])
    money = set(range(3, len(heads) + 1))
    end = c.write_rows(ws, r0 + 1, rows, money)
    if rows:
        c.total_row(ws, end, r0 + 1, end - 1, money, label_col=2)
    ws.freeze_panes = ws.cell(r0 + 1, 3)
    c.autosize(ws, max_width=16)
    c.footer(ws, end + 3)
    wb.save(path)
    return Path(path)


# ------------------------------------------------------------------ reconciliation
def reconciliation(repo: Repository, run_id: int, path: Path) -> Path:
    """Submitted (client) vs approved (CA) payroll, employee-wise."""
    run = repo.get_run(run_id)
    company = repo.get_company(run["company_id"])
    submitted = None
    if run.get("submission_id"):
        sub = repo.submission(run["submission_id"])
        if sub and sub.get("run_id") and sub["run_id"] != run_id:
            submitted = sub["run_id"]
    # the imported version is the earliest version received for the month
    versions = [r for r in repo.list_runs(run["company_id"], run["fy"]) if r["month_index"] == run["month_index"]]
    imported = [r for r in versions if r["source"] in ("payroll_package", "excel")]
    base_id = submitted or (min(imported, key=lambda r: r["version"])["id"] if imported else run_id)
    base = {r["employee_id"]: r for r in repo.run_rows(base_id)}
    final = {r["employee_id"]: r for r in repo.run_rows(run_id)}
    audit_rows = repo.db.query("SELECT employee_id, reason FROM audit_log WHERE company_id=? AND reason IS NOT NULL"
                               " AND entity IN ('monthly_salary','tds_override') ORDER BY id", (run["company_id"],))
    reasons: dict[int, list] = {}
    for a in audit_rows:
        if a["employee_id"]:
            reasons.setdefault(a["employee_id"], []).append(a["reason"])
    wb = Workbook()
    ws = wb.active
    ws.title = "Reconciliation"
    r0 = c.title_block(ws, company, f"Payroll Reconciliation - {month_label(run['fy'], run['month_index'])}",
                       f"Submitted version run #{base_id} vs approved/final version {run['version']} (run #{run_id})")
    heads = ["Emp. Code", "Name", "Gross as submitted", "Gross approved", "Change in gross", "TDS calculated",
             "Other deductions", "Final net salary", "Net as submitted (before TDS)", "Difference in net",
             "Reasons for adjustments"]
    c.header_row(ws, r0, heads)
    data = []
    for emp_id, f in final.items():
        b = base.get(emp_id)
        g0 = b["earned_gross"] if b else ZERO
        tds = f["tds_normal"] + f["tds_incentive"]
        other = f["total_deductions"] - tds
        net0 = (b["earned_gross"] - (b["total_deductions"] - b["tds_normal"] - b["tds_incentive"])) if b else ZERO
        data.append([f["emp_code"], f["name"], g0, f["earned_gross"], f["earned_gross"] - g0, tds, other, f["net_pay"],
                     net0, f["net_pay"] - net0, "; ".join(dict.fromkeys(reasons.get(emp_id, [])))[:500]
                     or ("Not in submitted payroll" if not b else "")])
    money = {3, 4, 5, 6, 7, 8, 9, 10}
    end = c.write_rows(ws, r0 + 1, data, money)
    if data:
        c.total_row(ws, end, r0 + 1, end - 1, money, label_col=2)
    c.autosize(ws, max_width=45)
    c.footer(ws, end + 3, "Difference in net = TDS deducted + adjustments made during CA review.")
    wb.save(path)
    return Path(path)
