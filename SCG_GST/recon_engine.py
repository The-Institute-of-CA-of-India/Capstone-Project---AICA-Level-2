"""Deterministic invoice-level reconciliation, independent of the GUI."""
from collections import defaultdict, Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from difflib import SequenceMatcher
from pathlib import Path
import csv, re
from openpyxl import load_workbook

AMOUNTS = ('Taxable Value','IGST','CGST','SGST','CESS')
TAXES = AMOUNTS[1:]
FIELDS = ('GSTIN','Supplier','Invoice No','Invoice Date','Document Type','RCM','Period','Original Invoice No','Original Invoice Date','ITC Remark') + AMOUNTS
REQUIRED = ('GSTIN','Invoice No','Invoice Date','Taxable Value','IGST','CGST','SGST')
ALIASES = {
 'GSTIN':['gstin of supplier','supplier gstin','gstin/uin of supplier','ctin','party gstin'],
 'Supplier':['trade/legal name','supplier name','party name','name of supplier','trade name'],
 'Invoice No':['invoice number','bill no','bill number','document number','document no','inum','note number','note no','voucher no'],
 'Invoice Date':['bill date','document date','idt','note date','voucher date'],
 'Document Type':['invoice type','note type','doc type','type'],
 'RCM':['reverse charge','supply attracting reverse charge','reverse charge applicable'],
 'Period':['return period','gstr-2b period','filing period'],
 'Original Invoice No':['original invoice number','original document number','original note number'],
 'Original Invoice Date':['original document date','original note date'],
 'ITC Remark':['itc availability','itc available','itc eligibility','reason','itc status'],
 'Taxable Value':['taxable amount','txval','taxable value (₹)','taxable value (rs.)'],
 'IGST':['integrated tax','igst amount','integrated tax (₹)','integrated tax amount'],
 'CGST':['central tax','cgst amount','central tax (₹)','central tax amount'],
 'SGST':['state tax','utgst','state/ut tax','state/ut tax (₹)','sgst/utgst','sgst amount'],
 'CESS':['cess amount','cess (₹)']}
STATUSES = ('Exact match','Within tolerance','Amount / date mismatch','Suggested match','PR only','2B only','Duplicate / ambiguous','Invalid data','Amendment review')
ZERO = Decimal('0.00')
def label(v):
    return re.sub(r'[^a-z0-9]', '', str(v).lower())
def string(v):
    if v is None: return ''
    if isinstance(v,float) and v.is_integer(): return str(int(v))
    return str(v).strip()
def guess(headers):
    lookup = {label(h):h for h in headers}
    return {f:next((lookup[label(a)] for a in [f]+ALIASES.get(f,[]) if label(a) in lookup),'') for f in FIELDS}
def number(v):
    s=string(v).replace(',','').replace('₹','').strip()
    if not s: raise ValueError('blank amount')
    if s.startswith('(') and s.endswith(')'): s='-'+s[1:-1]
    try:
        n=Decimal(s)
        if not n.is_finite(): raise ValueError('nonfinite amount')
        return n.quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError): raise ValueError('invalid amount')
def day(v):
    if isinstance(v,datetime): return v.date()
    if isinstance(v,date): return v
    for fmt in ('%Y-%m-%d','%d/%m/%Y','%d-%m-%Y','%d.%m.%Y','%d-%b-%Y','%d/%m/%y'):
        try: return datetime.strptime(string(v),fmt).date()
        except ValueError: pass
    return None
def gstin_valid(s):
    # structural and checksum validation; not registration/status verification
    chars='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    if not re.fullmatch(r'[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]',s): return False
    total=0
    for i,c in enumerate(s[:14]):
        v=chars.index(c)*(1 if i%2==0 else 2); total+=v//36+v%36
    return s[-1]==chars[(-total)%36]
def doc_type(v):
    s=label(v)
    if s in ('','invoice','regular','b2b','inv','taxinvoice','r'): return 'INV'
    if s in ('c','cn','credit','creditnote'): return 'CN'
    if s in ('d','dn','debit','debitnote'): return 'DN'
    if 'amend' in s or s in ('b2ba','cdnra','amendment'): return 'AMD'
    return 'UNKNOWN'
def sheet_names(path):
    if Path(path).suffix.lower()=='.csv': return ['CSV']
    if Path(path).suffix.lower() not in ('.xlsx','.xlsm'): raise ValueError('Use .xlsx, .xlsm or UTF-8 .csv; convert .xls first.')
    wb=load_workbook(path,read_only=True,data_only=True)
    try: return wb.sheetnames
    finally: wb.close()
