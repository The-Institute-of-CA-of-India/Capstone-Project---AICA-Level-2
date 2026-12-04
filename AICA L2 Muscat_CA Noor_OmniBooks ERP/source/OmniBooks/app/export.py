"""Export any report dict to Excel (.xlsx) or PDF. Both carry the customer's logo (Setup wizard) when one is set."""
import io
import os
from datetime import datetime

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XlImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RlImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from xml.sax.saxutils import escape

from . import brand
from .money import fmt, to_decimal

RED = brand.PRIMARY                             # heading colour
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
CA_LOGO = os.path.join(STATIC, "ca_logo_small.png")       # ICAI CA logo, flattened on white, for footers
CA_RATIO = 736 / 678                                        # width / height of the CA logo
BAD_SHEET_CHARS = set('[]:*?/' + chr(92))


def to_xlsx(report, company_line="", credit="", logo=None):
    has_logo = bool(logo and os.path.isfile(logo))
    LOGO = logo
    wb = Workbook()
    ws = wb.active
    ws.title = "".join(ch for ch in report["title"] if ch not in BAD_SHEET_CHARS)[:30]
    col = 2 if has_logo else 1                   # header text sits to the right of the logo
    ws.cell(row=1, column=col, value=report["title"]).font = Font(bold=True, size=14, color=RED)
    ws.cell(row=2, column=col, value=company_line)
    ws.cell(row=3, column=col, value=report.get("subtitle", ""))
    ws.cell(row=4, column=col, value=f"Exported {datetime.now():%d/%m/%Y %H:%M}")
    if has_logo:
        img = XlImage(LOGO)
        img.width, img.height = 96, 96
        ws.add_image(img, "A1")
        for r in range(1, 5):
            ws.row_dimensions[r].height = 19.5
    ws.append([])
    ws.append([c[0] for c in report["columns"]])
    hdr = ws.max_row
    for i in range(1, len(report["columns"]) + 1):
        cell = ws.cell(row=hdr, column=i)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=RED)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for idx, row in enumerate(report["rows"]):
        out = []
        for (label, kind), v in zip(report["columns"], row):
            out.append(to_decimal(v) if (kind == "money" and v is not None) else v)
        ws.append(out)
        r = ws.max_row
        for i, (label, kind) in enumerate(report["columns"], start=1):
            if kind == "money":
                ws.cell(row=r, column=i).number_format = "#,##0.000;[Red](#,##0.000)"
            if idx in report.get("bold", set()):
                ws.cell(row=r, column=i).font = Font(bold=True)
    for n in report.get("notes", []):
        ws.append([])
        ws.append([n])
    if credit:                                   # footer: [CA logo] + credit, small grey font, plus the print footer
        ws.append([])
        ws.append([None, f"{brand.CREDIT_BEFORE} {brand.DEVELOPER_NAME}  ·  {brand.EMAIL}"])
        r = ws.max_row
        ws.cell(row=r, column=2).font = Font(size=8, color="888888")
        ws.row_dimensions[r].height = 18
        if os.path.isfile(CA_LOGO):
            ca = XlImage(CA_LOGO)
            ca.height, ca.width = 22, int(22 * CA_RATIO)
            ws.add_image(ca, f"A{r}")
        ws.oddFooter.center.text = credit
        ws.oddFooter.center.size = 7
    for i, (label, kind) in enumerate(report["columns"], start=1):
        width = max([len(str(label))] + [len(str(r[i - 1])) for r in report["rows"][:500] if r[i - 1] is not None])
        ws.column_dimensions[get_column_letter(i)].width = min(max(15 if i == 1 and has_logo else 10, width + 2), 60)
    ws.freeze_panes = ws.cell(row=hdr + 1, column=1)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(report, company_line="", credit="", logo=None):
    has_logo = bool(logo and os.path.isfile(logo))
    LOGO = logo
    buf = io.BytesIO()
    wide = len(report["columns"]) > 6
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4) if wide else A4, leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=report["title"])
    st = getSampleStyleSheet()
    small = st["BodyText"].clone("small", fontSize=7.5, leading=9)
    title_style = st["Title"].clone("ltitle", alignment=0, fontSize=16, leading=19, spaceAfter=2)
    head = [Paragraph(f"<font color='#{RED}'><b>{escape(report['title'])}</b></font>", title_style),
            Paragraph(escape(company_line), st["Normal"]), Paragraph(escape(report.get("subtitle", "")), st["Normal"])]
    if has_logo:
        im = RlImage(LOGO, width=24 * mm, height=24 * mm)
        ht = Table([[im, head]], colWidths=[28 * mm, None])
        ht.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        head = [ht]
    story = head + [Spacer(1, 4 * mm)]
    data = [[Paragraph(f"<b>{escape(c[0])}</b>", small) for c in report["columns"]]]
    for row in report["rows"]:
        cells = []
        for (label, kind), v in zip(report["columns"], row):
            if kind == "money":
                cells.append(fmt(v) if v is not None else "")
            elif v is None:
                cells.append("")
            else:
                cells.append(Paragraph(escape(str(v)), small))
        data.append(cells)
    t = Table(data, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + RED)),
             ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 7.5),
             ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc")), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    for i, (label, kind) in enumerate(report["columns"]):
        if kind in ("money", "int"):
            style.append(("ALIGN", (i, 1), (i, -1), "RIGHT"))
    for idx in report.get("bold", set()):
        style.append(("FONTNAME", (0, idx + 1), (-1, idx + 1), "Helvetica-Bold"))
        style.append(("BACKGROUND", (0, idx + 1), (-1, idx + 1), colors.HexColor("#f6eeee")))
    t.setStyle(TableStyle(style))
    story.append(t)
    for n in report.get("notes", []):
        story += [Spacer(1, 3 * mm), Paragraph(escape(n), st["Normal"])]
    story += [Spacer(1, 3 * mm), Paragraph(f"Printed {datetime.now():%d/%m/%Y %H:%M}", small)]

    def footer(canvas, d):
        """Small grey footer: product credit with the CA logo + page number."""
        if credit:
            canvas.saveState()
            canvas.setFont("Helvetica", 6.5)
            canvas.setFillColor(colors.HexColor("#888888"))
            x, y = 12 * mm, 5.5 * mm
            canvas.drawString(x, y, brand.CREDIT_BEFORE)
            x += canvas.stringWidth(brand.CREDIT_BEFORE, "Helvetica", 6.5) + 1.5 * mm
            if os.path.isfile(CA_LOGO):
                h = 4.2 * mm
                canvas.drawImage(CA_LOGO, x, y - 1 * mm, width=h * CA_RATIO, height=h, mask="auto")
                x += h * CA_RATIO + 1 * mm
            canvas.drawString(x, y, brand.CREDIT_AFTER)
            canvas.drawRightString(d.pagesize[0] - 12 * mm, y, f"Page {d.page}")
            canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
