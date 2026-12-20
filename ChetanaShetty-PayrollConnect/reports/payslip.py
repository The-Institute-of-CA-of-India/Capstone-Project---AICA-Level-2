"""Employee payslips (PDF) - individual or bulk."""
from __future__ import annotations

from pathlib import Path

from core.fy import month_label
from core.money import inr, D, ZERO
from core.payroll_engine import COMPONENT_LABELS, FIXED_COMPONENTS, EARNING_LABELS, DEDUCTION_LABELS
from database.repository import Repository
from . import common as c


def _story_for(company: dict, run: dict, row: dict, story: list) -> None:
    from reportlab.platypus import Paragraph, Table, Spacer, PageBreak
    ss = c.pdf_styles()
    c.pdf_header(story, company, f"Payslip for {month_label(run['fy'], run['month_index'])}")
    info = [
        ["Employee code", row["emp_code"], "Name", row["name"]],
        ["Designation", row.get("designation") or "", "Department", row.get("department") or ""],
        ["PAN", row.get("pan") or "-", "Bank A/c", row.get("bank_account") or "-"],
        ["Days in month", str(row["month_days"]), "Paid days", str(D(row["paid_days"]).normalize())],
        ["Leave without pay", str(D(row.get("lwp_days")).normalize()), "Holiday days",
         str(D(row.get("holiday_days")).normalize())],
    ]
    t = Table(info, colWidths=[95, 160, 95, 180])
    from reportlab.lib import colors
    t.setStyle([("FONTSIZE", (0, 0), (-1, -1), 8.5), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#B0BEC5")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#" + c.LIGHT)),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#" + c.LIGHT))])
    story.append(t)
    story.append(Spacer(1, 8))
    earnings = [(COMPONENT_LABELS[k], row[f"earned_{k}"]) for k in FIXED_COMPONENTS if row[f"earned_{k}"]]
    earnings += [(EARNING_LABELS[k], row[k]) for k in EARNING_LABELS if row.get(k)]
    deductions = [("Income-tax (TDS)", row["tds_normal"]), ("TDS on Incentives", row["tds_incentive"])]
    deductions = [d for d in deductions if d[1]]
    deductions += [(DEDUCTION_LABELS[k], row[k]) for k in DEDUCTION_LABELS if row.get(k)]
    n = max(len(earnings), len(deductions))
    data = [["Earnings", "Amount (Rs.)", "Deductions", "Amount (Rs.)"]]
    for i in range(n):
        e = earnings[i] if i < len(earnings) else ("", None)
        d = deductions[i] if i < len(deductions) else ("", None)
        data.append([e[0], inr(e[1]) if e[1] is not None else "", d[0], inr(d[1]) if d[1] is not None else ""])
    data.append(["Earned Gross Salary", inr(row["earned_gross"]), "Total Deductions", inr(row["total_deductions"])])
    t = Table(data, colWidths=[160, 95, 180, 95])
    t.setStyle(c.pdf_table_style(total_last=True))
    story.append(t)
    story.append(Spacer(1, 10))
    net = Table([["NET SALARY PAYABLE", "Rs. " + inr(row["net_pay"])]], colWidths=[435, 95])
    net.setStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#" + c.NAVY)),
                  ("TEXTCOLOR", (0, 0), (-1, -1), colors.white), ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                  ("ALIGN", (1, 0), (1, 0), "RIGHT")])
    story.append(net)
    story.append(Spacer(1, 10))
    if D(row.get("perquisites")) or D(row.get("employer_nps")):
        story.append(Paragraph(f"Non-cash taxable items (not part of net pay): perquisites Rs.{inr(row.get('perquisites'))}, "
                               f"employer NPS Rs.{inr(row.get('employer_nps'))}.", ss["Small"]))
    story.append(Paragraph("This is a computer-generated payslip and does not require a signature.", ss["Small"]))
    story.append(PageBreak())


def export(repo: Repository, run_id: int, path: Path, employee_ids: list[int] | None = None,
           reveal: bool = False) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate
    run = repo.get_run(run_id)
    company = repo.get_company(run["company_id"])
    rows = repo.run_rows(run_id, reveal=reveal)
    if employee_ids:
        rows = [r for r in rows if r["employee_id"] in employee_ids]
    if not reveal:
        for r in rows:
            r["pan"] = r.get("pan_masked") or ""
            r["bank_account"] = r.get("bank_account_masked") or ""
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=32, rightMargin=32, topMargin=30, bottomMargin=34,
                            title=f"Payslips {month_label(run['fy'], run['month_index'])}")
    story: list = []
    for r in rows:
        _story_for(company, run, r, story)
    if story:
        story.pop()  # trailing page break
    doc.build(story, onFirstPage=c.pdf_footer, onLaterPages=c.pdf_footer)
    return Path(path)
