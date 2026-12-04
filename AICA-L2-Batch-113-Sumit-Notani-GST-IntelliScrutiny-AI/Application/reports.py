"""
GST IntelliScrutiny AI - Report generation (Word, Excel, PDF)
==============================================================
All reports carry the mandatory draft disclaimer. Text written to Excel is
passed through engine.safe_cell() to prevent spreadsheet formula injection.
"""
from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal

from engine import (APP_NAME, APP_VERSION, DRAFT_DISCLAIMER, HEADS, ReconciliationResult,
                    fmt_inr, itc_regime, proceedings_regime, safe_cell)

NAVY = "0B2545"
TEAL = "13817D"
EMERALD = "2E9E5B"
AMBER = "E8A33D"
RED = "C0392B"
BRANDING = "AICA Level 2 - Batch 113 - Capstone Edition | Developed by CA Sumit Notani"


def _notice_rows(notice: dict):
    fields = [("Taxpayer", "taxpayer_name"), ("GSTIN", "gstin"), ("Notice type", "notice_type"),
              ("Reference no.", "notice_reference"), ("Notice date", "notice_date"),
              ("Financial year", "financial_year"), ("Tax period", "tax_period"),
              ("Issuing authority", "issuing_authority"), ("Response deadline", "response_deadline")]
    rows = []
    for label, k in fields:
        v = (notice or {}).get(k)
        rows.append((label, "Not stated" if v in (None, "", []) else str(v)))
    for label, k in (("Tax amount", "tax_amount"), ("Interest", "interest_amount"),
                     ("Penalty", "penalty_amount"), ("Total demand", "total_demand")):
        v = (notice or {}).get(k)
        if v not in (None, ""):
            try:
                rows.append((label, fmt_inr(Decimal(str(v)))))
            except Exception:
                rows.append((label, str(v)))
    return rows


