"""Formula-linked Excel: financial statements, notes, capital account, turnover / s.44AB, draft computation,
Form 3CB / 3CD and Annexures A-E.

Only source data is typed (trial balance, scrip-wise stock, trade-wise exits, yellow input cells). Every note,
total, the Balance Sheet, the Profit and Loss, the capital account, turnover, computation and Annexure D are
formulas, so a change in one trial-balance figure flows through the whole workbook.
Chain: TB (data) -> Notes (SUMIFS by note key) -> Balance Sheet / Profit & Loss -> Capital -> Annex D -> Computation.
"""
from __future__ import annotations
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.worksheet.datavalidation import DataValidation
from . import nce

F = 'Arial'
NAVY = '0C447C'
HF = Font(name=F, bold=True, color='FFFFFF', size=9); HFILL = PatternFill('solid', fgColor=NAVY)
NF = Font(name=F, size=9); BF = Font(name=F, size=9, bold=True); TF = Font(name=F, size=13, bold=True, color=NAVY)
IF_ = Font(name=F, size=9, color='0000FF'); GF = Font(name=F, size=8, color='808080'); LF = Font(name=F, size=9, color='008000')
YEL = PatternFill('solid', fgColor='FFF2CC'); TOT = PatternFill('solid', fgColor='E6F1FB'); SEC = PatternFill('solid', fgColor='F2F2F2')
thin = Side(style='thin', color='BFBFBF'); BD = Border(left=thin, right=thin, top=thin, bottom=thin)
INR = '#,##,##0.00;(#,##,##0.00);"-"'
QTY = '#,##0;(#,##0);"-"'
PCT = '0.00'
UNIT = 'Cover!$C$9'

def crit(s):
    return str(s).replace('~', '~~').replace('*', '~*').replace('?', '~?').replace('"', '""')

def hdr(ws, r, vals, widths=None):
    for i, v in enumerate(vals, 1):
        c = ws.cell(r, i, v); c.font = HF; c.fill = HFILL; c.border = BD; c.alignment = Alignment(wrap_text=True, vertical='center')
    if widths:
        for i, w in enumerate(widths, 1): ws.column_dimensions[chr(64 + i)].width = w

def put(ws, r, c, v, font=NF, fmt=None, fill=None, bold=False, border=True, wrap=False):
    x = ws.cell(r, c, v); x.font = BF if bold else font
    if fmt: x.number_format = fmt
    if fill: x.fill = fill
    if border: x.border = BD
    if wrap: x.alignment = Alignment(wrap_text=True, vertical='top')
    return x

def title(ws, text, sub=''):
    ws['A1'] = text; ws['A1'].font = TF
    ws['A2'] = sub or 'Draft working papers - subject to CA review. Blue = input / data, black = formula, green = link to another sheet.'
    ws['A2'].font = Font(name=F, size=8, italic=True, color='7F7F7F')

