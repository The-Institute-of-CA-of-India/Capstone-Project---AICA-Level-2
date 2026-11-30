"""AICA Proposal Tracker Build 7. Local LAN demo with fictional data only."""
import base64, re, os, sqlite3, secrets, hashlib, hmac, html, json, csv, io, threading, time
from pathlib import Path
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal, InvalidOperation
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlencode, urlsplit
ROOT=Path(os.environ.get('AICA_DATA',str(Path(__file__).resolve().parent/'data_5'))); ROOT.mkdir(exist_ok=True,parents=True)
DB=ROOT/'aica.sqlite'; TZ=timezone(timedelta(hours=4)); sessions={}; guard=threading.Lock()
STAT=['Received','Drafting','Sent','Under negotiation','On hold','Withdrawn','Won','Lost','Inactive','Closed']; TERMINAL=STAT[5:]
def now(): return datetime.now(TZ)
def today(): return now().date().isoformat()
class ManagedConnection(sqlite3.Connection):
 def __exit__(self,typ,value,tb):
  try:return super().__exit__(typ,value,tb)
  finally:self.close()
def db():
 c=sqlite3.connect(DB,timeout=15,factory=ManagedConnection); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def password(p,s=None):
 s=s or secrets.token_hex(16); return s+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(s),250000).hex()
def check(p,h): return hmac.compare_digest(password(p,h.split(':')[0]),h)
def D(x):
 raw=str(x if x is not None else '').strip()
 if not raw:return Decimal(0)
 # Accept standard grouped amounts, optional currency suffix/prefix and percent.
 raw=re.sub(r'^(OMR|USD|EUR|GBP|INR|AED|SAR|BHD|QAR|KWD)\s+', '',raw,flags=re.I)
 raw=re.sub(r'\s+(OMR|USD|EUR|GBP|INR|AED|SAR|BHD|QAR|KWD)$','',raw,flags=re.I)
 raw=raw.removesuffix('%').strip()
 if ',' in raw:
  if not re.fullmatch(r'\d{1,3}(,\d{3})+(\.\d+)?',raw):raise ValueError('Invalid number: use 1,000.000 or 1000.000')
  raw=raw.replace(',','')
 try:v=Decimal(raw)
 except InvalidOperation:raise ValueError('Invalid amount or percentage: '+str(x)) from None
 if not v.is_finite() or v<0:raise ValueError('Amounts must be finite and nonnegative')
 return v
def economics(p,final=False):
 fee=D(p['final_fee'] if final else p['fee'])
 discount=Decimal(0) if final or not p['fee'] else D(p['discount'])
 rate=D(p['rate']);payout_rate=D(p['payout_rate']);payout=D(p['payout'])
 if discount>fee:raise ValueError('Discount cannot exceed the gross fee')
 if (final or p.get('sent')) and (not rate or (payout and not payout_rate)):
  raise ValueError('Enter the applicable exchange rates before recording submission')
 net=(fee-discount)*rate if rate else None
 nfr=net-payout*payout_rate if net is not None and (payout_rate or not payout) else None
 cost=D(p['cost']);contribution=nfr-cost if nfr is not None else None
 reimb=D(p['reimb'])
 if p['reimb_type']=='Percentage':reimb=net*reimb/100 if net is not None else None
 elif p['reimb_type']=='Fixed':reimb=reimb*rate if rate else None
 else:reimb=Decimal(0)
 vat=(net+reimb)*D(p['vat'])/100 if net is not None and reimb is not None else None
 return dict(net=net,nfr=nfr,contribution=contribution,
  recovery=nfr/cost*100 if cost and nfr is not None else None,
  margin=contribution/nfr*100 if nfr is not None and nfr>0 else None,
  reimbursement=reimb,vat=vat,total=net+reimb+vat if vat is not None else None)
