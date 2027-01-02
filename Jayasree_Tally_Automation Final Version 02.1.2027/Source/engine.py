import datetime as dt, re, json, csv, io, hashlib, uuid, urllib.request, xml.etree.ElementTree as E
from decimal import Decimal as Dec,ROUND_HALF_UP
from collections import defaultdict
from openpyxl import load_workbook,Workbook
from templates import fields
def s(x):return '' if x is None else str(x).strip()
def norm(x):return re.sub('[^a-z0-9]','',s(x).lower())
def money(x):
 a=s(x).replace(',','').replace('₹','').strip()
 if a in ('','-'):return Dec('0.00')
 if a.startswith('(') and a.endswith(')'):a='-'+a[1:-1]
 v=Dec(a).quantize(Dec('.01'),rounding=ROUND_HALF_UP)
 if not v.is_finite():raise ValueError('Invalid amount')
 return v
def day(x):
 for f in ('%Y-%m-%d','%Y-%m-%d %H:%M:%S','%d-%m-%Y','%d/%m/%Y','%d.%m.%Y','%d-%b-%Y','%d-%b-%y','%d/%m/%y','%Y%m%d'):
  try:return dt.datetime.strptime(s(x),f).strftime('%Y%m%d')
  except ValueError:pass
 raise ValueError('Check date '+s(x))
def check(ok,msg):
 if not ok:raise ValueError(msg)
def sheet(k,rows):
 alias={'GST rate':'totalgst'}
 lookup={a:n for n in fields[k] for a in [norm(n)]+alias.get(n,'').split()}
 rows=list(rows)
 for i,row in enumerate(rows[:40]):
  hdr=[s(x) if s(x) in fields[k] else lookup.get(norm(x),'') for x in row]
  if 'Date' in hdr and 'Ledger' in hdr:break
 else:raise ValueError('Unrecognised headings. Use the '+k+' template.')
 out=[]
 for row in rows[i+1:]:
  d={n:s(a) for n,a in zip(hdr,row) if n}
  if d.get('GST rate','').endswith('%'):d['GST rate']=d['GST rate'][:-1].strip()
  if any(d.values()) and not (k=='GSTR2B' and not d.get('GSTIN') and not d.get('Invoice')):out.append({n:d.get(n,'') for n in fields[k]})
 return out
def read(path,k):
 if path.lower().endswith('.csv'):return sheet(k,csv.reader(open(path,encoding='utf-8-sig')))
 w=load_workbook(path,data_only=True,read_only=True)
 try:
  name=k if k in w.sheetnames else 'B2B' if k=='GSTR2B' and 'B2B' in w.sheetnames else w.sheetnames[0]
  return sheet(k,w[name].values)
 finally:w.close()