def build(res, d, fs: nce.FS, info: nce.AuditInfo, inputs: nce.Inputs, path, unit='RUPEES'):
    s = res.settings; wb = Workbook(); cov = wb.active; cov.title = 'Cover'; nm = nce.note_map(fs, info)
    # ------------------------------------------------------------------ Cover / inputs
    title(cov, f'{s.entity_name} - Financial statements and tax audit workbook', f'F.Y. {d.fy_start[:4]}-{d.fy_end[:4]}  |  A.Y. {nce.ay_text(d)}  |  PAN {s.pan}')
    cov.column_dimensions['A'].width = 4; cov.column_dimensions['B'].width = 38; cov.column_dimensions['C'].width = 52
    rows = [('Entity', s.entity_name), ('PAN', s.pan), ('Status', s.entity_type), ('Show amounts in (RUPEES / LAKHS / CRORES)', unit.upper()),
            ('Unit divisor', '=IF(C8="LAKHS",100000,IF(C8="CRORES",10000000,1))'), ('Unit label', '=IF(C8="LAKHS","Rs in lakhs",IF(C8="CRORES","Rs in crores","Rs"))'),
            ('Closing stock valuation (COST / LCM)', s.stock_valuation), ('Source of figures', fs.source),
            ('Cash receipts % of total receipts (blank = not entered)', s.cash_receipts_pct), ('Cash payments % of total payments (blank = not entered)', s.cash_payments_pct),
            ('Other business turnover (Rs)', s.other_business_turnover),
            ('CA firm', info.firm_name), ('FRN', info.firm_frn), ('Partner', info.partner), ('Membership No.', info.membership_no), ('Place', info.place),
            ('Date of report', info.report_date), ('UDIN', info.udin)]
    for i, (k, v) in enumerate(rows, 5):
        put(cov, i, 2, k); c = put(cov, i, 3, v, font=IF_ if not (isinstance(v, str) and v.startswith('=')) else NF)
        if i in (8, 11, 13, 14, 15): c.fill = YEL
    dv = DataValidation(type='list', formula1='"RUPEES,LAKHS,CRORES"', allow_blank=False); cov.add_data_validation(dv); dv.add('C8')
    dv2 = DataValidation(type='list', formula1='"COST,LCM"', allow_blank=False); cov.add_data_validation(dv2); dv2.add('C11')
    put(cov, 25, 2, 'Contents', bold=True, border=False)
    sheets = ['TB', 'Inventory', 'Notes', 'Balance Sheet', 'Profit & Loss', 'Capital', 'Turnover & 44AB', 'Exits', 'Computation', 'Form 3CB', 'Form 3CD',
              'Annex A', 'Annex B-C', 'Annex D', 'Annex E', 'Check']
    for i, n in enumerate(sheets, 26):
        c = cov.cell(i, 2, n); c.hyperlink = f"#'{n}'!A1"; c.font = Font(name=F, size=9, color='0563C1', underline='single')
    # ------------------------------------------------------------------ TB (data)
    tb = wb.create_sheet('TB'); title(tb, 'Trial balance (data) with note mapping', 'Debit +, credit -. Columns A-I are data; J and K are formulas. Mapping by TradeBooks; edit G / H to re-map.')
    hdr(tb, 4, ['Ledger', 'Group', 'Group chain', 'Opening', 'Closing', 'Class', 'Note', 'FS line', 'Sign', 'FS amount', 'Key'], [40, 26, 30, 16, 16, 11, 7, 44, 6, 16, 50])
    r0 = 5
    for i, x in enumerate(fs.tb.itertuples(), r0):
        for j, v in enumerate([x.ledger, x.group, x.chain, float(x.opening), float(x.closing), x.cls, x.note, x.line, int(x.sign)], 1):
            put(tb, i, j, v, font=IF_, fmt=INR if j in (4, 5) else None)
        put(tb, i, 10, f'=E{i}*I{i}', fmt=INR); put(tb, i, 11, f'=G{i}&"|"&H{i}')
    r1 = r0 + len(fs.tb) - 1; tr = r1 + 1
    put(tb, tr, 1, 'Total (should be nil)', bold=True); put(tb, tr, 4, f'=SUM(D{r0}:D{r1})', fmt=INR, bold=True); put(tb, tr, 5, f'=SUM(E{r0}:E{r1})', fmt=INR, bold=True)
    tb.freeze_panes = 'A5'; tb.auto_filter.ref = f'A4:K{r1}'
    R = f'TB!$J${r0}:$J${r1}'; K = f'TB!$K${r0}:$K${r1}'; CL = f'TB!$F${r0}:$F${r1}'; OP = f'TB!$D${r0}:$D${r1}'; CLS = f'TB!$E${r0}:$E${r1}'; LED = f'TB!$A${r0}:$A${r1}'
    # ------------------------------------------------------------------ Inventory
    inv = wb.create_sheet('Inventory'); title(inv, 'Scrip-wise stock of shares (Note 8(a))')
    hdr(inv, 4, ['Scrip', 'ISIN', 'Quantity', 'Cost (FIFO)', 'Average cost', 'Market price 31 Mar', 'Market value', 'Lower of cost / market'], [16, 16, 11, 16, 13, 13, 16, 18])
    sw = nce.scripwise_stock(res); i0 = 5
    for i, x in enumerate(sw.itertuples(), i0):
        put(inv, i, 1, x.Scrip, font=IF_); put(inv, i, 2, x.ISIN, font=IF_); put(inv, i, 3, float(x.Quantity), font=IF_, fmt=QTY)
        put(inv, i, 4, round(float(x.Cost), 2), font=IF_, fmt=INR); put(inv, i, 5, f'=IF(C{i}=0,0,D{i}/C{i})', fmt='#,##0.0000')
        put(inv, i, 6, float(x._5), font=IF_, fmt='#,##0.00'); put(inv, i, 7, f'=ROUND(C{i}*F{i},2)', fmt=INR); put(inv, i, 8, f'=MIN(D{i},G{i})', fmt=INR)
    i1 = i0 + max(len(sw), 1) - 1; it = i1 + 1
    put(inv, it, 1, 'Total', bold=True)
    for c in (4, 7, 8): put(inv, it, c, f'=SUM({chr(64 + c)}{i0}:{chr(64 + c)}{i1})', fmt=INR, bold=True, fill=TOT)
    put(inv, it + 2, 1, 'Closing stock adopted', bold=True); put(inv, it + 2, 4, f'=IF(Cover!$C$11="LCM",H{it},D{it})', fmt=INR, bold=True, fill=TOT)
    put(inv, it + 3, 1, 'Opening stock (as per books / previous year)', bold=True); put(inv, it + 3, 4, round(fs.opening_stock, 2), font=IF_, fmt=INR, fill=YEL)
    CLOSE = f'Inventory!$D${it + 2}'; OPEN = f'Inventory!$D${it + 3}'
    # ------------------------------------------------------------------ Notes
    nt = wb.create_sheet('Notes'); title(nt, 'Notes to the financial statements (formulas)', 'Column C = rupees (used by computation / Annex D); column D = amount in the unit selected on Cover.')
    hdr(nt, 4, ['Note', 'Particulars', 'Rs', 'Amount (unit)'], [8, 60, 18, 18])
    r = 5; tot = {}
    def line(code, label, formula, bold=False):
        nonlocal r
        put(nt, r, 1, nm.get(code, '-')); put(nt, r, 2, label, bold=bold); put(nt, r, 3, formula, fmt=INR, bold=bold, fill=TOT if bold else None)
        put(nt, r, 4, f'=C{r}/{UNIT}', fmt=INR, bold=bold, fill=TOT if bold else None); r += 1
        return r - 1
    for code in ['4', '4A', '5', '5A', '6', '6A', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '18(a)', '18(b)', '19']:
        put(nt, r, 1, nm.get(code, '-'), bold=True, fill=SEC); put(nt, r, 2, f'Note {nm.get(code, "-")}  {nce.NOTE_TITLES[code]}' + ('' if code in nm else '  (no figures - not numbered)'), bold=True, fill=SEC); put(nt, r, 3, '', fill=SEC); put(nt, r, 4, '', fill=SEC); r += 1
        first = r
        if code == '8':
            line(code, 'Stock of shares (stock-in-trade) - Inventory sheet', f'={CLOSE}')
        elif code == '15':
            a = line(code, 'Inventory at the beginning of the year', f'={OPEN}'); b = line(code, 'Less: inventory at the end of the year', f'={CLOSE}')
            tot[code] = line(code, '(Increase) / decrease in inventories', f'=C{a}-C{b}', True); r += 1; continue
        elif code in ('18(a)', '18(b)'):
            cls = 'TXN' if code == '18(a)' else 'OBC'
            for l in fs.tb[fs.tb.cls == cls].ledger:
                line(code, nce.LABELS.get(l, l), f'=SUMIFS({R},{LED},"{crit(l)}")')
        else:
            for lab in dict.fromkeys(fs.tb[(fs.tb.note == code) & (~fs.tb.cls.isin(['STOCK', 'CAPITAL', 'DRAWINGS', 'CAP_OTHER']))].line):
                line(code, nce.line_label(lab, nm), f'=SUMIFS({R},{K},"{crit(code + "|" + lab)}")')
        last = r - 1
        tot[code] = line(code, 'Total', f'=SUM(C{first}:C{last})' if last >= first else '=0', True); r += 1
    T = lambda c: f'Notes!$C${tot[c]}'
    TD = lambda c: f'Notes!$D${tot[c]}'
    # ------------------------------------------------------------------ Profit & Loss
    pl = wb.create_sheet('Profit & Loss'); title(pl, f'Statement of Profit and Loss for the year ended {nce.nice_date(d.fy_end)}', f'{s.entity_name} - amounts per unit on Cover')
    hdr(pl, 4, ['Particulars', 'Note', '=Cover!$C$10', 'Rs'], [58, 8, 20, 18])
    prow = {}
    plan = [('Revenue from operations', '12'), ('Other income', '13'), ('Total income', 'TI'), ('Expenses', None), ('Purchase of stock-in-trade', '14'),
            ('Changes in inventories of stock-in-trade', '15'), ('Employee benefit expenses', '16'), ('Finance costs', '19'), ('Depreciation and amortisation expense', '17'),
            ('Other expenses', '18'), ('Total expenses', 'TE'), ('Profit / (loss) before tax', 'PBT'), ('Tax expense (personal liability of the assessee)', 'TAX'),
            ('Profit / (loss) for the year', 'PAT')]
    r = 5
    for lab, code in plan:
        bold = code in ('TI', 'TE', 'PBT', 'PAT', None)
        put(pl, r, 1, lab, bold=bold, fill=SEC if code is None else (TOT if bold else None))
        if code and code[0].isdigit():
            put(pl, r, 2, nm.get(code, '')); put(pl, r, 3, f'={TD(code)}', font=LF, fmt=INR); put(pl, r, 4, f'={T(code)}', font=LF, fmt=INR)
        elif code == 'TI':
            put(pl, r, 3, f'=C{prow["12"]}+C{prow["13"]}', fmt=INR, bold=True, fill=TOT); put(pl, r, 4, f'=D{prow["12"]}+D{prow["13"]}', fmt=INR, bold=True, fill=TOT)
        elif code == 'TE':
            ex = ['14', '15', '16', '19', '17', '18']
            put(pl, r, 3, '=' + '+'.join(f'C{prow[e]}' for e in ex), fmt=INR, bold=True, fill=TOT); put(pl, r, 4, '=' + '+'.join(f'D{prow[e]}' for e in ex), fmt=INR, bold=True, fill=TOT)
        elif code == 'PBT':
            put(pl, r, 3, f'=C{prow["TI"]}-C{prow["TE"]}', fmt=INR, bold=True, fill=TOT); put(pl, r, 4, f'=D{prow["TI"]}-D{prow["TE"]}', fmt=INR, bold=True, fill=TOT)
        elif code == 'TAX':
            put(pl, r, 3, 0, font=IF_, fmt=INR); put(pl, r, 4, 0, font=IF_, fmt=INR)
        elif code == 'PAT':
            put(pl, r, 3, f'=C{prow["PBT"]}-C{prow["TAX"]}', fmt=INR, bold=True, fill=TOT); put(pl, r, 4, f'=D{prow["PBT"]}-D{prow["TAX"]}', fmt=INR, bold=True, fill=TOT)
        else:
            put(pl, r, 2, ''); put(pl, r, 3, ''); put(pl, r, 4, '')
        if code: prow[code] = r
        r += 1
    PROFIT = f"'Profit & Loss'!$D${prow['PAT']}"
    # ------------------------------------------------------------------ Capital account
    cp = wb.create_sheet('Capital'); title(cp, f"Note {nm['3']} - Owners' capital account (formulas)")
    hdr(cp, 4, ['Particulars', 'Rs', 'Amount (unit)'], [58, 18, 18])
    sm = lambda col, cls: f'SUMIFS({col},{CL},"{cls}")'
    cap_rows = [("Balance brought forward (incl. Tally Profit & Loss A/c b/f)", f'=-({sm(OP, "CAPITAL")}+{sm(OP, "DRAWINGS")}+{sm(OP, "CAP_OTHER")}+{sm(OP, "PL_AC")})'),
                ('Add: capital introduced / (withdrawn) during the year', f'=-({sm(CLS, "CAPITAL")}-{sm(OP, "CAPITAL")})'),
                ('Add: net profit / (loss) for the year', f'={PROFIT}'),
                ('Add: other credits / (debits) directly to capital', f'=-({sm(CLS, "CAP_OTHER")}-{sm(OP, "CAP_OTHER")})'),
                ('Less: drawings / (funds introduced) - net', f'={sm(CLS, "DRAWINGS")}-{sm(OP, "DRAWINGS")}')]
    for i, (lab, f) in enumerate(cap_rows, 5):
        put(cp, i, 1, lab); put(cp, i, 2, f, fmt=INR, font=LF if 'Profit' in f else NF); put(cp, i, 3, f'=B{i}/{UNIT}', fmt=INR)
    put(cp, 10, 1, 'Balance carried forward', bold=True, fill=TOT); put(cp, 10, 2, '=B5+B6+B7+B8-B9', fmt=INR, bold=True, fill=TOT); put(cp, 10, 3, f'=B10/{UNIT}', fmt=INR, bold=True, fill=TOT)
    CAP = 'Capital!$B$10'; CAPD = 'Capital!$C$10'
    # ------------------------------------------------------------------ Balance Sheet
    bs = wb.create_sheet('Balance Sheet', 1); title(bs, f'Balance Sheet as at {nce.nice_date(d.fy_end)}', f'{s.entity_name} - amounts per unit on Cover')
    hdr(bs, 4, ['Particulars', 'Note', '=Cover!$C$10', 'Rs'], [58, 8, 20, 18])
    plan = [('EQUITY AND LIABILITIES', None), ("Owners' fund", None), ("Owners' capital account", '3'), ('Non-current liabilities', None), ('Long-term borrowings', '4'),
            ('Current liabilities', None), ('Short-term borrowings', '4A'), ('Trade payables', '5A'), ('Other current liabilities', '5'), ('TOTAL', 'TL'),
            ('ASSETS', None), ('Non-current assets', None), ('Property, plant and equipment', '6'), ('Non-current investments', '6A'), ('Current assets', None),
            ('Inventories', '8'), ('Trade receivables', '9'), ('Cash and bank balances', '10'), ('Short-term loans and advances', '7'), ('Other current assets', '11'),
            ('TOTAL', 'TA')]
    r = 5; brow = {}
    for lab, code in plan:
        put(bs, r, 1, lab, bold=code in (None, 'TL', 'TA'), fill=SEC if code is None else (TOT if code in ('TL', 'TA') else None))
        if code == '3':
            put(bs, r, 2, nm['3']); put(bs, r, 3, f'={CAPD}', font=LF, fmt=INR); put(bs, r, 4, f'={CAP}', font=LF, fmt=INR)
        elif code and code[0].isdigit():
            put(bs, r, 2, nm.get(code, '')); put(bs, r, 3, f'={TD(code)}', font=LF, fmt=INR); put(bs, r, 4, f'={T(code)}', font=LF, fmt=INR)
        elif code == 'TL':
            put(bs, r, 3, '=' + '+'.join(f'C{brow[c]}' for c in ('3', '4', '4A', '5A', '5')), fmt=INR, bold=True, fill=TOT)
            put(bs, r, 4, '=' + '+'.join(f'D{brow[c]}' for c in ('3', '4', '4A', '5A', '5')), fmt=INR, bold=True, fill=TOT)
        elif code == 'TA':
            put(bs, r, 3, '=' + '+'.join(f'C{brow[c]}' for c in ('6', '6A', '8', '9', '10', '7', '11')), fmt=INR, bold=True, fill=TOT)
            put(bs, r, 4, '=' + '+'.join(f'D{brow[c]}' for c in ('6', '6A', '8', '9', '10', '7', '11')), fmt=INR, bold=True, fill=TOT)
        else:
            put(bs, r, 2, ''); put(bs, r, 3, ''); put(bs, r, 4, '')
        if code: brow[code] = r
        r += 1
    put(bs, r + 1, 1, 'Difference (must be nil)', bold=True); put(bs, r + 1, 4, f'=ROUND(D{brow["TL"]}-D{brow["TA"]},2)', fmt=INR, bold=True)
    BSDIFF = f"'Balance Sheet'!$D${r + 1}"
    # ------------------------------------------------------------------ Exits (data) and Turnover
    ex = wb.create_sheet('Exits'); title(ex, 'Trade-wise exits from the broker Tax P&L (data)')
    hdr(ex, 4, ['Segment', 'Symbol', 'Profit / (loss)'], [16, 22, 16])
    e0 = 5; exits = d.exits[['segment', 'symbol', 'profit']] if 'symbol' in d.exits else d.exits[['segment', 'profit']].assign(symbol='')
    for i, x in enumerate(exits.itertuples(), e0):
        put(ex, i, 1, x.segment, font=IF_, border=False); put(ex, i, 2, str(x.symbol), font=IF_, border=False); put(ex, i, 3, float(x.profit), font=IF_, fmt=INR, border=False)
    e1 = e0 + max(len(exits), 1) - 1
    tv = wb.create_sheet('Turnover & 44AB'); title(tv, 'Turnover (ICAI Guidance Note on Tax Audit) and s.44AB(a) test - formulas')
    hdr(tv, 4, ['Particulars', 'Rs'], [70, 20])
    tvrows = [('Delivery sales (stock-in-trade) - sale value', f'=-{sm(CLS, "SALES")}'),
              ('Intraday turnover - aggregate of absolute differences', f'=SUMPRODUCT((Exits!$A${e0}:$A${e1}="INTRADAY")*ABS(Exits!$C${e0}:$C${e1}))'),
              ('F&O turnover - aggregate of absolute differences', f'=SUMPRODUCT((Exits!$A${e0}:$A${e1}="FNO")*ABS(Exits!$C${e0}:$C${e1}))'),
              ('Other business turnover (Cover)', '=N(Cover!$C$15)'),
              ('Aggregate turnover for s.44AB', '=SUM(B5:B8)'),
              ('Cash receipts and payments both entered and <= 5%?', '=IF(OR(Cover!$C$13="",Cover!$C$14=""),"NOT ENTERED",IF(AND(Cover!$C$13<=5,Cover!$C$14<=5),"YES","NO"))'),
              ('Applicable limit u/s 44AB(a)', '=IF(B10="YES",100000000,10000000)'),
              ('Result u/s 44AB(a)', '=IF(B9>100000000,"Audit required",IF(B9>B11,IF(B10="NOT ENTERED","Enter cash % - between Rs 1 crore and Rs 10 crore","Audit required"),"Within limit - check s.44AD(4) / 44AB(e)"))'),
              ('Net profit as % of turnover', f'=IF(B9=0,0,{PROFIT}/B9*100)')]
    for i, (lab, f) in enumerate(tvrows, 5):
        put(tv, i, 1, lab); put(tv, i, 2, f, fmt=INR if i not in (10, 12, 13) else (PCT if i == 13 else None), bold=i in (9, 12))
    put(tv, 15, 1, 'Engine figures for comparison (data): aggregate turnover', font=GF); put(tv, 15, 2, round(res.turnover.get('Aggregate business turnover for s.44AB', 0), 2), font=GF, fmt=INR)
    # ------------------------------------------------------------------ Computation
    co = wb.create_sheet('Computation'); title(co, f'Computation of total income - A.Y. {nce.ay_text(d)} - new regime u/s 115BAC (DRAFT, formulas)',
                                              'Yellow cells are inputs. Finalise in the return-filing software.')
    co.column_dimensions['A'].width = 62; co.column_dimensions['B'].width = 18; co.column_dimensions['C'].width = 4; co.column_dimensions['D'].width = 34; co.column_dimensions['E'].width = 16
    # input tables on the right
    put(co, 4, 4, 'Other sources (inputs)', bold=True, fill=SEC); put(co, 4, 5, 'Rs', bold=True, fill=SEC)
    os_rows = inputs.other_sources + [['', '']] * max(0, 4 - len(inputs.other_sources))
    for i, (l, a) in enumerate(os_rows, 5): put(co, i, 4, l, font=IF_, fill=YEL); put(co, i, 5, a if a != '' else None, font=IF_, fmt=INR, fill=YEL)
    oe = 4 + len(os_rows)
    b0 = oe + 2; put(co, b0, 4, 'Brought forward losses (AY, nature, amount)', bold=True, fill=SEC); put(co, b0, 5, 'Rs', bold=True, fill=SEC)
    bf = inputs.bf_losses + [{}] * max(0, 3 - len(inputs.bf_losses))
    for i, b in enumerate(bf, b0 + 1):
        lab = f"{b.get('ay', '')} | {b.get('nature', 'Business')}" if b else ' | Business'
        put(co, i, 4, lab, font=IF_, fill=YEL); put(co, i, 5, float(b.get('amount', 0) or 0) if b else None, font=IF_, fmt=INR, fill=YEL)
    b1 = b0 + len(bf)
    t0 = b1 + 2; put(co, t0, 4, 'TDS / TCS (deductor)', bold=True, fill=SEC); put(co, t0, 5, 'Rs', bold=True, fill=SEC)
    tds = inputs.tds + [{}] * max(0, 3 - len(inputs.tds))
    for i, t in enumerate(tds, t0 + 1): put(co, i, 4, str(t.get('deductor', '')) if t else '', font=IF_, fill=YEL); put(co, i, 5, float(t.get('tds', 0) or 0) if t else None, font=IF_, fmt=INR, fill=YEL)
    t1 = t0 + len(tds)
    d0 = t1 + 2; put(co, d0, 4, 'Deductions under Chapter VI-A', bold=True, fill=SEC); put(co, d0, 5, float(inputs.deductions_via or 0), font=IF_, fmt=INR, fill=YEL)
    BFB = f'SUMIFS(E{b0 + 1}:E{b1},D{b0 + 1}:D{b1},"<>*pecul*")'; BFS = f'SUMIFS(E{b0 + 1}:E{b1},D{b0 + 1}:D{b1},"*pecul*")'
    PROFIT_RS = f"'Profit & Loss'!$D${prow['PAT']}"
    comp = [
        ('Income from business or profession', None, 'h'),
        ('Net profit as per Statement of Profit and Loss', f'={PROFIT_RS}', ''),                                              # 5
        ('Less: dividend (taxed under other sources)', f'=-SUMIFS({R},{CL},"OTHER_INC",{LED},"*ividend*")', ''),             # 6
        ('Speculative business income (intraday) s.43(5)', f'=SUMIFS({R},{K},"12|{crit(nce.SPEC_GAIN)}")-SUMIFS({R},{K},"18|{crit(nce.SPEC_LOSS)}")', ''),  # 7
        ('Non-speculative business income', '=B5+B6-B7', ''),                                                                   # 8
        ('Speculative loss carried forward (s.73)', '=MAX(-B7,0)', ''),                                                         # 9
        ('Income from other sources before set-off', f'=-B6+SUM(E5:E{oe})', ''),                                               # 10
        ('Business loss set off against other sources (s.71)', '=IF(B8<0,MIN(-B8,B10),0)', ''),                                 # 11
        ('Business loss carried forward (s.72)', '=MAX(-(B8+B11),0)', ''),                                                       # 12
        ('Brought forward speculative loss set off', f'=MIN({BFS},MAX(B7,0))', ''),                                            # 13
        ('Brought forward business loss set off', f'=MIN({BFB},MAX(B8+B11,0)+MAX(B7,0)-B13)', ''),                              # 14
        ('Income from business (after set-off)', '=MAX(B8+B11,0)+MAX(B7,0)-B13-B14', 't'),                                      # 15
        ('Income from other sources (after set-off)', '=B10-B11', 't'),                                                         # 16
        ('Gross total income', '=B15+B16', 't'),                                                                                 # 17
        ('Less: deductions under Chapter VI-A', f'=E{d0}', ''),                                                                  # 18
        ('Total income', '=MAX(B17-B18,0)', 't'),                                                                                # 19
        ('Total income rounded off u/s 288A', '=ROUND(B19/10,0)*10', 't'),                                                       # 20
        ('Tax at slab rates u/s 115BAC (AY 2026-27)', '=MAX(0,MIN(B20,800000)-400000)*5%+MAX(0,MIN(B20,1200000)-800000)*10%+MAX(0,MIN(B20,1600000)-1200000)*15%'
                                                      '+MAX(0,MIN(B20,2000000)-1600000)*20%+MAX(0,MIN(B20,2400000)-2000000)*25%+MAX(0,B20-2400000)*30%', ''),   # 21
        ('Less: rebate u/s 87A (with marginal relief)', '=IF(B20<=1200000,MIN(B21,60000),MAX(0,B21-(B20-1200000)))', ''),       # 22
        ('Add: surcharge', '=(B21-B22)*IF(B20>20000000,25%,IF(B20>10000000,15%,IF(B20>5000000,10%,0)))', ''),                  # 23
        ('Add: health and education cess @ 4%', '=(B21-B22+B23)*4%', ''),                                                        # 24
        ('Tax liability', '=B21-B22+B23+B24', 't'),                                                                               # 25
        ('Less: TDS / TCS', f'=SUM(E{t0 + 1}:E{t1})', ''),                                                                        # 26
        ('Tax payable / (refundable) rounded off u/s 288B', '=ROUND((B25-B26)/10,0)*10', 't'),                                     # 27
    ]
    for i, (lab, f, st) in enumerate(comp, 4):
        put(co, i, 1, lab, bold=st in ('h', 't'), fill=SEC if st == 'h' else (TOT if st == 't' else None))
        put(co, i, 2, f if f else '', fmt=INR, bold=st == 't', fill=SEC if st == 'h' else (TOT if st == 't' else None), font=LF if f and '!' in f else NF)
    # ------------------------------------------------------------------ Form 3CB / 3CD / annexures
    cb = wb.create_sheet('Form 3CB'); title(cb, 'Form No. 3CB [See rule 6G(1)(b)] - draft'); cb.column_dimensions['A'].width = 8; cb.column_dimensions['B'].width = 22; cb.column_dimensions['C'].width = 110
    paras, obs = nce.form3cb(res, d, fs, info); r = 4
    for p_ in paras:
        put(cb, r, 3, p_, wrap=True, border=False); cb.row_dimensions[r].height = 15 * (1 + len(p_) // 120); r += 1
    r += 1; hdr(cb, r, ['S.No.', 'Qualification type', 'Observations / qualifications']); r += 1
    for i, (tq, o) in enumerate(obs, 1):
        put(cb, r, 1, i); put(cb, r, 2, tq); put(cb, r, 3, o, wrap=True); cb.row_dimensions[r].height = 15 * (1 + len(o) // 110); r += 1
    cd = wb.create_sheet('Form 3CD'); title(cd, 'Form No. 3CD [See rule 6G(2)] - clauses 1 to 44 (draft)')
    hdr(cd, 4, ['Clause', 'Particulars', 'Reply'], [10, 60, 80]); r = 5
    comp_py = nce.computation(res, d, fs, info, inputs)
    for c, p_, rep in nce.form3cd(res, d, fs, info, inputs, comp_py):
        sec = c in ('Part A', 'Part B')
        put(cd, r, 1, c, bold=sec, fill=SEC if sec else None); put(cd, r, 2, p_, wrap=True, fill=SEC if sec else None); put(cd, r, 3, rep, wrap=True, fill=SEC if sec else None)
        if not sec: cd.row_dimensions[r].height = 13 * max(1, max(len(p_) // 60, len(str(rep)) // 80) + 1)
        r += 1
    cd.freeze_panes = 'A5'
    an = nce.annexures(res, d, fs, info, inputs)
    aa = wb.create_sheet('Annex A'); title(aa, 'Annexure "A" - clause 11: books of account'); aa.column_dimensions['A'].width = 100
    for i, t in enumerate([f'(A) Books prescribed u/s 44AA: {an["A"]["prescribed"]}', f'(B) Books maintained at {an["A"]["address"]}:']
                          + [f'    {j}. {b}' for j, b in enumerate(an['A']['books'], 1)] + ['(C) Books and documents examined: same as (B)'], 4):
        put(aa, i, 1, t, border=False)
    ab = wb.create_sheet('Annex B-C'); title(ab, 'Annexure "B" - clause 31(a) loans taken; Annexure "C" - clause 31(c) repayments (inputs)')
    hdr(ab, 4, ['Name', 'Address', 'PAN', 'Amount', 'Squared up', 'Maximum outstanding', 'Mode'], [24, 34, 14, 16, 11, 18, 16]); r = 5
    for x in (an['B'] or [{}]):
        for j, k in enumerate(['name', 'address', 'pan', 'amount', 'squared_up', 'max_outstanding', 'mode'], 1): put(ab, r, j, x.get(k, '') if x else '', font=IF_, fmt=INR if j in (4, 6) else None, fill=YEL)
        r += 1
    r += 1; put(ab, r, 1, 'Annexure "C"', bold=True, border=False); r += 1
    hdr(ab, r, ['Name', 'Address', 'PAN', 'Amount repaid', 'Maximum outstanding', 'Mode']); r += 1
    for x in (an['C'] or [{}]):
        for j, k in enumerate(['name', 'address', 'pan', 'amount', 'max_outstanding', 'mode'], 1): put(ab, r, j, x.get(k, '') if x else '', font=IF_, fmt=INR if j in (4, 5) else None, fill=YEL)
        r += 1
    ad = wb.create_sheet('Annex D'); title(ad, 'Annexure "D" - clause 40: turnover, gross profit etc. (formulas)')
    hdr(ad, 4, ['Particulars', 'Previous year (Rs)', '%', 'Preceding previous year (Rs)', '%'], [44, 20, 10, 24, 10])
    py = inputs.prev_year or {}
    D = [('Total turnover of the assessee', f"='Profit & Loss'!$D${prow['12']}", None, py.get('turnover', 0)),
         ('Gross profit / turnover', f"='Profit & Loss'!$D${prow['12']}-'Profit & Loss'!$D${prow['14']}-'Profit & Loss'!$D${prow['15']}", True, py.get('gp', 0)),
         ('Net profit / turnover', f'={PROFIT_RS}', True, py.get('np', 0)),
         ('Stock-in-trade / turnover', f'={CLOSE}', True, py.get('stock', 0)),
         ('Material consumed / finished goods produced', 0, True, 0)]
    for i, (lab, f, pct, pyv) in enumerate(D, 5):
        put(ad, i, 1, lab); put(ad, i, 2, f, fmt=INR, font=LF if isinstance(f, str) else NF); put(ad, i, 4, pyv, font=IF_, fmt=INR, fill=YEL)
        put(ad, i, 3, f'=IF($B$5=0,0,B{i}/$B$5*100)' if pct else '', fmt=PCT); put(ad, i, 5, f'=IF($D$5=0,0,D{i}/$D$5*100)' if pct else '', fmt=PCT)
    ae = wb.create_sheet('Annex E'); title(ae, 'Annexure "E" - clause 35(a): quantitative details of shares (numbers)')
    hdr(ae, 4, ['Scrip', 'ISIN', 'Opening', 'Purchases / additions', 'Sales', 'Closing (computed)', 'Closing as per holdings', 'Difference'], [16, 16, 12, 14, 12, 14, 14, 12])
    E = an['E']; tq = res.trading.set_index('symbol').close_qty
    for i, x in enumerate(E.itertuples(), 5):
        put(ae, i, 1, x.Scrip, font=IF_); put(ae, i, 2, x.ISIN, font=IF_)
        for j, v in ((3, x._3), (4, x._4), (5, x._5)): put(ae, i, j, float(v), font=IF_, fmt=QTY)
        put(ae, i, 6, f'=C{i}+D{i}-E{i}', fmt=QTY); put(ae, i, 7, float(tq.get(x.Scrip, x._6)), font=IF_, fmt=QTY); put(ae, i, 8, f'=F{i}-G{i}', fmt=QTY)
    ee = 4 + max(len(E), 1); put(ae, ee + 1, 1, 'Total', bold=True); put(ae, ee + 1, 8, f'=SUMPRODUCT(ABS(H5:H{ee}))', fmt=QTY, bold=True, fill=TOT)
    # ------------------------------------------------------------------ Check
    ck = wb.create_sheet('Check'); title(ck, 'Control checks (formulas)')
    hdr(ck, 4, ['Check', 'Value', 'Status'], [60, 20, 12])
    checks = [('Balance Sheet difference', f'={BSDIFF}', '=IF(ABS(B5)<0.5,"PASS","FAIL")'),
              ('Trial balance total (debit + credit, should be nil)', f'=ROUND(TB!$E${tr},2)', '=IF(ABS(B6)<1,"PASS","REVIEW")'),
              ('Closing stock (Inventory) = Note 8', f'=ROUND({CLOSE}-{T("8")},2)', '=IF(ABS(B7)<0.5,"PASS","FAIL")'),
              ('Net profit vs TradeBooks engine (data)', f'=ROUND({PROFIT_RS}-{round(fs.profit, 2)},2)', '=IF(ABS(B8)<1,"PASS","REVIEW")'),
              ('Quantity reconciliation (Annex E)', f"='Annex E'!H{ee + 1}", '=IF(ABS(B9)<0.001,"PASS","REVIEW")')]
    for i, (lab, f, st) in enumerate(checks, 5):
        put(ck, i, 1, lab); put(ck, i, 2, f, fmt=INR); put(ck, i, 3, st, bold=True)
    ck.conditional_formatting.add('C5:C9', CellIsRule(operator='equal', formula=['"PASS"'], fill=PatternFill('solid', fgColor='E2EFDA')))
    ck.conditional_formatting.add('C5:C9', CellIsRule(operator='notEqual', formula=['"PASS"'], fill=PatternFill('solid', fgColor='FCE4D6')))
    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
        ws.page_setup.orientation = 'portrait'; ws.page_setup.fitToWidth = 1; ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.page_setup.fitToHeight = 0
        ws.oddFooter.center.text = '&8Page &P of &N'; ws.oddHeader.center.text = f'&8&B{(info.firm_name or "").upper()}  &B{s.entity_name}'
    wb.save(path)
    return path
