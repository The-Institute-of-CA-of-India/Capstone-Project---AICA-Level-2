"""Renderers: Word, PDF and Excel outputs."""
import os
from decimal import Decimal
from xml.sax.saxutils import escape

import openpyxl
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, Image, KeepTogether)

from .content import build_annexure, build_mrl, build_uc, lines_of
from .schema import HEAD_ADMIN
from .util import inr, fdate, D, to_date

FONT = "Times New Roman"


def _show(x):
    return inr(x) if isinstance(x, Decimal) else ("" if x is None else str(x))


# =============================================================================
# Word
# =============================================================================
def blocks_to_docx(blocks, path, letterhead=None, footer_note=None):
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = FONT, Pt(11)
    st.paragraph_format.space_after = Pt(6)
    for s in doc.sections:
        s.left_margin = s.right_margin = Cm(2.3)
        s.top_margin = s.bottom_margin = Cm(2.0)
        if letterhead:
            hp = s.header.paragraphs[0]
            hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            logo = letterhead.get("logo")
            if logo and os.path.isfile(logo):
                try:
                    hp.add_run().add_picture(logo, height=Cm(1.6))
                    hp = s.header.add_paragraph()
                    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                except Exception:
                    pass
            r = hp.add_run(letterhead.get("name", ""))
            r.bold, r.font.size = True, Pt(14)
            addr = " | ".join(letterhead.get("addr", []))
            if addr:
                hp2 = s.header.add_paragraph(addr)
                hp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
                hp2.runs[0].font.size = Pt(9)
        if footer_note:
            fp = s.footer.paragraphs[0]
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fr = fp.add_run(footer_note)
            fr.font.size = Pt(8)
    n = sub = 0
    for kind, val in blocks:
        if kind != "sub":
            sub = 0
        if kind in ("left", "leftb"):
            para = doc.add_paragraph()
            para.paragraph_format.space_after = Pt(0)
            para.add_run(val).bold = kind == "leftb"
        elif kind == "right":
            para = doc.add_paragraph(val)
            para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        elif kind == "title":
            para = doc.add_paragraph()
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            para.paragraph_format.space_before = Pt(6)
            para.add_run(val).bold = True
        elif kind == "head":
            para = doc.add_paragraph()
            para.paragraph_format.space_before = Pt(8)
            para.paragraph_format.keep_with_next = True
            para.add_run(val).bold = True
        elif kind == "p":
            para = doc.add_paragraph(val)
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif kind in ("np", "sub"):
            if kind == "np":
                n += 1
                label, ind, hang = f"{n}.", 1.0, 1.0
            else:
                sub += 1
                label, ind, hang = f"({chr(96 + sub)})", 2.0, 1.0
            para = doc.add_paragraph()
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf = para.paragraph_format
            pf.left_indent, pf.first_line_indent = Cm(ind), Cm(-hang)
            pf.tab_stops.add_tab_stop(Cm(ind))
            para.add_run(f"{label}\t{val}")
        elif kind == "sp":
            for _ in range(int(val)):
                doc.add_paragraph().paragraph_format.space_after = Pt(0)
        elif kind == "sig":
            for ln in val:
                para = doc.add_paragraph(ln)
                para.paragraph_format.space_after = Pt(0)
                para.paragraph_format.keep_with_next = True
    doc.save(path)


# =============================================================================
# PDF
# =============================================================================
def _styles():
    base = ParagraphStyle("b", fontName="Times-Roman", fontSize=10.5, leading=14, alignment=TA_JUSTIFY, spaceAfter=6)
    return {
        "p": base,
        "left": ParagraphStyle("l", parent=base, alignment=0, spaceAfter=0),
        "leftb": ParagraphStyle("lb", parent=base, alignment=0, spaceAfter=0, fontName="Times-Bold"),
        "title": ParagraphStyle("t", parent=base, fontName="Times-Bold", spaceBefore=6),
        "head": ParagraphStyle("h", parent=base, fontName="Times-Bold", spaceBefore=8, keepWithNext=1),
        "np": ParagraphStyle("n", parent=base, leftIndent=28, bulletIndent=0),
        "sub": ParagraphStyle("s", parent=base, leftIndent=56, bulletIndent=28),
        "right": ParagraphStyle("r", parent=base, alignment=2),
    }