def digest(obj):return hashlib.sha256(json.dumps(obj,default=str,sort_keys=True).encode()).hexdigest()
def build(k,rows,cfg):
 groups=defaultdict(list);vouchers=[];bal=None;seen=set()
 for i,r in enumerate(rows,2):
  key=(day(r['Date']),r.get('Party','').casefold(),r.get('Invoice') or r.get('Reference'),r.get('Type'))
  groups[key].append(r)
 for key,rr in groups.items():
  a=rr[0];d=day(a['Date']);ref=a.get('Invoice') or a.get('Reference','');typ={'Purchases':'Purchase','Notes':a.get('Type'),'Sales':'Sales','Journal':'Journal'}.get(k)
  lines=[];warnings=[];party=a.get('Party','')
  def add(name,amt,bill='',bt='',stock=None):
   if amt:
    check(s(name),'Missing ledger for '+str(amt));lines.append((name,money(amt),bill,bt,stock))
  if k=='Journal':
   check(ref,'Journal reference required')
   for r in rr:
    dr,cr=money(r['Debit']),money(r['Credit']);check(min(dr,cr)==0 and max(dr,cr)>0,'Enter one journal side');add(r['Ledger'],cr-dr)
  else:
   check(typ in ('Purchase','Sales','Credit Note','Debit Note') and ref and party,'Missing type, party or invoice')
   sign=1 if typ in ('Sales','Debit Note') else -1
   total=0;totals=set();perline=True;charges=0;gst=a['GSTIN']
   check(not gst or re.fullmatch(r'[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]',gst),'Invalid GSTIN '+gst)
   check(len({(r['GSTIN'],r['Tax mode'],r['Invoice date'],r['Reference']) for r in rr})==1,'Conflicting GSTIN, mode, date or reference within invoice')
   if k=='Notes':check(a['Reference'],'Original reference required')
   for r in rr:
    check(r['Taxable'] and r['Tax mode'] in ('Local','Interstate','None'),'Taxable and tax mode required '+ref)
    check(r['RCM'].lower() not in ('yes','y','true','1'),'RCM needs manual booking')
    base=money(r['Taxable']);rate=money(r['GST rate']);local=r['Tax mode']=='Local'
    check(base>=0 and (0<rate<=100 if r['Tax mode']!='None' else rate==0),'Check rate '+ref)
    cost=typ=='Purchase' and s(r['ITC']).lower()=='expense'
    if typ=='Purchase' and (rate or money(r['Cess'])):
     check(cost or s(r['ITC']).lower()=='eligible','Tick purchase '+ref+' and click Review ITC.')
    if cost:
     check(r['Inventory']!='Yes','Inventory cost allocation requires manual review for '+ref)
     warnings.append('GST included in purchase cost • '+ref)
    if r['Invoice total']:totals.add(money(r['Invoice total']))
    stock=None
    if r['Inventory']=='Yes':
     check(r['Item'] and r['Unit'] and money(r['Quantity'])>0 and money(Dec(r['Quantity'])*Dec(r['Rate'])-money(r['Discount']))==base,'Check inventory '+ref)
     stock=[r[n] for n in ('Item','Quantity','Unit','Rate','Discount')]
    add(r['Ledger'],base*sign,stock=stock);total+=base
    half=money(base*rate/200)
    for name,v in zip(('CGST','SGST','IGST','Cess'),[half if local else 0,half if local else 0,0 if local else money(base*rate/100),money(r['Cess'])]):
     check(not r[name] or money(r[name])==v,'Check '+name+' '+ref)
     add(r['Ledger'] if cost else cfg.get(('Output ' if typ in ('Sales','Credit Note') else 'Input ')+name),sign*v);total+=v
    perline=perline and money(r['Invoice total'])==base+sum(money(r[x]) for x in ('CGST','SGST','IGST','Cess'))
    for n,l in [('Other charges','Other ledger'),('Round off','Rounding ledger')]:
     v=money(r[n]);charges+=v;add(r[l],sign*v);total+=v
   check((totals=={total} or (perline and sum(money(z['Invoice total']) for z in rr)+charges==total)) and total>0,'Invoice '+ref+' must total '+str(total))
   add(party,-sign*total,(a['Reference'] if k=='Notes' else ref) if cfg.get('Bills') else '','Agst Ref' if k=='Notes' else 'New Ref')
   lines.insert(0,lines.pop())
  check(len(lines)>=2 and sum(x[1] for x in lines)==0,'Unbalanced '+ref)
  identity=[typ,d,party.casefold(),ref.casefold()]
  if k=='Bank':identity=[d,cfg['Bank'],str(dr-cr),ref or a['Description']]
  fp=digest(identity);check(fp not in seen,'Duplicate '+str(identity));seen.add(fp)
  vouchers.append(dict(date=d,type=typ,ref=ref,party=party,lines=lines,fp=fp,warn=warnings,note=a.get('Narration') or a.get('Description',''),invdate=day(a.get('Invoice date') or d)))
 return vouchers
def tag(p,n,x):E.SubElement(p,n).text=s(x)
def envelope(company,kind):
 root=E.fromstring('<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY><IMPORTDATA><REQUESTDESC><REPORTNAME>'+kind+'</REPORTNAME><STATICVARIABLES/></REQUESTDESC><REQUESTDATA/></IMPORTDATA></BODY></ENVELOPE>')
 tag(root.find('.//STATICVARIABLES'),'SVCURRENTCOMPANY',company);return root,root.find('.//REQUESTDATA')
