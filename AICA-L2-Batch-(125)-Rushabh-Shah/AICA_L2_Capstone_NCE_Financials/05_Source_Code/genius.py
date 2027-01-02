"""Fills the Genius BS / P&L import template by patching cell XML, so the file's structure,
protection and lists stay exactly as supplied. Cached formula values are recalculated too."""
import re, zipfile, io
from xml.sax.saxutils import escape
import openpyxl
from heads import *
from core import fixed_assets, is_stock, r2

TOD, PLOD = 'Trading Other Details', 'P&L Other Details'

def cell_values(m, cfg):
    v = {}
    def add(sheet, ref, amt):
        if amt: v[(sheet, ref)] = r2(v.get((sheet, ref), 0) + amt)
    lists = {'other_rev': (TOD, 'A', 'B', []), 'direct': (TOD, 'D', 'E', []), 'income': (PLOD, 'A', 'B', []),
             'expense': (PLOD, 'D', 'E', []), 'bad': (PLOD, 'V', 'W', [])}
    manuf = cfg['client'].get('manufacturer', False)
    for code, amt in m['heads'].items():
        tgt = H[code]['tgt']
        if code in ('CAPITAL', 'DRAWINGS', 'PL_APPR') or is_stock(code) or tgt[0] == 'FA': continue
        if tgt[0] in ('TOD', 'PLOD'): lists[tgt[1]][3].extend(m['detail'][code])
        elif tgt[0] == 'BAD': lists['bad'][3].extend(m['detail'][code])
        elif tgt[0] == 'PUR': add(MF, 'K5', amt) if manuf else add(TR, 'K24', amt)
        elif tgt[0] == 'DIR':
            if manuf: add(MF, tgt[2], amt)
            elif tgt[1]: add(TR, tgt[1], amt)
            else: lists['direct'][3].extend(m['detail'][code])
        elif tgt[0] == MF and not manuf: lists['direct'][3].extend(m['detail'][code])
        else: add(tgt[0], tgt[1], amt)
    add(BS, 'K3', m['lines'].get("Owners' capital account", 0))
    book = fixed_assets(m, cfg)
    add(BS, 'I32', sum(b['opening'] + b['add'] - b['sale'] for b in book))
    add(BS, 'I33', sum(b['dep'] for b in book))
    op, cl = m['op_stock'], m['cl_stock']
    for code, amt in cl.items(): add(*H[code]['tgt'], amt)
    if manuf:
        add(MF, 'I2', op.get('STK_RM', 0)); add(MF, 'I3', op.get('STK_WIP', 0))
        add(MF, 'I21', cl.get('STK_RM', 0)); add(MF, 'I22', cl.get('STK_WIP', 0))
        add(TR, 'K23', op.get('STK_FG', 0) + op.get('STK_STORES', 0)); add(TR, 'K20', cl.get('STK_FG', 0) + cl.get('STK_STORES', 0))
    else:
        add(TR, 'K23', sum(op.values())); add(TR, 'K20', sum(cl.values()))
    # "specify" lists: first free rows of the other-details sheets
    for key, (sheet, nc, ac, items) in lists.items():
        if True:                                           # grouped ledgers appear as one item
            merged = {}
            for name, amt in items:
                shown = cfg.get('merges', {}).get(name, {}).get('name', name)
                merged[shown] = r2(merged.get(shown, 0) + amt)
            items = list(merged.items())
        start = 6 if key == 'income' else 3        # rows 3-5 of income carry fixed captions
        limit = 46
        if len(items) > limit:
            items = items[:limit-1] + [('Other items (see notes)', r2(sum(a for _, a in items[limit-1:])))]
        for i, (name, amt) in enumerate(items):
            v[(sheet, f'{nc}{start+i}')] = name
            v[(sheet, f'{ac}{start+i}')] = r2(amt)
    return v

class Strings(list):
    def __init__(self, xml):
        super().__init__(); self.base = len(re.findall(r'<si>|<si ', xml))
    def merge(self, xml):
        xml = re.sub(r'\s(?:count|uniqueCount)="\d+"', '', xml)
        return xml.replace('</sst>', ''.join(f'<si><t xml:space="preserve">{escape(s)}</t></si>' for s in self) + '</sst>')

class Calc:
    """Evaluates the template's simple formulas (SUM, +, -, cross-sheet references)."""
    def __init__(self, path, values):
        self.wb = openpyxl.load_workbook(path); self.v = values; self.memo = {}
    def get(self, sheet, ref):
        if (sheet, ref) in self.v: x = self.v[(sheet, ref)]
        else: x = self.wb[sheet][ref].value
        if isinstance(x, str) and x.startswith('='):
            if (sheet, ref) not in self.memo: self.memo[(sheet, ref)] = self.eval(sheet, x[1:])
            return self.memo[(sheet, ref)]
        return x if isinstance(x, (int, float)) else 0
    def eval(self, sheet, f):
        def rng(sh, a, b):
            c1, r1 = re.match(r'([A-Z]+)(\d+)', a).groups(); c2, r2_ = re.match(r'([A-Z]+)(\d+)', b).groups()
            ci = openpyxl.utils.column_index_from_string
            return sum(self.get(sh, f'{openpyxl.utils.get_column_letter(c)}{r}')
                       for c in range(ci(c1), ci(c2)+1) for r in range(int(r1), int(r2_)+1))
        pat = re.compile(r"(?:'([^']+)'!)?\$?([A-Z]{1,3}\$?\d+)(?::\$?([A-Z]{1,3}\$?\d+))?")
        def sub(m):
            sh = m.group(1) or sheet
            return repr(rng(sh, m.group(2), m.group(3)) if m.group(3) else self.get(sh, m.group(2)))
        expr = pat.sub(sub, f).replace('SUM(', '_s(').replace(',', ',')
        if not re.fullmatch(r'[_s0-9eE.,()+\-\s]*', expr): raise ValueError('Unsupported formula: ' + f)
        return r2(eval(expr, {'__builtins__': {}}, {'_s': lambda *a: sum(a)}))

