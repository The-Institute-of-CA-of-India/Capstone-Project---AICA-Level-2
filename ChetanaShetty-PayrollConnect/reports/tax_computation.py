"""Employee-wise annual income-tax computation (Excel and PDF)."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from core.fy import fy_label, month_label
from core.money import inr
from core.tds_engine import TdsResult
from . import common as c

KIND_LABEL = {"actual": "Actual", "current": "Current month", "projected": "Projected", "not employed": "-",
              "missing": "Missing (nil)", "assumed": "Assumed (not received)"}


def _sections(res: TdsResult):
    proj = [[r.label, KIND_LABEL.get(r.kind, r.kind), r.figures.salary_regular, r.figures.irregular,
             r.figures.perquisites + r.figures.employer_nps, r.figures.total_salary,
             r.figures.tds if r.kind in ("actual", "assumed") else None] for r in res.rows]
    steps = [[s.label, s.amount, s.note] for s in res.tax.steps]
    slabs = [[f"{inr(l.lower)} - {inr(l.upper) if l.upper is not None else 'above'}", f"{l.rate}%", l.taxable, l.tax]
             for l in res.tax.slab_lines]
    tds = [
        ["Annual tax liability", res.annual_tax],
        ["Less: TDS deducted till last month (this employer)" +
         (f" - includes {inr(res.assumed_tds)} assumed for months not received" if res.assumed_tds else ""),
         res.tds_prior],
        ["Less: Previous employer TDS", res.prev_employer_tds],
        ["Balance tax liability", res.remaining_liability],
        ["Remaining payment periods (incl. current month)", res.remaining_periods],
        ["TDS for current month - salary", res.tds_normal],
        ["TDS for current month - incentives (incremental tax)", res.tds_incentive],
        ["Total TDS for current month", res.tds_total],
    ]
    return proj, steps, slabs, tds


def export_excel(path: Path, company: dict, emp: dict, start_year: int, month_index: int, res: TdsResult) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Tax Computation"
    r = c.title_block(ws, company, f"Annual Income-tax Computation - {fy_label(start_year)} "
                                   f"(as at {month_label(start_year, month_index)})",
                      f"{emp['emp_code']} - {emp['name']} | PAN {emp.get('pan') or 'not available'} | Regime: "
                      f"{res.regime.upper()} ({res.regime_source}) | {res.tax.calc_version}")
    proj, steps, slabs, tds = _sections(res)
    ws.cell(r, 1, "A. Salary - actual and projected").font = Font(bold=True, color=c.TEAL)
    c.header_row(ws, r + 1, ["Month", "Basis", "Regular salary", "Incentive / bonus / arrears",
                             "Perquisites & employer NPS", "Total salary", "TDS deducted"])
    end = c.write_rows(ws, r + 2, proj, {3, 4, 5, 6, 7})
    c.total_row(ws, end, r + 2, end - 1, {3, 4, 5, 6, 7})
    r = end + 2
    ws.cell(r, 1, f"Actual till date {inr(res.actual_salary)} | "
                  + (f"Assumed (months not received) {inr(res.assumed_salary)} | " if res.assumed_salary else "")
                  + f"Current month {inr(res.current_salary)} | "
                  f"Projected remaining {inr(res.projected_salary)}").font = Font(italic=True)
    r += 2
    ws.cell(r, 1, "B. Computation of total income and tax").font = Font(bold=True, color=c.TEAL)
    c.header_row(ws, r + 1, ["Particulars", "Amount (Rs.)", "Notes"])
    r = c.write_rows(ws, r + 2, steps, {2}) + 1
    ws.cell(r, 1, "C. Slab-wise tax").font = Font(bold=True, color=c.TEAL)
    c.header_row(ws, r + 1, ["Slab", "Rate", "Income in slab", "Tax"])
    r = c.write_rows(ws, r + 2, slabs, {3, 4}) + 1
    ws.cell(r, 1, "D. TDS for the month").font = Font(bold=True, color=c.TEAL)
    r = c.write_rows(ws, r + 1, tds, {2}) + 1
    if res.flags:
        ws.cell(r, 1, "E. Alerts / notes for CA review").font = Font(bold=True, color="C0392B")
        for f in res.flags:
            r += 1
            ws.cell(r, 1, "- " + f)
    c.autosize(ws, max_width=60)
    c.footer(ws, r + 3, "Computed by the deterministic tax engine using the CA-approved statutory configuration.")
    wb.save(path)
    return Path(path)


def export_pdf(path: Path, company: dict, emp: dict, start_year: int, month_index: int, res: TdsResult) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, Spacer
    ss = c.pdf_styles()
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=34)
    story = []
    c.pdf_header(story, company, f"Annual Income-tax Computation - {fy_label(start_year)}",
                 f"{emp['emp_code']} - {emp['name']} &nbsp;|&nbsp; PAN {emp.get('pan') or 'not available'} &nbsp;|&nbsp; "
                 f"As at {month_label(start_year, month_index)} &nbsp;|&nbsp; Regime: {res.regime.upper()} "
                 f"({res.regime_source})")
    proj, steps, slabs, tds = _sections(res)
    m = lambda v: "" if v is None else inr(v)
    story.append(Paragraph("A. Salary - actual and projected", ss["H3x"]))
    data = [["Month", "Basis", "Regular", "Incentive etc.", "Perq./NPS", "Total", "TDS"]]
    data += [[p[0], p[1], m(p[2]), m(p[3]), m(p[4]), m(p[5]), m(p[6])] for p in proj]
    data.append(["Total", "", m(sum(p[2] for p in proj)), m(sum(p[3] for p in proj)), m(sum(p[4] for p in proj)),
                 m(sum(p[5] for p in proj)), m(sum((p[6] or 0) for p in proj))])
    t = Table(data, repeatRows=1)
    t.setStyle(c.pdf_table_style(total_last=True))
    story.append(t)
    story.append(Paragraph("B. Computation of total income and tax", ss["H3x"]))
    t = Table([["Particulars", "Amount (Rs.)"]] + [[Paragraph(s[0], ss["Cell"]), m(s[1])] for s in steps],
              colWidths=[380, 120], repeatRows=1)
    t.setStyle(c.pdf_table_style())
    story.append(t)
    if slabs:
        story.append(Paragraph("C. Slab-wise tax", ss["H3x"]))
        t = Table([["Slab", "Rate", "Income in slab", "Tax"]] + [[s[0], s[1], m(s[2]), m(s[3])] for s in slabs])
        t.setStyle(c.pdf_table_style())
        story.append(t)
    story.append(Paragraph("D. TDS for the month", ss["H3x"]))
    t = Table([["Particulars", "Amount"]] + [[x[0], m(x[1]) if not isinstance(x[1], int) else str(x[1])] for x in tds],
              colWidths=[380, 120])
    t.setStyle(c.pdf_table_style())
    story.append(t)
    if res.flags:
        story.append(Paragraph("E. Alerts / notes for CA review", ss["H3x"]))
        for f in res.flags:
            story.append(Paragraph("&bull; " + f, ss["Cell"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(f"Statutory configuration: {res.tax.calc_version}. Computed by a deterministic engine; "
                           f"no AI model is used for tax computation.", ss["Small"]))
    doc.build(story, onFirstPage=c.pdf_footer, onLaterPages=c.pdf_footer)
    return Path(path)
