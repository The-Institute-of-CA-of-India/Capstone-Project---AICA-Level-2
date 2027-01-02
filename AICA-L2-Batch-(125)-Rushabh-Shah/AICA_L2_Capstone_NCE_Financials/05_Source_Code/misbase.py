"""Financial statements in PDF."""
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
from heads import *
from core import money, fa_grouped, borrow_split, BORROWINGS, totals_only, capital_lines, trial_balance

F, FB, FI = 'Helvetica', 'Helvetica-Bold', 'Helvetica-Oblique'
NAVY, BLUE = colors.HexColor('#0B2545'), colors.HexColor('#1F6FB2')
TINT, SOFT, RULE = colors.HexColor('#EEF4FA'), colors.HexColor('#F6F8FA'), colors.HexColor('#C9D3DF')
TX = ParagraphStyle('tx', fontName=F, fontSize=11, leading=15.5, textColor=colors.HexColor('#1A1A1A'))
SM = ParagraphStyle('sm', parent=TX, fontSize=10.5, leading=13.5)
SMB = ParagraphStyle('smb', parent=SM, fontName=FB, textColor=NAVY, fontSize=11.5, leading=15)
def P(t, s=TX): return Paragraph(escape(str(t)), s)
W = 178*mm

def heading(cl, title):
    return [P(title, ParagraphStyle('t', parent=TX, fontName=FB, fontSize=15, leading=19, textColor=NAVY)),
            P('All amounts in Rupees', ParagraphStyle('a', parent=TX, fontSize=9.5, textColor=colors.HexColor('#5A6B80'))), Spacer(1, 9)]

def table(rows, widths, bold=(), left=1, small=False, shade=True):
    size = 9.5 if small else 10.5
    st_ = ParagraphStyle('x', parent=SM, fontSize=size, leading=size+2.5)
    sb = ParagraphStyle('y', parent=st_, fontName=FB)
    hl = ParagraphStyle('hl', parent=sb, textColor=colors.white, fontSize=min(size, 10))
    hr = ParagraphStyle('hr', parent=hl, alignment=2)
    data = []
    for i, r in enumerate(rows):
        row = []
        for j, c in enumerate(r):
            if i == 0: row.append(P(c, hl if j < left else hr))
            elif j < left: row.append(P(c, sb if i in bold else st_))
            else: row.append(c)
        data.append(row)
    style = [('FONTNAME', (0,0), (-1,-1), F), ('FONTSIZE', (0,0), (-1,-1), size), ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
             ('ALIGN', (left,0), (-1,-1), 'RIGHT'), ('BACKGROUND', (0,0), (-1,0), NAVY),
             ('LINEBELOW', (0,1), (-1,-1), 0.25, RULE), ('LINEBELOW', (0,-1), (-1,-1), 1.2, NAVY),
             ('TOPPADDING', (0,0), (-1,-1), 3), ('BOTTOMPADDING', (0,0), (-1,-1), 3.5),
             ('LEFTPADDING', (0,0), (-1,-1), 5), ('RIGHTPADDING', (0,0), (-1,-1), 5)]
    if shade and len(widths) > 2:
        cur = len(widths) - 2
        if cur >= left: style.append(('BACKGROUND', (cur,1), (cur,-1), TINT))
    for i in bold: style += [('FONTNAME', (0,i), (-1,i), FB), ('LINEABOVE', (left,i), (-1,i), 0.8, NAVY)]
    t = Table(data, colWidths=widths, repeatRows=1); t.setStyle(TableStyle(style)); return t

def signatures(cl):
    left = ['For ' + (cl.get('firm') or ''), 'Chartered Accountants', 'FRN:', '', '', cl.get('preparer',''), 'Membership No.:', 'UDIN:']
    role = {'Partnership Firm': 'Partners', 'Trust': 'Trustees', 'HUF': 'Karta', 'AOP / BOI': 'Members'}.get(cl['type'], 'Proprietor')
    right = ['For ' + cl['name'], '', '', '', '', role, '', '']
    rows = [[P(a, SM), P(b, SM)] for a, b in zip(left, right)] + [[P(f"Place: {cl.get('place','')}", SM), ''], [P(f"Date: {cl.get('date','')}", SM), '']]
    return KeepTogether([Spacer(1, 22), Table(rows, colWidths=[100*mm, 78*mm], style=[('TOPPADDING',(0,0),(-1,-1),1), ('BOTTOMPADDING',(0,0),(-1,-1),1)])])

