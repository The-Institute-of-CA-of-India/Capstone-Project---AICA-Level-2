"""TradeBooks calculation engine.

Policy (FY 2025-26, configurable in Settings):
* Delivery equity (Zerodha 'Short Term', 'Long Term', 'Buyback' exits) = BUSINESS - stock-in-trade.
* Equity intraday = SPECULATIVE business (s.43(5)).
* F&O on recognised exchange = NON-SPECULATIVE business (proviso (d) to s.43(5)).
* Dividends = Income from Other Sources (shown as other income in books, excluded in tax bridge).
Zerodha Tax P&L trade-wise exits are the authoritative sales / cost-of-sales source (FIFO by broker);
the tradebook gives purchases; holdings at 31 March give closing quantities.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import pandas as pd

DELIVERY = ('DELIVERY_ST', 'DELIVERY_LT', 'BUYBACK')
BROKER = 'Zerodha Broking Ltd'
MTM_LED = 'MTM Settled on Open F&O Positions'
MARGIN_LED = 'Margin Blocked with Broker (F&O / MTF)'
LEDGER_GROUPS = {
    BROKER: 'Sundry Debtors',                      # regrouped in BS by sign
    'Capital Account': 'Capital Account',
    'Bank Account (Broker Payouts & Dividends)': 'Bank Accounts',
    'Purchase of Shares (Delivery)': 'Purchase Accounts',
    'Sale of Shares (Delivery)': 'Sales Accounts',
    'Purchase - IPO / Off-market / Corporate Action': 'Purchase Accounts',
    'Speculative Profit/Loss - Intraday Equity': 'Indirect Incomes',
    'F&O Profit/Loss - Options': 'Indirect Incomes',
    'F&O Profit/Loss - Futures': 'Indirect Incomes',
    'Dividend Income': 'Indirect Incomes',
    'Securities Transaction Tax': 'Indirect Expenses',
    'Brokerage': 'Transaction Charges - Contract Note',
    'Exchange Transaction Charges': 'Transaction Charges - Contract Note',
    'SEBI Turnover Fees': 'Transaction Charges - Contract Note',
    'IPFT Charges': 'Transaction Charges - Contract Note',
    'Stamp Duty on Securities': 'Transaction Charges - Contract Note',
    'GST on Brokerage & Charges': 'Transaction Charges - Contract Note',
    'Clearing Charges': 'Transaction Charges - Contract Note',
    'DP Charges': 'Other Broker Charges - Ledger',
    'Demat AMC Charges': 'Other Broker Charges - Ledger',
    'Pledge Charges': 'Other Broker Charges - Ledger',
    'Interest / Delayed Payment Charges - Broker': 'Other Broker Charges - Ledger',
    'Call & Trade / Other Broker Charges': 'Other Broker Charges - Ledger',
    'Payment Gateway Charges': 'Other Broker Charges - Ledger',
    'Smallcase Fees': 'Other Broker Charges - Ledger',
    'DDPI / Account Charges': 'Other Broker Charges - Ledger',
    'OFS / Buyback Order Charges': 'Other Broker Charges - Ledger',
    'Purchase - OFS (settled through broker)': 'Purchase Accounts',
    'Rounding Off - Broker Paise': 'Indirect Expenses',
    'MTM Settled on Open F&O Positions': 'Current Liabilities',
    'Margin Blocked with Broker (F&O / MTF)': 'Current Assets',
    'Other Credits from Broker': 'Indirect Incomes',
    'SLB Lending Fee Income (net)': 'Indirect Incomes',
}
EXPENSE_GROUPS = {'Indirect Expenses': 'Indirect Expenses', 'Transaction Charges - Contract Note': 'Indirect Expenses', 'Other Broker Charges - Ledger': 'Indirect Expenses'}   # group -> parent
CHARGE_MAP = {'Securities Transaction Tax': 'Securities Transaction Tax', 'Stamp Duty': 'Stamp Duty on Securities', 'IPFT': 'IPFT Charges',
              'Brokerage': 'Brokerage', 'Exchange Transaction Charges': 'Exchange Transaction Charges', 'Central GST': 'GST on Brokerage & Charges',
              'State GST': 'GST on Brokerage & Charges', 'Integrated GST': 'GST on Brokerage & Charges', 'SEBI Turnover Fees': 'SEBI Turnover Fees',
              'Clearing Charges': 'Clearing Charges'}

@dataclass
class Settings:
    entity_name: str = ''
    entity_type: str = 'HUF'          # Individual / HUF / Firm / LLP
    pan: str = ''
    delivery_treatment: str = 'BUSINESS'   # BUSINESS (stock-in-trade) or INVESTMENT
    stock_valuation: str = 'COST'     # COST (FIFO / broker average) or LCM = lower of cost or market, scrip-wise
    other_business_turnover: float = 0.0
    cash_receipts_pct: float | None = None   # % of aggregate receipts in cash (None = not provided)
    cash_payments_pct: float | None = None
    presumptive_44ad_history: str = 'Unknown'   # Unknown / Never opted / Opted in last 5 yrs and opted out
    other_income_total: float = 0.0          # income other than this business (for 44AD(4)/(5) test)
    basic_exemption: float = 300000.0         # editable; depends on regime and person
    fno_turnover_method: str = 'TRADEWISE'    # TRADEWISE (each closed contract) or SUMMARY (broker scrip-wise)
    bank_in_books: bool = False               # False: bank movements treated as capital introduced / withdrawn
    tally_company: str = ''
    post_margins: bool = True                 # post broker margin block / release lines (line by line, narration as printed)
    unit: str = 'RUPEES'                      # RUPEES / LAKHS / CRORES for statements
    letterhead_docx: str = ''

@dataclass
class Result:
    settings: Settings
    trading: pd.DataFrame = None        # scrip-wise inventory roll-forward
    purchases: pd.DataFrame = None
    sales: pd.DataFrame = None
    other_adds: pd.DataFrame = None
    intraday: pd.DataFrame = None
    fno: pd.DataFrame = None
    journal: pd.DataFrame = None       # canonical journal lines
    vouchers: list = field(default_factory=list)
    tb: pd.DataFrame = None
    pnl: dict = field(default_factory=dict)
    bs: dict = field(default_factory=dict)
    turnover: dict = field(default_factory=dict)
    audit: dict = field(default_factory=dict)
    recon: pd.DataFrame = None
    recon_by_date: pd.DataFrame = None
    mtm_open: float = 0.0
    mtm_close: float = 0.0
    opening_supplied: bool = False
    recon_summary: dict = field(default_factory=dict)
    controls: list = field(default_factory=list)
    exceptions: list = field(default_factory=list)
    tax_bridge: list = field(default_factory=list)

def r2(x): return round(float(x) + 0.0, 2)

# ------------------------------------------------------------------ inventory
def build_inventory(d, res: Result):
    ex = d.exits; tb = d.tradebook.copy()
    intra = ex[ex.segment == 'INTRADAY'].groupby(['exit_date', 'symbol']).qty.sum()
    tb['isin'] = tb['isin'].fillna('')
    buys = tb[tb.side == 'buy'].groupby(['date', 'symbol', 'isin'], dropna=False).agg(qty=('qty', 'sum'), value=('value', 'sum'),
                                                                         trades=('trade_id', 'count')).reset_index()
    buys['intraday_qty'] = [intra.get((dt, s), 0.0) for dt, s in zip(buys.date, buys.symbol)]
    buys['avg'] = buys.value / buys.qty
    buys['del_qty'] = (buys.qty - buys.intraday_qty).clip(lower=0)
    buys['del_value'] = buys.del_qty * buys.avg
    p = buys[buys.del_qty > 0.0001].copy()
    res.purchases = p[['date', 'symbol', 'isin', 'del_qty', 'avg', 'del_value', 'trades']].rename(columns={'del_qty': 'qty', 'avg': 'rate', 'del_value': 'value'})
    ex = ex.assign(isin=ex['isin'].fillna(''))
    # control: tradebook delivery sells vs Tax P&L delivery exits, by date and scrip
    sells = tb[tb.side == 'sell'].groupby(['date', 'symbol']).qty.sum()
    exq = ex[ex.segment.isin(DELIVERY)].groupby(['exit_date', 'symbol']).qty.sum()
    for (dt, sym), q in sells.items():
        dq = q - intra.get((dt, sym), 0.0)
        if dq > 0.0001 and abs(exq.get((dt, sym), 0.0) - dq) > 0.0001:
            res.exceptions.append(('Review', sym, f'{dt}: tradebook delivery sell {dq:,.0f} vs Tax P&L exit {exq.get((dt, sym), 0.0):,.0f} '
                                   '(short delivery / auction / exit dated differently) - not posted from tradebook; verify'))
    s = ex[ex.segment.isin(DELIVERY)].groupby(['exit_date', 'symbol', 'isin', 'segment'], dropna=False).agg(
        qty=('qty', 'sum'), value=('sell_value', 'sum'), cost=('buy_value', 'sum'), profit=('profit', 'sum')).reset_index()
    s['rate'] = s.value / s.qty
    res.sales = s.rename(columns={'exit_date': 'date'})
    # closing from 31-Mar holdings (primary), excluding discrepant qty
    asof = d.fy_end
    h = d.holdings.get(asof)
    if h is None:
        res.exceptions.append(('Blocking', 'Holdings', f'No holdings statement as on {asof}; closing stock cannot be verified'))
        h = pd.DataFrame(columns=['symbol', 'isin', 'qty_held', 'avg_price', 'close_price', 'qty_discrepant', 'qty_pledged_margin', 'qty_pledged_loan'])
    h = h.copy()
    isin_sym = {}
    for src in (res.purchases, res.sales):
        for sy, isn in zip(src['symbol'], src['isin']):
            if isn: isin_sym.setdefault(isn, sy)
    def _norm(df):
        if df is None or not len(df): return df
        df = df.copy()
        for i in df.index:
            sy, isn = df.at[i, 'symbol'], df.at[i, 'isin']
            if isn in isin_sym and isin_sym[isn] != sy:
                res.exceptions.append(('Info', sy, f"Holdings symbol {sy} matched to {isin_sym[isn]} by ISIN {isn}"))
                df.at[i, 'symbol'] = isin_sym[isn]
        return df
    h = _norm(h)
    import datetime as _dt
    open_key = (_dt.date.fromisoformat(d.fy_start) - _dt.timedelta(days=1)).isoformat()
    ho = _norm(d.holdings.get(open_key))
    res.opening_supplied = ho is not None
    syms = sorted(set(res.purchases.symbol) | set(res.sales.symbol) | set(h.symbol) | (set(ho.symbol) if ho is not None else set()))
    rows = []
    for sym in syms:
        pb = res.purchases[res.purchases.symbol == sym]; sl = res.sales[res.sales.symbol == sym]; hh = h[h.symbol == sym]
        pq, pv = pb.qty.sum(), pb.value.sum()
        sq, sv, cogs = sl.qty.sum(), sl.value.sum(), sl.cost.sum()
        cq = float(hh.qty_held.sum()) if len(hh) else 0.0
        avg = float(hh.avg_price.iloc[0]) if len(hh) else 0.0
        mkt = float(hh.close_price.iloc[0]) if len(hh) else 0.0
        disc = float(hh.qty_discrepant.sum()) if len(hh) else 0.0
        pledged = float((hh.qty_pledged_margin + hh.qty_pledged_loan).sum()) if len(hh) else 0.0
        cv_cost = cq * avg
        oq = sq + cq - pq                         # derived opening qty
        ov = cogs + cv_cost - pv                  # derived opening value (ties GP to broker FIFO profit)
        add_q = add_v = 0.0
        if ov < -0.5 and oq <= 0.0001:
            pass
        if oq > 0.0001 and sq > 0 and len(pb) == 0 and cq == 0:
            pass
        isin = (pb['isin'].iloc[0] if len(pb) else sl['isin'].iloc[0] if len(sl) else hh['isin'].iloc[0] if len(hh) else '')
        mv = cq * mkt
        val = min(cv_cost, mv) if (res.settings.stock_valuation == 'LCM' and cq > 0 and mkt > 0) else cv_cost
        rows.append({'symbol': sym, 'isin': isin, 'open_qty': oq, 'open_value': ov, 'purch_qty': pq, 'purch_value': pv,
                     'sale_qty': sq, 'sale_value': sv, 'cogs_broker': cogs, 'close_qty': cq, 'close_avg_cost': avg,
                     'close_cost': cv_cost, 'close_mkt_price': mkt, 'close_mkt_value': mv, 'close_value_books': val,
                     'writedown': cv_cost - val, 'qty_pledged': pledged, 'qty_discrepant': disc,
                     'gross_profit': sv - cogs})
        if disc: res.exceptions.append(('Review', sym, f'{disc:,.0f} discrepant shares in holdings (corporate action / off-market?) - excluded from closing stock'))
        if cq > 0 and mkt == 0: res.exceptions.append(('Review', sym, 'No closing market price - valued at cost'))
    t = pd.DataFrame(rows)
    if ho is not None:
        bad = 0
        for i in t.index:
            hh = ho[ho.symbol == t.at[i, 'symbol']]
            fq = float(hh.qty_held.sum()) if len(hh) else 0.0
            fv = float((hh.qty_held * hh.avg_price).sum()) if len(hh) else 0.0
            if abs(fq - t.at[i, 'open_qty']) > 0.0001 or abs(fv - t.at[i, 'open_value']) > 1:
                bad += 1
                res.exceptions.append(('Review', t.at[i, 'symbol'], f"Opening per {open_key} holdings {fq:,.0f} / Rs {fv:,.2f} vs roll-forward "
                                       f"{t.at[i,'open_qty']:,.0f} / Rs {t.at[i,'open_value']:,.2f}"))
        res.controls.append((f'Opening stock = holdings as on {open_key} (qty and cost, every scrip)', bad == 0, f'{bad} scrip(s) differ'))
    t['other_add_qty'] = 0.0; t['other_add_value'] = 0.0; t['shortfall_qty'] = 0.0
    dex = ex[ex.segment.isin(DELIVERY)]
    fy_lots = dex[dex.entry_date >= d.fy_start].groupby('symbol').agg(q=('qty', 'sum'), v=('buy_value', 'sum'))
    for i in t.index:
        sym = t.at[i, 'symbol']; oq = t.at[i, 'open_qty']
        if oq < -0.0001:
            # purchased in FY but neither sold (Tax P&L) nor in 31-Mar holdings -> keep in closing stock at purchase cost, flag
            q = -oq; rate = t.at[i, 'purch_value'] / t.at[i, 'purch_qty'] if t.at[i, 'purch_qty'] else 0.0
            t.at[i, 'shortfall_qty'] = q; t.at[i, 'close_qty'] += q; t.at[i, 'close_cost'] += q * rate
            t.at[i, 'close_value_books'] += q * rate
            t.at[i, 'open_value'] = t.at[i, 'cogs_broker'] + t.at[i, 'close_cost'] - t.at[i, 'purch_value']; t.at[i, 'open_qty'] = 0.0
            res.exceptions.append(('Review', sym, f'{q:,.0f} shares bought in FY are neither sold (Tax P&L) nor in 31-Mar holdings - '
                                   f'carried in closing stock at cost Rs {q * rate:,.2f}; confirm with demat statement'))
            continue
        if sym in fy_lots.index and oq > 0.0001:
            extra = fy_lots.at[sym, 'q'] - t.at[i, 'purch_qty']
            if extra > 0.0001:
                q = min(extra, oq); v = fy_lots.at[sym, 'v'] / fy_lots.at[sym, 'q'] * q
                ov = t.at[i, 'open_value']
                if ov <= 0.01 * max(v, 1):
                    v = 0.0; kind = 'bonus / split (nil cost - cost already in purchases)'
                else:
                    v = min(v, ov); kind = 'IPO allotment / off-market transfer'
                t.at[i, 'other_add_qty'] = q; t.at[i, 'other_add_value'] = v
                t.at[i, 'open_qty'] -= q; t.at[i, 'open_value'] -= v
                res.exceptions.append(('Review', sym, f'{q:,.0f} shares acquired during FY without a tradebook purchase - treated as {kind}; '
                                       f'cost Rs {v:,.2f}; verify allotment / corporate-action evidence'))
    small = (t.open_qty.abs() < 0.0001) & (t.open_value.abs() > 1)
    for i in t.index[small]:
        res.exceptions.append(('Info', t.at[i, 'symbol'], f"Rounding / average-cost difference Rs {t.at[i,'open_value']:,.2f} with nil opening quantity - carried in opening stock value"))
    if not res.opening_supplied:
        res.exceptions.append(('Review', 'Opening stock', f'Opening stock Rs {t.open_value.sum():,.2f} ({t.open_qty.sum():,.0f} shares) is DERIVED '
                               '(sales + closing - purchases at broker FIFO cost); supply holdings as on 31 March of previous year or agree with audited stock'))
    t['isin'] = t['isin'].fillna('').astype(str).str.strip().replace({'nan': '', 'None': ''})   # holdings-only lines (entitlements) carry no ISIN
    res.trading = t
    adds = t[t.other_add_qty > 0][['symbol', 'isin', 'other_add_qty', 'other_add_value']]
    first_entry = dex[dex.entry_date >= d.fy_start].groupby('symbol').entry_date.min()
    adds = adds.assign(date=[first_entry.get(s, d.fy_start) for s in adds.symbol])
    ofs = {}
    if d.ledger is not None and len(d.ledger):
        for _, lr in d.ledger.iterrows():
            m = __import__('re').search(r'net settlement for ofs-([A-Z0-9&\-]+)', lr.particulars, __import__('re').I)
            if m: ofs[m.group(1).upper()] = (lr.date, lr.debit - lr.credit)
    adds['route'] = ['OFS' if sy.upper() in ofs else 'OTHER' for sy in adds.symbol]
    adds['date'] = [ofs[sy.upper()][0] if sy.upper() in ofs else dte for sy, dte in zip(adds.symbol, adds.date)]
    adds['broker_settlement'] = [ofs[sy.upper()][1] if sy.upper() in ofs else 0.0 for sy in adds.symbol]
    for i in adds.index:
        if adds.at[i, 'route'] == 'OFS':
            res.exceptions[:] = [e for e in res.exceptions if not (e[1] == adds.at[i, 'symbol'] and 'without a tradebook purchase' in e[2])]
            res.exceptions.append(('Info', adds.at[i, 'symbol'], f"OFS purchase of {adds.at[i,'other_add_qty']:,.0f} shares on {adds.at[i,'date']} at Tax P&L cost "
                                   f"Rs {adds.at[i,'other_add_value']:,.2f}, settled through broker (ledger Rs {adds.at[i,'broker_settlement']:,.2f}; "
                                   f"difference Rs {adds.at[i,'broker_settlement'] - adds.at[i,'other_add_value']:,.2f} = STT / stamp in Tax P&L charges)"))
    res.other_adds = adds

# ------------------------------------------------------------------ journals
class J:
    def __init__(self): self.v = []; self.refs = {}
    def add(self, date, vtype, narration, lines, ref='', inv=None, source=''):
        n = self.refs.get(ref, 0) + 1; self.refs[ref] = n
        if n > 1: ref = f'{ref}-{n}'            # unique reference -> unique Tally REMOTEID (same scrip sold twice in a day, ST and LT lots)
        dr = round(sum(a for _, a in lines if a > 0), 2); cr = round(-sum(a for _, a in lines if a < 0), 2)
        if abs(dr - cr) > 0.011:
            raise ValueError(f'Unbalanced voucher {ref} {narration}: {dr} vs {cr}')
        self.v.append({'no': len(self.v) + 1, 'date': date, 'type': vtype, 'narration': narration, 'ref': ref, 'source': source,
                       'lines': [(l, round(a, 2)) for l, a in lines if abs(a) >= 0.005], 'inventory': inv or []})

def head_ledger(head):
    h = head.replace(' - Z', '').strip()
    return CHARGE_MAP.get(h, h)

def classify_other(p):
    pl = p.lower()
    if 'dp charges' in pl: return 'DP Charges'
    if 'amc for demat' in pl: return 'Demat AMC Charges'
    if 'pledge' in pl: return 'Pledge Charges'
    if 'interest' in pl or 'excess collateral' in pl or 'delayed payment' in pl or 'margin shortfall' in pl: return 'Interest / Delayed Payment Charges - Broker'
    if 'payment gateway' in pl: return 'Payment Gateway Charges'
    if 'smallcase' in pl: return 'Smallcase Fees'
    if 'ddpi' in pl or 'account opening' in pl or 'account modification' in pl: return 'DDPI / Account Charges'
    if 'order placement charge' in pl or 'ofs order' in pl or 'buyback order' in pl: return 'OFS / Buyback Order Charges'
    if 'dividend' in pl: return 'Dividend Income'
    return 'Call & Trade / Other Broker Charges'

def open_mtm(d, asof):
    op = d.open_positions
    if op is None or not len(op) or 'Unrealized Profit' not in op: return 0.0
    x = op[(op.as_of == asof) & (op.segment.astype(str).str.upper().str.contains('F&O'))]
    return float(pd.to_numeric(x['Unrealized Profit'], errors='coerce').fillna(0).sum())

def build_journal(d, res: Result):
    j = J(); fy0, fy1 = d.fy_start, d.fy_end
    # opening stock is carried by stock-item opening balances (Tally) and in our TB as a separate line
    for _, r in res.purchases.sort_values('date').iterrows():
        j.add(r.date, 'Purchase', f"Purchase of {r.qty:,.0f} {r.symbol} @ {r.rate:,.4f} as per Zerodha tradebook ({int(r.trades)} trade(s))",
              [('Purchase of Shares (Delivery)', r.value), (BROKER, -r.value)], ref=f"P-{r.date}-{r.symbol}",
              inv=[(r.symbol, r.qty, r.rate, r.value)], source='Tradebook')
    for _, r in res.other_adds.iterrows():
        if r.other_add_value < 0.005:
            j.v.append({'no': len(j.v) + 1, 'date': r.date, 'type': 'Stock Journal', 'narration': f"Bonus / split: {r.other_add_qty:,.0f} {r.symbol} received at nil cost",
                        'ref': f"A-{r.date}-{r.symbol}", 'source': 'Derived', 'lines': [], 'inventory': [(r.symbol, r.other_add_qty, 0.0, 0.0)]})
            continue
        if r.route == 'OFS':
            j.add(r.date, 'Purchase', f"OFS purchase of {r.other_add_qty:,.0f} {r.symbol} - cost as per Zerodha Tax P&L (settled through broker)",
                  [('Purchase - OFS (settled through broker)', r.other_add_value), (BROKER, -r.other_add_value)],
                  ref=f"A-{r.date}-{r.symbol}", inv=[(r.symbol, r.other_add_qty, r.other_add_value / r.other_add_qty, r.other_add_value)], source='Tax P&L + broker ledger')
            continue
        j.add(r.date, 'Purchase', f"Receipt of {r.other_add_qty:,.0f} {r.symbol} without tradebook purchase (IPO / off-market / corporate action) - cost per broker FIFO",
              [('Purchase - IPO / Off-market / Corporate Action', r.other_add_value), ('Bank Account (Broker Payouts & Dividends)', -r.other_add_value)],
              ref=f"A-{r.date}-{r.symbol}", inv=[(r.symbol, r.other_add_qty, r.other_add_value / r.other_add_qty, r.other_add_value)], source='Derived')
    for _, r in res.sales.sort_values('date').iterrows():
        cp = BROKER if r.segment != 'BUYBACK' else 'Bank Account (Broker Payouts & Dividends)'
        j.add(r.date, 'Sales', f"Sale of {r.qty:,.0f} {r.symbol} @ {r.rate:,.4f} ({r.segment.replace('_',' ').title()}) as per Zerodha Tax P&L",
              [(cp, r.value), ('Sale of Shares (Delivery)', -r.value)], ref=f"S-{r.date}-{r.symbol}", inv=[(r.symbol, r.qty, r.rate, r.value)], source='Tax P&L')
    intra = d.exits[d.exits.segment == 'INTRADAY'].groupby(['exit_date', 'symbol']).agg(qty=('qty', 'sum'), buy=('buy_value', 'sum'), sell=('sell_value', 'sum'), profit=('profit', 'sum')).reset_index()
    res.intraday = intra
    for _, r in intra.iterrows():
        j.add(r.exit_date, 'Journal', f"Intraday {r.symbol}: qty {r.qty:,.0f}, buy {r.buy:,.2f}, sell {r.sell:,.2f}",
              [(BROKER, r.profit), ('Speculative Profit/Loss - Intraday Equity', -r.profit)], ref=f"I-{r.exit_date}-{r.symbol}", source='Tax P&L')
    f = d.exits[d.exits.segment == 'FNO'].copy()
    f['kind'] = f.symbol.str.contains(r'(?:CE|PE)$', regex=True).map({True: 'Options', False: 'Futures'})
    fno = f.groupby(['exit_date', 'symbol', 'kind']).agg(qty=('qty', 'sum'), buy=('buy_value', 'sum'), sell=('sell_value', 'sum'), profit=('profit', 'sum')).reset_index()
    res.fno = fno
    for _, r in fno.iterrows():
        led = f'F&O Profit/Loss - {r.kind}'
        j.add(r.exit_date, 'Journal', f"F&O {r.symbol}: qty {r.qty:,.0f}, buy {r.buy:,.2f}, sell {r.sell:,.2f}",
              [(BROKER, r.profit), (led, -r.profit)], ref=f"F-{r.exit_date}-{r.symbol}", source='Tax P&L')
    for seg, g in d.charges.groupby('segment'):
        lines = []
        for _, c in g.iterrows():
            if abs(c['amount']) > 0.004: lines.append((head_ledger(c['head']), c['amount']))
        tot = sum(a for _, a in lines)
        if lines:
            merged = {}
            for l, a in lines: merged[l] = merged.get(l, 0) + a
            j.add(fy1, 'Journal', f"{seg.title()} segment charges for FY as per Zerodha Tax P&L (account head-wise)",
                  list(merged.items()) + [(BROKER, -tot)], ref=f"C-{seg}", source='Tax P&L charges')
    if d.other_dc is not None:
        for _, r in d.other_dc.iterrows():
            led = classify_other(r.particulars); amt = r.debit - r.credit
            if led == 'Dividend Income' or amt < 0:
                led = 'Dividend Income' if 'dividend' in r.particulars.lower() else 'Other Credits from Broker'
            j.add(r.date, 'Journal', r.particulars, [(led, amt), (BROKER, -amt)], ref=f"O-{r.src_row}", source='Tax P&L other debits/credits')
    L = d.ledger
    from collections import Counter
    known = Counter(zip(d.other_dc.particulars, d.other_dc.date, (d.other_dc.debit - d.other_dc.credit).round(2))) if d.other_dc is not None else Counter()
    for _, r in L.iterrows():
        p = r.particulars.lower()
        if 'net settlement for slb' in p:
            amt = r.credit - r.debit
            j.add(r.date, 'Journal', r.particulars, [(BROKER, amt), ('SLB Lending Fee Income (net)', -amt)], ref=f"L-{r.src_row}", source='Broker ledger')
        elif r.voucher_type == 'Journal Entry' and abs(r.debit - r.credit) > 0.004 and known[(r.particulars, r.date, round(r.debit - r.credit, 2))] > 0:
            known[(r.particulars, r.date, round(r.debit - r.credit, 2))] -= 1
        elif r.voucher_type == 'Journal Entry' and abs(r.debit - r.credit) > 0.004:
            amt = r.debit - r.credit
            led = classify_other(r.particulars)
            if led == 'Dividend Income' or amt < 0: led = 'Other Credits from Broker'
            j.add(r.date, 'Journal', r.particulars, [(led, amt), (BROKER, -amt)], ref=f"L-{r.src_row}", source='Broker ledger (not in Tax P&L)')
    # ---- F&O open positions: MTM settled in cash but not yet realised
    res.mtm_open, res.mtm_close = open_mtm(d, d.fy_start), open_mtm(d, d.fy_end)
    if abs(res.mtm_open) > 0.004:
        j.add(d.fy_start, 'Journal', f'Opening F&O positions as on {d.fy_start}: MTM settled in previous year on contracts squared off this year (Tax P&L)',
              [(MTM_LED, res.mtm_open), (BROKER, -res.mtm_open)], ref='M-OPEN', source='Tax P&L open positions')
    if abs(res.mtm_close) > 0.004:
        j.add(d.fy_end, 'Journal', f'Closing F&O positions as on {d.fy_end}: MTM settled by broker on contracts open at year end (deferred until square-off)',
              [(BROKER, res.mtm_close), (MTM_LED, -res.mtm_close)], ref='M-CLOSE', source='Tax P&L open positions')
    # ---- margin block / release lines (memo in broker ledger) posted line by line
    if res.settings.post_margins:
        for _, r in L[L.voucher_type.isin(['Delivery Voucher', 'MTF Delivery Voucher'])].iterrows():
            amt = r.credit - r.debit
            if abs(amt) > 0.004:
                j.add(r.date, 'Journal', r.particulars, [(BROKER, amt), (MARGIN_LED, -amt)], ref=f"G-{r.src_row}", source='Broker ledger margin')
    for _, r in L[L.voucher_type.isin(['Bank Receipts', 'Bank Payments'])].iterrows():
        amt = r.credit - r.debit   # +ve = funds added to broker
        j.add(r.date, 'Payment' if amt > 0 else 'Receipt', r.particulars,
              [(BROKER, amt), ('Bank Account (Broker Payouts & Dividends)', -amt)], ref=f"B-{r.src_row}", source='Broker ledger')
    if d.dividends is not None:
        for _, r in d.dividends.iterrows():
            if r.symbol.upper().startswith('SBICARD') and (d.other_dc.particulars.str.contains('dividend', case=False) & d.other_dc.particulars.str.contains(r.symbol.split('#')[0], case=False)).any():
                continue
            j.add(r.ex_date, 'Receipt', f"Dividend {r.symbol} ({r['isin']}) {r.qty:,.0f} shares @ {r.dps} per share (ex-date)",
                  [('Bank Account (Broker Payouts & Dividends)', r.amount), ('Dividend Income', -r.amount)], ref=f"D-{r.ex_date}-{r.symbol}", source='Tax P&L dividends')
    res.vouchers = j.v
    rows = [{'vno': v['no'], 'date': v['date'], 'type': v['type'], 'ref': v['ref'], 'ledger': l, 'debit': a if a > 0 else 0.0,
             'credit': -a if a < 0 else 0.0, 'narration': v['narration'], 'source': v['source']} for v in j.v for l, a in v['lines']]
    res.journal = pd.DataFrame(rows)

# ------------------------------------------------------------------ TB / FS
def build_statements(d, res: Result):
    t = res.trading
    open_stock = t.open_value.sum(); close_stock = t.close_value_books.sum()
    jr = res.journal.groupby('ledger')[['debit', 'credit']].sum()
    opening = {BROKER: d.ledger_opening, MTM_LED: -res.mtm_open}
    opening_capital = open_stock + d.ledger_opening - res.mtm_open
    led = sorted(set(jr.index) | {BROKER, 'Capital Account'})
    rows = []
    for l in led:
        ob = opening.get(l, 0.0) - (opening_capital if l == 'Capital Account' else 0.0)
        dr = jr.debit.get(l, 0.0); cr = jr.credit.get(l, 0.0)
        rows.append({'ledger': l, 'group': LEDGER_GROUPS.get(l, 'Suspense'), 'opening': ob, 'debit': dr, 'credit': cr, 'closing': ob + dr - cr})
    tb = pd.DataFrame(rows)
    tb = pd.concat([tb, pd.DataFrame([{'ledger': 'Opening Stock (Shares - stock-in-trade)', 'group': 'Stock-in-Hand', 'opening': open_stock,
                                       'debit': 0.0, 'credit': 0.0, 'closing': open_stock}])], ignore_index=True)
    res.tb = tb
    bal = dict(zip(tb.ledger, tb.closing))
    sales = -bal.get('Sale of Shares (Delivery)', 0); purch = bal.get('Purchase of Shares (Delivery)', 0) + bal.get('Purchase - IPO / Off-market / Corporate Action', 0) + bal.get('Purchase - OFS (settled through broker)', 0)
    gp = sales + close_stock - open_stock - purch
    spec = -bal.get('Speculative Profit/Loss - Intraday Equity', 0)
    fo = -bal.get('F&O Profit/Loss - Options', 0) - bal.get('F&O Profit/Loss - Futures', 0)
    exp_led = [l for l in tb.ledger if LEDGER_GROUPS.get(l) in EXPENSE_GROUPS]
    expenses = {l: bal.get(l, 0) for l in exp_led if abs(bal.get(l, 0)) > 0.004}
    exp_groups = {}
    for l, v in expenses.items():
        exp_groups.setdefault(LEDGER_GROUPS[l], {})[l] = v
    div = -bal.get('Dividend Income', 0); oth_inc = -bal.get('Other Credits from Broker', 0) - bal.get('SLB Lending Fee Income (net)', 0)
    net = gp + spec + fo + div + oth_inc - sum(expenses.values())
    res.pnl = {'Sales of shares (stock-in-trade)': sales, 'Opening stock': open_stock, 'Purchases (incl. IPO/off-market)': purch,
               'Closing stock': close_stock, 'Gross profit on delivery trading': gp, 'Speculative profit/(loss) - intraday': spec,
               'F&O profit/(loss)': fo, 'Dividend income': div, 'Other income (SLB fees / broker credits)': oth_inc, 'expenses': expenses, 'expense_groups': exp_groups,
               'Total expenses': sum(expenses.values()), 'Net profit/(loss)': net, 'Write-down of stock to market': t.writedown.sum()}
    broker_bal = bal.get(BROKER, 0); bank = bal.get('Bank Account (Broker Payouts & Dividends)', 0)
    cap_open = opening_capital
    if res.settings.bank_in_books:
        drawings = 0.0
        assets = {'Closing stock of shares': close_stock, 'Balance with broker (receivable)': max(broker_bal, 0),
                  'Bank balance (movement only - opening bank not supplied)': bank}
    else:
        drawings = bank            # +ve = net withdrawn to bank, -ve = net introduced from bank
        assets = {'Closing stock of shares': close_stock, 'Balance with broker (receivable)': max(broker_bal, 0)}
    cap_close = cap_open + net - drawings
    liabilities = {'Capital account': cap_close, 'Payable to broker': max(-broker_bal, 0)}
    for l, g in LEDGER_GROUPS.items():
        if g in ('Current Assets', 'Current Liabilities') and abs(bal.get(l, 0)) > 0.004:
            v = bal[l]
            if v > 0: assets[l] = v
            else: liabilities[l] = -v
    res.bs = {'assets': assets, 'liabilities': liabilities, 'capital_opening': cap_open, 'net_profit': net, 'drawings': drawings,
              'funds_note': 'Net funds withdrawn to / (introduced from) bank: broker payouts, IPO payments and dividends routed through bank' if not res.settings.bank_in_books else '',
              'total_assets': sum(assets.values()), 'total_liabilities': sum(liabilities.values())}
    diff = res.bs['total_assets'] - res.bs['total_liabilities']
    res.controls.append(('Balance Sheet agrees (no plug)', abs(diff) < 1, f'Difference Rs {diff:,.2f}'))
    tbd = tb.debit.sum() - tb.credit.sum()
    res.controls.append(('Journal debits = credits', abs(tbd) < 0.05, f'Dr {tb.debit.sum():,.2f} / Cr {tb.credit.sum():,.2f}'))
    zp = d.exits[d.exits.segment.isin(DELIVERY)].profit.sum()
    res.controls.append(('Gross profit (at cost) = broker realised delivery profit', abs((gp + t.writedown.sum()) - zp) < 1,
                         f'GP before write-down {gp + t.writedown.sum():,.2f} vs Tax P&L {zp:,.2f}'))
    res.controls.append(('Speculative P&L = Tax P&L summary', abs(spec - d.summary.get('EQUITY: Intraday/Speculative profit', spec)) < 1,
                         f'{spec:,.2f} vs {d.summary.get("EQUITY: Intraday/Speculative profit", 0):,.2f}'))
    fs = d.summary.get('FNO: Options Realized Profit', 0) + d.summary.get('FNO: Futures Realized Profit', 0)
    res.controls.append(('F&O P&L = Tax P&L summary', abs(fo - fs) < 1, f'{fo:,.2f} vs {fs:,.2f}'))
    ltcg_sum = d.summary.get('EQUITY: Long Term profit', 0); lt = d.exits[d.exits.segment == 'DELIVERY_LT'].profit.sum()
    bb = d.exits[d.exits.segment == 'BUYBACK'].profit.sum()
    res.controls.append(('Long-term profit: trade-wise = summary (buyback shown separately)', abs(lt - ltcg_sum) < 1,
                         f'{lt:,.2f} vs {ltcg_sum:,.2f}' + (f'; buyback profit {bb:,.2f} reported separately by broker' if abs(bb) > 0.004 else '')))

def build_recon(d, res: Result):
    """Book broker ledger vs Zerodha funds ledger."""
    L = d.ledger.copy()
    book = res.journal[res.journal.ledger == BROKER]
    bclose = d.ledger_opening + book.debit.sum() - book.credit.sum()
    margin = L[L.voucher_type.isin(['Delivery Voucher', 'MTF Delivery Voucher'])]
    m_net = 0.0 if res.settings.post_margins else margin.credit.sum() - margin.debit.sum()
    L['category'] = 'Other'
    pl = L.particulars.str.lower()
    L.loc[pl.str.contains('net settlement for equity'), 'category'] = 'Equity settlement'
    L.loc[pl.str.contains('obligation'), 'category'] = 'F&O obligation'
    L.loc[L.voucher_type.isin(['Delivery Voucher', 'MTF Delivery Voucher']), 'category'] = 'Margin block / release (posted)' if res.settings.post_margins else 'Margin block / release (memo)'
    L.loc[pl.str.contains('initial margin charged for mtf'), 'category'] = 'Equity settlement'
    L.loc[pl.str.contains('net settlement for auction|net settlement for buyback'), 'category'] = 'Auction / buyback settlement'
    L.loc[pl.str.contains('net settlement for slb'), 'category'] = 'SLB lending settlement'
    L.loc[pl.str.contains('net settlement for ofs'), 'category'] = 'OFS settlement'
    L.loc[(L.voucher_type == 'Journal Entry') & (L.category == 'Other'), 'category'] = 'Charges / other D-C'
    L.loc[pl.str.contains('dp charges|amc for demat|pledge|call and trade|ofs order|collateral|interest|dividend'), 'category'] = 'Charges / other D-C'
    L.loc[L.voucher_type.isin(['Bank Receipts', 'Bank Payments']), 'category'] = 'Funds in / payout'
    cat = L.groupby('category').agg(lines=('particulars', 'count'), debit=('debit', 'sum'), credit=('credit', 'sum')).reset_index()
    cat['net_credit'] = cat.credit - cat.debit
    res.recon = cat
    expected_book_wo_margin = d.ledger_closing - m_net
    diff = bclose - expected_book_wo_margin
    res.recon_summary = {'Broker opening balance (ledger)': d.ledger_opening, 'Broker closing balance (ledger)': d.ledger_closing,
                         'Net margin block/release lines not posted (memo)': m_net,
                         'Broker closing to be matched': expected_book_wo_margin,
                         'Book balance of broker account (TradeBooks journal)': bclose, 'Unreconciled difference': diff}
    eq_book = res.journal[(res.journal.ledger == BROKER) & res.journal.ref.str[:1].isin(['P', 'S', 'I', 'A'])]
    eq_book_net = eq_book.debit.sum() - eq_book.credit.sum()
    eq_broker = cat.loc[cat.category.isin(['Equity settlement', 'Auction / buyback settlement', 'OFS settlement']), 'net_credit'].sum()
    eqL = L[L.category.isin(['Equity settlement', 'Auction / buyback settlement', 'OFS settlement'])].assign(net=lambda x: x.credit - x.debit)
    bk = eq_book.assign(net=eq_book.debit - eq_book.credit)
    byd = pd.DataFrame({'book_trades_net': bk.groupby('date').net.sum(), 'broker_settlement_net': eqL.groupby('date').net.sum()}).fillna(0.0)
    byd['difference'] = byd.book_trades_net - byd.broker_settlement_net
    big = (byd.difference.abs() > 5000) & (byd.difference.abs() > 0.05 * byd[['book_trades_net', 'broker_settlement_net']].abs().max(axis=1))
    byd['note'] = ['Trade/settlement not in Tax P&L (auction / short delivery) - INVESTIGATE' if b else 'Charges & levies inside settlement' for b in big]
    res.recon_by_date = byd.reset_index().rename(columns={'index': 'date'})
    for _, rr in res.recon_by_date[big.values].iterrows():
        res.exceptions.append(('Review', 'Broker reconciliation', f"{rr['date']}: book trades net Rs {rr.book_trades_net:,.2f} vs broker settlement Rs {rr.broker_settlement_net:,.2f} - {rr.note}"))
    inside = byd.loc[~big, 'difference'].sum()
    eq_chg = d.charges[d.charges.segment == 'EQUITY'].amount.sum()
    fo_book = res.journal[(res.journal.ledger == BROKER) & (res.journal.ref.str.startswith('F-') | res.journal.ref.str.startswith('M-'))]
    fo_book_net = fo_book.debit.sum() - fo_book.credit.sum()
    fo_broker = cat.loc[cat.category == 'F&O obligation', 'net_credit'].sum()
    fo_chg = d.charges[d.charges.segment == 'FNO'].amount.sum()
    big_sum = byd.loc[big, 'difference'].sum()
    chg_gap = inside - eq_chg
    fo_gap = fo_book_net - fo_broker - fo_chg
    rnd = res.journal[(res.journal.ledger == BROKER) & (res.journal.ref == 'R-ROUND')]
    rnd_amt = rnd.debit.sum() - rnd.credit.sum()
    resid = diff - big_sum - chg_gap - fo_gap - rnd_amt
    res.recon_summary.update({
        'Equity: book trades + intraday (net)': eq_book_net, 'Equity: broker settlements incl. auction / buyback (net)': eq_broker,
        'F&O: book P&L': fo_book_net, 'F&O: broker net obligations (incl. charges)': fo_broker,
        'Reconciling item 1: broker settlements with no Tax P&L exit (auction / short delivery)': big_sum,
        'Equity charges embedded in daily settlements (derived)': inside,
        'Equity charges posted from Tax P&L (head-wise)': eq_chg,
        'Reconciling item 2: settlement charges less Tax P&L equity charges': chg_gap,
        'Reconciling item 3: F&O book P&L less broker obligation less F&O charges': fo_gap,
        'Paise rounding posted (Rounding Off - Broker Paise)': rnd_amt,
        'Residual unexplained difference': resid})
    ok = abs(round(bclose, 2) - round(expected_book_wo_margin, 2)) < 0.005 or abs(diff) < 0.005
    if ok: res.recon_summary['Residual unexplained difference'] = diff
    res.controls.append(('Broker ledger reconciled (book vs Zerodha)', ok, f'Book Rs {bclose:,.2f} vs Zerodha Rs {expected_book_wo_margin:,.2f} (rounded to paise)'))
    je = L[L.voucher_type == 'Journal Entry']; je_net = je.debit.sum() - je.credit.sum()
    odc = (d.other_dc.debit.sum() - d.other_dc.credit.sum()) if d.other_dc is not None else 0.0
    res.recon_summary.update({'Other Credits & Debits per Tax P&L (net debit)': odc, 'Charges / credits debited in broker ledger (journal entries)': je_net,
                              'Ledger charges not in Tax P&L - posted from ledger': je_net - odc})
    if not ok:
        res.exceptions.append(('Review', 'Broker reconciliation', f'Book vs broker difference Rs {diff:,.2f} - see Reconciliation sheet; '
                               'typical causes: IPO/buyback/SLB settled outside broker, charges in settlement not in Tax P&L, timing'))

# ------------------------------------------------------------------ turnover & audit
def build_turnover(d, res: Result):
    s = res.settings; ex = d.exits
    intr = ex[ex.segment == 'INTRADAY']
    intra_tw = intr.profit.abs().sum()
    intra_sum = d.summary.get('EQUITY: Intraday/Speculative turnover', 0)
    fo = ex[ex.segment == 'FNO']
    fo_tw = fo.profit.abs().sum()
    fo_sum = d.summary.get('FNO: Options Turnover', 0) + d.summary.get('FNO: Futures Turnover', 0)
    deliv = res.pnl['Sales of shares (stock-in-trade)'] if s.delivery_treatment == 'BUSINESS' else 0.0
    intra_t = intra_tw if s.fno_turnover_method == 'TRADEWISE' else intra_sum
    fo_t = fo_tw if s.fno_turnover_method == 'TRADEWISE' else fo_sum
    total = deliv + intra_t + fo_t + s.other_business_turnover
    res.turnover = {'Delivery sales (stock-in-trade) - sale value': deliv,
                    'Intraday turnover - trade-wise absolute differences': intra_tw, 'Intraday turnover - broker summary (scrip-wise)': intra_sum,
                    'F&O turnover - trade-wise absolute differences': fo_tw, 'F&O turnover - broker summary': fo_sum,
                    'Method selected': s.fno_turnover_method, 'Intraday turnover used': intra_t, 'F&O turnover used': fo_t,
                    'Other business turnover (user input)': s.other_business_turnover, 'Aggregate business turnover for s.44AB': total,
                    'Speculative turnover separately': intra_t}
    # ---------- s.44AB decision
    reasons, scen = [], []
    np_ = res.pnl['Net profit/(loss)']
    bus_income = np_ - res.pnl['Dividend income']
    cash_ok = (s.cash_receipts_pct is not None and s.cash_payments_pct is not None and s.cash_receipts_pct <= 5 and s.cash_payments_pct <= 5)
    limit = 100000000 if cash_ok else 10000000
    if s.cash_receipts_pct is None or s.cash_payments_pct is None:
        reasons.append('Cash receipts / payments % not entered: Rs 10 crore limit (s.44AB(a) proviso) cannot be confirmed; Rs 1 crore limit applied pending input.')
    a_trig = total > limit
    reasons.append(f's.44AB(a): aggregate turnover Rs {total:,.0f} vs limit Rs {limit:,.0f} -> {"EXCEEDS" if a_trig else "within limit"}.')
    pct = (bus_income / total * 100) if total else 0
    lim44ad = 30000000 if (s.cash_receipts_pct is not None and s.cash_receipts_pct <= 5) else 20000000
    e_trig = None
    if s.entity_type in ('LLP', 'Company'):
        reasons.append('s.44AD not available to LLP / company.'); e_trig = False
    elif total > lim44ad:
        reasons.append(f's.44AD: turnover above Rs {lim44ad:,.0f}, so s.44AD(4)/(5) audit trigger does not arise.'); e_trig = False
    else:
        hist = s.presumptive_44ad_history
        tot_inc_est = max(bus_income, 0) + s.other_income_total + res.pnl['Dividend income']
        if hist == 'Opted in last 5 yrs and opted out':
            e_trig = tot_inc_est > s.basic_exemption
            reasons.append(f's.44AD(4)/(5): opted out within lock-in; total income (est.) Rs {tot_inc_est:,.0f} vs basic exemption Rs {s.basic_exemption:,.0f} -> '
                           f'{"audit required u/s 44AB(e)" if e_trig else "not triggered"}.')
        elif hist == 'Never opted':
            e_trig = False
            reasons.append('s.44AD(4) lock-in does not apply (not opted in the last 5 years). Business loss / profit below 6%/8% does not by itself require audit; '
                           f'return can be filed under normal provisions (book profit {pct:.2f}% of turnover).')
        else:
            reasons.append('s.44AD history not entered: s.44AB(e) via s.44AD(4)/(5) cannot be concluded. Enter presumptive filing history of the last 5 years.')
    cash_unknown = s.cash_receipts_pct is None or s.cash_payments_pct is None
    if total > 100000000 or (a_trig and not cash_unknown):
        decision = 'REQUIRED'
    elif cash_unknown and total > 10000000:
        decision = 'INDETERMINATE - CA REVIEW'
        reasons.append('Turnover is between Rs 1 crore and Rs 10 crore: audit u/s 44AB(a) depends on cash receipts/payments <= 5% - enter both percentages.')
    elif e_trig is None:
        decision = 'INDETERMINATE - CA REVIEW'
    elif e_trig:
        decision = 'REQUIRED'
    else:
        decision = 'NOT REQUIRED'
    for lab, rp, pp in (('All digital (<=5% cash)', 0, 0), ('Cash above 5%', 10, 10)):
        lm = 100000000 if rp <= 5 and pp <= 5 else 10000000
        scen.append({'scenario': lab, 'limit': lm, 'turnover': total, '44AB(a) audit': 'Yes' if total > lm else 'No'})
    res.audit = {'decision': decision, 'reasons': reasons, 'scenarios': scen, 'business_income': bus_income, 'profit_pct_turnover': pct,
                 'form': ('Form 3CA' if s.entity_type in ('Company',) else 'Form 3CB') + ' + Form 3CD',
                 'note': 'Draft decision support only - subject to CA review of complete facts of the assessee.'}
    # tax bridge
    sp = res.pnl['Speculative profit/(loss) - intraday']
    res.tax_bridge = [('Net profit as per P&L', np_), ('Less: dividend income (taxed under Other Sources)', -res.pnl['Dividend income']),
                      ('Business income (all segments)', bus_income), ('  of which speculative business (intraday) - s.43(5)', sp),
                      ('  of which non-speculative business (delivery + F&O)', bus_income - sp),
                      ('Speculative loss: set-off only against speculative income (s.73); carry forward 4 yrs', min(sp, 0)),
                      ('STT: allowed as business expense (s.36(1)(xv))', res.pnl['expenses'].get('Securities Transaction Tax', 0)),
                      ('Write-down of closing stock to market (ICDS II - verify)', res.pnl['Write-down of stock to market'])]

def run(d, settings: Settings) -> Result:
    if not settings.entity_name: settings.entity_name = d.client_name
    if not settings.pan: settings.pan = d.pan
    res = Result(settings=settings)
    for lvl, src, msg in d.issues: res.exceptions.append((lvl, src, msg))
    build_inventory(d, res)
    build_journal(d, res)
    book = res.journal[res.journal.ledger == BROKER]
    margin = d.ledger[d.ledger.voucher_type.isin(['Delivery Voucher', 'MTF Delivery Voucher'])] if d.ledger is not None else None
    m_net = (margin.credit.sum() - margin.debit.sum()) if (margin is not None and not settings.post_margins) else 0.0
    target = round(d.ledger_closing - m_net, 2)
    rdiff = round(d.ledger_opening + book.debit.sum() - book.credit.sum() - target, 2)
    if 0.004 < abs(rdiff) < 1:
        res.vouchers.append({'no': len(res.vouchers) + 1, 'date': d.fy_end, 'type': 'Journal', 'ref': 'R-ROUND',
                             'narration': f'Paise rounding: broker ledger amounts carry 4 decimals; closing per Zerodha Rs {d.ledger_closing:,.4f}',
                             'source': 'Rounding', 'inventory': [], 'lines': [('Rounding Off - Broker Paise', rdiff), (BROKER, -rdiff)]})
        res.journal = pd.concat([res.journal, pd.DataFrame([
            {'vno': len(res.vouchers), 'date': d.fy_end, 'type': 'Journal', 'ref': 'R-ROUND', 'ledger': 'Rounding Off - Broker Paise', 'debit': max(rdiff, 0), 'credit': max(-rdiff, 0), 'narration': 'Paise rounding', 'source': 'Rounding'},
            {'vno': len(res.vouchers), 'date': d.fy_end, 'type': 'Journal', 'ref': 'R-ROUND', 'ledger': BROKER, 'debit': max(-rdiff, 0), 'credit': max(rdiff, 0), 'narration': 'Paise rounding', 'source': 'Rounding'}])], ignore_index=True)
        res.exceptions.append(('Info', 'Rounding', f'Broker paise rounding Rs {rdiff:,.2f} posted to "Rounding Off - Broker Paise"'))
    build_statements(d, res)
    build_recon(d, res)
    build_turnover(d, res)
    cn = d.contract_notes
    if cn is not None and len(cn):
        cov = len(set(d.tradebook.date)); res.controls.append(('Contract note coverage', len(cn) >= cov, f'{len(cn)} contract notes for {cov} trade dates'))
        if 'Pay in/Pay out obligation' in cn and len(cn) >= cov:
            pass
        if len(cn) < cov: res.exceptions.append(('Warning', 'Contract notes', f'Only {len(cn)} of {cov} trade dates have a contract note - charges taken from Tax P&L'))
    if d.dividends is not None:
        res.exceptions.append(('Info', 'Dividends', f'{len(d.dividends)} dividends (Rs {d.dividends.amount.sum():,.2f}) posted to bank on ex-date; match with bank statement / AIS'))
    if (d.exits.segment == 'BUYBACK').any():
        res.exceptions.append(('Review', 'Buyback', 'Buyback exit found: for buybacks on/after 01-10-2024 the consideration is deemed dividend (s.2(22)(f)) and cost is a capital loss - review tax treatment'))
    return res
