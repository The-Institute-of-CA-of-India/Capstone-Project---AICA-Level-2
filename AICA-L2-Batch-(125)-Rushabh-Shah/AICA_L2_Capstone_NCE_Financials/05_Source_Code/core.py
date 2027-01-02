"""Mapping, regrouping, statements, checks and exceptions. All amounts: debit = +, credit = -."""
import re
from heads import *

PRIMARY_RULES = [  # Tally primary / reserved group -> default head
    ('bank od a/c','SL_OD'),('bank occ a/c','SL_OD'),('secured loans','SL_BANK'),('unsecured loans','UL_OTH'),('loans (liability)','UL_OTH'),
    ('capital account','CAPITAL'),('reserves & surplus','RES_OTH'),('sundry creditors','CREDITORS'),('duties & taxes','DUTIES'),
    ('provisions','PROV_OTH'),('current liabilities','PROV_OTH'),('branch / divisions','ADV_OTH'),('suspense a/c','SUSPENSE'),
    ('fixed assets','FA'),('investments','INV_LTU'),('stock-in-hand','STK_FG'),('sundry debtors','DEBTORS'),('cash-in-hand','CASH'),
    ('bank accounts','BANK'),('deposits (asset)','LA_DEP'),('loans & advances (asset)','LA_ADV'),('current assets','OCA'),
    ('misc. expenses (asset)','MISC_EXP'),('sales accounts','SALES'),('purchase accounts','PURCHASE'),('direct incomes','OP_REV'),
    ('direct expenses','DIR_OTH'),('indirect incomes','OI_OTH'),('indirect expenses','OTH_EXP'),('profit & loss a/c','CAPITAL')]
NAME_RULES = {  # side -> [(regex on ledger name, head)]
  'E': [(r'(partner).*(remun|salary)','PARTNER_REM'),(r'interest.*(partner|capital)','PARTNER_INT'),(r'deprec','DEP'),(r'bank.*charg','BANK_CHG'),
        (r'interest.*(loan|od|cc|bank)','INTEREST'),(r'income.?tax','TAX'),(r'audit','AUDIT'),(r'salar','SALARY'),(r'bonus','BONUS'),
        (r'provident|\bpf\b|epf','PF'),(r'welfare','WELFARE'),(r'rent\b','RENT'),(r'electric|power|fuel','POWER'),(r'insur','INSURANCE'),
        (r'advert','ADVT'),(r'promotion','PROMO'),(r'commission|brokerage','COMM'),(r'profession|consult|legal','PROF_FEE'),
        (r'travel','TRAVEL'),(r'convey','CONVEY'),(r'telephone|mobile|internet','PHONE'),(r'donation','DONATION'),(r'bad.?debt','BADDEBT'),
        (r'festival|diwali','FESTIVAL'),(r'freight.*out|transport.*out','FREIGHT'),(r'repair.*build','REP_BLD'),(r'repair','REP_MC'),
        (r'rates|municipal|property tax','RATES')],
  'DE': [(r'carriage|freight|cartage','CARRIAGE'),(r'power|electric|fuel','DIR_POWER'),(r'factory.*rent','FAC_RENT'),(r'wage|labour','WAGES')],
  'I': [(r'interest','OI_INT'),(r'rent','OI_RENT'),(r'commission','OI_COMM'),(r'dividend','OI_DIV'),(r'profit on sale.*asset','OI_PFA')],
  'A': [(r'tds|tcs|gst|input|advance tax|income.?tax','LA_REV'),(r'capital work','CWIP')],
  'L': [(r'provision.*(income.?)?tax','PROV_TAX'),(r'gratuity|leave','PROV_EMP'),(r'advance.*(from|customer)','ADV_OTH')],
}
TRANSFER_RX = re.compile(r'^(profit\s*(&|and)\s*loss(\s*(a/?c|account))?|p\s*&\s*l(\s*a/?c)?|.*profit.*(transfer|appropriation).*|net\s+(profit|loss).*)$', re.I)
CAP_HEADS = ('CAPITAL', 'DRAWINGS', 'PL_APPR')
INCOME_OPS = ('SALES','SERVICE','PROF','OP_REV')

def clean(s): return re.sub(r'\s+', ' ', re.sub(r'[^\x20-\uffff]', ' ', str(s or ''))).strip()

