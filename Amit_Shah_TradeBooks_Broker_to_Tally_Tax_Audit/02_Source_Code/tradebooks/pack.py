"""Financial statements and tax audit pack: one content model rendered to Word and PDF.

Block types:
  ('part', title)                       new page, bookmark, part title
  ('entity', [lines])                   centred entity block (name bold)
  ('h', text) ('h2', text) ('p', text) ('small', text)
  ('table', cols, rows, styles)         cols = [(header, width_fraction, 'L'/'R'/'C')], styles per row: None/'bold'/'total'/'section'/'sub'
  ('sign', left_lines, right_lines)
  ('cover', dict)
  ('break',)
"""
from __future__ import annotations
from pathlib import Path
from . import nce
from .reports import fmt_inr, UNITS

def U(x, unit):
    if x is None: return ''
    f = UNITS.get(unit, UNITS['RUPEES'])[0]
    v = float(x) / f
    return '' if abs(v) < 0.005 else fmt_inr(v)

def unit_word(unit):
    return {'RUPEES': 'in rupees', 'LAKHS': 'in rupees lakhs', 'CRORES': 'in rupees crores'}.get(unit, 'in rupees')

def entity_lines(res, d, info, title):
    s = res.settings
    return [f'{s.entity_name.upper()} (F.Y. {d.fy_start[:4]}-{d.fy_end[:4]})', info.assessee_address or '', title]

def sign_block(res, info, even_date=True):
    s = res.settings
    left = (['As per our report of even date'] if even_date else []) + [
        f'For {info.firm_name or "[CA firm name]"}', 'Chartered Accountants', f'(FRN: {info.firm_frn or "[FRN]"})', '', '',
        f'{(info.partner or "[Partner name]").upper()}', 'Partner', f'Membership No.: {info.membership_no or "[M.No.]"}',
        f'UDIN: {info.udin}', f'Place: {info.place}', f'Date: {info.report_date}']
    role = 'Karta' if s.entity_type == 'HUF' else ('Proprietor' if s.entity_type == 'Individual' else 'Authorised signatory')
    right = [f'For {s.entity_name.upper()}', '', '', '', '', f'({s.entity_name.upper()})', role]
    return ('sign', left, right)

