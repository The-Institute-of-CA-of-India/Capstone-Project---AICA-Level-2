"""Live connection to TallyPrime over its XML / HTTP server (default http://localhost:9000).

Enable in TallyPrime: F1 Help > Settings > Connectivity > Client/Server configuration:
  TallyPrime acts as = Both (or Server), Enable ODBC = Yes, Port = 9000. Keep the company open and Tally at the
  Gateway (no report, voucher screen or message box waiting for a key - Tally answers one request at a time).

What this module does
  * ping / list companies
  * read groups, ledgers (balance as at any date), stock items and existing vouchers - each step timed and traced
  * compare with what TradeBooks needs and create ONLY missing masters (matched by name; stock items also by ISIN alias)
  * post vouchers not already in Tally (matched by GUID / REMOTEID / reference); never vouchers dated before the cut-off
  * pull the trial balance (opening = balance on the day before the year starts, closing = balance on the last day)
  * diagnose(): runs every request separately, saves the raw replies and a timing report
Nothing is altered or deleted in Tally: every request uses ACTION="Create" and existing objects are skipped.
"""
from __future__ import annotations
import re, time, html, hashlib, datetime as dt, urllib.request, urllib.error, socket
from pathlib import Path
from xml.sax.saxutils import escape
import pandas as pd

CUTOFF = '20250401'          # never post vouchers dated before FY 2025-26
_CTRL = re.compile(r'&#(?:[0-8]|1[0-9]|2[0-9]|3[01]);|[\x00-\x08\x0b\x0c\x0e-\x1f]')

def _e(s): return escape(str(s), {'"': '&quot;'})
def _clean(t): return _CTRL.sub('', t)

def _num(x):
    try:
        return float(str(x).replace(',', '').split()[0]) if str(x).strip() else 0.0
    except ValueError:
        return 0.0

def day_before(yyyymmdd):
    d = dt.datetime.strptime(yyyymmdd, '%Y%m%d') - dt.timedelta(days=1)
    return d.strftime('%Y%m%d')

class TallyError(Exception):
    pass