def auto_head(led, groups):
    """Walk up the group chain to the first reserved group, then refine by ledger name."""
    chain, g, seen = [], clean(led['group']), set()
    while g and g.lower() not in seen and g.lower() != 'primary':
        seen.add(g.lower()); chain.append(g.lower()); g = clean(groups.get(g, ''))
    name = led['name'].lower()
    if TRANSFER_RX.match(led['name']): return 'PL_APPR'
    rules = dict(PRIMARY_RULES)
    head = next((rules[c] for c in chain if c in rules), None)
    if head is None: return None
    if head == 'CAPITAL' and 'drawing' in name: return 'DRAWINGS'
    key = None
    if head == 'OTH_EXP': key = 'E'
    elif head == 'DIR_OTH': key = 'DE'
    elif head == 'OI_OTH': key = 'I'
    elif head in ('LA_ADV','OCA'): key = 'A'
    elif head == 'PROV_OTH': key = 'L'
    if key:
        for rx, code in NAME_RULES[key]:
            if re.search(rx, name): return code
    return head

def regroup(head, bal):
    """Sign rules: reclassify balances sitting on the wrong side."""
    if head == 'SUSPENSE': return 'CREDITORS' if bal < 0 else 'DEBTORS'
    if head == 'DEBTORS' and bal < 0: return 'CREDITORS'
    if head == 'CREDITORS' and bal > 0: return 'DEBTORS'
    if head == 'BANK' and bal < 0: return 'SL_OD'
    if head == 'SL_OD' and bal > 0: return 'BANK'
    return head

def is_stock(h): return h.startswith('STK_')
def r2(x): return round(x + 0.0, 2)

def py_open(data, cfg, name):
    v = cfg.get('py_opening_stock', {}).get(name)
    if v is not None: return float(v)
    return float(next((l.get('py_opening', 0) for l in data['ledgers'] if l['name'] == name), 0) or 0)