def blocks_to_pdf(blocks, path, letterhead=None, footer_note=None):
    S = _styles()
    story, n, sub = [], 0, 0
    if letterhead:
        logo = letterhead.get("logo")
        if logo and os.path.isfile(logo):
            try:
                story.append(Image(logo, height=1.6 * cm, width=None, kind="proportional"))
            except Exception:
                pass
        story.append(Paragraph(f"<b>{escape(letterhead.get('name', ''))}</b>",
                               ParagraphStyle("lh", fontName="Times-Bold", fontSize=14, alignment=1, spaceAfter=2)))
        if letterhead.get("addr"):
            story.append(Paragraph(escape(" | ".join(letterhead["addr"])),
                                   ParagraphStyle("lh2", fontName="Times-Roman", fontSize=8.5, alignment=1, spaceAfter=10)))
    for kind, val in blocks:
        if kind != "sub":
            sub = 0
        if kind == "sp":
            story.append(Spacer(1, 12 * int(val)))
        elif kind == "sig":
            story.append(KeepTogether([Paragraph(escape(ln) or "&nbsp;", S["left"]) for ln in val]))
        elif kind == "np":
            n += 1
            story.append(Paragraph(escape(val), S["np"], bulletText=f"{n}."))
        elif kind == "sub":
            sub += 1
            story.append(Paragraph(escape(val), S["sub"], bulletText=f"({chr(96 + sub)})"))
        else:
            story.append(Paragraph(escape(val), S[kind]))

    def foot(canvas, doc):
        canvas.saveState()
        canvas.setFont("Times-Roman", 8)
        canvas.drawCentredString(A4[0] / 2, 1.0 * cm, (footer_note + "   |   " if footer_note else "") + f"Page {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(path, pagesize=A4, leftMargin=2.3 * cm, rightMargin=2.3 * cm,
                      topMargin=2 * cm, bottomMargin=2 * cm).build(story, onFirstPage=foot, onLaterPages=foot)


