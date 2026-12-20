"""A small stand-in for the TallyPrime XML server, used by the automated tests and for demonstrations
when TallyPrime is not installed. It understands the requests sent by tradebooks.tally_live:
GET (server running), Export Collection (Company, Group, Ledger, StockItem, StockGroup, Unit, Voucher)
and Import Data (masters and vouchers, ACTION="Create" only; duplicates are rejected, never altered).

Run:  python tools/mock_tally.py 9000
"""
from __future__ import annotations
import re, sys, threading, html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

DEFAULT_GROUPS = {
    'Capital Account': '', 'Reserves & Surplus': 'Capital Account', 'Current Assets': '', 'Bank Accounts': 'Current Assets', 'Cash-in-Hand': 'Current Assets',
    'Deposits (Asset)': 'Current Assets', 'Loans & Advances (Asset)': 'Current Assets', 'Stock-in-Hand': 'Current Assets', 'Sundry Debtors': 'Current Assets',
    'Current Liabilities': '', 'Duties & Taxes': 'Current Liabilities', 'Provisions': 'Current Liabilities', 'Sundry Creditors': 'Current Liabilities',
    'Loans (Liability)': '', 'Secured Loans': 'Loans (Liability)', 'Unsecured Loans': 'Loans (Liability)', 'Bank OD A/c': 'Loans (Liability)',
    'Fixed Assets': '', 'Investments': '', 'Suspense A/c': '', 'Sales Accounts': '', 'Purchase Accounts': '', 'Direct Incomes': '', 'Indirect Incomes': '',
    'Direct Expenses': '', 'Indirect Expenses': '', 'Misc. Expenses (ASSET)': '', 'Branch / Divisions': ''}

class Store:
    def __init__(self, company='TEST TradeBooks'):
        self.company = company; self.groups = dict(DEFAULT_GROUPS); self.ledgers = {}; self.items = {}; self.units = set(); self.stock_groups = set()
        self.vouchers = {}; self.lock = threading.Lock()

    def closing(self, name, upto='99991231'):
        op = self.ledgers[name]['opening']
        return op + sum(a for v in self.vouchers.values() if v['date'] <= upto for l, a in v['entries'] if l == name)

def _e(s): return escape(str(s), {'"': '&quot;'})