def build(data, cfg, year='cy'):
    """Returns the computed model for year 'cy' or 'py'."""
    groups, mapping = data['groups'], cfg.get('mapping', {})
    rows, unmapped, moves = [], [], []
    stock_over = cfg.get('stock', {})
    for led in data['ledgers']:
        bal = r2(led.get('closing' if year == 'cy' else 'py', 0) or 0)
        opening = r2(led.get('opening', 0) or 0) if year == 'cy' else 0.0
        base = mapping.get(led['name']) or auto_head(led, groups)
        if base not in H and base != 'SUSPENSE':
            if bal or opening: unmapped.append(led['name'])
            continue
        head = regroup(base, bal)
        if is_stock(head):
            closing = bal
            if year == 'cy' and led['name'] in stock_over: closing = r2(float(stock_over[led['name']]))
            rows.append(dict(name=led['name'], group=led['group'], head=head, amt=closing, opening=opening)); continue
        if not bal and not (head == 'FA' and opening): continue
        if head != base:
            moves.append(dict(name=led['name'], frm=H[base]['label'] if base in H else 'Suspense', to=H[head]['label'], amt=abs(bal), year=year))
        rows.append(dict(name=led['name'], group=led['group'], head=head, amt=bal, opening=opening))

    stocks = [r for r in rows if is_stock(r['head'])]
    # Trial balance: stock stands at opening value (closing stock is an adjustment)
    if year == 'cy':
        tb = sum(r['opening'] if is_stock(r['head']) else r['amt'] for r in rows)
        op_stock = {s['head']: 0.0 for s in stocks}
        for s in stocks: op_stock[s['head']] += s['opening']
    else:
        op_stock = {}
        for s in stocks: op_stock[s['head']] = op_stock.get(s['head'], 0) + py_open(data, cfg, s['name'])
        tb = sum(r['amt'] for r in rows if not is_stock(r['head'])) + sum(op_stock.values())
    cl_stock = {}
    for s in stocks: cl_stock[s['head']] = cl_stock.get(s['head'], 0) + s['amt']

    heads, detail = {}, {}
    for r in rows:
        c = r['head']
        sign = -1 if H[c]['side'] in 'LI' else 1
        v = r2(r['amt'] * sign)
        heads[c] = r2(heads.get(c, 0) + v)
        detail.setdefault(c, []).append((r['name'], v))
    merges, grouped = cfg.get('merges', {}), {}
    lines, notes = {}, {}
    for c, v in heads.items():
        ln = H[c]['line']
        if H[c]['side'] in 'AL' and c not in CAP_HEADS:
            lines[ln] = r2(lines.get(ln, 0) + v)
        elif H[c]['side'] in 'IE':
            lines[ln] = r2(lines.get(ln, 0) + v)
        for n, a in detail[c]:
            shown = n
            if c not in CAP_HEADS and n in merges:
                shown = merges[n]['name']
                grouped.setdefault(shown, {})[n] = r2(grouped.get(shown, {}).get(n, 0) + a)
            notes.setdefault(ln, []).append((shown, a, c))
    change = r2(sum(op_stock.values()) - sum(cl_stock.values()))
    lines["Changes in inventories"] = change
    notes["Changes in inventories"] = [("Opening inventory", r2(sum(op_stock.values())), ''), ("Less: Closing inventory", r2(-sum(cl_stock.values())), '')]
    income = r2(sum(lines.get(l, 0) for l in INCOME_LINES))
    expense = r2(sum(lines.get(l, 0) for l in EXPENSE_LINES))
    pbo = r2(income - expense)                                    # before partners' appropriations
    approp = r2(sum(lines.get(l, 0) for l in APPROP_LINES))
    pbt = r2(pbo - approp)
    tax = r2(sum(lines.get(l, 0) for l in TAX_LINES))
    profit = r2(pbt - tax)
    # Has the profit already been credited to capital in the books? Then it must not be added again.
    mode = cfg['client'].get('profit_mode', 'Auto')
    in_books = mode == 'Yes' or (mode == 'Auto' and abs(tb) >= 0.01 and abs(tb + profit) < 0.01)
    tb_diff = r2(tb + profit) if in_books else r2(tb)
    sched = capital_rows(data, cfg, rows, profit, in_books, year)
    ledger_cap = r2(sum(x['closing'] for x in sched))
    notes["Owners' capital account"] = [(x['name'], x['closing'], 'CAPITAL') for x in sched]
    lines["Owners' capital account"] = ledger_cap
    total_l = r2(sum(lines.get(l, 0) for l in L_ORDER))
    total_a = r2(sum(lines.get(l, 0) for l in A_ORDER))
    return dict(lines=lines, notes=notes, heads=heads, detail=detail, rows=rows, unmapped=unmapped, moves=moves,
                tb_diff=tb_diff, open_known=year == 'cy' or any(l.get('py_opening') for l in data['ledgers'] if l['name'] in {r['name'] for r in rows if r['head'] in CAP_HEADS}), capital=sched, grouped=grouped, in_books=in_books, op_stock=op_stock, cl_stock=cl_stock, income=income, expense=expense, pbo=pbo,
                approp=approp, pbt=pbt, tax=tax, profit=profit, total_l=total_l, total_a=total_a)

def fixed_assets(m, cfg):
    """Book schedule; depreciation = opening + additions - deductions - closing."""
    book, info = [], cfg.get('fa', {})
    for r in m['rows']:
        if r['head'] != 'FA': continue
        f = info.get(r['name'], {})
        n = lambda k: float(f.get(k) or 0)
        add = n('add') if 'add' in f else n('add_first') + n('add_second'); sale = n('sales')
        book.append(dict(name=r['name'], opening=r['opening'], add=add, sale=sale,
                         dep=r2(r['opening'] + add - sale - r['amt']), closing=r['amt']))
    return book

