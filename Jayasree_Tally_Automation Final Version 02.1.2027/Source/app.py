from engine import *
import tkinter as tk,os,sys,sqlite3,shutil,hmac,subprocess
from tkinter import ttk,messagebox as msg,simpledialog as ask,filedialog as fd
from pathlib import Path
base=Path(__file__).resolve().parent
home=Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'JayasreeAutomation'
if '--selftest' not in sys.argv:home.mkdir(parents=True,exist_ok=True)
title='JAYASREE TALLY AUTOMATION  |  6.0'
def prompt(label,value=''):return s(ask.askstring(title,label,initialvalue=value))
def yes(t):return msg.askyesno(title,t)
def info(t):msg.showinfo(title,t)
def save(ext):return fd.asksaveasfilename(defaultextension='.'+ext,filetypes=[(ext.upper(),'*.'+ext)])
def pick():return fd.askopenfilename(filetypes=[('Transactions','*.xlsx *.csv')])
def login():
 global db
 db=sqlite3.connect(home/'office.db');db.execute('CREATE TABLE IF NOT EXISTS verification (seq INTEGER PRIMARY KEY,company TEXT,stamp TEXT,operator TEXT,module TEXT,source TEXT,action TEXT,detail TEXT)');db.executescript('CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY,v TEXT);CREATE TABLE IF NOT EXISTS events(company,batch,operator,stamp,source,kind,ref,amount,status,master,fp,detail);')
 auth=get('auth',[])
 p=ask.askstring(title,'Password' if auth else 'Create a password • at least 8 characters',show='*')
 if not p:db.close();return False
 salt=bytes.fromhex(auth[0]) if auth else os.urandom(16)
 token=hashlib.pbkdf2_hmac('sha256',p.encode(),salt,600000).hex()
 if auth:return hmac.compare_digest(auth[1],token)
 if len(p)<8 or p!=ask.askstring(title,'Confirm new password',show='*'):return False
 put('auth',[salt.hex(),token]);return True
def get(k,default):
 r=db.execute('SELECT v FROM kv WHERE k=?',(k,)).fetchone();return json.loads(r[0]) if r else default
def put(k,v):db.execute('REPLACE INTO kv VALUES(?,?)',(k,json.dumps(v)));db.commit()
def form(name,data):
 w=tk.Toplevel(root);w.title(name);w.geometry('720x'+str(min(590,root.winfo_screenheight()-160)));w.transient(root)
 bar=ttk.Frame(w);bar.pack(side='bottom',fill='x')
 cv=tk.Canvas(w);sb=ttk.Scrollbar(w,command=cv.yview);sb.pack(side='right',fill='y');cv.pack(fill='both',expand=True);cv.configure(yscrollcommand=sb.set)
 f=ttk.Frame(cv);cv.create_window(0,0,window=f,anchor='nw');f.bind('<Configure>',lambda e:cv.configure(scrollregion=cv.bbox('all')))
 vals={};out={}
 for i,(n,v) in enumerate(data.items()):
  ttk.Label(f,text=n).grid(row=i,column=0,padx=12,pady=6,sticky='w');a=ttk.Entry(f,width=49);a.grid(row=i,column=1);a.insert(0,v);vals[n]=a
 def commit():out.update({k:v.get().strip() for k,v in vals.items()});w.destroy()
 ttk.Button(bar,text='Save changes',command=commit).pack(pady=9);w.grab_set();root.wait_window(w);return out
def session_picker():
 import threading,queue
 w=tk.Toplevel(root);w.title('Jayasree   /   Select company and operator')
 if root.winfo_viewable():w.transient(root)
 w.resizable(False,False)
 result=[];q=queue.Queue()
 firms=set(get('companies',[]));people=set(get('operators',[]))
 for company,person in db.execute('select distinct company,operator from events'):
  firms.add(company);people.add(person)
 for (key,) in db.execute("select k from kv where k like 'company:%'"):firms.add(key[8:])
 current=co or get('last','');who=operator or get('lastoperator',os.getenv('USERNAME',''))
 firms.add(current);people.add(who)
 def ordered(values):return sorted(filter(None,values),key=str.casefold)
 tk.Label(w,text='JAYASREE   /   Open workspace',bg='#11354B',fg='white',font=('Segoe UI',14,'bold'),anchor='w',padx=22,pady=15).pack(fill='x')
 def combo(n,values,default):
  ttk.Label(w,text=n).pack(anchor='w',padx=22,pady=(14,3))
  c=ttk.Combobox(w,values=ordered(values),width=49,font=('Segoe UI',11));c.set(default);c.pack(padx=22,fill='x');return c
 company=combo('Company  •  select or type the exact Tally name',firms,current)
 person=combo('Operator  •  select or type a new name',people,who)
 note=tk.StringVar()
 ttk.Label(w,textvariable=note,wraplength=460).pack(anchor='w',padx=22,pady=12)
 bar=ttk.Frame(w);bar.pack(fill='x',padx=22,pady=(0,20))
 def scan():
  reload.configure(state='disabled');note.set('Checking open Tally companies…')
  def background():
   try:q.put([a.get('NAME') or a.findtext('NAME') for a in fetch('','Company')])
   except Exception:q.put([])
  def apply():
   if not w.winfo_exists():return
   if q.empty():root.after(100,apply);return
   names=ordered(set(q.get()));firms.update(names)
   company.configure(values=names+[f for f in ordered(firms) if f not in names])
   if len(names)==1 and not company.get():company.set(names[0])
   note.set(f'{len(names)} open in Tally. Open companies appear first, then saved names.' if names else 'No open companies detected. Use a saved name or type a company for offline work.')
   reload.configure(state='normal')
  threading.Thread(target=background,daemon=True).start();apply()
 def accept(*args):
  n=company.get().strip();p=person.get().strip()
  if not n or not p:note.set('Enter both a company and an operator.');return
  put('companies',ordered(set(get('companies',[]))|{n,current}));put('operators',ordered(people|{p}));put('lastoperator',p)
  result.extend([n,p]);w.destroy()
 reload=ttk.Button(bar,text='Refresh Tally',command=scan);reload.pack(side='left')
 ttk.Button(bar,text='Continue',command=accept).pack(side='right')
 ttk.Button(bar,text='Cancel',command=w.destroy).pack(side='right',padx=6)
 w.bind('<Return>',accept);w.bind('<Escape>',lambda e:w.destroy());w.grab_set();company.focus_set();scan();root.wait_window(w)
 return result
import audit as au
from collections import Counter
auditrows=[];scope=None;asof='';lastscan=None;auto=False;lastissue=''
def invalidate(reset=False):
 global auditrows,asof,lastscan,scope,lastissue
 auditrows=[];asof='';lastscan=None;lastissue=''
 if reset:scope=None
def current_scope():
 if scope:return scope
 dates=sorted(day(r['Date']) for r in rows)
 if not dates:
  anchor=dt.date.today().strftime('%Y%m%d');return au.period('Financial year',anchor)
 return au.period('Financial year',dates[0])[0],au.period('Financial year',dates[-1])[1]
def auditkey():return digest([co,k,rows,cfg,scope])
def viewstatus():
 if auditkey()!=asof:return {}
 return {r['v']['key']:r['status'] for r in auditrows if r['v']}
def documents():
 groups=defaultdict(list)
 for row in rows:groups[identity(row)].append(row)
 docs=[]
 for key,group in groups.items():
  try:
   v=build(k,group,{**cfg,'Bills':cfg['Bills'].lower()=='yes'})[0]
  except Exception as err:
   r=group[0];v=dict(type=kindof(),date=day(r['Date']),party=r.get('Party',''),ref=r.get('Invoice') or r.get('Reference',''),lines=[],fp=digest(key),problem=str(err))
  v['key']=key;docs.append(v)
 return docs
def kindof():return {'Sales':'Sales','Purchases':'Purchase','Journal':'Journal'}[k]
def logaudit(action,detail):
 db.execute('CREATE TABLE IF NOT EXISTS verification (seq INTEGER PRIMARY KEY,company TEXT,stamp TEXT,operator TEXT,module TEXT,source TEXT,action TEXT,detail TEXT)')
 db.execute("INSERT INTO verification(company,stamp,operator,module,source,action,detail) VALUES(?,datetime('now','localtime'),?,?,?,?,?)",(co,operator,k,src,action,json.dumps(detail,default=str,ensure_ascii=False)));db.commit()
