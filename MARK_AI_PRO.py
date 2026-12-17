import streamlit as st
import sqlite3, uuid, datetime, csv, io, json
from pathlib import Path
def gst_calculate(kind, uploads, state_code):
 import pandas as pd
 import math
 def read(label):
  frames=[]
  for f in uploads.get(label,[]):
   b=io.BytesIO(f.getvalue())
   if f.name.lower().endswith('.csv'): df=pd.read_csv(b)
   elif f.name.lower().endswith('.xlsx'): df=pd.read_excel(b)
   else: raise ValueError(label+': use CSV or XLSX for calculation.')
   frames.append(df)
  if not frames: raise ValueError('Upload '+label)
  return pd.concat(frames,ignore_index=True)
 def num(row,k):
  v=float(row[k]);
  if not math.isfinite(v): raise ValueError('Invalid amount: '+k)
  return v
 keys=['Taxable value','CGST','SGST','IGST']
 def total(df): return {k:round(sum(num(r,k) for _,r in df.iterrows()),2) for k in keys}
 if kind=='GSTR-1':
  rows=[]; invoices={}
  states={'27':'maharashtra','24':'gujarat','29':'karnataka','07':'delhi','33':'tamil nadu','09':'uttar pradesh','36':'telangana','19':'west bengal','23':'madhya pradesh','08':'rajasthan'}
  for label in ['B2B invoices','B2C sales']:
   for _,r in read(label).iterrows():
    inv=str(r['Invoice']); v=num(r,'Taxable value'); rate=num(r,'GST rate %'); pos=str(r['Place of supply']).strip().lower()
    if inv in invoices or v<0 or not 0<=rate<=100: raise ValueError('Invalid or duplicate invoice: '+inv)
    if state_code not in states or pos not in states.values(): raise ValueError('Unsupported state in sample calculator; CA review required.')
    local=pos==states[state_code]; t=round(v*rate/100,2); c=round(t/2,2) if local else 0
    row={'Invoice':inv,'Category':label,'HSN':str(r['HSN']),'Taxable value':v,'CGST':c,'SGST':round(t-c,2) if local else 0,'IGST':0 if local else t}; rows.append(row); invoices[inv]=(rate,local,row['HSN'])
  for _,r in read('Credit/debit notes').iterrows():
   rate,local,hsn=invoices[str(r['Original invoice'])]; typ=str(r['Type']).lower().strip()
   if typ not in ('credit','debit'): raise ValueError('Unknown note type')
   v=abs(num(r,'Taxable adjustment'))*(-1 if typ=='credit' else 1); t=round(v*rate/100,2); c=round(t/2,2) if local else 0
   rows.append({'Invoice':str(r['Note']),'Category':typ,'HSN':hsn,'Taxable value':v,'CGST':c,'SGST':round(t-c,2) if local else 0,'IGST':0 if local else t})
  df=pd.DataFrame(rows); totals=total(df); h=read('HSN summary'); h=h[h['HSN'].astype(str).str.upper().str.strip()!='TOTAL']; expected=total(h)
  actual_hsn=df.groupby('HSN')[keys].sum(); supplied_hsn=h.assign(HSN=h['HSN'].astype(str)).groupby('HSN')[keys].sum()
  match=set(actual_hsn.index)==set(supplied_hsn.index) and all(abs(float(actual_hsn.loc[i,k])-float(supplied_hsn.loc[i,k]))<=0.02 for i in actual_hsn.index for k in keys)
  return {'totals':totals,'output_gst':round(sum(totals[k] for k in keys[1:]),2),'hsn_match':bool(match),'rows':rows}
 if kind=='GSTR-3B':
  out=read('Outward supply summary'); out=out[out['Category'].astype(str).str.lower().str.strip()=='outward taxable supplies']
  if out.empty: raise ValueError('Outward taxable supplies row missing')
  totals=total(out); purchases=read('Input tax credit / GSTR-2B'); credit=total(purchases); eligible=sum(num(r,'Eligible ITC') for _,r in purchases.iterrows()); tax=sum(totals[k] for k in keys[1:]);
  if eligible<0 or eligible>sum(credit[k] for k in keys[1:])+0.02: raise ValueError('Invalid eligible ITC')
  return {'totals':totals,'output_gst':round(tax,2),'eligible_itc':round(eligible,2),'estimated_payable':round(max(0,tax-eligible),2),'warning':'Estimate before reverse charge, reversals, interest, cess and ITC utilisation restrictions. CA must verify.'}
 raise ValueError('Automatic calculation is available for GSTR-1 and GSTR-3B only.')