# --------------------------------------------------------------------------- financial statements
def fs_blocks(res, d, fs: nce.FS, info: nce.AuditInfo, unit='RUPEES', with_parts=True):
    B = []; s = res.settings; end_txt = nce.nice_date(d.fy_end); nm = nce.note_map(fs, info)
    amt_h = f'As at {end_txt}'
    cols = [('Particulars', 0.64, 'L'), ('Note No.', 0.12, 'C'), (amt_h, 0.24, 'R')]
    # Balance sheet
    if with_parts: B.append(('part', 'Balance Sheet'))
    B.append(('entity', entity_lines(res, d, info, f'Balance Sheet as at {end_txt} ({unit_word(unit)})')))
    rows, sty = [], []
    for lab, note, amt, st in fs.bs:
        rows.append([lab, nm.get(note, note) if (amt is not None and abs(amt) > 0.004) else '', U(amt, unit) if amt is not None else ''])
        sty.append({'section': 'section', 'sub': 'sub', 'total': 'total', 'subtotal': 'bold'}.get(st))
    B.append(('table', cols, rows, sty))
    B.append(('small', 'Brief about the entity - Note 1. Significant accounting policies and notes to the accounts - Note 2. '
                        'The accompanying notes are an integral part of the financial statements.'))
    B.append(sign_block(res, info))
    # Profit and loss
    if with_parts: B.append(('part', 'Statement of Profit and Loss'))
    else: B.append(('break',))
    B.append(('entity', entity_lines(res, d, info, f'Statement of Profit and Loss for the year ended {end_txt} ({unit_word(unit)})')))
    cols2 = [('Particulars', 0.64, 'L'), ('Note No.', 0.12, 'C'), (f'Year ended {end_txt}', 0.24, 'R')]
    rows, sty = [], []
    for lab, note, amt, st in fs.pl:
        rows.append([lab, nm.get(note, note) if (amt is not None and abs(amt) > 0.004) else '', U(amt, unit) if amt is not None else '']); sty.append({'sub': 'sub', 'total': 'total', 'subtotal': 'bold'}.get(st))
    B.append(('table', cols2, rows, sty))
    B.append(('small', 'The accompanying notes are an integral part of the financial statements.'))
    B.append(sign_block(res, info))
    # Notes
    if with_parts: B.append(('part', 'Notes to the financial statements'))
    else: B.append(('break',))
    B.append(('entity', entity_lines(res, d, info, f'Notes forming part of the financial statements ({unit_word(unit)})')))
    B.append(('h', 'Note No. 1  Brief about the entity'))
    B.append(('p', info.brief or nce.default_brief(res, d, fs, info)))
    pa, nb = nce.policies(res, d, fs, info)
    B.append(('h', 'Note No. 2  Significant accounting policies and notes to the accounts'))
    B.append(('h2', 'A. Significant accounting policies'))
    for i, t in enumerate(pa, 1): B.append(('p', f'{i}. {t}'))
    B.append(('h2', 'B. Notes to accounts'))
    for i, t in enumerate(nb, 1): B.append(('p', f'{i}. {t}'))
    # Note 3 capital account (T format)
    B.append(('h', f"Note No. {nm['3']}  Owners' capital account"))
    to = [(l, a) for l, a, sd in fs.capital if sd == 'To']; by = [(l, a) for l, a, sd in fs.capital if sd == 'By']
    if fs.capital_close >= 0: cf_side, cf = to, ('Balance carried forward', fs.capital_close)
    else: cf_side, cf = by, ('Balance carried forward (debit)', -fs.capital_close)
    n = max(len(to), len(by)) + (1 if len(cf_side) >= max(len(to), len(by)) else 0)
    while len(cf_side) < n - 1: cf_side.append(('', None))
    cf_side.append(cf)
    while len(to) < n: to.append(('', None))
    while len(by) < n: by.append(('', None))
    rows = [[('To ' + a[0]) if a[0] else '', U(a[1], unit), ('By ' + b[0]) if b[0] else '', U(b[1], unit)] for a, b in zip(to, by)]
    to = [x for x in to if x[1] is not None]; by = [x for x in by if x[1] is not None]
    tot = sum(a for _, a in to)
    rows.append(['Total', U(tot, unit), 'Total', U(sum(a for _, a in by), unit)])
    B.append(('table', [('Particulars', 0.33, 'L'), ('Amount', 0.17, 'R'), ('Particulars', 0.33, 'L'), ('Amount', 0.17, 'R')], rows, [None] * (len(rows) - 1) + ['total']))
    simple = {'4': 'Loans and advances from related / other parties (unsecured)', '4A': 'Short-term borrowings', '5': 'Other payables',
              '5A': 'Trade payables - others', '6': 'Property, plant and equipment', '6A': 'Non-current investments',
              '7': 'Loans and advances - unsecured, considered good (party-wise)', '9': 'Unsecured, considered good - balance with stock broker (party-wise)',
              '10': 'Cash and bank balances', '11': 'Other current assets', '12': 'Revenue from operations', '13': 'Other income',
              '14': 'Purchase of stock-in-trade', '16': 'Employee benefit expenses', '17': 'Depreciation and amortisation', '19': 'Finance costs',
              '18': 'Other expenses', '18(a)': 'Transaction charges as per contract notes', '18(b)': 'Other broker charges as per ledger'}
    order = sorted([c for c in nce.NOTE_ORDER if c != '3'], key=lambda c: nce.AUTO_ORDER.index(nce.SUBS.get(c, c)) + (0.5 if c in nce.SUBS else 0))
    if info.note_mode == 'FIXED': order = ['4', '4A', '5', '5A', '6', '6A', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18', '18(a)', '18(b)', '19']
    for code in order:
        lines = fs.notes.get(code, [])
        if not lines: continue
        bs_note = code in ('4', '4A', '5', '5A', '6', '6A', '7', '8', '9', '10', '11')
        hdr = f'As at {end_txt}' if bs_note else f'Year ended {end_txt}'
        B.append(('h', f'Note No. {nm.get(code, code)}  {nce.NOTE_TITLES[code]}'))
        rows = [[simple.get(code, nce.NOTE_TITLES[code]), '']]; sty = ['sub']
        if code == '15':
            rows = [[l, U(a, unit)] for l, a in lines]; sty = [None, None, 'total']
        else:
            for l, a in lines: rows.append(['   ' + nce.line_label(l, nm), U(a, unit)]); sty.append(None)
            rows.append(['Total', U(fs.totals.get(code, 0), unit)]); sty.append('total')
        B.append(('table', [('Particulars', 0.72, 'L'), (hdr, 0.28, 'R')], rows, sty))
        if code == '8':
            sw = nce.scripwise_stock(res)
            if len(sw):
                B.append(('h2', f"Note No. {nm['8(a)']}  Scrip-wise stock of shares (stock-in-trade)"))
                r8 = [[x.Scrip, x.ISIN, f'{x.Quantity:,.0f}', U(x.Cost, unit), U(x['Market value'], unit), U(x['Carrying value'], unit)] for _, x in sw.iterrows()]
                r8.append(['Total', '', '', U(sw.Cost.sum(), unit), U(sw['Market value'].sum(), unit), U(sw['Carrying value'].sum(), unit)])
                B.append(('table', [('Scrip', 0.18, 'L'), ('ISIN', 0.2, 'L'), ('Quantity', 0.1, 'R'), ('Cost', 0.17, 'R'), ('Market value', 0.17, 'R'),
                                    ('Carrying value', 0.18, 'R')], r8, [None] * (len(r8) - 1) + ['total']))
    # Note 20 additional information
    t = res.turnover
    B.append(('h', f"Note No. {nm['20']}  Additional information"))
    r20 = [['Delivery sales (stock-in-trade)', U(t.get('Delivery sales (stock-in-trade) - sale value', 0), unit)],
           ['Intraday turnover (absolute differences, ICAI Guidance Note)', U(t.get('Intraday turnover used', 0), unit)],
           ['F&O turnover (absolute differences, ICAI Guidance Note)', U(t.get('F&O turnover used', 0), unit)],
           ['Aggregate turnover for section 44AB', U(t.get('Aggregate business turnover for s.44AB', 0), unit)]]
    B.append(('table', [('Turnover', 0.72, 'L'), ('Amount', 0.28, 'R')], r20, [None, None, None, 'total']))
    B.append(('p', 'Quantitative details of shares held as stock-in-trade are given in Annexure "E" to Form 3CD.'))
    B.append(sign_block(res, info))
    return B

# --------------------------------------------------------------------------- tax audit pack
def audit_blocks(res, d, fs, info, inputs, unit='RUPEES'):
    s = res.settings; B = []
    comp = nce.computation(res, d, fs, info, inputs)
    ay = nce.ay_text(d); fy = f'{d.fy_start[:4]}-{d.fy_end[:4]}'
    B.append(('cover', {'firm': info.firm_name or '[CA firm name]', 'frn': info.firm_frn, 'fy': fy, 'ay': ay, 'name': s.entity_name.upper(),
                        'pan': s.pan, 'address': info.firm_address, 'contact': info.firm_contact}))
    # computation
    B.append(('part', 'Computation of total income (draft)'))
    B.append(('entity', [f'NAME OF ASSESSEE: {s.entity_name.upper()}   A.Y. {ay}   PAN: {s.pan}', f'Status: {s.entity_type}   Residential status: {info.residential_status}',
                         f'Computation of total income [as per section {info.regime} (new tax regime)] - DRAFT, to be finalised in Computax']))
    det = [['Name of assessee', s.entity_name], ['PAN', s.pan], ['Status', s.entity_type], ['Address', info.assessee_address],
           ["Father's name", info.father_name], ['Date of birth', info.dob], ['Nature of business', '; '.join(f'{c[2]} ({c[0]})' for c in info.business_codes)],
           ['Method of accounting', info.method], ['Previous year', f'{nce.nice_date(d.fy_start)} to {nce.nice_date(d.fy_end)}']]
    B.append(('table', [('Particulars', 0.35, 'L'), ('Details', 0.65, 'L')], [r for r in det if r[1]], [None] * len([r for r in det if r[1]])))
    rows = []; sty = []
    for lab, amt, st in comp['rows']:
        rows.append([lab, '' if amt is None else fmt_inr(round(amt))]); sty.append({'head': 'sub', 'subtotal': 'bold', 'total': 'total'}.get(st))
    B.append(('table', [('Particulars', 0.72, 'L'), ('Amount (Rs)', 0.28, 'R')], rows, sty))
    if inputs.bf_losses:
        B.append(('h2', 'Statement of business losses brought / carried forward'))
        rb = [[b.get('ay', ''), b.get('nature', ''), fmt_inr(b.get('amount', 0)), fmt_inr(b.get('set_off', 0)), fmt_inr(b.get('carried_forward', 0))] for b in comp['bf_used']]
        B.append(('table', [('Assessment year', 0.18, 'L'), ('Nature', 0.22, 'L'), ('Brought forward', 0.2, 'R'), ('Set off', 0.2, 'R'), ('Carried forward', 0.2, 'R')], rb, [None] * len(rb)))
    if inputs.tds:
        B.append(('h2', 'Details of TDS on non-salary income'))
        rt = [[t.get('deductor', ''), t.get('tan', ''), fmt_inr(t.get('paid', 0)), fmt_inr(t.get('tds', 0))] for t in inputs.tds]
        rt.append(['Total', '', fmt_inr(sum(float(t.get('paid', 0)) for t in inputs.tds)), fmt_inr(comp['tds'])])
        B.append(('table', [('Deductor', 0.4, 'L'), ('TAN', 0.2, 'L'), ('Amount paid / credited', 0.2, 'R'), ('TDS', 0.2, 'R')], rt, [None] * (len(rt) - 1) + ['total']))
    B.append(('small', 'Draft computation for discussion only. Tax as per the new regime u/s 115BAC (slabs for AY 2026-27); surcharge marginal relief, '
                       'interest u/s 234A/B/C and final figures to be verified in the return-filing software.'))
    # Form 3CB
    B.append(('part', 'Form No. 3CB'))
    B.append(('entity', ['FORM NO. 3CB', '[See rule 6G(1)(b)]', 'Audit report under section 44AB of the Income-tax Act, 1961 in the case of a person referred to in clause (b) of sub-rule (1) of rule 6G']))
    paras, obs = nce.form3cb(res, d, fs, info)
    for p_ in paras: B.append(('p', p_))
    ro = [[str(i), t, o] for i, (t, o) in enumerate(obs, 1)] or [['-', '-', 'Nil']]
    B.append(('table', [('S.No.', 0.08, 'C'), ('Qualification type', 0.17, 'L'), ('Observations / qualifications', 0.75, 'L')], ro, [None] * len(ro)))
    B.append(sign_block(res, info, even_date=False)[:2] + ([],))
    # Form 3CD
    B.append(('part', 'Form No. 3CD'))
    B.append(('entity', ['FORM NO. 3CD', '[See rule 6G(2)]', 'Statement of particulars required to be furnished under section 44AB of the Income-tax Act, 1961']))
    rows, sty = [], []
    for c, p_, r in nce.form3cd(res, d, fs, info, inputs, comp):
        if c in ('Part A', 'Part B'): rows.append([c, '', '']); sty.append('section')
        else: rows.append([c, p_, r]); sty.append(None)
    B.append(('table', [('Clause', 0.09, 'L'), ('Particulars', 0.43, 'L'), ('Reply', 0.48, 'L')], rows, sty))
    B.append(sign_block(res, info, even_date=False)[:2] + ([],))
    # Annexures
    an = nce.annexures(res, d, fs, info, inputs)
    B.append(('part', 'Annexures to Form 3CD'))
    B.append(('h', f'{s.entity_name.upper()} - Annexure "A"  (Clause 11)'))
    B.append(('p', f'(A) Books of account prescribed under section 44AA: {an["A"]["prescribed"]}'))
    B.append(('p', f'(B) Books of account maintained at {an["A"]["address"]}: ' + '; '.join(f'{i}. {b}' for i, b in enumerate(an['A']['books'], 1))))
    B.append(('p', '(C) Books of account and relevant documents examined by us: ' + '; '.join(f'{i}. {b}' for i, b in enumerate(an['A']['books'], 1))))
    B.append(('h', 'Annexure "B"  (Clause 31(a)) - loans or deposits taken or accepted exceeding the limit u/s 269SS'))
    if an['B']:
        rb = [[str(x.get('name', '')), str(x.get('address', '')), str(x.get('pan', '')), fmt_inr(x.get('amount', 0)), str(x.get('squared_up', '')),
               fmt_inr(x.get('max_outstanding', 0)), str(x.get('mode', ''))] for x in an['B']]
        B.append(('table', [('Name', 0.16, 'L'), ('Address', 0.2, 'L'), ('PAN', 0.12, 'L'), ('Amount', 0.13, 'R'), ('Squared up', 0.09, 'C'),
                            ('Max. outstanding', 0.15, 'R'), ('Mode', 0.15, 'L')], rb, [None] * len(rb)))
    else:
        B.append(('p', 'Nil'))
    B.append(('h', 'Annexure "C"  (Clause 31(c)) - repayment of loans or deposits exceeding the limit u/s 269T'))
    if an['C']:
        rc = [[str(x.get('name', '')), str(x.get('address', '')), str(x.get('pan', '')), fmt_inr(x.get('amount', 0)), fmt_inr(x.get('max_outstanding', 0)),
               str(x.get('mode', ''))] for x in an['C']]
        B.append(('table', [('Name', 0.18, 'L'), ('Address', 0.22, 'L'), ('PAN', 0.13, 'L'), ('Amount repaid', 0.15, 'R'), ('Max. outstanding', 0.15, 'R'),
                            ('Mode', 0.17, 'L')], rc, [None] * len(rc)))
    else:
        B.append(('p', 'Nil'))
    B.append(('h', 'Annexure "D"  (Clause 40) - turnover, gross profit etc.'))
    rd = []
    for lab, cy, cyp, py, pyp in an['D']:
        rd.append([lab, fmt_inr(cy), '' if cyp is None else f'{cyp:.2f}', fmt_inr(py), '' if pyp is None else f'{pyp:.2f}'])
    B.append(('table', [('Particulars', 0.36, 'L'), ('Previous year (Rs)', 0.2, 'R'), ('%', 0.1, 'R'), ('Preceding previous year (Rs)', 0.24, 'R'), ('%', 0.1, 'R')], rd, [None] * len(rd)))
    B.append(('h', 'Annexure "E"  (Clause 35(a)) - quantitative details of shares held as stock-in-trade (numbers)'))
    E = an['E']
    re_ = [[x.Scrip, x.ISIN, f'{x["Opening (nos)"]:,.0f}', f'{x["Purchases / additions (nos)"]:,.0f}', f'{x["Sales (nos)"]:,.0f}', f'{x["Closing (nos)"]:,.0f}',
            f'{x["Shortage / excess (nos)"]:,.0f}'] for _, x in E.iterrows()]
    B.append(('table', [('Scrip', 0.16, 'L'), ('ISIN', 0.18, 'L'), ('Opening', 0.12, 'R'), ('Purchases', 0.13, 'R'), ('Sales', 0.13, 'R'), ('Closing', 0.13, 'R'),
                        ('Short / excess', 0.15, 'R')], re_, [None] * len(re_)))
    B.append(sign_block(res, info, even_date=False)[:2] + ([],))
    B.extend(fs_blocks(res, d, fs, info, unit))
    return B, comp

# --------------------------------------------------------------------------- Word renderer
def render_docx(blocks, path, res, d, info, letterhead=''):
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.section import WD_SECTION
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    NAVY = RGBColor(0x0C, 0x44, 0x7C)
    if letterhead and Path(letterhead).exists():
        doc = Document(letterhead); body = doc.element.body
        for el in list(body):
            if not el.tag.endswith('sectPr'): body.remove(el)
        own_header = False
    else:
        doc = Document(); own_header = True
    sec = doc.sections[0]; sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(1.8); sec.top_margin = Cm(1.6); sec.bottom_margin = Cm(1.6)
    st = doc.styles['Normal']; st.font.name = 'Arial'; st.font.size = Pt(10)
    st.element.rPr.rFonts.set(qn('w:eastAsia'), 'Arial')
    st.paragraph_format.space_after = Pt(3)
    W = sec.page_width - sec.left_margin - sec.right_margin

    def field(par, code):
        r = par.add_run(); b = OxmlElement('w:fldChar'); b.set(qn('w:fldCharType'), 'begin'); r._r.append(b)
        r2 = par.add_run(); it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = code; r2._r.append(it)
        r3 = par.add_run(); e = OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'), 'end'); r3._r.append(e)
        for x in (r, r2, r3): x.font.size = Pt(8)
    if own_header:
        hp = sec.header.paragraphs[0]; hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = hp.add_run((info.firm_name or 'Chartered Accountants').upper()); r.bold = True; r.font.size = Pt(13); r.font.color.rgb = NAVY
        hp2 = sec.header.add_paragraph(); hp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = hp2.add_run('CHARTERED ACCOUNTANTS' + (f'   |   FRN: {info.firm_frn}' if info.firm_frn else '')); r.font.size = Pt(8); r.bold = True
        if info.firm_address or info.firm_contact:
            hp3 = sec.header.add_paragraph(); hp3.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = hp3.add_run('  |  '.join(x for x in (info.firm_address, info.firm_contact) if x)); r.font.size = Pt(8)
        pPr = (hp3 if (info.firm_address or info.firm_contact) else hp2)._p.get_or_add_pPr(); bdr = OxmlElement('w:pBdr'); bt = OxmlElement('w:bottom')
        for k, v in (('w:val', 'single'), ('w:sz', '8'), ('w:space', '4'), ('w:color', '0C447C')): bt.set(qn(k), v)
        bdr.append(bt); pPr.append(bdr)
    fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run(f'{res.settings.entity_name}  |  F.Y. {d.fy_start[:4]}-{d.fy_end[:4]}  |  Page '); r.font.size = Pt(8)
    field(fp, 'PAGE'); r = fp.add_run(' of '); r.font.size = Pt(8); field(fp, 'NUMPAGES')

    def shade(cell, hexcol):
        tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement('w:shd'); sh.set(qn('w:val'), 'clear'); sh.set(qn('w:color'), 'auto'); sh.set(qn('w:fill'), hexcol); tcPr.append(sh)
    first = True
    for b in blocks:
        k = b[0]
        if k == 'cover':
            c = b[1]
            for _ in range(5): doc.add_paragraph()
            for txt, size, bold, col in [(c['firm'].upper(), 22, True, NAVY), ('CHARTERED ACCOUNTANTS', 11, True, None), (f'(FRN: {c["frn"]})' if c['frn'] else '', 10, False, None),
                                         ('', 10, False, None), ('TAX AUDIT REPORT', 20, True, NAVY), ('Under section 44AB of the Income-tax Act, 1961', 11, False, None),
                                         ('read with Form No. 3CB - 3CD', 11, False, None), ('', 10, False, None), (f'FOR THE FINANCIAL YEAR {c["fy"]}', 12, True, None),
                                         (f'(ASSESSMENT YEAR {c["ay"]})', 11, False, None), ('', 10, False, None), ('NAME OF THE ASSESSEE', 10, True, None),
                                         (c['name'], 16, True, NAVY), (f'(PAN: {c["pan"]})', 11, False, None), ('', 10, False, None), ('', 10, False, None),
                                         ('A U D I T O R S', 10, True, None), (c['firm'], 12, True, None), ('Chartered Accountants', 10, False, None),
                                         (c['address'], 9, False, None), (c['contact'], 9, False, None)]:
                p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_after = Pt(2)
                if txt:
                    r = p.add_run(txt); r.font.size = Pt(size); r.bold = bold
                    if col: r.font.color.rgb = col
            first = False
            continue
        if k in ('part', 'break'):
            if not first:
                p = doc.add_paragraph(); p.add_run().add_break(WD_BREAK.PAGE); p.paragraph_format.space_after = Pt(0)
            first = False
            continue
        first = False
        if k == 'entity':
            for i, line in enumerate(b[1]):
                if not line: continue
                p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_after = Pt(1)
                r = p.add_run(line); r.bold = i in (0, len(b[1]) - 1); r.font.size = Pt(12 if i == 0 else 10)
                if i == 0: r.font.color.rgb = NAVY
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        elif k in ('h', 'h2'):
            p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(8 if k == 'h' else 4); p.paragraph_format.keep_with_next = True
            r = p.add_run(b[1]); r.bold = True; r.font.size = Pt(10.5 if k == 'h' else 10); r.font.color.rgb = NAVY
        elif k == 'p':
            p = doc.add_paragraph(b[1]); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif k == 'small':
            p = doc.add_paragraph(); r = p.add_run(b[1]); r.italic = True; r.font.size = Pt(8)
        elif k == 'table':
            cols, rows, sty = b[1], b[2], b[3]
            t = doc.add_table(rows=1, cols=len(cols)); t.style = 'Table Grid'; t.alignment = WD_TABLE_ALIGNMENT.CENTER
            for i, (h, w, a) in enumerate(cols):
                c = t.rows[0].cells[i]; c.text = ''; r = c.paragraphs[0].add_run(h); r.bold = True; r.font.size = Pt(8.5); r.font.color.rgb = RGBColor(255, 255, 255)
                shade(c, '0C447C'); c.paragraphs[0].alignment = {'R': WD_ALIGN_PARAGRAPH.RIGHT, 'C': WD_ALIGN_PARAGRAPH.CENTER}.get(a, WD_ALIGN_PARAGRAPH.LEFT)
            trh = t.rows[0]._tr.get_or_add_trPr(); th = OxmlElement('w:tblHeader'); th.set(qn('w:val'), 'true'); trh.append(th)
            for row, sy in zip(rows, sty):
                nr = t.add_row(); nr._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit')); cells = nr.cells
                for i, (h, w, a) in enumerate(cols):
                    c = cells[i]; c.text = ''; par = c.paragraphs[0]; par.paragraph_format.space_after = Pt(0)
                    r = par.add_run(str(row[i]) if i < len(row) else ''); r.font.size = Pt(8.5)
                    par.alignment = {'R': WD_ALIGN_PARAGRAPH.RIGHT, 'C': WD_ALIGN_PARAGRAPH.CENTER}.get(a, WD_ALIGN_PARAGRAPH.LEFT)
                    if sy in ('bold', 'total', 'section', 'sub'): r.bold = True
                    if sy == 'total': shade(c, 'E6F1FB')
                    if sy == 'section': shade(c, 'F2F2F2')
            for row in t.rows:
                for i, (h, w, a) in enumerate(cols): row.cells[i].width = int(W * w)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        elif k == 'sign':
            left, right = b[1], b[2]
            t = doc.add_table(rows=1, cols=2)
            for ci, lines in enumerate((left, right)):
                c = t.rows[0].cells[ci]; c.text = ''
                for j, line in enumerate(lines):
                    par = c.paragraphs[0] if j == 0 else c.add_paragraph(); par.paragraph_format.space_after = Pt(0)
                    if ci == 1: par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    r = par.add_run(line); r.font.size = Pt(9); r.bold = line.startswith('For ')
            for row in t.rows:
                row.cells[0].width = int(W * 0.55); row.cells[1].width = int(W * 0.45)
                cs = OxmlElement('w:cantSplit'); row._tr.get_or_add_trPr().append(cs)
    doc.save(path)
    return path

# --------------------------------------------------------------------------- PDF renderer
def render_pdf(blocks, path, res, d, info):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_JUSTIFY
    from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Paragraph, Table, TableStyle, Spacer, PageBreak, KeepTogether
    from reportlab.pdfgen import canvas as rl_canvas
    from xml.sax.saxutils import escape as esc
    NAVY = colors.HexColor('#0C447C')
    base = ParagraphStyle('b', fontName='Helvetica', fontSize=9, leading=11.5)
    S = {'p': ParagraphStyle('p', parent=base, alignment=TA_JUSTIFY, spaceAfter=4), 'small': ParagraphStyle('s', parent=base, fontSize=7.5, fontName='Helvetica-Oblique', spaceAfter=4),
         'h': ParagraphStyle('h', parent=base, fontName='Helvetica-Bold', fontSize=10, textColor=NAVY, spaceBefore=8, spaceAfter=4),
         'h2': ParagraphStyle('h2', parent=base, fontName='Helvetica-Bold', fontSize=9.5, textColor=NAVY, spaceBefore=4, spaceAfter=3),
         'part': ParagraphStyle('part', parent=base, fontName='Helvetica-Bold', fontSize=1, textColor=colors.white, leading=1),
         'ent0': ParagraphStyle('e0', parent=base, fontName='Helvetica-Bold', fontSize=11.5, textColor=NAVY, alignment=TA_CENTER, leading=14),
         'ent': ParagraphStyle('e', parent=base, alignment=TA_CENTER), 'entb': ParagraphStyle('eb', parent=base, fontName='Helvetica-Bold', alignment=TA_CENTER, spaceAfter=6),
         'cell': ParagraphStyle('c', parent=base, fontSize=8, leading=10), 'cellb': ParagraphStyle('cb', parent=base, fontSize=8, leading=10, fontName='Helvetica-Bold'),
         'cellh': ParagraphStyle('ch', parent=base, fontSize=8, leading=10, fontName='Helvetica-Bold', textColor=colors.white)}
    W = A4[0] - 3.6 * cm
    firm = info.firm_name or 'Chartered Accountants'
    class Doc(BaseDocTemplate):
        def afterFlowable(self, f):
            if isinstance(f, Paragraph) and f.style.name == 'part':
                key = 'p%d' % id(f); self.canv.bookmarkPage(key); self.canv.addOutlineEntry(f.getPlainText(), key, level=0)
    class NC(rl_canvas.Canvas):
        def __init__(self, *a, **k): super().__init__(*a, **k); self._saved = []
        def showPage(self): self._saved.append(dict(self.__dict__)); self._startPage()
        def save(self):
            n = len(self._saved)
            for st in self._saved:
                self.__dict__.update(st); self.decorate(n); super().showPage()
            super().save()
        def decorate(self, n):
            self.saveState(); self.setFont('Helvetica-Bold', 10); self.setFillColor(NAVY)
            self.drawCentredString(A4[0] / 2, A4[1] - 1.0 * cm, firm.upper())
            self.setFont('Helvetica', 7); self.setFillColor(colors.black)
            self.drawCentredString(A4[0] / 2, A4[1] - 1.35 * cm, 'CHARTERED ACCOUNTANTS' + (f'  |  FRN: {info.firm_frn}' if info.firm_frn else ''))
            self.setStrokeColor(NAVY); self.setLineWidth(0.8); self.line(1.8 * cm, A4[1] - 1.5 * cm, A4[0] - 1.8 * cm, A4[1] - 1.5 * cm)
            self.setFont('Helvetica', 7); self.setFillColor(colors.grey)
            self.drawCentredString(A4[0] / 2, 0.9 * cm, f'{res.settings.entity_name}  |  F.Y. {d.fy_start[:4]}-{d.fy_end[:4]}  |  Page {self._pageNumber} of {n}')
            self.restoreState()
    doc = Doc(str(path), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=2.0 * cm, bottomMargin=1.6 * cm,
              title=f'{res.settings.entity_name} - financial statements / tax audit', author=firm)
    doc.addPageTemplates([PageTemplate(id='p', frames=[Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id='f')])])
    E = []; first = True
    for b in blocks:
        k = b[0]
        if k == 'cover':
            c = b[1]; E.append(Paragraph('Cover page', S['part'])); E.append(Spacer(1, 3 * cm))
            for txt, size, bold in [(c['firm'].upper(), 20, True), ('CHARTERED ACCOUNTANTS', 10, True), (f'(FRN: {c["frn"]})' if c['frn'] else '', 9, False), ('', 9, False),
                                    ('TAX AUDIT REPORT', 18, True), ('Under section 44AB of the Income-tax Act, 1961', 10, False), ('read with Form No. 3CB - 3CD', 10, False),
                                    ('', 9, False), (f'FOR THE FINANCIAL YEAR {c["fy"]}', 11, True), (f'(ASSESSMENT YEAR {c["ay"]})', 10, False), ('', 9, False),
                                    ('NAME OF THE ASSESSEE', 9, True), (c['name'], 14, True), (f'(PAN: {c["pan"]})', 10, False), ('', 9, False), ('', 9, False),
                                    ('A U D I T O R S', 9, True), (c['firm'], 11, True), ('Chartered Accountants', 9, False), (c['address'], 8, False), (c['contact'], 8, False)]:
                E.append(Paragraph(esc(txt) or '&nbsp;', ParagraphStyle('cv', parent=base, alignment=TA_CENTER, fontSize=size, leading=size * 1.35,
                                                                         fontName='Helvetica-Bold' if bold else 'Helvetica', textColor=NAVY if size >= 14 else colors.black)))
            first = False; continue
        if k in ('part', 'break'):
            if not first: E.append(PageBreak())
            if k == 'part': E.append(Paragraph(esc(b[1]), S['part']))
            first = False; continue
        first = False
        if k == 'entity':
            lines = [l for l in b[1] if l]
            for i, l in enumerate(lines): E.append(Paragraph(esc(l), S['ent0'] if i == 0 else (S['entb'] if i == len(lines) - 1 else S['ent'])))
        elif k in ('h', 'h2', 'p', 'small'):
            E.append(Paragraph(esc(b[1]), S[k]))
        elif k == 'table':
            cols, rows, sty = b[1], b[2], b[3]
            al = {'R': TA_RIGHT, 'C': TA_CENTER}
            def cell(v, a, bold, hdr=False):
                stl = S['cellh'] if hdr else (S['cellb'] if bold else S['cell'])
                return Paragraph(esc(str(v)), ParagraphStyle('x', parent=stl, alignment=al.get(a, 0)))
            data = [[cell(h, a, True, True) for h, w, a in cols]]
            for r_, sy in zip(rows, sty):
                data.append([cell(r_[i] if i < len(r_) else '', cols[i][2], sy in ('bold', 'total', 'section', 'sub')) for i in range(len(cols))])
            t = Table(data, colWidths=[W * w for _, w, _ in cols], repeatRows=1)
            ts = [('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#BFBFBF')), ('BACKGROUND', (0, 0), (-1, 0), NAVY),
                  ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2)]
            for i, sy in enumerate(sty, 1):
                if sy == 'total': ts.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#E6F1FB')))
                if sy == 'section': ts.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#F2F2F2')))
            t.setStyle(TableStyle(ts)); E.append(t); E.append(Spacer(1, 6))
        elif k == 'sign':
            left, right = b[1], b[2]
            n = max(len(left), len(right))
            data = [[Paragraph(esc(left[i]) if i < len(left) else '', S['cellb'] if i < len(left) and left[i].startswith('For ') else S['cell']),
                     Paragraph(esc(right[i]) if i < len(right) else '', ParagraphStyle('r', parent=S['cellb'] if i < len(right) and right[i].startswith('For ') else S['cell'], alignment=TA_RIGHT))]
                    for i in range(n)]
            t = Table(data, colWidths=[W * 0.55, W * 0.45]); t.setStyle(TableStyle([('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 0)]))
            E.append(Spacer(1, 10)); E.append(KeepTogether(t))
    doc.build(E, canvasmaker=NC)
    return path

# --------------------------------------------------------------------------- one call for all report files
def export_reports(res, d, info, inputs, out_dir, unit='RUPEES', letterhead=''):
    from pathlib import Path as _P
    from . import fs_excel
    out = _P(out_dir); out.mkdir(parents=True, exist_ok=True)
    fs = nce.build_fs(res, d, inputs)
    fsb = fs_blocks(res, d, fs, info, unit)
    render_docx(fsb, out / '02_Financial_Statements_and_Notes.docx', res, d, info, letterhead)
    render_pdf(fsb, out / '02_Financial_Statements_and_Notes.pdf', res, d, info)
    ab, comp = audit_blocks(res, d, fs, info, inputs, unit)
    render_docx(ab, out / '05_Tax_Audit_Report_3CB_3CD_Pack.docx', res, d, info, letterhead)
    render_pdf(ab, out / '05_Tax_Audit_Report_3CB_3CD_Pack.pdf', res, d, info)
    fs_excel.build(res, d, fs, info, inputs, out / '06_Financial_Statements_and_Audit_Workbook.xlsx', unit)
    return fs, comp