class TallyClient:
    def __init__(self, host='localhost', port=9000, timeout=120, trace=None):
        self.url = f'http://{host}:{int(port)}'; self.timeout = timeout; self.trace = trace or (lambda m: None)
        self.raw = {}                       # last raw reply per request id (for diagnostics)

    def _post(self, xml, rid='request'):
        body = ('<?xml version="1.0" encoding="utf-8"?>' + xml).encode('utf-8')
        req = urllib.request.Request(self.url, data=body, headers={'Content-Type': 'text/xml; charset=utf-8', 'Connection': 'close'})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read()
        except (socket.timeout, TimeoutError) as e:
            raise TallyError(f'{rid}: no reply from TallyPrime within {self.timeout} s. Tally answers one request at a time - close any open report, '
                             f'voucher screen or message box in Tally (go to Gateway), then try again or increase the timeout.') from e
        except (urllib.error.URLError, OSError) as e:
            raise TallyError(f'{rid}: cannot reach TallyPrime at {self.url}: {e}') from e
        txt = None
        if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
            txt = raw.decode('utf-16')
        else:
            for enc in ('utf-8', 'utf-16', 'latin-1'):
                try:
                    txt = raw.decode(enc); break
                except UnicodeDecodeError:
                    continue
        txt = _clean(txt or ''); self.raw[rid] = txt
        self.trace(f'  {rid}: {len(raw):,} bytes in {time.time() - t0:.1f} s')
        if '<LINEERROR>' in txt and '<IMPORTRESULT>' not in txt and 'CREATED' not in txt:
            raise TallyError(f'{rid}: Tally reported an error: ' + '; '.join(re.findall(r'<LINEERROR>([^<]*)</LINEERROR>', txt))[:300])
        return txt

    def ping(self):
        try:
            with urllib.request.urlopen(self.url, timeout=min(self.timeout, 15)) as r:
                txt = r.read().decode('utf-8', 'ignore')
            return 'running' in txt.lower(), txt.strip()[:200] or 'No response text'
        except (urllib.error.URLError, OSError) as e:
            return False, f'Cannot reach TallyPrime at {self.url}: {e}'

    def _collection(self, cid, typ, fetch, company='', frm='', to='', extra=''):
        sv = '<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>'
        if company: sv += f'<SVCURRENTCOMPANY>{_e(company)}</SVCURRENTCOMPANY>'
        if frm: sv += f'<SVFROMDATE TYPE="Date">{frm}</SVFROMDATE>'
        if to: sv += f'<SVTODATE TYPE="Date">{to}</SVTODATE>'
        xml = (f'<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>{cid}</ID></HEADER>'
               f'<BODY><DESC><STATICVARIABLES>{sv}</STATICVARIABLES><TDL><TDLMESSAGE><COLLECTION NAME="{cid}" ISMODIFY="No">'
               f'<TYPE>{typ}</TYPE><FETCH>{fetch}</FETCH>{extra}</COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>')
        return self._post(xml, cid)

    @staticmethod
    def _objects(xml, tag):
        out = []
        for m in re.finditer(rf'<{tag}(?=[\s>])([^>]*)>(.*?)</{tag}>', xml, re.S):
            attrs = {k: html.unescape(v) for k, v in re.findall(r'(\w+)="([^"]*)"', m.group(1))}; body = m.group(2)
            fields = {k: html.unescape(v.strip()) for k, v in re.findall(r'<([A-Z.]+)[^>]*>([^<]*)</\1>', body)}
            names = [html.unescape(n.strip()) for n in re.findall(r'<NAME>([^<]*)</NAME>', body)]
            out.append({'attrs': attrs, 'fields': fields, 'names': names, 'body': body})
        return out

    @staticmethod
    def _name(o):
        return (o['attrs'].get('NAME') or o['fields'].get('NAME', '') or (o['names'][0] if o['names'] else '')).strip()

    def companies(self):
        x = self._collection('TBCompanies', 'Company', 'NAME')
        seen = []
        for o in self._objects(x, 'COMPANY'):
            n = self._name(o)
            if n and n not in seen: seen.append(n)
        return seen

    def names(self, company, typ):
        x = self._collection('TBNames' + typ, typ, 'NAME', company)
        return {self._name(o) for o in self._objects(x, typ.upper()) if self._name(o)}

    def groups(self, company):
        x = self._collection('TBGroups', 'Group', 'NAME, PARENT', company)
        return {self._name(o): o['fields'].get('PARENT', '') for o in self._objects(x, 'GROUP') if self._name(o)}

    def balances(self, company, upto, frm=''):
        """Ledger name -> (parent, balance as at `upto`, Dr +). Tally exports debit balances as negative amounts."""
        x = self._collection('TBLedgers' + upto, 'Ledger', 'NAME, PARENT, CLOSINGBALANCE', company, frm or upto, upto)
        return {self._name(o): (o['fields'].get('PARENT', ''), -_num(o['fields'].get('CLOSINGBALANCE', 0)))
                for o in self._objects(x, 'LEDGER') if self._name(o)}

    def ledgers(self, company, frm='', to=''):
        bal = self.balances(company, to or frm, frm)
        return pd.DataFrame([{'ledger': n, 'group': p, 'closing': b} for n, (p, b) in bal.items()], columns=['ledger', 'group', 'closing'])

    def stock_items(self, company):
        x = self._collection('TBStock', 'StockItem', 'NAME, PARENT, NAME.LIST', company)
        return [{'name': self._name(o), 'aliases': o['names']} for o in self._objects(x, 'STOCKITEM') if self._name(o)]

    def voucher_keys(self, company, frm, to):
        x = self._collection('TBVouchers', 'Voucher', 'DATE, VOUCHERTYPENAME, VOUCHERNUMBER, REFERENCE, GUID', company, frm, to)
        keys = set(); n = 0
        for o in self._objects(x, 'VOUCHER'):
            n += 1
            for k in (o['attrs'].get('REMOTEID'), o['fields'].get('GUID'), o['fields'].get('REMOTEID')):
                if k: keys.add(k)
            if o['fields'].get('REFERENCE'): keys.add('REF:' + o['fields']['REFERENCE'])
        self.trace(f'  vouchers already in Tally for the period: {n:,}')
        return keys

    def import_xml(self, xml, rid='Import'):
        t = self._post(xml, rid)
        g = lambda k: int(m.group(1)) if (m := re.search(rf'<{k}>\s*(-?\d+)\s*</{k}>', t)) else 0
        errs = re.findall(r'<LINEERROR>([^<]*)</LINEERROR>', t)
        return {'created': g('CREATED'), 'altered': g('ALTERED'), 'errors': g('ERRORS'), 'exceptions': g('EXCEPTIONS'), 'messages': errs[:20], 'raw': t[:500]}

    # ------------------------------------------------------------------ higher level
    def trial_balance(self, company, frm, to):
        """Opening = balance on the day before `frm` (works for companies holding several years); closing = balance on `to`."""
        grp = self.groups(company)
        close = self.balances(company, to, frm)
        opening = self.balances(company, day_before(frm))
        def chain(g):
            out, seen = [], set()
            while g and g not in seen and g.lower() != 'primary':
                out.append(g); seen.add(g); g = grp.get(g, '')
            return ' > '.join(out)
        rows = [{'ledger': n, 'group': p, 'chain': chain(p), 'opening': opening.get(n, (p, 0.0))[1], 'closing': b} for n, (p, b) in close.items()]
        return pd.DataFrame(rows, columns=['ledger', 'group', 'chain', 'opening', 'closing'])

    def diagnose(self, company, frm, to, folder=None):
        steps = [('Server running', lambda: self.ping()[1]), ('Companies', self.companies), ('Groups', lambda: self.groups(company)),
                 ('Ledgers - closing', lambda: self.balances(company, to, frm)), ('Ledgers - opening', lambda: self.balances(company, day_before(frm))),
                 ('Stock items', lambda: self.stock_items(company)), ('Units', lambda: self.names(company, 'Unit')),
                 ('Vouchers in period', lambda: self.voucher_keys(company, frm, to))]
        rep = []
        for name, fn in steps:
            t0 = time.time()
            try:
                v = fn(); rep.append((name, round(time.time() - t0, 1), len(v) if hasattr(v, '__len__') and not isinstance(v, str) else str(v)[:60], 'OK'))
            except Exception as e:
                rep.append((name, round(time.time() - t0, 1), '', f'FAILED: {e}'))
        if folder:
            f = Path(folder); f.mkdir(parents=True, exist_ok=True)
            for k, v in self.raw.items(): (f / f'{k}.xml').write_text(v[:5_000_000], encoding='utf-8')
            (f / 'report.txt').write_text('\n'.join(f'{a:24s} {b:6.1f} s  {c}  {d}' for a, b, c, d in rep), encoding='utf-8')
        return rep