def trail():
 log=[]
 for seq,stamp,who,mod,source,action,detail in db.execute('SELECT seq,stamp,operator,module,source,action,detail FROM verification WHERE company=? ORDER BY seq DESC',(co,)):
  data=json.loads(detail)
  for entry in data.get('entries') or [{}]:
   log.append(dict(ID=seq,Time=stamp,Operator=who,Module=mod,Source=source,Action=action,Period=data.get('period',''),Details=data.get('message',''),Status=entry.get('Status',''),Reference=entry.get('Reference',''),Party=entry.get('Party',''),Previous=entry.get('Prior app total',''),Tally=entry.get('Tally total',''),Excel=entry.get('Excel total',''),Before=entry.get('Tally entries',''),Proposed=entry.get('Excel entries',''),Prior=entry.get('Previous entries','')))
 return log
changes=[]
def compare_scans(uid,lo,hi,actual):
 global changes
 key='audit-baseline:'+digest([uid,lo,hi,k])
 before=get(key,None)
 current={a['guid'] or a['mid']:{'Reference':a['ref'],'Party':a['party'],'Amount':str(au.amt(a)),'Date':a['date'],'Cancelled':a['cancel'],'Master':a['mid'],'Entries':au.summarize(a)} for a in actual if au.clean(a['type'])==au.clean(kindof())}
 changes=[]
 if before is not None:
  for gid in sorted(set(before)|set(current)):
   old,new=before.get(gid,{}),current.get(gid,{})
   if old==new:continue
   change='New in Tally' if not old else 'No longer in period' if not new else 'Cancelled' if new['Cancelled'] else 'Changed in Tally'
   x=new or old
   changes.append({'Status':change,'Reference':x['Reference'],'Party':x['Party'],'Master ID':x['Master'],'Prior app total':old.get('Amount',''),'Tally total':new.get('Amount',''),'Previous entries':old.get('Entries',''),'Tally entries':new.get('Entries',''),'Old date':old.get('Date',''),'New date':new.get('Date','')})
 if changes:
  logaudit('Tally snapshot changes',dict(period=lo+' - '+hi,entries=changes))
  put(key+':recent',changes)
 else:changes=get(key+':recent',[])
 put(key,current)
def verify_now(reason='Verify',strict=False):
 global asof,auditrows,live,lastscan,lastissue
 invalidate();live=[]
 try:
  lo,hi=current_scope();docs=documents()
  uid,live=au.snapshot(co,lo,hi)
  known=get('verified-company:'+co,'');check(not known or known==uid,'The company ID changed. Verify the company and data folder.')
  if not known:put('verified-company:'+co,uid)
  actual=[au.convert(a) for a in live]
  prior=history()
  if not rows:
   seen=set()
   for e in prior:
    if e['kind']!=kindof() or e['status']=='Exported' or e['fp'] in seen:continue
    seen.add(e['fp']);doc=json.loads(e['detail'])
    if lo<=doc['date']<=hi:
     doc.update(key=doc['fp'],historical=True);docs.append(doc)
  auditrows=au.classify(docs,actual,prior,lo,hi,kindof())
  for result in auditrows:
   h=result['h'];t=result['t'];old=result['old']
   if result['status']!='Already posted' or h.get('status') not in ('Pending','Uncertain') or not t or not old:continue
   if '[JTA '+h['batch']+' '+h['fp'][:16]+']' not in t['note']:continue
   if old['date']!=t['date'] or old['type']!=t['type'] or au.party(old)!=au.party(t):continue
   if Counter((l[0],money(l[1])) for l in old['lines'])!=Counter((l[0],money(l[1])) for l in t['lines']):continue
   db.execute("UPDATE events SET status='Posted', master=? WHERE company=? AND batch=? AND fp=? AND status IN ('Pending','Uncertain')",(t['mid'],co,h['batch'],h['fp']))
   logaudit('Posting verified on refresh',dict(message=h['batch']+' previous status '+h['status'],entries=[au.display(result)]))
  compare_scans(uid,lo,hi,actual)
  lastscan=(uid,lo,hi,digest([E.tostring(a).decode() for a in live]))
  for item in auditrows:
   if unresolved(item) and acceptances.get(proof(item),0)>time.monotonic():item['status']='Accepted for retry'
  asof=auditkey()
  logaudit(reason,dict(period=lo+' - '+hi,companyID=uid,entries=[au.display(r) for r in auditrows]))
 except Exception as err:
  invalidate();lastissue=str(err) or type(err).__name__
  logaudit('Unverified',dict(message=lastissue))
  refresh();status.set('Unverified • '+lastissue[:110])
  if strict:raise ValueError('Verification failed. No vouchers sent. '+lastissue)
  return False
 refresh();status.set('Verified '+lo+' to '+hi+'   •   '+summary())
 return True
def summary():
 return ('Workbook • ' if rows else 'App history • ')+'   |   '.join(n+' '+str(count) for n,count in Counter(r['status'] for r in auditrows).items()) or 'No vouchers in this period'
def auto_check():
 invalidate(True)
 if verify_now('Loaded workbook') and auto:ticknew()
def ticknew():
 if asof!=auditkey():verify_now(strict=True)
 statuses=viewstatus();checked.clear()
 checked.update(i for i,r in enumerate(rows) if statuses.get(identity(r))=='New');markings()
 status.set(f'{len(checked)} rows ticked • New vouchers only. Missing vouchers require manual selection.')
def set_auto():
 global auto
 auto=auto_choice.get()
 if auto and rows:ticknew()
def audit_export():
 f=save('xlsx')
 if not f:return
 totals=Counter(r['status'] for r in auditrows)
 tables={'Summary':[dict(Company=co,Module=k,Period=str(current_scope()),Status=n,Vouchers=q) for n,q in totals.items()],'Excel vs Tally':[au.display(r) for r in auditrows if r['v']],'Tally only':[au.display(r) for r in auditrows if not r['v']],'Latest changes':changes,'Audit log':trail(),'Posting history':history()}
 report(f,tables)
import time
acceptances={}
def proof(r):
 return digest([co,operator,k,lastscan,r['v'],r['h'].get('batch'),r['h'].get('status')])
def unresolved(r):
 return r['status']=='Unverified' and r['reason']=='Previous request unresolved. Verify manually.' and not r['t'] and r['v'] and not r['v'].get('problem')
def accept_one(item):
 v=item['v']
 if not rows or not v or v.get('historical'):info('Open the completed Excel file first and select its invoice.');return False
 old=proof(item)
 if not verify_now('Recheck before acceptance'):info('Could not verify Tally. '+lastissue);return False
 candidates=[r for r in auditrows if r['v'] and r['v']['fp']==v['fp']]
 if len(candidates)!=1 or proof(candidates[0])!=old:info('Data changed. Reopen Verify Tally and review the latest result.');return False
 r=candidates[0]
 if unresolved(r):
  lo,hi=current_scope()
  if (lo,hi)!=au.period('Financial year',v['date']):info('Select the invoice financial year under Period and retry.');return False
  if any(not t['cancel'] and (not t['lines'] or not au.party(t) or not t['ref']) for t in map(au.convert,live) if t['type']==v['type']):
   info('Matching data is incomplete. Check Tally manually.');return False
  if not msg.askyesno('Verify & Accept',f"{co}  •  {v['ref']}  •  {v['party']}\\nAmount: {au.amt(v):,.2f}\\n\\nEarlier posting was uncertain. No match was found in the selected financial year. Check the Day Book, other periods and changed references first.\\n\\nHave you confirmed this voucher is absent and want to select it for reposting? No voucher will be sent yet.",default='no'):return False
  recheck(lastscan)
  logaudit('Accepted for retry',dict(entries=[au.display(r)],message='Manual absence confirmation. No posting yet.'))
  acceptances[old]=time.monotonic()+600
  r['status']='Accepted for retry'
 elif r['status'] not in ('New','Modified','Missing in Tally','Accepted for retry'):
  info(r['status']+' • '+(r['reason'] or 'No posting permitted.'));return False
 checked.clear();checked.update(i for i,row in enumerate(rows) if identity(row)==v['key'])
 refresh();status.set('Only '+v['ref']+' selected. Click Save & Post to review and confirm.');return True

