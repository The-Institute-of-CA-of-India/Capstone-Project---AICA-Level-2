"""Generate a fully consistent synthetic Zerodha-format data set for TradeBooks demos and tests.

Every figure is invented (fictitious client, scrips and ISINs) but internally consistent:
opening holdings -> FIFO trades -> Tax P&L exits -> closing holdings; broker ledger = trades + charges + funds;
contract note for every trade date. Usage:  python make_demo_data.py <output_folder> [--seed 82]
"""
import argparse, datetime as dt, random
from pathlib import Path
from collections import defaultdict
from openpyxl import Workbook

CLIENT, UCC, PAN = 'DEMO TRADERS HUF', 'DEMO01', 'AAAHD0000X'
FY0, FY1 = dt.date(2025, 4, 1), dt.date(2026, 3, 31)
SCRIPS = [('ARAVALI', 'Aravali Cement', 'INE00AR01011', 620), ('BHARATCAB', 'Bharat Cables', 'INE00BC01012', 1180),
          ('CHAMBALFIN', 'Chambal Finance', 'INE00CF01013', 845), ('DESERTPWR', 'Desert Power', 'INE00DP01014', 312),
          ('EKTAPHARM', 'Ekta Pharma', 'INE00EP01015', 1540), ('GANGAFOOD', 'Ganga Foods', 'INE00GF01016', 455),
          ('HAWAMAHAL', 'Hawa Mahal Hotels', 'INE00HM01017', 268), ('INDUSSOFT', 'Indus Software', 'INE00IS01018', 2210),
          ('JAIPURGEM', 'Jaipur Gems', 'INE00JG01019', 975), ('KOTAAUTO', 'Kota Auto Parts', 'INE00KA01010', 1365),
          ('LAKECITY', 'Lake City Realty', 'INE00LC01011', 188), ('MARUDHAR', 'Marudhar Textiles', 'INE00MT01012', 734),
          ('NIRMALBANK', 'Nirmal Bank', 'INE00NB01013', 412), ('PINKCITYIT', 'Pink City Infotech', 'INE00PC01014', 1890)]
SECTOR = ['CEMENT', 'ENGINEERING', 'FINANCIAL SERVICES', 'POWER', 'PHARMA', 'FMCG', 'HOSPITALITY', 'SOFTWARE SERVICES', 'GEMS & JEWELLERY',
          'AUTOMOBILE', 'REAL ESTATE', 'TEXTILES', 'FINANCIAL SERVICES', 'SOFTWARE SERVICES']
FNO_UNDERLYING = [('ARAVALI', 1000), ('BHARATCAB', 500), ('EKTAPHARM', 350), ('INDUSSOFT', 250), ('KOTAAUTO', 400), ('PINKCITYIT', 300)]
MON = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']

def r2(x): return round(x + 1e-9, 2)

def charges(kind, side, value):
    """Indicative Zerodha-like charges. kind: DEL, INTRA, OPT, FUT. Returns dict by head."""
    c = {'Brokerage': 0.0, 'Exchange Transaction Charges': 0.0, 'SEBI Turnover Fees': 0.0, 'Stamp Duty': 0.0, 'Securities Transaction Tax': 0.0}
    if kind == 'DEL':
        c['Securities Transaction Tax'] = round(value * 0.001); c['Exchange Transaction Charges'] = value * 0.0000297
        c['Stamp Duty'] = round(value * 0.00015) if side == 'buy' else 0.0
    elif kind == 'INTRA':
        c['Brokerage'] = min(20.0, value * 0.0003); c['Exchange Transaction Charges'] = value * 0.0000297
        c['Securities Transaction Tax'] = round(value * 0.00025) if side == 'sell' else 0.0
        c['Stamp Duty'] = round(value * 0.00003) if side == 'buy' else 0.0
    elif kind == 'OPT':
        c['Brokerage'] = 20.0; c['Exchange Transaction Charges'] = value * 0.0003503
        c['Securities Transaction Tax'] = round(value * 0.001) if side == 'sell' else 0.0
        c['Stamp Duty'] = round(value * 0.00003) if side == 'buy' else 0.0
    elif kind == 'FUT':
        c['Brokerage'] = 20.0; c['Exchange Transaction Charges'] = value * 0.0000173
        c['Securities Transaction Tax'] = round(value * 0.0002) if side == 'sell' else 0.0
        c['Stamp Duty'] = round(value * 0.00002) if side == 'buy' else 0.0
    c['SEBI Turnover Fees'] = value * 0.000001
    c['Integrated GST'] = 0.18 * (c['Brokerage'] + c['Exchange Transaction Charges'] + c['SEBI Turnover Fees'])
    return c