def capital_rows(data, cfg, rows, profit, in_books, year):
    """ICAI owners' capital schedule. Credit = +. closing = opening + additions - withdrawals + share of profit."""
    led = {l['name']: l for l in data['ledgers']}
    manual = cfg.get('profit_share', {})
    owners = [r for r in rows if r['head'] == 'CAPITAL']
    draws = [r for r in rows if r['head'] == 'DRAWINGS']
    other = [r for r in rows if r['head'] == 'PL_APPR']
    contra = r2(-sum(r['amt'] for r in other))
    already = in_books or (bool(other) and abs(contra + profit) < 0.01)   # transfer contra still in books
    out = []
    for r in owners + draws:
        l = led[r['name']]
        closing = r2(-r['amt'])
        opening = r2(-(l.get('opening', 0) if year == 'cy' else l.get('py_opening', 0)) or 0)
        mv = l.get('moves') if year == 'cy' else None
        gross = bool(mv) and abs(opening + mv['cr'] - mv['dr'] - closing) < 0.01
        cr, dr = (mv['cr'], mv['dr']) if gross else (max(closing - opening, 0), max(opening - closing, 0))
        share = 0.0
        if year == 'cy' and r['head'] == 'CAPITAL':
            if r['name'] in manual: share = float(manual[r['name']])
            elif mv and mv.get('share'): share = mv['share']
            elif already and len(owners) == 1: share = profit
        share = r2(share)
        if gross:
            cr = r2(cr - max(share, 0)); dr = r2(dr + min(share, 0))
            if cr < 0 or dr < 0: cr, dr, gross = r2(max(closing - share - opening, 0)), r2(max(opening - closing + share, 0)), False
        else:
            net = r2(closing - share - opening); cr, dr = max(net, 0.0), max(-net, 0.0)
        out.append(dict(name=r['name'], kind=r['head'], opening=opening, add=r2(cr), wd=r2(dr), share=share, closing=closing, gross=gross))
    # one line per owner: drawings are shown as that owner's withdrawals
    def key(n): return set(re.sub(r'\b(capital|drawings?|a/?c|account|partner\'?s?|proprietor\'?s?)\b', ' ', n.lower()).split())
    caps = [x for x in out if x['kind'] == 'CAPITAL']
    for d in [x for x in out if x['kind'] == 'DRAWINGS']:
        match = caps if len(caps) == 1 else [c for c in caps if key(d['name']) and (key(d['name']) <= key(c['name']) or key(c['name']) <= key(d['name']))]
        if len(match) != 1: continue
        c = match[0]
        for k in ('opening', 'add', 'wd', 'share', 'closing'): c[k] = r2(c[k] + d[k])
        c['gross'] = c['gross'] and d['gross']; out.remove(d)
    booked = r2(sum(x['share'] for x in out))
    value = r2(contra + (0 if in_books else profit))          # what the Balance Sheet still needs besides ledger balances
    pending = 0.0 if already else r2(profit - booked)
    single = [x for x in out if x['kind'] == 'CAPITAL']
    if len(single) == 1 and pending:                           # sole owner: show the profit in that account
        x = single[0]; x['share'] = r2(x['share'] + pending); x['closing'] = r2(x['closing'] + pending)
        value = r2(value - pending); pending = 0.0
    if value or pending:
        opening = r2(-sum((led[r['name']].get('opening' if year == 'cy' else 'py_opening', 0) or 0) for r in other))
        net = r2(value - opening - pending)
        label = 'Profit & Loss A/c (not yet transferred to capital)' if pending else 'Profit & Loss A/c balance'
        out.append(dict(name=label, kind='OTHER', opening=opening, add=max(net, 0.0), wd=max(-net, 0.0), share=pending, closing=value, gross=True))
    return out

def partner_limits(m):
    """Section 40(b) remuneration ceiling (Finance Act 2024 slabs) on book profit."""
    rem = m['lines'].get("Partners' remuneration", 0)
    bp = r2(m['pbt'] + rem)
    limit = r2(max(300000, 0.9 * min(bp, 600000)) + 0.6 * max(bp - 600000, 0)) if bp > 0 else 300000.0
    return dict(book_profit=bp, paid=rem, limit=limit, excess=r2(max(rem - limit, 0)),
                note="Book profit here is the accounting figure before remuneration; adjust for tax disallowances. "
                     "Also check deed authorisation, 12% interest ceiling and TDS under section 194T.")