def dashboard():
 if not verify_now('Dashboard'):
  info('Unverified. '+lastissue);return
 w=tk.Toplevel(root);w.title(co+'   /   '+k+'   /   Voucher audit');w.geometry(f'{min(1250,root.winfo_screenwidth()-60)}x{min(640,root.winfo_screenheight()-100)}')
 ttk.Label(w,text='  '+str(current_scope()[0])+' – '+str(current_scope()[1])+'    •    '+summary(),font=('Segoe UI',11,'bold'),wraplength=960).pack(anchor='w',padx=10,pady=14)
 bar=ttk.Frame(w);bar.pack(side='bottom',fill='x',pady=8)
 for n,fn in [('Export audit Excel',audit_export),('Latest changes',lambda:review('Most recent changes for this period',changes)),('Tick new only',lambda:(ticknew(),w.destroy())),('Close',w.destroy)]:
  ttk.Button(bar,text=n,command=fn).pack(side='left',padx=8)
 listing=list(auditrows)
 view=grid(w,[au.display(r) for r in listing])
 def approve():
  if len(view.selection())!=1:msg.showinfo(title,'Select one invoice first.',parent=w);return
  item=listing[int(view.selection()[0])]
  if accept_one(item):w.destroy()
 tk.Button(bar,text='Verify & Accept',command=approve,bg='#007468',fg='white',font=('Segoe UI',11,'bold'),padx=15,pady=5).pack(side='left',padx=5)
 w.grab_set();root.wait_window(w)
def datepick():
 global scope
 w=tk.Toplevel(root);w.title('Verification period');w.transient(root)
 mode=ttk.Combobox(w,values=['Month','Financial year','Custom'],state='readonly');mode.set('Financial year');mode.pack(padx=24,pady=12)
 ttk.Label(w,text='Date in month or FY / custom start (DD-MM-YYYY)').pack(padx=14)
 start=ttk.Entry(w);start.pack();start.insert(0,rows[0]['Date'] if rows else dt.date.today().strftime('%d-%m-%Y'))
 ttk.Label(w,text='End date for Custom').pack();end=ttk.Entry(w);end.pack()
 def apply():
  global scope
  try:scope=au.period(mode.get(),start.get(),end.get())
  except Exception as e:msg.showerror(title,str(e),parent=w);return
  checked.clear();w.destroy();dashboard()
 ttk.Button(w,text='Verify period',command=apply).pack(pady=12);w.grab_set();root.wait_window(w)
def select_action(r):
 v,t=r['v'],r['t'];st=r['status'];label=v['ref']+'  '+v['party']+'  '+str(au.amt(v))
 if st=='New':return 'Create'
 if st=='Accepted for retry':return 'Repost'
 if st=='Missing in Tally':
  if msg.askyesno('Repost missing voucher',co+' • '+label+'\nPreviously posted, now absent in '+str(current_scope())+'.\nCheck Day Book for moved dates, changed references and restricted access. Absence alone cannot prove deletion.\n\nHave you confirmed this voucher is absent and want to repost it?',default='no'):return 'Repost'
 if st=='Modified':
  try:au.safe_update(v,t)
  except ValueError as err:info(label+'\n'+str(err));return ''
  if msg.askyesno('Update existing voucher?',co+' • '+label+'\nTally: '+str(au.amt(t))+'\nExcel: '+str(au.amt(v))+'\n\n'+au.summarize(t)+'\n→ '+au.summarize(v)+'\n\nUpdate this voucher in place? Back up first.',default='no'):return 'Update'
 return ''
def recheck(expected):
 uid,lo,hi,signature=expected
 now,items=au.snapshot(co,lo,hi)
 check(now==uid and digest([E.tostring(a).decode() for a in items])==signature,'Tally data changed. Verify again before continuing.')
def transmit(v,b,r,action):
 t=r['t'];update=action=='Update'
 if update:
  check(sum(1 for a in live if a.findtext('VOUCHERNUMBER')==t['number'] and a.findtext('DATE')==t['date'] and a.findtext('VOUCHERTYPENAME')==t['type'])==1,'Update identity is ambiguous.')
 payload=au.update_xml(co,v,t,b) if update else xml(co,[v],b)
 logaudit(action+' approved',dict(entries=[au.display(r)],message=b))
 record(v,b,'Pending')
 ok=False
 try:
  x=send(payload)
  ok=x.findtext('.//ALTERED' if update else './/CREATED')=='1' and x.findtext('.//ERRORS','0')=='0'
  check(ok,'Tally did not confirm the change.')
  for attempt in range(3):
   try:
    uid,items=au.snapshot(co,*current_scope())
    if any(au.linked(v,au.convert(x)) for x in items):break
   except ValueError:
    if attempt==2:raise
   time.sleep(0.45)
  check(uid==lastscan[0],'Company changed')
  matches=[a for a in map(au.convert,items) if au.linked(v,a) and not a['cancel']]
  check(len(matches)==1,'Cannot uniquely verify the resulting voucher.')
  a=matches[0]
  check((not update or a['mid']==t['mid']) and au.amt(a)==au.amt(v) and au.party(a)==au.party(v) and a['date']==v['date'] and a['type']==v['type'],'Read-back differs from preview.')
  check(Counter((l[0],money(l[1])) for l in a['lines'])==Counter((l[0],money(l[1])) for l in v['lines']),'Ledger entries differ from preview. Check Day Book before retrying.')
  mid=a['mid'];state='Posted'
 except Exception as err:
  db.execute("UPDATE events SET status='Uncertain' WHERE batch=? AND fp=?",(b,v['fp']));db.commit()
  logaudit('Uncertain',dict(message=b+' '+str(err),entries=[au.display(r)]))
  if ok:raise ValueError('Tally acknowledged the request. Verification is pending. Do not repost. '+str(err))
  raise ValueError('Posting not confirmed. Verify the voucher before retrying. '+str(err))
 db.execute('UPDATE events SET status=?,master=? WHERE batch=? AND fp=?',(state,mid,b,v['fp']));db.commit()
 logaudit(action+' verified',dict(entries=[au.display(r)],message=b+' master '+mid))
 return (uid,*current_scope(),digest([E.tostring(a).decode() for a in items]))

tabrevision=None
tabhash=None
def tabkey():
 return 'workspace52:'+json.dumps([co,k])
def save_tab(manual=False):
 global tabrevision,tabhash
 if not co:return
 payload=dict(data=rows,source=src,ticks=sorted(checked),period=scope)
 signature=digest(payload)
 if signature!=tabhash or manual:
  revision=uuid.uuid4().hex
  stamp=dt.datetime.now().strftime('%d %b %Y %H:%M:%S')
  try:
   db.execute('BEGIN IMMEDIATE')
   old=get(tabkey(),{})
   check(old.get('revision')==tabrevision,'Another app window changed this tab. Export your rows to Excel before reloading. No saved data was overwritten.')
   if old and old.get('data') and old.get('data')!=rows:
    db.execute('REPLACE INTO kv VALUES(?,?)',(tabkey()+':previous',json.dumps(old)))
   db.execute('REPLACE INTO kv VALUES(?,?)',(tabkey(),json.dumps(dict(**payload,revision=revision,stamp=stamp,operator=operator))))
   db.commit()
  except Exception:
   db.rollback();save_label.set('Save failed • stay on this tab');raise
  tabrevision=revision;tabhash=signature
  save_label.set(('Saved' if manual else 'Auto-saved')+'  •  '+stamp[-8:])
 if manual:status.set(f'Saved all {len(rows)} rows locally for {co} / {k}. No posting to Tally.')
def open_tab(name):
 global k,rows,src,scope,tabrevision,tabhash,live
 data=get('workspace52:'+json.dumps([co,name]),{})
 invalidate(True);live=[];k=name
 rows=data.get('data',[]);src=data.get('source','')
 checked.clear();checked.update(i for i in data.get('ticks',[]) if 0<=i<len(rows))
 scope=tuple(data['period']) if data.get('period') else None
 tabrevision=data.get('revision')
 tabhash=digest(dict(data=rows,source=src,ticks=sorted(checked),period=scope))
 put('lastmodule52:'+co,k)
 save_label.set('Saved  •  '+data['stamp'][-8:] if data else 'Auto-save on')
 refresh()
 if rows:verify_now('Restored tab')
 elif get(draftkey(),{}).get('data'):status.set('A saved draft is available. Click Open Draft to load it.')
