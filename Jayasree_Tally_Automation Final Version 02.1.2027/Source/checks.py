from engine import *
from pathlib import Path
def run(base):
 cfg={p+' '+n:p+' '+n for p in ['Input','Output'] for n in ['CGST','SGST','IGST','Cess']}
 for k in fields:
  data=read(str(base/'Forms/Demo.xlsx'),k)
  assert len(data)==2,(k,len(data))
  vs=build(k,data,cfg)
  assert len(vs)==1 and sum(v[1] for v in vs[0]['lines'] if v[1]>0)==(250 if k=='Journal' else 70800)
  E.fromstring(xml('Trial',vs,'TEST'))
 import tkinter as tk
 w=tk.Tk();w.withdraw();w.destroy()
 Path('Passed.txt').write_text('Sales, Purchases, Journal, XML, Tk passed')
if __name__=='__main__':run(Path.cwd())