st.set_page_config(page_title='MARK AI PRO',page_icon='📊',layout='wide')
st.markdown("""<style>
.stApp {background:#f5f8fc;color:#14243b} [data-testid="stSidebar"] {background:#eaf2fc} h1,h2,h3 {color:#123e78!important} .block-container {padding-top:2rem;max-width:1400px} [data-testid="stForm"] {background:white;border:1px solid #cdddf0;border-radius:14px;padding:1.2rem} [data-testid="stMetric"] {background:white;border:1px solid #d8e5f4;border-radius:12px;padding:16px} .stButton button,.stFormSubmitButton button,.stDownloadButton button {border-radius:9px;min-height:44px;font-weight:600} [data-testid="stFileUploader"] {background:#f2f7ff;border-radius:8px;padding:8px} </style>""",unsafe_allow_html=True)
services={'Income Tax':['AIS / TIS','Form 26AS','Income and deduction details'],'Salaried ITR':['Form 16','Salary slips','AIS / TIS','Form 26AS','Bank statements','Investment proofs (if applicable)'],'Business ITR':['Bank statements','Sales and purchase registers','Profit and loss account','Balance sheet','Expense details','GST returns (if applicable)','AIS / Form 26AS'],'GST':['GST registration','Sales and purchase records'],'TDS':['TAN details','Deductee details','Challans'],'Audit':['Financial statements','Trial balance','Supporting vouchers'],'Business Advisory':['Business profile','Financial information','Requirement details']}
statuses=['Pending review','In progress','Completed']
import hashlib, hmac, secrets, os
root=Path(__file__).resolve().parent
accounts=root/'mark_accounts.db'
def account_sql(q,args=(),read=False):
 with sqlite3.connect(accounts) as db:
  cur=db.execute(q,args)
  return cur.fetchall() if read else None
account_sql('CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, name TEXT, email TEXT, mobile TEXT, salt TEXT, digest TEXT, role TEXT)')
def password_hash(password,salt):
 return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()
def register(username,name,email,mobile,password,role='Client'):
 salt=secrets.token_hex(16)
 account_sql('INSERT INTO users VALUES (?,?,?,?,?,?,?)',(username,name,email,mobile,salt,password_hash(password,salt),role))
admin_password=os.environ.get('MARK_ADMIN_PASSWORD','')
if admin_password and len(admin_password)>=10 and not account_sql('SELECT username FROM users WHERE username=?',('admin',),True):
 try: register('admin','CA Administrator','','',admin_password,'CA Administrator')
 except sqlite3.IntegrityError: pass
if not st.session_state.get('auth_user'):
 st.title('MARK AI PRO 4.0')
 st.caption('MARK AND ASSOCIATE LLP • Your Digital CA Office')
 _,center,_=st.columns([1,2,1])
 with center:
  mode=st.radio('Welcome',['Login','Sign Up'],horizontal=True)
  with st.form('authentication'):
   if mode=='Sign Up':
    full=st.text_input('Full name'); email=st.text_input('Email address'); mobile=st.text_input('Mobile number')
   username=st.text_input('Username').strip().lower(); password=st.text_input('Password',type='password')
   if mode=='Sign Up': confirm=st.text_input('Confirm password',type='password')
   submit=st.form_submit_button('Login' if mode=='Login' else 'Create Account',type='primary',use_container_width=True)
  if submit:
   if mode=='Sign Up':
    if not full.strip() or '@' not in email or not mobile.strip() or not username.isascii() or not username.replace('_','').isalnum() or len(username)<3 or username=='admin' or len(password)<10 or password!=confirm:
     st.error('Enter all details, a username of at least 3 letters/numbers, and matching passwords of at least 10 characters. Admin is reserved.')
    else:
     try:
      register(username,full.strip(),email,mobile,password);st.session_state.update(auth_user=username,auth_name=full,auth_role='Client');st.rerun()
     except sqlite3.IntegrityError: st.error('Username already exists.')
   else:
    found=account_sql('SELECT name,salt,digest,role FROM users WHERE username=?',(username,),True)
    if found and hmac.compare_digest(password_hash(password,found[0][1]),found[0][2]):
     st.session_state.update(auth_user=username,auth_name=found[0][0],auth_role=found[0][3]);st.rerun()
    else: st.error('Invalid username or password.')
 st.stop()