def close_app():
 save_tab();db.close();root.destroy()
def switch():
 global co,cfg,rows,src,ledgers,live,operator
 if co:save_tab()
 picked=session_picker()
 if not picked:return
 n,operator=picked
 if n==co:refresh();return
 invalidate(True);co=n;put('last',co);defaults={'Bills':'',**{p+' '+t:p+' '+t for p in ['Input','Output'] for t in ['CGST','SGST','IGST','Cess']},}
 stored=get('company:'+co,{})
 cfg={key:stored.get(key,val) for key,val in defaults.items()}
 ledgers={};live=[];open_tab(get('lastmodule52:'+co,'Sales'))
def settings():
 global cfg
 z=form('Exact ledger names • enter Yes to enable flags',cfg)
 if z:cfg=z;put('company:'+co,{**get('company:'+co,{}),**cfg});refresh()
def draftkey():return 'draft:'+json.dumps([co,k])
checked=set()
def placement(label,old,new):
 if not old:return 'replace'
 dialog=tk.Toplevel(root);dialog.title(label);dialog.transient(root);result=[]
 ttk.Label(dialog,text=f'{co}   /   {k}',font=('Segoe UI',13,'bold')).pack(anchor='w',padx=22,pady=12)
 ttk.Label(dialog,text=f'{old} existing rows    +    {new} incoming rows. Where should they go?').pack(padx=22,pady=6)
 def select(key):result.append(key);dialog.destroy()
 for key,text in [('below','Append below existing rows'),('above','Insert above existing rows'),('replace','Replace existing rows'),('cancel','Cancel')]:
  ttk.Button(dialog,text=text,command=lambda option=key:select(option)).pack(fill='x',padx=22,pady=5)
 dialog.bind('<Escape>',lambda e:dialog.destroy());dialog.grab_set();root.wait_window(dialog)
 return result[0] if result else 'cancel'
def join(old,new,how):
 return {'above':new+old,'below':old+new,'replace':new}[how]
def incoming(new,label):
 global rows,src
 how=placement('Place incoming data',len(rows),len(new))
 if how=='cancel':return
 if how!='replace' and {identity(x) for x in rows}.intersection(identity(x) for x in new):
  if not yes('Matching invoice or journal references found. Lines with the same date, party and reference will form one voucher. Appending repeated lines doubles their amounts. Continue?'):return
 rows=join(rows,new,how)
 src=label if how=='replace' else ' + '.join(dict.fromkeys([src,label]))
 checked.clear();invalidate(True);save_tab();auto_check()
def identity(r):
 try:d=day(r['Date'])
 except Exception:d=r.get('Date','')
 return d,r.get('Party','').casefold(),r.get('Invoice') or r.get('Reference'),r.get('Type')
def chosen():
 check(checked,'Tick the vouchers you want to save or post first.')
 ids={identity(rows[i]) for i in checked}
 check(all(i in checked or identity(r) not in ids for i,r in enumerate(rows)),'Incomplete voucher. Clear ticks and reselect.')
 return [r for i,r in enumerate(rows) if i in checked]
def markings():
 save_tab()
 for i in range(len(rows)):tree.set(str(i),'0','☑' if i in checked else '☐')
 status.set(f'{len(checked)} of {len(rows)} rows checked   •   Tick a full invoice or journal to save, export or post.')
def markall(on):
 checked.clear()
 if on:checked.update(range(len(rows)))
 markings()
def tick(i):
 group={j for j,r in enumerate(rows) if identity(r)==identity(rows[i])}
 if i in checked:checked.difference_update(group)
 else:checked.update(group)
 markings()
def click(e):
 item=tree.identify_row(e.y);col=tree.identify_column(e.x)
 if item and col in ('#1','#2'):
  if col=='#1':tick(int(item))
  else:manage([rows[int(item)]])
  return 'break'
def draft():
 selected=chosen();previous=get(draftkey(),{})
 old=previous.get('data',[])
 how=placement('Save checked rows to draft',len(old),len(selected))
 if how=='cancel':return False
 if how!='replace' and {identity(x) for x in old}.intersection(identity(x) for x in selected):
  if not yes('This draft already has matching references. Append the lines anyway?'):return False
 combined=join(old,selected,how)
 files=src if how=='replace' else ' + '.join(dict.fromkeys([previous.get('source',''),src]))
 put(draftkey(),dict(source=files,data=combined,stamp=dt.datetime.now().strftime('%d %b %Y %H:%M:%S')))
 status.set(f'Saved {len(selected)} checked rows   •   Draft now contains {len(combined)} rows')
 return True
def reopen():
 a=get(draftkey(),{})
 check(a,'No saved draft for this company and module.')
 incoming(a['data'],a['source'])
def needs_tax(r):
 return any(money(r.get(n)) for n in ['GST rate','CGST','SGST','IGST','Cess'])
def decision(r):
 return {'eligible':'Eligible','expense':'Expense'}.get(s(r.get('ITC')).lower(),'Review')
def tax_dialog(data):
 w=tk.Toplevel(root);w.title('Purchase ITC review  /  '+co);w.transient(root)
 w.geometry(f'{min(1020,root.winfo_screenwidth()-50)}x{min(540,root.winfo_screenheight()-120)}')
 ttk.Label(w,text='Choose the GST treatment for each purchase line',font=('Segoe UI',14,'bold')).pack(pady=8)
 ttk.Label(w,text='Select one or more lines, then choose an option below. Hold skips the entire invoice.').pack()
 ttk.Label(w,text='Eligible uses input tax ledgers. Add to cost debits GST to the purchase ledger. Check GSTIN and eligibility first.').pack(pady=5)
 result=[];values=[decision(r) for r in data]
 names={'Eligible':'Eligible','Review':'Hold','Expense':'Add to cost'}
 bar=ttk.Frame(w);bar.pack(side='bottom',fill='x',pady=12,padx=10)
 view=grid(w,[{'ITC decision':names[v],'Invoice':r['Invoice'],'Party':r['Party'],'GSTIN':r.get('GSTIN') or 'MISSING','Taxable':r['Taxable'],'GST rate':r['GST rate'],'Excel ITC':r['ITC'] or 'Blank','Ledger':r['Ledger'],'Date':r['Date']} for v,r in zip(values,data)])
 def select(v):
  if not view.selection():msg.showinfo(title,'Select one or more lines first.',parent=w);return
  for i in view.selection():
   values[int(i)]=v;view.set(i,'0',names[v])
 def apply():
  if any(v=='Eligible' and not r['GSTIN'] for v,r in zip(values,data)):
   if not msg.askyesno('Missing GSTIN','At least one line marked Eligible has no supplier GSTIN. Continue only if you verified the supporting documents and ITC eligibility. Continue?',parent=w):return
  result.extend(values);w.destroy()
 ttk.Button(bar,text='Select all',command=lambda:view.selection_set(view.get_children())).pack(side='left')
 for key in names:ttk.Button(bar,text=names[key],command=lambda v=key:select(v)).pack(side='left',padx=3)
 ttk.Button(bar,text='Apply choices',command=apply).pack(side='right')
 ttk.Button(bar,text='Cancel',command=w.destroy).pack(side='right',padx=4)
 view.selection_set('0');w.grab_set();root.wait_window(w);return result
def itc_review(force=False):
 if k!='Purchases':return True
 data=[r for r in chosen() if needs_tax(r)]
 if not data:
  if force:info('No GST amounts on the selected rows.')
  return True
 if not force and all(s(r['ITC']).casefold()=='eligible' for r in data):return True
 vals=tax_dialog(data)
 if not vals:return False
 held=set()
 for r,v in zip(data,vals):
  if v=='Review':
   held.add(identity(r))
   if decision(r)!='Review':r['ITC']='Review'
  else:r['ITC']=v
 checked.difference_update([i for i in checked if identity(rows[i]) in held])
 refresh()
 if held:
  status.set(f'{len(held)} invoice(s) held for review. They remain in the preview and will not be posted.')
  if not checked:return False
  if not force and not yes(f'{len(held)} invoice(s) held. Continue only with the remaining checked purchases?'):return False
 return True