def page_cover(c, cl, y, title, sub):
    w, h = A4; c.saveState()
    c.setFillColor(NAVY); c.rect(0, h*0.52, w, h*0.48, stroke=0, fill=1)
    c.setFillColor(BLUE); c.rect(0, h*0.52 - 3*mm, w, 3*mm, stroke=0, fill=1)
    def fit(t, x, yy, size, font=F):
        while c.stringWidth(t, font, size) > w - x - 16*mm and size > 8: size -= 1
        c.setFont(font, size); c.drawString(x, yy, t)
    c.setFillColor(colors.white)
    fit(cl['name'], 22*mm, h*0.76, 28, FB)
    fit(title, 22*mm, h*0.685, 17)
    fit(sub, 22*mm, h*0.65, 13)
    fit(f'Financial Year {y}-{str(y+1)[2:]}', 22*mm, h*0.57, 12)
    c.setFillColor(NAVY); fit(cl.get('firm',''), 22*mm, h*0.20, 15, FB)
    c.setFillColor(colors.HexColor('#4A5A70')); fit('Chartered Accountants', 22*mm, h*0.172, 11); fit(cl.get('place',''), 22*mm, h*0.148, 11)
    c.restoreState()

def page_frame(c, doc, cl, label):
    w, h = A4; c.saveState()
    c.setFont(FB, 9.5); c.setFillColor(NAVY); c.drawString(16*mm, h - 11*mm, cl['name'][:70])
    c.setFont(F, 9); c.setFillColor(colors.HexColor('#5A6B80')); c.drawRightString(w - 16*mm, h - 11*mm, label)
    c.setStrokeColor(NAVY); c.setLineWidth(1); c.line(16*mm, h - 13*mm, w - 16*mm, h - 13*mm)
    c.setStrokeColor(RULE); c.setLineWidth(0.5); c.line(16*mm, 13*mm, w - 16*mm, 13*mm)
    c.drawString(16*mm, 8.5*mm, cl.get('firm', '')); c.drawRightString(w - 16*mm, 8.5*mm, f'Page {doc.page}')
    c.restoreState()

def ratios(m):
    L = m['lines']; g = lambda *k: sum(L.get(x, 0) for x in k)
    rev = g('Revenue from operations')
    ca = g('Current investments','Inventories','Trade receivables','Cash and bank balances','Short-term loans and advances','Other current assets')
    cl = g('Short-term borrowings','Trade payables','Other current liabilities','Short-term provisions')
    buy = g('Cost of materials / purchases'); cogs = g('Cost of materials / purchases','Changes in inventories','Direct expenses')
    debt = g('Long-term borrowings','Short-term borrowings'); own = g("Owners' capital account", 'Reserves and surplus')
    f = lambda a, b, pct=False: ('-' if not b else f"{a/b*100:.2f}%" if pct else f"{a/b:.2f}")
    ebit = m['pbt'] + g('Finance costs')
    return [('Current ratio', f(ca, cl)), ('Quick ratio', f(ca - g('Inventories'), cl)), ('Debt-equity ratio', f(debt, own)),
            ('Gross profit ratio', f(rev - cogs, rev, True)), ('Net profit ratio', f(m['profit'], rev, True)),
            ('Return on capital employed', f(ebit, own + debt, True)), ('Interest coverage (times)', f(ebit, g('Finance costs'))),
            ('Stock turnover (times)', f(cogs, g('Inventories'))),
            ('Debtors collection period (days)', f"{g('Trade receivables')/rev*365:.0f}" if rev else '-'),
            ('Creditors payment period (days)', f"{g('Trade payables')/buy*365:.0f}" if buy else '-')]

def analysis(m, py):
    """Comparative figures: (particular, current, previous)."""
    def vals(x):
        L = x['lines']; g = lambda *k: sum(L.get(i, 0) for i in k)
        rev = g('Revenue from operations'); gp = rev - g('Cost of materials / purchases','Changes in inventories','Direct expenses')
        return [('Revenue from operations', rev), ('Gross profit', gp), ('Employee cost', g('Employee benefits expense')), ('Finance costs', g('Finance costs')),
                ('Other expenses', g('Other expenses')), ('Net profit', x['profit']), ("Owners' funds", g("Owners' capital account",'Reserves and surplus')),
                ('Total borrowings', g('Long-term borrowings','Short-term borrowings')), ('Trade receivables', g('Trade receivables')),
                ('Trade payables', g('Trade payables')), ('Inventories', g('Inventories')), ('Cash and bank balances', g('Cash and bank balances'))]
    a = vals(m); b = vals(py) if py else [(n, None) for n, _ in a]
    return [(n, v, w) for (n, v), (_, w) in zip(a, b)]