def make_handler(store: Store):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, body):
            b = body.encode('utf-8'); self.send_response(200); self.send_header('Content-Type', 'text/xml; charset=utf-8')
            self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            self._send('<RESPONSE>TallyPrime Server is Running</RESPONSE>')
        def do_POST(self):
            x = self.rfile.read(int(self.headers.get('Content-Length', 0))).decode('utf-8')
            if getattr(store, 'delay', 0): import time; time.sleep(store.delay)
            with store.lock:
                if '<TALLYREQUEST>Export</TALLYREQUEST>' in x: self._send(self.export(x))
                else: self._send(self.imp(x))
        def export(self, x):
            typ = re.search(r'<TYPE>([^<]+)</TYPE>\s*<FETCH>', x).group(1)
            s = store; rows = []
            if typ == 'Company': rows = [f'<COMPANY NAME="{_e(s.company)}"><NAME>{_e(s.company)}</NAME></COMPANY>']
            elif typ == 'Group': rows = [f'<GROUP NAME="{_e(g)}"><PARENT>{_e(p)}</PARENT></GROUP>' for g, p in s.groups.items()]
            elif typ == 'Unit': rows = [f'<UNIT NAME="{_e(u)}"></UNIT>' for u in s.units]
            elif typ == 'StockGroup': rows = [f'<STOCKGROUP NAME="{_e(u)}"></STOCKGROUP>' for u in s.stock_groups]
            elif typ == 'Ledger':
                upto = (re.search(r'<SVTODATE[^>]*>(\d+)</SVTODATE>', x) or [None, '99991231'])[1]
                rows = [f'<LEDGER NAME="{_e(n)}"><PARENT>{_e(l["parent"])}</PARENT><OPENINGBALANCE>{l["opening"]:.2f}</OPENINGBALANCE>'
                        f'<CLOSINGBALANCE>{s.closing(n, upto):.2f}</CLOSINGBALANCE></LEDGER>' for n, l in s.ledgers.items()]
            elif typ == 'StockItem':
                rows = [f'<STOCKITEM NAME="{_e(n)}"><PARENT>{_e(i["parent"])}</PARENT><NAME.LIST>' + ''.join(f'<NAME>{_e(a)}</NAME>' for a in i['names'])
                        + '</NAME.LIST></STOCKITEM>' for n, i in s.items.items()]
            elif typ == 'Voucher':
                rows = [f'<VOUCHER><DATE>{v["date"]}</DATE><GUID>{_e(k)}</GUID><REFERENCE>{_e(v["ref"])}</REFERENCE></VOUCHER>' for k, v in s.vouchers.items()]
            return '<ENVELOPE><BODY><DATA><COLLECTION>' + ''.join(rows) + '</COLLECTION></DATA></BODY></ENVELOPE>'
        def imp(self, x):
            s = store; created = errors = 0; msgs = []
            for m in re.finditer(r'<TALLYMESSAGE[^>]*>(.*?)</TALLYMESSAGE>', x, re.S):
                body = m.group(1); tag = re.match(r'\s*<(\w+)', body).group(1)
                name = html.unescape((re.search(r'NAME="([^"]*)"', body) or [None, ''])[1])
                if tag == 'UNIT':
                    if name in s.units: errors += 1; msgs.append(f'Unit {name} exists'); continue
                    s.units.add(name); created += 1
                elif tag == 'STOCKGROUP':
                    if name in s.stock_groups: errors += 1; continue
                    s.stock_groups.add(name); created += 1
                elif tag == 'GROUP':
                    if name in s.groups: errors += 1; continue
                    s.groups[name] = html.unescape(re.search(r'<PARENT>([^<]*)</PARENT>', body).group(1)); created += 1
                elif tag == 'LEDGER':
                    if name in s.ledgers: errors += 1; msgs.append(f'Ledger {name} exists'); continue
                    ob = re.search(r'<OPENINGBALANCE>([^<]*)</OPENINGBALANCE>', body)
                    s.ledgers[name] = {'parent': html.unescape(re.search(r'<PARENT>([^<]*)</PARENT>', body).group(1)), 'opening': float(ob.group(1)) if ob else 0.0}; created += 1
                elif tag == 'STOCKITEM':
                    if name in s.items: errors += 1; msgs.append(f'Stock item {name} exists'); continue
                    s.items[name] = {'parent': (re.search(r'<PARENT>([^<]*)</PARENT>', body) or [None, ''])[1], 'names': [html.unescape(x) for x in re.findall(r'<NAME>([^<]*)</NAME>', body)]}; created += 1
                elif tag == 'VOUCHER':
                    rid = re.search(r'REMOTEID="([^"]*)"', body).group(1)
                    if rid in s.vouchers: errors += 1; msgs.append(f'Voucher {rid} exists'); continue
                    ents = [(html.unescape(l), float(a)) for blk in re.findall(r'<(?:ALLLEDGERENTRIES|LEDGERENTRIES|ACCOUNTINGALLOCATIONS)\.LIST>(.*?)</(?:ALLLEDGERENTRIES|LEDGERENTRIES|ACCOUNTINGALLOCATIONS)\.LIST>', body, re.S)
                            for l, a in re.findall(r'<LEDGERNAME>([^<]*)</LEDGERNAME>.*?<AMOUNT>([^<]*)</AMOUNT>', blk, re.S)]
                    missing = [l for l, _ in ents if l not in s.ledgers]
                    for it in map(html.unescape, re.findall(r'<STOCKITEMNAME>([^<]*)</STOCKITEMNAME>', body)):
                        if it not in s.items: missing.append('item ' + it)
                    if missing: errors += 1; msgs.append(f'Voucher {rid}: missing {missing[0]}'); continue
                    s.vouchers[rid] = {'date': re.search(r'<DATE>(\d+)</DATE>', body).group(1),
                                       'ref': (re.search(r'<REFERENCE>([^<]*)</REFERENCE>', body) or [None, ''])[1], 'entries': ents}; created += 1
            le = ''.join(f'<LINEERROR>{_e(m)}</LINEERROR>' for m in msgs[:20])
            return (f'<ENVELOPE><HEADER><VERSION>1</VERSION><STATUS>1</STATUS></HEADER><BODY><DATA><IMPORTRESULT><CREATED>{created}</CREATED>'
                    f'<ALTERED>0</ALTERED><DELETED>0</DELETED><ERRORS>{errors}</ERRORS><EXCEPTIONS>0</EXCEPTIONS>{le}</IMPORTRESULT></DATA></BODY></ENVELOPE>')
    return H

def start(port=0, company='TEST TradeBooks'):
    store = Store(company); srv = ThreadingHTTPServer(('127.0.0.1', port), make_handler(store))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, store

if __name__ == '__main__':
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 9000
    srv, _ = start(p); print(f'Mock TallyPrime server on http://localhost:{srv.server_address[1]} - Ctrl+C to stop')
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        srv.shutdown()