def savepost():
 if itc_review() and draft():post(True)
def ledgerlist():
 global ledgers
 names=[x.get('NAME') or x.findtext('NAME') for x in fetch('','Company')]
 check(co in names,'Open the exact company in Tally first. Found '+str(names))
 ledgers={(x.get('NAME') or x.findtext('NAME')):x.findtext('PARTYGSTIN','') for x in fetch(co,'Ledger') if x.get('NAME') or x.findtext('NAME')}
 check(ledgers,'No ledger details received. Verify Tally connection and company.')
def ledger_xml(name,parent,state,gstin,reg,tax):
 doc,b=envelope(co,'All Masters')
 el=E.SubElement(E.SubElement(b,'TALLYMESSAGE'),'LEDGER',ACTION='Create')
 tag(el,'NAME',name);tag(el,'PARENT',parent)
 if parent in ('Sundry Debtors','Sundry Creditors'):
  tag(el,'ISBILLWISEON','Yes' if cfg['Bills'].lower()=='yes' else 'No')
 if state:tag(el,'COUNTRYNAME','India');tag(el,'LEDSTATENAME',state)
 if reg:tag(el,'GSTREGISTRATIONTYPE',reg)
 if gstin:tag(el,'PARTYGSTIN',gstin)
 if tax:
  tag(el,'TAXTYPE','GST');tag(el,'GSTDUTYHEAD',tax)
 return E.tostring(doc)
def create_checked(name,parent,state,gstin,reg,tax):
 ledgerlist()
 check(name and not any(n.casefold()==name.casefold() for n in ledgers),'Ledger already exists. Use the exact existing name.')
 check(not gstin or re.fullmatch(r'[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]',gstin),'Check GSTIN format.')
 check(not gstin or (state and reg in ('Regular','Composition')),'Confirm the state and GST registration type.')
 check(reg not in ('Regular','Composition') or gstin,'Enter the GSTIN.')
 check(parent and ((parent=='Duties & Taxes')==bool(tax)),'Choose GST duty head only for Duties & Taxes.')
 duplicates=[n for n,g in ledgers.items() if norm(n)==norm(name) or (gstin and g==gstin)]
 if duplicates and not yes('Similar records: '+', '.join(duplicates)+'. Create a separate ledger anyway?'):return False
 if not yes(f'Create ledger in {co}?\n\n{name}\nGroup: {parent}\n{state}  {gstin}  {reg}  {tax}\n\nThis writes a master immediately. Cancelling voucher posting will not remove it.'):return False
 payload=ledger_xml(name,parent,state,gstin,reg,tax)
 key='ledgerlog:'+uuid.uuid4().hex
 entry=[co,operator,str(dt.datetime.now()),name,parent]
 put(key,entry+['Requested'])
 reply=send(payload)
 check(reply.findtext('.//CREATED')=='1' and reply.findtext('.//ERRORS','0')=='0','Creation not confirmed. Refresh ledgers before retrying.')
 ledgerlist()
 check(name in ledgers,'Could not confirm the new ledger. Read Tally before retrying.')
 put(key,entry+['Verified name'])
 if gstin and ledgers[name]!=gstin:raise ValueError('Ledger exists but GSTIN was not verified. Check registration in Tally before posting.')
 return True
def newledger():
 ledgerlist()
 resolve('',[])
 refresh()
def resolve(name,data):
 if name in ledgers:return True
 party=next((r for r in data if r.get('Party')==name),{})
 duty=next((x for x in ('CGST','SGST','IGST','Cess') if any(cfg.get(p+x)==name for p in ('Input ','Output '))),'')
 parent='Duties & Taxes' if duty else ('Sundry Debtors' if k=='Sales' else 'Sundry Creditors') if party else ('Sales Accounts' if k=='Sales' else 'Purchase Accounts') if k!='Journal' and any(r['Ledger']==name for r in data) else ''
 groups=sorted({x.get('NAME') or x.findtext('NAME') for x in fetch(co,'Group') if x.get('NAME') or x.findtext('NAME')})
 if not groups:groups=['Sundry Debtors','Sundry Creditors','Sales Accounts','Purchase Accounts','Duties & Taxes','Indirect Expenses','Direct Expenses','Indirect Incomes','Fixed Assets','Current Assets','Current Liabilities','Bank Accounts','Cash-in-Hand']
 w=tk.Toplevel(root);w.transient(root);w.title('Resolve ledger • '+co);result=[]
 ttk.Label(w,text=('Missing ledger    '+name if name else 'Create a new ledger    /    '+co),font=('Segoe UI',12,'bold'),wraplength=525).grid(row=0,columnspan=2,padx=14,pady=10)
 def line(i,n,default,options=None):
  ttk.Label(w,text=n).grid(row=i,column=0,sticky='w',padx=12,pady=6)
  var=tk.StringVar(value=default)
  field=ttk.Entry(w,textvariable=var,width=40) if options is None else ttk.Combobox(w,textvariable=var,values=options,width=38)
  field.grid(row=i,column=1,padx=12,pady=6);return var
 if name:existing=line(1,'Existing ledger','',sorted(ledgers))
 def use():
  target=existing.get().strip()
  if target not in ledgers:return msg.showerror(title,'Select an existing ledger.',parent=w)
  if not yes('Map '+name+' to '+target+' for these rows? Tax ledger mapping applies to this company.'):return
  applyname(target)
 def applyname(target):
  for r in data:
   for n in ('Party','Ledger','Other ledger','Rounding ledger'):
    if r.get(n)==name:r[n]=target
  for key in cfg:
   if key.startswith(('Input ','Output ')) and cfg[key]==name:cfg[key]=target
  put('company:'+co,{**get('company:'+co,{}),**cfg});result.append('mapped');w.destroy()
 if name:ttk.Button(w,text='Use existing ledger',command=use).grid(row=2,column=1,pady=4)
 newname=line(3,'New ledger name',name)
 group=line(4,'New ledger group',parent,groups)
 state=line(5,'State',party.get('State',''))
 gst=line(6,'GSTIN',party.get('GSTIN',''))
 reg=line(7,'Registration','',['','Regular','Composition','Unregistered','Consumer'])
 tax=line(8,'GST duty head',{'CGST':'Central Tax','SGST':'State Tax','IGST':'Integrated Tax','Cess':'Cess'}.get(duty,''),['','Central Tax','State Tax','Integrated Tax','Cess'])
 def create():
  try:
   check(group.get().strip() in groups,'Select a valid Tally group.')
   check(not party or reg.get() in ('Regular','Composition','Unregistered','Consumer'),'Choose the party registration type.')
   target=newname.get().strip()
   check(target,'Enter the new ledger name.')
   check(group.get().strip() not in ('Sundry Debtors','Sundry Creditors') or reg.get() in ('Regular','Composition','Consumer','Unregistered'),'Choose a registration type for this party.')
   if create_checked(target,group.get().strip(),state.get().strip(),gst.get().strip().upper(),reg.get(),tax.get()):
    if name and target!=name:applyname(target)
    else:result.append('created');w.destroy()
    info('Ledger created and verified in '+co+' — '+target+('. Review changed rows and tick again.' if name and target!=name else ''))
  except Exception as err:msg.showerror('Review ledger',str(err),parent=w)
 ttk.Button(w,text='Cancel',command=w.destroy).grid(row=9,column=0,pady=14)
 ttk.Button(w,text='Create in Tally',command=create).grid(row=9,column=1,pady=14)
 w.grab_set();root.wait_window(w)
 return result[0] if result else False
def manage(data=None):
 data=data or chosen()
 ledgerlist()
 names=[]
 for r in data:
  names.extend(r.get(x) for x in ('Party','Ledger','Other ledger','Rounding ledger'))
  for h in ('CGST','SGST','IGST','Cess'):
   if not (k=='Purchases' and decision(r)=='Expense') and money(r.get(h)):names.append(cfg[('Output ' if k=='Sales' else 'Input ')+h])
 missing=list(dict.fromkeys(n for n in names if n and n not in ledgers))
 if not missing:info('All named ledgers for these rows exist.')
 for n in missing:
  if not resolve(n,data):break
 checked.clear();refresh()

