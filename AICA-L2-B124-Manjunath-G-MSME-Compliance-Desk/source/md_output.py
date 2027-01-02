"""MSME Compliance Desk - writes the reports as Excel, PDF, Word, CSV and zip.

You do not need to open this file. Run app.py.
"""
import csv
import hashlib
import json
import re
import tempfile
import warnings
import zipfile
from copy import deepcopy
from pathlib import Path
from xml.sax.saxutils import escape

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import md_reports as rep
from md_checks import RUPEES
from md_db import data_dir, APP_VERSION, DeskError, fy_end, fy_label, now, rupees, show_date
from md_reports import M

warnings.filterwarnings("ignore", message="Data Validation extension")     # only read, never saved back
TEMPLATES = Path(__file__).resolve().parent / "templates"
MCA_FILE, FIRST_ROW, LAST_ROW = "MSME_Excel-sheet.xlsx", 5, 1003
KINDS = {"xlsx": "Excel", "pdf": "PDF", "docx": "Word", "mca": "MCA file", "csv": "CSV files"}
OWN = {"mrl": "Management_representation.docx", "confirm": "Vendor_confirmation.docx"}     # the firm's own letters, if kept in templates


def template(name):
    """A file kept in MSMEDesk_Data/templates is used first, so a new version of the app never removes it."""
    own = data_dir() / "templates" / name
    own.parent.mkdir(exist_ok=True)
    return own if own.exists() else TEMPLATES / name
PDF_ROWS = 1500


def header(p):
    """Client, year, data date, preparer and reviewer. Printed on every report."""
    y = p.year
    state = f"Year locked by {y['locked_by']} on {show_date(y['locked_at'][:10])}" if y["locked"] else "Draft, year not locked"
    return [f"{p.profile['name']}  |  PAN {p.profile['pan']}", f"{fy_label(p.fy)}  |  Tally data up to {show_date(p.book.upto)}  |  {state}",
            f"Prepared by: {y['preparer'] or p.user}  |  Reviewed by: {y['reviewer'] or 'not yet reviewed'}", f"Printed {show_date(now()[:10])} {now()[11:16]} by {p.user}, MSME Compliance Desk {APP_VERSION}"]


def file_name(p, key, kind):
    short = re.sub(r"[^A-Za-z0-9 ]+", "", rep.REPORTS[key][0])
    who = re.sub(r"[^A-Za-z0-9 ]+", "", p.profile["name"])[:30].strip()
    end = {"mca": "xlsx", "csv": "zip"}.get(kind, kind)
    return f"{who} {p.fy} {short}{' (MCA format)' if kind == 'mca' else ' working' if key.startswith('msme1') else ''}.{end}"