def migrate(c):
 for col in ('description','received_date'):
  if col not in [r['name'] for r in c.execute('PRAGMA table_info(documents)')]:c.execute("ALTER TABLE documents ADD COLUMN "+col+" TEXT DEFAULT ''")
 for table,col,definition in [('clients','landline',"TEXT DEFAULT ''"),('clients','inactive','INTEGER DEFAULT 0'),('proposals','assistant','INTEGER REFERENCES users(id)'),('proposals','inactive_request',"TEXT DEFAULT ''"),('proposals','payout_currency',"TEXT DEFAULT 'OMR'"),('proposals','follow_owner','INTEGER REFERENCES users(id)'),('proposals','deadline_snooze',"TEXT DEFAULT ''"),('proposals','deadline_dismissed','INTEGER DEFAULT 0'),('proposals','cadence',"TEXT DEFAULT '3,7,14'"),('proposals','original_inactivity','INTEGER DEFAULT 35'),('proposals','revision_inactivity','INTEGER DEFAULT 15'),('reminders','snoozed_until',"TEXT DEFAULT ''"),('reminders','source',"TEXT DEFAULT 'Scheduled'"),('comm','edited_at',"TEXT DEFAULT ''"),('comm','edited_by','INTEGER REFERENCES users(id)')]:
  if col not in [r['name'] for r in c.execute('PRAGMA table_info('+table+')')]:c.execute(f'ALTER TABLE {table} ADD COLUMN {col} {definition}')
 c.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,pid INTEGER REFERENCES proposals(id),stamp TEXT,actor INTEGER,kind TEXT,detail TEXT)")
 c.execute("CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY,name TEXT UNIQUE COLLATE NOCASE)")
 c.execute("CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY,client INTEGER REFERENCES clients(id),name TEXT,email TEXT,mobile TEXT,landline TEXT)")
 for table,col,definition in [('clients','group_id','INTEGER REFERENCES groups(id)'),('proposals','period_from',"TEXT DEFAULT ''"),('proposals','period_to',"TEXT DEFAULT ''"),('proposals','engagement_nature',"TEXT DEFAULT 'One-time'"),('tender_items','amount',"TEXT DEFAULT ''"),('tender_items','currency',"TEXT DEFAULT 'OMR'")]:
  if col not in [r['name'] for r in c.execute('PRAGMA table_info('+table+')')]:c.execute(f'ALTER TABLE {table} ADD COLUMN {col} {definition}')
 c.execute("CREATE TABLE IF NOT EXISTS competitors(name TEXT PRIMARY KEY)")
 c.execute("CREATE TABLE IF NOT EXISTS competitor_intel(id INTEGER PRIMARY KEY,pid INTEGER NOT NULL REFERENCES proposals(id),rev INTEGER NOT NULL,name TEXT NOT NULL,fee TEXT,currency TEXT,rate TEXT,received TEXT,source TEXT,reliability TEXT,notes TEXT,actor INTEGER,stamp TEXT)")
 for name in ('Competitor 1','Competitor 2','Competitor 3'):c.execute('INSERT OR IGNORE INTO competitors VALUES(?)',(name,))
 if not c.execute("SELECT 1 FROM users WHERE role='User'").fetchone():c.execute('INSERT INTO users(name,role,pw) VALUES(?,?,?)',('user','User',password('AicaDemo!2026')))
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE, role TEXT, pw TEXT, active INTEGER DEFAULT 1);
 CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY,name TEXT UNIQUE,grp TEXT,contact TEXT,email TEXT,mobile TEXT,kyc TEXT DEFAULT 'Pending',kyc_date TEXT DEFAULT '');
 CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY,ref TEXT UNIQUE,client INTEGER REFERENCES clients(id),partner INTEGER REFERENCES users(id),manager INTEGER REFERENCES users(id),service TEXT,period TEXT,received TEXT,sent TEXT,status TEXT,fee TEXT,discount TEXT,currency TEXT,rate TEXT,cost TEXT,payout TEXT,payout_rate TEXT,reimb_type TEXT,reimb TEXT,vat TEXT,final_fee TEXT,decision TEXT,notes TEXT,competitor TEXT,winning TEXT,reason TEXT,tender TEXT,deadline TEXT,rev INTEGER DEFAULT 0,first_sent TEXT,hold_since TEXT DEFAULT '',paused INTEGER DEFAULT 0,exempt INTEGER DEFAULT 0,deleted INTEGER DEFAULT 0,version INTEGER DEFAULT 0);
 CREATE TABLE IF NOT EXISTS revisions(id INTEGER PRIMARY KEY,pid INTEGER REFERENCES proposals(id),rev INTEGER,stamp TEXT,actor INTEGER,data TEXT,UNIQUE(pid,rev));
 CREATE TABLE IF NOT EXISTS comm(id INTEGER PRIMARY KEY,pid INTEGER REFERENCES proposals(id),stamp TEXT,actor INTEGER,mode TEXT,notes TEXT,next_date TEXT);
 CREATE TABLE IF NOT EXISTS locks(pid INTEGER PRIMARY KEY,token TEXT,expires REAL);
 CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,stamp TEXT,actor INTEGER,action TEXT,detail TEXT);
 CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY,pid INTEGER REFERENCES proposals(id),rev INTEGER,due TEXT,done INTEGER DEFAULT 0);
 CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY,pid INTEGER REFERENCES proposals(id),rev INTEGER,category TEXT,original TEXT,stored TEXT,actor INTEGER,stamp TEXT);
 CREATE TABLE IF NOT EXISTS tender_items(id INTEGER PRIMARY KEY,pid INTEGER REFERENCES proposals(id),label TEXT,due TEXT,owner TEXT,done INTEGER DEFAULT 0);
 CREATE TABLE IF NOT EXISTS snapshots(day TEXT PRIMARY KEY,data TEXT);''')
  if not c.execute('SELECT 1 FROM users').fetchone():
   for name,role in [('admin','Administrator'),('partner','Partner'),('manager','Manager'),('manager2','Manager'),('partner2','Partner'),('user2','User'),('user','User')]: c.execute('INSERT INTO users(name,role,pw) VALUES(?,?,?)',(name,role,password('AicaDemo!2026')))
   migrate(c)
   assistant=c.execute("SELECT id FROM users WHERE name='user'").fetchone()[0]; assistant2=c.execute("SELECT id FROM users WHERE name='user2'").fetchone()[0]
   names=['Muscat Trading LLC','Oman Real Estate LLC','Ruwi Advisors LLC','Sohar Industrial LLC','Salalah Logistics LLC','Nizwa Services LLC','Sur Engineering LLC','Barka Retail LLC','Seeb Consulting LLC','Duqm Projects LLC']
   for name in ('Al Hajar Group','Muttrah Holdings','Al Wadi Group'):insert(c,'groups',dict(name=name))
   for i,name in enumerate(names,1):
    gid=[1,1,2,2,None,3,3,None,1,2][i-1]; grp=c.execute('SELECT name FROM groups WHERE id=?',(gid,)).fetchone()[0] if gid else ''
    cl=insert(c,'clients',dict(name=name,grp=grp,group_id=gid,contact='Demo Contact '+str(i),email=f'contact{i}@example.invalid',mobile=f'+968 0000{i:04}',landline=f'+968 0001{i:04}',kyc='Yes' if i%2 else 'Pending',kyc_date=today() if i%2 else ''))
    for j in (1,2):insert(c,'contacts',dict(client=cl,name=f'Demo Contact {i}.{j}',email=f'contact{i}.{j}@example.invalid',mobile=f'+968 0002{i*10+j:04}',landline=f'+968 0003{i*10+j:04}'))
   for i in range(1,81):
    status=STAT[(i-1)//8]; offset=[1,4,8,13,14,29,30,33][(i-1)%8]; sent=(now().date()-timedelta(days=offset)).isoformat() if status not in ('Received','Drafting') else ''; revised=bool(sent and offset<15 and i%2==0 and offset>1)
    p=dict(ref=f'AICA-{now().year}-{i:03}',client=(i-1)%10+1,partner=2 if i%4 else 5,manager=3 if i%3 else 4,assistant=(assistant if i%4==1 else assistant2) if i%2 else None,service=['Audit','Tax','Advisory','Valuation'][i%4],period=f'{now().year-i%3}-01-01 to {now().year-i%3}-12-31',period_from=f'{now().year-i%3}-01-01',period_to=f'{now().year-i%3}-12-31',engagement_nature='Recurring' if i%4<2 else 'One-time',received=(now().date()-timedelta(days=offset+2)).isoformat(),sent=sent,status=status,fee='' if status=='Received' else str(8000+i*100),discount='0' if status=='Received' else '500',currency='USD' if i%5==0 else 'OMR',rate='0.3845' if i%5==0 else '1',cost='2000',payout='500',payout_rate='1',reimb_type=['None','Fixed','Percentage'][i%3],reimb='5',vat='5',final_fee='7500' if status=='Won' else '',decision=(now().date()+timedelta(days=i%8-2)).isoformat() if i%2 else '',notes='Fictional demonstration',competitor=f'Competitor {i%3+1}' if status=='Lost' else '',winning='3000' if status=='Lost' else '',reason='Price' if status=='Lost' else '',tender='Demo tender' if i%2 else '',deadline=(now().date()+timedelta(days=i%8-2)).isoformat() if i%2 else '',first_sent=sent,hold_since=today() if status=='On hold' else '',inactive_request='Manager requests closure: no response' if status=='Under negotiation' else '')
    pid=insert(c,'proposals',p);event(c,pid,1,'Intake','Demo request received',p['received']);
    if sent:revision(c,pid,0,1);reminders(c,pid,0,sent);event(c,pid,1,'Submitted','Original quotation sent',sent)
    if revised:revised_date=(date.fromisoformat(sent)+timedelta(days=1)).isoformat();c.execute('UPDATE proposals SET rev=1,sent=?,discount=? WHERE id=?',(revised_date,'750',pid));revision(c,pid,1,3);reminders(c,pid,1,revised_date);event(c,pid,3,'Revision','Demo revised quotation',revised_date)
    if i%2:insert(c,'comm',dict(pid=pid,stamp=now().isoformat(),actor=p['manager'],mode='Email',notes='Demo follow-up: awaiting response',next_date=today()));insert(c,'tender_items',dict(pid=pid,label='Technical proposal',due=p['deadline'],owner='manager',done=i%3==0))
   # Seed explicit alert and approval history, keeping actual due dates distinct from snooze times.
   for i in range(17,25):
    c.execute("UPDATE reminders SET snoozed_until=? WHERE id=(SELECT min(id) FROM reminders WHERE pid=? AND rev=(SELECT rev FROM proposals WHERE id=?))",((now()+timedelta(days=2)).isoformat(),i,i))
   for i in range(1,9):insert(c,'tender_items',dict(pid=i,label='Bid bond',due=(now().date()+timedelta(days=4)).isoformat(),owner='manager',amount=str(100+i*50),currency='OMR',done=i%2==0))
   for i in range(1,7):c.execute('UPDATE proposals SET deadline=?,deadline_snooze=? WHERE id=?',((now().date()+timedelta(days=2)).isoformat(),(now()+timedelta(hours=8)).isoformat(),i))
   for i in range(25,33):
    event(c,i,3,'Inactivity requested','Fictional approval request')
   for i in range(65,73):event(c,i,1,'Inactivity approve','Fictional approved request')
   for i in range(9,17):event(c,i,1,'Inactivity reject','Fictional rejected request; keep working')
   for i in range(33,39):
    c.execute("UPDATE reminders SET done=1 WHERE pid=?",(i,))
  else:migrate(c)

def insert(c,t,p): return c.execute(f"INSERT INTO {t} ({','.join(p)}) VALUES ({','.join('?' for _ in p)})",tuple(p.values())).lastrowid
def log(c,u,a,d): insert(c,'audit',dict(stamp=now().isoformat(),actor=u,action=a,detail=json.dumps(d,default=str)))
def event(c,pid,u,kind,detail,stamp=None):
 insert(c,'events',dict(pid=pid,stamp=stamp or now().isoformat(),actor=u,kind=kind,detail=detail))
def revision(c,pid,r,u): insert(c,'revisions',dict(pid=pid,rev=r,stamp=now().isoformat(),actor=u,data=json.dumps(dict(c.execute('SELECT * FROM proposals WHERE id=?',(pid,)).fetchone()))))
def reminders(c,pid,r,s):
 if s:
  for n in map(int,c.execute('SELECT cadence FROM proposals WHERE id=?',(pid,)).fetchone()[0].split(',')): insert(c,'reminders',dict(pid=pid,rev=r,due=(date.fromisoformat(s)+timedelta(days=n)).isoformat()))
def scope(u): return ('1=1',[]) if u['role']=='Administrator' else ('assistant=?',[u['id']]) if u['role']=='User' else ('(partner=? OR manager=?)',[u['id'],u['id']])
def allowed(c,u,pid):
 s,a=scope(u); p=c.execute('SELECT * FROM proposals WHERE id=? AND deleted=0 AND '+s,[pid]+a).fetchone()
 if not p: raise ValueError('Record unavailable')
 return p
def tick():
 with db() as c:
  for p in c.execute("SELECT * FROM proposals WHERE deleted=0 AND status IN ('Sent','Under negotiation') AND inactive_request='' AND exempt=0 AND sent<>''").fetchall():
   age=(now().date()-date.fromisoformat(p['sent'] if p['rev'] else p['first_sent'] or p['sent'])).days-p['paused']
   if age >= (p['revision_inactivity'] if p['rev'] else p['original_inactivity']):
    if not c.execute('SELECT 1 FROM locks WHERE pid=? AND expires>?',(p['id'],time.time())).fetchone():
     c.execute("UPDATE proposals SET status='Inactive',version=version+1 WHERE id=?",(p['id'],));log(c,0,'auto inactive',p['id']);event(c,p['id'],0,'Automatically inactive','No revision / response within configured threshold')
  if now().hour>=18:
   counts=dict(c.execute('SELECT status,count(*) FROM proposals WHERE deleted=0 GROUP BY status').fetchall());c.execute('INSERT OR IGNORE INTO snapshots VALUES(?,?)',(today(),json.dumps(counts)))
def E(x): return html.escape(str(x if x is not None else ''),quote=True)
def fmt(x): return 'N/A' if x is None else f'{x:,.3f}'
def money(x,cur='OMR'):return 'Not set' if x is None or x=='' else cur+' '+fmt(D(x)) if not isinstance(x,Decimal) else cur+' '+fmt(x)
def pct(x):return 'N/A' if x is None else f'{x:,.2f}%'
def ident(pid):return f'<input type=hidden name=id value={pid}>'
def field(k,v='',typ='text'): return f'<label>{E(k.replace("_"," ").title())}<input name="{k}" type="{typ}" value="{E(v)}"></label>'
def select(k,vals,v=''): return f'<label>{E(k.title())}<select name="{k}">'+''.join(f'<option value="{E(a)}" {"selected" if str(a)==str(v) else ""}>{E(b)}</option>' for a,b in vals)+'</select></label>'
FIELDS=['service','period','received','sent','fee','discount','currency','rate','cost','payout','payout_rate','reimb','vat','final_fee','decision','notes','competitor','winning','reason','tender','deadline','payout_currency']
HTML_HEAD='''<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Proposal Tracker · Build #7</title><style>
:root{--green:#07543b;--red:#c8102e;--ink:#18342d;--muted:#62766f;--line:#dce5e0;--bg:#f2f6f3}*{box-sizing:border-box}body{margin:0;background:var(--bg);font:14px/1.5 'Segoe UI',system-ui,sans-serif;color:var(--ink);padding-bottom:85px}header{background:linear-gradient(110deg,#063b2b,#08764e);border-top:5px solid var(--red);color:white;padding:19px 4%;display:flex;justify-content:space-between;align-items:center;gap:15px}header strong{font-size:21px}header small{opacity:.85}main{max-width:1600px;margin:auto;padding:20px 3%}a{color:#07664b;text-decoration:none}a:hover{text-decoration:underline}h1,h2,h3,p{margin-top:0}h1{font-size:27px;margin-bottom:5px}h2{font-size:20px}h3{font-size:16px}label{display:inline-flex;flex-direction:column;gap:4px;vertical-align:top;margin:5px 8px 9px 0;min-width:170px;font-size:12px;font-weight:600;color:#405b52}input,select,textarea,button{font:inherit;padding:8px 10px;border:1px solid #b9cbc2;border-radius:7px;background:white;color:var(--ink)}input,select,textarea{min-width:0;width:100%}textarea{resize:vertical;min-height:78px}input:focus,select:focus,textarea:focus{outline:2px solid #71b99c;outline-offset:1px}button,.button{display:inline-block;background:#08724a;color:white;border:1px solid #08724a;border-radius:7px;padding:8px 12px;cursor:pointer;font-weight:600;text-decoration:none}button:hover,.button:hover{background:#054c32;text-decoration:none}.secondary{background:white;color:var(--green);border-color:#b7ccc1}.danger{background:#fff1f1;color:#a20d29;border-color:#edb9bf}.topnav{display:flex;flex-wrap:wrap;align-items:center;gap:7px;background:white;border:1px solid var(--line);padding:10px 14px;border-radius:10px;margin-bottom:20px}.topnav a{padding:6px 9px;font-weight:600}.topnav span{margin-left:auto;color:var(--muted)}.topnav form{margin:0}.panel{background:white;border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:16px;box-shadow:0 2px 10px #17392b08}.muted{color:var(--muted)}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:15px 0}.card{display:block;background:white;border:1px solid var(--line);border-left:4px solid #08724a;border-radius:9px;padding:14px;min-width:0}.card b{display:block;font-size:23px;margin-top:4px}.card:hover{border-color:#08724a;text-decoration:none}.tabs{display:flex;gap:5px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin:10px 0 15px}.tabs a{padding:11px 13px;border-bottom:3px solid transparent;color:var(--muted);font-weight:600}.tabs a.active{border-color:var(--green);background:#e3f1e8;color:var(--green);border-radius:7px 7px 0 0}.tabs a:hover{background:#eaf3ee;text-decoration:none}.badge{display:inline-block;border-radius:15px;padding:3px 9px;font-size:12px;font-weight:600;background:#e6eee9;white-space:nowrap}.red{background:#fce3e6;color:#a51a32}.amber{background:#fff0cf;color:#8b5a00}.green{background:#dcefe3;color:#07543b}.blue{background:#e1edf9;color:#174777}.tablewrap{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}th{background:#edf4ef;color:#3b5b4d;text-transform:uppercase;font-size:11px;letter-spacing:.04em;text-align:left;position:sticky;top:0}td,th{padding:11px 10px;border-bottom:1px solid var(--line);vertical-align:top}tbody tr:hover{background:#f5faf7}td small{display:block;color:var(--muted);margin-top:4px}.rowactions{display:flex;flex-wrap:wrap;gap:5px;align-items:center}.rowactions form{display:inline-block;margin:0}.rowactions button,.rowactions .button{font-size:12px;padding:5px 8px}.alert{background:#fff1dc;padding:12px;border-left:4px solid #c8102e;border-radius:5px;margin:10px 0}.success{background:#e1f4e7;padding:10px;border-radius:7px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px}.grid label{width:100%;margin:0 0 8px}.wide{display:flex;width:100%}.ticker{position:fixed;bottom:0;left:0;right:0;display:flex;background:#063e2e;color:white;z-index:10;align-items:center;gap:10px;padding:9px 14px;box-shadow:0 -3px 10px #0002}.ticker strong{white-space:nowrap}.ticker select{width:auto;color:#163b2b}.ticker-window{overflow:hidden;flex:1;white-space:nowrap}.ticker-track{display:inline-block;white-space:nowrap;animation:scroll var(--duration,180s) linear infinite}.ticker a{color:white}.ticker-window:hover .ticker-track,.ticker-window:focus-within .ticker-track{animation-play-state:paused}@keyframes scroll{from{transform:translateX(15vw)}to{transform:translateX(-100%)}}@media(prefers-reduced-motion:reduce){.ticker-track{animation:none}.ticker-window{overflow:auto}}.step{background:#e6f2ea;color:#16523a;padding:8px 12px;border-radius:7px;margin-bottom:12px}.timeline{border-left:3px solid #c2d9ca;padding-left:17px;margin:16px 0}.timeline article{padding:10px 0;border-bottom:1px solid var(--line)}.timeline article p{white-space:pre-wrap;margin:5px 0}.preview{position:fixed;z-index:20;max-width:430px;width:90vw;background:#fff;border:1px solid #8bb5a0;box-shadow:0 12px 40px #102e2740;border-radius:10px;padding:16px;pointer-events:none;display:none;white-space:pre-line}.searchselect{font-size:12px;padding:5px;margin-bottom:3px}details{margin:6px 0}summary{cursor:pointer;color:#07664b;font-weight:600}dialog{border:1px solid #b9cbc2;border-radius:12px;padding:20px;max-width:620px;width:95%;box-shadow:0 12px 40px #0004}dialog::backdrop{background:#16382b77}pre{white-space:pre-wrap;overflow-wrap:anywhere} .filterbar{display:flex;align-items:end;gap:8px;flex-wrap:wrap}.filterbar label{margin:0}.filterbar button{margin-bottom:0}.nowrap{white-space:nowrap}.sectiontitle{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}.sectiontitle h2{margin-bottom:0}@media(max-width:700px){header{display:block}.topnav span{margin-left:0}.ticker strong{display:none}main{padding:12px}.grid{grid-template-columns:1fr}}
</style><link rel="stylesheet" href="/ui.css"><header><div><strong>Unmesh Bhome, Chartered Accountants</strong><br><small>PROPOSAL MANAGEMENT · OMAN · BUILD #7</small></div><small id="accountHeader">Sign in</small></header><main>'''
HTML_FOOT='''<div class=preview id=hoverPreview></div><dialog id=captureDialog><div class=sectiontitle><h2>Screenshot preview</h2><button type=button class=secondary id=closeCapture>Close</button></div><p class=muted id=captureStatus></p><img id=captureImage alt="Screenshot preview"><div class=rowactions><button type=button id=downloadCapture>Download PNG</button><button type=button id=copyCapture>Copy image</button><button type=button id=emailCapture>Email screenshot</button></div></dialog><script src="/ui.js"></script></html>'''
EMBEDDED_JS='(()=>{\'use strict\';\nconst $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];\nconst store={get(k){try{return sessionStorage.getItem(k)}catch{return null}},set(k,v){try{sessionStorage.setItem(k,v)}catch{}},del(k){try{sessionStorage.removeItem(k)}catch{}}};\nfunction localGet(k){try{return localStorage.getItem(k)}catch{return null}}function localSet(k,v){try{localStorage.setItem(k,v)}catch{}}\nfunction toast(text){const e=document.createElement(\'div\');e.className=\'toast\';e.setAttribute(\'role\',\'status\');e.textContent=text;document.body.append(e);setTimeout(()=>e.remove(),3500)}\n// Single text field with an integrated searchable option list; hidden native select posts only valid values.\nlet serial=0;const combos=new Map();let activeClose=null;\nfunction makeCombo(s){if(s.dataset.noSearch!==undefined)return;const required=s.required;s.dataset.originalRequired=required?\'1\':\'0\';s.required=false;s.hidden=true;s.style.display=\'none\';const wrap=document.createElement(\'div\');wrap.className=\'combo\';const input=document.createElement(\'input\');input.type=\'text\';input.autocomplete=\'off\';input.setAttribute(\'role\',\'combobox\');input.setAttribute(\'aria-autocomplete\',\'list\');input.setAttribute(\'aria-expanded\',\'false\');input.setAttribute(\'aria-label\',s.closest(\'label\')?.firstChild?.textContent.trim()||s.name);const list=document.createElement(\'div\');list.className=\'combo-list\';list.id=\'combo-list-\'+(++serial);list.setAttribute(\'role\',\'listbox\');list.hidden=true;input.setAttribute(\'aria-controls\',list.id);const clear=document.createElement(\'button\'),arrow=document.createElement(\'button\');for(const b of [clear,arrow])b.type=\'button\';clear.className=\'combo-clear\';clear.textContent=\'×\';clear.title=\'Clear selection\';arrow.className=\'combo-arrow\';arrow.textContent=\'⌄\';arrow.title=\'Show options\';wrap.append(input,clear,arrow,list);s.after(wrap);let options=[...s.options];let matches=[],index=-1,selectedText=\'\';\nfunction sync(){options=[...s.options];let opt=options.find(o=>o.value===s.value);selectedText=opt?.value?opt.text:\'\';input.value=selectedText;input.placeholder=options.find(o=>o.value===\'\')?.text||\'Choose or type…\';clear.hidden=!s.value;input.setCustomValidity(\'\');input.classList.remove(\'invalid\');}\nfunction close(restore=true){list.hidden=true;input.setAttribute(\'aria-expanded\',\'false\');input.removeAttribute(\'aria-activedescendant\');if(restore)sync();if(activeClose===close)activeClose=null;}\nfunction choose(o){s.value=o.value;sync();close(false);s.dispatchEvent(new Event(\'change\',{bubbles:true}));input.focus();}\nfunction highlight(i){index=i;[...list.children].forEach((el,j)=>{el.classList.toggle(\'highlight\',j===i);el.setAttribute(\'aria-selected\',String(j===i))});if(index>=0&&list.children[index]){input.setAttribute(\'aria-activedescendant\',list.children[index].id);list.children[index].scrollIntoView({block:\'nearest\'});}}\nfunction show(term=\'\'){options=[...s.options];if(activeClose&&activeClose!==close)activeClose();activeClose=close;matches=options.filter(o=>!o.disabled&&o.text.toLowerCase().includes(term.toLowerCase()));list.replaceChildren();index=-1;if(!matches.length){const e=document.createElement(\'div\');e.className=\'combo-empty\';e.textContent=\'No matching options\';list.append(e)}matches.forEach((o,j)=>{const b=document.createElement(\'button\');b.type=\'button\';b.className=\'combo-option\';b.id=list.id+\'-\'+j;b.textContent=o.text;b.setAttribute(\'role\',\'option\');b.setAttribute(\'aria-selected\',\'false\');b.addEventListener(\'mousedown\',e=>e.preventDefault());b.addEventListener(\'click\',()=>choose(o));list.append(b)});list.hidden=false;input.setAttribute(\'aria-expanded\',\'true\');}\ninput.addEventListener(\'focus\',()=>show(\'\'));input.addEventListener(\'click\',()=>{if(list.hidden)show(\'\')});input.addEventListener(\'input\',()=>{show(input.value);input.setCustomValidity(\'\')});input.addEventListener(\'keydown\',e=>{if(e.key===\'ArrowDown\'||e.key===\'ArrowUp\'){e.preventDefault();if(list.hidden)show(\'\');if(matches.length)highlight((index+(e.key===\'ArrowDown\'?1:-1)+matches.length)%matches.length)}else if(e.key===\'Enter\'&&!list.hidden){e.preventDefault();if(index>=0&&matches[index])choose(matches[index]);else if(matches.length===1)choose(matches[0]);else{const opt=matches.find(o=>o.text.toLowerCase()===input.value.toLowerCase());if(opt)choose(opt);else if(input.value===selectedText)close();}}else if(e.key===\'Escape\'){e.preventDefault();close()}else if(e.key===\'Tab\'){close()}});arrow.addEventListener(\'click\',()=>{if(!list.hidden){close();return}input.focus();show(\'\')});clear.addEventListener(\'click\',()=>{const opt=options.find(o=>o.value===\'\');if(opt)choose(opt);else{input.value=\'\';show(\'\')}});document.addEventListener(\'pointerdown\',e=>{if(!wrap.contains(e.target)&&!list.hidden)close()});s.addEventListener(\'change\',sync);sync();combos.set(s,{input,sync,close,required:()=>s.dataset.originalRequired===\'1\'});\n}\nfunction makeKyc(s){s.hidden=true;s.style.display=\'none\';const wrap=document.createElement(\'div\');wrap.className=\'segmented\';const buttons=[];for(const o of s.options){const b=document.createElement(\'button\');b.type=\'button\';b.dataset.value=o.value;b.textContent=({Yes:\'Completed\',No:\'Not completed\',Pending:\'Pending\',\'\':\'Keep existing\'})[o.value]||o.text;b.addEventListener(\'click\',()=>{s.value=o.value;s.dispatchEvent(new Event(\'change\',{bubbles:true}))});wrap.append(b);buttons.push(b)}s.after(wrap);const sync=()=>buttons.forEach(b=>b.setAttribute(\'aria-pressed\',String(b.dataset.value===s.value)));s.addEventListener(\'change\',sync);sync()}\n$$(\'select\').forEach(s=>s.name===\'kyc\'?makeKyc(s):makeCombo(s));\nfunction markRequired(el,on){if(!el)return;el.required=on;const label=el.closest(\'label\');if(!label)return;let star=$(\'.req\',label);if(on&&!star){star=document.createElement(\'span\');star.className=\'req\';star.textContent=\' *\';label.insertBefore(star,label.firstElementChild)}if(star)star.hidden=!on;}\nfor(const form of $$(\'form\')){function conditional(){const e=n=>form.elements.namedItem(n);if(e(\'service\')){const required=[\'Audit\',\'Tax\'].includes(e(\'service\').value);markRequired(e(\'period_from\'),required);markRequired(e(\'period_to\'),required)}if(e(\'kyc\')){markRequired(e(\'kyc_date\'),e(\'kyc\').value===\'Yes\');if(e(\'kyc_date\'))e(\'kyc_date\').disabled=e(\'kyc\').value!==\'Yes\'}if(e(\'initial_tender\'))markRequired(e(\'initial_bond_amount\'),e(\'initial_tender\').value===\'Bid bond\');if(e(\'label\')&&e(\'bond_amount\'))markRequired(e(\'bond_amount\'),e(\'label\').value===\'Bid bond\');if(e(\'partner\')&&e(\'manager\')){for(const x of [e(\'partner\'),e(\'manager\')]){const l=x.closest(\'label\');let star=$(\'.team-star\',l);if(!star){star=document.createElement(\'span\');star.className=\'req team-star\';star.textContent=\' *\';l.insertBefore(star,l.firstElementChild)}star.hidden=!!(e(\'partner\').value||e(\'manager\').value)}}if(e(\'status\')){markRequired(e(\'final_fee\'),e(\'status\').value===\'Won\');markRequired(e(\'reason\'),e(\'status\').value===\'Lost\')}if(e(\'client\')&&e(\'kyc\')&&e(\'kyc\').value===\'Yes\'&&e(\'kyc_date\')&&!e(\'kyc_date\').value){const text=e(\'client\').selectedOptions[0]?.text||\'\';const m=text.match(/KYC: Yes \\((\\d{4}-\\d{2}-\\d{2})\\)/);if(m)e(\'kyc_date\').value=m[1]}}\nform.addEventListener(\'change\',conditional);conditional();}\nfor(const s of $$(\'select[data-currency]\')){const update=()=>$$(\'[data-unit="\'+s.name+\'"]\',s.form).forEach(e=>e.textContent=s.value);s.addEventListener(\'change\',update);update()}\n// File data is read locally; no data transfer until submission.\nfor(const input of $$(\'input[type=file][data-upload]\'))input.addEventListener(\'change\',()=>{const form=input.form,btn=$(\'button[type=submit],button:not([type])\',form);if(!input.files.length){form.payload.value=\'\';form.original.value=\'\';return}if(btn)btn.disabled=true;const f=input.files[0];if(f.size>5*1024*1024){toast(\'Maximum attachment size is 5 MB\');input.value=\'\';if(btn)btn.disabled=false;return}const r=new FileReader();r.onload=()=>{form.payload.value=r.result.split(\',\')[1];form.original.value=f.name;if(btn)btn.disabled=false};r.onerror=()=>{if(btn)btn.disabled=false;toast(\'Unable to read file\')};r.readAsDataURL(f)});\nfor(const a of $$(\'a[data-open-dialog]\'))a.addEventListener(\'click\',e=>{e.preventDefault();document.getElementById(a.dataset.openDialog)?.showModal()});\nlet hoverTimer;const hover=$(\'#hoverPreview\');for(const el of $$(\'[data-preview]\')){el.addEventListener(\'mouseenter\',()=>{hoverTimer=setTimeout(()=>{hover.textContent=el.dataset.preview;hover.style.display=\'block\';const r=el.getBoundingClientRect();hover.style.left=Math.max(8,Math.min(r.left,innerWidth-hover.offsetWidth-12))+\'px\';hover.style.top=Math.max(8,Math.min(r.bottom+7,innerHeight-hover.offsetHeight-80))+\'px\'},2200)});el.addEventListener(\'mouseleave\',()=>{clearTimeout(hoverTimer);hover.style.display=\'none\'})}\n// Navigation state, dirty forms and inline validation.\nconst current=location.pathname+location.search;let dirty=null,leaving=false;const fieldsOf=f=>[...f.elements].filter(el=>el.name&&[\'INPUT\',\'TEXTAREA\',\'SELECT\'].includes(el.tagName)&&![\'hidden\',\'password\',\'file\',\'submit\',\'button\',\'checkbox\'].includes(el.type));\nconst errorPage=!!$(\'.alert h2\')&&$(\'.alert h2\').textContent===\'Unable to complete this action\';if(errorPage){store.set(\'aica5Restore\',\'1\')}else if(store.get(\'aica5Restore\')===\'1\'){try{const draft=JSON.parse(store.get(\'aica5Draft\')||\'null\');if(draft&&draft.path===current){const form=$$(\'form\').find(f=>f.getAttribute(\'action\')===draft.action&&(!draft.stage||f.elements.stage?.value===draft.stage)&&(!draft.id||f.elements.id?.value===draft.id));if(form){for(const el of fieldsOf(form))if(Object.hasOwn(draft.values,el.name)){el.value=draft.values[el.name];el.dispatchEvent(new Event(\'change\',{bubbles:true}))}dirty=form;toast(\'Previous form entries restored. Re-select any attachment.\')}}}catch{}store.del(\'aica5Restore\');store.del(\'aica5Draft\')}else store.del(\'aica5Draft\');\nfunction validateForm(form){let bad=null;for(const [s,c] of combos){if(s.form!==form)continue;const invalid=c.required()&&!s.value;if(invalid){c.input.setCustomValidity(\'Select a valid option\');c.input.classList.add(\'invalid\');if(!bad)bad=c.input}else c.input.setCustomValidity(\'\')}\nconst p=form.elements.partner,m=form.elements.manager;if(p&&m&&!p.value&&!m.value){const input=combos.get(p)?.input||p;input.setCustomValidity(\'Select at least one partner or manager\');input.classList.add(\'invalid\');bad=bad||input}if(bad){bad.reportValidity();bad.focus();return false}return form.reportValidity()}\n// Contextual create-master dialogs preserve the current intake form and select the new record.\nconst inlineTargets=new Map(),inlinePrevious=new Map();\nfor(const [s,c] of combos){const id=s.name===\'client\'?\'inlineClient\':s.name===\'group_id\'?\'inlineGroup\':\'\';const d=id&&document.getElementById(id);if(!d)continue;const b=document.createElement(\'button\');b.type=\'button\';b.className=\'secondary inline-add\';b.textContent=s.name===\'client\'?\'+ Add new client\':\'+ Add new group\';c.input.closest(\'.combo\').after(b);b.onclick=()=>{inlineTargets.set(id,s);inlinePrevious.set(id,dirty);d.showModal()}}\nfor(const d of $$(\'#inlineClient,#inlineGroup\')){const f=$(\'form\',d);d.addEventListener(\'close\',()=>{if(dirty===f)dirty=inlinePrevious.get(d.id)||null});f.addEventListener(\'submit\',async e=>{e.preventDefault();e.stopImmediatePropagation();if(!validateForm(f))return;const msg=$(\'.inline-error\',f);msg.textContent=\'\';const submit=$(\'button[type=submit]\',f);submit.disabled=true;try{const response=await fetch(f.action,{method:\'POST\',body:new URLSearchParams(new FormData(f)),credentials:\'same-origin\'});const r=await response.json();if(!response.ok)throw Error(r.error||\'Could not create master record\');const target=inlineTargets.get(d.id);if(d.id===\'inlineGroup\'){for(const [s,c] of combos)if(s.name===\'group_id\'&&![...s.options].some(o=>o.value===String(r.id))){s.add(new Option(r.label,r.id));c.sync()}}else if(target&&!([...target.options].some(o=>o.value===String(r.id))))target.add(new Option(r.label,r.id));if(target){target.value=String(r.id);target.dispatchEvent(new Event(\'change\',{bubbles:true}));dirty=target.form}f.reset();for(const [s,c] of combos)if(s.form===f)c.sync();d.close();toast(r.label+\' created\')}catch(err){msg.textContent=err.message}finally{submit.disabled=false}},true)}\nfor(const form of $$(\'form\')){if(form.method.toLowerCase()!==\'post\')continue;form.addEventListener(\'input\',e=>{if(![\'hidden\',\'password\',\'button\'].includes(e.target.type)&&![\'/login\',\'/release\',\'/logout\'].includes(form.getAttribute(\'action\')))dirty=form});form.addEventListener(\'change\',e=>{if(e.target.matches(\'select,input,textarea\')&&![\'/login\',\'/release\',\'/logout\'].includes(form.getAttribute(\'action\')))dirty=form;for(const name of [\'partner\',\'manager\']){const x=form.elements.namedItem(name);if(x&&combos.has(x)){combos.get(x).input.setCustomValidity(\'\');combos.get(x).input.classList.remove(\'invalid\')}}});form.addEventListener(\'submit\',e=>{if(!validateForm(form)){e.preventDefault();return}if(![\'/login\',\'/logout\',\'/release\'].includes(form.getAttribute(\'action\'))){const values={};for(const el of fieldsOf(form))values[el.name]=el.value;store.set(\'aica5Draft\',JSON.stringify({path:current,action:form.getAttribute(\'action\'),id:form.elements.id?.value,stage:form.elements.stage?.value,values}))}leaving=true;dirty=null;});}\nfor(const el of $$(\'input,textarea\')){if(el.type===\'hidden\')continue;el.addEventListener(\'invalid\',()=>{el.classList.add(\'invalid\');const label=el.closest(\'label\');if(label&&!$(\'.field-error\',label)){const msg=document.createElement(\'small\');msg.className=\'field-error\';msg.textContent=el.validationMessage;label.append(msg)}});el.addEventListener(\'input\',()=>{el.classList.remove(\'invalid\');$(\'.field-error\',el.closest(\'label\')||document.createElement(\'div\'))?.remove()})}\nconst scrollArea=$(\'main\');function saveScroll(target){store.set(\'aica5scroll:\'+target,String(scrollArea?.scrollTop||0));}\naddEventListener(\'pagehide\',()=>{if(scrollArea)store.set(\'aica5scroll:\'+current,String(scrollArea.scrollTop))});const restored=store.get(\'aica5scroll:\'+current);if(restored!==null){requestAnimationFrame(()=>{if(scrollArea)scrollArea.scrollTop=Number(restored)||0});store.del(\'aica5scroll:\'+current)}\nfunction guardNav(){if(!dirty)return true;return confirm(\'You have unsaved changes. Discard them and leave this screen?\')}\nfor(const a of $$(\'a[href]\')){if(a.matches(\'.exportlink,[data-open-dialog],.ticker a\')||a.getAttribute(\'href\').startsWith(\'#\')||a.href.includes(\'/download?\'))continue;a.addEventListener(\'click\',e=>{if(!guardNav()){e.preventDefault();return}leaving=true;const url=new URL(a.href,location.href);if(url.origin===location.origin){const back=url.searchParams.get(\'back\');if(back)saveScroll(back);else if([\'/clients\',\'/reports\',\'/admin\'].includes(url.pathname)){store.set(\'aica5prev:\'+url.pathname,current);saveScroll(current)}}})}\nconst backForm=$(\'.backbar form[action="/release"]\');function chooseBack(doDiscard){if(!dirty){doDiscard();return}const d=document.createElement(\'dialog\');d.innerHTML=\'<h2>Unsaved changes</h2><p>Save the current form before returning, discard your changes, or keep editing.</p><div class="rowactions"><button type="button" data-save>Save &amp; Go Back</button><button type="button" class="danger" data-discard>Discard Changes</button><button type="button" class="secondary" data-continue>Continue Editing</button></div>\';document.body.append(d);const canSave=dirty.getAttribute(\'action\')===\'/stage\';$(\'[data-save]\',d).disabled=!canSave;if(!canSave)$(\'[data-save]\',d).title=\'Save this form using its own Save button first\';$(\'[data-save]\',d).onclick=()=>{const f=dirty;d.close();let i=document.createElement(\'input\');i.type=\'hidden\';i.name=\'back_after\';i.value=\'1\';f.append(i);f.requestSubmit()};$(\'[data-discard]\',d).onclick=()=>{dirty=null;d.close();doDiscard()};$(\'[data-continue]\',d).onclick=()=>d.close();d.addEventListener(\'close\',()=>d.remove());d.showModal()}\nif(backForm){const b=$(\'button\',backForm);b.addEventListener(\'click\',e=>{e.preventDefault();chooseBack(()=>{leaving=true;backForm.requestSubmit()})})}\nfor(const b of $$(\'[data-back]\'))b.addEventListener(\'click\',()=>chooseBack(()=>{leaving=true;location.href=store.get(\'aica5prev:\'+location.pathname)||\'/\'}));\naddEventListener(\'beforeunload\',e=>{if(dirty&&!leaving){e.preventDefault();e.returnValue=\'\'}});\n// Global ticker: speed in pixels/sec, persistent per login; preserve elapsed animation across pages.\nconst speed=$(\'#tickerSpeed\'),track=$(\'.ticker-track\'),footer=$(\'.ticker\');if(speed&&track&&footer){const key=\'aica5Ticker:\'+footer.dataset.user;let paused=localGet(key+\':pause\')===\'1\';speed.value=localGet(key)||\'22\';const button=$(\'#tickerPause\');function tune(){let anim=track.getAnimations()[0],elapsed=anim?.currentTime||0;track.style.setProperty(\'--duration\',Math.max(8,(track.scrollWidth+innerWidth*.15)/Number(speed.value))+\'s\');track.style.animationPlayState=paused?\'paused\':\'\';track.parentElement.style.overflowX=paused?\'auto\':\'\';button.textContent=paused?\'▶\':\'Ⅱ\';button.setAttribute(\'aria-pressed\',String(paused));button.title=paused?\'Resume ticker\':\'Pause ticker\';localSet(key,speed.value);localSet(key+\':pause\',paused?\'1\':\'0\');if(anim&&elapsed)anim.currentTime=elapsed;document.documentElement.style.setProperty(\'--ticker-height\',footer.offsetHeight+\'px\')};speed.addEventListener(\'input\',tune);button.addEventListener(\'click\',()=>{paused=!paused;tune()});tune();const t=Number(store.get(key+\':time\'));if(t&&track.getAnimations()[0])track.getAnimations()[0].currentTime=t;addEventListener(\'pagehide\',()=>store.set(key+\':time\',String(track.getAnimations()[0]?.currentTime||0)));new ResizeObserver(()=>{document.documentElement.style.setProperty(\'--ticker-height\',footer.offsetHeight+\'px\')}).observe(footer);track.addEventListener(\'click\',e=>{const a=e.target.closest(\'a\');if(!a||e.defaultPrevented)return;if(!guardNav()){e.preventDefault();return}leaving=true;const back=new URL(a.href,location.href).searchParams.get(\'back\');if(back)saveScroll(back)});if(location.protocol===\'http:\'||location.protocol===\'https:\')setInterval(async()=>{try{const r=await fetch(\'/ticker\',{credentials:\'same-origin\',cache:\'no-store\'});if(!r.ok)return;const doc=new DOMParser().parseFromString(await r.text(),\'text/html\');const next=doc.querySelector(\'.ticker-track\');if(next&&next.innerHTML!==track.innerHTML){const elapsed=track.getAnimations()[0]?.currentTime||0;track.replaceChildren(...[...next.childNodes].map(n=>document.importNode(n,true)));tune();if(track.getAnimations()[0])track.getAnimations()[0].currentTime=elapsed}}catch{}},60000)}\n// Export scope and selection.\nconst selectAll=$(\'#selectAll\');if(selectAll)selectAll.addEventListener(\'change\',()=>$$(\'.recordSelect\').forEach(x=>x.checked=selectAll.checked));\nfor(const a of $$(\'.exportlink\'))a.addEventListener(\'click\',e=>{const url=new URL(a.href,location.href);const scope=$(\'#exportScope\')?.value||\'filtered\';url.searchParams.set(\'scope\',scope);if(scope===\'selected\'){const ids=$$(\'.recordSelect:checked\').map(x=>x.value);if(!ids.length){e.preventDefault();toast(\'Select at least one proposal first\');return}url.searchParams.set(\'ids\',ids.join(\',\'))}e.preventDefault();location.href=url.href;$(\'.exportmenu\').open=false});\n// Client-side screenshot of current app DOM, no network upload. Render computed styles in an SVG foreignObject.\nconst captureDialog=$(\'#captureDialog\'),captureImage=$(\'#captureImage\'),captureStatus=$(\'#captureStatus\');let captureBlob=null,captureURL=null;\nfunction cloneStyled(source){const clone=source.cloneNode(true);const src=[source,...$$(\'*\',source)],dst=[clone,...$$(\'*\',clone)];for(let i=0;i<src.length;i++){const a=src[i],b=dst[i];if(!b||!(b instanceof HTMLElement))continue;const cs=getComputedStyle(a);for(const k of cs){if(k.startsWith(\'animation\')||k.startsWith(\'transition\')||k===\'cursor\')continue;try{b.style.setProperty(k,cs.getPropertyValue(k))}catch{}}if(a instanceof HTMLInputElement){if(a.type===\'hidden\'){b.removeAttribute(\'value\');continue}if(a.type===\'password\')b.value=\'••••••\';else if(a.type!==\'file\')b.setAttribute(\'value\',a.value);if(a.checked)b.setAttribute(\'checked\',\'\');else b.removeAttribute(\'checked\')}if(a instanceof HTMLTextAreaElement)b.textContent=a.value;if(a instanceof HTMLSelectElement)[...b.options].forEach((o,j)=>{if(a.options[j].selected)o.setAttribute(\'selected\',\'\');else o.removeAttribute(\'selected\')});if(a instanceof HTMLDetailsElement){if(a.open)b.setAttribute(\'open\',\'\');else b.removeAttribute(\'open\')}}for(const x of $$(\'script,dialog,#hoverPreview,.exportmenu,.combo-list,.toast\',clone))x.remove();for(const e of $$(\'[data-no-capture]\',clone))e.remove();return clone}\nfunction maskFinancial(clone){for(const t of $$(\'table\',clone)){const heads=$$(\'thead th\',t);const mask=heads.map((h,i)=>/fee|nfr|margin|gap|currency|payout|cost|discount|vat/i.test(h.textContent)?i:-1).filter(x=>x>=0);for(const row of $$(\'tbody tr\',t))for(const i of mask)if(row.children[i])row.children[i].textContent=\'[Hidden]\'}for(const i of $$(\'input[name=fee],input[name=discount],input[name=cost],input[name=payout],input[name=final_fee],input[name=winning],input[name=vat],input[name=reimb],input[name=rate],input[name=payout_rate]\',clone))i.setAttribute(\'value\',\'\');for(const card of $$(\'.card\',clone))if(/OMR|USD|EUR|GBP|INR|AED|NFR|Margin|Recovery|Vat|Contribution/i.test(card.textContent))card.textContent=\'Financial summary hidden\'}\nasync function capture(kind){if(!captureDialog)return;$(\'.exportmenu\')?.removeAttribute(\'open\');const section=kind===\'section\',source=section?($(\'#reportSection\')||$(\'main\')):document.body;const w=Math.ceil(section?Math.max(source.clientWidth,source.scrollWidth,...$$(\'.tablewrap\',source).map(e=>e.scrollWidth+36)):innerWidth);let h=Math.ceil(section?source.scrollHeight:innerHeight);if(w>3500||h>18000){toast(\'Section is too large. Filter the records or use visible screen capture.\');return}const mask=!!$(\'#maskCapture\')?.checked;const clone=cloneStyled(source);if(mask)maskFinancial(clone);clone.style.margin=\'0\';clone.style.boxSizing=\'border-box\';clone.style.width=w+\'px\';if(section){clone.style.height=\'auto\';clone.style.maxHeight=\'none\';clone.style.overflow=\'visible\';for(const e of $$(\'.tablewrap\',clone)){e.style.overflow=\'visible\';e.style.maxHeight=\'none\';e.style.height=\'auto\';e.style.width=\'auto\';e.style.maxWidth=\'none\';e.scrollLeft=0}for(const e of $$(\'th\',clone))e.style.position=\'static\';for(const e of $$(\'.ticker,.backbar\',clone))e.remove()}else{clone.style.position=\'relative\';clone.style.top=\'0px\';clone.style.height=h+\'px\';const cm=$(\'main\',clone),sm=$(\'main\');if(cm&&sm){cm.style.overflow=\'hidden\';cm.style.position=\'relative\';if(sm.scrollTop){const inner=document.createElement(\'div\');inner.style.transform=\'translateY(-\'+sm.scrollTop+\'px)\';inner.append(...cm.childNodes);cm.append(inner)}}const t=$(\'.ticker\',clone);if(t){t.style.position=\'static\';t.style.flexShrink=\'0\'}const back=$(\'.backbar\',clone);if(back)back.style.position=\'static\'}\nconst host=document.createElementNS(\'http://www.w3.org/1999/xhtml\',\'div\');host.style.cssText=`width:${w}px;height:${h}px;overflow:hidden;background:#f2f6f3`;host.append(clone);const markup=new XMLSerializer().serializeToString(host);const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><foreignObject width="100%" height="100%">${markup}</foreignObject></svg>`;const img=new Image();const url=\'data:image/svg+xml;charset=utf-8,\'+encodeURIComponent(svg);await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(Error(\'Browser could not render the screenshot\'));img.src=url});const canvas=document.createElement(\'canvas\');canvas.width=w;canvas.height=h+34;const ctx=canvas.getContext(\'2d\');ctx.fillStyle=\'#f2f6f3\';ctx.fillRect(0,0,w,h+34);ctx.drawImage(img,0,0);ctx.fillStyle=\'#07543b\';ctx.fillRect(0,h,w,34);ctx.font=\'13px Arial\';ctx.fillStyle=\'white\';ctx.fillText(\'Unmesh Bhome, Chartered Accountants  |  \'+new Date().toLocaleString(\'en-GB\',{timeZone:\'Asia/Muscat\'})+\' Oman  |  \'+($(\'.ticker\')?.dataset.user||\'\'),10,h+21);captureBlob=await new Promise((resolve,reject)=>{try{canvas.toBlob(b=>b?resolve(b):reject(Error(\'PNG encoding failed\')),\'image/png\')}catch(e){reject(e)}});if(captureURL)URL.revokeObjectURL(captureURL);captureURL=URL.createObjectURL(captureBlob);captureImage.src=captureURL;captureStatus.textContent=(section?\'Full section\':\'Visible screen\')+\' · Review before sharing. \'+(mask?\'Financial columns and known amount fields masked; inspect remaining text.\':\'\')+\' Clipboard may require localhost/HTTPS.\';captureDialog.showModal();if(kind===\'copy\')await copyImage()}\nasync function copyImage(){if(!captureBlob)return;try{if(!navigator.clipboard?.write||!window.ClipboardItem)throw Error(\'Clipboard not supported\');await navigator.clipboard.write([new ClipboardItem({\'image/png\':captureBlob})]);toast(\'Screenshot copied\')}catch{captureStatus.textContent+=\' Clipboard unavailable: use Download PNG.\'}}\nfor(const b of $$(\'[data-capture]\'))b.addEventListener(\'click\',async()=>{try{await capture(b.dataset.capture)}catch(e){toast(\'Screenshot failed: \'+e.message+\'. Use Print or the Windows screenshot shortcut.\')}});\nif(captureDialog){$(\'#closeCapture\').onclick=()=>captureDialog.close();$(\'#downloadCapture\').onclick=()=>{if(!captureURL)return;const a=document.createElement(\'a\');a.href=captureURL;a.download=(new URLSearchParams(location.search).get(\'filter\')||location.pathname.slice(1)||\'dashboard\')+\'_\'+new Date().toISOString().replace(/[:.]/g,\'-\')+\'.png\';a.click()};$(\'#copyCapture\').onclick=copyImage}\n\n// Match the server\'s grouped amount inputs while keeping an empty fee unknown.\nconst commercial = $(\'[data-estimate]\')?.closest(\'form\');\nif (commercial) {\n  const value = name => commercial.elements.namedItem(name).value;\n  function amount(name, fallback = 0) {\n    const raw = value(name).trim()\n      .replace(/^(OMR|USD|EUR|GBP|INR|AED|SAR|BHD|QAR|KWD)\\s+/i, \'\')\n      .replace(/\\s+(OMR|USD|EUR|GBP|INR|AED|SAR|BHD|QAR|KWD)$/i, \'\')\n      .replace(/%$/, \'\').trim();\n    if (!raw) return fallback;\n    if (raw.includes(\',\') && !/^\\d{1,3}(,\\d{3})+(\\.\\d+)?$/.test(raw)) return NaN;\n    const result = Number(raw.replaceAll(\',\', \'\'));\n    return result >= 0 ? result : NaN;\n  }\n  const currencyFormat = new Intl.NumberFormat(\'en\', {minimumFractionDigits: 3, maximumFractionDigits: 3});\n  const percentFormat = new Intl.NumberFormat(\'en\', {maximumFractionDigits: 2});\n  function estimate() {\n    const fee = amount(\'fee\', NaN);\n    const rate = value(\'currency\') === \'OMR\' ? 1 : amount(\'rate\');\n    const payoutRate = value(\'payout_currency\') === \'OMR\' ? 1 : amount(\'payout_rate\');\n    const cost = amount(\'cost\', NaN);\n    const net = fee >= amount(\'discount\') && rate > 0 ? (fee - amount(\'discount\')) * rate : NaN;\n    const payout = amount(\'payout\');\n    const nfr = payoutRate > 0 || payout === 0 ? net - payout * payoutRate : NaN;\n    const mode = value(\'reimb_type\');\n    const reimbursement = mode === \'Fixed\' ? amount(\'reimb\') * rate\n      : mode === \'Percentage\' ? net * amount(\'reimb\') / 100 : 0;\n    const vatRate = amount(\'vat\', NaN);\n    const vat = vatRate <= 100 ? (net + reimbursement) * vatRate / 100 : NaN;\n    const contribution = nfr - cost;\n    const values = {net, nfr, contribution, recovery: cost > 0 ? nfr / cost * 100 : NaN,\n      margin: nfr > 0 ? contribution / nfr * 100 : NaN, reimbursement, vat, total: net + reimbursement + vat};\n    for (const element of $$(\'[data-estimate]\', commercial)) {\n      const key = element.dataset.estimate;\n      const result = values[key];\n      element.textContent = !Number.isFinite(result) ? \'—\'\n        : [\'recovery\', \'margin\'].includes(key) ? percentFormat.format(result) + \'%\'\n        : \'OMR \' + currencyFormat.format(result);\n    }\n  }\n  for (const [currency, exchange] of [[\'currency\', \'rate\'], [\'payout_currency\', \'payout_rate\']]) {\n    const select = commercial.elements.namedItem(currency);\n    const input = commercial.elements.namedItem(exchange);\n    let previous = select.value;\n    select.addEventListener(\'change\', () => {\n      if (select.value === previous) return;\n      previous = select.value;\n      input.value = select.value === \'OMR\' ? \'1\' : \'\';\n    });\n  }\n  commercial.addEventListener(\'input\', estimate);\n  commercial.addEventListener(\'change\', estimate);\n  estimate();\n}\n\n// Build 6: renew editing access without changing record version.\nconst stageForm=document.querySelector(\'form[action="/stage"]\');\nif(stageForm && Number(stageForm.elements.id?.value)>0){const renew=async()=>{try{await fetch(\'/renew_edit\',{method:\'POST\',body:new URLSearchParams({csrf:stageForm.elements.csrf.value,id:stageForm.elements.id.value,version:stageForm.elements.version.value}),credentials:\'same-origin\'})}catch{}};setInterval(()=>{if(!document.hidden)renew()},60000);}\nfor(const input of document.querySelectorAll(\'[data-batch-upload]\')){const form=input.form;const button=form.querySelector(\'button[type=submit]\');input.addEventListener(\'change\',async()=>{form.elements.files_json.value=\'\';button.disabled=true;try{const files=[...input.files];if(files.length>10||files.some(f=>f.size>5*1024*1024))throw Error(\'Select up to 10 files, each up to 5 MB\');const values=await Promise.all(files.map(f=>new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve({original:f.name,payload:r.result.split(\',\')[1]});r.onerror=reject;r.readAsDataURL(f)})));form.elements.files_json.value=JSON.stringify(values)}catch(e){input.value=\'\';toast(e.message||\'Unable to read files\')}finally{button.disabled=false}});form.addEventListener(\'submit\',e=>{if(!form.elements.files_json.value||!input.files.length){e.preventDefault();toast(\'Select documents only when you want to attach them.\')}if(form.elements.category.value===\'Other\'&&!form.elements.description.value.trim()){e.preventDefault();toast(\'Enter a description for Other documents.\')}})}\nconst emailButton=document.getElementById(\'emailCapture\');if(emailButton)emailButton.onclick=async()=>{if(!captureBlob)return;const title=document.querySelector(\'#reportSection h2,#reportSection h1,main h1\')?.textContent||\'Proposal register\';const subject=\'Proposal Management – \'+title;const text=\'Please find the screenshot of \'+title+\' generated \'+new Date().toLocaleString(\'en-GB\',{timeZone:\'Asia/Muscat\'})+\' Oman.\';const file=new File([captureBlob],\'Proposal_screenshot.png\',{type:\'image/png\'});try{if(navigator.canShare?.({files:[file]})){await navigator.share({files:[file],title:subject,text});return}}catch(e){if(e.name===\'AbortError\')return}document.getElementById(\'downloadCapture\').click();captureStatus.textContent=\'Screenshot downloaded. Attach it manually in the email draft.\';location.href=\'mailto:?subject=\'+encodeURIComponent(subject)+\'&body=\'+encodeURIComponent(text+\'\\n\\nPlease attach the downloaded PNG.\');};\n})();\n'
EMBEDDED_CSS='/* Build 5 shared UI */\n:root{--ticker-height:70px}body{padding-bottom:calc(var(--ticker-height) + 28px)}header{padding:17px 3%}main{padding-top:15px;max-width:1800px}.topnav{position:relative;z-index:5;margin-bottom:12px;gap:5px}.topnav .identity{margin-left:auto;font-size:12px}.topnav a{border-radius:6px}.topnav a:hover{background:#edf4ef;text-decoration:none}.topnav .exportmenu{position:relative;margin:0 0 0 4px}.exportmenu summary{list-style:none;color:white}.exportmenu summary::-webkit-details-marker{display:none}.exportpop{position:absolute;right:0;top:110%;width:250px;background:white;border:1px solid var(--line);border-radius:10px;box-shadow:0 12px 32px #123a2840;padding:12px;z-index:30;display:grid;gap:5px}.exportpop label{width:100%;margin:0}.exportpop a,.exportpop button{display:block;text-align:left;width:100%;font-size:13px;color:var(--green);background:#f3f8f5;border-color:#dce5e0;padding:9px}.exportpop a:hover,.exportpop button:hover{background:#dcefe3;color:var(--green)}.kpis{grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}.card{border-left:0;border-top:4px solid #a3c5b1;padding:12px 15px;transition:transform .15s,background .15s,box-shadow .15s}.card:hover{transform:translateY(-2px);box-shadow:0 4px 12px #18342d15}.card.selected{background:#07543b;color:#fff;border-color:#c8102e;box-shadow:0 4px 12px #18342d30}.card b{font-size:25px}.panel{animation:appear .18s ease-out}@keyframes appear{from{opacity:.65;transform:translateY(3px)}to{opacity:1;transform:none}}.backbar{position:sticky;top:0;z-index:4;padding:7px 0;background:var(--bg);margin-bottom:9px}.backbar form{margin:0}.backbutton{font-size:16px;font-weight:700;padding:10px 21px;min-width:142px;background:#07543b;box-shadow:0 3px 8px #18342d16}.requiredhint{font-size:12px;color:var(--muted);margin:5px 0 13px}.req{font-size:16px;color:#c8102e;font-weight:800;display:inline;line-height:1}.field-error{display:block;font-size:12px;color:#a30e2d;margin-top:3px}.invalid{border:1.5px solid #c8102e!important;outline:1px solid #eab6c0}.grid label,label{display:inline-block}.grid label{display:block}label>input,label>select,label>textarea,label>.combo,label>.segmented{display:block;margin-top:5px}label.wide{display:block}input[type=checkbox]{width:auto;accent-color:var(--green)}.selectcol{width:34px}.combo{position:relative;width:100%;display:flex!important;align-items:center;min-width:0}.combo input{padding-right:56px;min-width:0}.combo .combo-clear,.combo .combo-arrow{position:absolute;top:1px;bottom:1px;right:1px;padding:0 9px;border:0;border-radius:5px;background:#f0f5f2;color:#07543b;font-size:15px}.combo .combo-clear{right:29px;background:white}.combo .combo-clear:hover,.combo .combo-arrow:hover{background:#dcefe3}.combo-list{position:absolute;top:100%;left:0;right:0;min-width:175px;max-height:240px;overflow:auto;background:white;border:1px solid #b8cfc1;box-shadow:0 5px 15px #18342d25;z-index:40;border-radius:7px;margin-top:3px}.combo-list[hidden]{display:none}.combo-option{display:block;width:100%;text-align:left;border:0;border-radius:0;color:var(--ink);background:white;padding:8px 10px;font-weight:500}.combo-option:hover,.combo-option.highlight{background:#dcefe3;color:#07543b}.combo-empty{padding:9px;color:var(--muted)}.segmented{display:flex!important;gap:3px;flex-wrap:wrap}.segmented button{background:#f2f6f3;color:#405b52;border-color:#c2d3c8;padding:7px 10px;font-size:12px}.segmented button[aria-pressed=true]{background:#07543b;color:white}.segmented button[data-value=No][aria-pressed=true]{background:#a20d29}.ticker{min-height:66px;padding:10px 16px;font-size:17px;line-height:1.35;gap:15px;z-index:50;border-top:3px solid #c8102e}.ticker strong{font-size:13px;letter-spacing:.08em}.ticker-window{min-width:0}.ticker-track a{font-weight:600;display:inline-block;padding:3px 4px}.ticker-dot{width:11px;height:11px;border-radius:50%;display:inline-block;margin-right:7px}.ticker-dot.red{background:#ff697f}.ticker-dot.amber{background:#ffd36b}.ticker-dot.green{background:#79e0a9}.ticker-dot.blue{background:#81c6ff}.separator{color:#c1dacd;margin:0 8px}.speedcontrol{display:flex;gap:5px;align-items:center;flex-shrink:0}.speedcontrol label{display:flex;align-items:center;gap:5px;font-size:11px;color:white;min-width:0;margin:0}.speedcontrol input[type=range]{width:105px;margin:0;accent-color:#dcefe3;padding:0;cursor:pointer}.speedcontrol button{padding:5px 10px;background:white;color:#07543b;font-size:18px;line-height:1.2}.ticker-window:hover .ticker-track,.ticker-window:focus-within .ticker-track{animation-play-state:paused!important}.tablewrap{overflow:auto}.tablewrap:has(.combo-list:not([hidden])){overflow:visible}#captureDialog{width:min(90vw,1050px);max-width:1050px}#captureImage{display:block;max-width:100%;max-height:65vh;object-fit:contain;border:1px solid var(--line);margin:10px auto}.capture-controls{margin:5px 0}.toast{position:fixed;bottom:calc(var(--ticker-height) + 12px);right:15px;background:#07543b;color:white;padding:12px 16px;border-radius:8px;box-shadow:0 4px 16px #18342d44;z-index:100}.filterbar .combo{min-width:150px}.filterbar{margin:12px 0}.filterbar input[type=number]{max-width:130px}dialog .grid{grid-template-columns:repeat(auto-fit,minmax(190px,1fr))}.topnav form{display:inline-block}.nav-separator{margin-left:auto}.print-only{display:none}@media(max-width:700px){.ticker{font-size:15px;gap:8px;padding:9px}.speedcontrol input[type=range]{width:75px}.topnav .identity{margin-left:0}.topnav .exportmenu{margin-left:auto}.kpis{grid-template-columns:repeat(auto-fit,minmax(125px,1fr))}.backbar{position:static}.filterbar label{width:100%}}@media(prefers-reduced-motion:reduce){.panel,.card{animation:none;transition:none}}@media print{.ticker,.topnav,.backbar,.rowactions,.filterbar,dialog,.selectcol,.requiredhint{display:none!important}body{padding:0;background:white}header{color:black;background:white;border-top:2px solid #07543b}main{padding:0}.tablewrap{overflow:visible}th{position:static}table{font-size:10px}.panel{box-shadow:none;border:0}.print-only{display:block}}\n[hidden]{display:none!important}.speedcontrol label{flex-direction:row}.speedcontrol input[type=range]{width:115px}.kpiheading{font-size:11px;color:var(--muted);font-weight:700;text-transform:uppercase;letter-spacing:.08em;margin:9px 0 4px}.dashboard-kpis{grid-template-columns:repeat(5,minmax(0,1fr));margin:4px 0 12px}.dashboard-kpis .card{min-height:75px;padding:9px 13px}.dashboard-kpis .card b{margin-top:1px}.dashboard-kpis .card small{display:block;font-size:11px;opacity:.85}.inline-add{display:block;margin:5px 0 0;padding:4px 8px;font-size:11px}.inline-error{color:#a20d29;white-space:pre-wrap;font-size:13px}.ticker strong{min-width:95px}.ticker-window{flex:1 1 auto}.ticker .speedcontrol{min-width:210px}.combo input[aria-invalid=true]{border-color:var(--red)}@media(max-width:1000px){.dashboard-kpis{grid-template-columns:repeat(auto-fit,minmax(145px,1fr))}}@media(max-width:700px){.ticker .speedcontrol{min-width:0}.speedcontrol input[type=range]{width:70px}.ticker strong{display:none}.dashboard-kpis{grid-template-columns:repeat(auto-fit,minmax(120px,1fr))}}\n/* Footer is its own layout row, not an overlay. Only the working area scrolls. */\nhtml,body{height:100%;overflow:hidden}body{height:100dvh;min-height:0;display:flex;flex-direction:column;padding-bottom:0}header{flex-shrink:0}main{flex:1 1 auto;min-height:0;width:100%;overflow-y:auto;overflow-x:hidden;margin:0 auto;padding-bottom:24px}.ticker{position:static;flex:0 0 auto;min-height:66px;bottom:auto;left:auto;right:auto}.backbar{top:-15px}.preview{z-index:100}@media print{html,body{height:auto;overflow:visible}body{display:block}main{overflow:visible;max-width:none;height:auto}.ticker{display:none!important}}\n\n/* Commercial workflow and supporting documents */\n.stage-actions{display:flex;align-items:center;flex-wrap:wrap;gap:12px;margin:20px 0 5px}\n.stage-actions>a{font-weight:600;padding:8px 4px}\n.commercial-summary{border-top:1px solid var(--line);padding-top:16px;margin-top:18px}\n.commercial-summary .card{background:#f3f7f5;border-top:2px solid #a3c5b1}\n.commercial-summary .card b{font-size:19px;font-variant-numeric:tabular-nums}\n.supporting-documents{border-style:dashed;background:#fbfdfa}\n.tabs a:focus-visible,.card:focus-visible,.stage-actions a:focus-visible{outline:3px solid #196f55;outline-offset:3px}\n@media(max-width:650px){.stage-actions>*{flex:1 0 auto}.commercial-summary .card b{font-size:16px}}\n\n.advancedFilters{width:100%;padding:10px;border:1px solid #dce5e0;border-radius:8px}.filtermulti{max-height:240px;overflow:auto;border:1px solid #dce5e0;padding:8px;border-radius:6px}.filtermulti label{display:flex;flex-direction:row;align-items:center;min-width:0}.filtermulti input{width:auto}.filtermulti summary{margin-bottom:5px}\n'
EMBEDDED_JS += """\n(()=>{for(const f of document.querySelectorAll('form'))for(const [c,r] of [['currency','rate'],['payout_currency','payout_rate'],['intel_currency','intel_rate']]){const s=f.elements.namedItem(c),i=f.elements.namedItem(r);if(!s||!i)continue;let prev=s.value;const update=()=>{if(s.value==='OMR')i.value='1';else if(s.value!==prev)i.value=s.value==='USD'?'0.3845':'';i.readOnly=s.value==='OMR';prev=s.value;};s.addEventListener('change',update);update();}})();"""
def ffield(k,v='',typ='text',label=None,required=False,unit=None):
 title=E(label or k.replace('_',' ').title()); title+=(' (<span data-unit="'+E(unit)+'"></span>)') if unit else ''; title+= ' <span class=req aria-label=required>*</span>' if required else ''
 attrs=' required' if required else ''
 if typ=='textarea':return f'<label class=wide>{title}<textarea name="{k}"{attrs}>{E(v)}</textarea></label>'
 return f'<label>{title}<input name="{k}" type="{typ}" value="{E(v)}"{attrs}></label>'
def choice(k,vals,v='',label=None,currency=False,required=False):
 return f'<label>{E(label or k.replace("_"," ").title())}'+(' <span class=req aria-label=required>*</span>' if required else '')+f'<select name="{k}"'+(' data-currency' if currency else '')+(' required' if required else '')+'>'+''.join(f'<option value="{E(a)}" {"selected" if str(a)==str(v) else ""}>{E(b)}</option>' for a,b in vals)+'</select></label>'
def grid(*parts):return '<div class=grid>'+''.join(parts)+'</div>'
def groupname(r):return (r['client_group']+' – ' if r['client_group'] else '')+r['client_name']
def display_date(x):return str(x or '—').replace('T',' ')[:16]
def user_name(c,uid):
 r=c.execute('SELECT name FROM users WHERE id=?',(uid,)).fetchone() if uid else None
 return r[0] if r else ('System' if uid==0 else 'Unassigned')
def status_badge(s):return '<span class="badge '+('green' if s=='Won' else 'red' if s in ('Lost','Inactive','Withdrawn') else 'amber' if s=='On hold' else 'blue')+'">'+E(s)+'</span>'

# Build 7 additive migration and report helpers. No existing rows are rewritten.
FX_DEFAULTS={'OMR':'1','USD':'0.3845'}
REGISTER_FILTERS=('client_filter','group_filter','service_filter','status_filter','date_from','date_to','date_basis','keyword','global_keyword','fee_min','fee_max','competitor_filter','competitor_keyword','competitor_min','competitor_max','final_min','final_max','nfr_min','nfr_max','margin_min','margin_max','recovery_min','recovery_max','discount_min','discount_max','period_from_filter','period_to_filter','partner_filter','assistant_filter','kyc_filter','nature_filter','currency_filter','revision_filter','follow_filter','tender_filter','cols','columns_set','sort','direction')
def intelligence(c,pid):
 return [dict(x) for x in c.execute('SELECT * FROM competitor_intel WHERE pid=? ORDER BY received DESC,id DESC',(pid,))]
def intel_amount(x):
 return D(x['fee'])*D(x['rate']) if x['fee'] not in (None,'') and x['rate'] not in (None,'') else None
def intel_save(c,pid,rev,uid,f):
 name=f.get('intel_name','').strip();fee=f.get('intel_fee','').strip();rate=f.get('intel_rate','').strip();currency=f.get('intel_currency','OMR');notes=f.get('intel_notes','').strip()
 if not name:
  if fee or notes:raise ValueError('Choose or enter a competitor name')
  return
 if len(name)>150:raise ValueError('Competitor name is too long')
 if currency not in ('OMR','USD','EUR','GBP','INR','AED','SAR','BHD','QAR','KWD'):raise ValueError('Invalid competitor currency')
 if currency=='OMR':rate='1'
 if rate and D(rate)<=0:raise ValueError('Exchange rate must be positive')
 received=f.get('intel_received') or today();date.fromisoformat(received)
 source=f.get('intel_source','Other');reliability=f.get('intel_reliability','Unverified')
 if source not in ('Client','Market intelligence','Informal discussion','Other') or reliability not in ('Confirmed','Estimated','Unverified'):raise ValueError('Invalid competitor information classification')
 match=c.execute('SELECT name FROM competitors WHERE name=? COLLATE NOCASE',(name,)).fetchone();name=match[0] if match else name
 c.execute('INSERT OR IGNORE INTO competitors VALUES(?)',(name,))
 insert(c,'competitor_intel',dict(pid=pid,rev=rev,name=name,fee=format(D(fee),'f') if fee else '',currency=currency,rate=format(D(rate),'f') if rate else '',received=received,source=source,reliability=reliability,notes=notes,actor=uid,stamp=now().isoformat()))
 event(c,pid,uid,'Competitor intelligence',name+' · R'+str(rev));log(c,uid,'competitor intelligence',{'pid':pid,'rev':rev,'name':name})
class Handler(BaseHTTPRequestHandler):
 def intel_fields(self,c):
  options=''.join('<option value="'+E(x[0])+'"></option>' for x in c.execute('SELECT name FROM competitors ORDER BY name'))
  return '<p class=muted>Optional intelligence. Type an existing or new competitor name; previous entries are retained.</p>'+grid('<label>Competitor name<input name=intel_name list=competitorNames autocomplete=off><datalist id=competitorNames>'+options+'</datalist></label>',ffield('intel_fee',label='Competitor quoted fee'),choice('intel_currency',[(x,x) for x in ('OMR','USD','EUR','GBP','INR','AED','SAR','BHD','QAR','KWD')],'OMR','Competitor currency'),ffield('intel_rate','1',label='Competitor exchange rate to OMR'),ffield('intel_received',today(),'date','Information received'),choice('intel_source',[(x,x) for x in ('Client','Market intelligence','Informal discussion','Other')],'Client','Information source'),choice('intel_reliability',[(x,x) for x in ('Confirmed','Estimated','Unverified')],'Unverified','Reliability'))+ffield('intel_notes','','textarea','Competitor comments')
 def intel_panel(self,c,p):
  pid=p['id'];rows=intelligence(c,pid);b='<div class=panel><h3>Competitor intelligence · all revisions</h3><p class=muted>Earlier intelligence carries forward as history. Add a new dated entry instead of overwriting it.</p>'
  if p['competitor']:b+='<p>Outcome competitor: '+E(p['competitor'])+' · '+E(money(p['winning']))+'</p>'
  if rows:
   b+='<div class=tablewrap><table><thead><tr><th>Competitor</th><th>Version</th><th>Quote</th><th>OMR equivalent</th><th>Received</th><th>Source / reliability</th><th>Comments</th></tr></thead><tbody>'
   for x in rows:b+='<tr>'+''.join('<td>'+E(v)+'</td>' for v in (x['name'],'R'+str(x['rev']),money(x['fee'],x['currency']),money(intel_amount(x)),x['received'],x['source']+' / '+x['reliability'],x['notes']))+'</tr>'
   b+='</tbody></table></div>'
   latest={}
   for x in rows:latest.setdefault(x['name'].casefold(),x)
   vals=[intel_amount(x) for x in latest.values() if intel_amount(x) is not None and intel_amount(x)>0]
   own=economics(p)['net'] if p['fee'] else None
   if vals and own is not None:
    low=min(vals);gap=own-low;b+='<p><b>Our latest fee: OMR '+fmt(own)+' · Lowest reported competitor: OMR '+fmt(low)+' · Difference: OMR '+fmt(gap)+' ('+pct(gap/low*100)+')</b> — verify scope and reliability before comparison.</p>'
  return b+'<details><summary>＋ Add competitor intelligence</summary>'+self.form('/intel',ident(pid)+self.intel_fields(c)+'<button>Add intelligence</button>')+'</details></div>'
 def ensure_available(self,c,pid):
  lock=c.execute('SELECT * FROM locks WHERE pid=?',(pid,)).fetchone()
  if lock and lock['expires']>time.time() and lock['token']!=self.token:raise ValueError('Another user is editing this proposal. Try again after they release it.')
 def return_path(self,f,default):
  r=f.get('return','');return r if re.fullmatch(r'/(?:\?[^\r\n]*|(?:edit|view|clients|reports|admin|new)(?:\?[^\r\n]*)?)?',r) and not r.startswith('//') else default
 def client_screen(self,c,u,q):
  text=q.get('q',[''])[0];b='<h1>Client master</h1><p class=muted>Shared client records · Search by company, group or contact.</p><div class=panel><h2>Add client</h2>'+self.form('/client',grid(ffield('name',label='Company legal name',required=True),choice('group_id',[('', 'Independent / no group')]+[(g['id'],g['name']) for g in c.execute('SELECT * FROM groups ORDER BY name')],label='Group (optional)'),*[ffield(k,label=l) for k,l in [('contact','Contact person'),('email','Email'),('mobile','Mobile (+968)'),('landline','Landline (+968)')]])+ffield('duplicate_reason',label='Reason to create a separate legal entity (if similar name found)')+'<p class=muted>Only complete the justification if a similar existing name is a different legal entity.</p><button>Create client</button>')+'</div>'
  b+='<div class=panel><h2>Group master</h2>'+self.form('/group',ffield('name',label='Group name',required=True)+'<button>Add group</button>')+'<p>'+E(' · '.join(g['name'] for g in c.execute('SELECT name FROM groups ORDER BY name')))+'</p></div>'
  b+='<div class=panel><form class=filterbar><label>Search client<input type=search name=q value="'+E(text)+'" placeholder="Type company or group"></label><button>Search</button><a href=/clients>Clear</a></form><div class=tablewrap><table><thead><tr><th>Group / Company</th><th>Contact</th><th>Status</th><th>KYC completion</th><th>Actions</th></tr></thead><tbody>'
  for r in c.execute('SELECT * FROM clients ORDER BY grp,name'):
   if text.casefold() not in ' '.join(str(x or '') for x in r).casefold():continue
   b+=f'<tr><td><small>{E(r["grp"])}</small><b>{E(r["name"])}</b></td><td>{E(r["contact"])}<small>{E(r["email"])}<br>{E(r["mobile"])} / {E(r["landline"])}</small><details><summary>Additional contacts</summary>'+''.join('<p>'+E(x['name'])+' · '+E(x['email'])+' · '+E(x['mobile'])+' / '+E(x['landline'])+'</p>' for x in c.execute('SELECT * FROM contacts WHERE client=?',(r['id'],)))+self.form('/contact',ident(r['id'])+ffield('name',label='Contact name',required=True)+ffield('email',label='Email')+ffield('mobile',label='Mobile')+ffield('landline',label='Landline')+'<button>Add contact</button>')+'</details></td><td>'+('Inactive' if r['inactive'] else 'Active')+'</td><td>'+self.form('/kyc',ident(r['id'])+choice('kyc',[(x,x) for x in ['Pending','Yes','No']],r['kyc'],'Completed as per firm policy')+ffield('kyc_date',r['kyc_date'],'date','Completion date')+'<button>Save KYC</button>')+'</td><td>'+(self.form('/client_toggle',ident(r['id'])+'<button class=secondary>'+('Reactivate' if r['inactive'] else 'Mark inactive')+'</button>') if u['role']=='Administrator' else '—')+(self.form('/client_group',ident(r['id'])+choice('group_id',[('', 'Independent / no group')]+[(g['id'],g['name']) for g in c.execute('SELECT * FROM groups ORDER BY name')],r['group_id'],'Assign group')+'<button class=secondary>Save group</button>') if u['role']=='Administrator' else '')+'</td></tr>'
  return b+'</tbody></table></div></div>'
 def comm_fields(self,c,u,p,old=None):
  old=dict(old or {});owners=[('', 'Default assigned owner')]+[(x,user_name(c,x)) for x in dict.fromkeys([p['partner'],p['manager'],p['assistant']]) if x]; modes=['Email','Call','Meeting','WhatsApp','Other'];mode=old.get('mode','Email');modes=list(dict.fromkeys(modes+[mode]));return grid(choice('mode',[(x,x) for x in modes],mode,'Interaction type'),ffield('interaction_at',old.get('stamp',now().isoformat())[:16],'datetime-local','Interaction date & time (Oman)'),ffield('next_date',old.get('next_date',''),'date','Next follow-up date'),*([] if u['role']=='User' else [choice('follow_owner',owners,p['follow_owner'] or p['manager'] or p['partner'],'Follow-up owner')]))+ffield('notes',old.get('notes',''),'textarea','Discussion / comment / action required',True)
 def doc_panel(self,c,pid,section):
  cats=['Email communication','RFP','Tender','Other','Miscellaneous','Proposal','Correspondence','Commercial estimate','Acceptance']
  docs=c.execute('SELECT * FROM documents WHERE pid=? ORDER BY id DESC',(pid,)).fetchall()
  b='<h3>Document register</h3><p class=muted>Attachments are optional for proposal creation. Add documents as they arrive.</p><details><summary>＋ Add documents</summary>'+self.form('/upload',ident(pid)+'<input type=hidden name=payload><input type=hidden name=original><input type=hidden name=files_json><input type=hidden name=section value="'+E(section)+'">'+grid(choice('category',[(x,x) for x in cats],cats[0] if section=='intake' else 'Proposal','Document category'),ffield('description',label='Description (required for Other)'),ffield('received_date',today(),'date','Date received'))+'<label>Choose one or more files (optional until you attach)<input type=file multiple data-batch-upload></label><button type=submit>Attach selected documents</button>')+'</details>'
  for d in docs:
   b+=f'<p><a href="/download?id={d["id"]}">{E(d["original"])}</a> · {E(d["category"])} · {E(d["description"])} · Received {E(d["received_date"] or "—")} · R{d["rev"]} · {E(display_date(d["stamp"]))} · {E(user_name(c,d["actor"]))}</p>'
  return b
 def tender_panel(self,c,pid):
  vals=['Bid bond','Technical proposal','Commercial proposal','References','Registration','Licence','Site visit','Performance guarantee','Two envelopes','Other'];b='<h3>Tender / bid requirements</h3>'+self.form('/tender',ident(pid)+grid(choice('label',[(x,x) for x in vals],vals[0],'Requirement'),ffield('custom',label='Custom requirement'),ffield('due','','date','Requirement due date'),ffield('owner',label='Responsible person'),ffield('bond_amount',label='Bid bond amount (OMR)'))+'<button>Add requirement</button>')
  for t in c.execute('SELECT * FROM tender_items WHERE pid=?',(pid,)):
   b+=self.form('/tender_done',ident(t['id'])+f'<b>{E(t["label"])}</b> · {E(t["due"] or "No due date")} · {E(t["owner"])} · {E(money(t["amount"],t["currency"])) if t["amount"] else ""} · {"Complete" if t["done"] else "Open"} <button class=secondary>Toggle complete</button>')
  return b
 def proposal_screen(self,c,u,path,q):
  pid=int(q.get('id',[0])[0]);junior=u['role']=='User';admin=u['role']=='Administrator';p=dict(allowed(c,u,pid)) if pid else {};editable=path!='/view' and not junior
  if pid and editable:
   c.execute('BEGIN IMMEDIATE');lock=c.execute('SELECT * FROM locks WHERE pid=?',(pid,)).fetchone()
   if lock and lock['expires']>time.time() and lock['token']!=self.token:editable=False
   else:c.execute('INSERT OR REPLACE INTO locks VALUES(?,?,?)',(pid,self.token,time.time()+900))
  if not pid and junior:raise ValueError('Not authorized')
  section=q.get('section',['activity' if junior else 'intake'])[0];section=section if section in ('intake','commercial','submission','activity','outcome') else 'intake';section='intake' if not pid else 'activity' if junior else section
  defaults=dict(received=today(),rate='1',currency='OMR',payout_rate='1',payout_currency='OMR',vat='5',fee='',discount='0',cost='',payout='',reimb='0',reimb_type='None',status='Received');defaults.update(p);v=defaults
  back=self.return_path({'return':q.get('back',['/'])[0]},'/');self.back=back
  b='<div class=backbar>'+self.form('/release',ident(pid)+'<input type=hidden name=return value="'+E(back)+'"><button class=backbutton>← Go Back</button>')+'</div><h1>'+E(p.get('ref','New proposal'))+'</h1>'
  if pid:
   client=c.execute('SELECT * FROM clients WHERE id=?',(p['client'],)).fetchone();b+='<p>'+E((client['grp']+' – ' if client['grp'] else '')+client['name'])+' · '+E(p['service'])+' · '+status_badge(p['status'])+' · R'+str(p['rev'])+'</p><p class=muted>Partner: '+E(user_name(c,p['partner']))+' &nbsp; · &nbsp; Manager: '+E(user_name(c,p['manager']))+'</p>'
   if not editable and not junior:b+='<div class=alert>Read-only view. Another user may be editing this proposal. <a href="/edit?id='+str(pid)+'&section='+section+'">Request edit access</a></div>'
   # Go Back releases only this session’s lease.
  if q.get('msg'):b+='<p class=success>'+E(q['msg'][0])+'</p>'
  sections=[('intake','01 · Intake & RFP'),('commercial','02 · Commercial planning'),('submission','03 · Submission'),('activity','04 · Discussions & revisions'),('outcome','05 · Decision & closure')]
  if not junior:b+='<div class=tabs>'+''.join(f'<a class="{"active" if section==k else ""}" href="'+(f'/edit?id={pid}&section={k}&back='+__import__('urllib.parse',fromlist=['quote']).quote(back,safe='') if pid and editable else f'/view?id={pid}&section={k}&back='+__import__('urllib.parse',fromlist=['quote']).quote(back,safe='') if pid else '#')+'">'+E(l)+'</a>' for k,l in sections if pid or k=='intake')+'</div>'
  if not editable and not junior and section!='activity':
   data=[('Client',client['name']),('Group',client['grp']),('Service',p['service']),('Period',p['period']),('Received',p['received']),('Bid deadline',p['deadline']),('KYC',client['kyc']),('Requirement',p['tender']),('Notes',p['notes']),('Partner',user_name(c,p['partner'])),('Manager',user_name(c,p['manager'])),('Fee',money(p['fee'],p['currency'])),('Discount',money(p['discount'],p['currency'])),('VAT',pct(D(p['vat']))),('Sent',p['sent']),('Final fee',money(p['final_fee'],p['currency']))];return b+'<div class=panel>'+''.join(f'<p><b>{E(k)}</b> · {E(x)}</p>' for k,x in data)+''.join(f'<p><a href="/download?id={d["id"]}">{E(d["original"])}</a></p>' for d in c.execute('SELECT * FROM documents WHERE pid=?',(pid,)))+'</div>'
  hidden=ident(pid)+f'<input type=hidden name=version value={p.get("version",0)}><input type=hidden name=back value="{E(back)}">'
  def stage(k,body,label,extra=''):return self.form('/stage',hidden+'<input type=hidden name=stage value="'+k+'">'+body+'<div class=stage-actions><button type=submit>'+label+'</button>'+extra+'</div>')
  if section=='intake':
   clients=[('', 'Choose client')]+[(r['id'],(r['grp']+' – ' if r['grp'] else '')+r['name']+' | KYC: '+r['kyc']+(' ('+r['kyc_date']+')' if r['kyc_date'] else '')) for r in c.execute('SELECT * FROM clients WHERE inactive=0 OR id=? ORDER BY grp,name',(p.get('client'),))];owners=lambda role:[('', 'Unassigned')]+[(r['id'],r['name']) for r in c.execute('SELECT * FROM users WHERE active=1 AND role=? ORDER BY name',(role,))];services=['Audit','Tax','Valuation','AUP','Advisory','Internal audit','Due diligence','Accounting support','Liquidation','Others'];service=v.get('service','');services=list(dict.fromkeys(services+([service] if service else [])))
   body=grid(choice('client',clients,v.get('client'),'Client (group – company)',required=True),choice('partner',owners('Partner'),v.get('partner',u['id'] if u['role']=='Partner' else ''),'Engagement partner (one of two required)'),choice('manager',owners('Manager'),v.get('manager',u['id'] if u['role']=='Manager' else ''),'Engagement manager (one of two required)'),choice('service',[('', 'Choose service')]+[(x,x) for x in services],service,'Service',required=True),ffield('period_from',v.get('period_from',''),'date','Service period from'),ffield('period_to',v.get('period_to',''),'date','Service period to'),choice('engagement_nature',[(x,x) for x in ['Recurring','One-time']],v.get('engagement_nature','One-time'),'Engagement nature'),ffield('received',v['received'],'date','Date request received',True),ffield('deadline',v.get('deadline',''),'date','Tender / bid submission deadline'),ffield('decision',v.get('decision',''),'date','Expected decision date (optional)'))+ffield('tender',v.get('tender',''),'textarea','Client requirement / scope / RFP description')+ffield('notes',v.get('notes',''),'textarea','Initial email / key instructions')+grid(choice('kyc',[('', 'Keep client master status'),('Pending','Pending'),('Yes','Completed'),('No','Not completed')],label='KYC as per firm policy'),ffield('kyc_date','','date','KYC completion date'))
   body+='<details><summary>Optional reminder and inactivity settings</summary>'+grid(ffield('cadence',v.get('cadence','3,7,14'),label='Follow-up offsets (days; comma separated)'),ffield('original_inactivity',v.get('original_inactivity',35),'number','Original inactivity threshold (days)'),ffield('revision_inactivity',v.get('revision_inactivity',15),'number','Revision inactivity threshold (days)'))+'<p class=muted>Follow-up offsets apply to the next original or revised submission. Existing reminders can be snoozed or manually scheduled.</p></details>'
   if not pid:body+='<p class=muted>No file required. After saving, use Add documents in the proposal to upload emails, RFPs or supporting documents.</p>'+grid(choice('initial_tender',[('', 'No initial checklist item')]+[(x,x) for x in ['Bid bond','Technical proposal','Commercial proposal','References','Registration','Other']],label='Initial tender requirement'),ffield('initial_tender_due','','date','Requirement due date'),ffield('initial_bond_amount',label='Bid bond amount (OMR)'))
   b+='<div class=panel><div class=step>Step 1 · Register the request. Commercial amounts are not required.</div>'+stage('intake',body,'Save intake' if pid else 'Create proposal &amp; open Commercial Planning')+'<p><a href=/clients>Client not listed? Open client master</a></p></div>'
   if pid and p['deadline'] and (p['deadline_dismissed'] or p['deadline_snooze']):b+=self.form('/deadline_alert',ident(pid)+'<button class=secondary name=action value=reset>Restore bid deadline alert</button>')
   if pid:b+='<div class="panel supporting-documents">'+self.doc_panel(c,pid,'intake')+'</div><div class=panel>'+self.tender_panel(c,pid)+'</div>'
  elif section in ('commercial','submission'):
   currencies=[(x,x) for x in ['OMR','USD','EUR','GBP','INR','AED','SAR','BHD','QAR','KWD']];body=grid(choice('currency',currencies,v['currency'],'Quotation currency',True),ffield('rate',v['rate'],label='Exchange rate to OMR (1 unit of quotation currency)'),ffield('fee',v['fee'],label='Gross professional fee',unit='currency'),ffield('discount',v['discount'],label='Discount amount',unit='currency'),ffield('cost',v['cost'],label='Budgeted internal cost (OMR)'),choice('payout_currency',currencies,v['payout_currency'],'Subcontractor currency',True),ffield('payout',v['payout'],label='Third-party payout',unit='payout_currency'),ffield('payout_rate',v['payout_rate'],label='Exchange rate to OMR (1 unit of subcontractor currency)'),choice('reimb_type',[(x,x) for x in ['None','Fixed','Percentage','At actuals']],v['reimb_type'],'Reimbursement basis'),ffield('reimb',v['reimb'],label='Reimbursement (quote currency if fixed / % if percentage)'),ffield('vat',v['vat'],label='VAT rate (%)'))
   if section=='commercial':
    b+='<div class=panel><div class=step>Step 2 · Prepare the fee and budget. Save as draft; no final fee is required.</div><p class=muted>Base reporting currency: OMR. Enter VAT as a percentage, e.g. 5 or 5%. Fixed reimbursements are in quotation currency; at-actuals reimbursements are not estimated. The VAT estimate assumes quantified reimbursements are taxable.</p>'
    if p['sent']:b+='<p class=alert>Quotation submitted. Use Discussions &amp; revisions to record a revised quotation.</p>'
    elif p['status'] in TERMINAL:b+='<p class=alert>Reactivate the proposal to resume commercial planning.</p>'
    else:
     submission='/edit?'+urlencode(dict(id=pid,section='submission',back=back))
     actions='<button type=submit class=secondary name=continue_to value=submission>Save &amp; continue</button><a href="'+E(submission)+'">Skip for now</a>'
     preview='<section class=commercial-summary aria-label="Live estimate"><h3>Estimated commercial results · OMR</h3><div class=kpis>'+''.join(f'<div class=card>{label}<b data-estimate="{key}">—</b></div>' for key,label in [('net','Net fee'),('nfr','Net fee revenue'),('contribution','Contribution'),('recovery','Recovery'),('margin','Margin'),('reimbursement','Reimbursement'),('vat','VAT'),('total','Total with VAT')])+'</div></section>'
     b+=stage('commercial',body+preview,'Save commercial draft',actions)
    if p['fee'] and (p['sent'] or p['status'] in TERMINAL):
     ec=economics(p);b+='<div class=kpis>'+''.join(f'<div class=card>{E(k.title())}<b>{E(pct(x) if k in ("margin","recovery") else money(x))}</b></div>' for k,x in ec.items())+'</div>'
    b+='</div>'
   else:
    b+='<div class=panel><div class=step>Step 3 · Record the first submitted quotation and attach the sent document.</div>'
    if not p['sent'] and not p['fee']:b+='<p class=alert>Enter and save a gross fee in Commercial Planning before recording submission.</p>'
    elif not p['sent'] and (not p['rate'] or (D(p['payout']) and not p['payout_rate'])):b+='<p class=alert>Enter the applicable exchange rates in Commercial Planning before recording submission.</p>'
    elif not p['sent']:b+=stage('submit',ffield('sent',today(),'date','Actual submission date',True)+ffield('change_note',label='Submission notes')+'<p>Draft fee <span class=req>*</span>: '+E(money(p['fee'],p['currency']))+'</p><p class=muted>Save the draft fee in Commercial Planning before recording submission.</p><input type=hidden name=payload><input type=hidden name=original><label>Sent quotation (optional)<input type=file data-upload></label>','Record original submission')
    else:b+='<p>Original submission: '+E(p['first_sent'])+' · Latest submission: '+E(p['sent'])+'</p>'
    b+=self.doc_panel(c,pid,'submission')+'</div>'
  elif section=='activity':
   b+='<div class=panel><div class=step>Step 4 · Record discussions, follow-ups, changes and revised quotations.</div>'
   can_comm=editable or junior
   if can_comm:b+=self.form('/comm',ident(pid)+self.comm_fields(c,u,p)+'<button>Add discussion / follow-up</button>')
   if editable:b+=self.form('/custom_reminder',ident(pid)+grid(ffield('due','','date','Custom reminder date',True),ffield('label',label='Reminder purpose'))+'<button class=secondary>Schedule reminder</button>')
   b+='</div><div class=panel><h2>Chronological handover timeline</h2><div class=timeline>'
   items=[]
   for x in c.execute('SELECT * FROM events WHERE pid=?',(pid,)):items.append((x['stamp'],x['actor'],x['kind'],x['detail'],None))
   for x in c.execute('SELECT * FROM comm WHERE pid=?',(pid,)):items.append((x['stamp'],x['actor'],x['mode'],x['notes']+(' · Next follow-up: '+x['next_date'] if x['next_date'] else ''),x))
   for stamp,actor,kind,detail,x in sorted(items,key=lambda x:x[0],reverse=True):
    if junior and kind in ('Commercial draft','Revision','Submitted','Decision','Ownership change'):detail='Commercial event recorded';
    b+='<article><b>'+E(kind)+'</b> · '+E(display_date(stamp))+' · '+E(user_name(c,actor))+'<p>'+E(detail)+'</p>'
    if x is not None:
     if x['edited_at']:b+='<small>Corrected '+E(display_date(x['edited_at']))+' by '+E(user_name(c,x['edited_by']))+'</small>'
     if can_comm and (not junior or x['actor']==u['id']):b+='<details><summary>Amend this entry</summary>'+self.form('/comm_edit',ident(pid)+f'<input type=hidden name=comm_id value={x["id"]}>'+self.comm_fields(c,u,p,x)+'<button>Save correction</button>')+'</details>'
    b+='</article>'
   b+='</div></div>'
   if not junior:
    b+='<div class=panel><h2>Submitted revision history</h2>'
    for r in c.execute('SELECT * FROM revisions WHERE pid=? ORDER BY rev DESC',(pid,)):
     old=json.loads(r['data']);b+='<details><summary>R'+str(r['rev'])+' · '+E(display_date(r['stamp']))+' · '+E(user_name(c,r['actor']))+'</summary><p>Submitted '+E(old['sent'])+' · Gross '+E(money(old['fee'],old['currency']))+' · Discount '+E(money(old['discount'],old['currency']))+' · Net '+E(money(economics(old)['net']))+'</p><p>'+E(old.get('notes',''))+'</p></details>'
    if editable and p['sent'] and p['status'] not in TERMINAL:
     b+='<h3>Submit next revision / discount</h3>'+stage('revision',grid(ffield('sent',today(),'date','Revised submission date',True),ffield('fee',p['fee'],label='Revised gross fee ('+p['currency']+')',required=True),ffield('discount',p['discount'],label='Revised total discount ('+p['currency']+')'),ffield('vat',p['vat'],label='VAT rate (%)'))+ffield('change_note','','textarea','Reason for revision / inquiry / discount',True)+'<details><summary>Competitor intelligence for this revision (optional)</summary>'+self.intel_fields(c)+'</details><input type=hidden name=payload><input type=hidden name=original><label>Revised quotation (optional)<input type=file data-upload></label>','Record R'+str(p['rev']+1))
    b+='</div>'
   if editable and (admin or u['role']=='Manager'):b+='<div class=panel><h3>Delegate data entry</h3>'+self.form('/delegate',ident(pid)+choice('assistant',[('', 'None')]+[(r['id'],r['name']) for r in c.execute("SELECT * FROM users WHERE role='User' AND active=1")],p['assistant'],'Data-entry user')+'<button>Assign</button>')+'</div>'
  elif section=='outcome':
   statuses=[x for x in STAT if x not in ('Received','Drafting','Sent','Inactive')]+([p['status']] if p['status'] not in STAT[3:] or p['status']=='Inactive' else [])+(['Sent','Drafting','Received'] if p['status'] in ('Inactive','On hold') else []);statuses=list(dict.fromkeys(statuses));body=grid(choice('status',[(x,x) for x in statuses],p['status'],'Outcome / status',required=True),ffield('final_fee',p['final_fee'],label='Final agreed fee ('+p['currency']+') – Won only'),choice('competitor',[('', 'None')]+[(r['name'],r['name']) for r in c.execute('SELECT name FROM competitors')],p['competitor'],'Winning competitor'),ffield('winning',p['winning'],label='Competitor winning fee (OMR)'),ffield('reason',p['reason'],label='Reason lost / withdrawn / closed'),ffield('decision',p['decision'],'date','Decision date'))+ffield('change_note','','textarea','Status change / reactivation reason')
   b+='<div class=panel><div class=step>Step 5 · Record final outcome. Final fee is required only when Won.</div>'+stage('outcome',body,'Save outcome')+'</div>'
  if pid and editable and section in ('commercial','activity','outcome'):b+=self.intel_panel(c,p)
  if pid and editable and section in ('commercial','activity','outcome'):b+='<div class=panel>'+self.doc_panel(c,pid,section)+'</div>'
  if pid and editable and p['status'] not in TERMINAL:b+='<div class=panel><h3>Inactivity workflow</h3>'+self.inactive_controls(u,p,back if back!='/' else '/?filter=approval')+'</div>'
  return b
 def inactive_controls(self,u,p,ret):
  hidden=ident(p['id'])+'<input type=hidden name=return value="'+E(ret)+'">'
  if u['role']=='User':return ''
  if p['inactive_request']:
   return '<span class="badge amber">Awaiting admin approval</span><p>'+E(p['inactive_request'])+'</p>'+(self.form('/inactive_decide',hidden+'<button name=decision value=approve>Approve inactivity</button> <button class=danger name=decision value=reject>Reject request</button>') if u['role']=='Administrator' else '')
  if p['status'] in TERMINAL or u['role']=='User':return ''
  return '<details><summary>Mark inactive / request approval</summary>'+self.form('/inactive_request',hidden+ffield('reason',label='Reason for inactivity',required=True)+'<button class=danger>Send to administrator</button>')+'</details>'
 def advanced_rows(self,c,rows,q,u=None):
  clients=set(q.get('client_filter',[]));groups=set(q.get('group_filter',[]));services=set(q.get('service_filter',[]));statuses=set(q.get('status_filter',[]));keyword=q.get('keyword',[''])[0].strip().casefold();basis=q.get('date_basis',['received'])[0];lo=q.get('date_from',[''])[0];hi=q.get('date_to',[''])[0]
  for v in (lo,hi):
   if v:date.fromisoformat(v)
  if lo and hi and lo>hi:raise ValueError('From date must precede To date')
  if basis not in ('received','sent','decision','deadline','revision'):basis='received'
  result=[]
  for r in rows:
   if clients and str(r['client']) not in clients:continue
   if groups and (r['client_group'] or '__independent__') not in groups:continue
   if services and r['service'] not in services:continue
   if statuses and r['status'] not in statuses:continue
   if keyword and keyword not in ' '.join(str(r.get(k) or '') for k in ('service','tender','notes')).casefold():continue
   if lo or hi:
    dates=[str(r.get(basis) or '')[:10]] if basis!='revision' else [str(x[0])[:10] for x in c.execute('SELECT stamp FROM revisions WHERE pid=? AND rev>0',(r['id'],))]
    if not any(d and (not lo or d>=lo) and (not hi or d<=hi) for d in dates):continue
   if u and u['role']!='User':
    intel=intelligence(c,r['id']);names=[x['name'] for x in intel]+[r['competitor'] or ''];kw=q.get('global_keyword',[''])[0].strip().casefold();ck=q.get('competitor_keyword',[''])[0].strip().casefold()
    if kw and kw not in ' '.join(str(x or '') for x in list(r.values())+[x['notes'] for x in c.execute('SELECT notes FROM comm WHERE pid=?',(r['id'],))]+names+[x['notes'] for x in intel]).casefold():continue
    if q.get('competitor_filter') and not set(q['competitor_filter']).intersection(names):continue
    if ck and ck not in ' '.join(names+[x['notes']+' '+x['source']+' '+x['reliability'] for x in intel]).casefold():continue
    ec=economics(r);quoted=ec['net'] if r['fee'] else None;final=D(r['final_fee'])*D(r['rate']) if r['final_fee'] and r['rate'] else None
    def within(key,values):
     lo=q.get(key+'_min',[''])[0];hi=q.get(key+'_max',[''])[0]
     if not(lo or hi):return True
     a=D(lo) if lo else None;b=D(hi) if hi else None
     if a is not None and b is not None and a>b:raise ValueError('Minimum must not exceed maximum: '+key)
     return any(v is not None and (a is None or v>=a) and (b is None or v<=b) for v in values)
    comp=[intel_amount(x) for x in intel]+([D(r['winning'])] if r['winning'] else [])
    if not all(within(k,v) for k,v in [('fee',[quoted]),('final',[final]),('nfr',[ec['nfr'] if r['fee'] else None]),('margin',[ec['margin'] if r['fee'] else None]),('recovery',[ec['recovery'] if r['fee'] else None]),('discount',[D(r['discount'])*D(r['rate']) if r['rate'] and r['fee'] else None]),('competitor',comp)]):continue
    cl=c.execute('SELECT kyc FROM clients WHERE id=?',(r['client'],)).fetchone();tests={'partner_filter':str(r['partner']),'assistant_filter':str(r['assistant']),'kyc_filter':cl['kyc'],'nature_filter':r['engagement_nature'],'currency_filter':r['currency'],'revision_filter':'Revised' if r['rev'] else 'Original'}
    if any(q.get(k) and v not in q[k] for k,v in tests.items()):continue
    pf=q.get('period_from_filter',[''])[0];pt=q.get('period_to_filter',[''])[0]
    if pf and (not r['period_to'] or r['period_to']<pf):continue
    if pt and (not r['period_from'] or r['period_from']>pt):continue
    tf=q.get('tender_filter',[''])[0].strip().casefold()
    if tf and tf not in ' '.join([r['tender'] or '']+[x[0] for x in c.execute('SELECT label FROM tender_items WHERE pid=?',(r['id'],))]).casefold():continue
   result.append(r)
  return result
 def advanced_controls(self,c,u,q):
  sc,args=scope(u);rs=c.execute('SELECT DISTINCT p.client,p.service,p.status,cl.name,cl.grp FROM proposals p JOIN clients cl ON cl.id=p.client WHERE p.deleted=0 AND '+sc,args).fetchall()
  def multi(key,label,options):
   chosen=set(q.get(key,[]));return '<details class="filtermulti" '+('open' if chosen else '')+'><summary>'+E(label)+(' · '+str(len(chosen))+' selected' if chosen else '')+'</summary>'+''.join('<label><input type=checkbox name="'+key+'" value="'+E(k)+'" '+('checked' if str(k) in chosen else '')+'>'+E(v)+'</label>' for k,v in options)+'</details>'
  return '<details class="advancedFilters" '+('open' if any(q.get(k) for k in ('client_filter','group_filter','service_filter','status_filter','date_from','date_to','keyword')) else '')+'><summary>Advanced filters · dates, clients, groups and services</summary>'+grid(choice('date_basis',[(x,y) for x,y in [('received','Received date'),('sent','Latest submission date'),('revision','Revision recorded date'),('decision','Expected decision date'),('deadline','Bid deadline')]],q.get('date_basis',['received'])[0],'Date basis'),ffield('date_from',q.get('date_from',[''])[0],'date','From'),ffield('date_to',q.get('date_to',[''])[0],'date','To'),ffield('keyword',q.get('keyword',[''])[0],'search','Service / scope keyword'))+'<div class=grid>'+multi('client_filter','Clients',sorted({(str(r['client']),r['name']) for r in rs},key=lambda x:x[1]))+multi('group_filter','Groups',sorted({(r['grp'] or '__independent__',r['grp'] or 'Independent') for r in rs}))+multi('service_filter','Services',[(x,x) for x in sorted({r['service'] for r in rs})])+multi('status_filter','Statuses',[(x,x) for x in STAT])+'</div></details>'
 def dashboard_context(self,c,u,q):
  from urllib.parse import urlencode
  scope_sql,args=scope(u);junior=u['role']=='User';mode=q.get('filter',['active'])[0];names={'active':'Active proposals','all':'All proposals','followup':'Follow-ups · due & upcoming','expiring':'Expiring bids','approval':'Inactivity approvals','inactive':'Inactive proposals','won':'Won proposals','lost':'Lost proposals','manager':'Manager workload','snoozed':'Snoozed reminders'};mode=mode if mode in names else 'active';mode='active' if junior and mode not in ('active','all','followup','expiring','snoozed') else mode;text=q.get('q',[''])[0].strip();manager=q.get('manager',[''])[0];group=q.get('group',[''])[0];h=q.get('horizon',['7'])[0];horizon_days=max(0,min(365,int(h))) if h.isdigit() else 7;horizon=(now().date()+timedelta(days=horizon_days)).isoformat();ret='/?'+urlencode({'filter':mode,'q':text,'manager':manager,'horizon':horizon_days,'group':group})
  rows=[dict(x) for x in c.execute('SELECT p.*,cl.name client_name,cl.grp client_group FROM proposals p JOIN clients cl ON cl.id=p.client WHERE p.deleted=0 AND '+scope_sql+' ORDER BY p.id DESC',args)];all_rows=rows;manager_ids=sorted({r['manager'] for r in all_rows if r['manager']});group_names=sorted({r['client_group'] for r in all_rows if r['client_group']});rows=[r for r in all_rows if (not manager or str(r['manager'])==manager) and (not group or (not r['client_group'] if group=='__independent__' else r['client_group']==group)) and (not text or text.casefold() in ' '.join(str(r.get(k,'')) for k in ('ref','client_name','client_group','service','period','status')).casefold())]
  rows=self.advanced_rows(c,rows,q,u);ret='/?'+urlencode({**q,'filter':[mode],'q':[text],'manager':[manager],'horizon':[str(horizon_days)],'group':[group]},doseq=True);active=[r for r in rows if r['status'] not in TERMINAL];won=[r for r in rows if r['status']=='Won'];lost=[r for r in rows if r['status']=='Lost'];pending=[r for r in active if r['inactive_request']];expiry_all=[r for r in active if r['deadline'] and r['deadline']<=horizon and not r['sent'] and r['status']!='On hold'];expiry=[r for r in expiry_all if not r['deadline_dismissed'] and (not r['deadline_snooze'] or r['deadline_snooze']<=now().isoformat())];deadline_snoozed=[r for r in active if r['deadline'] and not r['sent'] and r['status']!='On hold' and r['deadline_snooze'] and r['deadline_snooze']>now().isoformat() and not r['deadline_dismissed']];reminders_by={};latest={};snoozed={};
  for r in active:
   last=c.execute('SELECT cm.*,u.name actor_name FROM comm cm LEFT JOIN users u ON u.id=cm.actor WHERE pid=? ORDER BY stamp DESC,id DESC LIMIT 1',(r['id'],)).fetchone();latest[r['id']]=dict(last) if last else {}
   if r['status']=='On hold':continue
   for item in c.execute('SELECT * FROM reminders WHERE pid=? AND rev=? AND done=0 ORDER BY due',(r['id'],r['rev'])):
    item=dict(item);is_snoozed=bool(item['snoozed_until'] and item['snoozed_until']>now().isoformat());
    if is_snoozed:snoozed.setdefault(r['id'],[]).append(item)
    elif item['due']<=horizon:reminders_by.setdefault(r['id'],[]).append(item)
  follow=[r for r in active if r['id'] in reminders_by];sr=[r for r in active if r['id'] in snoozed or r in deadline_snoozed];sets={'active':active,'all':rows,'followup':follow,'expiring':expiry,'approval':pending,'inactive':[r for r in rows if r['status']=='Inactive'],'won':won,'lost':lost,'manager':rows,'snoozed':sr};show=sets[mode]
  return {'junior':junior,'mode':mode,'names':names,'text':text,'manager':manager,'group':group,'horizon_days':horizon_days,'horizon':horizon,'ret':ret,'rows':rows,'active':active,'won':won,'lost':lost,'pending':pending,'expiry':expiry,'deadline_snoozed':deadline_snoozed,'reminders_by':reminders_by,'latest':latest,'snoozed':snoozed,'follow':follow,'sr':sr,'manager_ids':manager_ids,'group_names':group_names,'sets':sets,'show':show}
 def dashboard(self,c,u,q):
  from urllib.parse import urlencode
  ctx=self.dashboard_context(c,u,q)
  junior,mode,names,text,manager,group,horizon_days,horizon,ret,rows,active,won,lost,pending,expiry,deadline_snoozed,reminders_by,latest,snoozed,follow,sr,manager_ids,group_names,sets,show=(ctx['junior'],ctx['mode'],ctx['names'],ctx['text'],ctx['manager'],ctx['group'],ctx['horizon_days'],ctx['horizon'],ctx['ret'],ctx['rows'],ctx['active'],ctx['won'],ctx['lost'],ctx['pending'],ctx['expiry'],ctx['deadline_snoozed'],ctx['reminders_by'],ctx['latest'],ctx['snoozed'],ctx['follow'],ctx['sr'],ctx['manager_ids'],ctx['group_names'],ctx['sets'],ctx['show'])
  b='<h1>'+('Assigned work' if junior else 'Proposal dashboard')+'</h1><p class=muted>Oman time · '+E(now().strftime('%d %b %Y, %H:%M'))+' · '+E(u['role'])+' workspace</p>'
  cards=[('all','All proposals',len(rows)),('active','Active',len(active)),('followup','Due / upcoming',len(follow)),('expiring','Expiring bids',len(expiry)),('approval','Awaiting approval',len(pending)),('inactive','Inactive',sum(r['status']=='Inactive' for r in rows))]
  if junior:cards=[x for x in cards if x[0] not in ('approval','inactive')]
  if not junior:cards += [('won','Won · '+money(sum((economics(r,True)['net'] for r in won),Decimal(0))),len(won)),('lost','Lost',len(lost))]
  cards += [('snoozed','Snoozed reminders',len(sr))]
  if not junior:cards += [('manager','Manager workload',len(manager_ids))]
  for category,keys in [('Proposal status',('all','active','inactive','won','lost')),('Action required & team workload',('followup','expiring','approval','snoozed','manager'))]:
   b+='<div class=kpiheading>'+category+'</div><div class="kpis dashboard-kpis">'
   for k,label,value in sorted((x for x in cards if x[0] in keys),key=lambda x:keys.index(x[0])):
    label='Won' if k=='won' else label;sub='<small>'+E(money(sum((economics(r,True)['net'] for r in won),Decimal(0))))+'</small>' if k=='won' else '<small>Authorised managers</small>' if k=='manager' else ''
    b+=f'<a class="card {"selected" if mode==k else ""}" href="/?'+E(urlencode({**q,'filter':[k],'horizon':[str(horizon_days)],'q':[text],'manager':[manager],'group':[group]},doseq=True))+'"'+(' aria-current="page"' if mode==k else '')+'>'+E(label)+'<b>'+str(value)+'</b>'+sub+'</a>'
   b+='</div>'
  b+='<div class=panel id=reportSection><div class=sectiontitle><h2>'+E(names[mode])+'</h2><span class=muted>'+('View assigned manager portfolio' if mode=='manager' else 'Select a proposal for full details')+'</span></div><form class=filterbar><input type=hidden name=filter value="'+E(mode)+'">'+ffield('q',text,'search','Search client, group, reference, service')+ffield('horizon',str(horizon_days),'number','Upcoming window (days)')
  if not junior:b+=choice('manager',[('', 'All assigned managers')]+[(x,user_name(c,x)) for x in manager_ids],manager,'Select manager')
  b+=choice('group',[('', 'All groups'),('__independent__','Independent / no group')]+[(x,x) for x in group_names],group,'Client group')
  b+=self.advanced_controls(c,u,q)
  b+='<button>Apply filters</button><a href="/?filter='+mode+'">Reset</a></form>'
  if mode=='manager':
   portfolio=self.dashboard_context(c,u,{**q,'manager':['']})['rows'] if manager else rows
   b+='<div class=kpis>'
   for manager_id in manager_ids:
    assigned=[r for r in portfolio if r['manager']==manager_id]
    open_rows=[r for r in assigned if r['status'] not in TERMINAL]
    overdue=sum(bool(r['deadline'] and r['deadline']<today() and not r['sent'] and r['status']!='On hold') for r in open_rows)
    href='/?'+urlencode({**q,'filter':['manager'],'manager':[str(manager_id)],'group':[group],'q':[text],'horizon':[str(horizon_days)]},doseq=True)
    chosen=str(manager_id)==manager
    b+=f'<a class="card {"selected" if chosen else ""}" href="{E(href)}"'+(' aria-current="true"' if chosen else '')+f'>{E(user_name(c,manager_id))}<b>{len(open_rows)} active</b><small>{len(assigned)} total assigned · {overdue} overdue bids</small></a>'
   b+='</div>'
  b+='<p class=muted>'+str(len(show))+' proposal(s) · '+E('Through '+horizon if mode in ('followup','expiring') else names[mode])+'</p><div class=tablewrap><table><thead><tr><th class=selectcol><input type=checkbox id=selectAll aria-label=Select-all></th><th>Reference / status</th><th>Group / Client / service</th><th>Partner / Manager</th><th>Deadline / next action</th><th>Last follow-up / owner</th>'+('' if junior else '<th>Fee · OMR equivalent</th>')+'<th>Actions</th></tr></thead><tbody>'
  dialogs=''
  for r in show:
   pid=r['id'];last=latest.get(pid)
   if last is None:
    x=c.execute('SELECT cm.*,u.name actor_name FROM comm cm LEFT JOIN users u ON u.id=cm.actor WHERE pid=? ORDER BY stamp DESC,id DESC LIMIT 1',(pid,)).fetchone();last=dict(x) if x else {}
   partner=user_name(c,r['partner']);mgr=user_name(c,r['manager']);owner=user_name(c,r['follow_owner'] or r['manager'] or r['partner']);notes=last.get('notes','No communication recorded');due=reminders_by.get(pid,[]);snoozed_items=snoozed.get(pid,[]);preview=f'{r["ref"]} · {r["status"]}\n{groupname(r)}\n{r["service"]} / {r["period"]}\nPartner: {partner} | Manager: {mgr}\nReceived: {r["received"]} | Sent: {r["sent"] or "Not sent"}\nBid deadline: {r["deadline"] or "Not set"}\nFollow-up owner: {owner}\nLast follow-up: {display_date(last.get("stamp"))} · {last.get("actor_name", "—")}\n{notes}\nRequirement: {r["tender"] or "—"}';section='commercial' if not junior and r['status'] in ('Received','Drafting') else 'activity';ref='/edit?'+urlencode({'id':pid,'section':section,'back':ret});b+=f'<tr><td class=selectcol><input type=checkbox class=recordSelect value={pid} aria-label=Select-proposal></td><td><a data-preview="{E(preview)}" href="{ref}"><b>{E(r["ref"])}</b></a><small>R{r["rev"]}</small>{status_badge(r["status"])}</td><td><b>{E(groupname(r))}</b><small>{E(r["service"])} · {E(r["period"])}</small></td><td>{E(partner)}<small>Manager: {E(mgr)}</small></td><td>'
   if r['deadline']:
    reason='Submitted '+r['sent'] if r['sent'] else ('Overdue · ' if r['deadline']<today() else 'Due in '+str((date.fromisoformat(r['deadline'])-now().date()).days)+' day(s) · ')+'Submission not recorded';cls='red' if r['deadline']<today() and not r['sent'] else 'amber' if r['deadline']<=horizon and not r['sent'] else 'green';b+=f'<span class="badge {cls}">{E(r["deadline"])}</span><small>{E(reason)}</small>'
   else:b+='No bid deadline'
   if not junior and ((r in expiry and mode in ('expiring','active')) or (mode=='snoozed' and r in deadline_snoozed)):
    b+=('<small>Snoozed to '+E(display_date(r['deadline_snooze']))+'</small>' if r in deadline_snoozed else '')+self.form('/deadline_alert',ident(pid)+'<input type=hidden name=return value="'+E(ret)+'"><div class=rowactions><button class=secondary name=action value=done>Dismiss alert</button><button class=secondary name=action value=day>Snooze 1 day</button></div><details><summary>More bid alert options</summary><div class=rowactions><button name=action value=15min>15 min</button><button name=action value=hour>1 hour</button><button name=action value=two_days>2 days</button></div>'+ffield('until','','datetime-local','Custom date & time')+'<button name=action value=custom>Apply custom snooze</button></details>')
   if r['sent'] and r['status'] in ('Sent','Under negotiation') and not r['exempt'] and not r['inactive_request']:
    threshold=(date.fromisoformat(r['sent'] if r['rev'] else r['first_sent'] or r['sent'])+timedelta(days=(r['revision_inactivity'] if r['rev'] else r['original_inactivity'])+r['paused'])).isoformat()
    if threshold<=(now().date()+timedelta(days=5)).isoformat():b+='<small class=badge amber>Auto-inactivity warning: '+E(threshold)+'</small>'
   for item in (snoozed_items if mode=='snoozed' else due):
    due_label='Due '+item['due']+' · Snoozed to '+display_date(item['snoozed_until']) if mode=='snoozed' else ('Overdue ' if item['due']<today() else 'Due ')+item['due'];b+='<p><span class="badge '+('red' if item['due']<today() and mode!='snoozed' else 'amber')+'">'+E(due_label)+'</span><small>'+E(item['source'])+'</small></p>'
    if not junior:
     b+=self.form('/reminder',ident(item['id'])+'<input type=hidden name=return value="'+E(ret)+'"><div class=rowactions><button class=secondary name=action value=done>Dismiss</button><button class=secondary name=action value=day>Snooze 1 day</button></div><details><summary>More snooze options</summary><div class=rowactions><button name=action value=15min>15 min</button><button name=action value=hour>1 hour</button><button name=action value=two_days>2 days</button></div>'+ffield('until','','datetime-local','Custom date & time (Oman)')+'<button name=action value=custom>Apply custom snooze</button></details>')
   b+='</td><td><b>'+E(owner)+'</b><small>'+E(display_date(last.get('stamp')))+' · '+E(last.get('actor_name','—'))+'</small>'+E(notes[:230])+('</td>' if len(notes)<=230 else '…</td>')
   if not junior:
    ec=economics(r,r['status']=='Won');b+='<td>'+E(money(ec['net']) if r['fee'] or r['status']=='Won' else 'Not set')+'<small>'+E('Quote '+money(r['fee'],r['currency']) if r['fee'] else 'Intake only')+'</small></td>'
   b+=f'<td><div class=rowactions><a class=button href="{ref}">Open</a><a class="button secondary" href="#" data-open-dialog="comm{pid}">+ Follow-up</a>'+(' <a class="button secondary" href="#" data-open-dialog="amend'+str(pid)+'">Amend last</a>' if last and (not junior or last.get('actor')==u['id']) else '')+'</div>'+self.inactive_controls(u,r,ret)+'</td></tr>'
   dialogs+=f'<dialog id=comm{pid}><div class=sectiontitle><h2>{E(r["ref"])} · Follow-up</h2><button class=secondary onclick="this.closest(\'dialog\').close()">Close</button></div><p>{E(groupname(r))}</p>'+self.form('/comm',ident(pid)+'<input type=hidden name=return value="'+E(ret)+'">'+self.comm_fields(c,u,r)+'<button>Save follow-up</button>')+'</dialog>'
   if last and (not junior or last.get('actor')==u['id']):dialogs+=f'<dialog id=amend{pid}><h2>Amend latest follow-up</h2><button class=secondary onclick="this.closest(\'dialog\').close()">Close</button>'+self.form('/comm_edit',ident(pid)+f'<input type=hidden name=comm_id value={last["id"]}><input type=hidden name=return value="{E(ret)}">'+self.comm_fields(c,u,r,last)+'<button>Save correction</button>')+'</dialog>'
  b+='</tbody></table></div>'+('' if show else '<p class=muted>No records match this view.</p>')+'</div>'+dialogs
  return b
 def save_stage(self,c,u,f):
  uid=u['id'];admin=u['role']=='Administrator';pid=int(f['id']);old=dict(allowed(c,u,pid)) if pid else None;stage=f.get('stage');note=f.get('change_note','').strip();p={}
  if old:
   self.ensure_available(c,pid);lock=c.execute('SELECT * FROM locks WHERE pid=?',(pid,)).fetchone()
   if int(f['version'])!=old['version']:raise ValueError('This proposal has changed since you opened it. Reopen it and review the latest version before saving.')
   c.execute('INSERT OR REPLACE INTO locks VALUES(?,?,?)',(pid,self.token,time.time()+900))
  elif stage!='intake':raise ValueError('Save intake first')
  def validdate(k,required=False):
   x=f.get(k,'').strip()
   if x:date.fromisoformat(x)
   elif required:raise ValueError(k.replace('_',' ').title()+' is required')
   return x
  def number(k,blank=False):
   x=f.get(k,'').strip();return '' if blank and not x else format(D(x),'f')
  def attachment(category,rev):
   if not f.get('payload'):
    if f.get('original'):raise ValueError('File is not ready; select it again')
    return
   raw=base64.b64decode(f['payload'],validate=True);original=Path(f.get('original','').replace(chr(92),'/')).name;ext=Path(original).suffix.lower()
   if not raw or len(raw)>5*1024*1024 or ext not in ('.pdf','.docx','.xlsx','.txt','.png','.jpg','.jpeg','.csv','.eml'):raise ValueError('Unsupported attachment or size (5 MB maximum)')
   ref=c.execute('SELECT ref FROM proposals WHERE id=?',(pid,)).fetchone()[0];stored=ref+'-R'+str(rev)+'-'+today()+'-'+secrets.token_hex(6)+ext;folder=ROOT/'documents';folder.mkdir(exist_ok=True);(folder/stored).write_bytes(raw);insert(c,'documents',dict(pid=pid,rev=rev,category=category,original=original,stored=stored,actor=uid,stamp=now().isoformat()));event(c,pid,uid,'Document uploaded',original+' · '+category)
  if stage=='intake':
   for k in ('client','partner','manager'):
    value=f.get(k,'');p[k]=int(value) if value else None
   cl=c.execute('SELECT * FROM clients WHERE id=?',(p['client'],)).fetchone()
   if not cl or (cl['inactive'] and (not old or old['client']!=p['client'])):raise ValueError('Choose an active client')
   if old and not admin and (p['partner']!=old['partner'] or p['manager']!=old['manager']):raise ValueError('Only administrator may reassign the engagement team')
   if not admin and uid not in (p['partner'],p['manager']):raise ValueError('Assign yourself as partner or manager')
   for k,role in [('partner','Partner'),('manager','Manager')]:
    if p[k] and not c.execute('SELECT 1 FROM users WHERE id=? AND role=? AND active=1',(p[k],role)).fetchone():raise ValueError('Choose an active '+role.lower())
   if not(p['partner'] or p['manager']):raise ValueError('At least one active partner or manager is required')
   for k in ('service','tender','notes'):p[k]=f.get(k,'').strip()
   required_period=p['service'].casefold() in ('audit','tax');p['period_from']=validdate('period_from',required_period);p['period_to']=validdate('period_to',required_period);p['engagement_nature']=f.get('engagement_nature','One-time');
   if bool(p['period_from'])!=bool(p['period_to']) or (p['period_from'] and p['period_from']>p['period_to']):raise ValueError('Enter a valid service period from/to range')
   if p['engagement_nature'] not in ('Recurring','One-time'):raise ValueError('Invalid engagement nature')
   p['period']=' to '.join(x for x in (p['period_from'],p['period_to']) if x)
   if not p['service']:raise ValueError('Select a service')
   if p['service'].casefold() in ('audit','tax') and not p['period']:raise ValueError('Service period is required for audit and tax')
   for k in ('received','deadline','decision'):p[k]=validdate(k,k=='received')
   raw=f.get('cadence',old['cadence'] if old else '3,7,14');parts=[int(x.strip()) for x in raw.split(',') if x.strip()];
   if not parts or len(parts)>20 or any(x<0 or x>3650 for x in parts):raise ValueError('Enter 1–20 reminder offsets, between 0 and 3650 days')
   p['cadence']=','.join(str(x) for x in sorted(set(parts)))
   for k,default in [('original_inactivity',35),('revision_inactivity',15)]:
    n=int(f.get(k,old[k] if old else default));
    if not 1<=n<=3650:raise ValueError('Inactivity threshold must be between 1 and 3650 days')
    p[k]=n
   if old and p['deadline']!=old['deadline']:p.update(deadline_snooze='',deadline_dismissed=0)
   if f.get('kyc'):
    kyc=f['kyc'];kd=validdate('kyc_date',kyc=='Yes')
    if kyc not in ('Pending','Yes','No'):raise ValueError('Invalid KYC status')
    c.execute('UPDATE clients SET kyc=?,kyc_date=? WHERE id=?',(kyc,kd if kyc=='Yes' else '',p['client']));log(c,uid,'KYC update',{'client':p['client'],'status':kyc,'date':kd})
   if not old:
    prefix=f'AICA-{now().year}-';seq=max([int(r[0].split('-')[-1]) for r in c.execute('SELECT ref FROM proposals WHERE ref LIKE ?',(prefix+'%',))]+[0])+1;p.update(ref=prefix+f'{seq:03}',status='Received',sent='',first_sent='',fee='',discount='0',currency='OMR',rate='1',cost='',payout='',payout_currency='OMR',payout_rate='1',reimb_type='None',reimb='0',vat='5',final_fee='',competitor='',winning='',reason='');pid=insert(c,'proposals',p);event(c,pid,uid,'Intake','Request registered: '+p['tender']+' '+p['notes'],p['received']);log(c,uid,'create proposal',p)
    if f.get('initial_tender'):
     due=validdate('initial_tender_due');amount=number('initial_bond_amount',True)
     if f['initial_tender']=='Bid bond' and (not amount or D(amount)<=0):raise ValueError('Positive bid bond amount required')
     insert(c,'tender_items',dict(pid=pid,label=f['initial_tender'],due=due,owner=user_name(c,p['manager'] or p['partner']),amount=amount,currency='OMR'));event(c,pid,uid,'Tender requirement added',f['initial_tender'])
    attachment('RFP',0);return pid
   if old['partner']!=p['partner'] or old['manager']!=p['manager']:
    event(c,pid,uid,'Ownership change',f"Partner {user_name(c,old['partner'])} → {user_name(c,p['partner'])}; manager {user_name(c,old['manager'])} → {user_name(c,p['manager'])}")
    if old['follow_owner'] not in (p['partner'],p['manager'],old['assistant']):p['follow_owner']=p['manager'] or p['partner']
   event(c,pid,uid,'Intake updated','Client / service / RFP details updated')
  elif stage=='commercial':
   if old['sent'] or old['status'] in TERMINAL:raise ValueError('Submitted or closed quotation cannot be overwritten; use revision or reactivate first')
   for k in ('fee','cost','payout','discount','reimb','vat'):p[k]=number(k,True)
   for k in ('rate','payout_rate'):p[k]=number(k,True)
   for k in ('currency','payout_currency','reimb_type'):p[k]=f.get(k,'')
   currencies=('OMR','USD','EUR','GBP','INR','AED','SAR','BHD','QAR','KWD')
   if p['currency'] not in currencies or p['payout_currency'] not in currencies or p['reimb_type'] not in ('None','Fixed','Percentage','At actuals'):raise ValueError('Invalid currency or reimbursement basis')
   if p['currency']=='OMR':p['rate']='1'
   if p['payout_currency']=='OMR':p['payout_rate']='1'
   if any(p[k] and D(p[k])<=0 for k in ('rate','payout_rate')):raise ValueError('Exchange rates must be positive when entered')
   if D(p['vat'])>100:raise ValueError('VAT must be between 0 and 100%')
   economics({**old,**p})
   p['status']='Drafting' if old['status']=='Received' else old['status'];event(c,pid,uid,'Commercial draft','Draft quotation and budget saved')
  elif stage in ('submit','revision'):
   if old['status'] in TERMINAL or old['status']=='On hold' or old['inactive_request']:raise ValueError('Resolve hold, inactivity request or closure before submitting')
   sent=validdate('sent',True)
   if sent<old['received'] or sent>today():raise ValueError('Actual submission date must be between receipt and today')
   if stage=='submit':
    if old['sent']:raise ValueError('Original submission already recorded; use revision')
    if not old['fee']:raise ValueError('Save the commercial fee first (zero is allowed if explicitly entered)')
    p.update(sent=sent,first_sent=sent,status='Sent',rev=0)
   else:
    if not old['sent'] or not note:raise ValueError('Original submission and revision reason are required')
    if sent<old['sent']:raise ValueError('Revision date cannot precede last submission')
    p.update(sent=sent,rev=old['rev']+1,status='Under negotiation',paused=0,exempt=0,fee=number('fee',True),discount=number('discount'),vat=number('vat'))
    if not p['fee'] or D(p['vat'])>100:raise ValueError('Revised fee and valid VAT rate are required')
   economics({**old,**p});event(c,pid,uid,'Submitted' if stage=='submit' else 'Revision',('R'+str(p['rev'])+' · '+note).strip(),sent+'T'+now().strftime('%H:%M:%S%z'))
  elif stage=='outcome':
   status=f.get('status','')
   if status not in STAT or (status=='Inactive' and old['status']!='Inactive'):raise ValueError('Use inactivity approval workflow')
   if old['inactive_request'] and status!=old['status']:raise ValueError('Resolve pending inactivity request first')
   if status in ('Sent','Under negotiation','Won','Lost') and not old['sent']:raise ValueError('Record submission before setting this status')
   p.update(status=status,final_fee=number('final_fee',True),competitor=f.get('competitor',''),winning=number('winning',True),reason=f.get('reason','').strip(),decision=validdate('decision'))
   if status=='Lost' and not p['reason']:raise ValueError('Reason for loss is required')
   if status=='Won' and not p['final_fee']:raise ValueError('Final agreed fee is required on Won')
   if status=='Won':economics({**old,**p},True)
   if old['status']=='Inactive' and status not in TERMINAL:
    if not note:raise ValueError('Reactivation requires a reason')
    p['exempt']=1
   if status=='On hold' and old['status']!='On hold':p['hold_since']=today()
   if old['status']=='On hold' and status!='On hold' and old['hold_since']:
    days=(now().date()-date.fromisoformat(old['hold_since'])).days;p['paused']=old['paused']+days;p['hold_since']='';c.execute('UPDATE reminders SET due=date(due,?) WHERE pid=? AND rev=?',(f'+{days} days',pid,old['rev']))
   event(c,pid,uid,'Decision',old['status']+' → '+status+' · '+note+' '+p['reason'])
  else:raise ValueError('Invalid workflow stage')
  p['version']=old['version']+1;c.execute('UPDATE proposals SET '+','.join(k+'=?' for k in p)+' WHERE id=?',list(p.values())+[pid]);log(c,uid,stage,{'before':old,'after':p,'note':note})
  if stage in ('submit','revision'):
   if stage=='revision':intel_save(c,pid,p['rev'],uid,f)
   revision(c,pid,p['rev'],uid);reminders(c,pid,p['rev'],p['sent']);attachment('Proposal',p['rev'])
  return pid

 def navigation(self,u,path,q):
  from urllib.parse import urlencode
  junior=u['role']=='User';admin=u['role']=='Administrator'
  nav='<nav class=topnav><a href="/">'+('Assigned work' if junior else 'Dashboard')+'</a>'
  if not junior:nav+='<a href="/new">+ New proposal</a><a href="/clients">Client master</a><a href="/reports">Reports</a>'
  if admin:nav+='<a href="/admin">Administration</a>'
  nav+='<span class=identity>'+E(u['name'])+' · '+E(u['role'])+'</span>'+self.form('/logout','<button class=secondary>Sign out</button>')
  formal=not junior and path in ('/','/reports');args={k:v for k,v in q.items() if k in ('filter','q','manager','group','horizon')+REGISTER_FILTERS};args.setdefault('filter',['all' if path=='/reports' else 'active'])
  nav+='<details class=exportmenu data-no-capture><summary class=button>↓ Export ▾</summary><div class=exportpop>'
  if formal:
   nav+='<label>Export scope<select id=exportScope data-no-search><option value=filtered>Current filtered records</option>'+('<option value=selected>Selected rows only</option>' if path=='/' else '')+'<option value=all>All authorised records</option></select></label>'
   for route,label in [('/xlsx','Excel (.xlsx)'),('/pdf','PDF (.pdf)'),('/export','CSV (.csv)')]:nav+='<a class=exportlink href="'+E(route+'?'+urlencode(args,doseq=True))+'">'+label+'</a>'
  nav+='<label class=capture-controls><input type=checkbox id=maskCapture> Mask financial columns / fields</label><button type=button class=secondary data-capture=visible>Capture visible screen (PNG)</button><button type=button class=secondary data-capture=section>Capture full section (PNG)</button><button type=button class=secondary data-capture=copy>Copy screenshot to clipboard</button><button type=button class=secondary onclick="window.print()">Print current view</button></div></details></nav>'
  if path in ('/clients','/reports','/admin'):nav+='<div class=backbar><button type=button class=backbutton data-back>← Go Back</button></div>'
  if not junior and path in ('/new','/edit','/clients'):
   nav+=self.inline_master_dialogs(path)
  return nav+('<p class=requiredhint><span class=req>*</span> Required fields · Additional fields become mandatory at relevant stages.</p>' if path in ('/new','/edit','/clients','/admin') else '')
 def inline_master_dialogs(self,path):
  with db() as c:groups=[('', 'Independent / no group')]+[(g['id'],g['name']) for g in c.execute('SELECT * FROM groups ORDER BY name')]
  close='<button type=button class=secondary onclick="this.closest(&quot;dialog&quot;).close()">Close</button>'
  group='<dialog id=inlineGroup><h2>Add group</h2>'+close+self.form('/group','<input type=hidden name=inline value=1>'+ffield('name',label='Group legal name',required=True)+'<p class=inline-error aria-live=polite></p><button type=submit>Create group</button>')+'</dialog>'
  client='<dialog id=inlineClient><h2>Add client without leaving intake</h2>'+close+self.form('/client','<input type=hidden name=inline value=1>'+grid(ffield('name',label='Company legal name',required=True),choice('group_id',groups,label='Group'),ffield('contact',label='Contact person'),ffield('email',label='Email'),ffield('mobile',label='Mobile (+968)'),ffield('landline',label='Landline (+968)'))+ffield('duplicate_reason',label='Reason to create a separate legal entity (if similar)')+'<p class=inline-error aria-live=polite></p><button type=submit>Create client</button>')+'</dialog>'
  return group+(client if path in ('/new','/edit') else '')
 def json_response(self,body,status=200):
  self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.end_headers();self.wfile.write(json.dumps(body).encode())
 def global_ticker(self):
  from urllib.parse import urlencode
  with db() as c:
   u=self.current_user;ctx=self.dashboard_context(c,u,{});items=[];by={r['id']:r for r in ctx['active']}
   for r in ctx['pending']:
    if u['role']!='User':items.append((r,'blue','Approval pending'))
   for r in ctx['expiry']:items.append((r,'red' if r['deadline']<today() else 'amber','Bid due '+r['deadline']))
   for pid,rs in ctx['reminders_by'].items():
    r=by[pid];due=min(x['due'] for x in rs);items.append((r,'red' if due<today() else 'green',('Overdue ' if due<today() else 'Follow-up ')+due))
   for r in ctx['active']:
    if r['sent'] and r['status'] in ('Sent','Under negotiation') and not r['exempt'] and not r['inactive_request']:
     threshold=(date.fromisoformat(r['sent'] if r['rev'] else r['first_sent'] or r['sent'])+timedelta(days=(r['revision_inactivity'] if r['rev'] else r['original_inactivity'])+r['paused'])).isoformat()
     if threshold<=(now().date()+timedelta(days=5)).isoformat():items.append((r,'amber','Inactivity warning '+threshold))
   items.sort(key=lambda x:{'red':0,'amber':1,'blue':2,'green':3}[x[1]])
   current=self.return_path({'return':self.path},'/');
   if self.path=='/ticker':
    previous=urlsplit(self.headers.get('Referer',''));current=self.return_path({'return':previous.path+('?' +previous.query if previous.query else '')},'/')
   links=[]
   for r,color,label in items:
    href='/edit?'+urlencode({'id':r['id'],'section':'activity','back':current});links.append(f'<a data-drill href="{E(href)}"><span class="ticker-dot {color}"></span>{E(label)} · {E(r["ref"])} · {E(groupname(r))}</a>')
   ticker=' <span class=separator>◆</span> '.join(links) or 'No urgent items in your portfolio'
   return '<footer class=ticker data-user="'+E(u['name'])+'"><strong>LIVE ALERTS</strong><div class=ticker-window><span class=ticker-track>'+ticker+'</span></div><div class=speedcontrol data-no-capture><label for=tickerSpeed>Slow <input type=range id=tickerSpeed min=10 max=100 value=22 step=1 aria-label="Ticker speed"> Fast</label><button type=button id=tickerPause aria-pressed=false title="Pause ticker">Ⅱ</button></div></footer>'
 def report(self,c,u,path,q,nav):
  if u['role']=='User':raise ValueError('Financial reports are restricted')
  scope_mode=q.get('scope',['filtered'])[0];q=dict(q);q.setdefault('filter',['all'])
  ctx=self.dashboard_context(c,u,{} if scope_mode=='all' else q);rows=ctx['rows'] if scope_mode=='all' else ctx['show']
  if scope_mode=='selected':
   ids={int(x) for x in q.get('ids',[''])[0].split(',') if x.isdigit()};rows=[r for r in rows if r['id'] in ids]
  if scope_mode not in ('filtered','all','selected'):raise ValueError('Invalid export scope')
  rows=sorted(rows,key=lambda r:(r['client_group'],r['client_name'],r['service'],r['period'],r['ref']))
  title='Proposal register – '+('All authorised records' if scope_mode=='all' else ctx['names'][ctx['mode']]);filters='Scope: '+scope_mode+' | Group: '+(ctx['group'] or 'All')+' | Manager: '+(user_name(c,ctx['manager']) if ctx['manager'] else 'All')+' | Search: '+(ctx['text'] or 'None')+' | Horizon: '+str(ctx['horizon_days'])+' days'
  filters+=' | Advanced: '+', '.join(k+'='+', '.join(v) for k,v in q.items() if k in REGISTER_FILTERS and k not in ('cols','columns_set')) if scope_mode!='all' else ''
  metadata=[title,'Unmesh Bhome, Chartered Accountants','Generated '+now().strftime('%Y-%m-%d %H:%M:%S %z')+' by '+u['name']+' ('+u['role']+')',filters]
  headers=['Reference','Group','Client','Service / period','Status','Partner','Manager','Follow-up owner','Bid deadline','Follow-up due','Snoozed until','Last interaction','Last comment','Currency','Fee (OMR)','NFR (OMR)','Margin (%)','Competitor','Gap (OMR)','Gap (%)'];data=[]
  for r in rows:
   ec=economics(r,r['status']=='Won');gap=ec['net']-D(r['winning']) if r['winning'] and ec['net'] is not None else None;has_fee=bool(r['fee'] or r['status']=='Won');last=c.execute('SELECT * FROM comm WHERE pid=? ORDER BY stamp DESC,id DESC LIMIT 1',(r['id'],)).fetchone();rs=c.execute('SELECT * FROM reminders WHERE pid=? AND rev=? AND done=0 ORDER BY due',(r['id'],r['rev'])).fetchall() if r['status'] not in TERMINAL else []
   due=', '.join(x['due'] for x in rs);snooze=', '.join(display_date(x['snoozed_until']) for x in rs if x['snoozed_until'] and x['snoozed_until']>now().isoformat());snooze+=(' | Bid: '+display_date(r['deadline_snooze'])) if r['deadline_snooze'] and r['deadline_snooze']>now().isoformat() else ''
   data.append([r['ref'],r['client_group'],r['client_name'],r['service']+' / '+r['period'],r['status'],user_name(c,r['partner']),user_name(c,r['manager']),user_name(c,r['follow_owner'] or r['manager'] or r['partner']),r['deadline'],due,snooze,display_date(last['stamp']) if last else '',last['notes'] if last else '',r['currency'],float(ec['net']) if has_fee and ec['net'] is not None else None,float(ec['nfr']) if has_fee and ec['nfr'] is not None else None,float(ec['margin']) if has_fee and ec['margin'] is not None else None,r['competitor'],float(gap) if gap is not None else None,float(gap/D(r['winning'])*100) if gap is not None and D(r['winning']) else None])
  def display(x,i):
   if x is None:return '—'
   if i in (14,15,18):return 'OMR '+f'{x:,.3f}'
   if i in (16,19):return f'{x:,.2f}%'
   return str(x)
  def safe_cell(x):return "'"+x if isinstance(x,str) and x.startswith(('=','+','-','@','\t','\r')) else x
  # Additional register columns; preserve original 20 column order for existing exports.
  extra=['Received','Original submission','Latest submission','Expected decision','Service description / scope','Notes','Junior user','Engagement nature','Service period from','Service period to','KYC status','KYC date','Gross fee (OMR)','Discount (OMR)','Final agreed fee (OMR)','Budgeted cost (OMR)','Payout (OMR)','Reimbursement (OMR)','VAT (OMR)','Contribution (OMR)','Recovery (%)','Revision count','Competitor intelligence','Competitor quotations (OMR)','Loss / closure reason','Tender requirements','Created / first event','Last modified / event']
  headers+=extra
  for row,r in zip(data,rows):
   ec=economics(r);cl=c.execute('SELECT kyc,kyc_date FROM clients WHERE id=?',(r['client'],)).fetchone();intel=intelligence(c,r['id']);events=c.execute('SELECT stamp,actor FROM events WHERE pid=? ORDER BY id',(r['id'],)).fetchall();tenders=c.execute('SELECT label,done FROM tender_items WHERE pid=?',(r['id'],)).fetchall()
   def amount(x):return float(x) if x is not None else None
   def converted(k,rate='rate'):return amount(D(r[k])*D(r[rate])) if r[k] not in ('',None) and r[rate] else None
   row.extend([r['received'],r['first_sent'],r['sent'],r['decision'],r['tender'],r['notes'],user_name(c,r['assistant']),r['engagement_nature'],r['period_from'],r['period_to'],cl['kyc'],cl['kyc_date'],converted('fee'),converted('discount'),converted('final_fee'),converted('cost') if False else amount(D(r['cost'])) if r['cost'] else None,converted('payout','payout_rate'),amount(ec['reimbursement']) if r['fee'] else None,amount(ec['vat']) if r['fee'] else None,amount(ec['contribution']) if r['fee'] else None,amount(ec['recovery']) if r['fee'] else None,r['rev'],'; '.join(x['name']+' R'+str(x['rev'])+' '+x['received']+' '+x['reliability']+' '+x['source']+' '+x['notes'] for x in intel),'; '.join(x['name']+': '+money(intel_amount(x)) for x in intel),r['reason'],'; '.join(x['label']+(' (complete)' if x['done'] else ' (open)') for x in tenders),display_date(events[0]['stamp'])+' · '+user_name(c,events[0]['actor']) if events else '',display_date(events[-1]['stamp'])+' · '+user_name(c,events[-1]['actor']) if events else ''])
  allheaders=headers[:];keys=[str(i) for i in range(len(headers))];selected=q.get('cols',[]) if q.get('columns_set') else keys[:20];indices=list(dict.fromkeys(int(x) for x in selected if x.isdigit() and int(x)<len(headers))) or [0]
  sort=q.get('sort',[''])[0];direction=q.get('direction',['asc'])[0];si=int(sort) if sort.isdigit() and int(sort)<len(headers) else None
  if si is not None:data.sort(key=lambda r:(r[si] is None,str(r[si]).casefold() if not isinstance(r[si],(int,float)) else r[si]),reverse=direction=='desc')
  headers=[allheaders[i] for i in indices];data=[[row[i] for i in indices] for row in data]
  def display(x,i):
   if x is None:return '—'
   h=headers[i]
   if h.endswith('(OMR)') and isinstance(x,(int,float)):return 'OMR '+f'{x:,.3f}'
   if h.endswith('(%)') and isinstance(x,(int,float)):return f'{x:,.2f}%'
   return str(x)
  if path=='/reports':
   val=lambda k:q.get(k,[''])[0]
   def multi(k,label,opts):return '<details class=filtermulti '+('open' if q.get(k) else '')+'><summary>'+E(label)+'</summary>'+''.join('<label><input type=checkbox name="'+k+'" value="'+E(v)+'" '+('checked' if str(v) in q.get(k,[]) else '')+'>'+E(n)+'</label>' for v,n in opts)+'</details>'
   fields=grid(ffield('global_keyword',val('global_keyword'),'search','Search all details / comments'),ffield('competitor_keyword',val('competitor_keyword'),'search','Competitor intelligence keyword'),ffield('period_from_filter',val('period_from_filter'),'date','Engagement period from'),ffield('period_to_filter',val('period_to_filter'),'date','Engagement period to'),ffield('tender_filter',val('tender_filter'),'search','Tender requirement keyword'))
   fields+=grid(*(ffield(k+'_'+bound,val(k+'_'+bound),label=label+' '+bound+' ('+unit+')') for k,label,unit in [('fee','Net quoted fee','OMR'),('final','Final fee','OMR'),('discount','Discount','OMR'),('nfr','NFR','OMR'),('margin','Margin','%'),('recovery','Recovery','%'),('competitor','Competitor fee','OMR')] for bound in ('min','max')))
   fields+=grid(multi('competitor_filter','Competitors',[(x[0],x[0]) for x in c.execute('SELECT name FROM competitors ORDER BY name')]),multi('partner_filter','Partners',[(x['id'],x['name']) for x in c.execute("SELECT id,name FROM users WHERE role='Partner'")]),multi('assistant_filter','Junior users',[(x['id'],x['name']) for x in c.execute("SELECT id,name FROM users WHERE role='User'")]),multi('kyc_filter','KYC',[(x,x) for x in ('Yes','No','Pending')]),multi('nature_filter','Engagement nature',[(x,x) for x in ('Recurring','One-time')]),multi('currency_filter','Currency',[(x,x) for x in ('OMR','USD','EUR','GBP','INR','AED','SAR','BHD','QAR','KWD')]),multi('revision_filter','Revision status',[(x,x) for x in ('Original','Revised')]))
   columns='<details class=advancedFilters><summary>⚙ Customise columns ('+str(len(indices))+' visible)</summary><p>Select fields to display and export. Column order follows the register order.</p><button type=button onclick="document.querySelectorAll(&quot;[name=cols]&quot;).forEach(x=>x.checked=true)">Select all</button> <button type=button onclick="document.querySelectorAll(&quot;[name=cols]&quot;).forEach(x=>x.checked=false)">Clear columns</button><div class=grid>'+''.join('<label><input type=checkbox name=cols value='+str(i)+(' checked' if i in indices else '')+'> '+E(h)+'</label>' for i,h in enumerate(allheaders))+'</div></details>'
   controls='<form method=get action=/reports id=registerFilters><input type=hidden name=columns_set value=1><input type=hidden name=filter value="'+E(ctx['mode'])+'">'+grid(ffield('q',val('q'),'search','Client / group / reference search'),choice('manager',[('', 'All managers')]+[(x,user_name(c,x)) for x in ctx['manager_ids']],val('manager'),'Manager'),choice('filter_preset',[('', 'Custom'),('today','Today'),('mtd','Month to date'),('ytd','Year to date'),('lastyear','Last year')],'','Quick date range'))+self.advanced_controls(c,u,q)+'<details class=advancedFilters open><summary>Commercial, competitor and additional filters</summary>'+fields+'</details>'+columns+grid(choice('sort',[('', 'Default')]+[(str(i),h) for i,h in enumerate(allheaders)],sort,'Sort by'),choice('direction',[('asc','Ascending'),('desc','Descending')],direction,'Sort direction'))+'<div class=rowactions><button>Apply filters &amp; columns</button><a href=/reports>Clear all</a><button type=button id=saveRegisterView>Save personal view</button><button type=button id=loadRegisterView>Load personal view</button></div></form>'
   js="""<script>(()=>{const f=document.getElementById('registerFilters'),key='aica7-register-'+"""+json.dumps(u['name']).replace('<','\u003c')+""";document.getElementById('saveRegisterView').onclick=()=>{localStorage.setItem(key,new URLSearchParams(new FormData(f)).toString());alert('View saved on this browser')};document.getElementById('loadRegisterView').onclick=()=>{const v=localStorage.getItem(key);if(v)location.href='/reports?'+v;else alert('No saved view')};const p=f.elements.filter_preset;p.addEventListener('change',()=>{const d=new Date(),y=d.getFullYear(),m=String(d.getMonth()+1).padStart(2,'0'),t=y+'-'+m+'-'+String(d.getDate()).padStart(2,'0');const a=f.elements.date_from,b=f.elements.date_to;if(p.value==='today')a.value=b.value=t;if(p.value==='mtd'){a.value=y+'-'+m+'-01';b.value=t}if(p.value==='ytd'){a.value=y+'-01-01';b.value=t}if(p.value==='lastyear'){a.value=(y-1)+'-01-01';b.value=(y-1)+'-12-31'}})})();</script>"""
   return self.page(nav+'<div class=panel><h1>'+E(title)+'</h1>'+controls+'</div><div class=panel id=reportSection><h2>'+E(title)+' · '+str(len(data))+' matching proposals</h2><p>'+E(' | '.join(metadata[1:]))+'</p><div class=tablewrap><table><thead><tr>'+''.join('<th><a href="/reports?'+E(urlencode({**q,'sort':[str(i)],'direction':['desc' if sort==str(i) and direction=='asc' else 'asc']},doseq=True))+'">'+E(h)+'</a></th>' for i,h in zip(indices,headers))+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+E(display(x,i))+'</td>' for i,x in enumerate(row))+'</tr>' for row in data)+'</tbody></table></div></div>'+js)

  out=io.BytesIO();ext={'/xlsx':'xlsx','/pdf':'pdf','/export':'csv'}[path]
  if path=='/xlsx':
   from openpyxl import Workbook
   from openpyxl.styles import Font,PatternFill,Alignment
   from openpyxl.utils import get_column_letter
   w=Workbook();ws=w.active;ws.title='Proposal register'
   for line in metadata:ws.append([safe_cell(line)])
   ws.append(headers)
   for cell in ws[5]:cell.fill=PatternFill('solid',fgColor='07543B');cell.font=Font(color='FFFFFF',bold=True);cell.alignment=Alignment(wrap_text=True)
   for row in data:ws.append([safe_cell(x) for x in row])
   for row in ws.iter_rows(min_row=6):
    for i,h in enumerate(headers):
     if h.endswith('(OMR)') and isinstance(row[i].value,(int,float)):row[i].number_format='"OMR "#,##0.000;[Red]("OMR "#,##0.000)'
     if h.endswith('(%)'):row[i].number_format='0.00"%"'
   for i,h in enumerate(headers,1):ws.column_dimensions[get_column_letter(i)].width=45 if i in (4,13) else 22
   ws.freeze_panes='D6';ws.auto_filter.ref='A5:'+get_column_letter(len(headers))+str(ws.max_row);w.save(out);mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
  elif path=='/pdf':
   from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
   from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
   from reportlab.lib import colors
   from reportlab.lib.pagesizes import A3,landscape
   st=getSampleStyleSheet();small=ParagraphStyle('Small',parent=st['BodyText'],fontSize=6.5,leading=8,wordWrap='CJK');table=Table([[Paragraph(E(x),small) for x in headers]]+[[Paragraph(E(display(x,i)),small) for i,x in enumerate(row)] for row in data],repeatRows=1,colWidths=[(landscape(A3)[0]-55)/len(headers)]*len(headers));table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dcefe3')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f1f6f3')]),('GRID',(0,0),(-1,-1),.25,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP')]));SimpleDocTemplate(out,pagesize=landscape(A3),leftMargin=22,rightMargin=22,topMargin=22,bottomMargin=22).build([Paragraph(E(metadata[0]),st['Title'])]+[Paragraph(E(x),st['Normal']) for x in metadata[1:]]+[table]);mime='application/pdf'
  else:
   text=io.StringIO();w=csv.writer(text)
   for line in metadata:w.writerow([safe_cell(line)])
   w.writerow(headers)
   for row in data:w.writerow([safe_cell(x) for x in row])
   out.write(text.getvalue().encode('utf-8-sig'));mime='text/csv; charset=utf-8'
  self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Disposition','attachment; filename="proposal_'+ctx['mode']+'_'+today()+'.'+ext+'"');self.end_headers();self.wfile.write(out.getvalue())
 def page(self,body,status=200):
  head=HTML_HEAD;user=getattr(self,'current_user',None)
  if user:head=head.replace('<small id="accountHeader">Sign in</small>','<small>'+E(user['name'])+' · '+E(user['role'])+'</small>')
  self.send_response(status);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write((head+body+'</main>'+(self.global_ticker() if getattr(self,'current_user',None) else '')+HTML_FOOT).encode())
 def redirect(self,path,cookie=None):
  from urllib.parse import urlencode
  if path.startswith('/edit?') and '&back=' not in path:
   refer=urlsplit(self.headers.get('Referer','')); prev=parse_qs(refer.query).get('back',[''])[0]
   if prev:path+='&'+urlencode({'back':self.return_path({'return':prev},'/')})
  self.send_response(303);self.send_header('Location',path)
  if cookie:self.send_header('Set-Cookie',cookie)
  self.end_headers()
 def form(self,action,body): return f'<form method="post" action="{action}"><input type="hidden" name="csrf" value="{E(self.token)}">{body}</form>'
 def auth(self,c):
  self.token=next((x.strip()[6:] for x in self.headers.get('Cookie','').split(';') if x.strip().startswith('aica5=')),''); entry=sessions.get(self.token)
  return c.execute('SELECT * FROM users WHERE id=? AND active=1',(entry[0],)).fetchone() if entry and entry[1]>time.time() else None
 def do_GET(self):
  try:
   with db() as c:
    path=urlsplit(self.path).path;q=parse_qs(urlsplit(self.path).query)
    if path in ('/ui.js','/ui.css'):
     data=(EMBEDDED_JS if path.endswith('.js') else EMBEDDED_CSS).encode();self.send_response(200);self.send_header('Content-Type','text/javascript; charset=utf-8' if path.endswith('.js') else 'text/css; charset=utf-8');self.end_headers();self.wfile.write(data);return
    if path=='/favicon.ico':
     self.send_response(204);self.end_headers();return
    if path not in ('/','/new','/edit','/view','/clients','/admin','/reports','/xlsx','/pdf','/export','/download','/ticker'):
     self.send_error(404);return
    u=self.auth(c)
    if not u:return self.page('<h2>Sign in</h2><form method=post action=/login>'+ffield('name',label='Username',required=True)+ffield('password','','password','Password',True)+'<button>Sign in</button></form><p>Demonstration accounts: admin, partner, partner2, manager, manager2, user, user2. Password: AicaDemo!2026</p>')
    admin=u['role']=='Administrator';s,a=scope(u);junior=u['role']=='User';self.current_user=dict(u);self.current_path=path;self.current_query=q
    nav=self.navigation(u,path,q)
    if junior:
     if path not in ('/','/edit','/view','/ticker'):raise ValueError('Not authorized')
     if path=='/ticker':
      data=self.global_ticker().encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(data);return
     if path in ('/edit','/view'):return self.page(nav+self.proposal_screen(c,u,path,q))
     c.execute('DELETE FROM locks WHERE token=?',(self.token,));c.commit();return self.page(nav+self.dashboard(c,u,q))
    if path=='/admin' and not admin:raise ValueError('Not authorized')
    if path=='/ticker':
     data=self.global_ticker().encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(data);return
    if path=='/clients':return self.page(nav+self.client_screen(c,u,q))
    if path=='/download':
     d=c.execute('SELECT * FROM documents WHERE id=?',(int(q['id'][0]),)).fetchone();allowed(c,u,d['pid']); data=(ROOT/'documents'/d['stored']).read_bytes();self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.send_header('Content-Disposition','attachment; filename="'+d['stored']+'"');self.end_headers();self.wfile.write(data);return
    if path in ('/reports','/xlsx','/pdf','/export'):
     return self.report(c,u,path,q,nav)
    if path=='/admin' and admin:
     b='<h2>Users</h2>'+self.form('/user',ffield('name',label='Username',required=True)+ffield('password','','password','Password (minimum 10 characters)',True)+choice('role',[(x,x) for x in ['Partner','Manager','Administrator','User']],label='Role',required=True)+'<button>Create user</button>')
     for r in c.execute('SELECT id,name,role,active FROM users'):b+=f'<p>{E(r["name"])} — {E(r["role"])} — {"Active" if r["active"] else "Inactive"} '+self.form('/toggle',f'<input type=hidden name=id value={r["id"]}><button>Toggle active</button>')+'</p>'
     b+='<p><a href=/clients>Manage clients, groups and contacts in Client Master</a></p>'
     return self.page(nav+b+self.form('/backup','<button>Database backup</button>')+'<h2>Snapshots</h2>'+''.join('<p>'+E(dict(r))+'</p>' for r in c.execute('SELECT * FROM snapshots ORDER BY day DESC')))
    if path in ('/new','/edit','/view'):return self.page(nav+self.proposal_screen(c,u,path,q))
    c.execute('DELETE FROM locks WHERE token=?',(self.token,));c.commit();return self.page(nav+self.dashboard(c,u,q))
  except Exception as e:self.page('<div class=alert><h2>Unable to complete this action</h2><p>'+E(e)+'</p><button onclick="history.back()">Go back and correct</button> <a href="/">Dashboard</a></div>',400)
 def do_POST(self):
  try:
   n=int(self.headers.get('Content-Length',0));
   if n>80000000:raise ValueError('Request too large')
   f={k:v[0] for k,v in parse_qs(self.rfile.read(n).decode(),keep_blank_values=True).items()};path=self.path
   with db() as c:
    if path=='/login':
     u=c.execute('SELECT * FROM users WHERE name=? AND active=1',(f.get('name'),)).fetchone()
     if not u or not check(f.get('password',''),u['pw']):raise ValueError('Invalid credentials')
     t=secrets.token_urlsafe(32);sessions[t]=(u['id'],time.time()+28800);return self.redirect('/',f'aica5={t}; HttpOnly; SameSite=Strict; Path=/')
    u=self.auth(c)
    if not u or not hmac.compare_digest(f.get('csrf',''),self.token):raise ValueError('Invalid session')
    self.current_user=dict(u);admin=u['role']=='Administrator';c.execute('BEGIN IMMEDIATE');uid=u['id']
    if u['role']=='User' and path not in ('/logout','/comm','/comm_edit','/release'):raise ValueError('Data entry role cannot perform this action')
    if path=='/renew_edit':
     pid=int(f['id']);p=allowed(c,u,pid);self.ensure_available(c,pid)
     if int(f['version'])!=p['version']:raise ValueError('Proposal changed; reopen before saving')
     c.execute('INSERT OR REPLACE INTO locks VALUES(?,?,?)',(pid,self.token,time.time()+900));c.commit();return self.json_response({'ok':True})
    if path=='/logout':c.execute('DELETE FROM locks WHERE token=?',(self.token,));sessions.pop(self.token,None)
    elif path=='/stage':
     pid=self.save_stage(c,u,f);c.commit();
     if f.get('back_after')=='1':
      c.execute('DELETE FROM locks WHERE pid=? AND token=?',(pid,self.token));c.commit();return self.redirect(self.return_path({'return':f.get('back','/')},'/'))
     stage=f['stage']
     created=stage=='intake' and f['id']=='0'
     section={'intake':'intake','commercial':'commercial','submit':'submission','outcome':'outcome'}.get(stage,'activity')
     if created:section='commercial'
     if stage=='commercial' and f.get('continue_to')=='submission':section='submission'
     if stage=='submit':section='activity'
     return self.redirect('/edit?'+urlencode(dict(id=pid,section=section,msg='Proposal created — Shift to Commercials' if created else 'Saved',back=self.return_path({'return':f.get('back','/')},'/'))))
    elif path=='/intel':
     pid=int(f['id']);p=allowed(c,u,pid);self.ensure_available(c,pid);intel_save(c,pid,p['rev'],uid,f);c.commit();return self.redirect('/edit?id='+str(pid)+'&section=activity')
    elif path in ('/delegate','/inactive_request','/inactive_decide'):
     pid=int(f['id']);r=allowed(c,u,pid);lock=c.execute('SELECT * FROM locks WHERE pid=?',(pid,)).fetchone()
     self.ensure_available(c,pid)
     if path=='/delegate':
      if not admin and u['role']!='Manager':raise ValueError('Only manager or administrator may delegate')
      target=f['assistant'] or None
      if target and not c.execute("SELECT 1 FROM users WHERE id=? AND role='User' AND active=1",(target,)).fetchone():raise ValueError('Invalid data entry user')
      c.execute('UPDATE proposals SET assistant=?,version=version+1 WHERE id=?',(target,pid));event(c,pid,uid,'Delegation','Data-entry assigned to '+user_name(c,target))
     elif path=='/inactive_request':
      if not f['reason'].strip() or r['status'] in TERMINAL or r['inactive_request']:raise ValueError('Active proposal without a pending request and reason required')
      c.execute('UPDATE proposals SET inactive_request=?,version=version+1 WHERE id=?',(u['name']+': '+f['reason'],pid));event(c,pid,uid,'Inactivity requested',f['reason'])
     else:
      if not admin or not r['inactive_request'] or f['decision'] not in ('approve','reject'):raise ValueError('Administrator decision required')
      c.execute("UPDATE proposals SET status=?,inactive_request='',version=version+1 WHERE id=?",('Inactive' if f['decision']=='approve' else r['status'],pid));event(c,pid,uid,'Inactivity '+f['decision'],r['inactive_request'])
     log(c,uid,path,f);
     if path in ('/inactive_request','/inactive_decide'):
      c.execute('DELETE FROM locks WHERE pid=? AND token=?',(pid,self.token));fallback='/?filter=approval' if path=='/inactive_request' or f.get('decision')=='reject' else '/?filter=inactive';c.commit();return self.redirect(self.return_path(f,fallback))
     c.commit();return self.redirect(self.return_path(f,'/edit?id='+str(pid)+'&section=activity'))
    elif path in ('/upload','/tender','/tender_done'):
     item=c.execute('SELECT * FROM tender_items WHERE id=?',(f['id'],)).fetchone() if path=='/tender_done' else None;pid=item['pid'] if item else int(f['id']);p=allowed(c,u,pid);lock=c.execute('SELECT * FROM locks WHERE pid=?',(pid,)).fetchone()
     self.ensure_available(c,pid)
     if path=='/upload':
      category=f.get('category','');description=f.get('description','').strip();received=f.get('received_date') or today();date.fromisoformat(received)
      if category not in ('Email communication','RFP','Tender','Other','Miscellaneous','Proposal','Correspondence','Commercial estimate','Acceptance'):raise ValueError('Choose a valid document category')
      if category=='Other' and not description:raise ValueError('Enter a description for Other documents')
      items=json.loads(f['files_json']) if f.get('files_json') else [{'payload':f.get('payload',''),'original':f.get('original','')}]
      if not isinstance(items,list) or not 1<=len(items)<=10:raise ValueError('Choose 1–10 documents')
      validated=[]
      for item in items:
       raw=base64.b64decode(item['payload'],validate=True);original=Path(item['original'].replace(chr(92),'/')).name;ext=Path(original).suffix.lower()
       if not raw or len(raw)>5*1024*1024 or ext not in ('.pdf','.docx','.xlsx','.txt','.png','.jpg','.jpeg','.csv','.eml','.msg'):raise ValueError('Unsupported file or size (5 MB per file)')
       validated.append((raw,original,ext))
      for raw,original,ext in validated:
       stored=p['ref']+'-R'+str(p['rev'])+'-'+today()+'-'+secrets.token_hex(6)+ext;folder=ROOT/'documents';folder.mkdir(exist_ok=True);(folder/stored).write_bytes(raw);insert(c,'documents',dict(pid=pid,rev=p['rev'],category=category,original=original,stored=stored,actor=uid,stamp=now().isoformat(),description=description,received_date=received))
       event(c,pid,uid,'Document uploaded',original+' · '+category+' · '+description)
     elif path=='/tender':
      if f['due']:date.fromisoformat(f['due'])
      label=f['custom'] or f['label'];amount=f.get('bond_amount','').strip();amount=format(D(amount),'f') if amount else ''
      if label.casefold()=='bid bond' and (not amount or D(amount)<=0):raise ValueError('Positive bid bond amount required')
      insert(c,'tender_items',dict(pid=pid,label=label,due=f['due'],owner=f['owner'],amount=amount,currency='OMR'))
     else:c.execute('UPDATE tender_items SET done=1-done WHERE id=?',(item['id'],))
     log(c,uid,path,{'pid':pid});event(c,pid,uid,{'/upload':'Document uploaded','/tender':'Tender requirement added','/tender_done':'Tender requirement updated'}[path], f.get('original') or f.get('custom') or f.get('label') or (item['label'] if item else ''));c.commit();return self.redirect('/edit?id='+str(pid)+'&section='+(f.get('section') if f.get('section') in ('intake','commercial','submission','activity','outcome') else 'submission' if f.get('category') in ('Proposal','Correspondence') else 'intake'))
    elif path=='/release':
     if int(f['id']):allowed(c,u,int(f['id']));c.execute('DELETE FROM locks WHERE pid=? AND token=?',(f['id'],self.token))
     c.commit();return self.redirect(self.return_path(f,'/'))
    elif path in ('/comm','/comm_edit'):
     pid=int(f['id']);p=allowed(c,u,pid);self.ensure_available(c,pid);notes=f.get('notes','').strip();mode=f.get('mode','').strip();nxt=f.get('next_date','');stamp=f.get('interaction_at','')
     if not notes or not mode:raise ValueError('Communication mode and notes required')
     if nxt:date.fromisoformat(nxt)
     if stamp:stamp=datetime.fromisoformat(stamp).replace(tzinfo=TZ).isoformat()
     else:stamp=now().isoformat()
     owner=f.get('follow_owner') or p['follow_owner'] or p['manager'] or p['partner']; owner=int(owner) if owner else None
     if owner and owner not in (p['partner'],p['manager'],p['assistant']):raise ValueError('Choose an assigned follow-up owner')
     if u['role']=='User':owner=p['follow_owner'] or p['manager'] or p['partner']
     if path=='/comm_edit':
      old=c.execute('SELECT * FROM comm WHERE id=? AND pid=?',(f['comm_id'],pid)).fetchone()
      if not old or (u['role']=='User' and old['actor']!=uid):raise ValueError('Cannot edit this communication')
      c.execute('UPDATE comm SET stamp=?,mode=?,notes=?,next_date=?,edited_at=?,edited_by=? WHERE id=?',(stamp,mode,notes,nxt,now().isoformat(),uid,old['id']));log(c,uid,'communication correction',{'before':dict(old),'after':f});cid=old['id']
     else:
      cid=insert(c,'comm',dict(pid=pid,stamp=stamp,actor=uid,mode=mode,notes=notes,next_date=nxt));log(c,uid,'communication',f)
     c.execute('UPDATE proposals SET follow_owner=? WHERE id=?',(owner,pid))
     source='Communication '+str(cid);c.execute('DELETE FROM reminders WHERE pid=? AND source=? AND done=0',(pid,source))
     if nxt and p['status'] not in TERMINAL:insert(c,'reminders',dict(pid=pid,rev=p['rev'],due=nxt,source=source))
     c.commit();return self.redirect(self.return_path(f,'/edit?id='+str(pid)+'&section=activity'))
    elif path=='/reminder':
     r=c.execute('SELECT * FROM reminders WHERE id=?',(f['id'],)).fetchone()
     if not r:raise ValueError('Reminder not found')
     p=allowed(c,u,r['pid']);self.ensure_available(c,p['id']);action=f.get('action');until=''
     if action=='done':c.execute('UPDATE reminders SET done=1 WHERE id=?',(r['id'],))
     elif action in ('hour','day','two_days','15min','custom','snooze'):
      if action=='custom':
       until=datetime.fromisoformat(f.get('until','')).replace(tzinfo=TZ)
       if until<=now():raise ValueError('Snooze must be in the future')
      else:until=now()+{'hour':timedelta(hours=1),'day':timedelta(days=1),'snooze':timedelta(days=1),'two_days':timedelta(days=2),'15min':timedelta(minutes=15)}[action]
      c.execute('UPDATE reminders SET snoozed_until=? WHERE id=?',(until.isoformat(),r['id']))
     else:raise ValueError('Invalid reminder action')
     log(c,uid,'reminder',f);c.commit();return self.redirect(self.return_path(f,'/?filter=followup'))
    elif path=='/deadline_alert':
     pid=int(f['id']);p=allowed(c,u,pid);self.ensure_available(c,pid);action=f.get('action')
     if not p['deadline']:raise ValueError('No bid deadline recorded')
     if action=='done':c.execute("UPDATE proposals SET deadline_dismissed=1,deadline_snooze='' WHERE id=?",(pid,))
     elif action=='reset':c.execute("UPDATE proposals SET deadline_dismissed=0,deadline_snooze='' WHERE id=?",(pid,))
     elif action in ('15min','hour','day','two_days','custom'):
      until=datetime.fromisoformat(f['until']).replace(tzinfo=TZ) if action=='custom' else now()+{'15min':timedelta(minutes=15),'hour':timedelta(hours=1),'day':timedelta(days=1),'two_days':timedelta(days=2)}[action]
      if until<=now():raise ValueError('Snooze must be in the future')
      c.execute('UPDATE proposals SET deadline_dismissed=0,deadline_snooze=? WHERE id=?',(until.isoformat(),pid))
     else:raise ValueError('Invalid bid alert action')
     log(c,uid,'bid deadline alert',f);c.commit();return self.redirect(self.return_path(f,'/edit?id='+str(pid)+'&section=intake' if action=='reset' else '/?filter=expiring'))
    elif path=='/custom_reminder':
     pid=int(f['id']);p=allowed(c,u,pid);self.ensure_available(c,pid);due=date.fromisoformat(f['due']).isoformat();insert(c,'reminders',dict(pid=pid,rev=p['rev'],due=due,source=f.get('label','') or 'Manual'));log(c,uid,'custom reminder',f);c.commit();return self.redirect(self.return_path(f,'/edit?id='+str(pid)+'&section=activity'))
    elif admin and path=='/user':
     if len(f['password'])<10 or f['role'] not in ('Administrator','Partner','Manager','User'):raise ValueError('Invalid role or password too short')
     insert(c,'users',dict(name=f['name'],role=f['role'],pw=password(f['password'])));log(c,uid,'create user',f['name'])
    elif admin and path=='/toggle':
     target=int(f['id']);r=c.execute('SELECT * FROM users WHERE id=?',(target,)).fetchone()
     if target==uid:raise ValueError('Cannot deactivate yourself')
     if r['active']:
      for p in c.execute('SELECT * FROM proposals WHERE deleted=0 AND (partner=? OR manager=?)',(target,target)):
       others=[x for x in (p['partner'],p['manager']) if x and x!=target]
       if not any(c.execute('SELECT 1 FROM users WHERE id=? AND active=1',(x,)).fetchone() for x in others):raise ValueError('Would orphan '+p['ref'])
     c.execute('UPDATE users SET active=1-active WHERE id=?',(target,));log(c,uid,'toggle user',target)
    elif path=='/client':
     from difflib import SequenceMatcher
     name=f['name'].strip()
     if not name:raise ValueError('Client name required')
     matches=[r['name'] for r in c.execute('SELECT name FROM clients') if SequenceMatcher(None,name.casefold(),r['name'].casefold()).ratio()>=.8]
     if any(name.casefold()==x.casefold() for x in matches):raise ValueError('Exact duplicate client')
     if matches and not f.get('duplicate_reason','').strip():raise ValueError('Similar clients: '+', '.join(matches)+'. Resubmit with duplicate reason if distinct.')
     gid=f.get('group_id','');g=c.execute('SELECT * FROM groups WHERE id=?',(gid,)).fetchone() if gid else None
     if gid and not g:raise ValueError('Select a valid group')
     cid=insert(c,'clients',{**{k:f.get(k,'') for k in ['contact','email','mobile','landline']},'name':name,'grp':g['name'] if g else '', 'group_id':g['id'] if g else None});log(c,uid,'client',f);c.commit()
     if f.get('inline')=='1':return self.json_response({'id':cid,'label':(g['name']+' – ' if g else '')+name+' | KYC: Pending'})
     return self.redirect('/clients')
    elif path=='/group':
     name=f.get('name','').strip()
     if not name:raise ValueError('Group name required')
     gid=insert(c,'groups',dict(name=name));log(c,uid,'create group',name);c.commit()
     if f.get('inline')=='1':return self.json_response({'id':gid,'label':name})
     return self.redirect('/clients')
    elif path=='/contact':
     if not f.get('name','').strip() or not c.execute('SELECT 1 FROM clients WHERE id=?',(f['id'],)).fetchone():raise ValueError('Client and contact name required')
     insert(c,'contacts',dict(client=int(f['id']),**{k:f.get(k,'').strip() for k in ('name','email','mobile','landline')}));log(c,uid,'add contact',f);c.commit();return self.redirect('/clients')
    elif admin and path=='/client_group':
     gid=f.get('group_id','');g=c.execute('SELECT * FROM groups WHERE id=?',(gid,)).fetchone() if gid else None
     if gid and not g:raise ValueError('Select a valid group')
     c.execute('UPDATE clients SET group_id=?,grp=? WHERE id=?',(g['id'] if g else None,g['name'] if g else '',f['id']));log(c,uid,'assign client group',f);c.commit();return self.redirect('/clients')
    elif admin and path=='/client_toggle':c.execute('UPDATE clients SET inactive=1-inactive WHERE id=?',(f['id'],));log(c,uid,'client active toggle',f);c.commit();return self.redirect('/clients')

    elif path=='/kyc':
     if f['kyc'] not in ('Yes','No','Pending'):raise ValueError('Invalid KYC status')
     if f['kyc']=='Yes' and not f.get('kyc_date'):raise ValueError('Completion date required')
     if f.get('kyc_date'):date.fromisoformat(f['kyc_date'])
     c.execute('UPDATE clients SET kyc=?,kyc_date=? WHERE id=?',(f['kyc'],f['kyc_date'] if f['kyc']=='Yes' else '',f['id']));log(c,uid,'kyc',f);c.commit();return self.redirect('/clients')
    elif admin and path=='/backup':
     c.commit();backup()
    else:raise ValueError('Not authorized')
   self.redirect('/')
  except Exception as e:
   if locals().get('f',{}).get('inline')=='1':return self.json_response({'error':str(e)},400)
   self.page('<div class=alert><h2>Unable to complete this action</h2><p>'+E(e)+'</p><button onclick="history.back()">Go back and correct</button> <a href="/">Dashboard</a></div>',400)
def backup():
 folder=ROOT/'backups';folder.mkdir(exist_ok=True);dest=folder/(now().strftime('%Y%m%d-%H%M%S')+'.sqlite');src=db();out=sqlite3.connect(dest);src.backup(out);out.close();src.close()
def worker():
 last=''
 while True:
  try:
   tick()
   if last!=today():backup();last=today()
  except Exception as e:print('Scheduler:',e)
  time.sleep(60)
if __name__=='__main__':
 init();threading.Thread(target=worker,daemon=True).start();print('Build #7 | Open http://127.0.0.1:8767. Demo only.');ThreadingHTTPServer(('127.0.0.1',8767),Handler).serve_forever()