def annexure_pdf(p, r, path):
    X = build_annexure(p, r)
    sty = ParagraphStyle("c", fontName="Times-Roman", fontSize=9, leading=11)
    sty_b = ParagraphStyle("cb", parent=sty, fontName="Times-Bold")
    hd = ParagraphStyle("hd", fontName="Times-Bold", fontSize=11, spaceBefore=8, spaceAfter=6)
    story = [Paragraph("Annexure A", ParagraphStyle("t", fontName="Times-Bold", fontSize=13, alignment=1, spaceAfter=8)),
             Paragraph("Statement A : Project Summary", hd)]
    sty_r = ParagraphStyle("cr", parent=sty, alignment=2)
    ta = [[Paragraph(a, sty), Paragraph(escape(b), sty),
           Paragraph(escape(_show(c)), sty_r if isinstance(c, Decimal) else sty)] for a, b, c in X["A"]]
    t = Table(ta, colWidths=[1.2 * cm, 9.3 * cm, 5.7 * cm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("ALIGN", (2, 0), (2, -1), "RIGHT")]))
    story.append(t)
    story.append(Paragraph(escape(X["title_b"]), hd))
    rows = [[Paragraph("<b>S.No.</b>", sty), Paragraph("<b>Particulars</b>", sty),
             Paragraph("<b>Amount INR</b>", sty), Paragraph("<b>Amount INR</b>", sty), Paragraph("<b>Amount INR</b>", sty)]]
    bold_rows = []
    for i, (sno, lab, e_, f_, g_, bold) in enumerate(X["B"], 1):
        stx = sty_b if bold else sty
        rows.append([Paragraph(escape(sno), stx), Paragraph(escape(lab), stx), _show(e_), _show(f_), _show(g_)])
    tb = Table(rows, colWidths=[1.2 * cm, 8.0 * cm, 2.3 * cm, 2.3 * cm, 2.4 * cm], repeatRows=1)
    tb.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("ALIGN", (2, 0), (-1, -1), "RIGHT"), ("FONTNAME", (2, 0), (-1, -1), "Times-Roman"),
                            ("FONTSIZE", (2, 0), (-1, -1), 9)]))
    story.append(tb)
    story.append(Paragraph(escape(X["title_c"]), hd))
    rc = [[Paragraph("<b>S.No.</b>", sty), Paragraph("<b>Particulars</b>", sty), Paragraph("<b>Date of Receipt in Bank</b>", sty),
           Paragraph("<b>Amount of Receipt</b>", sty)]]
    for sno, lab, dte, amt in X["C"]:
        rc.append([sno, Paragraph(escape(lab), sty), dte, _show(amt)])
    rc.append(["", Paragraph("<b>Total</b>", sty), "", _show(X["C_total"])])
    tc = Table(rc, colWidths=[1.2 * cm, 8.0 * cm, 3.6 * cm, 3.4 * cm])
    tc.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("ALIGN", (3, 0), (3, -1), "RIGHT"),
                            ("FONTNAME", (0, 0), (-1, -1), "Times-Roman"), ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    story.append(tc)
    story.append(Spacer(1, 18))
    story.append(KeepTogether([Paragraph(escape(ln) or "&nbsp;", sty_b if i == 0 else sty)
                               for i, ln in enumerate(X["sig"])]))

    def foot(canvas, doc):
        canvas.saveState()
        canvas.setFont("Times-Roman", 8)
        canvas.drawString(2 * cm, 1.0 * cm, "Initialled for identification purposes only: ________")
        canvas.drawRightString(A4[0] - 2 * cm, 1.0 * cm, f"Page {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(path, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                      bottomMargin=1.8 * cm).build(story, onFirstPage=foot, onLaterPages=foot)


# =============================================================================
# Excel: Annexure A + workings
# =============================================================================
NUM = '#,##0;(#,##0);"-"'
NUM2 = '#,##0.00;(#,##0.00);"-"'
BOLD = Font(name="Arial", bold=True)
THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HFILL = PatternFill("solid", fgColor="DDE6F0")
STATUS_FILL = {"PASS": "D9EAD3", "FAIL": "F4CCCC", "WARN": "FFF2CC", "INFO": "EEEEEE"}


def _put(ws, row, col, val, fmt=None, bold=False, wrap=False, box=True, fill=None, align=None):
    if isinstance(val, Decimal):
        val = float(val)
    c = ws.cell(row=row, column=col, value=val)
    c.font = Font(name="Arial", size=10, bold=bold)
    if fmt and isinstance(val, (int, float)):
        c.number_format = fmt
    c.alignment = Alignment(wrap_text=wrap, vertical="top", horizontal=align)
    if box:
        c.border = BOX
    if fill:
        c.fill = PatternFill("solid", fgColor=fill)
    return c


def annexure_xlsx(p, r, path):
    X = build_annexure(p, r)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Annexure A"
    for col, w in zip("ABCDEF", (7, 62, 16, 16, 18, 4)):
        ws.column_dimensions[col].width = w
    row = 1
    _put(ws, row, 1, "Annexure A", bold=True, box=False)
    ws.cell(row=row, column=1).font = Font(name="Arial", bold=True, size=13)
    row += 2
    _put(ws, row, 1, "Statement A : Project Summary", bold=True, box=False)
    row += 1
    for no, lab, val in X["A"]:
        _put(ws, row, 1, no)
        _put(ws, row, 2, lab, wrap=True)
        ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=5)
        c = _put(ws, row, 3, val, NUM, align="right")
        for cc in (4, 5):
            ws.cell(row=row, column=cc).border = BOX
        row += 1
    row += 1
    _put(ws, row, 1, X["title_b"], bold=True, box=False)
    row += 1
    for i, h in enumerate(["S.No.", "Particulars", "Amount INR", "Amount INR", "Amount INR"], 1):
        _put(ws, row, i, h, bold=True, fill="DDE6F0", align="center")
    row += 1
    for sno, lab, e_, f_, g_, bold in X["B"]:
        _put(ws, row, 1, sno, bold=bold)
        _put(ws, row, 2, lab, bold=bold, wrap=True)
        for col, val in ((3, e_), (4, f_), (5, g_)):
            _put(ws, row, col, val, NUM, bold=bold, align="right")
        row += 1
    row += 1
    _put(ws, row, 1, X["title_c"], bold=True, box=False)
    row += 1
    for i, h in enumerate(["S.No.", "Particulars", "Date of Receipt in Bank", "Amount of Receipt"], 1):
        _put(ws, row, i, h, bold=True, fill="DDE6F0", wrap=True)
    row += 1
    first = row
    for sno, lab, dte, amt in X["C"]:
        _put(ws, row, 1, sno)
        _put(ws, row, 2, lab, wrap=True)
        _put(ws, row, 3, dte)
        _put(ws, row, 4, amt, NUM, align="right")
        row += 1
    _put(ws, row, 1, "")
    _put(ws, row, 2, "Total", bold=True)
    _put(ws, row, 3, "")
    _put(ws, row, 4, f"=SUM(D{first}:D{row - 1})" if row > first else 0, NUM, bold=True)
    row += 3
    for ln in X["sig"]:
        _put(ws, row, 2, ln, box=False, bold=(ln.startswith("For ")))
        row += 1
    row += 1
    _put(ws, row, 2, "Initialled for identification purposes only: ________", box=False)
    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToHeight = 0

    _workings(wb, p, r)
    wb.save(path)


