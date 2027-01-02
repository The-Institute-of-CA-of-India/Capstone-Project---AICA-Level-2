from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.utils import get_column_letter

NUM = r'[>=10000000]##\,##\,##\,##0.00;[>=100000]##\,##\,##0.00;##,##0.00'
NEG = r'[<=-10000000]-##\,##\,##\,##0.00;[<=-100000]-##\,##\,##0.00;##,##0.00'
thin = Side(style="thin", color="888888")

def numfmt(v):
    return NEG if (v or 0) < 0 else NUM

def export(model, d, path):
    wb = Workbook(); wb.remove(wb.active)
    for sh in model["sheets"]:
        ws = wb.create_sheet(sh.name)
        ncol = len(sh.widths)
        for i, w in enumerate(sh.widths):
            ws.column_dimensions[get_column_letter(i + 1)].width = w
        for r, (style, cells) in enumerate(sh.rows, 1):
            for i, c in enumerate(cells):
                if c is None or (c.v is None and c.f is None): continue
                x = ws.cell(r, i + 1)
                if c.f: x.value = c.formula(sh.name)
                else:
                    x.value = c.v if not isinstance(c.v, float) else round(c.v, 2)
                    if isinstance(c.v, str) and c.v.startswith("="): x.data_type = "s"
                if c.fmt == "text":
                    x.alignment = Alignment(wrap_text=style in ("text", "item", "section", "head", "total"), vertical="top",
                                            horizontal="center" if style == "head" and i else None)
                elif c.fmt == "pct": x.number_format = '0.00"%"'
                else: x.number_format = numfmt(c.v)
                x.font = Font(name="Arial", size=10, bold=style in ("head", "total", "grand", "section", "note"))
            if style in ("title", "subtitle", "note", "text"):
                ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncol)
                x = ws.cell(r, 1)
                x.alignment = Alignment(horizontal="center" if style in ("title", "subtitle") else "left", wrap_text=True, vertical="top")
                x.font = Font(name="Arial", size={"title": 14, "subtitle": 11}.get(style, 10), bold=style != "text")
                if style == "text":
                    chars = sum(sh.widths) * 1.05
                    ws.row_dimensions[r].height = 14 * max(1, -(-len(str(x.value or "")) // int(chars)))
            if style in ("head", "total", "grand"):
                for i in range(ncol):
                    x = ws.cell(r, i + 1)
                    x.border = Border(top=thin, bottom=Side(style="double") if style == "grand" else thin)
                    if style == "head":
                        x.fill = PatternFill("solid", fgColor="D9E1F2")
                        x.alignment = Alignment(horizontal="center" if i else "left", vertical="center", wrap_text=True)
        for r in sh.flags:
            for i in range(ncol): ws.cell(r, i + 1).fill = PatternFill("solid", fgColor="FFF2AB")
        if sh.sign:
            sign_block(ws, len(sh.rows) + 2, d)
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.orientation = "landscape" if sh.landscape else "portrait"
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_options.horizontalCentered = True
        ws.page_margins.left = ws.page_margins.right = 0.5
        ws.page_margins.top = ws.page_margins.bottom = 0.6
        if sh.header_row:
            ws.print_title_rows = f"1:2" if sh.name in ("Capital Account",) else f"{sh.header_row}:{sh.header_row}"
            ws.freeze_panes = ws.cell(sh.header_row + 1, 2)
        ws.oddFooter.center.text = "Page &P of &N"
        ws.sheet_view.showGridLines = sh.name == "Data"
    ws = wb.create_sheet("Checks")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 50, 20
    bs = next(s for s in model["sheets"] if s.name == "Balance Sheet")
    tot = [c for st, c in bs.rows if st == "grand"]
    ws.append(["Check", "Current year", "Previous year"])
    ws.append(["Assets minus Owners' funds and liabilities (must be 0)",
               f"=ROUND('Balance Sheet'!{tot[-1][2].addr}-'Balance Sheet'!{tot[0][2].addr},2)",
               f"=ROUND('Balance Sheet'!{tot[-1][3].addr}-'Balance Sheet'!{tot[0][3].addr},2)"])
    ws.column_dimensions["C"].width = 20
    for c in ws[1]: c.font = Font(bold=True)
    ws.append([])
    for level, msg in model["checks"]:
        ws.append([f"{level}: {msg}"]); ws.merge_cells(start_row=ws.max_row, start_column=1, end_row=ws.max_row, end_column=3)
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[ws.max_row].height = 15 * (1 + len(msg) // 90)
    wb.save(path)

def sign_lines(d):
    s = d["sign"]
    ent = d["entity"] or d["company"]
    who = {"Partnership Firm": "Partners", "Proprietorship": "Proprietor", "HUF": "Karta"}.get(d["constitution"], "Authorised signatories")
    left = ["As per our report of even date", f"For {s['firm'] or '____________________'}", "Chartered Accountants",
            f"Firm Regn. No.: {s['frn']}", "", "", s["member"] or "(Name of member)", f"Partner / Proprietor   M. No.: {s['mno']}",
            f"UDIN: {s['udin']}"]
    right = ["", f"For {ent}", "", "", "", "", s["partners"] or "", who, ""]
    tail = [f"Place: {s['place']}", f"Date: {s['date']}"]
    return left, right, tail

def sign_block(ws, start, d):
    left, right, tail = sign_lines(d)
    for i, (a, b) in enumerate(zip(left + tail, right + ["", ""])):
        ws.cell(start + i, 1, a).font = Font(name="Arial", size=10)
        ws.cell(start + i, 3, b).font = Font(name="Arial", size=10)
