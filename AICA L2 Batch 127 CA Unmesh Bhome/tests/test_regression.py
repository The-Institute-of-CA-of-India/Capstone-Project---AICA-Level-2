"""Repeatable Build 5 checks: isolated temporary DB and local HTTP, never user data."""
import csv, http.cookiejar, io, json, os, re, sys, tempfile, threading, unittest
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import build_opener, HTTPCookieProcessor, Request
from urllib.error import HTTPError
from decimal import Decimal
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

class Session:
    def __init__(self,base):
        self.base=base;self.jar=http.cookiejar.CookieJar();self.opener=build_opener(HTTPCookieProcessor(self.jar))
    def call(self,path,data=None,referer=None):
        headers={}
        if referer:headers['Referer']=self.base+referer
        if data is not None:
            data=dict(data);data.setdefault('csrf',next((x.value for x in self.jar if x.name=='aica5'),''));data=urlencode(data).encode()
        try:
            with self.opener.open(Request(self.base+path,data=data,headers=headers),timeout=15) as r:return r.status,r.read(),r.geturl(),r.headers
        except HTTPError as e:return e.code,e.read(),e.geturl(),e.headers
    def login(self,name):return self.call('/login',{'name':name,'password':'AicaDemo!2026'})
    def get(self,path):return self.call(path)
    def post(self,path,data,referer=None):return self.call(path,data,referer)