def _hdr(ws, row, labels, widths=None):
    for i, h in enumerate(labels, 1):
        _put(ws, row, i, h, bold=True, fill="DDE6F0", wrap=True, align="center")
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w


def _workings(wb, p, r):
    name = p["entity"].get("name") or ""
    # Summary
    ws = wb.create_sheet("Summary")
    _put(ws, 1, 1, name, bold=True, box=False)
    _put(ws, 2, 1, f"Donor: {p['donor'].get('foundation_name') or p['donor'].get('company_name') or ''}", box=False)
    _put(ws, 3, 1, f"Expenses vouching for the period {fdate(p['project'].get('period_start'))} to "
                   f"{fdate(p['project'].get('period_end'))}", box=False)
    _hdr(ws, 5, ["Code", "Particulars", "Total as per invoices (A)", "Total as per Annex 2 (B)", "Paid (C)",
                 "Pending (B-C)", "Difference (A-B)", "Remarks", "Reply"], [8, 26, 18, 18, 14, 14, 16, 30, 30])
    row = 6
    for s in r["summary"]:
        for i, val in enumerate([s["code"], s["name"], s["invoices"], s["annex2"], s["paid"], s["pending"], s["diff"],
                                 s["remark"], s["reply"]], 1):
            _put(ws, row, i, val, NUM2, wrap=i > 7)
        row += 1
    _put(ws, row, 2, "Total", bold=True)
    for col, k in ((3, "tot_invoices"), (4, "tot_annex2"), (5, "tot_paid")):
        _put(ws, row, col, r[k], NUM2, bold=True)
    _put(ws, row, 6, sum((s["pending"] for s in r["summary"]), Decimal(0)), NUM2, bold=True)
    _put(ws, row, 7, sum((s["diff"] for s in r["summary"]), Decimal(0)), NUM2, bold=True)
    # Vouching
    wv = wb.create_sheet("Vouching & Payments")
    cols = [("Sr", 5), ("Code", 7), ("Party name", 28), ("Invoice date", 12), ("Invoice no.", 14), ("Taxable", 12),
            ("CGST", 9), ("SGST", 9), ("IGST", 9), ("Total", 12), ("Nature", 22), ("Description", 30),
            ("Document type", 16), ("Paid", 12), ("Paid date", 12), ("Pending", 12), ("Alloc %", 8),
            ("Excluded", 9), ("Remarks", 22)]
    _hdr(wv, 1, [c for c, _ in cols], [w for _, w in cols])
    for x in r["lines"]:
        s = x["src"]
        vals = [x["n"], s.get("code"), s.get("party"), fdate(s.get("date"), ""), s.get("inv_no"), D(s.get("taxable")),
                D(s.get("cgst")), D(s.get("sgst")), D(s.get("igst")), x["total"], s.get("nature"), s.get("desc"),
                s.get("doctype"), x["paid"], fdate(s.get("paid_date"), ""), x["pending"], s.get("alloc_pct") or "",
                "Yes" if x["excluded"] else "", s.get("remarks")]
        # plain append keeps a 10,000-line sheet fast (per-cell styling is what makes openpyxl slow)
        wv.append([float(v) if isinstance(v, Decimal) else v for v in vals])
    for rowc in wv.iter_rows(min_row=2, min_col=6, max_col=16):
        for c in rowc:
            if isinstance(c.value, float):
                c.number_format = NUM2
    wv.freeze_panes = "A2"
    wv.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(2, len(r['lines']) + 1)}"
    # Budget vs Actual
    wa = wb.create_sheet("Budget vs Actual")
    _hdr(wa, 1, ["Code", "Category", "Budget item", "Total budget", "Q1", "Q2", "Q3", "Q4", "Total actual",
                 "Statement B head"], [7, 18, 26, 14, 12, 12, 12, 12, 14, 30])
    for ri, b in enumerate(p["budget"], 2):
        q = [D(b.get(k)) for k in ("q1", "q2", "q3", "q4")]
        for i, val in enumerate([b.get("code"), b.get("category"), b.get("name"), D(b.get("budget")), *q, sum(q),
                                 b.get("head")], 1):
            _put(wa, ri, i, val, NUM2)
    # Admin reco
    wr = wb.create_sheet("Admin Cost Reco")
    a = r["admin"]
    wr.column_dimensions["A"].width, wr.column_dimensions["B"].width = 56, 18
    for i, (lab, val) in enumerate([("Total office administration as per Annexure 3", a["total"]),
                                    (f"Proportionate charges for {a['months']:g} months", a["proportionate"]),
                                    ("As per Annexure 2", a["annex2"]), ("Difference", a["diff"])], 1):
        _put(wr, i, 1, lab)
        _put(wr, i, 2, val, NUM2)
    _put(wr, 6, 1, "Explanation: " + str(p["funds"].get("admin_reco_note", "")), box=False)
    # Checks
    wc = wb.create_sheet("Checks")
    _hdr(wc, 1, ["Status", "Check", "Detail"], [9, 60, 100])
    for i, c in enumerate(r["checks"], 2):
        _put(wc, i, 1, c["status"], fill=STATUS_FILL[c["status"]], bold=True)
        _put(wc, i, 2, c["title"], wrap=True)
        _put(wc, i, 3, c["detail"], wrap=True)