def tdays():
    d = FY0; out = []
    while d <= FY1:
        if d.weekday() < 5: out.append(d)
        d += dt.timedelta(days=1)
    return out

def generate(seed=82):
    rnd = random.Random(seed)
    price = {s[0]: float(s[3]) for s in SCRIPS}
    isin = {s[0]: s[2] for s in SCRIPS}
    lots = defaultdict(list)                      # symbol -> [date, qty, price]
    # ---- opening holdings: one lot per scrip (single price so Tally FIFO == broker FIFO)
    opening = []
    for i, (sym, _, _, p) in enumerate(SCRIPS[:10]):
        q = rnd.choice([100, 150, 200, 250, 300, 400, 500])
        cost = r2(p * rnd.uniform(0.70, 0.95)); dte = dt.date(2023, 6, 1) + dt.timedelta(days=rnd.randint(0, 600))
        lots[sym].append([dte, q, cost]); opening.append((sym, q, cost))
    days = tdays(); trade_days = sorted(rnd.sample(days, 96))
    trades, exits, cn_days = [], [], defaultdict(lambda: {'eq_net': 0.0, 'chg': defaultdict(float), 'rows': []})
    fo_chg_day = defaultdict(lambda: defaultdict(float)); fo_net_day = defaultdict(float)
    tid = [5000000]
    def trade(d, sym, side, q, p, kind):
        tid[0] += 1
        trades.append({'Symbol': sym, 'ISIN': isin[sym], 'Trade Date': d.isoformat(), 'Exchange': 'NSE', 'Segment': 'EQ', 'Series': 'EQ',
                       'Trade Type': side, 'Auction': False, 'Quantity': float(q), 'Price': p, 'Trade ID': str(tid[0]),
                       'Order ID': str(1100000000000000 + tid[0]), 'Order Execution Time': f'{d.isoformat()}T{rnd.randint(9,15):02d}:{rnd.randint(0,59):02d}:{rnd.randint(0,59):02d}'})
        ch = charges(kind, side, q * p); day = cn_days[d]
        for k, v in ch.items(): day['chg'][k] += v
        day['rows'].append((tid[0], sym, side, q, p))
        return ch
    snap = {}
    for d in trade_days:
        snap[d] = {s_: sum(l[1] for l in lots[s_]) for s_ in list(lots)}
        for s in price: price[s] = r2(max(price[s] * rnd.uniform(0.985, 1.022), 20))
        day = cn_days[d]
        # delivery buys
        for sym in rnd.sample(list(price), rnd.randint(1, 2)):
            q = rnd.choice([25, 50, 75, 100, 150, 200]); p = price[sym]
            trade(d, sym, 'buy', q, p, 'DEL'); lots[sym].append([d, q, p]); day['eq_net'] -= q * p
        # delivery sells (FIFO), only from available stock
        held = [s for s in lots if sum(l[1] for l in lots[s]) > 0]
        for sym in rnd.sample(held, min(len(held), rnd.randint(1, 2))):
            avail = sum(l[1] for l in lots[sym]); q = min(avail, rnd.choice([25, 50, 100, 150, 200]))
            p = r2(price[sym] * rnd.uniform(1.0, 1.03)); trade(d, sym, 'sell', q, p, 'DEL'); day['eq_net'] += q * p
            left = q
            while left > 0:
                lot = lots[sym][0]; take = min(left, lot[1])
                hd = (d - lot[0]).days
                seg = 'Equity - Long Term' if hd > 365 else 'Equity - Short Term'
                exits.append({'block': seg, 'Symbol': sym, 'ISIN': isin[sym], 'Entry Date': lot[0].isoformat(), 'Exit Date': d.isoformat(),
                              'Quantity': take, 'Buy Value': r2(take * lot[2]), 'Sell Value': r2(take * p), 'Profit': r2(take * p - take * lot[2]),
                              'Period of Holding': hd, 'Turnover': 0})
                lot[1] -= take; left -= take
                if lot[1] == 0: lots[sym].pop(0)
        # intraday round trips
        for sym in rnd.sample(list(price), rnd.randint(0, 2)):
            q = rnd.choice([50, 100, 200, 300]); b = price[sym]; s_ = r2(b * rnd.uniform(0.985, 1.018))
            trade(d, sym, 'buy', q, b, 'INTRA'); trade(d, sym, 'sell', q, s_, 'INTRA')
            exits.append({'block': 'Equity - Intraday', 'Symbol': sym, 'ISIN': isin[sym], 'Entry Date': d.isoformat(), 'Exit Date': d.isoformat(),
                          'Quantity': q, 'Buy Value': r2(q * b), 'Sell Value': r2(q * s_), 'Profit': r2(q * s_ - q * b), 'Period of Holding': 0,
                          'Turnover': abs(r2(q * s_ - q * b))})
            day['eq_net'] += q * s_ - q * b
    # ---- F&O round trips (entry and exit on trade days, same month)
    fno_days = [d for d in days]
    for k in range(48):
        d0 = rnd.choice(fno_days[:-15]); d1 = min(d0 + dt.timedelta(days=rnd.randint(1, 12)), FY1)
        while d1.weekday() >= 5: d1 -= dt.timedelta(days=1)
        if d1 <= d0: d1 = d0 + dt.timedelta(days=1)
        und, lot = rnd.choice(FNO_UNDERLYING); exp = f'{str(d1.year)[2:]}{MON[d1.month - 1]}'
        if k % 4 == 3:
            kind = 'FUT'; sym = f'{und}{exp}FUT'; q = lot; px0 = float(SCRIPS[[s[0] for s in SCRIPS].index(und)][3]) * rnd.uniform(0.9, 1.3)
            px1 = px0 * rnd.uniform(0.93, 1.03)
        else:
            kind = 'OPT'; strike = int(round(float(SCRIPS[[s[0] for s in SCRIPS].index(und)][3]) * rnd.uniform(0.9, 1.2), -1))
            sym = f'{und}{exp}{strike}{rnd.choice(["CE", "PE"])}'; q = lot * rnd.choice([2, 3, 4]); px0 = rnd.uniform(12, 60); px1 = px0 * rnd.uniform(0.15, 1.45)
        px0, px1 = r2(px0), r2(px1); long = rnd.random() < 0.8
        bv, sv = (q * px0, q * px1) if long else (q * px1, q * px0)
        bdate, sdate = (d0, d1) if long else (d1, d0)
        for side, dd, val in (('buy', bdate, bv), ('sell', sdate, sv)):
            ch = charges(kind, side, val)
            for h, v in ch.items(): fo_chg_day[dd][h] += v
            fo_net_day[dd] += val if side == 'sell' else -val
        exits.append({'block': 'F&O', 'Symbol': sym, 'Entry Date': d0.isoformat(), 'Exit Date': d1.isoformat(), 'Quantity': q,
                      'Buy Value': r2(bv), 'Sell Value': r2(sv), 'Profit': r2(sv - bv), 'Turnover': abs(r2(sv - bv)), 'kind': kind})
    # ---- F&O positions open on 1 April (entered last year, MTM settled last year) and on 31 March
    open_start, open_end = [], []
    for und, lot, mtm, exit_px_mult, exd in (('BHARATCAB', 500, -18500.0, 0.97, '2025-04-17'), ('KOTAAUTO', 400, 9600.0, 1.01, '2025-04-24')):
        p0 = float(SCRIPS[[s[0] for s in SCRIPS].index(und)][3]); sym = f'{und}25APRFUT'
        entry = r2(p0); exit_ = r2(p0 * exit_px_mult); prof = r2((exit_ - entry) * lot)
        d1 = dt.date.fromisoformat(exd)
        exits.append({'block': 'F&O', 'Symbol': sym, 'Entry Date': '2025-03-27', 'Exit Date': exd, 'Quantity': lot, 'Buy Value': r2(entry * lot),
                      'Sell Value': r2(exit_ * lot), 'Profit': prof, 'Turnover': abs(prof), 'kind': 'FUT'})
        ch = charges('FUT', 'sell', exit_ * lot)
        for h, v in ch.items(): fo_chg_day[d1][h] += v
        fo_net_day[d1] += prof - mtm          # MTM already settled in previous year
        open_start.append([sym, '2025-03-27', 'NSE', 'FUT', lot, entry, r2(entry + mtm / lot), mtm])
    for und, lot, mtm in (('INDUSSOFT', 250, 31250.0), ('EKTAPHARM', 350, -12950.0), ('PINKCITYIT', 300, 22800.0)):
        p0 = float(SCRIPS[[s[0] for s in SCRIPS].index(und)][3]); sym = f'{und}26APRFUT'; entry = r2(p0 * 1.05)
        d0 = dt.date(2026, 3, 27); ch = charges('FUT', 'buy', entry * lot)
        for h, v in ch.items(): fo_chg_day[d0][h] += v
        fo_net_day[FY1] += mtm
        open_end.append([sym, '2026-03-27', 'NSE', 'FUT', lot, entry, r2(entry + mtm / lot), mtm])
    # ---- securities lending (SLB) fee income credited in broker ledger
    slb = [(dt.date(2025, m, 20), r2(rnd.uniform(1800, 6500))) for m in (5, 7, 9, 11)] + [(dt.date(2026, 2, 18), r2(rnd.uniform(1800, 6500)))]
    # ---- dividends (paid to bank) on scrips held at ex-date
    divs = []
    cands = [(d, s_, q) for d, m in snap.items() for s_, q in m.items() if q > 0 and FY0 + dt.timedelta(days=30) < d < FY1 - dt.timedelta(days=30)]
    used = set()
    for d_, sym, q in sorted(rnd.sample(cands, min(40, len(cands)))):
        if sym in used or len(used) >= 10: continue
        used.add(sym); dte = d_
        dps = rnd.choice([2, 3.5, 5, 8, 10, 12.5]); divs.append({'Symbol': sym, 'ISIN': isin[sym], 'Ex-date': dte.isoformat(), 'Quantity': q,
                                                               'Dividend Per Share': dps, 'Net Dividend Amount': r2(q * dps)})
    # dividends need holdings at ex-date: recompute qty from history is complex; use quantity field as reported by broker (synthetic)
    # ---- other debits / credits (through broker)
    other = []
    for e in exits:
        if e['block'] in ('Equity - Short Term', 'Equity - Long Term'):
            key = (e['Exit Date'], e['Symbol'])
            if key not in {(o['date'], o['sym']) for o in other}:
                dd = dt.date.fromisoformat(e['Exit Date'])
                other.append({'Particulars': f"DP Charges for Sale of {e['Symbol']} on {dd.strftime('%d/%m/%Y')}", 'Posting Date': e['Exit Date'],
                              'Debit': 15.34, 'Credit': 0.0, 'date': e['Exit Date'], 'sym': e['Symbol']})
    for q in ('2025-07-07', '2025-10-06', '2026-01-05'):
        other.append({'Particulars': f'AMC for Demat Account for quarter ending {q}', 'Posting Date': q, 'Debit': 88.5, 'Credit': 0.0, 'date': q, 'sym': ''})
    other.append({'Particulars': 'Delayed payment charges for September - 2025', 'Posting Date': '2025-10-08', 'Debit': 42.75, 'Credit': 0.0, 'date': '2025-10-08', 'sym': ''})
    # ---- closing holdings
    closing = []
    for sym, _, _, _ in SCRIPS:
        q = sum(l[1] for l in lots[sym])
        if q:
            cost = sum(l[1] * l[2] for l in lots[sym]); avg = cost / q
            cp = r2(avg * 0.88) if sym in ('LAKECITY', 'DESERTPWR') else r2(max(price[sym], avg * 1.04))
            closing.append((sym, q, avg, cp))
    return locals()

