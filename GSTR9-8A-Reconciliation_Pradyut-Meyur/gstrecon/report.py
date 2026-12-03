"""Excel reconciliation report – same workbook layout as the browser tool."""
from __future__ import annotations

import io
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import classic as C
from . import notes as N
from . import recon as R
from .logging_setup import get_logger

log = get_logger("gstrecon.report")

THIN = Side(style="thin", color="C9D3E0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="123F78")
TOTAL_FILL = PatternFill("solid", fgColor="E6F0FC")
NUM = "#,##0.00"
DATE = "dd-mm-yyyy"
RED = Font(color="B42318", bold=True)

WIDTHS = {"Sr. No.": 7, "GSTIN": 18, "Supplier Name": 28, "Tally Invoice Number": 20, "GSTR-8A Invoice Number": 20,
          "Tally Invoice Date": 12, "GSTR-8A Invoice Date": 12, "Matching Method": 30, "Match Confidence (%)": 11,
          "Final Reconciliation Status": 30, "Manual": 8, "Reviewed": 9, "Remarks": 30, "Tally Excel Row(s)": 10,
          "GSTR-8A Excel Row(s)": 10, "Matching Explanation / Audit Note": 70}


def _title(ws, title, sub):
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=14, color="0B2E59")
    ws["A2"] = sub
    ws["A2"].font = Font(italic=True, color="5B6B80")


def _head(cell, text):
    cell.value = text
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = HEAD_FILL
    cell.border = BORDER
    cell.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)


def _status_style(cell, status):
    cell.font = Font(bold=True)
    cell.fill = PatternFill("solid", fgColor=R.STATUS_COLOR.get(status, "FFFFFF"))


def build_sheet(ws, title, sub, headers: list[str], data: list[list], sums: set | None = None,
                widths: dict | None = None, red_cols: dict | None = None, totals: bool = False):
    """Header on row 4, data from row 5, optional TOTAL row with SUBTOTAL formulas (follow filters)."""
    _title(ws, title, sub)
    H = 4
    for j, h in enumerate(headers, start=1):
        _head(ws.cell(row=H, column=j), h)
        ws.column_dimensions[get_column_letter(j)].width = (widths or {}).get(h, WIDTHS.get(h, 14))
    ws.row_dimensions[H].height = 32
    for i, row in enumerate(data):
        r = H + 1 + i
        for j, v in enumerate(row, start=1):
            c = ws.cell(row=r, column=j, value=v)
            c.border = BORDER
            c.alignment = Alignment(vertical="top")
            h = headers[j - 1]
            if isinstance(v, (date, datetime)):
                c.number_format = DATE
                c.alignment = Alignment(vertical="top", horizontal="center")
            elif isinstance(v, float) and h != "Match Confidence (%)":
                c.number_format = NUM
            if h in ("Final Reconciliation Status", "Reconciliation Status") and v:
                _status_style(c, v)
            elif h == "Status" and v in N.ST_COLOR:
                c.fill = PatternFill("solid", fgColor=N.ST_COLOR[v])
            if red_cols and h in red_cols and isinstance(v, (int, float)) and red_cols[h](i, v):
                c.font = RED
    last = H + len(data)
    if totals and data:
        tr = last + 1
        for j, h in enumerate(headers, start=1):
            c = ws.cell(row=tr, column=j)
            c.fill, c.border, c.font = TOTAL_FILL, BORDER, Font(bold=True)
            if j == 1:
                c.value = "TOTAL"
            elif sums and h in sums:
                col = get_column_letter(j)
                c.value = f"=SUBTOTAL(9,{col}{H + 1}:{col}{last})"
                c.number_format = NUM
    if data:
        ws.auto_filter.ref = f"A{H}:{get_column_letter(len(headers))}{last}"
    ws.freeze_panes = ws.cell(row=H + 1, column=4 if len(headers) > 6 else 1)


def _row_values(r, i):
    rec = R.row_record(r, i)
    return [rec[c] for c in R.ROW_COLUMNS]


def _diff_red(rows, S):
    def mk(field):
        return lambda i, v: bool(rows[i]["t"] and rows[i]["g"] and abs(rows[i]["diffs"][field]) > S["tol"][field])
    return {"Taxable Difference": mk("taxable"), "IGST Difference": mk("igst"), "CGST Difference": mk("cgst"),
            "SGST Difference": mk("sgst")}