def export(path, m, py, cfg, data):
    cl = cfg['client']; y = int(cl['fy'][:4]); trust = cl['type'] == 'Trust'
    cur, prv = f'31.03.{y+1}', f'31.03.{y}'
    cover = lambda c, doc: page_cover(c, cl, y, 'Financial Statements', f'For the year ended 31st March {y+1}')
    frame = lambda c, doc: page_frame(c, doc, cl, f'Financial statements for the year ended 31st March {y+1}')
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=16*mm, rightMargin=16*mm, topMargin=19*mm, bottomMargin=18*mm,
                            title=f"Financial statements - {cl['name']}", author=cl.get('preparer',''))
    order = [l for l in L_ORDER + A_ORDER + INCOME_LINES + EXPENSE_LINES + APPROP_LINES + TAX_LINES if m['notes'].get(l) or (py and py['notes'].get(l))]
    no = {l: i for i, l in enumerate(order, 1)}
    wid = [98*mm, 14*mm] + ([33*mm]*2 if py else [66*mm])
    val = lambda x, l: x['lines'].get(l, 0)
    def row(label, note, a, b): return [label, note, money(a)] + ([money(b)] if py else [])
    def head(word): return ['Particulars', 'Note', f'{word} {cur}'] + ([f'{word} {prv}'] if py else [])
    story = [Spacer(1, 1), PageBreak()]
    # Balance Sheet
    story += heading(cl, f'Balance Sheet as at 31st March {y+1}')
    rows, bold = [head('As at')], []
    for section, blocks in BS_LAYOUT:
        bold.append(len(rows)); rows.append([section, '', ''] + ([''] if py else []))
        tot = [0, 0]
        for title, ls in blocks:
            rows.append([title, '', ''] + ([''] if py else []))
            for l in ls:
                if l in no:
                    a, b = val(m, l), val(py, l) if py else 0; tot[0] += a; tot[1] += b
                    if l in BORROWINGS:
                        rows.append(['\xa0'*5 + l, str(no[l]), ''] + ([''] if py else []))
                        sa, sb_ = borrow_split(m, l), borrow_split(py, l) if py else {}
                        for k in sa:
                            if sa[k] or sb_.get(k): rows.append(row('\xa0'*10 + k, '', sa[k], sb_.get(k, 0)))
                    else: rows.append(row('\xa0'*5 + l, str(no[l]), a, b))
        bold.append(len(rows)); rows.append(row('TOTAL', '', *tot))
    story += [table(rows, wid, bold), signatures(cl), PageBreak()]
    # Profit and Loss
    story += heading(cl, f"{'Income and Expenditure Account' if trust else 'Statement of Profit and Loss'} for the year ended 31st March {y+1}")
    rows, bold = [head('Year ended')], []
    def blk(title, ls, total, k):
        bold.append(len(rows)); rows.append([title, '', ''] + ([''] if py else []))
        for l in ls:
            if l in no: rows.append(row('\xa0'*5 + l, str(no[l]), val(m, l), val(py, l) if py else 0))
        bold.append(len(rows)); rows.append(row(total, '', m[k], py[k] if py else 0))
    blk('Income', INCOME_LINES, 'Total income', 'income'); blk('Expenses', EXPENSE_LINES, 'Total expenses', 'expense')
    if any(l in no for l in APPROP_LINES):
        bold.append(len(rows)); rows.append(row("Profit before partners' appropriations", '', m['pbo'], py['pbo'] if py else 0))
        blk('Appropriations to partners', APPROP_LINES, 'Total appropriations', 'approp')
    bold.append(len(rows)); rows.append(row('Profit / (surplus) before tax', '', m['pbt'], py['pbt'] if py else 0))
    blk('Tax expense', TAX_LINES, 'Total tax', 'tax')
    bold.append(len(rows)); rows.append(row('Net profit / (surplus) for the year', '', m['profit'], py['profit'] if py else 0))
    story += [table(rows, wid, bold), signatures(cl), PageBreak()]
    # Notes
    story += heading(cl, f'Notes forming part of the financial statements for the year ended 31st March {y+1}')
    nw = [112*mm] + ([33*mm]*2 if py else [66*mm])
    for l in order:
        if l == "Owners' capital account" and totals_only(cfg):
            rows = [[f"Note {no[l]}: Owners' capital account", f'Year ended {cur}'] + ([f'Year ended {prv}'] if py else [])]
            rows += [[n, money(a)] + ([('-' if b is None else money(b))] if py else []) for n, a, b, _ in capital_lines(m, py)]
            story += [KeepTogether(table(rows, nw, bold=[len(rows)-1])), Spacer(1, 11)]
            continue
        if l == "Owners' capital account":
            cap = m['capital']
            rows = [['Owner / Partner', 'Opening', 'Additions', 'Withdrawals', 'Profit / (Loss)', 'Closing']]
            rows += [[x['name']] + [money(x[k]) for k in ('opening','add','wd','share','closing')] for x in cap]
            rows.append(['Total'] + [money(sum(x[k] for x in cap)) for k in ('opening','add','wd','share','closing')])
            block = [P(f"Note {no[l]}: Owners' capital account for the year ended 31st March {y+1}", SMB), Spacer(1, 2),
                     table(rows, [48*mm] + [26*mm]*5, bold=[len(rows)-1], small=True)]
            if py: block += [P(f"Total as at {prv}: Rs. {money(val(py, l))}", SM)]
            if not all(x['gross'] for x in cap): block += [P('Additions and withdrawals are shown net where voucher-wise details were not available.', SM)]
            story += [KeepTogether(block), Spacer(1, 9)]
            continue
        a_, b_ = {}, {}
        for n, a, _ in m['notes'].get(l, []): a_[n] = a_.get(n, 0) + a
        for n, a, _ in (py['notes'].get(l, []) if py else []): b_[n] = b_.get(n, 0) + a
        word = 'As at' if l in L_ORDER + A_ORDER else 'Year ended'
        rows = [[f'Note {no[l]}: {l}', f'{word} {cur}'] + ([f'{word} {prv}'] if py else [])]
        if l in BORROWINGS:
            subs_ = []
            for sec, unsec in (('Secured loans', False), ('Unsecured loans', True)):
                pick = lambda x: {n: sum(a for n2, a, c2 in x['notes'].get(l, []) if n2 == n and c2.startswith('UL_') == unsec)
                                  for n, _, c in x['notes'].get(l, []) if c.startswith('UL_') == unsec}
                p, q = pick(m), pick(py) if py else {}
                if not (p or q): continue
                subs_.append(len(rows)); rows.append([sec, ''] + ([''] if py else []))
                for n in list(p) + [x for x in q if x not in p]:
                    rows.append(['\xa0'*5 + n, money(p.get(n, 0))] + ([money(q.get(n, 0))] if py else []))
                subs_.append(len(rows)); rows.append([f'Total {sec.lower()}', money(sum(p.values()))] + ([money(sum(q.values()))] if py else []))
            rows.append(['Total', money(val(m, l))] + ([money(val(py, l))] if py else []))
            story += [KeepTogether(table(rows, nw, bold=subs_ + [len(rows)-1])), Spacer(1, 9)]
            continue
        for n in list(a_) + [x for x in b_ if x not in a_]:
            rows.append([n, money(a_.get(n, 0))] + ([money(b_.get(n, 0))] if py else []))
        rows.append(['Total', money(sum(a_.values()))] + ([money(sum(b_.values()))] if py else []))
        t = table(rows, nw, bold=[len(rows)-1])
        story += [KeepTogether(t) if len(rows) < 25 else t, Spacer(1, 9)]
    # Fixed assets
    book = fa_grouped(m, cfg)
    if book:
        rows = [['Asset', f'Opening 01.04.{y}', 'Additions', 'Deductions', 'Depreciation', f'Closing {cur}']]
        rows += [[x['name']] + [money(x[k]) for k in ('opening','add','sale','dep','closing')] for x in book]
        rows.append(['Total'] + [money(sum(x[k] for x in book)) for k in ('opening','add','sale','dep','closing')])
        story += [KeepTogether([P(f'Property, plant and equipment for the year ended 31st March {y+1}', SMB), Spacer(1, 2), table(rows, [48*mm] + [26*mm]*5, bold=[len(rows)-1], small=True)]), Spacer(1, 9)]
    grouped = dict(m['grouped'])
    for n, parts in (py['grouped'] if py else {}).items(): grouped.setdefault(n, {})
    if grouped:
        rows, bold = [['Shown in the accounts as / ledger grouped in it', cur] + ([prv] if py else [])], []
        for name in grouped:
            a_, b_ = m['grouped'].get(name, {}), py['grouped'].get(name, {}) if py else {}
            bold.append(len(rows)); rows.append([name, money(sum(a_.values()))] + ([money(sum(b_.values()))] if py else []))
            for n in list(a_) + [x for x in b_ if x not in a_]:
                rows.append(['\xa0'*5 + n, money(a_.get(n, 0))] + ([money(b_.get(n, 0))] if py else []))
        story += [P(f'Details of grouped ledgers for the year ended 31st March {y+1}', SMB), Spacer(1, 2), table(rows, nw, bold=bold), Spacer(1, 9)]
    msme = [x for x in cfg.get('msme', []) if x.get('name')]
    if msme:
        rows = [['Micro and small suppliers', 'Category', f'Outstanding {cur}', 'Beyond time limit']]
        rows += [[x['name'], x.get('category',''), money(float(x.get('outstanding') or 0)), money(float(x.get('overdue') or 0))] for x in msme]
        story += [KeepTogether(table(rows, [86*mm, 26*mm, 33*mm, 33*mm], left=2))]
    # Policies
    story += [PageBreak()] + heading(cl, f'Significant accounting policies for the year ended 31st March {y+1}')
    for i, (a_, b_) in enumerate([('Basis of preparation', 'The financial statements are prepared under the historical cost convention on the accrual basis, applying the accounting standards to the extent applicable to the entity.'),
        ('Use of estimates', 'Preparation requires estimates and assumptions. Differences from actual results are recognised when known.'),
        ('Property, plant and equipment', 'Stated at cost less accumulated depreciation.'),
        ('Inventories', 'Valued at the lower of cost and net realisable value, as certified by the management.'),
        ('Revenue recognition', 'Sale of goods is recognised on transfer of significant risks and rewards, and services as rendered. Amounts exclude GST.'),
        ('Taxes on income', 'Current tax is provided under the applicable income-tax law. Deferred tax is recognised where applicable.'),
        ('Provisions and contingencies', 'Provisions are made for present obligations that can be reliably estimated. Contingent liabilities are disclosed and not provided.')], 1):
        story += [P(f'{i}. {a_}', ParagraphStyle('p', parent=TX, fontName=FB)), P(b_), Spacer(1, 6)]
    # Ratio and comparative analysis
    story += [PageBreak()] + heading(cl, f'Ratio and comparative analysis for the year ended 31st March {y+1}')
    pr = dict(ratios(py)) if py else {}
    rows = [['Ratio', f'FY {y}-{str(y+1)[2:]}'] + ([f'FY {y-1}-{str(y)[2:]}'] if py else [])]
    rows += [[n, v] + ([pr[n]] if py else []) for n, v in ratios(m)]
    story += [table(rows, [112*mm] + ([33*mm]*2 if py else [66*mm])), Spacer(1, 14)]
    if py:
        rows = [['Particulars', cur, prv, 'Change', 'Change %']]
        for n, a, b in analysis(m, py):
            rows.append([n, money(a), money(b), money(a - b), f'{(a-b)/abs(b)*100:+.1f}%' if b else '-'])
        story += [table(rows, [55*mm, 32*mm, 32*mm, 31*mm, 28*mm])]
    else:
        rows = [['Particulars', cur]] + [[n, money(a)] for n, a, _ in analysis(m, None)]
        story += [table(rows, [112*mm, 66*mm]), Spacer(1, 6), P('Previous year figures were not loaded, so no comparison is shown.', SM)]
    # Trial balance
    tb = trial_balance(data, cfg, m, py)
    story += [PageBreak()] + heading(cl, f'Trial balance as at 31st March {y+1}' + (f' and 31st March {y}' if py else ''))
    n = 4 if py else 2
    rows, bold = [['Ledger', f'Debit {cur}', f'Credit {cur}', f'Debit {prv}', f'Credit {prv}'][:n+1]], []
    amt = lambda v: money(v) if v else '-'
    for g in tb['groups']:
        bold.append(len(rows)); rows.append([g['line']] + ['']*n)
        for it in g['rows']: rows.append(['\xa0'*4 + it['name']] + [amt(v) for v in it['v'][:n]])
    bold.append(len(rows)); rows.append(['TOTAL'] + [money(v) for v in tb['total'][:n]])
    story += [table(rows, [66*mm] + [28*mm]*4 if py else [112*mm, 33*mm, 33*mm], bold, small=True, shade=False)]
    doc.build(story, onFirstPage=cover, onLaterPages=frame)