def xml(company,vs,batch):
 root,body=envelope(company,'Vouchers')
 for v in vs:
  typ=v['type'];node=E.SubElement(E.SubElement(body,'TALLYMESSAGE'),'VOUCHER',ACTION='Create',VCHTYPE=typ)
  for n,x in [('DATE',v['date']),('VOUCHERTYPENAME',typ),('REFERENCE',v['ref']),('REFERENCEDATE',v['invdate']),('PARTYLEDGERNAME',v['party']),('NARRATION',v['note']+' [JTA '+batch+' '+v['fp'][:16]+']'),('PERSISTEDVIEW','Accounting Voucher View')]:
   if x:tag(node,n,x)
  for name,amt,bill,bt,stock in v['lines']:
   el=E.SubElement(node,'ALLLEDGERENTRIES.LIST');tag(el,'LEDGERNAME',name);tag(el,'ISDEEMEDPOSITIVE','Yes' if amt<0 else 'No');tag(el,'AMOUNT',amt)
   if name==v['party']:tag(el,'ISPARTYLEDGER','Yes')
   if bill:
    b=E.SubElement(el,'BILLALLOCATIONS.LIST');tag(b,'NAME',bill);tag(b,'BILLTYPE',bt);tag(b,'AMOUNT',amt)
   if stock:
    item,q,u,rate,discount=stock;b=E.SubElement(el,'INVENTORYALLOCATIONS.LIST')
    for n,x in [('STOCKITEMNAME',item),('ACTUALQTY',q+' '+u),('BILLEDQTY',q+' '+u),('RATE',rate+'/'+u),('AMOUNT',amt),('ISDEEMEDPOSITIVE','Yes' if amt<0 else 'No')]:tag(b,n,x)
 return E.tostring(root)
def send(data):
 req=urllib.request.Request('http://127.0.0.1:9000',data,{'Content-Type':'text/xml; charset=utf-8'})
 raw=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPRedirectHandler()).open(req,timeout=30).read()
 x=E.fromstring(raw.replace(b'&#4;',b''))
 check(not x.findtext('.//LINEERROR'),x.findtext('.//LINEERROR'));return x
def fetch(company,kind):
 root=E.fromstring('<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>JTAList</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE><COLLECTION NAME="JTAList"><TYPE>'+kind+'</TYPE><NATIVEMETHOD>Name,VoucherNumber,IsCancelled,PartyGSTIN,Parent,PartyLedgerName,ReferenceDate,Date,VoucherTypeName,Reference,Narration,MasterID,AlterID,AllLedgerEntries.*</NATIVEMETHOD></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>')
 if company:tag(root.find('.//STATICVARIABLES'),'SVCURRENTCOMPANY',company)
 if kind in ('Group','Company','Ledger','StockItem'):
  root.find('.//NATIVEMETHOD').text='Name,Parent,PartyGSTIN' if kind=='Ledger' else 'Name'
 return send(E.tostring(root)).findall('./BODY/DATA/COLLECTION/'+kind.upper())

def report(path,tables):
 from openpyxl.styles import Font,PatternFill
 from openpyxl.utils import get_column_letter
 w=Workbook();w.remove(w.active)
 for name,rows in tables.items():
  t=w.create_sheet(name);t.freeze_panes='B2'
  if not rows:t.append(['No records']);continue
  keys=list(rows[0]);t.append(keys)
  for r in rows:
   t.append([r.get(n,'') for n in keys])
   for c in t[t.max_row]:
    if c.data_type=='f':c.data_type='s'
    if c.value in ('Matched','Missing in Books','Missing in 2B','GST Mismatch','Amount Mismatch','Duplicate','Probable Match','Pending Review'):
     c.fill=PatternFill('solid',fgColor={'Matched':'B9EAC9','Missing in Books':'FFB9BB','Missing in 2B':'FFD6A1','Duplicate':'FFB9BB','Probable Match':'AED8FF','Pending Review':'DBDFE9'}.get(c.value,'FFEC90'))
  for i,c in enumerate(t[1],1):
   c.font=Font(color='FFFFFF',bold=True);c.fill=PatternFill('solid',fgColor='123552');t.column_dimensions[get_column_letter(i)].width=36 if c.value in ('Description','Party','Narration','Source') else 21
  t.auto_filter.ref=t.dimensions
 w.save(path)
import contextlib
@contextlib.contextmanager
def scratch():
 import tempfile,os,shutil
 path=os.path.join(tempfile.gettempdir(),'jta-'+uuid.uuid4().hex)
 os.mkdir(path,0o755)
 try:yield path
 finally:shutil.rmtree(path)