def _sheet_paths(z):
    wb = z.read('xl/workbook.xml').decode(); rels = z.read('xl/_rels/workbook.xml.rels').decode()
    ids = {m.group(2): m.group(1) for m in re.finditer(r'<sheet name="([^"]+)" sheetId="\d+"[^>]*r:id="(rId\d+)"', wb)}
    out = {}
    for rel in re.findall(r'<Relationship [^>]+>', rels):
        rid = re.search(r'Id="(\w+)"', rel).group(1); tgt = re.search(r'Target="([^"]+)"', rel).group(1)
        if rid in ids: out[ids[rid].replace('&amp;', '&')] = 'xl/' + tgt.lstrip('/').replace('xl/', '')
    return out

def _colnum(ref): return openpyxl.utils.column_index_from_string(re.match(r'[A-Z]+', ref).group())

def _set(xml, ref, value, formula_cache=False, strings=None):
    cell_rx = re.compile(rf'<c r="{ref}"(?: [^>]*?)?(?:/>|>.*?</c>)', re.S)
    m = cell_rx.search(xml)
    style = ''
    if m:
        s = re.search(r'\ss="\d+"', m.group(0).split('>')[0]); style = s.group(0) if s else ''
    if formula_cache:
        if not m: return xml
        f = re.search(r'<f[^>]*/>|<f[^>]*>.*?</f>', m.group(0), re.S)
        if not f: return xml
        new = f'<c r="{ref}"{style}>{f.group(0)}<v>{value}</v></c>'
    elif isinstance(value, str):
        strings.append(value)
        new = f'<c r="{ref}"{style} t="s"><v>{strings.base + len(strings) - 1}</v></c>'
    else:
        new = f'<c r="{ref}"{style}><v>{value}</v></c>'
    if m: return xml[:m.start()] + new + xml[m.end():]
    rownum = int(re.search(r'\d+', ref).group())
    row = re.search(rf'<row r="{rownum}"[^>]*?(/>|>(.*?)</row>)', xml, re.S)
    if not row:
        nxt = next((x for x in re.finditer(r'<row r="(\d+)"', xml) if int(x.group(1)) > rownum), None)
        pos = nxt.start() if nxt else xml.index('</sheetData>')
        return xml[:pos] + f'<row r="{rownum}">{new}</row>' + xml[pos:]
    block = row.group(0)
    if block.endswith('/>'): block = block[:-2] + '>' + new + '</row>'
    else:
        later = next((c for c in re.finditer(r'<c r="([A-Z]+)\d+"', block) if _colnum(c.group(1)) > _colnum(ref)), None)
        pos = later.start() if later else block.rindex('</row>')
        block = block[:pos] + new + block[pos:]
    block = re.sub(r'\sspans="[^"]*"', '', block, count=1)
    return xml[:row.start()] + block + xml[row.end():]

def export(template, out_path, m, cfg):
    values = cell_values(m, cfg)
    calc = Calc(template, values)
    zin = zipfile.ZipFile(template)
    paths = _sheet_paths(zin)
    new = {}
    sst = zin.read('xl/sharedStrings.xml').decode('utf-8'); strings = Strings(sst)
    for sheet, path in paths.items():
        xml = zin.read(path).decode('utf-8')
        for (s, ref), val in values.items():
            if s == sheet: xml = _set(xml, ref, val, strings=strings)
        for row in calc.wb[sheet].iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith('='):
                    xml = _set(xml, c.coordinate, calc.get(sheet, c.coordinate), formula_cache=True)
        new[path] = xml.encode('utf-8')
    new['xl/sharedStrings.xml'] = strings.merge(sst).encode('utf-8')
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zout:
        for i in zin.infolist():
            zout.writestr(i, new.get(i.filename, zin.read(i.filename)))
    result = dict(sources=calc.get(BS, 'K29'), application=calc.get(BS, 'K87'), profit=calc.get(PL, 'K106'))
    result['ok'] = (abs(result['sources'] - result['application']) < 0.01 and abs(result['profit'] - m['profit']) < 0.01
                    and abs(result['sources'] - (m['total_l'] - sum(m['lines'].get(l, 0) for l in
                    ('Trade payables',)) - sum(m['heads'].get(c, 0) for c in ('LEASE','INT_ACC','INT_ND','PROV_TAX','PROV_EMP','PROV_OTH','DUTIES')))) < 0.01)
    return result