def read_table(path,sheet,header_row=1):
    if header_row<1: raise ValueError('Header row must be positive.')
    if Path(path).suffix.lower()=='.csv':
        with open(path,encoding='utf-8-sig',newline='') as f: rows=list(csv.reader(f))
    else:
        wb=load_workbook(path,read_only=True,data_only=True)
        try: rows=list(wb[sheet].values)
        finally: wb.close()
    if len(rows)<header_row: raise ValueError('Header row is outside the file.')
    headers=[string(v) or f'Column {i+1}' for i,v in enumerate(rows[header_row-1])]
    if len(set(headers))!=len(headers): raise ValueError('Duplicate column headings; rename before import.')
    data=[(i,dict(zip(headers,row))) for i,row in enumerate(rows[header_row:],header_row+1) if any(string(v) for v in row)]
    return headers,data
@dataclass
class Invoice:
    source:str; file:str; sheet:str; row:int; gstin:str; supplier:str; invoice:str
    dt:date|None; kind:str; rcm:str; period:str; original:str; original_date:str; itc:str
    amounts:dict; errors:list=field(default_factory=list)
    @property
    def key(self): return (self.gstin,self.invoice.upper(),self.kind)
    @property
    def ident(self): return f'{self.source}:{self.file}:{self.sheet}:{self.row}'
    @property
    def total(self):
        return sum((self.amounts[k] for k in TAXES),ZERO) if all(self.amounts[k] is not None for k in TAXES) else None

def standardise(data,mapping,source,file,sheet):
    missing=[f for f in REQUIRED if not mapping.get(f)]
    if missing: raise ValueError('Required fields unmapped: '+', '.join(missing))
    used=[v for v in mapping.values() if v]
    if len(used)!=len(set(used)): raise ValueError('Each source column may be mapped only once.')
    result=[]
    for row,raw in data:
        def val(f): return raw.get(mapping.get(f,''))
        gst=string(val('GSTIN')).upper(); inv=string(val('Invoice No')); dt=day(val('Invoice Date'))
        kind=doc_type(val('Document Type'))
        original=string(val('Original Invoice No')); origdate=string(val('Original Invoice Date'))
        if original or origdate: kind='AMD'
        r=label(val('RCM')); rcm='Yes' if r in ('y','yes','true','1') else 'No' if r in ('n','no','false','0') else 'Unknown'
        errors=[]
        if not gstin_valid(gst): errors.append('GSTIN format/checksum invalid')
        if not re.fullmatch(r'[A-Za-z0-9/-]{1,16}',inv) or not re.search(r'[A-Za-z0-9]',inv): errors.append('Invoice number invalid (1-16 letters/digits/-/)')
        if not dt: errors.append('Invalid or missing invoice date')
        if kind=='UNKNOWN': errors.append('Unknown document type')
        amounts={}
        for f in AMOUNTS:
            try:
                # A missing cess column is explicitly assumed zero. Blank mapped tax cells are invalid.
                n=ZERO if f=='CESS' and not mapping.get(f) else number(val(f))
                amounts[f]=-abs(n) if kind=='CN' else n
            except ValueError:
                amounts[f]=None; errors.append(f+' missing/invalid')
        result.append(Invoice(source,Path(file).name,sheet,row,gst,string(val('Supplier')),inv,dt,kind,rcm,string(val('Period')),original,origdate,string(val('ITC Remark')),amounts,errors))
    return result

@dataclass
class Result:
    status:str; pr:Invoice|None; g2b:Invoice|None; reason:str
    score:float|None=None; decision:str='Pending'; note:str=''
    @property
    def flags(self):
        flags=[]
        for x in (self.pr,self.g2b):
            if not x: continue
            if x.rcm!='No': flags.append(x.source+' RCM '+x.rcm)
            if x.kind in ('CN','DN','AMD'): flags.append(x.source+' '+x.kind)
            if x.itc: flags.append(x.source+' ITC: '+x.itc)
        if self.pr and self.g2b and self.pr.rcm!=self.g2b.rcm: flags.append('RCM classification differs')
        if self.pr and self.g2b and self.pr.period and self.g2b.period and self.pr.period!=self.g2b.period: flags.append('Period differs')
        flags.append('ITC eligibility to be reviewed')
        return '; '.join(flags)
    def diff(self,f):
        p=self.pr.amounts[f] if self.pr else ZERO
        g=self.g2b.amounts[f] if self.g2b else ZERO
        return None if p is None or g is None else p-g