def grid(parent,data):
 box=ttk.Frame(parent);box.pack(fill='both',expand=True)
 keys=list(data[0]) if data else ['Ready'];tree=ttk.Treeview(box,columns=list(range(len(keys))),show='headings')
 for i,n in enumerate(keys):tree.heading(i,text=n);tree.column(i,width=195 if n in ('Description','Ledger','Party','Warnings','Narration') else 128,stretch=False)
 for i,r in enumerate(data):tree.insert('','end',iid=str(i),values=[r.get(n,'') for n in keys],tags=[str(i%2)])
 tree.tag_configure('1',background='#EAF3F7')
 for axis,side,fill in [('x','bottom','x'),('y','right','y')]:
  b=ttk.Scrollbar(box,orient='horizontal' if axis=='x' else 'vertical',command=getattr(tree,axis+'view'));b.pack(side=side,fill=fill);tree.configure(**{axis+'scrollcommand':b.set})
 tree.pack(fill='both',expand=True);return tree
def review(name,data,approve=False):
 w=tk.Toplevel(root);w.geometry(f'{min(1080,root.winfo_screenwidth()-60)}x{min(550,root.winfo_screenheight()-150)}');w.title(name);result=[]
 def ok():result.append(1);w.destroy()
 if approve:ttk.Button(w,text='Approve reviewed entries',command=ok).pack(side='bottom',pady=8)
 def export():
  f=save('xlsx')
  if f:report(f,{'Review':data})
 ttk.Button(w,text='Save Excel',command=export).pack(side='bottom')
 grid(w,data);w.grab_set();root.wait_window(w);return bool(result)
def refresh():
 global tree
 save_tab()
 for x in panel.winfo_children():x.destroy()
 heading.set(co+'   •   '+operator+'    /    '+k+'     •     '+Path(src).name)
 statuses=viewstatus()
 counts=Counter(statuses.values())
 current=sum((au.amt(z) for z in map(au.convert,live) if z['type']==kindof() and not z['cancel'] and not z['optional']),money(0)) if asof==auditkey() else None
 total='Unverified' if current is None else f'₹ {current:,.2f}'
 stats.set(f'  Rows {len(rows)}    •    New {counts["New"]}    •    Missing {counts["Missing in Tally"]}    •    Modified {counts["Modified"]}    •    Tally {k}   {total}')
 if k=='Purchases':
  itcbutton.grid()
 else:itcbutton.grid_remove()
 tree=grid(panel,[{'Tick':'','Ledger check':'Check / create','Audit status':statuses.get(identity(r),'Unverified'),**({'ITC':r.get('ITC') or 'Review'} if k=='Purchases' else {}),**r} for r in rows])
 if k=='Purchases':
  for i,r in enumerate(rows):tree.set(str(i),'3',r.get('ITC') or 'Review')
 if rows:
  tree.column('0',width=65);tree.column('1',width=135);tree.column('2',width=170)
  tree.bind('<Button-1>',click)
  tree.bind('<Double-1>',lambda e:edit() if tree.identify_column(e.x) not in ('#1','#2') else 'break')
  tree.bind('<space>',lambda e:tick(int(tree.focus())) if tree.focus() else None)
 markings()
def edit():
 for i in tree.selection():
  a=form('Edit row '+str(int(i)+1),rows[int(i)])
  if a:rows[int(i)]=a;checked.clear()
 refresh()
def remove_local(clear=False):
 global rows,src,scope
 if not rows:info('This tab is already empty.');return
 indices=set(range(len(rows))) if clear else set(checked) or set(map(int,tree.selection()))
 if not indices:info('Tick the rows to remove, or use Clear Sheet for the entire tab.');return
 count=len(indices)
 action='Clear Sheet' if clear else 'Remove rows'
 detail='all loaded rows, including any appended files' if clear else ('the ticked rows' if checked else 'the highlighted rows')
 if not msg.askyesno(action,f'{co} / {k}\n\nRemove {detail} ({count} rows) from this tab?\n\nThe original file, drafts, other tabs and Tally vouchers will stay unchanged. You can undo this removal from the File menu.',parent=root,default='no'):return
 save_tab()
 before=rows,src,scope,set(checked)
 rows=[r for i,r in enumerate(rows) if i not in indices]
 if not rows:src='';scope=None
 checked.clear()
 try:save_tab()
 except Exception:
  rows,src,scope,ticks=before;checked.update(ticks);raise
 invalidate();refresh()
 status.set(f'{count} rows removed from {k}. File → Undo last change to restore.')
def drop():remove_local()
def restore_tab():
 global rows,src,scope
 data=get(tabkey()+':previous',{})
 if not data.get('data'):info('No earlier saved rows for this tab.');return
 if not msg.askyesno('Undo last change',f"Restore {len(data['data'])} rows from {data.get('stamp','')} for {co} / {k}?\nThis replaces the current preview only.",parent=root,default='no'):return
 before=rows,src,scope,set(checked)
 rows=data['data'];src=data.get('source','');scope=tuple(data['period']) if data.get('period') else None
 checked.clear()
 try:save_tab()
 except Exception:
  rows,src,scope,ticks=before;checked.update(ticks);raise
 invalidate();refresh();status.set('Restored locally. Review the rows and verify Tally before posting.')
def open_source():
 files=[Path(n) for n in ([src] if src and Path(src).is_file() else src.split(' + ')) if Path(n).suffix.lower() in ('.xlsx','.csv') and Path(n).is_file()]
 if not files:info('No original workbook is available. Use Import file to load Excel or CSV.');return
 if len(files)==1:os.startfile(str(files[0].resolve()));return
 w=tk.Toplevel(root);w.title('Choose a source workbook');w.transient(root)
 box=tk.Listbox(w,width=88,height=10);box.pack(padx=12,pady=10)
 for n in files:box.insert('end',str(n))
 def launch():
  if box.curselection():
   n=files[box.curselection()[0]];w.destroy();os.startfile(str(n.resolve()))
 ttk.Button(w,text='Open selected file',command=launch).pack(pady=10);w.grab_set();root.wait_window(w)
def filemenu():
 menu=tk.Menu(root);m=tk.Menu(menu,tearoff=False)
 for caption,handler,key in [('Import file',load,'Ctrl+O'),('Open original Excel / CSV',open_source,''),('Save tab',lambda:save_tab(True),'Ctrl+S'),('Clear Sheet',lambda:remove_local(True),''),('Undo last change',restore_tab,''),('Export Excel reports',reports,''),('Save & Exit',close_app,'Alt+F4')]:
  m.add_command(label=caption,command=handler,accelerator=key)
 menu.add_cascade(label='File',menu=m)
 menu.add_command(label='Help',command=lambda:info('Import file loads Excel or CSV. Open Excel opens the original file. Save keeps all rows on this computer. Remove rows uses ticks first, then highlighted rows. Clear Sheet empties this tab. Restore the previous version with File → Undo last change. Only Save & Post sends vouchers to Tally.'))
 root.config(menu=menu)
 root.bind('<Control-o>',lambda e:load() if e.widget.winfo_toplevel()==root else None)
def choose(name):
 global k,rows,src
 if name==k:return
 save_tab();open_tab(name)
def load(paste=False):
 global rows,src
 f='Clipboard' if paste else pick()
 if not f:return
 if paste:
  raw=list(csv.reader(io.StringIO(root.clipboard_get()),delimiter='\t'))
  check(raw,'Clipboard is empty.')
  if 'Date' not in raw[0] and 'Ledger' not in raw[0]:
   book=load_workbook(base/'Forms/Jayasree_Entry.xlsx',read_only=True)
   headers=list(next(book[k].values));book.close()
   check(all(len(line)==len(headers) for line in raw if line),'Include column headings or copy complete template rows.')
   raw.insert(0,headers)
  data=sheet(k,raw)
 else:data=read(f,k)
 check(data,'No data found')
 incoming(data,f)
def suggest():
 for r in rows:
  if 'Party' in r:
   candidates=[n for n,g in ledgers.items() if (r['GSTIN'] and g==r['GSTIN']) or norm(n)==norm(r['Party'])]
   if len(candidates)==1 and candidates[0]!=r['Party'] and yes('Map '+r['Party']+' to '+candidates[0]+'?'):r['Party']=candidates[0]