def exceptions(m, py, cfg):
    ex = []
    def add(sev, title, text): ex.append(dict(sev=sev, title=title, text=text))
    for r in m['rows']:
        n, a, c = r['name'], r['amt'], r['head']
        if c == 'CASH' and a < 0: add('High', 'Negative cash balance', f"{n}: {money(a)}. Check unrecorded receipts or wrong entry dates.")
        if H[c]['side'] == 'E' and a < 0: add('Medium', 'Expense with credit balance', f"{n}: {money(-a)} Cr. Check reversal or misposting.")
        if H[c]['side'] == 'I' and a > 0: add('Medium', 'Income with debit balance', f"{n}: {money(a)} Dr.")
        if H[c]['side'] == 'A' and c not in ('FA',) and not is_stock(c) and a < 0: add('Medium', 'Asset with credit balance', f"{n}: {money(-a)} Cr.")
        if c == 'CASH' and a > 200000: add('Medium', 'High cash balance', f"{n}: {money(a)}. Obtain cash verification certificate.")
        if c == 'DONATION' or c == 'FESTIVAL': add('Low', 'Review for tax allowability', f"{n}: {money(a)}")
        if 'suspense' in n.lower(): add('High', 'Suspense balance', f"{n}: {money(abs(a))}. Identify before signing.")
        if H[c]['side'] in 'IE' and abs(a) >= 100000 and abs(a) % 50000 == 0: add('Low', 'Large round-figure balance', f"{n}: {money(abs(a))}. Verify supporting documents.")
    if py:
        for ln in INCOME_LINES + EXPENSE_LINES + ["Trade receivables", "Trade payables", "Inventories"]:
            a, b = m['lines'].get(ln, 0), py['lines'].get(ln, 0)
            if b and abs(a - b) >= 50000 and abs(a - b) / abs(b) >= 0.25:
                add('Medium', 'Significant variance', f"{ln}: {money(b)} to {money(a)} ({(a-b)/abs(b)*100:+.1f}%).")
    book = fixed_assets(m, cfg)
    for b in book:
        if b['dep'] < 0: add('High', 'Fixed asset movement missing', f"{b['name']}: closing exceeds opening. Enter additions.")
    td, dep = r2(sum(b['dep'] for b in book)), m['heads'].get('DEP', 0)
    if abs(td - dep) > 1: add('High', 'Depreciation does not tie', f"Fixed asset schedule {money(td)}, ledger {money(dep)}. Check additions and sales.")
    for x in cfg.get('msme', []):
        if float(x.get('overdue', 0) or 0) > 0:
            add('High', 'MSME dues beyond time limit', f"{x['name']} ({x.get('category')}): {money(float(x['overdue']))}. Disclose and review tax disallowance.")
    if cfg['client'].get('type') == 'Partnership Firm':
        p = partner_limits(m)
        if p['excess']: add('High', 'Remuneration exceeds ceiling', f"Excess {money(p['excess'])} over {money(p['limit'])}.")
    order = {'High': 0, 'Medium': 1, 'Low': 2}
    return sorted(ex, key=lambda e: order[e['sev']])

def money(v):
    """Indian digit grouping, negatives in brackets."""
    s = f"{abs(v):.2f}"; i, d = s.split('.')
    if len(i) > 3:
        head, tail = i[:-3], i[-3:]
        head = re.sub(r'(\d)(?=(\d\d)+$)', r'\1,', head); i = head + ',' + tail
    return f"({i}.{d})" if v < -0.004 else f"{i}.{d}"

def borrow_split(x, line):
    """Secured / unsecured totals of a borrowing line."""
    out = {'Secured loans': 0.0, 'Unsecured loans': 0.0}
    for _, a, c in x['notes'].get(line, []):
        out['Unsecured loans' if c.startswith('UL_') else 'Secured loans'] = r2(out['Unsecured loans' if c.startswith('UL_') else 'Secured loans'] + a)
    return out

BORROWINGS = ('Long-term borrowings', 'Short-term borrowings')

def has_py(data): return any(l.get('py') for l in data['ledgers'])

def compute(data, cfg):
    m = build(data, cfg, 'cy')
    py = build(data, cfg, 'py') if has_py(data) else None
    checks = []
    def chk(name, ok, detail=''): checks.append(dict(name=name, ok=bool(ok), detail=detail))
    chk('All ledgers with balances are mapped', not m['unmapped'], ', '.join(m['unmapped'][:10]))
    chk('Trial balance tallies', abs(m['tb_diff']) < 0.01, '' if abs(m['tb_diff']) < 0.01 else f"Difference {money(m['tb_diff'])}")
    chk('Balance Sheet agrees', abs(m['total_a'] - m['total_l']) < 0.01, f"Assets {money(m['total_a'])} / Funds and liabilities {money(m['total_l'])}")
    share = r2(sum(x['share'] for x in m['capital']))
    chk('Profit or loss shown separately in capital account', abs(share - m['profit']) < 0.01,
        '' if abs(share - m['profit']) < 0.01 else f"Enter each owner's share under Adjustments. Shown {money(share)}, profit {money(m['profit'])}.")
    chk('Capital schedule adds across', all(abs(x['opening'] + x['add'] - x['wd'] + x['share'] - x['closing']) < 0.01 for x in m['capital']))
    chk('Notes agree with face of statements', all(abs(sum(a for _, a, _ in m['notes'].get(l, [])) - v) < 0.01 for l, v in m['lines'].items()))
    if py:
        chk('Previous year Balance Sheet agrees', abs(py['total_a'] - py['total_l']) < 0.01,
            f"Difference {money(py['total_a'] - py['total_l'])}")
    return m, py, checks