# ------------------------------------------------------------------ writers
def hdr_block(ws, rows):
    for r in rows: ws.append(r)

def write_all(g, out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    period = f'from {g["FY0"] if "FY0" in g else FY0} to {FY1}'
    # ---------- per-day charges (rounded per head) -> used identically in ledger, contract notes and Tax P&L summary
    eqc = {d: {k: round(v, 2) for k, v in day['chg'].items()} for d, day in g['cn_days'].items()}
    foc = {d: {k: round(v, 2) for k, v in c.items()} for d, c in g['fo_chg_day'].items()}
    heads = ['Brokerage', 'Exchange Transaction Charges', 'SEBI Turnover Fees', 'Stamp Duty', 'Securities Transaction Tax', 'Integrated GST']
    eq_tot = {h: r2(sum(c.get(h, 0) for c in eqc.values())) for h in heads}
    fo_tot = {h: r2(sum(c.get(h, 0) for c in foc.values())) for h in heads}
    # ---------- Tax P&L
    wb = Workbook(); ws = wb.active; ws.title = f'Tradewise Exits from {FY0}'
    hdr_block(ws, [["View Zerodha's guide on using tax reports for filing."], ['Client ID', UCC], ['Client Name', CLIENT], ['PAN', PAN],
                   [f'Tradewise Exits from {FY0} to {FY1}'], ['']])
    eq_h = ['Symbol', 'ISIN', 'Entry Date', 'Exit Date', 'Quantity', 'Buy Value', 'Sell Value', 'Profit', 'Period of Holding', 'Fair Market Value',
            'Taxable Profit', 'Turnover', 'Brokerage', 'Exchange Transaction Charges', 'IPFT', 'SEBI Charges', 'CGST', 'SGST', 'IGST', 'Stamp Duty', 'STT']
    fo_h = ['Symbol', 'Entry Date', 'Exit Date', 'Quantity', 'Buy Value', 'Sell Value', 'Profit', 'Turnover', 'Brokerage', 'Exchange Transaction Charges',
            'IPFT', 'SEBI Charges', 'CGST', 'SGST', 'IGST', 'Stamp Duty', 'STT']
    for blk in ('Equity - Intraday', 'Equity - Short Term', 'Equity - Long Term', 'Equity - Buyback', 'Non Equity'):
        ws.append([blk]); ws.append(eq_h)
        for e in [x for x in g['exits'] if x['block'] == blk]:
            ws.append([e['Symbol'], e['ISIN'], e['Entry Date'], e['Exit Date'], e['Quantity'], e['Buy Value'], e['Sell Value'], e['Profit'],
                       e['Period of Holding'], 0, e['Profit'], e['Turnover'], 0, 0, 0, 0, 0, 0, 0, 0, 0])
    ws.append(['Mutual Funds']); ws.append(eq_h[:12])
    for blk in ('F&O', 'Currency', 'Commodity'):
        ws.append([blk]); ws.append(fo_h)
        for e in [x for x in g['exits'] if x['block'] == blk]:
            ws.append([e['Symbol'], e['Entry Date'], e['Exit Date'], e['Quantity'], e['Buy Value'], e['Sell Value'], e['Profit'], e['Turnover']] + [0] * 9)
    ex = g['exits']
    intra = [e for e in ex if e['block'] == 'Equity - Intraday']; st = [e for e in ex if e['block'] == 'Equity - Short Term']
    lt = [e for e in ex if e['block'] == 'Equity - Long Term']; fo = [e for e in ex if e['block'] == 'F&O']
    oth_eq = -r2(sum(o['Debit'] - o['Credit'] for o in g['other']))
    s2 = wb.create_sheet('Equity and Non Equity')
    hdr_block(s2, [['Client ID', UCC], ['Client Name', CLIENT], ['PAN', PAN], [f'Taxpnl Statement for Equity from {FY0} to {FY1}'], ['Realized Profit Breakdown'],
                   ['Intraday/Speculative profit', r2(sum(e['Profit'] for e in intra))], ['Short Term profit', r2(sum(e['Profit'] for e in st))],
                   ['Long Term profit', r2(sum(e['Profit'] for e in lt))], ['Non Equity profit', 0], ['Turnover Breakdown'],
                   ['Intraday/Speculative turnover', r2(sum(e['Turnover'] for e in intra))], ['Charges'], ['Account Head', 'Amount']])
    for h in heads: s2.append([f'{h} - Z' if h != 'IPFT' else h, eq_tot[h]])
    s2.append(['Other Charges']); s2.append(['Other Credits & Debits', oth_eq])
    s3 = wb.create_sheet('Mutual Funds'); hdr_block(s3, [['Client ID', UCC], ['Client Name', CLIENT], ['PAN', PAN], ['Taxpnl Statement for Mutual Funds'], ['Realized Profit Breakdown'], ['Short Term profit Equity', 0]])
    s4 = wb.create_sheet('F&O')
    opt = [e for e in fo if e['kind'] == 'OPT']; fut = [e for e in fo if e['kind'] == 'FUT']
    hdr_block(s4, [['Client ID', UCC], ['Client Name', CLIENT], ['PAN', PAN], [f'Taxpnl Statement for F&O from {FY0} to {FY1}'], ['Realized Profit Breakdown'],
                   ['Options Realized Profit', r2(sum(e['Profit'] for e in opt))], ['Futures Realized Profit', r2(sum(e['Profit'] for e in fut))],
                   ['Turnover Breakdown'], ['Options Turnover', r2(sum(e['Turnover'] for e in opt))], ['Futures Turnover', r2(sum(e['Turnover'] for e in fut))],
                   ['Charges'], ['Account Head', 'Amount']])
    for h in heads: s4.append([f'{h} - Z', fo_tot[h]])
    s4.append(['Other Charges']); s4.append(['Other Credits & Debits', 0])
    for nm in ('Currency', 'Commodity'):
        x = wb.create_sheet(nm); hdr_block(x, [['Client ID', UCC], [f'Taxpnl Statement for {nm}'], ['Realized Profit Breakdown'], ['Options Realized Profit', 0], ['Futures Realized Profit', 0]])
    s5 = wb.create_sheet('Other Debits and Credits')
    hdr_block(s5, [['Client ID', UCC], ['Client Name', CLIENT], ['PAN', PAN], [f'Other Debits and Credits for all segments from {FY0} to {FY1}'], ['Equity'],
                   ['Particulars', 'Posting Date', 'Debit', 'Credit']])
    for o in sorted(g['other'], key=lambda o: o['date']): s5.append([o['Particulars'], o['Posting Date'], o['Debit'], o['Credit']])
    for nm, rows_ in ((f'Open Positions as of {FY1}', g['open_end']), (f'Open Positions as of {FY0}', g['open_start'])):
        x = wb.create_sheet(nm)
        for seg in ('F&O', 'Currency', 'Commodity'):
            x.append([f'Open Positions for {seg}']); x.append(['Symbol', 'Trade Date', 'Exchange', 'Instrument Type', 'Open Quantity', 'Average Price', 'Previous Closing Price', 'Unrealized Profit'])
            if seg == 'F&O':
                for rr in rows_: x.append(rr)
    s6 = wb.create_sheet('Equity Dividends')
    hdr_block(s6, [['Client ID', UCC], [f'Equity Dividends from {FY0} to {FY1}'], [''], ['Symbol', 'ISIN', 'Ex-date', 'Quantity', 'Dividend Per Share', 'Net Dividend Amount']])
    for dv in sorted(g['divs'], key=lambda x: x['Ex-date']): s6.append(list(dv.values()))
    # ---------- ledger
    opening_bal = 500000.0
    lines = []
    alld = sorted(set(eqc) | set(foc) | set(g['fo_net_day']) | {dt.date.fromisoformat(o['date']) for o in g['other']} | {d for d, _ in g['slb']})
    sett = 2025063
    for d in alld:
        if d in g['cn_days']:
            sett += 1
            net = r2(g['cn_days'][d]['eq_net']) - r2(sum(eqc[d].values()))
            lines.append((d, f'Net settlement for Equity with settlement number: {sett}', 'NSE-EQ - Z', 'Book Voucher', net))
        if d in foc or d in g['fo_net_day']:
            net = r2(g['fo_net_day'].get(d, 0.0)) - r2(sum(foc.get(d, {}).values()))
            lines.append((d, 'Net obligation for Equity F&O', 'NSE-F&O - Z', 'Book Voucher', net))
            lines.append((d, 'Span margin blocked for NSE F&O', 'NSE-F&O - Z', 'Delivery Voucher', -85000.0))
            lines.append((d, 'Span margin reversed for NSE F&O', 'NSE-F&O - Z', 'Delivery Voucher', 85000.0))
        for sd, amt in g['slb']:
            if sd == d:
                lines.append((d, f'Net settlement for SLB with settlement number: SLB{d.strftime("%y%m%d")}', 'NSE-EQ - Z', 'Book Voucher', amt))
        for o in g['other']:
            if o['date'] == d.isoformat():
                lines.append((d, o['Particulars'], 'NSE-EQ - Z', 'Journal Entry', -o['Debit'] + o['Credit']))
    # funds: keep the running balance sensible
    bal = opening_bal; final = []; ref = 0
    for d, p, cc, vt, amt in sorted(lines, key=lambda x: x[0]):
        if bal + amt < -50000:
            ref += 1; add = float(int((-(bal + amt) + 300000) / 50000) * 50000)
            final.append((d, f'Funds added using UPI from {UCC} with reference number UPIREF{ref:04d}', 'NSE-EQ - Z', 'Bank Receipts', add)); bal += add
        final.append((d, p, cc, vt, amt)); bal += amt
        if bal > 1500000:
            ref += 1; w = float(int((bal - 400000) / 50000) * 50000)
            final.append((d, f'Payout of {w:.1f}/- to DEMO BANK XXXXXXX1234 A/C number as per withdrawal request made on {d} with reference number PAYREF{ref:04d}',
                          'NSE-EQ - Z', 'Bank Payments', -w)); bal -= w
    wb2 = Workbook(); L = wb2.active; L.title = 'Equity'
    hdr_block(L, [["View Zerodha's guide on using tax reports for filing."], ['Client ID', UCC], [f'Ledger for Equity from {FY0} to {FY1}'], [''],
                  ['Particulars', 'Posting Date', 'Cost Center', 'Voucher Type', 'Debit', 'Credit', 'Net Balance'], ['Opening Balance', '', '', '', '', '', opening_bal]])
    bal = opening_bal
    for d, p, cc, vt, amt in final:
        bal = r2(bal + amt); L.append([p, d.isoformat(), cc, vt, r2(-amt) if amt < 0 else 0.0, r2(amt) if amt > 0 else 0.0, bal])
    L.append(['Closing Balance', '', '', '', '', '', bal])
    lb = wb.create_sheet('Ledger Balances')
    hdr_block(lb, [[f'Ledger Balances from {FY0} to {FY1}'], ['Zerodha'], ['Opening Balance', opening_bal], ['Closing Balance', bal],
                   ['Zerodha Commodities Pvt Ltd'], ['Opening Balance', 0], ['Closing Balance', 0]])
    wb.save(out / f'taxpnl-{UCC}-2025_2026-Q1-Q4.xlsx'); wb2.save(out / f'ledger-{UCC}.xlsx')
    # ---------- tradebook
    wb3 = Workbook(); T = wb3.active; T.title = 'Equity'
    hdr_block(T, [["View Zerodha's guide on using tax reports for filing."], ['Client ID', UCC], [f'Tradebook for Equity from {FY0} to {FY1}'], ['']])
    cols = ['Symbol', 'ISIN', 'Trade Date', 'Exchange', 'Segment', 'Series', 'Trade Type', 'Auction', 'Quantity', 'Price', 'Trade ID', 'Order ID', 'Order Execution Time']
    T.append(cols)
    for t in g['trades']: T.append([t[c] for c in cols])
    wb3.save(out / f'tradebook-{UCC}-EQ.xlsx')
    # ---------- holdings (opening and closing)
    def holdings(asof, rows, fname):
        wb4 = Workbook(); H = wb4.active; H.title = 'Equity'
        inv = sum(q * a for _, q, a, _ in rows); pv = sum(q * c for _, q, _, c in rows)
        hdr_block(H, [['Client ID', UCC], [f'Equity Holdings Statement as on {asof}'], ['Summary'], ['Invested Value', r2(inv)], ['Present Value', r2(pv)],
                      ['Unrealized P&L', r2(pv - inv)], [''],
                      ['Symbol', 'ISIN', 'Sector', 'Quantity Available', 'Quantity Discrepant', 'Quantity Long Term', 'Quantity Pledged (Margin)',
                       'Quantity Pledged (Loan)', 'Average Price', 'Previous Closing Price', 'Unrealized P&L', 'Unrealized P&L Pct.']])
        names = [s[0] for s in SCRIPS]
        for sym, q, a, c in rows:
            H.append([sym, g['isin'][sym], SECTOR[names.index(sym)], float(q), 0.0, 0.0, 0.0, 0.0, a, c, r2(q * (c - a)), round((c - a) / a * 100, 4)])
        wb4.save(out / fname)
    holdings(str(FY1), g['closing'], f'holdings-{UCC}_31032026.xlsx')
    holdings(str(FY0 - dt.timedelta(days=1)), [(s, q, c, r2(c * 1.08)) for s, q, c in g['opening']], f'holdings-{UCC}_31032025.xlsx')
    # ---------- contract notes, one sheet per trade date
    wb5 = Workbook(); wb5.remove(wb5.active); n = 0
    for d in sorted(g['cn_days']):
        day = g['cn_days'][d]; c = eqc[d]; n += 1
        W = wb5.create_sheet(d.strftime('%d-%m-%Y'))
        hdr_block(W, [['CONTRACT NOTE CUM TAX INVOICE (Tax Invoice under Section 31 of GST Act)'], ['Zerodha Broking Limited (format sample - synthetic data)'],
                      ['CONTRACT NOTE NO: ', f'CCNT-25/26-{900000 + n}'], ['Trade Date:', d.strftime('%d-%m-%Y')], ['Name of the Client:', CLIENT],
                      ['PAN of Client:', PAN], ['UCC of Client:', UCC],
                      ['Order No.', 'Order Time.', 'Trade No.', 'Trade Time', 'Security/Contract Description', 'Buy(B) / Sell(S)', 'Quantity', 'Exchange',
                       'Gross Rate / Trade Price Per Unit (Rs)', 'Net Total (Before Levies) (Rs)'], ['Equity']])
        for tid, sym, side, q, p in day['rows']:
            W.append([str(1100000000000000 + tid), '', str(tid), '', f"{sym}/{g['isin'][sym]}", 'B' if side == 'buy' else 'S', q, 'NSE', p, r2(q * p * (1 if side == 'sell' else -1))])
        tot = r2(sum(c.values()))
        for k, v in (('Pay in/Pay out obligation (₹)', r2(day['eq_net'])), ('Taxable value of Supply (Brokerage) (₹)', -c.get('Brokerage', 0)),
                     ('Exchange transaction charges (₹)', -c.get('Exchange Transaction Charges', 0)), ('Clearing charges (₹)', 0), ('CGST (₹)', 0), ('SGST (₹)', 0),
                     ('IGST (@18% of Brok, SEBI, Trans & Clearing Charges) (₹)', -c.get('Integrated GST', 0)), ('Securities transaction tax (₹)', -c.get('Securities Transaction Tax', 0)),
                     ('SEBI turnover fees (₹)', -c.get('SEBI Turnover Fees', 0)), ('Stamp duty (₹)', -c.get('Stamp Duty', 0)),
                     ('Net amount receivable/(payable by client) (₹)', r2(r2(day['eq_net']) - tot))):
            W.append([k, v, v])
    wb5.save(out / f'{UCC}_contract_notes_{FY0}_{FY1}.xlsx')
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--seed', type=int, default=82); a = ap.parse_args()
    print('written to', write_all(generate(a.seed), a.out))