def entries(v):return v.findall('ALLLEDGERENTRIES.LIST')+v.findall('LEDGERENTRIES.LIST')
def sync():
 global ledgers,live
 ledgerlist();live=au.snapshot(co,*current_scope())[1];refresh()
 status.set(f'Tally read only   •   {len(live)} existing voucher(s) returned   •   {len(checked)} Excel rows ticked   •   No new posting in this step')
def master():
 n=prompt('New ledger name');g=prompt('Exact existing Tally parent group')
 if n and g and yes('Create master XML for '+n+' under '+g+'? Complete GST settings separately.'):
  root1,b=envelope(co,'All Masters');el=E.SubElement(E.SubElement(b,'TALLYMESSAGE'),'LEDGER',NAME=n,ACTION='Create');tag(el,'NAME',n);tag(el,'PARENT',g)
  f=save('xml')
  if f:Path(f).write_bytes(E.tostring(root1))
def history():
 q=db.execute('SELECT * FROM events WHERE company=? ORDER BY rowid DESC',(co,));return [dict(zip([i[0] for i in q.description],r)) for r in q]
def record(v,b,status,mid=''):
 db.execute("INSERT INTO events VALUES(?,?,?,datetime('now','localtime'),?,?,?,?,?,?,?,?)",(co,b,operator,src,v['type'],v['ref'],float(sum(money(x[1]) for x in v['lines'] if money(x[1])>0)),status,mid,v['fp'],json.dumps(v,default=str)));db.commit()
def post(direct=False):
 check(rows,'Load transactions first')
 if not direct and not itc_review():return
 selected=chosen()
 vs=build(k,selected,{**cfg,'Bills':cfg['Bills'].lower()=='yes'})
 decisions={};expected=None
 if direct:
  verify_now('Before posting',True)
  expected=lastscan
  bykey={r['v']['fp']:r for r in auditrows if r['v']}
  ledgerlist()
 new=[];preview=[];b=uuid.uuid4().hex[:12];skips=[]
 for v in vs:
  if direct:
   r=bykey[v['fp']]
   action=select_action(r)
   if not action:
    skips.append(v['ref']+' • '+r['status']);continue
   decisions[v['fp']]=(r,action);v['warn'].append(action)
  else:
   prior=next((h for h in history() if h['fp']==v['fp']),None)
   if prior and not yes('History for '+v['ref']+' shows '+prior['status']+'. Verify in Tally before manual import. Include in XML?'):continue
   v['warn'].append('Manual XML • check duplicates')
  new.append(v)
  for name,amt,bill,bt,stock in v['lines']:
   if ledgers and name not in ledgers:
    if direct:
     result=resolve(name,selected)
     refresh()
     if not result:return
     if result=='mapped':
      checked.clear();markings();info('Mapping updated. Review the preview and tick the vouchers again before saving and posting.');return
    else:v['warn'].append('Missing '+name)
   preview.append({'Date':v['date'],'Type':v['type'],'Reference':v['ref'],'Ledger':name,'Debit':max(0,-amt),'Credit':max(0,amt),'Warnings':', '.join(v['warn']),'Bill':bill,'Stock':str(stock or ''),'Narration':v['note']})
 if skips:
  info('Excluded from posting:\n'+'\n'.join(skips[:16])+'\nUse Verify Tally to review details.')
 if not new:return
 if not review(co+' • '+str(len(new))+' vouchers • '+('DIRECT POST' if direct else 'XML only'),preview,True):return
 if not yes('Take a Tally backup first. Confirm company, dates, GST setup, stock and duplicates for '+co+'?'):return
 if direct:
  items={line[4][0] for v in new for line in v['lines'] if line[4]}
  if items:
   missing=items-{x.get('NAME') or x.findtext('NAME') for x in fetch(co,'StockItem')}
   check(not missing,'Missing stock items '+str(missing))
  count=len(new)
  noun='voucher' if count==1 else 'vouchers'
  if not msg.askyesno('Confirm posting',f'Post {count} {noun} to the following Tally company?\n\n{co}',parent=root,default='no'):
   status.set('Posting cancelled. No vouchers sent. Your draft is saved.')
   return
  sent=0
  for v in new:
   try:
    if decisions[v['fp']][0]['status']=='Accepted for retry':check(acceptances.pop(proof(decisions[v['fp']][0]),0)>time.monotonic(),'Review timed out. Verify again.')
    recheck(expected)
    r,action=decisions[v['fp']]
    expected=transmit(v,b,r,action);sent+=1
   except Exception as err:
    checked.clear();verified=verify_now('Recheck after posting issue')
    confirmed=db.execute("SELECT COUNT(*) FROM events WHERE batch=? AND status='Posted'",(b,)).fetchone()[0]
    pending=db.execute("SELECT COUNT(*) FROM events WHERE batch=? AND status='Uncertain'",(b,)).fetchone()[0]
    remaining=len(new)-confirmed-pending
    if verified and confirmed==len(new):break
    message=f'Batch {b} • {confirmed} verified, {pending} awaiting verification, {remaining} not sent.'
    if pending:message+=' Do not repost pending entries.'
    status.set(message);info(message+'\n'+str(err));return
 else:
  f=save('xml')
  if not f:return
  Path(f).write_bytes(xml(co,new,b))
  for v in new:record(v,b,'Exported')
 if direct:
  try:capture(b)
  except Exception as err:info('Posted. Could not confirm undo snapshots. Verify in Tally. '+str(err))
 if direct:
  checked.clear()
  if not verify_now("After posting"):
   info('Tally posting verified for '+str(len(new))+' vouchers. Dashboard refresh pending. Use Verify Tally before any retry.');return
 refresh();status.set(('Posted to Tally   •   ' if direct else 'XML saved   •   ')+b);info(('Posted ' if direct else 'XML exported • ')+str(len(new))+' vouchers • '+b)

def reports():
 f=save('xlsx')
 if f:report(f,{k:chosen() if checked else rows,'History':history()})
def capture(b):
 current=au.snapshot(co,*current_scope())[1]
 for r in history():
  if r['batch']!=b or r['status']!='Posted' or r['master'] in ('','0'):continue
  a=[x for x in current if s(x.findtext('MASTERID'))==s(r['master']) and b+' '+r['fp'][:16] in x.findtext('NARRATION','')]
  if len(a)==1 and a[0].findtext('ALTERID') and a[0].findtext('VOUCHERNUMBER'):
   put('snap:'+b+r['fp'],digest(E.tostring(a[0]).decode()))
def undo():
 b=prompt('Batch ID for reversal review • take a Tally backup first')
 check(not db.execute("SELECT 1 FROM verification WHERE company=? AND action='Update verified' AND detail LIKE ?",(co,'%'+b+' master%')).fetchone(),'Updated batches cannot be cancelled with Undo. Review history.')
 selected=[r for r in history() if r['batch']==b and r['status']=='Posted']
 check(selected,'No posted batch found')
 sync();data=[];targets=[]
 for r in selected:
  v=json.loads(r['detail']);a=[x for x in live if s(x.findtext('MASTERID'))==s(r['master']) and b+' '+r['fp'][:16] in x.findtext('NARRATION','')]
  check(len(a)==1 and r['master'] not in ('','0'),'Cannot verify ID or batch. Stop.')
  x=a[0];check(x.findtext('DATE')==v['date'] and x.findtext('VOUCHERTYPENAME')==v['type'] and sorted((e.findtext('LEDGERNAME'),money(e.findtext('AMOUNT'))) for e in entries(x))==sorted((l[0],money(l[1])) for l in v['lines']),'Changed voucher • stop')
  snap=get('snap:'+b+r['fp'],'')
  num=x.findtext('VOUCHERNUMBER')
  valid=snap and snap==digest(E.tostring(x).decode()) and num and x.findtext('ISCANCELLED','No')=='No' and len([z for z in live if z.findtext('VOUCHERNUMBER')==num and z.findtext('DATE')==v['date'] and z.findtext('VOUCHERTYPENAME')==v['type']])==1
  if valid:targets.append((r,v,num,snap))
  data.append({'Batch':b,'Master ID':r['master'],'Date':v['date'],'Type':v['type'],'Reference':v['ref'],'Amount':r['amount'],'Action':'Verified for cancellation' if valid else 'Manual review only'})
 if not review('Undo • cancellation review',data,len(targets)==len(data)):return
 if not yes('Back up Tally now. Cancel all verified vouchers in '+co+'? This affects the books.') or prompt('Type CANCEL followed by a space and the batch ID')!='CANCEL '+b:return
 for r,v,num,snap in targets:
  current=[z for z in au.snapshot(co,*current_scope())[1] if z.findtext('VOUCHERNUMBER')==num and z.findtext('DATE')==v['date'] and z.findtext('VOUCHERTYPENAME')==v['type']]
  check(len(current)==1 and digest(E.tostring(current[0]).decode())==snap,'State changed. Stopped.')
  doc,body=envelope(co,'Vouchers')
  E.SubElement(E.SubElement(body,'TALLYMESSAGE'),'VOUCHER',ACTION='Cancel',DATE=v['date'],TAGNAME='Voucher Number',TAGVALUE=num,VCHTYPE=v['type'])
  ans=send(E.tostring(doc))
  after=[z for z in au.snapshot(co,*current_scope())[1] if s(z.findtext('MASTERID'))==s(r['master'])]
  check(len(after)==1 and after[0].findtext('ISCANCELLED')=='Yes','Check cancellation in Tally. Stopped.')
  db.execute("UPDATE events SET status='Cancelled' WHERE company=? AND batch=? AND fp=?",(co,b,r['fp']));db.commit()
  record(v,b,'Cancellation verified',r['master'])
 refresh();info('Cancellation verified in Tally')