def plan_push(client, company, res, frm, to, log=None):
    """Compare TradeBooks masters / vouchers with what already exists in the company."""
    from .engine import EXPENSE_GROUPS
    log = log or (lambda m: None)
    log('Reading groups ...'); grp = client.groups(company)
    log('Reading ledgers ...'); led = set(client.balances(company, to, frm))
    log('Reading stock items ...'); items = client.stock_items(company)
    log('Reading units and stock groups ...'); units = client.names(company, 'Unit'); sgroups = client.names(company, 'StockGroup')
    log('Reading vouchers of the period (duplicate check) ...'); keys = client.voucher_keys(company, frm, to)
    by_alias = {}
    for it in items:
        for a in [it['name']] + it['aliases']:
            if a.strip() and a.strip().lower() not in ('nan', 'none'): by_alias[a.strip().upper()] = it['name']
    name_map = {}; new_items = []
    for _, r in res.trading.iterrows():
        if sum(abs(float(r[k])) for k in ('open_qty', 'purch_qty', 'other_add_qty', 'sale_qty', 'close_qty', 'open_value')) < 0.0001: continue
        hit = by_alias.get(str(r.symbol).upper()) or (by_alias.get(str(r['isin']).upper()) if r['isin'] else None)
        if hit: name_map[r.symbol] = hit
        else: new_items.append(r.symbol)
    need_led = sorted(set(res.journal.ledger) | {'Capital Account'})
    new_led = [l for l in need_led if l not in led]
    new_groups = [g for g, p in EXPENSE_GROUPS.items() if g != p and g not in grp]
    todo, skip_dup, skip_old = [], 0, 0
    for v in res.vouchers:
        rid = 'TB-' + hashlib.sha1(v['ref'].encode()).hexdigest()[:20]
        if v['date'].replace('-', '') < CUTOFF: skip_old += 1; continue
        if rid in keys or ('REF:' + v['ref']) in keys: skip_dup += 1; continue
        todo.append(v)
    return {'company': company, 'new_groups': new_groups, 'existing_groups': set(grp), 'existing_units': units, 'existing_stock_groups': sgroups,
            'new_ledgers': new_led, 'existing_ledgers': len(need_led) - len(new_led), 'new_stock_items': new_items, 'matched_stock_items': name_map,
            'vouchers_to_post': todo, 'duplicates_skipped': skip_dup, 'old_skipped': skip_old, 'opening_with_masters': len(led) == 0}

