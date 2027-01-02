import os
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Table, TableStyle, Paragraph, Spacer,
                                NextPageTemplate, PageBreak, KeepTogether, CondPageBreak)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from export_excel import sign_lines

def inr(v):
    if v is None: return ""
    v = round(v, 2)
    if abs(v) < 0.005: return "-"
    s = f"{abs(v):.2f}"; ip, dp = s.split(".")
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        parts = []
        while len(head) > 2: parts.insert(0, head[-2:]); head = head[:-2]
        parts.insert(0, head); ip = ",".join(parts) + "," + tail
    return f"({ip}.{dp})" if v < 0 else f"{ip}.{dp}"

def fonts():
    win = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
    for reg, bold in ((os.path.join(win, "arial.ttf"), os.path.join(win, "arialbd.ttf")),
                      ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")):
        if os.path.exists(reg) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("F", reg)); pdfmetrics.registerFont(TTFont("FB", bold))
            return "F", "FB"
    return "Helvetica", "Helvetica-Bold"

def export(model, d, path, include=None):
    F, FB = fonts()
    draft = any(abs(x) > 0.5 for x in model["diff"])
    st = {k: ParagraphStyle(k, fontName=f, fontSize=s, leading=s * 1.3, alignment=a, spaceAfter=sp) for k, f, s, a, sp in
          (("t", FB, 13, 1, 1), ("s", FB, 10, 1, 5), ("c", F, 8.5, 0, 0), ("b", FB, 8.5, 0, 0), ("p", F, 8.5, 4, 3),
           ("n", FB, 9, 0, 2), ("r", F, 8.5, 2, 0), ("rb", FB, 8.5, 2, 0), ("h", FB, 8.5, 1, 0))}

    def page(c, doc):
        w, h = c._pagesize
        c.saveState()
        c.setFont(F, 7.5)
        c.drawCentredString(w / 2, 8 * mm, f"Page {doc.page}")
        if draft:
            c.setFont(FB, 9); c.setFillColor(colors.red)
            c.drawRightString(w - 14 * mm, h - 9 * mm, "DRAFT - Balance Sheet does not tally")
        c.restoreState()

    M = 14 * mm
    templates = []
    for name, size in (("P", A4), ("L", landscape(A4))):
        frame = Frame(M, 13 * mm, size[0] - 2 * M, size[1] - 26 * mm, id=name, leftPadding=0, rightPadding=0)
        templates.append(PageTemplate(id=name, frames=[frame], pagesize=size, onPage=page))
    sheets = [s for s in model["sheets"] if s.pdf and (include is None or s.name in include)]
    if not sheets: raise ValueError("Select at least one statement.")
    if sheets[0].landscape: templates.reverse()
    doc = BaseDocTemplate(path, pagesize=A4, pageTemplates=templates, title=f"{model['entity']} - Financial Statements")
    story = []
    for k, sh in enumerate(sheets):
        width = (landscape(A4) if sh.landscape else A4)[0] - 2 * M
        if k:
            story += [NextPageTemplate("L" if sh.landscape else "P"), PageBreak()]
        widths = [w * width / sum(sh.widths) for w in sh.widths]
        title, sub = sh.rows[0][1][0].v, sh.rows[1][1][0].v
        data, cmds, heads = [], [], []
        data.append([Paragraph(escape(title), st["t"])] + [""] * (len(widths) - 1))
        data.append([Paragraph(escape(sub), st["s"])] + [""] * (len(widths) - 1))
        cmds += [("SPAN", (0, 0), (-1, 0)), ("SPAN", (0, 1), (-1, 1))]
        head_at = sh.header_row
        repeat = 2
        for idx, (style, cells) in enumerate(sh.rows[2:], 3):
            r = len(data)
            row = [""] * len(widths)
            bold = style in ("total", "grand", "section", "note", "head")
            for i, c in enumerate(cells):
                if c is None or c.v is None: continue
                if c.fmt == "text":
                    align = "h" if style == "head" and i else ("b" if bold else "c")
                    if style == "text": align = "p"
                    if style == "note": align = "n"
                    row[i] = Paragraph(escape(str(c.v)).replace("   ", "&nbsp;" * 4), st[align])
                elif c.fmt == "pct": row[i] = Paragraph(f"{c.v:g}%", st["r"])
                else:
                    num, ps = inr(c.v), st["rb" if bold else "r"]
                    need, room = pdfmetrics.stringWidth(num, ps.fontName, ps.fontSize), widths[i] - 7
                    if need > room:      # keep large figures on one line
                        ps = ParagraphStyle("fit", parent=ps, fontSize=ps.fontSize * room / need)
                    row[i] = Paragraph(num, ps)
            data.append(row)
            if idx in sh.flags: cmds.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#FFF2AB")))
            if style in ("note", "text", "blank"): cmds.append(("SPAN", (0, r), (-1, r)))
            if style == "note": cmds.append(("NOSPLIT", (0, r), (-1, min(r + 2, r + 2))))
            if style == "head":
                cmds += [("BACKGROUND", (0, r), (-1, r), colors.HexColor("#D9E1F2")),
                         ("LINEABOVE", (0, r), (-1, r), 0.8, colors.black), ("LINEBELOW", (0, r), (-1, r), 0.8, colors.black)]
                if idx == head_at and r == 2: repeat = 3
            if style == "total": cmds.append(("LINEABOVE", (1 if len(widths) < 4 else 2, r), (-1, r), 0.5, colors.black))
            if style == "grand":
                cmds += [("LINEABOVE", (0, r), (-1, r), 0.8, colors.black), ("LINEBELOW", (0, r), (-1, r), 1.6, colors.black)]
        cmds = [c for c in cmds if not (c[0] == "NOSPLIT" and c[2][1] >= len(data))]
        cmds += [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6),
                 ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
        story.append(Table(data, colWidths=widths, repeatRows=repeat, style=TableStyle(cmds)))
        if sh.sign:
            left, right, tail = sign_lines(d)
            rows = [[Paragraph(escape(a), st["c"]), Paragraph(escape(b), st["c"])]
                    for a, b in zip(left + tail, right + ["", ""])]
            story.append(KeepTogether([Spacer(1, 7 * mm), Table(rows, colWidths=[width * .55, width * .45],
                         style=TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))]))
    doc.build(story)