def build_workbook(res: dict, meta: dict, work: dict, ui_settings: dict | None = None,
                   files: dict | None = None) -> Workbook:
    rows = res["rows"]
    S = res["settings"]
    wb = Workbook()
    gen = datetime.now().strftime("%d-%m-%Y %H:%M:%S")
    files = files or {}
    sub = (f"{meta.get('client_name', '')} · GSTIN {meta.get('gstin', '')} · FY {meta.get('fy', '')}  |  "
           f"Tally: {files.get('T', '')}  |  GSTR-8A: {files.get('G', '')}  |  Generated {gen}")

    # ---- Summary ---------------------------------------------------------------------------
    ws = wb.active
    ws.title = "Summary"
    sm = C.summarize(rows)
    c, f = sm["counts"], sm["fin"]
    _title(ws, "GST Purchase Reconciliation – Summary", sub)
    r = 4
    for j, h in enumerate(["Reconciliation status", "Count", "Tally taxable (₹)", "GSTR-8A taxable (₹)"], start=1):
        _head(ws.cell(row=r, column=j), h)
    r += 1

    def side_sum(rs, side):
        return sum(x["totals"][side + "_taxable"] for x in rs) / 100
    matched = [x for x in rows if x["status"] in C.MATCHED_STATUSES]
    lines = [("Total invoices in Tally", c["tally"], f["taxable"]["t"] / 100, None),
             ("Total invoices in GSTR-8A", c["gstr"], None, f["taxable"]["g"] / 100),
             ("Total matched invoices", c["matched"], side_sum(matched, "t"), side_sum(matched, "g"))]
    for st in C.ALL_STATUSES:
        lst = [x for x in rows if x["status"] == st]
        lines.append((st, c.get(st, 0), side_sum(lst, "t"), side_sum(lst, "g")))
    lines += [("Reviewed lines", sum(1 for x in rows if x.get("reviewed")), None, None),
              ("Manual links", sum(1 for x in rows if x.get("manual")), None, None)]
    for label, n, a, b in lines:
        cells = [ws.cell(row=r, column=k) for k in range(1, 5)]
        cells[0].value, cells[1].value = label, n
        if label in R.STATUS_COLOR:
            _status_style(cells[0], label)
        for cell, v in ((cells[2], a), (cells[3], b)):
            if v is not None:
                cell.value, cell.number_format = v, NUM
        for cell in cells:
            cell.border = BORDER
        r += 1
    r += 1
    for j, h in enumerate(["Particulars", "Tally (₹)", "GSTR-8A (₹)", "Difference (₹)"], start=1):
        _head(ws.cell(row=r, column=j), h)
    r += 1
    fin_start = r
    for label, k in (("Taxable Value", "taxable"), ("IGST", "igst"), ("CGST", "cgst"), ("SGST / UTGST", "sgst")):
        ws.cell(row=r, column=1, value=label)
        ws.cell(row=r, column=2, value=f[k]["t"] / 100).number_format = NUM
        ws.cell(row=r, column=3, value=f[k]["g"] / 100).number_format = NUM
        d = ws.cell(row=r, column=4, value=f"=B{r}-C{r}")
        d.number_format = NUM
        if f[k]["t"] != f[k]["g"]:
            d.font = RED
        for k2 in range(1, 5):
            ws.cell(row=r, column=k2).border = BORDER
        r += 1
    ws.cell(row=r, column=1, value="Total Tax")
    ws.cell(row=r, column=2, value=f"=SUM(B{fin_start + 1}:B{fin_start + 3})")
    ws.cell(row=r, column=3, value=f"=SUM(C{fin_start + 1}:C{fin_start + 3})")
    ws.cell(row=r, column=4, value=f"=B{r}-C{r}")
    for k2 in range(1, 5):
        cell = ws.cell(row=r, column=k2)
        cell.fill, cell.font, cell.border = TOTAL_FILL, Font(bold=True), BORDER
        if k2 > 1:
            cell.number_format = NUM
    r += 2
    # Revised difference after the user's confirmations
    rd = R.revised_differences(rows)
    _head(ws.cell(row=r, column=1), "Revised difference after manual confirmations (Tally − GSTR-8A)")
    for j, h in enumerate(["Lines", "Taxable (₹)", "IGST (₹)", "CGST (₹)", "SGST (₹)", "Total Tax (₹)"], start=2):
        _head(ws.cell(row=r, column=j), h)
    r += 1
    rv_rows = {}
    for key, label in R.REVISED_LINES:
        d = rd[key]
        rv_rows[key] = r
        ws.cell(row=r, column=1, value=label)
        ws.cell(row=r, column=2, value=d["n"])
        for j, h in enumerate(("taxable", "igst", "cgst", "sgst"), start=3):
            ws.cell(row=r, column=j, value=d[h] / 100).number_format = NUM
        ws.cell(row=r, column=7, value=f"=SUM(D{r}:F{r})").number_format = NUM
        for k2 in range(1, 8):
            cell = ws.cell(row=r, column=k2)
            cell.border = BORDER
            if key == "revised":
                cell.fill, cell.font = PatternFill("solid", fgColor="FDE7E5"), Font(bold=True)
            elif key in ("total", "accepted"):
                cell.font = Font(bold=True)
                if key == "accepted":
                    cell.fill = PatternFill("solid", fgColor="E3F5EA")
        r += 1
    # C as a formula, so the sheet shows the working
    for col in "CDEF":
        ws[f"{col}{rv_rows['revised']}"] = f"={col}{rv_rows['total']}-{col}{rv_rows['accepted']}"
    ws.cell(row=r, column=1, value="B = lines where you clicked Confirm match, linked manually or ticked Mark as "
                                   "reviewed. Details: sheet 'Accepted Differences'.").font = Font(italic=True,
                                                                                                    color="5B6B80")
    r += 2
    # Debit / Credit Note registers vs 8A
    nres = res.get("notes")
    if nres and not nres.get("error"):
        _head(ws.cell(row=r, column=1), "Debit / Credit Note registers vs GSTR-8A")
        _head(ws.cell(row=r, column=2), "Notes")
        _head(ws.cell(row=r, column=3), "Taxable (₹)")
        _head(ws.cell(row=r, column=4), "Tax (₹)")
        r += 1
        lines_n = [("Tally Debit Note Register – notes", nres["n_d"], None),
                   ("Tally Credit Note Register – notes", nres["n_c"], None),
                   ("Notes whose party GSTIN is in 8A (B2B or notes)", nres["gstin_in8a"], None),
                   ("Supplier notes in 8A (CDNR sheet)", nres["notes8a"], None)]
        for v in N.ST.values():
            lst = [ln for ln in nres["rows"] if ln["status"] == v]
            if lst:
                lines_n.append((v, len(lst), lst))
        for label, n, lst in lines_n:
            ws.cell(row=r, column=1, value=label)
            ws.cell(row=r, column=2, value=n)
            if lst:
                side = [(ln["t"] or ln["g"]) for ln in lst]
                ws.cell(row=r, column=3, value=sum(x["taxable"] for x in side) / 100).number_format = NUM
                ws.cell(row=r, column=4, value=sum(x["igst"] + x["cgst"] + x["sgst"] for x in side) / 100
                        ).number_format = NUM
                if label in N.ST_COLOR:
                    ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=N.ST_COLOR[label])
            for k2 in range(1, 5):
                ws.cell(row=r, column=k2).border = BORDER
            r += 1
        ws.cell(row=r, column=1, value="Details: sheet 'Debit-Credit Notes'.").font = Font(italic=True, color="5B6B80")
        r += 2
    # RCM tax payable reconciliation
    RC = R.rcm_summary(rows)
    tot, cf = RC["tot"], RC["tot"]["conf"]
    bk = work.get("rcmBooks") or {}
    _head(ws.cell(row=r, column=1), "Reverse charge (RCM) – tax payable reconciliation")
    for j, h in enumerate(["IGST (₹)", "CGST (₹)", "SGST (₹)", "Total (₹)"], start=2):
        _head(ws.cell(row=r, column=j), h)
    r += 1

    def money_row(label, vals, total_formula=True, bold=False):
        nonlocal r
        ws.cell(row=r, column=1, value=label)
        for j, v in enumerate(vals, start=2):
            ws.cell(row=r, column=j, value=v).number_format = NUM
        if total_formula:
            ws.cell(row=r, column=5, value=f"=SUM(B{r}:D{r})").number_format = NUM
        for k2 in range(1, 6):
            cell = ws.cell(row=r, column=k2)
            cell.border = BORDER
            if bold:
                cell.fill, cell.font = TOTAL_FILL, Font(bold=True)
        r += 1
        return r - 1
    ra = money_row(f"A. RCM tax as per GSTR-8A ({tot['n']} invoices, taxable ₹{C.fmt_money(tot['taxable8A'])})",
                   [tot["igst"] / 100, tot["cgst"] / 100, tot["sgst"] / 100])
    rb = money_row(f"B. RCM Tax Payable recorded in Tally – reviewed invoices ({cf['n']} of {tot['withRcm8A']})",
                   [cf["igst"] / 100, cf["cgst"] / 100, cf["sgst"] / 100])
    ws.cell(row=r, column=1, value="Difference (A − B) = RCM tax not yet confirmed in Tally")
    for j, col in enumerate("BCDE", start=2):
        ws.cell(row=r, column=j, value=f"={col}{ra}-{col}{rb}").number_format = NUM
    for k2 in range(1, 6):
        cell = ws.cell(row=r, column=k2)
        cell.fill, cell.font, cell.border = TOTAL_FILL, Font(bold=True), BORDER
    r += 1
    entered = any(bk.get(x) is not None for x in ("igst", "cgst", "sgst"))
    rc = money_row("C. RCM Tax Payable ledger as per Tally books" + ("" if entered else " (not entered)"),
                   [(bk.get("igst") or 0) / 100, (bk.get("cgst") or 0) / 100, (bk.get("sgst") or 0) / 100])
    ws.cell(row=r, column=1, value="Difference (B − C) = reviewed invoices vs Tally ledger")
    for j, col in enumerate("BCDE", start=2):
        ws.cell(row=r, column=j, value=f"={col}{rb}-{col}{rc}").number_format = NUM
    for k2 in range(1, 6):
        cell = ws.cell(row=r, column=k2)
        cell.fill, cell.font, cell.border = TOTAL_FILL, Font(bold=True), BORDER
    r += 1
    ws.cell(row=r, column=1, value="RCM invoices not found in Tally purchase register")
    ws.cell(row=r, column=2, value=tot["notInTally"])
    ws.cell(row=r, column=3, value="RCM tax")
    ws.cell(row=r, column=4, value=tot["notInTallyTax"] / 100).number_format = NUM
    r += 1
    ws.cell(row=r, column=1, value="RCM invoices in Tally without taxable value")
    ws.cell(row=r, column=2, value=tot["noTaxable"])
    r += 1
    ws.cell(row=r, column=1, value="Input GST booked in Tally purchase vouchers for RCM supplies")
    ws.cell(row=r, column=4, value=tot["bookedT"] / 100).number_format = NUM
    r += 2
    _head(ws.cell(row=r, column=1), "Settings used")
    _head(ws.cell(row=r, column=2), "Value")
    r += 1
    tl = S["tol"]
    for label, v in (
            ("Tolerance – taxable / IGST / CGST / SGST (₹)",
             " / ".join(f"{tl[x] / 100:.2f}" for x in ("taxable", "igst", "cgst", "sgst"))),
            ("Date difference allowed for clean match (days)", S["dateTolDays"]),
            ("Level 3/4 date validation window (days)", S["validationWindowDays"]),
            ("Separators ignored", S["separators"]), ("Ignore case", "Yes" if S["ignoreCase"] else "No"),
            ("Remove leading zeros", "Yes" if S["stripLeadingZeros"] else "No"),
            ("Ignore FY suffix (Level 3)", "Yes" if S["stripFY"] else "No"),
            ("Level 3 numeric matching", "On" if S["enableL3"] else "Off"),
            ("Level 4 fuzzy matching", f"On (≥ {S['fuzzyThreshold']}%)" if S["enableL4"] else "Off"),
            ("Level 5 number + date", "On" if S["enableL5"] else "Off"),
            ("RCM invoices judged on taxable value only", "Yes" if S["rcmSeparate"] else "No"),
            ("Level 6 amounts + date", "On" if S["enableL6"] else "Off"),
            ("Tally taxable value columns", meta.get("taxable_cols_T", "")),
            ("GSTR-8A sheet / taxable column", meta.get("taxable_cols_G", "")),
            ("Amounts made absolute", "Yes" if S["absAmounts"] else "No"),
            ("Tally records / excluded total lines", f"{len(res['T'])} / {meta.get('excluded_T', 0)}"),
            ("GSTR-8A records / excluded total lines", f"{len(res['G'])} / {meta.get('excluded_G', 0)}")):
        ws.cell(row=r, column=1, value=label).border = BORDER
        ws.cell(row=r, column=2, value=str(v)).border = BORDER
        r += 1
    for col, w in zip("ABCDEFG", (62, 20, 20, 20, 20, 18, 18)):
        ws.column_dimensions[col].width = w

    # ---- detail sheets -------------------------------------------------------------------------
    for name, st in [("All Reconciliation", None), ("Exact Matches", R.ST["EXACT"]),
                     ("Invoice Format Matches", R.ST["FORMAT"]), ("Tax Differences", R.ST["TAXDIFF"]),
                     ("Partially Matched", R.ST["PARTIAL"]), ("Only in Tally", R.ST["ONLY_T"]),
                     ("Only in GSTR-8A", R.ST["ONLY_G"]), ("Duplicates", R.ST["DUP"]),
                     ("Ambiguous Matches", R.ST["AMB"])]:
        lst = rows if st is None else [x for x in rows if x["status"] == st]
        build_sheet(wb.create_sheet(name), f"{name} ({len(lst)})", sub, R.ROW_COLUMNS,
                    [_row_values(x, i) for i, x in enumerate(lst)], R.SUM_COLUMNS, red_cols=_diff_red(lst, S),
                    totals=True)

    # ---- RCM invoices ------------------------------------------------------------------------------
    has_rcm_cols = any(x["rcmTax"] for x in res["T"])
    rh = ["Sr. No.", "GSTIN", "Supplier Name", "GSTR-8A Invoice Number", "GSTR-8A Invoice Date", "Tally Invoice Number",
          "Tally Invoice Date", "Reconciliation Status", "GSTR-8A Taxable Value", "Tally Taxable Value",
          "Taxable Difference", "RCM IGST (8A)", "RCM CGST (8A)", "RCM SGST (8A)", "Total RCM Tax (8A)",
          "Input GST booked in Tally purchase"] + \
        (["Tally RCM ledger column(s)", "RCM Tax Difference"] if has_rcm_cols else []) + \
        ["RCM recorded in Tally (reviewed)", "RCM amount recorded in Tally", "RCM Assessment", "Remarks"]
    data = []
    for i, x in enumerate(RC["list"]):
        g8 = _s(x["g"], "igst") + _s(x["g"], "cgst") + _s(x["g"], "sgst")
        rec = R.row_record(x, i)
        dT = _s(x["t"], "taxable") - _s(x["g"], "taxable")
        row = [i + 1, x["gstin"], x["name"], rec["GSTR-8A Invoice Number"], rec["GSTR-8A Invoice Date"],
               rec["Tally Invoice Number"], rec["Tally Invoice Date"], x["status"], _s(x["g"], "taxable") / 100,
               _s(x["t"], "taxable") / 100, (dT if x["t"] and x["g"] else 0) / 100, _s(x["g"], "igst") / 100,
               _s(x["g"], "cgst") / 100, _s(x["g"], "sgst") / 100, g8 / 100,
               (_s(x["t"], "igst") + _s(x["t"], "cgst") + _s(x["t"], "sgst")) / 100]
        if has_rcm_cols:
            row += [_s(x["t"], "rcmTax") / 100, (g8 - _s(x["t"], "rcmTax")) / 100]
        paid = R.rcm_paid_heads(x) if x.get("reviewed") and x["g"] else None
        row += ["Yes" if x.get("reviewed") else "Pending",
                (paid["igst"] + paid["cgst"] + paid["sgst"]) / 100 if paid else 0.0,
                R.rcm_assessment(x, S), x.get("remark", "")]
        data.append(row)
    build_sheet(wb.create_sheet("RCM Invoices"),
                f"RCM Invoices as per GSTR-8A ({len(data)}) – RCM tax ₹{C.fmt_money(tot['tax8A'])}", sub, rh, data,
                {h for h in rh if any(k in h for k in ("Value", "IGST", "CGST", "SGST", "Tax", "Difference", "amount",
                                                         "column"))} - {"RCM Assessment"},
                widths={"RCM Assessment": 60, "Input GST booked in Tally purchase": 16}, totals=True)

    # ---- manual work -----------------------------------------------------------------------------------
    ah = ["Sr. No.", "Timestamp", "Action", "GSTIN", "Tally Invoice(s)", "Tally Row(s)", "GSTR-8A Invoice(s)",
          "GSTR-8A Row(s)", "Details", "Remarks"]
    adata = [[i + 1, a["ts"], a["action"], a["gstin"], a["tInv"], a["tRows"], a["gInv"], a["gRows"], a["detail"],
              a["remark"]] for i, a in enumerate(work.get("audit", []))]
    build_sheet(wb.create_sheet("Manual Adjustments"), f"Manual Adjustments – audit trail ({len(adata)} actions)", sub,
                ah, adata, widths={"Timestamp": 20, "Action": 28, "Details": 60, "Remarks": 40,
                                   "Tally Invoice(s)": 22, "GSTR-8A Invoice(s)": 22})
    acc = rd["accepted_rows"]
    build_sheet(wb.create_sheet("Accepted Differences"),
                f"Differences accepted by you – {len(acc)} confirmed / linked / reviewed matched lines "
                f"(taxable ₹{C.fmt_money(rd['accepted']['taxable'])}, tax ₹{C.fmt_money(rd['accepted']['tax'])})",
                sub, R.ROW_COLUMNS, [_row_values(x, i) for i, x in enumerate(acc)], R.SUM_COLUMNS,
                red_cols=_diff_red(acc, S), totals=True)
    if nres and not nres.get("error"):
        ndata = [list(N.row_record(ln, i).values()) for i, ln in enumerate(nres["rows"])]
        build_sheet(wb.create_sheet("Debit-Credit Notes"),
                    f"Debit / Credit Note registers vs GSTR-8A ({len(ndata)} lines)", sub, N.COLUMNS, ndata,
                    {h for h in N.COLUMNS if any(k in h for k in ("Taxable", "IGST", "CGST", "SGST", "Tax", "Difference"))}
                    - {"8A B2B invoices of GSTIN"},
                    widths={"Status": 46, "Party": 34, "Register": 22, "Kind": 20}, totals=True)
    mrows = [x for x in rows if x.get("manual") or x.get("reviewed") or x.get("remark")]
    build_sheet(wb.create_sheet("Manual Lines"), f"Manually linked / reviewed / remarked lines ({len(mrows)})", sub,
                R.ROW_COLUMNS, [_row_values(x, i) for i, x in enumerate(mrows)], R.SUM_COLUMNS,
                red_cols=_diff_red(mrows, S), totals=True)

    # ---- data validation -----------------------------------------------------------------------------------
    vh = ["Source", "Excel Row", "GSTIN", "Invoice Number", "Issue", "Detail"]
    vdata = []
    for src, recs, excl in (("Tally", res["T"], meta.get("excluded_rows_T", [])),
                            ("GSTR-8A", res["G"], meta.get("excluded_rows_G", []))):
        for rec in recs:
            for iss in rec["issues"]:
                vdata.append([src, rec["row"], rec["gstin"], rec["inv"], C.ISSUE_TEXT.get(iss["code"], iss["code"]),
                              iss.get("detail", "")])
        for rec in recs:
            if rec.get("dup"):
                d = rec["dup"]
                vdata.append([src, rec["row"], rec["gstin"], rec["inv"],
                              f"{C.ISSUE_TEXT['DUPLICATE']} (group {d['group']}, {d['count']} records, "
                              f"{'identical amounts' if d['sameAmounts'] else 'different amounts'})", ""])
        for x in excl:
            vdata.append([src, x["row"], "", "", "Excluded: " + x["reason"], x["text"]])
    build_sheet(wb.create_sheet("Data Validation"), f"Data Validation ({len(vdata)} items)", sub, vh, vdata,
                widths={"Issue": 50, "Detail": 50, "Excel Row": 10, "Invoice Number": 20, "GSTIN": 18})
    for w in wb.worksheets:
        w.sheet_properties.tabColor = {"Summary": "123F78", "Exact Matches": "2E9E5B", "Tax Differences": "B42318",
                                       "Only in Tally": "E08A2E", "Only in GSTR-8A": "C2417A",
                                       "Accepted Differences": "2E9E5B", "Debit-Credit Notes": "6B4FD3"}.get(w.title, "9AA8BA")
    return wb


def _s(recs, f):
    return sum(r[f] for r in recs)


def save_report(res, meta, work, path: Path, overwrite: bool = False, ui_settings=None, files=None) -> Path:
    path = Path(path)
    if path.exists() and not overwrite:
        raise FileExistsError(f"Report already exists: {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = build_workbook(res, meta, work, ui_settings, files)
    tmp = path.with_suffix(".tmp.xlsx")
    wb.save(tmp)
    tmp.replace(path)
    log.info("Report saved: %s", path)
    return path


def report_bytes(res, meta, work, ui_settings=None, files=None) -> bytes:
    buf = io.BytesIO()
    build_workbook(res, meta, work, ui_settings, files).save(buf)
    return buf.getvalue()
