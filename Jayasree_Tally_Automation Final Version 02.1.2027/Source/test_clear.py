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
 source=Path.cwd()/'Forms/Demo.xlsx';original=source.read_bytes()
 a.pick=lambda:str(source)
 def forbidden(*args,**kw):raise AssertionError('Unexpected write')
 a.send=forbidden
 a.start()
 a.root.geometry('1080x650')
 a.root.update()
 buttons={c.cget('text'):c for f in a.root.winfo_children() for c in f.winfo_children() if isinstance(c,a.tk.Button)}
 for n in ['Clear Sheet','Remove rows','Open Excel','Save & Exit']:
  assert buttons[n].winfo_ismapped(),n
 a.choose('Purchases');a.load();a.choose('Sales');a.load()
 launched=[];a.os.startfile=launched.append
 buttons['Open Excel'].invoke();assert launched==[str(source)]
 a.tick(0);a.msg.askyesno=lambda *args,**kw:False
 buttons['Clear Sheet'].invoke();assert len(a.rows)==2
 a.msg.askyesno=lambda *args,**kw:True
 a.draft()
 a.checked.clear();a.checked.add(1);buttons['Remove rows'].invoke();assert len(a.rows)==1
 a.restore_tab();assert len(a.rows)==2
 buttons['Clear Sheet'].invoke();assert not a.rows and not a.src
 assert len(a.get(a.draftkey(),{})['data'])==2
 buttons['Save & Exit'].invoke()
 a.start();assert a.k=='Sales' and not a.rows
 a.choose('Purchases');assert len(a.rows)==2
 a.choose('Sales');a.restore_tab();assert len(a.rows)==2
 assert original==source.read_bytes() and not a.history()
 a.close_app()
 print('Passed: buttons, Excel launch path, cancel, clear, restore, persistence, draft and tab isolation, close and restart.')