role=st.session_state.auth_role
user=st.session_state.auth_user
# Isolated client workspaces; administrator can choose a registered client workspace for review.
st.sidebar.title('MARK AI PRO 4.0')
st.sidebar.caption(st.session_state.auth_name+' • '+role)
if st.sidebar.button('Logout'):
 st.session_state.clear();st.rerun()
workspace=user
if role=='CA Administrator':
 options=['admin']+[r[0] for r in account_sql("SELECT username FROM users WHERE role='Client' ORDER BY username",read=True)]
 workspace=st.sidebar.selectbox('Review workspace',options)
 if st.session_state.get('workspace')!=workspace:
  for k in list(st.session_state):
   if k not in ('auth_user','auth_name','auth_role'): del st.session_state[k]
  st.session_state.workspace=workspace
path=root/('mark_demo.db' if workspace=='admin' else 'mark_client_'+hashlib.sha256(workspace.encode()).hexdigest()+'.db')
def sql(q,args=(),read=False):
 with sqlite3.connect(path) as db:
  cur=db.execute(q,args)
  return cur.fetchall() if read else None
sql('CREATE TABLE IF NOT EXISTS enquiries (ref TEXT PRIMARY KEY,enquiry TEXT,service TEXT,status TEXT,created TEXT)')
sql('CREATE TABLE IF NOT EXISTS documents (ref TEXT,service TEXT,items TEXT,PRIMARY KEY(ref,service))')
sql('CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY,name TEXT,due TEXT,status TEXT)')
sql('CREATE TABLE IF NOT EXISTS clients (id TEXT PRIMARY KEY,name TEXT,service TEXT)')
sql('CREATE TABLE IF NOT EXISTS attachments (ref TEXT, category TEXT, name TEXT, content BLOB, PRIMARY KEY(ref,category,name))')
sql('CREATE TABLE IF NOT EXISTS preparations (ref TEXT PRIMARY KEY, details TEXT)')
TYPES=['pdf','xlsx','csv','txt','png','jpg','jpeg']
def save_files(ref,category,files):
 for f in files or []:
  sql('INSERT OR REPLACE INTO attachments VALUES (?,?,?,?)',(ref,category,f.name,f.getvalue()))
def classify(q):
 q=q.lower()
 if 'gst' in q:return 'GST'
 if 'tds' in q:return 'TDS'
 if 'audit' in q:return 'Audit'
 if any(x in q for x in ['business','businessman','self employed','self-employed','proprietor','freelanc']):return 'Business ITR' if any(x in q for x in ['tax','itr','return','file']) else 'Business Advisory'
 if any(x in q for x in ['salary','salaried','employee','form 16']):return 'Salaried ITR'
 if any(x in q for x in ['tax','itr','return']):return 'Income Tax'
 return 'Business Advisory'
def notice(msg):
 st.session_state.notice=msg
 st.rerun()
def reset():
 for k in ['ref','draft','submitted','enquiry_input','initial_files']:st.session_state.pop(k,None)
 st.session_state.notice='New enquiry form is ready.'
def edit():
 st.session_state.submitted=False
 st.session_state.pop('enquiry_input',None)
 st.session_state.notice='You can now edit your enquiry.'
st.title('MARK AND ASSOCIATE LLP')
st.caption('MARK AI PRO • Chartered Accountants • AICA Level 2 Capstone')
st.warning('Demonstration only. Use fictional data. No statutory returns are filed. No confidential information.')
page=st.sidebar.radio('Workspace',['Dashboard','Smart enquiry','Client management','Fee calculator','Track status','GST Return Preparation','TDS Return Preparation'],index=0)
if st.session_state.get('last_page') != page:
 st.session_state.pop('notice',None)
 st.session_state.last_page=page
