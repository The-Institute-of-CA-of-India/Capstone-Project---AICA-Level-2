"""TallyPrime XML export (inventory-enabled company).

Files:
  01_Masters.xml   - units, stock group, stock items (with opening stock), ledgers (with opening balances)
  02_Vouchers.xml  - Purchase / Sales (item invoice), Journal, Receipt, Payment, Stock Journal
  Import order in TallyPrime: Gateway > Import > Masters (01) then Transactions (02), into a TEST company first.
Sign convention: debit = ISDEEMEDPOSITIVE Yes with negative AMOUNT; credit = No with positive AMOUNT.
"""
from __future__ import annotations
from pathlib import Path
from xml.sax.saxutils import escape
import hashlib, json
from .engine import LEDGER_GROUPS, BROKER, EXPENSE_GROUPS

UNIT = 'Nos'
STOCK_GROUP = 'Equity Shares - Stock-in-Trade'

def _d(date): return date.replace('-', '')
def _a(x): return f'{x:.2f}'
def _q(q): return f' {q:g} {UNIT}'
def _e(s): return escape(str(s), {'"': '&quot;'})

def envelope(report, body, company):
    sv = f'<STATICVARIABLES><SVCURRENTCOMPANY>{_e(company)}</SVCURRENTCOMPANY></STATICVARIABLES>' if company else ''
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<ENVELOPE>\n <HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>\n <BODY>\n  <IMPORTDATA>\n'
            f'   <REQUESTDESC><REPORTNAME>{report}</REPORTNAME>{sv}</REQUESTDESC>\n   <REQUESTDATA>\n{body}   </REQUESTDATA>\n  </IMPORTDATA>\n </BODY>\n</ENVELOPE>\n')

def masters_xml(res, company='', skip=None, with_opening=True):
    """skip: {'ledgers': set, 'stock_items': set, 'groups': set, 'units': set, 'stock_groups': set} of masters already in Tally (live mode)."""
    t = res.trading; out = []; skip = skip or {}
    sk = lambda k: skip.get(k, set())
    if UNIT not in sk('units'): out.append(f'<TALLYMESSAGE xmlns:UDF="TallyUDF"><UNIT NAME="{UNIT}" ACTION="Create"><NAME>{UNIT}</NAME><ISSIMPLEUNIT>Yes</ISSIMPLEUNIT>'
               f'<DECIMALPLACES>0</DECIMALPLACES></UNIT></TALLYMESSAGE>\n')
    if STOCK_GROUP not in sk('stock_groups'): out.append(f'<TALLYMESSAGE xmlns:UDF="TallyUDF"><STOCKGROUP NAME="{_e(STOCK_GROUP)}" ACTION="Create"><NAME.LIST><NAME>{_e(STOCK_GROUP)}</NAME></NAME.LIST>'
               f'<PARENT/><ISADDABLE>No</ISADDABLE></STOCKGROUP></TALLYMESSAGE>\n')
    open_total = 0.0
    used = set()                                   # every name and alias must be unique in Tally
    for _, r in t.iterrows():
        moves = sum(abs(float(r[k])) for k in ('open_qty', 'purch_qty', 'other_add_qty', 'sale_qty', 'close_qty', 'open_value'))
        if moves < 0.0001: continue                # e.g. holdings 'Others' lines with only discrepant quantity: no master needed
        oq, ov = r.open_qty, round(r.open_value, 2)
        if abs(oq) < 0.0001: ov = 0.0          # Tally cannot hold value without quantity; residual stays in books only
        open_total += ov
        rate = (ov / oq) if oq else 0.0
        ob = (f'<OPENINGBALANCE>{_q(oq)}</OPENINGBALANCE><OPENINGRATE>{rate:.4f}/{UNIT}</OPENINGRATE><OPENINGVALUE>{_a(-ov)}</OPENINGVALUE>'
              if abs(oq) > 0 or abs(ov) > 0 else '')
        if r.symbol in sk('stock_items'): continue
        isin = str(r['isin'] or '').strip()
        if isin.lower() in ('nan', 'none') or isin.upper() == str(r.symbol).upper() or isin.upper() in used: isin = ''
        used.add(str(r.symbol).upper())
        if isin: used.add(isin.upper())
        alias = f'<NAME>{_e(isin)}</NAME>' if isin else ''
        out.append(f'<TALLYMESSAGE xmlns:UDF="TallyUDF"><STOCKITEM NAME="{_e(r.symbol)}" ACTION="Create"><NAME.LIST><NAME>{_e(r.symbol)}</NAME>{alias}</NAME.LIST>'
                   f'<PARENT>{_e(STOCK_GROUP)}</PARENT><BASEUNITS>{UNIT}</BASEUNITS><COSTINGMETHOD>FIFO</COSTINGMETHOD><VALUATIONMETHOD>Avg. Price</VALUATIONMETHOD>'
                   f'<ISBATCHWISEON>No</ISBATCHWISEON>{ob}</STOCKITEM></TALLYMESSAGE>\n')
    for gname, parent in EXPENSE_GROUPS.items():
        if gname == parent or gname in sk('groups'): continue
        out.append(f'<TALLYMESSAGE xmlns:UDF="TallyUDF"><GROUP NAME="{_e(gname)}" ACTION="Create"><NAME.LIST><NAME>{_e(gname)}</NAME></NAME.LIST>'
                   f'<PARENT>{_e(parent)}</PARENT><ISSUBLEDGER>No</ISSUBLEDGER><AFFECTSGROSSPROFIT>No</AFFECTSGROSSPROFIT></GROUP></TALLYMESSAGE>\n')
    ledgers = sorted(set(res.journal.ledger) | {BROKER, 'Capital Account'})
    tbo = res.tb.set_index('ledger').opening
    # opening difference (broker + MTM + stock) is closed into Capital so Tally shows no 'Difference in opening balances'
    other_open = {l: round(float(tbo.get(l, 0.0)), 2) for l in ledgers if l != 'Capital Account'}
    cap_open = round(sum(other_open.values()) + round(open_total, 2), 2)
    for l in ledgers:
        if l in sk('ledgers'): continue
        g = LEDGER_GROUPS.get(l, 'Suspense A/c')
        ob = -other_open.get(l, 0.0) if l != 'Capital Account' else cap_open
        inv = '<AFFECTSSTOCK>Yes</AFFECTSSTOCK>' if g in ('Purchase Accounts', 'Sales Accounts') else ''
        out.append(f'<TALLYMESSAGE xmlns:UDF="TallyUDF"><LEDGER NAME="{_e(l)}" ACTION="Create"><NAME.LIST><NAME>{_e(l)}</NAME></NAME.LIST>'
                   f'<PARENT>{_e(g)}</PARENT><ISBILLWISEON>No</ISBILLWISEON>{inv}{f"<OPENINGBALANCE>{_a(ob)}</OPENINGBALANCE>" if with_opening else ""}</LEDGER></TALLYMESSAGE>\n')
    return envelope('All Masters', ''.join(out), company), {'stock_items': len(t), 'ledgers': len(ledgers), 'opening_stock': round(open_total, 2), 'capital_opening': cap_open}