def backup():
 f=save('db')
 if f:
  check(Path(f).resolve()!=(home/'office.db').resolve(),'Choose another file')
  target=sqlite3.connect(f);db.backup(target);target.close();info('Local history and settings copied. Back up Tally separately.')
def restore():
 f=fd.askopenfilename(filetypes=[('Office backup','*.db')])
 if not f or not yes('Replace local settings, password and history from a trusted backup? Current database will be copied first.'):return
 source=sqlite3.connect(Path(f).resolve().as_uri()+'?mode=ro',uri=True)
 check(source.execute('pragma integrity_check').fetchone()[0]=='ok' and source.execute("select v from kv where k='auth'").fetchone(),'Invalid backup')
 source.execute('select fp,detail from events');dest=sqlite3.connect(home/('before-'+uuid.uuid4().hex+'.db'));db.backup(dest);dest.close();source.backup(db);source.close();root.destroy()
def templates():
 dest=fd.askdirectory()
 if dest:
  path=Path(dest)/('Jayasree-'+uuid.uuid4().hex[:5]);shutil.copytree(base/'Forms',path);os.startfile(path)
def start():
 global root,operator,co,k,heading,stats,panel,status,itcbutton,auto_choice,save_label
 root=tk.Tk();root.withdraw();root.title(title);root.geometry(f'{min(1260,root.winfo_screenwidth()-50)}x{min(760,root.winfo_screenheight()-100)}');root.minsize(890,505)
 root.report_callback_exception=lambda t,e,tb:msg.showerror('Review required',str(e) or str(t))
 while not login():
  db.close()
  if not yes('Password did not match or setup was cancelled. Try again?'):root.destroy();return
 operator=''
 co='';k='Sales';heading=tk.StringVar();stats=tk.StringVar();status=tk.StringVar()
 style=ttk.Style();style.theme_use('clam');style.configure('.',font=('Segoe UI',10));style.configure('Treeview',rowheight=32,font=('Segoe UI Symbol',10));style.configure('Treeview.Heading',background='#DAE7EF',foreground='#173C55',font=('Segoe UI',10,'bold'))
 side=tk.Frame(root,bg='#112F49',width=215);side.pack(side='left',fill='y')
 tk.Label(side,text='JAYASREE\nTALLY AUTOMATION',bg='#112F49',fg='#6CE1C8',font=('Segoe UI',13,'bold'),justify='left',pady=18).pack()
 tk.Button(side,text='Save & Exit',command=close_app,bg='#007468',fg='white',relief='flat',font=('Segoe UI',10,'bold'),pady=6).pack(side='bottom',fill='x',padx=8,pady=6)
 for n,fn in [('Company / operator',switch),('Excel templates',templates)]+[(n,lambda n=n:choose(n)) for n in fields]+[('Read Tally',lambda:(ledgerlist(),verify_now(strict=True))),('Check ledgers',manage),('New ledger',newledger),('New ledger XML',master),('Import history',lambda:review('History',history())),('Undo review',undo),('Settings',settings),('Back up local data',backup),('Restore local data',restore)]:
  tk.Button(side,text='   '+n,anchor='w',command=fn,bg='#112F49',fg='white',relief='flat',activebackground='#087D75',activeforeground='white',font=('Segoe UI',10)).pack(fill='x',pady=0)
 tk.Label(root,textvariable=heading,anchor='w',padx=18,pady=14,font=('Segoe UI',16,'bold'),fg='#143B53',bg='white').pack(fill='x')
 tk.Label(root,textvariable=stats,anchor='w',bg='#DDF5EF',fg='#005A53',padx=18,pady=17,font=('Segoe UI',10,'bold')).pack(fill='x')
 auditbar=ttk.Frame(root);auditbar.pack(fill='x',padx=12,pady=3)
 for caption,fn in [('Verify Tally',dashboard),('Period',datepick),('Tick new only',ticknew),('Audit trail',lambda:review('Verification history',trail()))]:
  ttk.Button(auditbar,text=caption,command=fn).pack(side='left',padx=3)
 auto_choice=tk.BooleanVar(value=False)
 ttk.Checkbutton(auditbar,text='Auto-tick new on load',variable=auto_choice,command=set_auto).pack(side='left',padx=5)
 save_label=tk.StringVar(value='Auto-save on')
 ttk.Label(auditbar,textvariable=save_label,foreground='#006458').pack(side='right',padx=5)
 actions=tk.Frame(root,bg='white');actions.pack(fill='x',padx=10,pady=6)
 for i,(caption,fn,bg) in enumerate([('Save',lambda:save_tab(True),'#006359'),('Save Draft',draft,'#18567C'),('Open Draft',reopen,'#365365'),('Save XML',post,'#365365'),('Save & Post',savepost,'#007468')]):
  actions.columnconfigure(i,weight=1,uniform='action')
  tk.Button(actions,text=caption,command=fn,bg=bg,fg='white',font=('Segoe UI',11,'bold'),relief='flat',pady=7).grid(row=0,column=i,padx=3,sticky='ew')
 actions.columnconfigure(5,weight=0)
 itcbutton=tk.Button(actions,text='Review ITC',command=lambda:itc_review(True),bg='#985014',fg='white',font=('Segoe UI',10,'bold'),relief='flat',padx=10,pady=7)
 itcbutton.grid(row=0,column=5,padx=3,sticky='ew')
 bar=ttk.Frame(root);bar.pack(fill='x',padx=10,pady=5)
 for i,(n,fn) in enumerate([('Import file',load),('Open Excel',open_source),('Paste rows',lambda:load(True)),('Tick all',lambda:markall(True)),('Clear ticks',lambda:markall(False)),('Edit',edit),('Remove rows',drop),('Clear Sheet',lambda:remove_local(True)),('Excel reports',reports)]):
  bar.columnconfigure(i,weight=1)
  tk.Button(bar,text=n,command=fn,font=('Segoe UI',9,'bold' if n=='Clear Sheet' else 'normal'),relief='flat',padx=2,pady=5,bg='#FFE7E1' if n=='Clear Sheet' else '#E2EDF3',fg='#942F1D' if n=='Clear Sheet' else '#153B54').grid(row=0,column=i,sticky='ew',padx=1)
 tk.Label(root,textvariable=status,pady=8,fg='#165365').pack(side='bottom')
 root.bind('<Control-s>',lambda e:save_tab(True) if e.widget.winfo_toplevel()==root else None)
 panel=ttk.Frame(root);panel.pack(fill='both',expand=True,padx=12)
 filemenu();root.protocol("WM_DELETE_WINDOW",close_app)
 switch()
 if co:root.deiconify();root.mainloop()
 else:db.close();root.destroy()
if __name__=='__main__':
 if '--selftest' in sys.argv:
  import checks
  checks.run(base)
 else:
  try:start()
  finally:
   if 'db' in globals():db.close()