if 'notice' in st.session_state:st.success(st.session_state.notice)
rows=sql('SELECT * FROM enquiries ORDER BY created DESC',read=True)
refs=[r[0] for r in rows]
if page=='Smart enquiry':
 st.header('Smart enquiry assistant')
 if not st.session_state.get('submitted'):
  with st.form('enquiry_form'):
   q=st.text_area('Describe a fictional client requirement',value=st.session_state.get('draft',''),key='enquiry_input',placeholder='I am a salaried employee and need to file my income tax return.')
   a,b=st.columns([3,1]); files=a.file_uploader('Attach files',type=TYPES,accept_multiple_files=True);submit=b.form_submit_button('Submit',type='primary')
  if submit:
   if not q.strip():st.error('Please enter your requirement before submitting.')
   else:
    ref=st.session_state.get('ref') or 'MARK-'+uuid.uuid4().hex[:8].upper()
    sql('INSERT INTO enquiries VALUES (?,?,?,?,?) ON CONFLICT(ref) DO UPDATE SET enquiry=excluded.enquiry,service=excluded.service',(ref,q.strip(),classify(q),'Pending review',datetime.datetime.now().isoformat(timespec='seconds')))
    save_files(ref,'General',files)
    st.session_state.pop('notice',None);st.session_state.update(ref=ref,draft=q,submitted=True);st.rerun()
 else:
  r=sql('SELECT * FROM enquiries WHERE ref=?',(st.session_state.ref,),True)[0]
  st.success('Thank you! Your enquiry has been submitted successfully.')
  st.metric('Reference number',r[0]);st.info(f'Suggested service: {r[2]} | Status: {r[3]}')
  st.write(r[1]);st.subheader('Documents for your requirement')
  with st.form('attachments_'+r[0]):
   uploads={d:st.file_uploader(d,type=TYPES,accept_multiple_files=True,key=r[0]+d) for d in services.get(r[2],services['Income Tax'])}
   upload=st.form_submit_button('Submit Documents')
  if upload:
   if not any(uploads.values()):st.error('Select at least one file.')
   else:
    for d,fs in uploads.items():save_files(r[0],d,fs)
    st.success('Documents received successfully.')
  for category,name in sql('SELECT category,name FROM attachments WHERE ref=?',(r[0],),True):st.write('Received: '+category+' — '+name)
  a,b=st.columns(2);a.button('Change Enquiry',on_click=edit);b.button('New Enquiry',on_click=reset)
elif page=='Dashboard':
 st.header('Practice dashboard');a,b,c=st.columns(3);a.metric('Total enquiries',len(rows));b.metric('Pending review',sum(r[3]=='Pending review' for r in rows));c.metric('Completed',sum(r[3]=='Completed' for r in rows));st.bar_chart({s:sum(r[2]==s for r in rows) for s in services})
 if st.button('Refresh Dashboard'):notice('Dashboard refreshed successfully.')
elif page=='Client management':
 st.header('Client management')
 with st.form('client',clear_on_submit=True):
  name=st.text_input('Fictional client name');service=st.selectbox('Service',list(services));save=st.form_submit_button('Save Client',type='primary')
 if save:
  if not name.strip():st.error('Enter a client name.')
  else:sql('INSERT INTO clients VALUES (?,?,?)',('CL-'+uuid.uuid4().hex[:8].upper(),name.strip(),service));notice('Client saved successfully.')
 st.dataframe([dict(zip(['Client ID','Name','Service'],r)) for r in sql('SELECT * FROM clients',read=True)])
 st.subheader('Enquiry register');st.dataframe([dict(zip(['Reference','Enquiry','Service','Status','Created'],r)) for r in rows])
 if refs and role=='CA Administrator':
  ref=st.selectbox('Reference',refs);current=next(r[3] for r in rows if r[0]==ref)
  with st.form('status_'+ref):
   status=st.selectbox('Update status',statuses,index=statuses.index(current));save=st.form_submit_button('Save Status')
  if save:sql('UPDATE enquiries SET status=? WHERE ref=?',(status,ref));notice('Status updated successfully: '+status)
  prep=sql('SELECT details FROM preparations WHERE ref=?',(ref,),True)
  if prep:st.json(json.loads(prep[0][0]))
  for i,(category,name,content) in enumerate(sql('SELECT category,name,content FROM attachments WHERE ref=?',(ref,),True)):
   st.download_button('Download '+category+' — '+name,content,file_name=name,key='download_'+ref+str(i))
  buf=io.StringIO();w=csv.writer(buf);w.writerow(['Reference','Enquiry','Service','Status','Created']);w.writerows(rows);st.download_button('Export CSV',buf.getvalue(),'enquiries.csv','text/csv',on_click=lambda: st.session_state.update(notice='Enquiry report prepared for download.'))
 else:st.info('Status updates and attachment review are available to the CA administrator.')
