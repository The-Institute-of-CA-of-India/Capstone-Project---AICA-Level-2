from engine import *
import os,copy
from pathlib import Path
with scratch() as tmp:
 os.environ['LOCALAPPDATA']=tmp
 import app as a
 a.session_picker=lambda:['ABC','Test Operator']
 a.ask.askstring=lambda *args,**kw:'Pass12345'
 a.yes=lambda m:True
 a.info=print
 a.tk.Tk.mainloop=lambda t:t.update()
 a.start();a.pick=lambda:str(Path.cwd()/'Forms/Demo.xlsx')
 a.review=lambda *args:True
 a.placement=lambda *args:'replace'
 a.msg.askyesno=lambda *args,**kw:True
 book=[];written=[]
 a.au.snapshot=lambda *args:('ABC-ID',copy.deepcopy(book))
 a.ledgerlist=lambda:None
 a.save=lambda ext:tmp+'/out.'+ext
 def send(doc):
  t=E.fromstring(doc).find('.//VOUCHER');assert t is not None
  change=t.get('ACTION')=='Alter';i=int(t.findtext('MASTERID')) if change else len(book)+1
  if not change:tag(t,'MASTERID',i);tag(t,'VOUCHERNUMBER',i)
  tag(t,'GUID','ABC-'+str(i));tag(t,'ALTERID',len(written)+1)
  if change:book[i-1]=t
  else:book.append(t)
  written.append(t.get('ACTION'));return E.fromstring('<RESPONSE><'+('ALTERED' if change else 'CREATED')+'>1</'+('ALTERED' if change else 'CREATED')+'></RESPONSE>')
 a.send=send
 def states():return [r['status'] for r in a.auditrows]
 try:
  a.choose('Purchases');a.load();assert states()==['New'],(states(),a.lastissue)
  a.rows[0]['Invoice']='001';a.rows[1]['Invoice']='002'
  a.verify_now(strict=True);a.ticknew();assert len(a.checked)==2
  a.savepost();assert states()==['Already posted']*2,states()
  a.markall(True);a.savepost();assert len(written)==2
  book.clear();a.verify_now(strict=True);assert states()==['Missing in Tally']*2
  a.ticknew();assert not a.checked
  a.markall(True);a.msg.askyesno=lambda *args,**kw:False;a.savepost();assert not book
  a.msg.askyesno=lambda *args,**kw:True;a.savepost();assert len(book)==2
  before=copy.deepcopy(book)
  book[0].find('NARRATION').text='Manual';book[0].find('MASTERID').text='567'
  a.verify_now(strict=True);assert states()[0]=='Existing in Tally',states()
  book[0].append(E.Element('ISCANCELLED'));book[0].find('ISCANCELLED').text='Yes'
  a.verify_now(strict=True);assert states()[0]=='Cancelled'
  book[:]=copy.deepcopy(before)
  for x in book[0].findall('ALLLEDGERENTRIES.LIST'):x.find('AMOUNT').text=str(money(x.findtext('AMOUNT'))*2)
  a.verify_now(strict=True);assert states()[0]=='Modified'
  a.tick(0);a.savepost();assert written[-1]=='Alter' and states()[0]=='Already posted'
  book.append(copy.deepcopy(book[1]));book[2].find('MASTERID').text='88'
  a.verify_now(strict=True);assert 'Possible duplicate' in states()
  book.pop();a.rows.pop();a.verify_now(strict=True);assert 'Tally only' in states()
  a.audit_export();assert 'Audit log' in load_workbook(tmp+'/out.xlsx').sheetnames
  book.clear();a.record(a.auditrows[0]['v'],'attempt','Uncertain')
  a.verify_now(strict=True);assert states()==['Unverified']
  a.msg.askyesno=lambda *args,**kw:False
  assert not a.accept_one(a.auditrows[0])
  a.msg.askyesno=lambda *args,**kw:True
  assert a.accept_one(a.auditrows[0]) and not book and a.checked=={0}
  assert states()==['Accepted for retry']
  a.savepost();assert len(book)==1 and states()==['Already posted']
  a.au.snapshot=lambda *args:(_ for _ in ()).throw(ValueError('Disconnected'))
  assert not a.verify_now() and not a.auditrows
  assert a.au.period('Month','14-02-2024')==('20240201','20240229')
  assert a.au.period('Financial year','01-01-2027')==('20260401','20270331')
  print('PASS • all simulated verification, consent, update, receipt, export and period tests')
 finally:a.db.close();a.root.destroy()