class Build5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();os.environ['AICA_DATA']=cls.tmp.name
        import run_app as app
        cls.app=app;app.init()
        class Quiet(app.Handler):
            def log_message(self,*args):pass
        cls.server=app.ThreadingHTTPServer(('127.0.0.1',0),Quiet);cls.base=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.admin=Session(cls.base);cls.admin.login('admin')
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.tmp.cleanup()
    def html(self,res,contains=None):
        self.assertEqual(res[0],200,res[1][:900]);t=res[1].decode();self.assertNotIn('Unable to complete this action',t)
        if contains:self.assertIn(contains,t)
        return t
    def test_01_seed(self):
        with self.app.db() as c:
            counts=dict(c.execute('select status,count(*) from proposals group by status'));self.assertEqual(counts,{s:8 for s in self.app.STAT});self.assertEqual(c.execute('select count(*) from groups').fetchone()[0],3);self.assertEqual(c.execute('select count(*) from contacts').fetchone()[0],20);self.assertEqual(c.execute("select count(*) from proposals where inactive_request<>''").fetchone()[0],8);self.assertEqual(c.execute("select count(*) from tender_items where label='Bid bond'").fetchone()[0],8)
    def test_02_accounts_roles(self):
        for user in ['admin','partner','partner2','manager','manager2','user','user2']:
            with self.subTest(user=user):
                s=Session(self.base);t=self.html(s.login(user),'BUILD #7');self.assertIn('class=ticker',t);self.assertEqual('/admin' in t,user=='admin')
                if user.startswith('user'):self.assertEqual(s.get('/reports')[0],400);self.assertNotIn('Excel (.xlsx)',t)
                elif user!='admin':self.assertEqual(s.get('/admin')[0],400)
    def test_03_all_dashboard_views(self):
        for mode in ['all','active','followup','expiring','approval','inactive','won','lost','manager','snoozed']:
            with self.subTest(mode=mode):
                t=self.html(self.admin.get('/?filter='+mode),'aria-current="page"');self.assertEqual(t.count('aria-current="page"'),1);self.assertIn('class=ticker',t)
        t=self.html(self.admin.get('/?filter=snoozed'),'Snoozed to');self.assertIn('14 proposal(s)',t)
    def test_04_manager_and_group_filters(self):
        s=Session(self.base);s.login('partner');t=self.html(s.get('/?filter=manager&manager=4&group=Al+Hajar+Group'),'Manager workload')
        with self.app.db() as c:ids={r[0] for r in c.execute("select p.id from proposals p join clients cl on cl.id=p.client where partner=2 and manager=4 and grp='Al Hajar Group'")}
        self.assertEqual({int(i) for i in re.findall(r'class=recordSelect value=(\d+)',t)},ids)
        self.assertNotIn('/admin',t)
    def test_05_master_and_kyc(self):
        s=Session(self.base);s.login('manager');t=self.html(s.get('/clients'),'Group master');self.assertIn('Additional contacts',t)
        res=s.post('/group',{'name':'QA Group','inline':'1'});self.assertEqual(res[0],200);gid=json.loads(res[1])['id']
        res=s.post('/client',{'name':'QA Test Entity LLC','group_id':gid,'contact':'Demo QA','email':'qa@example.invalid','inline':'1'});self.assertEqual(res[0],200);cid=json.loads(res[1])['id']
        self.assertEqual(s.post('/client',{'name':'QA Test Entity LLC','inline':'1'})[0],400)
        self.assertEqual(s.post('/kyc',{'id':cid,'kyc':'Yes'})[0],400)
        self.html(s.post('/kyc',{'id':cid,'kyc':'Yes','kyc_date':self.app.today()}),'Completed as per firm policy')
        self.html(s.post('/kyc',{'id':cid,'kyc':'Pending'}),'Client master')
        self.html(s.post('/contact',{'id':cid,'name':'QA Second Contact'}),'QA Second Contact')
        with self.app.db() as c:r=c.execute('select * from clients where id=?',(cid,)).fetchone();self.assertEqual(r['group_id'],gid);self.assertEqual(r['kyc_date'],'')
    def new_intake(self,s,**overrides):
        f=dict(id=0,version=0,stage='intake',client=1,partner=2,manager=3,service='Audit',period_from=f'{self.app.now().year}-01-01',period_to=f'{self.app.now().year}-12-31',received=self.app.today(),engagement_nature='Recurring',back='/?filter=won&manager=3',notes='QA new proposal',initial_tender='Bid bond',initial_bond_amount='100',initial_tender_due=self.app.today());f.update(overrides);return s.post('/stage',f)
    def test_06_lifecycle_and_back(self):
        self.assertEqual(self.new_intake(self.admin,period_from='')[0],400)
        self.assertEqual(self.new_intake(self.admin,initial_bond_amount='')[0],400)
        res=self.new_intake(self.admin);t=self.html(res,'Proposal created — Shift to Commercials');pid=int(parse_qs(urlsplit(res[2]).query)['id'][0]);self.assertIn('Go Back',t)
        t=self.html(self.admin.get(f'/edit?id={pid}&section=commercial'),'Save commercial draft');self.assertIn('class=ticker',t)
        f=dict(id=pid,version=0,stage='commercial',fee='10,000',discount='0',currency='OMR',rate='1',cost='6,000',payout='1000',payout_currency='OMR',payout_rate='1',reimb_type='None',reimb='0',vat='5%',back='/?filter=won&manager=3')
        self.assertEqual(self.admin.post('/stage',{**f,'fee':'not-a-number'})[0],400)
        self.html(self.admin.post('/stage',f),'Saved')
        self.html(self.admin.get(f'/edit?id={pid}&section=submission'),'Record original submission')
        self.html(self.admin.post('/stage',dict(id=pid,version=1,stage='submit',sent=self.app.today(),back='/?filter=won&manager=3')),'Submitted revision history')
        self.html(self.admin.post('/stage',dict(id=pid,version=2,stage='revision',sent=self.app.today(),fee='10000',discount='500',vat='5',change_note='Negotiation 1',back='/?filter=won&manager=3')),'Submitted revision history')
        self.assertEqual(self.admin.post('/stage',dict(id=pid,version=3,stage='outcome',status='Won',final_fee=''))[0],400)
        r=self.admin.post('/stage',dict(id=pid,version=3,stage='outcome',status='Won',final_fee='9000',back='/?filter=won&manager=3',back_after='1'));self.html(r,'Won proposals');self.assertEqual(urlsplit(r[2]).query,'filter=won&manager=3')
        with self.app.db() as c:p=c.execute('select * from proposals where id=?',(pid,)).fetchone();self.assertEqual(p['status'],'Won');self.assertEqual(c.execute('select count(*) from revisions where pid=?',(pid,)).fetchone()[0],2);self.assertFalse(c.execute('select 1 from locks where pid=?',(pid,)).fetchone())
    def test_07_inactivity_and_reminder(self):
        manager=Session(self.base);manager.login('manager');self.html(manager.post('/inactive_request',{'id':1,'reason':'QA test','return':'/?filter=approval'}),'Inactivity approvals');self.html(self.admin.post('/inactive_decide',{'id':1,'decision':'approve','return':'/?filter=inactive'}),'Inactive proposals')
        with self.app.db() as c:r=c.execute('select * from reminders where pid=17 and done=0 limit 1').fetchone();old=r['due'];rid=r['id']
        self.html(self.admin.post('/reminder',{'id':rid,'action':'day','return':'/?filter=snoozed'}),'Snoozed reminders')
        with self.app.db() as c:r=c.execute('select * from reminders where id=?',(rid,)).fetchone();self.assertEqual(r['due'],old);self.assertTrue(r['snoozed_until'])
    def test_08_scoped_exports(self):
        s=Session(self.base);s.login('partner');dash=self.html(s.get('/?filter=lost&manager=3'),'Lost proposals');ids=re.findall(r'class=recordSelect value=(\d+)',dash);self.assertTrue(ids)
        r=s.get('/export?filter=lost&manager=3');self.assertEqual(r[0],200);rows=list(csv.reader(io.StringIO(r[1].decode('utf-8-sig'))));self.assertEqual(len(rows)-5,len(ids));self.assertTrue(all(row[4]=='Lost' and row[6]=='manager' for row in rows[5:]))
        r=s.get('/xlsx?filter=lost&manager=3&scope=selected&ids='+ids[0]);self.assertEqual(r[0],200);from openpyxl import load_workbook;w=load_workbook(io.BytesIO(r[1]));self.assertEqual(w.active.max_row,6);self.assertTrue(isinstance(w.active['O6'].value,(int,float)))
        r=s.get('/pdf?filter=lost');self.assertEqual(r[0],200);self.assertTrue(r[1].startswith(b'%PDF'))
    def test_09_locks_and_junior(self):
        s=Session(self.base);s.login('partner');t=self.html(s.get('/edit?id=17&section=activity'),'Go Back');t=self.html(self.admin.get('/edit?id=17&section=commercial'),'Read-only view');self.html(s.post('/release',{'id':17,'return':'/?filter=followup'}),'Follow-ups');self.html(self.admin.get('/edit?id=17&section=commercial'),'Step 2');self.html(self.admin.post('/release',{'id':17,'return':'/'}),'Proposal dashboard')
        j=Session(self.base);j.login('user');self.assertEqual(j.get('/edit?id=2')[0],400);self.assertEqual(j.post('/stage',{'id':17,'stage':'commercial'})[0],400);self.html(j.get('/edit?id=17'),'Chronological handover timeline');self.html(j.post('/comm',{'id':17,'mode':'Call','notes':'Junior update','next_date':self.app.today(),'return':'/'}),'Assigned work')
    def test_10_ticker_and_assets(self):
        for route in ['/','/new','/clients','/reports','/admin','/view?id=17&section=commercial']:
            with self.subTest(route=route):t=self.html(self.admin.get(route),'id=tickerSpeed');self.assertEqual(t.count('class=ticker data-user'),1)
        self.html(self.admin.get('/ticker'),'LIVE ALERTS');self.assertEqual(self.admin.get('/ui.js')[0],200);self.assertEqual(self.admin.get('/ui.css')[0],200)
    def test_11_economics(self):
        p=dict(fee='10000',discount='0',rate='1',cost='6000',payout='1000',payout_rate='1',reimb_type='None',reimb='0',vat='5',final_fee='9000');e=self.app.economics(p);self.assertEqual(e['nfr'],Decimal('9000'));self.assertEqual(e['recovery'],Decimal('150'));self.assertEqual(e['contribution'],Decimal('3000'));self.assertEqual(e['margin'].quantize(Decimal('.01')),Decimal('33.33'));self.assertEqual(e['vat'],Decimal('500'))
if __name__=='__main__':unittest.main(verbosity=2)
