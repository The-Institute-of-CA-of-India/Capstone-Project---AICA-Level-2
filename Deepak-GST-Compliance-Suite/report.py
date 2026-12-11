"""Professional Word, Excel and PDF report export."""
import datetime as dt
import io

import pandas as pd

NAVY, TEAL, RED, AMBER, GREEN, LIGHT, GREY = "1F3864", "1B7F8C", "C0392B", "E39B00", "2E8B57", "EAF0F8", "F5F6F8"
SECTIONS = [
    ("Missing in GSTR-2B - ITC at risk", "missing_in_2b",
     "Invoices booked in your purchase register but not reflecting in GSTR-2B. ITC cannot be safely claimed until the vendor files/amends."),
    ("In GSTR-2B but not in books", "missing_in_books",
     "Invoices the vendor has reported but are not in your books. Check for unbooked purchases or wrong GSTIN."),
    ("Value mismatches", "mismatch",
     "Invoice found on both sides, but tax differs by more than Rs 1. Positive difference means books are higher than 2B."),
]


def inr(v) -> str:
    """Indian digit grouping: 1,23,456.00"""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    neg, v = v < 0, abs(v)
    whole, frac = f"{v:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head: parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return ("-" if neg else "") + whole + "." + frac


def _cell(v):
    if isinstance(v, (pd.Timestamp, dt.datetime, dt.date)):
        return v.strftime("%d-%b-%Y") if not pd.isna(v) else ""
    if isinstance(v, bool): return str(v)
    import numbers
    if isinstance(v, numbers.Integral): return f"{int(v):,}"
    if isinstance(v, numbers.Real): return inr(v)
    try:
        import numpy as np
        if isinstance(v, np.generic): return inr(v)
    except Exception:
        pass
    return "" if v is None else str(v)


def _risk_cols(risk):
    keep = ["Vendor Name", "GSTIN", "Issues", "ITC at risk (Rs)", "Risk Score", "Risk"]
    return risk[[c for c in keep if c in risk.columns]]


def _headline(res) -> str:
    s = res["summary"]
    return (f"{s['Matched']} of {s['Invoices in books']} invoices in books matched GSTR-2B. "
            f"{s['Missing in 2B']} invoice(s) are missing in 2B, putting Rs {inr(s['ITC at risk (missing in 2B)'])} of ITC at risk. "
            f"{s['Missing in books']} invoice(s) appear only in 2B and {s['Value mismatch']} have value mismatches.")


def _kpis(res):
    s = res["summary"]
    return [("Matched", s["Matched"], GREEN), ("Missing in 2B", s["Missing in 2B"], RED),
            ("Missing in books", s["Missing in books"], AMBER), ("Value mismatch", s["Value mismatch"], AMBER),
            ("ITC at risk (Rs)", inr(s["ITC at risk (missing in 2B)"]), RED)]


# ----------------------------------------------------------------- WORD
def _bridge_rows(br):
    nd = "NIL" if abs(br["diff"]) < 0.01 else inr(br["diff"])
    return ([("ITC available as per GSTR-2B", inr(br["g2b"]), True)] + [(l, inr(v), False) for l, v in br["reasons"]]
            + [("ITC as per purchase register", inr(br["books"]), True), ("Net difference", nd, True)])


def _src(res, key):
    """Uploaded data used for the reconciliation (after period / GSTIN selection)."""
    df = res.get(key)
    if df is None: return None
    df = df.copy()
    if "Recipient GSTIN" in df.columns:
        df.insert(0, "Client GSTIN", df.pop("Recipient GSTIN"))
    return df.reset_index(drop=True)


