"""Monthly TDS summary (company-wise and employee-wise) - assists challan payment and Form 24Q."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from core.fy import fy_label, month_label
from core.money import D, ZERO
from database.models import APPROVED_STATUSES
from database.repository import Repository
from . import common as c


def build(repo: Repository, run_id: int, reveal_pan: bool) -> tuple[dict, list[list]]:
    run = repo.get_run(run_id)
    company = repo.get_company(run["company_id"])
    rows = repo.run_rows(run_id, reveal=reveal_pan)
    tds_meta = repo.monthly_tds(run_id)
    out = []
    for r in rows:
        hist = repo.employee_year_history(r["employee_id"], run["fy"])
        cumulative = sum((h["tds_normal"] + h["tds_incentive"] for i, h in hist.items() if i < run["month_index"]),
                         ZERO)
        cur = r["tds_normal"] + r["tds_incentive"]
        meta = tds_meta.get(r["employee_id"], {})
        out.append([r["emp_code"], r["name"], r.get("pan") or "PAN NOT AVAILABLE", r["earned_gross"],
                    r["tds_normal"], r["tds_incentive"], cur, cumulative + cur, D(meta.get("annual_tax")),
                    (meta.get("regime") or "").upper(), "Yes" if meta.get("override_reason") else ""])
    return {"run": run, "company": company}, out


def export(repo: Repository, run_id: int, path: Path, reveal_pan: bool = True) -> Path:
    info, data = build(repo, run_id, reveal_pan)
    run, company = info["run"], info["company"]
    wb = Workbook()
    ws = wb.active
    ws.title = "TDS Summary"
    r = c.title_block(ws, company, f"Monthly Salary TDS Summary - {month_label(run['fy'], run['month_index'])}",
                      f"TAN: {company.get('tan') or 'NOT ENTERED'} | Financial / Tax year {fy_label(run['fy'])} | "
                      f"Payroll version {run['version']} ({run['status']})")
    heads = ["Emp. Code", "Employee Name", "PAN", "Current month salary", "TDS (salary)", "TDS on incentives",
             "Current month TDS", "Cumulative TDS (year to date)", "Projected annual tax", "Regime", "CA override"]
    c.header_row(ws, r, heads)
    end = c.write_rows(ws, r + 1, data, {4, 5, 6, 7, 8, 9})
    if data:
        c.total_row(ws, end, r + 1, end - 1, {4, 5, 6, 7, 8, 9}, label_col=2)
    ws.cell(end + 2, 1, "Employees without PAN: " + str(sum(1 for d in data if d[2] == "PAN NOT AVAILABLE"))) \
        .font = Font(italic=True)
    ws.cell(end + 3, 1, "This summary assists TDS deposit and quarterly statement preparation; statutory filing is "
                        "outside the scope of Phase 1.").font = Font(italic=True, size=8)
    c.autosize(ws)
    c.footer(ws, end + 5, "CONFIDENTIAL" if reveal_pan else "PAN masked")
    wb.save(path)
    return Path(path)