def _ledger_entries(lines, tag='ALLLEDGERENTRIES.LIST', party=None):
    x = ''
    for l, a in lines:
        dr = a > 0
        p = '<ISPARTYLEDGER>Yes</ISPARTYLEDGER>' if party and l == party else ''
        x += f'<{tag}><LEDGERNAME>{_e(l)}</LEDGERNAME><ISDEEMEDPOSITIVE>{"Yes" if dr else "No"}</ISDEEMEDPOSITIVE>{p}<AMOUNT>{_a(-a)}</AMOUNT></{tag}>'
    return x

def voucher_xml(v, name_map=None):
    name_map = name_map or {}
    vt = v['type']; date = _d(v['date']); guid = 'TB-' + hashlib.sha1(v['ref'].encode()).hexdigest()[:20]
    head = (f'<VOUCHER REMOTEID="{guid}" VCHTYPE="{vt}" ACTION="Create" OBJVIEW="{{view}}"><DATE>{date}</DATE><EFFECTIVEDATE>{date}</EFFECTIVEDATE>'
            f'<VOUCHERTYPENAME>{vt}</VOUCHERTYPENAME><VOUCHERNUMBER>{v["no"]}</VOUCHERNUMBER><REFERENCE>{_e(v["ref"])}</REFERENCE>'
            f'<NARRATION>{_e(v["narration"])}</NARRATION>')
    if vt in ('Purchase', 'Sales') and v['inventory']:
        sym, q, rate, amt = v['inventory'][0]; sym = name_map.get(sym, sym)
        stock_led = [l for l, a in v['lines'] if LEDGER_GROUPS.get(l) in ('Purchase Accounts', 'Sales Accounts')]
        party = [l for l, a in v['lines'] if l not in stock_led][0]
        pur = vt == 'Purchase'
        amt = round(amt, 2); ia = -amt if pur else amt
        inv = (f'<ALLINVENTORYENTRIES.LIST><STOCKITEMNAME>{_e(sym)}</STOCKITEMNAME><ISDEEMEDPOSITIVE>{"Yes" if pur else "No"}</ISDEEMEDPOSITIVE>'
               f'<RATE>{rate:.4f}/{UNIT}</RATE><AMOUNT>{_a(ia)}</AMOUNT><ACTUALQTY>{_q(q)}</ACTUALQTY><BILLEDQTY>{_q(q)}</BILLEDQTY>'
               f'<BATCHALLOCATIONS.LIST><GODOWNNAME>Main Location</GODOWNNAME><BATCHNAME>Primary Batch</BATCHNAME><AMOUNT>{_a(ia)}</AMOUNT>'
               f'<ACTUALQTY>{_q(q)}</ACTUALQTY><BILLEDQTY>{_q(q)}</BILLEDQTY></BATCHALLOCATIONS.LIST>'
               f'<ACCOUNTINGALLOCATIONS.LIST><LEDGERNAME>{_e(stock_led[0])}</LEDGERNAME><ISDEEMEDPOSITIVE>{"Yes" if pur else "No"}</ISDEEMEDPOSITIVE>'
               f'<AMOUNT>{_a(ia)}</AMOUNT></ACCOUNTINGALLOCATIONS.LIST></ALLINVENTORYENTRIES.LIST>')
        pl = [(party, a) for l, a in v['lines'] if l == party]
        body = (head.format(view='Invoice Voucher View') + f'<PARTYLEDGERNAME>{_e(party)}</PARTYLEDGERNAME><PERSISTEDVIEW>Invoice Voucher View</PERSISTEDVIEW>'
                f'<ISINVOICE>Yes</ISINVOICE>' + _ledger_entries(pl, 'LEDGERENTRIES.LIST', party) + inv + '</VOUCHER>')
    elif vt == 'Stock Journal':
        sym, q, rate, amt = v['inventory'][0]; sym = name_map.get(sym, sym)
        body = (head.format(view='Consumption Voucher View') + '<PERSISTEDVIEW>Consumption Voucher View</PERSISTEDVIEW>'
                f'<INVENTORYENTRIESIN.LIST><STOCKITEMNAME>{_e(sym)}</STOCKITEMNAME><ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE><RATE>0/{UNIT}</RATE>'
                f'<AMOUNT>0.00</AMOUNT><ACTUALQTY>{_q(q)}</ACTUALQTY><BILLEDQTY>{_q(q)}</BILLEDQTY>'
                f'<BATCHALLOCATIONS.LIST><GODOWNNAME>Main Location</GODOWNNAME><BATCHNAME>Primary Batch</BATCHNAME><AMOUNT>0.00</AMOUNT>'
                f'<ACTUALQTY>{_q(q)}</ACTUALQTY><BILLEDQTY>{_q(q)}</BILLEDQTY></BATCHALLOCATIONS.LIST></INVENTORYENTRIESIN.LIST></VOUCHER>')
    else:
        body = head.format(view='Accounting Voucher View') + '<PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW>' + _ledger_entries(v['lines']) + '</VOUCHER>'
    return f'<TALLYMESSAGE xmlns:UDF="TallyUDF">{body}</TALLYMESSAGE>\n'

def export(res, folder, company=''):
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    m, mstats = masters_xml(res, company)
    (folder / '01_Masters.xml').write_text(m, encoding='utf-8')
    vx = ''.join(voucher_xml(v) for v in res.vouchers)
    (folder / '02_Vouchers.xml').write_text(envelope('Vouchers', vx, company), encoding='utf-8')
    by_type = {}
    for v in res.vouchers: by_type[v['type']] = by_type.get(v['type'], 0) + 1
    manifest = {'company': company or '(currently open company)', 'masters': mstats, 'vouchers': len(res.vouchers), 'by_type': by_type,
                'total_debits': round(sum(a for v in res.vouchers for _, a in v['lines'] if a > 0), 2),
                'sha256_02': hashlib.sha256(vx.encode()).hexdigest(),
                'import_steps': ['Back up data / use a TEST company with inventory enabled and F11 > Integrate accounts with inventory = Yes',
                                 'Gateway of Tally > Import > Masters > 01_Masters.xml', 'Gateway of Tally > Import > Transactions > 02_Vouchers.xml',
                                 'Check Trial Balance and Stock Summary against 03_Accounting_and_Reconciliation.xlsx']}
    (folder / 'Tally_Import_Manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest
