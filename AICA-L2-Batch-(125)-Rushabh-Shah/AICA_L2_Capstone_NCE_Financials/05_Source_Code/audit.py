"""Review indicators from the point of view of a statutory auditor and an internal auditor.
Every point is derived from the loaded figures. They are prompts for verification, not audit conclusions."""
from heads import H
from core import money, r2, is_stock, fixed_assets, partner_limits

SA, IA = 'Statutory audit', 'Internal audit'

def review(data, cfg, m, py, checks):
    obs, good = [], []
    def add(role, sev, area, title, finding, action):
        obs.append(dict(role=role, sev=sev, area=area, title=title, finding=finding, action=action))
    L, P = m['lines'], py['lines'] if py else {}
    g = lambda d, *k: r2(sum(d.get(x, 0) for x in k))
    rev, prev_rev = g(L, 'Revenue from operations'), g(P, 'Revenue from operations')
    rec, pay, inv = g(L, 'Trade receivables'), g(L, 'Trade payables'), g(L, 'Inventories')
    cash_rows = [r for r in m['rows'] if r['head'] == 'CASH']
    ca = g(L, 'Current investments', 'Inventories', 'Trade receivables', 'Cash and bank balances', 'Short-term loans and advances', 'Other current assets')
    cl = g(L, 'Short-term borrowings', 'Trade payables', 'Other current liabilities', 'Short-term provisions')
    own = g(L, "Owners' capital account", 'Reserves and surplus')
    debt = g(L, 'Long-term borrowings', 'Short-term borrowings')
    assets = m['total_a'] or 1
    pct = lambda a, b: (a - b) / abs(b) * 100 if b else 0.0
    rs = lambda v: 'Rs. ' + money(v)

    for c in checks:
        if not c['ok']: add(SA, 'High', 'Books', c['name'], c['detail'] or 'Check failed.', 'Resolve before the statements are signed.')
    for r in cash_rows:
        if r['amt'] < 0: add(SA, 'High', 'Cash', 'Negative cash balance', f"{r['name']} shows {rs(r['amt'])}.", 'Scrutinise the cash book for unrecorded receipts or wrong dates.')
        elif r['amt'] > 200000: add(IA, 'Medium', 'Cash', 'High cash in hand', f"{r['name']}: {rs(r['amt'])}.", 'Carry out physical cash verification and obtain a certificate. Review cash limits and insurance.')
    for r in m['rows']:
        if 'suspense' in r['name'].lower(): add(SA, 'High', 'Books', 'Unexplained suspense balance', f"{r['name']}: {rs(abs(r['amt']))}.", 'Identify each entry and transfer to the correct account.')
        elif r['head'] == 'SL_OD' and any(x['frm'] == 'Bank account' or x['name'] == r['name'] for x in m['moves']):
            add(IA, 'Medium', 'Treasury', 'Bank account overdrawn', f"{r['name']}: {rs(abs(r['amt']))} shown as borrowing.", 'Reconcile with the bank statement and confirm the overdraft facility.')
    for x in m['moves']:
        if x['frm'].lower().startswith('sundry'):
            add(IA, 'Low', 'Parties', 'Party balance on the opposite side', f"{x['name']}: {rs(x['amt'])} regrouped to {x['to']}.", 'Match advances with bills and reconcile the party account.')
    if cl and ca / cl < 1: add(SA, 'High', 'Going concern', 'Current liabilities exceed current assets', f"Current ratio {ca/cl:.2f}.", 'Assess going concern and funding plans (SA 570).')
    if own < 0: add(SA, 'High', 'Going concern', 'Owners\' funds are negative', f"Owners' funds {rs(own)}.", 'Assess going concern and obtain management representation.')
    if m['profit'] < 0: add(SA, 'High', 'Results', 'Loss for the year', f"Loss of {rs(-m['profit'])}.", 'Analyse causes and consider the effect on going concern.')

    cogs = g(L, 'Cost of materials / purchases', 'Changes in inventories', 'Direct expenses')
    pcogs = g(P, 'Cost of materials / purchases', 'Changes in inventories', 'Direct expenses')
    gp = (rev - cogs) / rev * 100 if rev else 0
    pgp = (prev_rev - pcogs) / prev_rev * 100 if prev_rev else None
    if pgp is not None and abs(gp - pgp) >= 2:
        add(SA, 'High' if abs(gp - pgp) >= 5 else 'Medium', 'Margins', 'Gross profit ratio has moved', f"{pgp:.2f}% to {gp:.2f}%.", 'Obtain item-wise margin, stock valuation and cut-off workings.')
    if prev_rev and rec and P.get('Trade receivables'):
        growth = pct(rec, P['Trade receivables']) - pct(rev, prev_rev)
        if growth >= 15: add(SA, 'High', 'Revenue', 'Receivables growing faster than revenue', f"Receivables {pct(rec, P['Trade receivables']):+.1f}% against revenue {pct(rev, prev_rev):+.1f}%.", 'Test revenue cut-off, subsequent receipts and credit notes after year end.')
        days, pdays = rec / rev * 365, P['Trade receivables'] / prev_rev * 365
        if days - pdays >= 10: add(IA, 'Medium', 'Receivables', 'Collection period has increased', f"{pdays:.0f} days to {days:.0f} days.", 'Review credit limits, ageing and follow-up.')
    if prev_rev and inv and P.get('Inventories') and pct(inv, P['Inventories']) - pct(rev, prev_rev) >= 15:
        add(IA, 'Medium', 'Inventory', 'Stock build-up', f"Inventory {pct(inv, P['Inventories']):+.1f}% against revenue {pct(rev, prev_rev):+.1f}%.", 'Identify slow and non-moving items.')

    def balances(x, line):
        out = {}
        for n, a in (x['detail'].get('DEBTORS' if line == 'Trade receivables' else 'CREDITORS', []) if x else []): out[n] = r2(out.get(n, 0) + a)
        return out
    for line, sa_text in (('Trade receivables', 'Obtain balance confirmation; assess recoverability and provision.'),
                          ('Trade payables', 'Obtain confirmation; consider cessation of liability under section 41(1).')):
        cur, old = balances(m, line), balances(py, line)
        same = [n for n, a in cur.items() if a and abs(old.get(n, 0) - a) < 0.01]
        if same: add(SA, 'High', 'Receivables' if 'receiv' in line else 'Payables', f'No movement in {line.lower()}', f"{len(same)} balance(s) unchanged from last year, e.g. {same[0]}: {rs(cur[same[0]])}.", sa_text)
        total = sum(cur.values())
        if cur and total:
            n = max(cur, key=cur.get)
            if len(cur) > 1 and cur[n] / total >= 0.5: add(IA, 'Medium', 'Parties', f'Concentration in {line.lower()}', f"{n} is {cur[n]/total*100:.0f}% of the total.", 'Review exposure and obtain direct confirmation.')
    if rec / assets >= 0.2: add(SA, 'Medium', 'Receivables', 'Material receivables', f"{rec/assets*100:.0f}% of total assets.", 'External confirmations (SA 505) and check of subsequent receipts.')
    if inv / assets >= 0.2: add(SA, 'Medium', 'Inventory', 'Material inventory', f"{inv/assets*100:.0f}% of total assets.", 'Attend or review physical verification (SA 501); test valuation.')
    unsecured = r2(sum(a for l in ('Long-term borrowings', 'Short-term borrowings') for _, a, c in m['notes'].get(l, []) if c.startswith('UL_')))
    if unsecured: add(SA, 'Medium', 'Borrowings', 'Unsecured loans', f"Unsecured loans of {rs(unsecured)}.", 'Obtain confirmations with PAN; verify source and mode of receipt and repayment (sections 68, 269SS and 269T).')
    if debt: add(SA, 'Low', 'Borrowings', 'Confirm borrowings', f"Total borrowings {rs(debt)}.", 'Obtain loan statements and confirm security, interest and current maturity.')

    for b in fixed_assets(m, cfg):
        if b['dep'] < 0: add(SA, 'High', 'Fixed assets', 'Fixed asset movement missing', f"{b['name']}: closing exceeds opening.", 'Enter additions and verify invoices.')
    dep = m['heads'].get('DEP', 0)
    td = r2(sum(b['dep'] for b in fixed_assets(m, cfg)))
    if abs(td - dep) > 1: add(SA, 'High', 'Fixed assets', 'Depreciation does not tie', f"Schedule {rs(td)}, ledger {rs(dep)}.", 'Reconcile additions, deductions and the charge.')
    for x in cfg.get('msme', []):
        if float(x.get('overdue', 0) or 0) > 0:
            add(SA, 'High', 'MSME', 'Micro / small dues beyond time limit', f"{x['name']}: {rs(float(x['overdue']))}.", 'Disclose under the MSMED Act and consider disallowance under section 43B(h).')
    if cfg['client'].get('type') == 'Partnership Firm':
        p = partner_limits(m)
        if p['excess']: add(SA, 'High', 'Partners', 'Remuneration above ceiling', f"Excess {rs(p['excess'])} over {rs(p['limit'])}.", 'Check deed and section 40(b) computation.')
    if rev > 10000000: add(SA, 'Medium', 'Tax', 'Check tax audit applicability', f"Revenue {rs(rev)} exceeds Rs. 1 crore.", 'Verify section 44AB thresholds, including the cash receipt and payment test.')
    tds = [(k, m['heads'].get(k, 0)) for k in ('RENT', 'PROF_FEE', 'AUDIT', 'COMM', 'INTEREST')]
    tds = [f"{H[k]['label']} {rs(v)}" for k, v in tds if v >= 30000]
    if tds: add(SA, 'Low', 'Tax', 'Verify TDS compliance', '; '.join(tds) + '.', 'Check applicability, deduction, deposit and returns.')
    for ln in ('Employee benefits expense', 'Finance costs', 'Other expenses', 'Direct expenses'):
        a, b = L.get(ln, 0), P.get(ln, 0)
        if b and abs(a - b) >= 50000 and abs(pct(a, b)) >= 25:
            add(IA, 'Medium', 'Expenses', f'{ln}: sharp movement', f"{rs(b)} to {rs(a)} ({pct(a, b):+.1f}%).", 'Vouch major entries and check approvals.')
    big = [(r['name'], r['amt']) for r in m['rows'] if H[r['head']]['side'] == 'E' and r['amt'] >= 100000 and r['amt'] % 50000 == 0]
    if big: add(IA, 'Low', 'Expenses', 'Round-figure expenses', ', '.join(f'{n} {rs(a)}' for n, a in big[:4]) + '.', 'Verify agreements and supporting documents.')
    wd = r2(sum(x['wd'] for x in m['capital']))
    if wd and wd > max(m['profit'], 0): add(IA, 'Medium', 'Capital', 'Withdrawals exceed profit', f"Withdrawals {rs(wd)}, profit {rs(m['profit'])}.", 'Discuss cash-flow and capital erosion with the owners.')
    add(IA, 'Low', 'Controls', 'Controls to be tested', 'Figures alone cannot show how controls work.', 'Walk through purchases, sales, cash and bank, stock and payroll; check segregation and authorisation.')

    if prev_rev and rev > prev_rev: good.append(f"Revenue up {pct(rev, prev_rev):.1f}% to {rs(rev)}.")
    if py and py['profit'] > 0 and m['profit'] > py['profit']: good.append(f"Net profit up {pct(m['profit'], py['profit']):.1f}% to {rs(m['profit'])}.")
    if cl and ca / cl >= 1.5: good.append(f"Comfortable liquidity: current ratio {ca/cl:.2f}.")
    pdebt = g(P, 'Long-term borrowings', 'Short-term borrowings')
    if pdebt and debt < pdebt: good.append(f"Borrowings reduced by {rs(pdebt - debt)}.")
    if py and own > g(P, "Owners' capital account", 'Reserves and surplus'): good.append(f"Owners' funds strengthened to {rs(own)}.")
    order = {'High': 0, 'Medium': 1, 'Low': 2}
    obs.sort(key=lambda o: order[o['sev']])
    count = {k: sum(o['sev'] == k for o in obs) for k in order}

    mat = cogs
    steps = [('Revenue', rev), ('Other income', g(L, 'Other income')), ('Materials and direct', -mat), ('Employees', -g(L, 'Employee benefits expense')),
             ('Finance', -g(L, 'Finance costs')), ('Depreciation', -g(L, 'Depreciation and amortisation')), ('Other expenses', -g(L, 'Other expenses')),
             ('Partners', -m['approp']), ('Tax', -m['tax'])]
    bridge = [(n, r2(v)) for n, v in steps if abs(v) >= 0.01] + [('Net profit', m['profit'])]
    def top(d, n=5): return sorted(((k, v) for k, v in d.items() if v > 0), key=lambda i: -i[1])[:n]
    mix = lambda pairs: [(n, r2(v)) for n, v in pairs if v > 0]
    charts = dict(bridge=bridge,
        expense=mix([('Materials and direct', mat), ('Employees', g(L, 'Employee benefits expense')), ('Finance', g(L, 'Finance costs')),
                     ('Depreciation', g(L, 'Depreciation and amortisation')), ('Other expenses', g(L, 'Other expenses')), ('Partners', m['approp'])]),
        assets=mix([('Fixed assets', g(L, 'Property, plant and equipment')), ('Inventories', inv), ('Receivables', rec),
                    ('Cash and bank', g(L, 'Cash and bank balances')), ('Other assets', r2(m['total_a'] - g(L, 'Property, plant and equipment', 'Trade receivables', 'Inventories', 'Cash and bank balances')))]),
        funding=mix([("Owners' funds", own), ('Secured loans', r2(debt - unsecured)), ('Unsecured loans', unsecured), ('Trade payables', pay),
                     ('Other liabilities', r2(m['total_l'] - own - debt - pay))]),
        debtors=top(balances(m, 'Trade receivables')), creditors=top(balances(m, 'Trade payables')))
    return dict(observations=obs, highlights=good, count=count, charts=charts,
                rating='High attention' if count['High'] else 'Moderate attention' if count['Medium'] else 'Normal')