def push(client, res, plan, batch=100, log=print):
    """Create missing masters (opening balances only when the company has no ledgers yet), then post new vouchers in batches."""
    from . import tally_xml
    company = plan['company']; out = {'masters': None, 'vouchers': {'created': 0, 'errors': 0, 'messages': []}}
    skip = {'ledgers': set(l for l in set(res.journal.ledger) | {'Capital Account'} if l not in plan['new_ledgers']),
            'stock_items': set(plan['matched_stock_items']), 'groups': plan['existing_groups'], 'units': plan['existing_units'],
            'stock_groups': plan['existing_stock_groups']}
    mx, _ = tally_xml.masters_xml(res, company, skip=skip, with_opening=plan['opening_with_masters'])
    r = client.import_xml(mx, 'ImportMasters'); out['masters'] = r
    log(f"Masters: created {r['created']}, altered {r['altered']}, errors {r['errors']}" + ''.join(f'\n  {m}' for m in r['messages'][:5]))
    vs = plan['vouchers_to_post']
    for i in range(0, len(vs), batch):
        part = vs[i:i + batch]
        x = tally_xml.envelope('Vouchers', ''.join(tally_xml.voucher_xml(v, plan['matched_stock_items']) for v in part), company)
        r = client.import_xml(x, f'ImportVouchers{i // batch + 1}')
        out['vouchers']['created'] += r['created']; out['vouchers']['errors'] += r['errors']; out['vouchers']['messages'] += r['messages']
        log(f'Vouchers {i + 1}-{i + len(part)} of {len(vs)}: created {r["created"]}, errors {r["errors"]}')
    return out

def tb_changes(old, new, limit=15):
    """Ledgers whose closing balance changed between two pulls."""
    if old is None or new is None: return []
    o = dict(zip(old.ledger, old.closing)); n = dict(zip(new.ledger, new.closing)); ch = []
    for k in sorted(set(o) | set(n)):
        a, b = o.get(k, 0.0), n.get(k, 0.0)
        if abs(a - b) > 0.004: ch.append((k, a, b))
    return ch[:limit] if limit else ch
