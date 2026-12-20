"""Shared report styling (Excel + PDF) and branding."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = "1F3A5F"
TEAL = "1B998B"
LIGHT = "EAF2F8"
BRAND = "Payroll Connect - Intelligent Payroll & Tax Compliance System"
DEVELOPER = "Developed by CA Chetana Shetty, Chetana & Associates, Chartered Accountants"
INR_FORMAT = '[>=10000000]##\\,##\\,##\\,##0;[>=100000]##\\,##\\,##0;##,##0'
INR_FORMAT_NEG = INR_FORMAT + ';-##,##0'

thin = Side(style="thin", color="B0BEC5")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
GROUP_FILL = PatternFill("solid", fgColor=TEAL)
TOTAL_FILL = PatternFill("solid", fgColor=LIGHT)


def num(v):
    if isinstance(v, Decimal):
        return float(v) if v != v.to_integral() else int(v)
    return v


def title_block(ws, company: dict, title: str, subtitle: str = "", width: int = 10) -> int:
    ws.cell(1, 1, company.get("name", "")).font = Font(bold=True, size=14, color=NAVY)
    ws.cell(2, 1, title).font = Font(bold=True, size=12)
    if subtitle:
        ws.cell(3, 1, subtitle).font = Font(italic=True, size=9, color="555555")
    return 5


def header_row(ws, row: int, headers: list[str], start_col: int = 1, fill=HEADER_FILL) -> None:
    for i, h in enumerate(headers):
        c = ws.cell(row, start_col + i, h)
        c.font = HEADER_FONT
        c.fill = fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    ws.row_dimensions[row].height = 32


def write_rows(ws, start_row: int, rows: list[list], money_cols: set[int] | None = None) -> int:
    money_cols = money_cols or set()
    r = start_row
    for values in rows:
        for c, v in enumerate(values, start=1):
            cell = ws.cell(r, c, num(v))
            cell.border = BORDER
            if c in money_cols:
                cell.number_format = INR_FORMAT_NEG
        r += 1
    return r


def total_row(ws, row: int, first_data_row: int, last_data_row: int, cols: set[int], label_col: int = 1,
              label: str = "TOTAL") -> None:
    ws.cell(row, label_col, label).font = Font(bold=True)
    for c in range(1, ws.max_column + 1):
        ws.cell(row, c).fill = TOTAL_FILL
        ws.cell(row, c).border = BORDER
    for c in cols:
        L = get_column_letter(c)
        cell = ws.cell(row, c, f"=SUM({L}{first_data_row}:{L}{last_data_row})")
        cell.font = Font(bold=True)
        cell.number_format = INR_FORMAT_NEG


def autosize(ws, min_width: int = 8, max_width: int = 40) -> None:
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None:
                continue
            text = str(cell.value)
            if text.startswith("="):
                text = "0000000000"
            widths[cell.column] = max(widths.get(cell.column, 0), min(len(text), max_width))
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = max(min_width, w + 2)


def footer(ws, row: int, note: str = "") -> None:
    ws.cell(row, 1, f"{BRAND} | {DEVELOPER} | Generated {datetime.now():%d-%m-%Y %H:%M}").font = \
        Font(italic=True, size=8, color="777777")
    if note:
        ws.cell(row + 1, 1, note).font = Font(italic=True, size=8, color="777777")


# ----------------------------------------------------------------- PDF helpers
def pdf_styles():
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("Brand", parent=ss["Title"], textColor=colors.HexColor("#" + NAVY), fontSize=15,
                          spaceAfter=2))
    ss.add(ParagraphStyle("Small", parent=ss["Normal"], fontSize=7.5, textColor=colors.HexColor("#666666")))
    ss.add(ParagraphStyle("Cell", parent=ss["Normal"], fontSize=8.5, leading=10))
    ss.add(ParagraphStyle("H3x", parent=ss["Heading3"], textColor=colors.HexColor("#" + TEAL), spaceBefore=6,
                          spaceAfter=3))
    return ss


def pdf_table_style(header_rows: int = 1, total_last: bool = False):
    from reportlab.lib import colors
    from reportlab.platypus import TableStyle
    cmds = [
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B0BEC5")),
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), colors.HexColor("#" + NAVY)),
        ("TEXTCOLOR", (0, 0), (-1, header_rows - 1), colors.white),
        ("FONTNAME", (0, 0), (-1, header_rows - 1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, header_rows), (-1, -1), "RIGHT"),
    ]
    if total_last:
        cmds += [("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#" + LIGHT)),
                 ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]
    return TableStyle(cmds)


def pdf_header(story, company: dict, title: str, subtitle: str = ""):
    from reportlab.platypus import Paragraph, Image, Table, Spacer
    ss = pdf_styles()
    logo = company.get("logo_path")
    left = [Paragraph(company.get("name", ""), ss["Brand"]),
            Paragraph((company.get("address") or "").replace("\n", ", "), ss["Small"])]
    if company.get("tan") or company.get("pan"):
        left.append(Paragraph(f"PAN: {company.get('pan') or '-'} &nbsp;&nbsp; TAN: {company.get('tan') or '-'}",
                              ss["Small"]))
    if logo and Path(logo).exists():
        try:
            img = Image(logo, width=60, height=40, kind="proportional")
            story.append(Table([[left, img]], colWidths=[None, 70]))
        except Exception:
            story.extend(left)
    else:
        story.extend(left)
    story.append(Spacer(1, 6))
    story.append(Paragraph(title, ss["Heading2"]))
    if subtitle:
        story.append(Paragraph(subtitle, ss["Small"]))
    story.append(Spacer(1, 6))


def pdf_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica-Oblique", 7)
    canvas.setFillGray(0.45)
    canvas.drawString(doc.leftMargin, 18, f"{BRAND} | {DEVELOPER}")
    canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 18,
                           f"Page {doc.page} | Generated {datetime.now():%d-%m-%Y %H:%M}")
    canvas.restoreState()
