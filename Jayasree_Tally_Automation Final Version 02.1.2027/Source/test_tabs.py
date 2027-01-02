from engine import *
from pathlib import Path
import os
with scratch() as tmp:
 os.environ['LOCALAPPDATA']=tmp
 import app as a
 a.ask.askstring=lambda *args,**kw:'Test fixture'
 a.tk.Tk.mainloop=lambda t:t.update()
 a.session_picker=lambda:['ABC','Staff']
 a.au.snapshot=lambda *args:(_ for _ in ()).throw(ValueError('Tally unavailable'))
 a.pick=lambda:str(Path.cwd()/'Forms/Demo.xlsx')
 def forbidden(*args,**kw):raise AssertionError('Unexpected prompt or write')
 a.yes=forbidden;a.send=forbidden;a.msg.askyesno=forbidden
 a.start()
 try:
  for name in ('Sales','Purchases','Journal'):
   a.choose(name);a.load()
   assert len(a.rows)==2 and not a.checked
   a.tree.selection_set('0')
   a.form=lambda label,row:dict(row,Narration=name+' saved')
   a.edit()
   a.root.update()
   save=next(c for f in a.root.winfo_children() for c in f.winfo_children() if isinstance(c,a.tk.Button) and c.cget('text')=='Save')
   assert save.winfo_ismapped()
   if name=='Sales':save.invoke()
   if name=='Purchases':a.tick(0)
  a.choose('Purchases');assert a.checked=={0,1}
  a.session_picker=lambda:['XYZ','Staff'];a.switch();assert not a.rows
  a.session_picker=lambda:['ABC','Staff'];a.switch();assert len(a.rows)==2
  a.close_app();a.db.close();a.start()
  assert a.k=='Purchases' and len(a.rows)==2
  for name in ('Sales','Journal','Purchases'):
   a.choose(name);assert len(a.rows)==2 and a.rows[0]['Narration']==name+' saved'
   assert bool(a.checked)==(name=='Purchases')
  print('PASS: tab switching, company isolation, manual Save, unticked rows, edits, ticks and restart offline')
 finally:a.db.close();a.root.destroy()
