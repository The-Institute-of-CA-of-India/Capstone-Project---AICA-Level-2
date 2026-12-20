"""Zerodha Console report readers.

Files are detected by content, not by file name. Every sheet is read row by row
(Zerodha exports often declare wrong sheet dimensions). Leading empty columns are
stripped. Each reader returns pandas DataFrames plus a list of source notes.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from pathlib import Path
import openpyxl
import pandas as pd

def _rows(ws):
    out = []
    for r in ws.iter_rows(values_only=True):
        r = list(r)
        while r and r[0] is None:
            r.pop(0)
        while r and r[-1] is None:
            r.pop()
        if any(c not in (None, '') for c in r):
            out.append(r)
    return out

def _num(x):
    if x is None or x == '':
        return 0.0
    if isinstance(x, bool):
        return float(x)
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).replace(',', '').replace('₹', '').strip()
    neg = s.startswith('(') and s.endswith(')')
    s = s.strip('()')
    try:
        v = float(s)
    except ValueError:
        return 0.0
    return -v if neg else v

@dataclass
class ZerodhaData:
    client_id: str = ''
    client_name: str = ''
    pan: str = ''
    fy_start: str = '2025-04-01'
    fy_end: str = '2026-03-31'
    tradebook: pd.DataFrame = None
    exits: pd.DataFrame = None            # trade-wise exits from Tax P&L
    summary: dict = field(default_factory=dict)  # control totals from Tax P&L summary sheets
    charges: pd.DataFrame = None          # segment / head / amount (FY actual from Tax P&L)
    other_dc: pd.DataFrame = None
    dividends: pd.DataFrame = None
    ledger: pd.DataFrame = None
    ledger_opening: float = 0.0
    ledger_closing: float = 0.0
    holdings: dict = field(default_factory=dict)   # as_of -> DataFrame
    contract_notes: pd.DataFrame = None
    open_positions: pd.DataFrame = None
    sources: list = field(default_factory=list)    # manifest rows
    issues: list = field(default_factory=list)

def detect(path: Path) -> str:
    wb = openpyxl.load_workbook(path, read_only=False, data_only=True)
    names = [ws.title for ws in wb.worksheets]
    first = ' '.join(str(c) for r in _rows(wb.worksheets[0])[:6] for c in r if c is not None)
    if any(n.startswith('Tradewise Exits') for n in names):
        return 'taxpnl'
    if 'Tradebook for' in first:
        return 'tradebook'
    if 'Ledger for' in first:
        return 'ledger'
    if 'Holdings Statement' in first:
        return 'holdings'
    if 'CONTRACT NOTE' in first.upper():
        return 'contract_notes'
    return 'unknown'

def _client(rows, data):
    for r in rows[:8]:
        if len(r) >= 2:
            k = str(r[0]).strip()
            if k == 'Client ID': data.client_id = str(r[1])
            elif k == 'Client Name': data.client_name = str(r[1])
            elif k == 'PAN': data.pan = str(r[1])

EXIT_BLOCKS = {'Equity - Intraday': 'INTRADAY', 'Equity - Short Term': 'DELIVERY_ST', 'Equity - Long Term': 'DELIVERY_LT',
               'Equity - Buyback': 'BUYBACK', 'Non Equity': 'NON_EQUITY', 'Mutual Funds': 'MF', 'F&O': 'FNO',
               'Currency': 'CURRENCY', 'Commodity': 'COMMODITY'}

def read_taxpnl(path, data):
    wb = openpyxl.load_workbook(path, data_only=True)
    # --- trade-wise exits
    ws = next(w for w in wb.worksheets if w.title.startswith('Tradewise Exits'))
    rows = _rows(ws); _client(rows, data)
    m = re.search(r'(\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})', ' '.join(str(r[0]) for r in rows[:8]))
    if m: data.fy_start, data.fy_end = m.group(1), m.group(2)
    recs, block, hdr = [], None, None
    for i, r in enumerate(rows):
        if len(r) == 1 and str(r[0]).strip() in EXIT_BLOCKS:
            block = EXIT_BLOCKS[str(r[0]).strip()]; hdr = None; continue
        if block and r and r[0] == 'Symbol':
            hdr = [str(h).strip() for h in r]; continue
        if block and hdr and len(r) >= 5:
            d = dict(zip(hdr, r))
            recs.append({'segment': block, 'symbol': d.get('Symbol'), 'isin': d.get('ISIN', ''),
                         'entry_date': str(d.get('Entry Date'))[:10], 'exit_date': str(d.get('Exit Date'))[:10],
                         'qty': _num(d.get('Quantity')), 'buy_value': _num(d.get('Buy Value')), 'sell_value': _num(d.get('Sell Value')),
                         'profit': _num(d.get('Profit')), 'holding_days': _num(d.get('Period of Holding')),
                         'fmv': _num(d.get('Fair Market Value')), 'taxable_profit': _num(d.get('Taxable Profit', d.get('Non-Taxable Profit'))),
                         'turnover': _num(d.get('Turnover')),
                         'brokerage': _num(d.get('Brokerage')), 'exch_chg': _num(d.get('Exchange Transaction Charges')),
                         'ipft': _num(d.get('IPFT')), 'sebi': _num(d.get('SEBI Charges')), 'cgst': _num(d.get('CGST')),
                         'sgst': _num(d.get('SGST')), 'igst': _num(d.get('IGST')), 'stamp': _num(d.get('Stamp Duty')),
                         'stt': _num(d.get('STT')), 'src_row': i + 1})
    data.exits = pd.DataFrame(recs)
    # --- summaries and charges
    ch = []
    for sheet, seg in (('Equity and Non Equity', 'EQUITY'), ('F&O', 'FNO'), ('Currency', 'CURRENCY'), ('Commodity', 'COMMODITY'), ('Mutual Funds', 'MF')):
        if sheet not in wb.sheetnames: continue
        rs = _rows(wb[sheet]); mode = None
        for r in rs:
            k = str(r[0]).strip()
            if k in ('Realized Profit Breakdown', 'Turnover Breakdown'): mode = 'sum'; continue
            if k == 'Charges': mode = 'charges'; continue
            if k == 'Account Head': continue
            if k == 'Other Charges': mode = 'other'; continue
            if k in ('Intraday', 'Options', 'Futures', 'Short Term', 'Long Term', 'Short Term Trades Equity') or k == 'Symbol': mode = None; continue
            if len(r) >= 2 and mode == 'sum':
                data.summary[f'{seg}: {k}'] = _num(r[1])
            elif len(r) >= 2 and mode == 'charges':
                ch.append({'segment': seg, 'head': k, 'amount': _num(r[1])})
            elif len(r) >= 2 and mode == 'other':
                data.summary[f'{seg}: {k}'] = _num(r[1])
    data.charges = pd.DataFrame(ch)
    # --- other debits & credits
    if 'Other Debits and Credits' in wb.sheetnames:
        recs, seg = [], None
        for i, r in enumerate(_rows(wb['Other Debits and Credits'])):
            if len(r) == 1 and str(r[0]) in ('Equity', 'F&O', 'Currency', 'Commodity', 'Mutual Funds'):
                seg = str(r[0]); continue
            if r[0] == 'Particulars' or len(r) < 4 or seg is None: continue
            recs.append({'segment': seg, 'particulars': str(r[0]), 'date': str(r[1])[:10], 'debit': _num(r[2]), 'credit': _num(r[3]), 'src_row': i + 1})
        data.other_dc = pd.DataFrame(recs)
    # --- dividends
    if 'Equity Dividends' in wb.sheetnames:
        recs = []
        for r in _rows(wb['Equity Dividends']):
            if len(r) >= 6 and r[0] != 'Symbol' and re.match(r'\d{4}-\d{2}-\d{2}', str(r[2])):
                recs.append({'symbol': r[0], 'isin': r[1], 'ex_date': str(r[2])[:10], 'qty': _num(r[3]), 'dps': _num(r[4]), 'amount': _num(r[5])})
        data.dividends = pd.DataFrame(recs)
    # --- open positions
    ops = []
    for w in wb.worksheets:
        if w.title.startswith('Open Positions'):
            asof = w.title.split('as of')[-1].strip(); seg = None; hdr = None
            for r in _rows(w):
                if len(r) == 1 and str(r[0]).startswith('Open Positions for'): seg = str(r[0]).replace('Open Positions for', '').strip(); continue
                if r[0] == 'Symbol': hdr = r; continue
                if hdr and len(r) >= 5: ops.append({'as_of': asof, 'segment': seg, **dict(zip(hdr, r))})
    data.open_positions = pd.DataFrame(ops)
    if 'Ledger Balances' in wb.sheetnames:
        broker = None
        for r in _rows(wb['Ledger Balances']):
            if len(r) == 1 and not str(r[0]).startswith('Ledger Balances'): broker = str(r[0]); continue
            if len(r) >= 2 and str(r[0]) in ('Opening Balance', 'Closing Balance'):
                data.summary[f'Ledger balance {broker}: {r[0]}'] = _num(r[1])

def read_tradebook(path, data):
    wb = openpyxl.load_workbook(path, data_only=True)
    recs = []
    for ws in wb.worksheets:
        rows = _rows(ws); _client(rows, data); hdr = None
        for i, r in enumerate(rows):
            if r and r[0] == 'Symbol': hdr = [str(h) for h in r]; continue
            if hdr and len(r) >= len(hdr) - 2:
                d = dict(zip(hdr, r))
                recs.append({'symbol': d['Symbol'], 'isin': d.get('ISIN'), 'date': str(d['Trade Date'])[:10], 'exchange': d.get('Exchange'),
                             'segment': d.get('Segment'), 'series': d.get('Series'), 'side': str(d['Trade Type']).lower(),
                             'auction': bool(d.get('Auction')), 'qty': _num(d['Quantity']), 'price': _num(d['Price']),
                             'trade_id': str(d.get('Trade ID')), 'order_id': str(d.get('Order ID')), 'time': str(d.get('Order Execution Time')), 'src_row': i + 1})
    df = pd.DataFrame(recs)
    if len(df):
        df['value'] = df['qty'] * df['price']
        dup = df.duplicated(['trade_id', 'order_id', 'exchange', 'symbol', 'side', 'qty', 'price'])
        if dup.any(): data.issues.append(('Warning', 'Tradebook', f'{int(dup.sum())} duplicate trade rows removed'))
        df = df[~dup]
    data.tradebook = df

def read_ledger(path, data):
    wb = openpyxl.load_workbook(path, data_only=True)
    rows = _rows(wb.worksheets[0]); _client(rows, data); hdr = None; recs = []
    for i, r in enumerate(rows):
        if r and r[0] == 'Particulars': hdr = [str(h) for h in r]; continue
        if hdr and r and r[0] == 'Opening Balance': data.ledger_opening = _num(r[-1]); continue
        if hdr and r and r[0] == 'Closing Balance': data.ledger_closing = _num(r[-1]); continue
        if hdr and len(r) >= 6:
            d = dict(zip(hdr, r))
            recs.append({'particulars': str(d['Particulars']), 'date': str(d['Posting Date'])[:10], 'cost_center': d.get('Cost Center'),
                         'voucher_type': d.get('Voucher Type'), 'debit': _num(d['Debit']), 'credit': _num(d['Credit']),
                         'net_balance': _num(d.get('Net Balance')), 'src_row': i + 1})
    df = pd.DataFrame(recs)
    if len(df) and not data.ledger_closing:
        data.ledger_closing = df['net_balance'].iloc[-1]
    data.ledger = df

def read_holdings(path, data):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb['Equity'] if 'Equity' in wb.sheetnames else wb.worksheets[0]
    rows = _rows(ws); _client(rows, data); asof = None; hdr = None; recs = []
    for r in rows:
        m = re.search(r'as on (\d{4}-\d{2}-\d{2})', str(r[0]))
        if m: asof = m.group(1)
        if r and r[0] == 'Symbol': hdr = [str(h) for h in r]; continue
        if hdr and len(r) >= 8:
            d = dict(zip(hdr, r))
            recs.append({'symbol': d['Symbol'], 'isin': d.get('ISIN'), 'sector': d.get('Sector'),
                         'qty_available': _num(d.get('Quantity Available')), 'qty_discrepant': _num(d.get('Quantity Discrepant')),
                         'qty_long_term': _num(d.get('Quantity Long Term')), 'qty_pledged_margin': _num(d.get('Quantity Pledged (Margin)')),
                         'qty_pledged_loan': _num(d.get('Quantity Pledged (Loan)')), 'avg_price': _num(d.get('Average Price')),
                         'close_price': _num(d.get('Previous Closing Price')), 'unrealised': _num(d.get('Unrealized P&L'))})
    df = pd.DataFrame(recs)
    if len(df):
        df['qty_held'] = df['qty_available'] + df['qty_pledged_margin'] + df['qty_pledged_loan']
    data.holdings[asof or path.stem] = df

def read_contract_notes(path, data):
    wb = openpyxl.load_workbook(path, data_only=True)
    recs = []
    for ws in wb.worksheets:
        rows = _rows(ws); info = {'sheet': ws.title}
        for r in rows:
            k = str(r[0]).strip()
            nxt = [c for c in r[1:] if c not in (None, '')]
            if k.startswith('CONTRACT NOTE NO') and nxt: info['cn_no'] = nxt[0]
            elif k == 'Trade Date:' and nxt: info['trade_date'] = nxt[0]
            elif len(r) >= 2 and ('(₹)' in k or 'obligation' in k.lower()):
                key = re.sub(r'\s*\(.*', '', k).strip()
                vals = [c for c in r[1:] if c not in (None, '')]
                info[key] = _num(vals[-1]) if vals else 0.0
        recs.append(info)
    data.contract_notes = pd.DataFrame(recs)

READERS = {'taxpnl': read_taxpnl, 'tradebook': read_tradebook, 'ledger': read_ledger, 'holdings': read_holdings, 'contract_notes': read_contract_notes}

def load_folder(paths) -> ZerodhaData:
    import hashlib
    data = ZerodhaData()
    for p in sorted(Path(x) for x in paths):
        if p.suffix.lower() not in ('.xlsx', '.xlsm'): continue
        kind = detect(p)
        sha = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
        if kind == 'unknown':
            data.issues.append(('Warning', p.name, 'File type not recognised - skipped')); continue
        READERS[kind](p, data)
        data.sources.append({'file': p.name, 'type': kind, 'sha256_16': sha})
    for need in ('taxpnl', 'tradebook', 'ledger', 'holdings'):
        if need not in [s['type'] for s in data.sources]:
            data.issues.append(('Blocking', need, f'Required {need} report not supplied'))
    return data
