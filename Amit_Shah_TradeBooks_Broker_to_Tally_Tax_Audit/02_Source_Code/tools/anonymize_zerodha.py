"""Anonymise Zerodha Console reports before they are used as demo/sample data.

Replaces client name, PAN, UCC/client ID, address, bank account numbers,
payment references and exchange order/trade IDs. Trade quantities, prices,
dates and holdings are kept so the sample behaves like a real year.

Usage:  python anonymize_zerodha.py <input_folder> <output_folder> --name "CLIENT NAME" --pan ABCDE1234F --ucc AB1234
"""
import argparse, re, sys
from pathlib import Path
import openpyxl

def build_rules(name, pan, ucc, demo_name, demo_pan, demo_ucc):
    return [(re.compile(re.escape(name), re.I), demo_name),
            (re.compile(re.escape(pan), re.I), demo_pan),
            (re.compile(re.escape(ucc), re.I), demo_ucc)]

ADDR = re.compile(r'^[A-Z0-9][^\n]*,\s*[A-Z ]+,\s*[A-Z ]+,\d{6},India,?$', re.I)
ACCT = re.compile(r'(?<!\d)\d{9,18}(?!\d)')
REF = re.compile(r'(reference number\s+)(\S+)', re.I)

class IdMap:
    def __init__(self): self.m = {}
    def get(self, v):
        if v not in self.m: self.m[v] = str(9000000000 + len(self.m) + 1)
        return self.m[v]

def clean_text(s, rules, ids, is_id_col=False):
    if is_id_col and re.fullmatch(r'\d{4,}', s.strip()):
        return ids.get(s.strip())
    for rx, rep in rules: s = rx.sub(rep, s)
    if ADDR.match(s.strip()) and 'Bengaluru' not in s:
        return 'DEMO ADDRESS, MI ROAD, JAIPUR, RAJASTHAN, 302001, India'
    if s.startswith('Payout of') or 'Bank' in s:
        s = ACCT.sub('XXXXXXXXXXX', s)
    s = REF.sub(lambda m: m.group(1) + 'REF-MASKED', s)
    return s

def process(src, dst, rules, ids):
    wb = openpyxl.load_workbook(src)
    for ws in wb.worksheets:
        id_cols = set()
        for row in ws.iter_rows():
            vals = [c.value for c in row]
            hdr = [str(v).strip() if v is not None else '' for v in vals]
            if 'Trade ID' in hdr or 'Order No.' in hdr:
                id_cols = {i for i, h in enumerate(hdr) if h in ('Trade ID', 'Order ID', 'Order No.', 'Trade No.')}
                continue
            for i, c in enumerate(row):
                if isinstance(c.value, str):
                    c.value = clean_text(c.value, rules, ids, i in id_cols)
        if isinstance(ws.title, str):
            for rx, rep in rules:
                if rx.search(ws.title): ws.title = rx.sub(rep, ws.title)
    wb.save(dst)

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--name', required=True); ap.add_argument('--pan', required=True); ap.add_argument('--ucc', required=True)
    ap.add_argument('--demo-name', default='DEMO TRADERS HUF'); ap.add_argument('--demo-pan', default='AAAHD0000X'); ap.add_argument('--demo-ucc', default='DEMO01')
    a = ap.parse_args()
    rules = build_rules(a.name, a.pan, a.ucc, a.demo_name, a.demo_pan, a.demo_ucc)
    ids = IdMap(); out = Path(a.dst); out.mkdir(parents=True, exist_ok=True)
    for f in sorted(Path(a.src).glob('*.xlsx')):
        newname = re.sub(re.escape(a.ucc), a.demo_ucc, f.name, flags=re.I)
        process(f, out / newname, rules, ids); print('anonymised', f.name, '->', newname)