elif page=='Fee calculator':
 st.header('Professional fee estimate')
 with st.form('fees'):
  fee=st.number_input('Base fee (INR)',min_value=0.0,value=1000.0);rate=st.number_input('Applicable GST (%)',min_value=0.0,max_value=100.0,value=18.0);calc=st.form_submit_button('Calculate Fees',type='primary')
 if calc:st.session_state.estimate=(fee,rate)
 if 'estimate' in st.session_state:st.success('Fee calculation completed successfully.')
 if 'estimate' in st.session_state:
  fee,rate=st.session_state.estimate;a,b,c=st.columns(3);a.metric('Base fee',f'₹{fee:,.2f}');b.metric('GST',f'₹{fee*rate/100:,.2f}');c.metric('Total estimate',f'₹{fee*(1+rate/100):,.2f}')
 st.caption('Illustrative estimate, not a tax invoice.')
elif page=='Track status':
 st.header('Track enquiry status')
 with st.form('track'):
  ref=st.text_input('Enter reference number',value=st.session_state.get('ref',''));go=st.form_submit_button('Track Enquiry',type='primary')
 if go:
  r=sql('SELECT * FROM enquiries WHERE ref=?',(ref.strip().upper(),),True)
  if r:st.success('Enquiry found successfully. Status: '+r[0][3]);st.write('Service: '+r[0][2]);st.write('Created: '+r[0][4])
  else:st.error('Reference not found. Check the reference number.')


