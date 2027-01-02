"""Auditor's MIS report (internal): key figures, charts, red flags and observations."""
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle, PageBreak, KeepTogether
from reportlab.graphics.shapes import Drawing, Rect, Wedge, String, Line
from core import money
from misbase import P, TX, SM, SMB, NAVY, BLUE, RULE, TINT, F, FB, heading, table, page_cover, page_frame, ratios, analysis

PAL = [colors.HexColor(c) for c in ('#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300')]
SEV = {'High': colors.HexColor('#C62828'), 'Medium': colors.HexColor('#B26A00'), 'Low': colors.HexColor('#546E7A')}
UP, DOWN = colors.HexColor('#1baf7a'), colors.HexColor('#e34948')

def short(v):
    a = abs(v)
    t = f'{a/1e7:.2f} Cr' if a >= 1e7 else f'{a/1e5:.2f} L' if a >= 1e5 else f'{a:,.0f}'
    return f'({t})' if v < 0 else t

def donut(title, items):
    d = Drawing(89*mm, 50*mm); total = sum(v for _, v in items) or 1; angle = 90
    d.add(String(0, 46*mm, title, fontName=FB, fontSize=11, fillColor=NAVY))
    items = sorted(items, key=lambda i: -i[1])
    if len(items) > 6: items = items[:5] + [('Others', sum(v for _, v in items[5:]))]
    for i, (n, v) in enumerate(items):
        sweep = v / total * 360
        if sweep > 0.05: d.add(Wedge(21*mm, 22*mm, 20*mm, angle - sweep, angle, radius1=11.5*mm, fillColor=PAL[i], strokeColor=colors.white, strokeWidth=1.2))
        angle -= sweep
        yy = 37*mm - i*6.4*mm
        d.add(Rect(47*mm, yy, 3*mm, 3*mm, fillColor=PAL[i], strokeColor=None))
        d.add(String(51.5*mm, yy + 0.3*mm, f'{n}  {v/total*100:.0f}%', fontName=F, fontSize=9))
    return d

def waterfall(steps):
    w, h = 178*mm, 60*mm; d = Drawing(w, h)
    d.add(String(0, h - 4*mm, 'Profit bridge: revenue to net profit', fontName=FB, fontSize=11, fillColor=NAVY))
    levels, run = [], 0
    for i, (n, v) in enumerate(steps):
        if i == len(steps) - 1: levels.append((n, v, 0, v, BLUE))
        else:
            levels.append((n, v, run, run + v, BLUE if i == 0 else UP if v > 0 else DOWN)); run += v
    hi = max(max(a, b, 0) for _, _, a, b, _ in levels); lo = min(min(a, b, 0) for _, _, a, b, _ in levels)
    base, span = 12*mm, h - 25*mm
    yy = lambda v: base + (v - lo) / ((hi - lo) or 1) * span
    slot = w / len(levels)
    d.add(Line(0, yy(0), w, yy(0), strokeColor=RULE))
    for i, (n, v, a, b, c) in enumerate(levels):
        d.add(Rect(i*slot + slot*0.18, yy(min(a, b)), slot*0.64, max(abs(yy(b) - yy(a)), 0.6), fillColor=c, strokeColor=None))
        d.add(String(i*slot + slot/2, yy(max(a, b)) + 1.5*mm, short(v), fontName=FB, fontSize=8, textAnchor='middle'))
        words = n.split(); first = words[0]; rest = ' '.join(words[1:])
        d.add(String(i*slot + slot/2, 6*mm, first, fontName=F, fontSize=8, textAnchor='middle'))
        d.add(String(i*slot + slot/2, 2.5*mm, rest, fontName=F, fontSize=8, textAnchor='middle'))
    return d

def columns(items, has_py):
    w, h = 178*mm, 54*mm; d = Drawing(w, h)
    d.add(String(0, h - 4*mm, 'Current year against previous year', fontName=FB, fontSize=11, fillColor=NAVY))
    for i, (c, t) in enumerate(((PAL[0], 'Current year'), (PAL[1], 'Previous year'))[:2 if has_py else 1]):
        d.add(Rect(112*mm + i*33*mm, h - 4*mm, 3*mm, 3*mm, fillColor=c, strokeColor=None)); d.add(String(116*mm + i*33*mm, h - 3.8*mm, t, fontName=F, fontSize=9))
    mx = max([abs(x) for _, a, b in items for x in (a, b or 0)] + [1])
    slot, base = w / len(items), 11*mm
    d.add(Line(0, base, w, base, strokeColor=RULE))
    for i, (n, a, b) in enumerate(items):
        for j, v in enumerate([a, b] if has_py else [a]):
            bh = abs(v or 0) / mx * (h - 28*mm); x = i*slot + slot*0.14 + j*slot*0.37
            d.add(Rect(x, base, slot*0.34, bh, fillColor=PAL[j], strokeColor=None))
            d.add(String(x + slot*0.17, base + bh + 1.2*mm, short(v or 0), fontName=F, fontSize=7.5, textAnchor='middle'))
        d.add(String(i*slot + slot/2, 5*mm, n, fontName=F, fontSize=8.5, textAnchor='middle'))
    return d