# ------------------------------------------------------------------ Excel
def to_excel(p, r, path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for s in r.sections:
        ws = wb.create_sheet(re.sub(r"[\[\]:*?/\\]", "", s.name)[:31])
        for i, t in enumerate([p.profile["name"], r.title] + header(p)[1:] + ["", s.name] + s.text):
            ws.append([t])
            c = ws.cell(ws.max_row, 1)
            c.data_type = "s"
            c.font = Font(bold=i in (0, 1, 6), size=14 if i == 0 else 12 if i in (1, 6) else 10, color="8A5A00" if i > 6 else "000000")
        ws.append([])
        if s.head:
            ws.append(s.head)
            hr = ws.max_row
            for c in ws[hr]:
                c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
                c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="right" if any(isinstance(x[c.column - 1], M) for x in s.rows[:20]) else "left")
            for x in s.rows:
                ws.append([v / 100 if isinstance(v, M) else v for v in x])
                last = x[0] in ("Total", "Net") or x[0] in ("Trade payables with unbilled dues", "Carried forward")
                for c, v in zip(ws[ws.max_row], x):
                    if isinstance(v, M):
                        c.number_format = RUPEES
                    elif isinstance(v, str):
                        c.data_type = "s"           # text from Tally is never run as a formula
                    c.alignment = Alignment(wrap_text=isinstance(v, str), vertical="top", horizontal="left" if isinstance(v, str) else None, indent=1 if isinstance(v, str) and c.column > 1 else 0)
                    if last:
                        c.font = Font(bold=True)
            ws.freeze_panes = ws.cell(hr + 1, 1)
            if len(s.rows) > 15:
                ws.auto_filter.ref = f"A{hr}:{get_column_letter(len(s.head))}{ws.max_row - (s.rows[-1][0] == 'Total')}"
            ws.print_title_rows = f"{hr}:{hr}"
        for i, w in enumerate(s.widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = max(w, 9)
        ws.page_setup.orientation, ws.page_setup.paperSize, ws.page_setup.fitToHeight = "landscape", 9, 0
        ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
        ws.oddFooter.center.text = "Page &P of &N"
    wb.save(path)


# ------------------------------------------------------------------ PDF
def _style(size=8, bold=False, colour="#000000", align=0, lead=None, after=0):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle
    return ParagraphStyle(f"s{size}{bold}{colour}{align}", fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size, leading=lead or size * 1.25, textColor=HexColor(colour), alignment=align, spaceAfter=after, splitLongWords=1)


def _pdf(path, story, wide, top=()):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate

    def frame(c, d):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        if top:
            c.drawString(12 * mm, d.pagesize[1] - 9 * mm, top[0][:170])
            c.setLineWidth(.4)
            c.line(12 * mm, d.pagesize[1] - 11 * mm, d.pagesize[0] - 12 * mm, d.pagesize[1] - 11 * mm)
            c.drawString(12 * mm, 7 * mm, top[1][:150])
        c.drawRightString(d.pagesize[0] - 12 * mm, 7 * mm, f"Page {d.page}")
        c.restoreState()
    side = 12 * mm if wide else 22 * mm
    SimpleDocTemplate(str(path), pagesize=landscape(A4) if wide else A4, leftMargin=side, rightMargin=side, topMargin=15 * mm if wide else 20 * mm, bottomMargin=13 * mm,
                      title=top[0] if top else "Letter", author="MSME Compliance Desk").build(story, onFirstPage=frame, onLaterPages=frame)


def _pdf_table(s, width):
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import LongTable, Paragraph, TableStyle
    size = 8.5 if len(s.head) <= 7 else 7.3 if len(s.head) <= 10 else 6.3
    plain, right = _style(size), _style(size, align=2)
    bold, bright = _style(size, True), _style(size, True, align=2)
    white, wright = _style(size, True, "#FFFFFF"), _style(size, True, "#FFFFFF", 2)
    rows = s.rows[:PDF_ROWS]
    money = [any(isinstance(r[i], (int, float)) for r in rows) for i in range(len(s.head))]
    total = sum(s.widths)
    w = [x * width / total for x in s.widths]

    def cell(v, i, strong):
        if isinstance(v, M):
            v, style = rupees(v), bright if strong else right
        elif isinstance(v, (int, float)):
            v, style = str(v), bright if strong else right
        else:
            v, style = "" if v is None else str(v), bold if strong else plain
            if len(v) < w[i] / size * 1.35 and not strong and v.isascii() and "  " not in v:
                return v                    # short text needs no wrapping, which keeps long lists quick
        return Paragraph(escape(v).replace("  ", "&nbsp;&nbsp;"), style)
    head = [Paragraph(escape(h.strip()), wright if m else white) for h, m in zip(s.head, money)]
    look = [("BACKGROUND", (0, 0), (-1, 0), HexColor("#1F4E78")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 1), (-1, -1), size), ("LEADING", (0, 1), (-1, -1), size * 1.25),
            ("LINEBELOW", (0, 0), (-1, -1), .25, HexColor("#C5CED8")), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    out = []
    for a in range(0, max(len(rows), 1), 300):
        body = [[cell(v, i, r[0] in ("Total", "Net", "Trade payables with unbilled dues")) for i, v in enumerate(r)] for r in rows[a:a + 300]]
        out.append(LongTable([head] + body, colWidths=w, repeatRows=1, style=TableStyle(look)))
    if len(s.rows) > PDF_ROWS:
        out.append(Paragraph(f"The first {PDF_ROWS:,} of {len(s.rows):,} rows are shown. The Excel file has them all.", _style(8, colour="#8A5A00")))
    return out


def to_pdf(p, r, path):
    from reportlab.platypus import Paragraph, Spacer
    h = header(p)
    wide, width = True, 773
    story = [Paragraph(escape(p.profile["name"]), _style(15, True, "#1F4E78", after=2)), Paragraph(escape(r.title), _style(12, True, after=4))]
    story += [Paragraph(escape(x), _style(8.5, colour="#444444")) for x in [f"PAN {p.profile['pan']}  |  {h[1]}"] + h[2:]]
    for s in r.sections:
        first = Paragraph(escape(s.name), _style(11, True, "#1F4E78", after=3))
        first.keepWithNext = 1
        story += [Spacer(1, 10), first]
        for t in s.text:
            x = Paragraph(escape(t), _style(8.5, colour="#8A5A00" if t.startswith(("PROVISIONAL", "NOT", "Rs.")) else "#333333", after=3))
            x.keepWithNext = 1 if s.head else 0
            story.append(x)
        if s.head:
            story += _pdf_table(s, width) if s.rows else [Paragraph("Nothing to show.", _style(8.5))]
    _pdf(path, story, wide, (f"{p.profile['name']}  |  {r.title}  |  {fy_label(p.fy)}", f"{h[2]}  |  {h[3]}"))


# ------------------------------------------------------------------ Word
def _doc(wide=False):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Cm, Pt
    d = Document()
    s = d.sections[0]
    s.page_width, s.page_height = (Cm(29.7), Cm(21)) if wide else (Cm(21), Cm(29.7))
    s.orientation = WD_ORIENT.LANDSCAPE if wide else WD_ORIENT.PORTRAIT
    s.left_margin = s.right_margin = Cm(2.2)
    s.top_margin = s.bottom_margin = Cm(2)
    d.styles["Normal"].font.name, d.styles["Normal"].font.size = "Calibri", Pt(11)
    return d


def _word_table(d, head, rows, widths, total_width):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt
    t = d.add_table(rows=1, cols=len(head))
    t.style, t.autofit = "Table Grid", False
    w = [Cm(x * total_width / sum(widths)) for x in widths]

    def put(cell, v, strong=False):
        q = cell.paragraphs[0]
        q.paragraph_format.space_after = Pt(0)
        run = q.add_run(rupees(v) if isinstance(v, M) else "" if v is None else str(v))
        run.bold, run.font.size = strong, Pt(9.5)
        if isinstance(v, M):
            q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for c, h in zip(t.rows[0].cells, head):
        put(c, h, True)
    again = OxmlElement("w:tblHeader")
    again.set(qn("w:val"), "true")
    t.rows[0]._tr.get_or_add_trPr().append(again)
    for r in rows:
        for c, v in zip(t.add_row().cells, r):
            put(c, v, r[0] == "Total")
    for c, x in zip(t.columns, w):
        c.width = x
    for row in t.rows:
        for c, x in zip(row.cells, w):
            c.width = x


def to_word(p, r, path):
    from docx.shared import Pt
    d = _doc()
    d.add_heading(r.title, 1)
    for x in header(p):
        q = d.add_paragraph(x)
        q.paragraph_format.space_after = Pt(0)
        q.runs[0].font.size = Pt(9)
    for s in r.sections:
        d.add_heading(s.name, 2)
        for t in s.text:
            d.add_paragraph(t)
        if s.head:
            _word_table(d, s.head, s.rows, s.widths, 16.6)
    d.save(path)


# ------------------------------------------------------------------ letters: (heading, [paragraphs or tables])
BLANK = "____________________"


def letter_mrl(p):
    t, end = p.total, show_date(p.end)
    s = rep._s22(p)
    law = f"section {p.section} of the Income-tax Act, {'2025' if p.new_act else '1961'}"
    points = [
        "We have identified our micro, small and medium enterprise suppliers on the basis of Udyam certificates and written declarations received from them, and have given you all such records that we hold.",
        "The dates of acceptance of goods and services, written objections and their removal, and the dates and modes of payment given to you are correct and complete.",
        "Where we have told you that a written agreement on credit period exists with a supplier, the agreement is in force and will be produced when asked for.",
        "Cheques are entered on the date on which they were handed over to the supplier, or the date of the cheque if later, and were honoured on presentation.",
        f"On this basis, Rs. {rupees(t['added'])} is not allowable for {fy_label(p.fy)} under {law}, and Rs. {rupees(t['allowed'])} disallowed in earlier years became allowable on payment.",
        f"The principal amount unpaid to micro and small enterprises on {end} was Rs. {rupees(s['principal'])}. Interest under section 16 of the MSMED Act, 2006 for the year works out to Rs. {rupees(t['interest'])}.",
        "There are no disputes with micro or small suppliers, references to the Facilitation Council or claims for interest, other than those told to you in writing."]
    return ["Draft for the client's letterhead. Please read, change and sign only if correct.", "Date: " + BLANK, "To\n[Name of the auditor]\nChartered Accountants\n[Place]",
            f"Subject: Written representation on dues to micro, small and medium enterprises for {fy_label(p.fy)}, {p.profile['name']} (PAN {p.profile['pan']})", "Dear Sir or Madam,",
            f"In connection with your audit for the year ended {end}, we state to the best of our knowledge and belief that:", points, "We understand that you will rely on this letter.", f"Yours faithfully,\nFor {p.profile['name']}\n\n\n{BLANK}\nName and designation:\nDate:\nPlace:"]


def vendor_balances(p):
    """Vendors to write to: every vendor with unpaid bills at the year end, or with the MSME status pending."""
    out = {}
    for r in p.rows:
        b, v = r["b"], p.book.vendors.get(r["b"]["vid"])
        x = rep.unpaid_at(r, p.asof, "booked")
        if v and (x or v["status"] == "Pending"):
            g = out.setdefault(b["vid"], dict(v=v, bills=[], total=0))
            if x:
                g["bills"].append([b["bill_no"], show_date(b["bill_date"]), M(b["gross"]), M(x)])
                g["total"] += x
    return sorted(out.values(), key=lambda g: g["v"]["name"].lower())


def letter_vendor(p, g):
    v = g["v"]
    held = f"Our records show Udyam number {v['udyam']}, registered on {show_date(v['udyam_date'])}." if v["udyam"] else "We do not have your Udyam details."
    return ["Draft for the client's letterhead.", "Date: " + BLANK, f"To\n{v['name']}" + (f"\nPAN {v['pan']}" if v["pan"] else ""), "Subject: Confirmation of balance and MSME status", "Dear Sir or Madam,",
            f"1. As per our books, Rs. {rupees(g['total'])} is payable to you on {show_date(p.asof)}" + (", as listed below. Please confirm, or send us your statement of account." if g["bills"] else ". Please confirm, or send us your statement of account."),
            *([(["Bill no.", "Bill date", "Bill amount (Rs.)", "Unpaid (Rs.)"], g["bills"] + [["Total", "", "", M(g["total"])]], [30, 22, 28, 28])] if g["bills"] else []),
            f"2. {held} Please tick what applies and attach your latest Udyam certificate:",
            "[   ] Micro     [   ] Small     [   ] Medium     [   ] Not registered under the MSMED Act, 2006\n[   ] Manufacturer     [   ] Service provider     [   ] Trader\nUdyam number: " + BLANK + "     Registered on: " + BLANK,
            f"Yours faithfully,\nFor {p.profile['name']}\n\n\n{BLANK}", "Confirmed by the supplier (name, signature, seal and date):\n\n\n" + BLANK]


def _letters_word(letters, path):
    from docx.shared import Pt
    d = _doc()
    for n, parts in enumerate(letters):
        if n:
            d.add_page_break()
        for i, x in enumerate(parts):
            if isinstance(x, list):
                for k, y in enumerate(x, 1):
                    q = d.add_paragraph(f"{k}.  {y}")
                    q.paragraph_format.left_indent, q.paragraph_format.first_line_indent = Pt(20), Pt(-20)
            elif isinstance(x, tuple):
                _word_table(d, *x, 14)
                d.add_paragraph()
            else:
                q = d.add_paragraph(x)
                q.runs[0].italic, q.runs[0].bold = i == 0, x.startswith("Subject")
    d.save(path)


def _letters_pdf(letters, path):
    from reportlab.platypus import PageBreak, Paragraph, Spacer
    story, body = [], _style(10, lead=14, after=8)
    for n, parts in enumerate(letters):
        if n:
            story.append(PageBreak())
        for i, x in enumerate(parts):
            if isinstance(x, list):
                story += [Paragraph(f"{k}. {escape(y)}", body) for k, y in enumerate(x, 1)]
            elif isinstance(x, tuple):
                story += _pdf_table(rep.Section("", *x), 440) + [Spacer(1, 10)]
            else:
                text = escape(x).replace("     ", "&nbsp;" * 5).replace("[   ]", "[&nbsp;&nbsp;&nbsp;]").replace("\n", "<br/>")
                story.append(Paragraph(text, _style(10, x.startswith("Subject"), "#777777" if i == 0 else "#000000", lead=14, after=8)))
    _pdf(path, story, False)


def _fill(element, words):
    """Puts the figures in place of words like {{CLIENT}} in the firm's own Word letter."""
    from docx.oxml.ns import qn
    for q in element.iter(qn("w:p")):
        texts = list(q.iter(qn("w:t")))
        whole = "".join(t.text or "" for t in texts)
        if "{{" not in whole:
            continue
        for k, v in words.items():
            whole = whole.replace("{{" + k + "}}", v)
        for t in texts:
            t.text = ""
        texts[0].text = whole
        texts[0].set(qn("xml:space"), "preserve")


def _words(p, g=None):
    s = rep._s22(p)
    w = dict(CLIENT=p.profile["name"], PAN=p.profile["pan"], YEAR=fy_label(p.fy), YEAR_END=show_date(p.end), DISALLOWED=rupees(p.total["added"]), ALLOWED=rupees(p.total["allowed"]),
             INTEREST=rupees(p.total["interest"]), UNPAID=rupees(s["principal"]), SECTION=p.section, TODAY=show_date(now()[:10]))
    if g:
        w.update(VENDOR=g["v"]["name"], VENDOR_PAN=g["v"]["pan"] or "", BALANCE=rupees(g["total"]), UDYAM=g["v"]["udyam"] or "not on record", STATUS=g["v"]["status"])
    return w


def _own_letter(p, key, path):
    from docx import Document
    from docx.oxml.ns import qn
    file = template(OWN[key])
    everyone = vendor_balances(p) if key == "confirm" else [None]
    d = Document(file)
    body, end = d.element.body, d.element.body.find(qn("w:sectPr"))
    page = [x for x in body if x is not end]
    fresh = [deepcopy(x) for x in page]
    for n, g in enumerate(everyone):
        now_ = page if n == 0 else [deepcopy(x) for x in fresh]
        if n:
            d.add_page_break()
            for x in now_:
                end.addprevious(x) if end is not None else body.append(x)
        for x in now_:
            _fill(x, _words(p, g))
    d.save(path)


def letters(p, key, kind, path):
    if key == "confirm" and not vendor_balances(p):
        raise DeskError("No vendor has an unpaid bill or a pending status, so there is no letter to write.")
    if template(OWN[key]).exists():
        if kind == "pdf":
            raise DeskError("Your firm's own letter is used, so please save it as Word. Word can then save it as PDF.")
        return _own_letter(p, key, path)
    made = [letter_mrl(p)] if key == "mrl" else [letter_vendor(p, g) for g in vendor_balances(p)]
    (_letters_word if kind == "docx" else _letters_pdf)(made, path)


# ------------------------------------------------------------------ official layouts
def mca_rows(p, n):
    """Suppliers that go into MCA's file, or a message saying why there is none."""
    rep.need_company(p)
    h = p.half(n)
    file = template(MCA_FILE)
    if not file.exists():
        raise DeskError(f"MCA's template is missing. Please put '{MCA_FILE}' in the folder:\n{data_dir() / 'templates'}")
    if not h["ready"]:
        raise DeskError(f"The half-year ends on {show_date(h['last'])}, but Tally data is up to {show_date(p.book.upto)}. The form can be made after that. The working is available now.")
    rows = [g for g in h["rows"] if g["pan"]]
    if not rows:
        raise DeskError("No supplier was paid after 45 days or is unpaid beyond 45 days in this half-year, so there is nothing to report." if not h["no_pan"]
                        else "The suppliers to report have no valid PAN. Enter the PAN on the Vendors page first.")
    if len(rows) > LAST_ROW - FIRST_ROW + 1:
        raise DeskError(f"There are {len(rows)} suppliers, but MCA's file has room for {LAST_ROW - FIRST_ROW + 1}.")
    return rows


def mca_file(p, n, path):
    """Fills MCA's own Excel file. Only the white cells are typed into. Nothing else is changed."""
    rows, file = mca_rows(p, n), template(MCA_FILE)
    wb = openpyxl.load_workbook(file)
    ws = wb["MSME"] if "MSME" in wb.sheetnames else None
    if ws is None or not str(ws["C1"].value or "").startswith("(c)") or not str(ws["N1"].value or "").strip().startswith("(h)") or ws.cell(LAST_ROW + 1, 1).value != "Total":
        raise DeskError("The file in the templates folder is not the MCA layout this app knows. Please send it to me, so that the app can be matched to it.")
    wb.close()
    lines = [[i, g["name"][:160], g["pan"], *(v for k in range(5) for v in (g["n"][k], g["a"][k] / 100)), g["reason"]] for i, g in enumerate(rows, 1)]
    _type_into(file, lines, path)


def _type_into(file, lines, path):
    """Types into the cells of MCA's file and leaves every other part of it exactly as MCA made it."""
    with zipfile.ZipFile(file) as z:
        parts = [(x, z.read(x.filename)) for x in z.infolist()]
    sheet = next(d for x, d in parts if x.filename == "xl/worksheets/sheet1.xml").decode("utf-8")
    words = next(d for x, d in parts if x.filename == "xl/sharedStrings.xml").decode("utf-8")
    count = len(re.findall(r"<si>", words))
    clean = lambda t: escape(re.sub(r"[^\t\n\x20-\ud7ff\ue000-\ufffd]", "", t))
    new, cells = [], {}
    for n, line in enumerate(lines, FIRST_ROW):
        for letter, v in zip("ABCDEFGHIJKLMN", line):
            if isinstance(v, str):
                if v:
                    new.append(f'<si><t xml:space="preserve">{clean(v)}</t></si>')
                    cells[f"{letter}{n}"] = (' t="s"', count + len(new) - 1)
            else:
                cells[f"{letter}{n}"] = ("", f"{v:.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else v)
    todo = set(cells)

    def put(m):
        ref = m.group(1)
        if ref not in cells:
            return m.group(0)
        todo.discard(ref)
        kind, v = cells[ref]
        return f'<c r="{ref}"{m.group(2)}{kind}><v>{v}</v></c>'
    sheet = re.sub(r'<c r="([A-N]\d+)"( s="\d+")(?:/>|><v>[^<]*</v></c>)', put, sheet)
    for i, letter in enumerate("DEFGHIJKLM", 3):        # the totals, so that they show even before Excel works them out
        total = f"{sum(x[i] for x in lines):.2f}".rstrip("0").rstrip(".")
        sheet, n = re.subn(rf'(<c r="{letter}{LAST_ROW + 1}"[^>]*>(?:<f[^>]*/>|<f[^>]*>[^<]*</f>))<v>[^<]*</v>', rf"\g<1><v>{total}</v>", sheet)
        todo |= set() if n == 1 else {letter}
    if todo:
        raise DeskError("The file in the templates folder is not the MCA layout this app knows. Please send it to me, so that the app can be matched to it.")
    words = re.sub(r' (count|uniqueCount)="\d+"', "", words, count=2).replace("</sst>", "".join(new) + "</sst>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for x, d in parts:
            z.writestr(x.filename, sheet.encode("utf-8") if x.filename == "xl/worksheets/sheet1.xml" else words.encode("utf-8") if x.filename == "xl/sharedStrings.xml" else d)


def clause26_rows(p):
    made = rep.clause26(p)
    if not any(made.values()):
        raise DeskError(f"Nothing was brought forward under section 43B(h) into {fy_label(p.fy)}, so clause 26(i)(A) has nothing to report.\n\nThe disallowance of this year goes in clause 22(iii)(b). See the tax audit report.")
    return made


def clause26_files(p, path):
    """One zip with a CSV for each part that has an amount, in the layout of the Department's own template."""
    made = clause26_rows(p)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for part, rows in made.items():
            if not rows:
                continue
            name = f"CLAUSE_26_i_{part}"
            file = template(f"{name}.xlsx")
            if not file.exists():
                raise DeskError(f"The Department's template is missing. Please put '{name}.xlsx' in the folder:\n{data_dir() / 'templates'}")
            wb = openpyxl.load_workbook(file)
            ws = wb.worksheets[0]
            top = [[c.value or "" for c in r] for r in ws.iter_rows(min_row=1, max_row=2, max_col=3)]
            section = next((str(c.value) for s in wb.worksheets for r in s.iter_rows(max_col=1) for c in r if str(c.value or "").startswith("Sec 43B(h)")), None)
            if top[1] != ["Section", "Nature of liability", "Amount"] or not section:
                raise DeskError(f"'{name}.xlsx' in the templates folder is not the layout this app knows.")
            with tempfile.TemporaryDirectory() as tmp:
                f = Path(tmp) / f"{name}.csv"
                with open(f, "w", newline="", encoding="utf-8") as out:
                    w = csv.writer(out)
                    w.writerows(top)
                    for vendor, amount in rows:
                        w.writerow([section, re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z0-9\-_' +.,;/&()!@#$%^*]", " ", vendor)).strip()[:100], amount])
                z.write(f, f.name)


# ------------------------------------------------------------------ one report, or all of them
def issue(p, key, kind, path):
    """Writes one file and records what was given out."""
    path = Path(path)
    try:
        if kind == "mca":
            mca_file(p, int(key[-1]), path)
        elif kind == "csv":
            clause26_files(p, path)
        elif key in OWN:
            letters(p, key, kind, path)
        else:
            {"xlsx": to_excel, "pdf": to_pdf, "docx": to_word}[kind](p, rep.build(p, key), path)
    except PermissionError:
        raise DeskError("The file could not be saved. If it is open in Excel, Word or a PDF reader, close it and try again.")
    used = dict(file=path.name, data=p.book.upto, rate=p.rate, locked=p.year["locked"], preparer=p.year["preparer"], reviewer=p.year["reviewer"], **p.rules.switch)
    p.client.con.execute("INSERT INTO reports_issued(fy,report,settings,sha256,user,at) VALUES(?,?,?,?,?,?)",
                         (p.fy, f"{rep.REPORTS[key][0]} ({KINDS[kind]})", json.dumps(used), hashlib.sha256(path.read_bytes()).hexdigest(), p.user, now()))
    p.client.con.commit()


def issue_all(p, path, say=lambda t: None):
    """Every report in every form, in one zip. Returns [(report, why it was not made)]."""
    skipped, n = [], 0
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i, (key, (title, _, kinds, _)) in enumerate(rep.REPORTS.items(), 1):
            for kind in kinds:
                say(f"Making {title} ({KINDS[kind]})... {i} of {len(rep.REPORTS)}")
                f = Path(tmp) / file_name(p, key, kind)
                try:
                    issue(p, key, kind, f)
                except DeskError as e:
                    skipped.append((f"{title} ({KINDS[kind]})", str(e).replace("\n", " ")))
                    continue
                z.write(f, f"{i:02d} {title.replace('?', '')}/{f.name}")
                n += 1
        z.writestr("READ ME.txt", "\r\n".join(header(p) + ["", f"{n} files are in this zip."] + (["", "Not made:"] + [f"- {a}: {b}" for a, b in skipped] if skipped else [])))
    return n, skipped


def issued(client, fy):
    return client.q("SELECT * FROM reports_issued WHERE fy=? ORDER BY id DESC", (fy,))