def word_report(res, risk, firm, client, period, issues=None) -> bytes:
    risk = _risk_cols(risk)
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    def shade(cell, hex_):
        tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hex_); tcPr.append(sh)

    def run(p, text, size=10, bold=False, color=None):
        r = p.add_run(text); r.font.size = Pt(size); r.bold = bold
        if color: r.font.color.rgb = RGBColor.from_string(color)
        return r

    def heading(doc, text):
        p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(14); p.paragraph_format.space_after = Pt(4)
        run(p, text, 14, True, NAVY)
        pPr = p._p.get_or_add_pPr(); b = OxmlElement("w:pBdr"); bt = OxmlElement("w:bottom")
        for k, v in (("val", "single"), ("sz", "8"), ("space", "1"), ("color", TEAL)): bt.set(qn(f"w:{k}"), v)
        b.append(bt); pPr.append(b)

    def table(doc, df, risk_col=None):
        if df.empty:
            p = doc.add_paragraph(); run(p, "No exceptions found.", 10, False, GREEN); return
        t = doc.add_table(rows=1, cols=len(df.columns)); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.style = "Table Grid"
        for i, c in enumerate(df.columns):
            cell = t.rows[0].cells[i]; shade(cell, NAVY); cell.text = ""
            run(cell.paragraphs[0], str(c), 8.5, True, "FFFFFF")
        for n, (_, row) in enumerate(df.iterrows()):
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""; p = cells[i].paragraphs[0]
                txt = _cell(v); num = isinstance(v, (int, float)) or hasattr(v, "dtype")
                col = None
                if risk_col and df.columns[i] == risk_col:
                    col = {"High": RED, "Medium": AMBER, "Low": GREEN, "Error": RED, "Warning": AMBER, "Info": TEAL}.get(txt)
                run(p, txt, 8.5, bool(col), col)
                if num and not (risk_col and df.columns[i] == "Issues"): p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                if n % 2: shade(cells[i], GREY)

    d = Document()
    sec = d.sections[0]; sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    for m in ("left_margin", "right_margin"): setattr(sec, m, Cm(1.8))
    sec.top_margin = sec.bottom_margin = Cm(1.6)
    d.styles["Normal"].font.name = "Calibri"

    # title band
    band = d.add_table(rows=1, cols=1); band.alignment = WD_TABLE_ALIGNMENT.CENTER
    c = band.rows[0].cells[0]; shade(c, NAVY); c.text = ""
    run(c.paragraphs[0], "GST RECONCILIATION REPORT", 20, True, "FFFFFF")
    p2 = c.add_paragraph(); run(p2, "GSTR-2B vs Purchase Register - Input Tax Credit review", 10.5, False, "DCE6F2")

    info = d.add_table(rows=1, cols=4); info.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, (k, v) in zip(info.rows[0].cells, [("Client", client), ("Period", period), ("Prepared by", firm),
                                                  ("Date", dt.date.today().strftime("%d %b %Y"))]):
        shade(cell, LIGHT); cell.text = ""; run(cell.paragraphs[0], k + "\n", 8, False, "666666"); run(cell.paragraphs[0], v, 10.5, True, NAVY)

    heading(d, "1. Summary")
    kt = d.add_table(rows=1, cols=5); kt.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, (lab, val, col) in zip(kt.rows[0].cells, _kpis(res)):
        shade(cell, GREY); cell.text = ""; p = cell.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run(p, str(val) + "\n", 20, True, col); run(p, lab, 9, False, "555555")
    p = d.add_paragraph(); p.paragraph_format.space_before = Pt(8); run(p, _headline(res), 10.5)
    s = res["summary"]
    p = d.add_paragraph(); run(p, f"ITC as per books: Rs {inr(s['ITC as per books'])}   |   ITC as per GSTR-2B: Rs {inr(s['ITC as per 2B'])}   |   Invalid GSTINs: {s['Invalid GSTINs']}", 9.5, False, "555555")

    for n, (title, key, note) in enumerate(SECTIONS, start=2):
        heading(d, f"{n}. {title}")
        p = d.add_paragraph(); run(p, note, 9, False, "666666"); table(d, res[key])
    heading(d, f"{len(SECTIONS) + 2}. Vendor risk"); table(d, risk, risk_col="Risk")
    if issues is not None:
        heading(d, f"{len(SECTIONS) + 3}. Data sanity checks")
        p = d.add_paragraph(); run(p, f"{int((issues['Severity']=='Error').sum())} error(s), {int((issues['Severity']=='Warning').sum())} warning(s), {int((issues['Severity']=='Info').sum())} info. Showing up to 40 rows.", 9, False, "666666")
        table(d, issues[["Severity", "Check", "Source", "Invoice No", "Detail"]].head(40), risk_col="Severity")

    for title, key in (("Annexure A - Purchase register (as uploaded)", "src_books"), ("Annexure B - GSTR-2B (as uploaded)", "src_2b")):
        df = _src(res, key)
        if df is not None:
            d.add_page_break(); heading(d, title)
            p = d.add_paragraph(); run(p, f"{len(df)} invoice(s) used in this reconciliation.", 9, False, "666666"); table(d, df)

    p = d.add_paragraph(); p.paragraph_format.space_before = Pt(16)
    run(p, "Prepared from dummy/sample data for demonstration. Verify against the GST portal before taking any filing or ITC decision.", 8, False, "888888")
    # footer
    fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run(fp, f"{firm}  |  GST Reconciliation  |  Page ", 8, False, "888888")
    for tag, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        r = fp.add_run(); r.font.size = Pt(8)
        if tag:
            f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), tag); r._r.append(f)
        else:
            it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; r._r.append(it)
    buf = io.BytesIO(); d.save(buf); return buf.getvalue()