def tiles(items):
    cells = [[[P(n, ParagraphStyle('k', parent=SM, textColor=colors.white, fontSize=10)),
               P(v, ParagraphStyle('v', parent=TX, fontName=FB, fontSize=17, leading=22, textColor=colors.white))] for n, v, _ in items]]
    t = Table(cells, colWidths=[178*mm/len(items)]*len(items))
    st_ = [('BACKGROUND', (i, 0), (i, 0), c) for i, (_, _, c) in enumerate(items)]
    t.setStyle(TableStyle(st_ + [('LINEAFTER', (0,0), (-2,0), 3, colors.white), ('VALIGN', (0,0), (-1,-1), 'TOP'), ('TOPPADDING', (0,0), (-1,-1), 7), ('BOTTOMPADDING', (0,0), (-1,-1), 9)]))
    return t

def findings(rows):
    w = ParagraphStyle('w', parent=SM, fontName=FB, textColor=colors.white, alignment=1, fontSize=9)
    small = ParagraphStyle('s', parent=SM, fontSize=9.8, leading=12.6)
    head = ParagraphStyle('h', parent=small, fontName=FB, textColor=colors.white)
    data = [[P('Rating', head), P('Observation', head), P('Recommended action', head)]]
    for o in rows:
        data.append([P(o['sev'], w), [P(f"{o['area']}: {o['title']}", ParagraphStyle('b', parent=small, fontName=FB)), P(o['finding'], small)], P(o['action'], small)])
    st_ = [('BACKGROUND', (0,0), (-1,0), NAVY), ('VALIGN', (0,0), (-1,-1), 'TOP'), ('LINEBELOW', (0,0), (-1,-1), 0.4, RULE),
           ('TOPPADDING', (0,0), (-1,-1), 5), ('BOTTOMPADDING', (0,0), (-1,-1), 6)]
    st_ += [('BACKGROUND', (0,i), (0,i), SEV[o['sev']]) for i, o in enumerate(rows, 1)]
    return Table(data, colWidths=[19*mm, 88*mm, 71*mm], repeatRows=1, style=st_)

def export(path, m, py, cfg, review):
    cl = cfg['client']; y = int(cl['fy'][:4])
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=16*mm, rightMargin=16*mm, topMargin=19*mm, bottomMargin=18*mm,
                            title=f"Auditor MIS report - {cl['name']}", author=cl.get('preparer', ''))
    cover = lambda c, d: page_cover(c, cl, y, "Auditor's MIS and Review Report", 'Confidential - for internal and management use only')
    frame = lambda c, d: page_frame(c, d, cl, 'Confidential - auditor MIS report')
    A = {n: (a, b) for n, a, b in analysis(m, py)}
    count, ch = review['count'], review['charts']
    story = [Spacer(1, 1), PageBreak()] + heading(cl, 'Executive summary')
    story += [tiles([(n, short(A[k][0]), c) for n, k, c in (('Revenue', 'Revenue from operations', PAL[0]), ('Gross profit', 'Gross profit', colors.HexColor('#0f7c78')),
              ('Net profit', 'Net profit', colors.HexColor('#2E7D32')), ("Owners' funds", "Owners' funds", NAVY))]), Spacer(1, 5)]
    story += [tiles([('Red flags (high)', str(count['High']), SEV['High']), ('Medium points', str(count['Medium']), SEV['Medium']),
              ('Low points', str(count['Low']), SEV['Low']), ('Overall', review['rating'].split()[0], NAVY)]), Spacer(1, 12)]
    flags = [o for o in review['observations'] if o['sev'] == 'High']
    story += [P('Red flags', SMB), Spacer(1, 3), findings(flags) if flags else P('No high-rated point arises from the loaded figures.'), Spacer(1, 10)]
    if review['highlights']:
        story += [KeepTogether([P('Positive highlights', SMB)] + [P('- ' + h) for h in review['highlights']])]
    story += [PageBreak()] + heading(cl, 'Financial performance and position')
    story += [columns([(n, *A[k]) for n, k in (('Revenue', 'Revenue from operations'), ('Gross profit', 'Gross profit'), ('Net profit', 'Net profit'),
              ('Receivables', 'Trade receivables'), ('Payables', 'Trade payables'), ('Inventory', 'Inventories'))], bool(py)), Spacer(1, 5),
              waterfall(ch['bridge']), Spacer(1, 5)]
    story += [Table([[donut('Expense mix', ch['expense']), donut('Asset composition', ch['assets'])], [donut('Source of funds', ch['funding']), '']],
              colWidths=[89*mm]*2, style=[('LEFTPADDING', (0,0), (-1,-1), 0), ('RIGHTPADDING', (0,0), (-1,-1), 0)])]
    story += [PageBreak()] + heading(cl, 'Ratios')
    pr = dict(ratios(py)) if py else {}
    rows = [['Ratio', f'FY {y}-{str(y+1)[2:]}'] + ([f'FY {y-1}-{str(y)[2:]}'] if py else [])]
    rows += [[n, v] + ([pr[n]] if py else []) for n, v in ratios(m)]
    story += [table(rows, [112*mm] + ([33*mm]*2 if py else [66*mm]))]
    for role in ('Statutory audit', 'Internal audit'):
        rows = [o for o in review['observations'] if o['role'] == role]
        story += [PageBreak()] + heading(cl, f'{role} observations')
        story += [findings(rows) if rows else P('No point arises from the loaded figures.')]
    story += [Spacer(1, 14), P('These points are generated from ledger balances by fixed rules. They are not an audit opinion and do not cover vouching, controls testing or legal review. Each point must be verified by the auditor.', ParagraphStyle('n', parent=SM, fontSize=9.5))]
    doc.build(story, onFirstPage=cover, onLaterPages=frame)