# =============================================================================
# Orchestration
# =============================================================================
def letterhead_of(p):
    en = p["engagement"]
    return {"name": en.get("firm_name", ""), "addr": lines_of(en.get("firm_addr")), "logo": en.get("firm_logo")}


def _safe(s):
    return "".join(ch if ch.isalnum() or ch in " -_" else "" for ch in s).strip().replace(" ", "_") or "Entity"


def generate(p, r, outdir, which=("annexure", "mrl", "uc"), tag="DRAFT"):
    os.makedirs(outdir, exist_ok=True)
    stem = _safe(p["entity"].get("name", ""))
    note = tag if tag else None
    made = []
    if "annexure" in which:
        for ext, fn in (("xlsx", annexure_xlsx), ("pdf", annexure_pdf)):
            f = os.path.join(outdir, f"{stem}_AnnexureA_{tag}.{ext}")
            fn(p, r, f)
            made.append(f)
    if "mrl" in which:
        blocks = build_mrl(p, r)
        for ext, fn in (("docx", blocks_to_docx), ("pdf", blocks_to_pdf)):
            f = os.path.join(outdir, f"{stem}_MRL_{tag}.{ext}")
            fn(blocks, f, None, note)
            made.append(f)
    if "uc" in which:
        blocks = build_uc(p, r)
        for ext, fn in (("docx", blocks_to_docx), ("pdf", blocks_to_pdf)):
            f = os.path.join(outdir, f"{stem}_UC_Report_{tag}.{ext}")
            fn(blocks, f, letterhead_of(p), note)
            made.append(f)
    return made