def reconcile(pr,g2b,amount_tol=Decimal('1'),date_tol=0,similarity=.85):
    amount_tol=Decimal(str(amount_tol))
    if not amount_tol.is_finite() or amount_tol<0 or date_tol<0 or not 0<=similarity<=1: raise ValueError('Invalid tolerances.')
    out=[]; groups=[defaultdict(list),defaultdict(list)]
    # Do not allow an invalid duplicate to leave a seemingly unique valid match.
    all_counts=[Counter(x.key for x in rs if x.kind!='AMD' and x.gstin and x.invoice) for rs in (pr,g2b)]
    originals=defaultdict(list)
    for x in [*pr,*g2b]:
        if x.kind!='AMD':
            originals[(x.gstin,x.invoice.upper())].append(x)
    for j,rows in enumerate((pr,g2b)):
        for x in rows:
            pair=(x,None) if j==0 else (None,x)
            if x.errors: out.append(Result('Invalid data',*pair,'; '.join(x.errors)))
            elif x.kind=='AMD':
                related=originals.get((x.gstin,x.original.upper()),[]) if x.original else []
                orig_day=day(x.original_date)
                if orig_day: related=[a for a in related if a.dt==orig_day]
                refs=', '.join(f'{a.source}/{a.sheet}:{a.row}' for a in related[:8])
                out.append(Result('Amendment review',*pair,'Original reference: '+(x.original or 'not supplied')+'; original date: '+(x.original_date or 'not supplied')+f'; {len(related)} referenced source row(s)'+(' ['+refs+']' if refs else '')+'; verify amendment history separately'))
            else: groups[j][x.key].append(x)
    pleft=[]; gleft=[]
    for key in sorted(set(groups[0])|set(groups[1])):
        ps,gs=groups[0][key],groups[1][key]
        if all_counts[0][key]>1 or all_counts[1][key]>1:
            for x in ps: out.append(Result('Duplicate / ambiguous',x,None,'Same supplier, document number and type; do not auto-pair'))
            for x in gs: out.append(Result('Duplicate / ambiguous',None,x,'Same supplier, document number and type; do not auto-pair'))
        elif ps and gs:
            p,g=ps[0],gs[0]; dd=abs((p.dt-g.dt).days)
            diffs=[abs(p.amounts[f]-g.amounts[f]) for f in AMOUNTS]
            status='Exact match' if not any(diffs) and dd==0 else 'Within tolerance' if max(diffs)<=amount_tol and dd<=date_tol else 'Amount / date mismatch'
            out.append(Result(status,p,g,f'Date gap {dd} day(s); largest component difference Rs. {max(diffs):.2f}'))
        elif ps: pleft.extend(ps)
        else: gleft.extend(gs)
    # Only unmatched exact keys enter suggestion stage; mutual unique candidates.
    by=defaultdict(list)
    for i,g in enumerate(gleft): by[(g.gstin,g.kind)].append((i,g))
    candidates=defaultdict(list); reverse=defaultdict(list)
    for i,p in enumerate(pleft):
        for j,g in by[(p.gstin,p.kind)]:
            if abs((p.dt-g.dt).days)>date_tol or any(abs(p.amounts[f]-g.amounts[f])>amount_tol for f in AMOUNTS): continue
            a=re.sub('[^A-Z0-9]','',p.invoice.upper()); b=re.sub('[^A-Z0-9]','',g.invoice.upper())
            score=SequenceMatcher(None,a,b,autojunk=False).ratio()
            if a and b and score>=similarity:
                candidates[i].append((j,score)); reverse[j].append(i)
    used=set()
    for i,p in enumerate(pleft):
        c=candidates[i]
        if len(c)==1 and len(reverse[c[0][0]])==1:
            j,score=c[0]; used.add(j)
            out.append(Result('Suggested match',p,gleft[j],'Invoice-number similarity; requires manual approval',score))
        else: out.append(Result('PR only',p,None,'Multiple plausible candidates; inspect manually' if c else 'No unique matching 2B record'))
    for j,g in enumerate(gleft):
        if j not in used: out.append(Result('2B only',None,g,'Multiple plausible candidates; inspect manually' if reverse[j] else 'No unique matching purchase record'))
    return out

def totals(rows):
    result={}
    for side in ('pr','g2b'):
        invoices=[getattr(r,side) for r in rows if getattr(r,side)]
        result[side]={f:sum((x.amounts[f] for x in invoices if x.amounts[f] is not None),ZERO) for f in AMOUNTS}
        result[side]['Known ITC']=sum((result[side][f] for f in TAXES),ZERO)
        result[side]['Rows']=len(invoices)
        result[side]['Invalid amounts']=sum(any(v is None for v in x.amounts.values()) for x in invoices)
    return result

def supplier_summary(rows):
    by=defaultdict(list)
    # Matched pairs share GSTIN. Invalid GSTIN records remain visible.
    for r in rows: by[(r.pr or r.g2b).gstin].append(r)
    return [(key, totals(rs), Counter(r.status for r in rs)) for key,rs in sorted(by.items())]