# ----------------------------------------------------------------- EXCEL
def excel_report(res, risk, firm="", client="", period="", issues=None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    thin = Side(style="thin", color="D0D5DD"); box = Border(left=thin, right=thin, top=thin, bottom=thin)
    fill = lambda h: PatternFill("solid", fgColor=h)
    wb = Workbook(); ws = wb.active; ws.title = "Summary"; ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = NAVY
    ws.merge_cells("B2:G2"); ws["B2"] = "GST RECONCILIATION REPORT"
    ws["B2"].font = Font(size=20, bold=True, color="FFFFFF"); ws["B2"].fill = fill(NAVY)
    ws["B2"].alignment = Alignment(vertical="center", indent=1); ws.row_dimensions[2].height = 38
    ws.merge_cells("B3:G3"); ws["B3"] = "GSTR-2B vs Purchase Register - Input Tax Credit review"
    ws["B3"].font = Font(size=10.5, color="DCE6F2"); ws["B3"].fill = fill(NAVY); ws["B3"].alignment = Alignment(indent=1)
    for i, (k, v) in enumerate([("Client", client), ("Period", period), ("Prepared by", firm),
                                ("Date", dt.date.today().strftime("%d %b %Y"))]):
        ws.cell(5 + i, 2, k).font = Font(bold=True, color="666666"); ws.cell(5 + i, 3, v).font = Font(bold=True, color=NAVY)
    ws["B10"] = "Key figures"; ws["B10"].font = Font(size=13, bold=True, color=NAVY)
    for i, (lab, val, col) in enumerate(_kpis(res)):
        c = ws.cell(12, 2 + i, val if not isinstance(val, str) else val); c.font = Font(size=18, bold=True, color=col)
        c.fill = fill(GREY); c.alignment = Alignment(horizontal="center", vertical="center"); c.border = box
        l = ws.cell(13, 2 + i, lab); l.font = Font(size=9, color="555555"); l.fill = fill(GREY)
        l.alignment = Alignment(horizontal="center"); l.border = box
    ws.row_dimensions[12].height = 36
    ws.merge_cells("B15:G17"); ws["B15"] = _headline(res)
    ws["B15"].alignment = Alignment(wrap_text=True, vertical="top"); ws["B15"].font = Font(size=10.5)
    s = res["summary"]; r = 19
    ws.cell(r, 2, "Detail").font = Font(bold=True, color="FFFFFF"); ws.cell(r, 3, "Value").font = Font(bold=True, color="FFFFFF")
    for c in (2, 3): ws.cell(r, c).fill = fill(NAVY)
    for i, (k, v) in enumerate([(k, v) for k, v in s.items() if not k.startswith('Br ')], start=1):
        ws.cell(r + i, 2, k).border = box; c = ws.cell(r + i, 3, v); c.border = box
        c.number_format = "#,##0.00" if isinstance(v, float) else "#,##0"
        if i % 2 == 0:
            for cc in (ws.cell(r + i, 2), c): cc.fill = fill(GREY)
    ws.column_dimensions["B"].width = 30
    for col, w in zip("ACDEFG", [3, 18, 18, 18, 18, 20]): ws.column_dimensions[col].width = w
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    def data_sheet(name, df, tab, risk_col=False):
        w = wb.create_sheet(name); w.sheet_properties.tabColor = tab
        w.append(list(df.columns))
        for c in w[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = fill(NAVY); c.border = box
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        w.row_dimensions[1].height = 30
        for row in df.itertuples(index=False):
            w.append([v.to_pydatetime() if isinstance(v, pd.Timestamp) else (v.item() if hasattr(v, "item") else v) for v in row])
        for n, row in enumerate(w.iter_rows(min_row=2), start=1):
            for c in row:
                c.border = box
                if isinstance(c.value, (dt.datetime, dt.date)): c.number_format = "DD-MMM-YYYY"; c.alignment = Alignment(horizontal="center")
                if isinstance(c.value, (int, float)): c.number_format = "#,##0.00"; c.alignment = Alignment(horizontal="right")
                if n % 2 == 0: c.fill = fill(GREY)
                if risk_col and c.column_letter == get_column_letter(list(df.columns).index("Risk") + 1):
                    col = {"High": RED, "Medium": AMBER, "Low": GREEN}.get(c.value)
                    if col: c.font = Font(bold=True, color="FFFFFF"); c.fill = fill(col); c.alignment = Alignment(horizontal="center")
        for i, col in enumerate(df.columns, start=1):
            width = max([len(str(col))] + [len(_cell(v)) for v in df[col]]) + 4
            w.column_dimensions[get_column_letter(i)].width = min(max(width, 12), 38)
        w.freeze_panes = "A2"
        w.page_setup.orientation = "landscape"; w.page_setup.fitToWidth = 1; w.page_setup.fitToHeight = 0
        w.sheet_properties.pageSetUpPr.fitToPage = True
        if len(df): w.auto_filter.ref = w.dimensions
        if df.empty: w["A2"] = "No exceptions found."; w["A2"].font = Font(italic=True, color=GREEN)

    data_sheet("Matched", res["matched"], GREEN)
    data_sheet("Missing in 2B", res["missing_in_2b"], RED)
    data_sheet("Missing in books", res["missing_in_books"], AMBER)
    data_sheet("Mismatch", res["mismatch"], AMBER)
    data_sheet("Vendor Risk", risk, TEAL, risk_col=True)
    if issues is not None:
        data_sheet("Sanity Checks", issues, RED)
    for nm, key in (("Purchase Register", "src_books"), ("GSTR-2B", "src_2b")):
        df = _src(res, key)
        if df is not None: data_sheet(nm, df, NAVY)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


# ----------------------------------------------------------------- PDF
def pdf_report(res, risk, firm, client, period, issues=None) -> bytes:
    risk = _risk_cols(risk)
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    hx = lambda h: colors.HexColor("#" + h)
    P = lambda size, color="222222", bold=False, align=0, lead=None: ParagraphStyle(
        "s", fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size, textColor=hx(color), alignment=align, leading=lead or size * 1.3)
    buf = io.BytesIO(); W = landscape(A4)[0] - 3.2 * cm
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.4 * cm, bottomMargin=1.6 * cm)

    def footer(c, d):
        c.saveState(); c.setFont("Helvetica", 8); c.setFillColor(hx("888888"))
        c.drawCentredString(landscape(A4)[0] / 2, 0.8 * cm, f"{firm}  |  GST Reconciliation  |  Page {d.page}"); c.restoreState()

    el = []
    band = Table([[Paragraph("GST RECONCILIATION REPORT", P(20, "FFFFFF", True))],
                  [Paragraph("GSTR-2B vs Purchase Register - Input Tax Credit review", P(10.5, "DCE6F2"))]], colWidths=[W])
    band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), hx(NAVY)), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                              ("TOPPADDING", (0, 0), (-1, 0), 12), ("BOTTOMPADDING", (0, 1), (-1, 1), 12)]))
    el += [band, Spacer(1, 6)]
    info = Table([[Paragraph(f"<font size=8 color='#666666'>{k}</font><br/><b>{v}</b>", P(10.5, NAVY)) for k, v in
                   [("Client", client), ("Period", period), ("Prepared by", firm), ("Date", dt.date.today().strftime("%d %b %Y"))]]],
                 colWidths=[W / 4] * 4)
    info.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), hx(LIGHT)), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    el += [info]

    def head(t):
        return [Spacer(1, 12), Paragraph(t, P(14, NAVY, True)), Table([[""]], colWidths=[W], rowHeights=[2], style=[("LINEABOVE", (0, 0), (-1, 0), 1.2, hx(TEAL))]), Spacer(1, 4)]

    el += head("1. Summary")
    k = Table([[Paragraph(f"<font size=20 color='#{c}'><b>{v}</b></font><br/><font size=9 color='#555555'>{l}</font>", P(9, align=1, lead=24)) for l, v, c in _kpis(res)]],
              colWidths=[W / 5] * 5, rowHeights=[48])
    k.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), hx(GREY)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEAFTER", (0, 0), (-2, -1), 3, colors.white)]))
    s = res["summary"]
    el += [k, Spacer(1, 6), Paragraph(_headline(res), P(10.5)), Spacer(1, 3),
           Paragraph(f"ITC as per books: Rs {inr(s['ITC as per books'])} &nbsp;|&nbsp; ITC as per GSTR-2B: Rs {inr(s['ITC as per 2B'])} &nbsp;|&nbsp; Invalid GSTINs: {s['Invalid GSTINs']}", P(9.5, "555555"))]

    def tbl(df, risk_col=False):
        if df.empty: return [Paragraph("No exceptions found.", P(10, GREEN))]
        cw = Paragraph; rows = [[cw(f"<b>{c}</b>", P(8.5, "FFFFFF", align=1)) for c in df.columns]]
        for _, r in df.iterrows():
            row = []
            for c, v in zip(df.columns, r):
                if risk_col and c in ("Risk", "Severity"): row.append(cw(f"<b>{v}</b>", P(8.5, "FFFFFF", align=1)))
                else: row.append(cw(_cell(v), P(8.5, align=(1 if c == "Issues" else 2) if isinstance(v, (int, float)) or hasattr(v, "dtype") else 0)))
            rows.append(row)
        t = Table(rows, repeatRows=1, colWidths=[W / len(df.columns)] * len(df.columns))
        st = [("BACKGROUND", (0, 0), (-1, 0), hx(NAVY)), ("GRID", (0, 0), (-1, -1), 0.4, hx("D0D5DD")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, hx(GREY)])]
        if risk_col:
            rc = "Severity" if "Severity" in df.columns else "Risk"
            ci = list(df.columns).index(rc)
            for i, v in enumerate(df[rc], start=1):
                st.append(("BACKGROUND", (ci, i), (ci, i), hx({"High": RED, "Medium": AMBER, "Low": GREEN, "Error": RED, "Warning": AMBER, "Info": TEAL}.get(v, GREY))))
        t.setStyle(TableStyle(st)); return [t]

    for n, (title, key, note) in enumerate(SECTIONS, start=2):
        el += head(f"{n}. {title}") + [Paragraph(note, P(9, "666666")), Spacer(1, 4)] + tbl(res[key])
    el += head(f"{len(SECTIONS) + 2}. Vendor risk") + tbl(risk, True)
    if issues is not None:
        el += head(f"{len(SECTIONS) + 3}. Data sanity checks")
        el += [Paragraph(f"{int((issues['Severity']=='Error').sum())} error(s), {int((issues['Severity']=='Warning').sum())} warning(s), {int((issues['Severity']=='Info').sum())} info. Showing up to 40 rows.", P(9, "666666")), Spacer(1, 4)]
        el += tbl(issues[["Severity", "Check", "Source", "Invoice No", "Detail"]].head(40), "Severity")
    for title, key in (("Annexure A - Purchase register (as uploaded)", "src_books"), ("Annexure B - GSTR-2B (as uploaded)", "src_2b")):
        df = _src(res, key)
        if df is not None:
            el += [PageBreak()] + head(title) + [Paragraph(f"{len(df)} invoice(s) used in this reconciliation.", P(9, "666666")), Spacer(1, 4)] + tbl(df)
    el += [Spacer(1, 14), Paragraph("Prepared from dummy/sample data for demonstration. Verify against the GST portal before taking any filing or ITC decision.", P(8, "888888"))]
    doc.build(el, onFirstPage=footer, onLaterPages=footer); return buf.getvalue()