# ------------------------------------------------------------------ WORD
def build_docx(reply_text: str, notice: dict, result: ReconciliationResult | None,
               reply_source: str = "") -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(11)

    p = doc.add_paragraph()
    r = p.add_run(DRAFT_DISCLAIMER)
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor.from_string(RED)
    r.bold = True

    h = doc.add_heading("Draft Reply to GST Notice", level=1)
    for run in h.runs:
        run.font.color.rgb = RGBColor.from_string(NAVY)
    sub = doc.add_paragraph(f"{APP_NAME} - {reply_source or 'Draft'} - generated "
                            f"{datetime.now().strftime('%d-%m-%Y %H:%M')}")
    sub.runs[0].font.size = Pt(9)
    sub.runs[0].italic = True

    doc.add_heading("Notice particulars (as verified by user)", level=2)
    t = doc.add_table(rows=0, cols=2)
    t.style = "Light Grid Accent 1"
    for label, val in _notice_rows(notice):
        c = t.add_row().cells
        c[0].text, c[1].text = label, val

    if result and result.categories:
        doc.add_heading("Reconciliation summary (deterministic engine)", level=2)
        t = doc.add_table(rows=1, cols=4)
        t.style = "Light Grid Accent 1"
        for i, hd in enumerate(("Particulars", "Outward liability", "ITC", "Total")):
            t.rows[0].cells[i].text = hd
        for row in result.summary_rows():
            c = t.add_row().cells
            c[0].text = row[0]
            for i in range(1, 4):
                c[i].text = fmt_inr(row[i])
                c[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        doc.add_paragraph(f"Reconciliation percentage: {result.reconciled_pct}%  |  "
                          f"Unresolved: {result.unresolved_pct}%")

    doc.add_heading("Draft reply", level=2)
    for line in (reply_text or "").splitlines():
        para = doc.add_paragraph(line)
        para.paragraph_format.space_after = Pt(2)

    doc.add_paragraph()
    f = doc.add_paragraph(BRANDING)
    f.runs[0].font.size = Pt(8)
    bio = io.BytesIO()
    doc.save(bio)
    return bio.getvalue()


# ------------------------------------------------------------------ EXCEL
def build_xlsx(result: ReconciliationResult, notice: dict | None = None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    thin = Side(style="thin", color="BBBBBB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hfill = PatternFill("solid", fgColor=NAVY)
    hfont = Font(color="FFFFFF", bold=True)
    money = '#,##,##0.00'

    def header(ws, row, values):
        for i, v in enumerate(values, 1):
            c = ws.cell(row=row, column=i, value=safe_cell(v))
            c.fill, c.font, c.border = hfill, hfont, border
            c.alignment = Alignment(wrap_text=True, vertical="center")

    # --- Summary
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = f"{APP_NAME} - Reconciliation Report"
    ws["A1"].font = Font(size=14, bold=True, color=NAVY)
    ws["A2"] = safe_cell(BRANDING)
    ws["A3"] = safe_cell(DRAFT_DISCLAIMER)
    ws["A3"].font = Font(color=RED, italic=True, size=9)
    ws["A3"].alignment = Alignment(wrap_text=True)
    ws.merge_cells("A3:D3")
    ws.row_dimensions[3].height = 60
    r = 5
    for label, val in _notice_rows(notice or {}):
        ws.cell(row=r, column=1, value=safe_cell(label)).font = Font(bold=True)
        ws.cell(row=r, column=2, value=safe_cell(val))
        r += 1
    ws.cell(row=r, column=1, value="Financial year (reconciliation)").font = Font(bold=True)
    ws.cell(row=r, column=2, value=safe_cell(result.financial_year))
    r += 2
    header(ws, r, ["Particulars", "Outward liability (₹)", "ITC (₹)", "Total (₹)"])
    first = r + 1
    for row in result.summary_rows():
        r += 1
        ws.cell(row=r, column=1, value=safe_cell(row[0])).border = border
        for i in range(1, 4):
            c = ws.cell(row=r, column=i + 1, value=float(row[i]))
            c.number_format, c.border = money, border
    # formula cross-check row (gross - valid = unresolved)
    r += 1
    ws.cell(row=r, column=1, value="Check: Gross - Valid adjustments (should equal Unresolved)").font = Font(italic=True)
    for col in (2, 3, 4):
        L = get_column_letter(col)
        c = ws.cell(row=r, column=col, value=f"={L}{first}-{L}{first + 1}")
        c.number_format = money
    r += 2
    ws.cell(row=r, column=1, value="Reconciliation percentage").font = Font(bold=True)
    ws.cell(row=r, column=2, value=f"{result.reconciled_pct}%" if result.reconciled_pct is not None else "N/A")
    r += 1
    ws.cell(row=r, column=1, value="Unresolved percentage").font = Font(bold=True)
    ws.cell(row=r, column=2, value=f"{result.unresolved_pct}%" if result.unresolved_pct is not None else "N/A")
    r += 2
    ws.cell(row=r, column=1, value="ITC regime note").font = Font(bold=True)
    ws.cell(row=r, column=2, value=safe_cell(itc_regime(result.fy_start)))
    r += 1
    ws.cell(row=r, column=1, value="Proceedings regime note").font = Font(bold=True)
    ws.cell(row=r, column=2, value=safe_cell(proceedings_regime(result.fy_start)))
    ws.column_dimensions["A"].width = 58
    for col in "BCD":
        ws.column_dimensions[col].width = 22

    # --- Head-wise
    ws2 = wb.create_sheet("Head-wise")
    header(ws2, 1, ["Category", "Line", "IGST", "CGST", "SGST", "Cess", "Total"])
    r = 1
    for cat, c in result.categories.items():
        for label, d in ((f"{c.source_a} (reported)", c.reported_a), (f"{c.source_b} (reported)", c.reported_b),
                         ("Difference (A - B)", c.signed_difference),
                         ("Valid adjustments", c.valid_adjustments_by_head),
                         ("Unresolved", c.unresolved_by_head)):
            r += 1
            ws2.cell(row=r, column=1, value=cat)
            ws2.cell(row=r, column=2, value=safe_cell(label))
            for i, h in enumerate(HEADS):
                cell = ws2.cell(row=r, column=3 + i, value=float(d[h]))
                cell.number_format = money
            cell = ws2.cell(row=r, column=7, value=f"=SUM(C{r}:F{r})")
            cell.number_format = money
        r += 1
    for col, w in zip("ABCDEFG", (12, 28, 15, 15, 15, 12, 16)):
        ws2.column_dimensions[col].width = w

    # --- Detail
    ws3 = wb.create_sheet("Detailed items")
    cols = ["Record ID", "Category", "Line type", "Tax period", "Description", "IGST", "CGST", "SGST",
            "Cess", "Total", "Evidence ref", "Evidence status", "Counted as valid adjustment", "Reason not counted",
            "Remarks"]
    header(ws3, 1, cols)
    amber = PatternFill("solid", fgColor="FCEBC8")
    for r, it in enumerate(result.items, start=2):
        vals = [it.record_id, it.category, it.line_type, it.tax_period, it.description,
                float(it.amounts["igst"]), float(it.amounts["cgst"]), float(it.amounts["sgst"]),
                float(it.amounts["cess"]), float(it.total), it.evidence_ref, it.evidence_status,
                ("Yes" if it.is_valid_adjustment else "No") if it.is_adjustment else "n/a (reported figure)",
                it.exclusion_reason, it.remarks]
        for i, v in enumerate(vals, 1):
            c = ws3.cell(row=r, column=i, value=safe_cell(v))
            c.border = border
            if isinstance(v, float):
                c.number_format = money
            if it.is_adjustment and not it.is_valid_adjustment:
                c.fill = amber
    for i, w in enumerate((12, 10, 13, 12, 50, 13, 13, 13, 10, 14, 26, 15, 18, 28, 30), 1):
        ws3.column_dimensions[get_column_letter(i)].width = w

    # --- Validation
    ws4 = wb.create_sheet("Validation flags")
    header(ws4, 1, ["Severity", "Code", "Record", "Category", "Message"])
    for r, iss in enumerate(result.issues, start=2):
        for i, v in enumerate((iss.severity, iss.code, iss.record_id, iss.category, iss.message), 1):
            ws4.cell(row=r, column=i, value=safe_cell(v))
    for col, w in zip("ABCDE", (10, 26, 12, 10, 110)):
        ws4.column_dimensions[col].width = w

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


# ------------------------------------------------------------------ PDF
def build_pdf(notice: dict, result: ReconciliationResult | None, findings: list[str],
              legal_refs: list[dict], observations: str = "", case_title: str = "") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

    def esc(s):
        # Standard PDF fonts have no Rupee glyph, so "Rs." is used in the PDF report
        return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("₹", "Rs. "))

    def money(v):
        return "Rs. " + fmt_inr(v, symbol=False)

    bio = io.BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"{APP_NAME} - Analysis Report", author="CA Sumit Notani")
    ss = getSampleStyleSheet()
    navy = colors.HexColor("#" + NAVY)
    teal = colors.HexColor("#" + TEAL)
    H1 = ParagraphStyle("H1", parent=ss["Title"], textColor=navy, fontSize=18)
    H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=teal, fontSize=12.5, spaceBefore=8)
    B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=9.5, leading=13)
    S = ParagraphStyle("S", parent=B, fontSize=8, textColor=colors.HexColor("#555555"), alignment=TA_CENTER)
    D = ParagraphStyle("D", parent=B, fontSize=8.5, textColor=colors.HexColor("#" + RED),
                       borderColor=colors.HexColor("#" + RED), borderWidth=0.6, borderPadding=5)

    def table(data, widths, money_cols=()):
        t = Table(data, colWidths=widths, repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), navy), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                 ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                 ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF6F6")])]
        for c in money_cols:
            style.append(("ALIGN", (c, 1), (c, -1), "RIGHT"))
        t.setStyle(TableStyle(style))
        return t

    E = []
    E.append(Paragraph(APP_NAME, H1))
    E.append(Paragraph("AI-Powered GST Scrutiny, Reconciliation and Litigation Assistance System", S))
    E.append(Paragraph(BRANDING, S))
    E.append(Spacer(1, 6))
    E.append(Paragraph(esc(case_title or "GST Notice Analysis Report"), H2))
    E.append(Paragraph(f"Generated on {datetime.now().strftime('%d-%m-%Y %H:%M')}", B))
    E.append(Spacer(1, 4))
    E.append(Paragraph(esc(DRAFT_DISCLAIMER), D))

    E.append(Paragraph("1. Notice summary", H2))
    E.append(table([["Particular", "Details"]] + [[esc(a), Paragraph(esc(b), B)] for a, b in _notice_rows(notice)],
                   [50 * mm, 124 * mm]))
    alls = (notice or {}).get("allegations") or []
    if alls:
        E.append(Spacer(1, 4))
        E.append(Paragraph("<b>Allegations / discrepancies communicated:</b>", B))
        for a in alls:
            E.append(Paragraph("&bull; " + esc(a), B))

    if result and result.categories:
        E.append(Paragraph("2. Reconciliation results (deterministic Python engine)", H2))
        data = [["Particulars", "Outward liability", "ITC", "Total"]]
        for row in result.summary_rows():
            data.append([Paragraph(esc(row[0]), B)] + [money(v) for v in row[1:]])
        E.append(table(data, [76 * mm, 33 * mm, 32 * mm, 33 * mm], money_cols=(1, 2, 3)))
        E.append(Spacer(1, 3))
        E.append(Paragraph(f"<b>Reconciliation percentage:</b> {result.reconciled_pct}% &nbsp;&nbsp; "
                           f"<b>Unresolved percentage:</b> {result.unresolved_pct}%", B))
        E.append(Paragraph("<b>ITC regime:</b> " + esc(itc_regime(result.fy_start)), B))
        E.append(Paragraph("<b>Proceedings regime:</b> " + esc(proceedings_regime(result.fy_start)), B))

        E.append(Paragraph("3. Reconciling adjustments", H2))
        data = [["ID", "Description", "Amount", "Evidence", "Counted"]]
        for it in result.items:
            if it.is_adjustment:
                data.append([it.record_id, Paragraph(esc(it.description), B), money(it.total),
                             Paragraph(esc(it.evidence_ref or "-"), B),
                             "Yes" if it.is_valid_adjustment else Paragraph("No - " + esc(it.exclusion_reason), B)])
        E.append(table(data, [16 * mm, 66 * mm, 26 * mm, 36 * mm, 30 * mm], money_cols=(2,)))

    E.append(Paragraph("4. Key findings and validation flags", H2))
    if findings:
        for f in findings:
            E.append(Paragraph("&bull; " + esc(f), B))
    else:
        E.append(Paragraph("No findings recorded.", B))

    E.append(Paragraph("5. Legal research references (local knowledge base)", H2))
    if legal_refs:
        for e in legal_refs:
            E.append(Paragraph(f"<b>{esc(e['reference'])}</b> - {esc(e['title'])}<br/>"
                               f"<font size=8>{esc(e['summary'])}<br/><i>Status: {esc(e['verification_status'])} | "
                               f"Source: {esc(e['source_url'])}</i></font>", B))
            E.append(Spacer(1, 3))
    else:
        E.append(Paragraph("No legal references retrieved in this session.", B))

    E.append(Paragraph("6. Professional observations", H2))
    E.append(Paragraph(esc(observations or "[To be completed by the reviewing Chartered Accountant]")
                       .replace("\n", "<br/>"), B))

    E.append(Paragraph("7. Review disclaimer", H2))
    E.append(Paragraph(
        "This report was produced by an educational prototype. Figures are computed by a deterministic engine "
        "from user-supplied data; AI outputs (where used) are drafts. Legal summaries are preliminary research "
        "notes, not authenticated statutory extracts. Unresolved differences are not automatically tax "
        "liabilities. Independent professional verification by the Chartered Accountant is mandatory. "
        "This tool is not approved or endorsed by ICAI.", B))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(18 * mm, 9 * mm, f"{APP_NAME} v{APP_VERSION} - Draft for professional review")
        canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(E, onFirstPage=footer, onLaterPages=footer)
    return bio.getvalue()