def fa_grouped(m, cfg):
    """Fixed asset schedule with grouped ledgers shown as one line."""
    out, mg = {}, cfg.get('merges', {})
    for b in fixed_assets(m, cfg):
        n = mg.get(b['name'], {}).get('name', b['name'])
        t = out.setdefault(n, dict(name=n, opening=0.0, add=0.0, sale=0.0, dep=0.0, closing=0.0))
        for k in ('opening', 'add', 'sale', 'dep', 'closing'): t[k] = r2(t[k] + b[k])
    return list(out.values())

CAP_KEYS = ('opening', 'add', 'share', 'wd', 'closing')
def capital_totals(x):
    return {k: r2(sum(c[k] for c in x['capital'])) for k in CAP_KEYS}

def totals_only(cfg): return cfg['client'].get('capital_view', 'Totals only') != 'Owner-wise'

def capital_lines(cy, py=None):
    """(label, current, previous, key) for the totals-only capital account."""
    a, b = capital_totals(cy), capital_totals(py) if py else None
    loss = a['share'] < 0
    spec = [('Opening balance', 'opening', 1), ('Add: Additions during the year', 'add', 1),
            ('Less: Loss for the year' if loss else 'Add: Profit for the year', 'share', -1 if loss else 1),
            ('Less: Withdrawals during the year', 'wd', 1), ('Closing balance', 'closing', 1)]
    hide = ('opening', 'add', 'wd') if py and not py['open_known'] else ()
    return [(n, r2(a[k] * s), None if k in hide else r2(b[k] * s) if b else 0.0, k) for n, k, s in spec]

def trial_balance(data, cfg, m, py):
    """Closing trial balance of both years, grouped by statement line. Debit = +."""
    merges, caps = cfg.get('merges', {}), totals_only(cfg)
    items = {}
    def put(line, side, name, col, amt):
        it = items.setdefault(name if line != "Owners' capital account" else ('cap', name), dict(line=line, side=side, name=name, cy=0.0, py=0.0))
        it[col] = r2(it[col] + amt)
    for col, x in (('cy', m), ('py', py)):
        if not x: continue
        total = 0.0
        for r in x['rows']:
            c, n = r['head'], r['name']
            amt = r['amt']
            if is_stock(c): amt = r['opening'] if col == 'cy' else py_open(data, cfg, n)
            total = r2(total + amt)
            if c in CAP_HEADS:
                put("Owners' capital account", 'L', "Owners' capital account (total)" if caps else n, col, amt)
            else:
                put('Inventories (opening stock)' if is_stock(c) else H[c]['line'], H[c]['side'], merges.get(n, {}).get('name', n), col, amt)
        if x['in_books'] and abs(total) >= 0.01:
            put('Profit transferred to capital', 'E', 'Profit already credited to capital (contra)', col, r2(x['profit']))
    order = {'L': 0, 'A': 1, 'I': 2, 'E': 3}
    seq = L_ORDER + ['Inventories (opening stock)'] + A_ORDER + INCOME_LINES + EXPENSE_LINES + APPROP_LINES + TAX_LINES
    groups = {}
    for it in items.values():
        if it['cy'] or it['py']: groups.setdefault(it['line'], []).append(it)
    out = [dict(line=l, rows=v) for l, v in sorted(groups.items(),
           key=lambda g: (order[g[1][0]['side']], seq.index(g[0]) if g[0] in seq else 99))]
    tot = [0.0, 0.0, 0.0, 0.0]
    for g in out:
        for it in g['rows']:
            it['v'] = [max(it['cy'], 0.0), max(-it['cy'], 0.0), max(it['py'], 0.0), max(-it['py'], 0.0)]
        g['v'] = [r2(sum(it['v'][i] for it in g['rows'])) for i in range(4)]
        tot = [r2(tot[i] + g['v'][i]) for i in range(4)]
    return dict(groups=out, total=tot)