elif page in ['GST Return Preparation','TDS Return Preparation']:
 import pandas as pd
 import re
 gst=page.startswith('GST')
 st.header(page);st.caption('Illustrative preparation worksheet for CA review, not an official filing utility.')
 st.subheader('Step 1 — Return details')
 a,b,c=st.columns(3)
 kind=a.selectbox('Return type',['GSTR-1','GSTR-3B','GSTR-9'] if gst else ['24Q','26Q','27Q'])
 fy=b.selectbox('Financial year',['2026–27','2025–26','2024–25'])
 period=c.selectbox('Return period',['Annual'] if kind=='GSTR-9' else (['Q1','Q2','Q3','Q4'] if not gst else ['April','May','June','July','August','September','October','November','December','January','February','March','Q1','Q2','Q3','Q4']))
 specs={
 'GSTR-1':(['Recipient GSTIN','Invoice number','Invoice date','Supply category','Place of supply','HSN/SAC','Taxable value','GST rate','IGST','CGST','SGST','Cess'],['B2B invoices','B2C sales','Credit/debit notes','HSN summary']),
 'GSTR-3B':(['Supply / ITC category','Taxable value','IGST','CGST','SGST','Cess'],['Outward supply summary','Input tax credit / GSTR-2B','Reverse charge details','Tax payment details']),
 'GSTR-9':(['Annual reconciliation category','Taxable value','IGST','CGST','SGST','Cess'],['Annual turnover','Annual ITC','Tax paid details','Annual reconciliation']),
 '24Q':(['Employee PAN','Employee name','Payment date','Salary amount','TDS deducted','TDS deposited','Challan reference'],['Employee PAN details','Salary register','TDS deduction details','Challans','Salary and deduction particulars']),
 '26Q':(['Deductee PAN','Deductee name','Payment date','TDS section','Payment amount','TDS rate','TDS deducted','TDS deposited','Challan reference'],['Deductee PAN details','Payment and expense details','TDS sections','TDS deduction details','Challans']),
 '27Q':(['Deductee PAN / tax ID','Deductee name','Country','Payment date','TDS section','Payment amount','TDS rate','Treaty details','TDS deducted','TDS deposited','Challan reference'],['Non-resident details','Payment details','Tax rates and treaty details','TDS deduction details','Challans'])}
 cols,docs=specs[kind]
 with st.form('prep_'+kind):
  a,b=st.columns(2)
  name=a.text_input('Registered business name' if gst else 'Deductor name')
  ident=b.text_input('GSTIN' if gst else 'TAN')
  st.write('Enter return particulars (add rows as needed)')
  data=st.data_editor(pd.DataFrame(columns=cols),num_rows='dynamic',key='grid_'+kind)
  if not gst:
   st.write('Challan particulars');challans=st.data_editor(pd.DataFrame(columns=['BSR code','Deposit date','Challan serial number','Tax amount','Interest','Fee']),num_rows='dynamic',key='challan_'+kind)
  notes=st.text_area('Additional information / reconciliation notes')
  st.subheader('Step 2 — Upload supporting documents')
  upload_cols=st.columns(2)
  uploads={d:upload_cols[i%2].file_uploader(d,type=TYPES,accept_multiple_files=True,key=kind+d) for i,d in enumerate(docs)}
  preview=st.form_submit_button('Calculate & Preview') if gst and kind!='GSTR-9' else False
  go=st.form_submit_button('Submit for CA Review',type='primary')
 calculation=None
 if gst and kind!='GSTR-9' and (preview or go):
  try:
   calculation=gst_calculate(kind,uploads,ident.strip()[:2])
   st.subheader('Step 3 — GST calculation result')
   st.table(pd.DataFrame([calculation['totals']]))
   st.metric('Output GST',f"₹{calculation['output_gst']:,.2f}")
   if 'rows' in calculation:
    st.dataframe(pd.DataFrame(calculation['rows']))
    if calculation['hsn_match']: st.success('HSN totals match invoice and note totals.')
    else: st.warning('HSN mismatch: CA review required.')
   else:
    st.metric('Eligible ITC',f"₹{calculation['eligible_itc']:,.2f}")
    st.metric('Estimated net GST payable',f"₹{calculation['estimated_payable']:,.2f}")
    st.warning(calculation['warning'])
   st.session_state['gst_report_'+kind]=json.dumps(calculation,indent=2)
  except Exception as e:
   st.error('Calculation could not be completed: '+str(e))
   st.session_state.pop('gst_report_'+kind,None)
 if gst and st.session_state.get('gst_report_'+kind):
  st.download_button('Download last calculation report',st.session_state['gst_report_'+kind],kind+'_calculation.json','application/json')
 if go:
  ident=ident.strip().upper()
  valid=re.fullmatch(r'[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]' if gst else r'[A-Z]{4}[0-9]{5}[A-Z]',ident)
  if not name.strip() or not valid:st.error('Enter a name and valid-format GSTIN or TAN.')
  elif gst and kind!='GSTR-9' and calculation is None:st.error('Complete a successful calculation before submitting.')
  elif data.dropna(how='all').empty and not any(uploads.values()):st.error('Enter return particulars or attach supporting documents.')
  else:
   ref='MARK-'+uuid.uuid4().hex[:8].upper()
   details={'return':kind,'financial_year':fy,'period':period,'name':name,'identifier':ident,'particulars':json.loads(data.to_json(orient='records')),'notes':notes}
   if calculation is not None:details['calculation']=calculation
   if not gst:details['challans']=json.loads(challans.to_json(orient='records'))
   sql('INSERT INTO enquiries VALUES (?,?,?,?,?)',(ref,kind+' preparation: '+name,'GST' if gst else 'TDS','Pending review',datetime.datetime.now().isoformat(timespec='seconds')))
   sql('INSERT INTO preparations VALUES (?,?)',(ref,json.dumps(details)))
   for d,fs in uploads.items():save_files(ref,d,fs)
   st.session_state['prep_result_'+kind]=ref
 ref=st.session_state.get('prep_result_'+kind)
 if ref:
  st.success('Thank you! Your return preparation has been submitted for CA review. No statutory return has been filed.')
  st.metric('Reference number',ref)
  detail=sql('SELECT details FROM preparations WHERE ref=?',(ref,),True)[0][0]
  st.download_button('Download preparation summary',detail,ref+'.json','application/json')
