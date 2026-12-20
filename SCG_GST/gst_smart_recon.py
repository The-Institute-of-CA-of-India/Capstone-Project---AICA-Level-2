"""GST SMART RECON - offline Tkinter desktop application."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from collections import Counter
from decimal import Decimal
from pathlib import Path
import threading, queue
from recon_engine import (FIELDS, REQUIRED, AMOUNTS, STATUSES, guess, read_table, sheet_names, standardise, reconcile, totals, supplier_summary)
from reports import export_excel, export_pdf

BASE=Path(__file__).resolve().parent
NAVY='#18344B'; BG='#EFF3F6'; TEAL='#007F80'

class ImportDialog(tk.Toplevel):
    def __init__(self,parent,path,source):
        super().__init__(parent); self.title('Import '+source); self.transient(parent); self.grab_set()
        self.path=path; self.source=source; self.result=None; self.headers=[]; self.data=[]
        self.geometry('720x690'); self.minsize(650,650)
        frame=ttk.Frame(self,padding=15); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text=Path(path).name,style='Section.TLabel').pack(anchor='w')
        line=ttk.Frame(frame); line.pack(fill='x',pady=8)
        sheets=sheet_names(path); self.sheet=tk.StringVar(value=sheets[0]); self.header=tk.StringVar(value='1')
        ttk.Label(line,text='Sheet').pack(side='left'); ttk.Combobox(line,values=sheets,textvariable=self.sheet,state='readonly',width=24).pack(side='left',padx=7)
        ttk.Label(line,text='Header row').pack(side='left'); ttk.Entry(line,textvariable=self.header,width=5).pack(side='left',padx=7)
        ttk.Button(line,text='Read headings',command=self.load).pack(side='left')
        self.info=ttk.Label(frame,text=''); self.info.pack(anchor='w')
        ttk.Label(frame,text='* Required  |  Unmapped CESS = zero  |  Blank mapped amounts = invalid').pack(anchor='w',pady=5)
        grid=ttk.Frame(frame); grid.pack(fill='x',expand=True)
        self.vars={}; self.combos={}
        for i,f in enumerate(FIELDS):
            ttk.Label(grid,text=f+(' *' if f in REQUIRED else '')).grid(row=i,column=0,sticky='w',pady=2)
            v=tk.StringVar(); c=ttk.Combobox(grid,textvariable=v,state='readonly',width=45); c.grid(row=i,column=1,sticky='ew',padx=15,pady=2)
            self.vars[f]=v; self.combos[f]=c
        grid.columnconfigure(1,weight=1)
        ttk.Label(frame,text='Map one invoice per row; choose an invoice-level data sheet.').pack(anchor='w',pady=6)
        buttons=ttk.Frame(frame); buttons.pack(fill='x'); ttk.Button(buttons,text='Cancel',command=self.destroy).pack(side='right'); ttk.Button(buttons,text='Import mapped rows',style='Primary.TButton',command=self.accept).pack(side='right',padx=8)
        self.loaded=None; self.load()
    def load(self):
        try:
            self.headers,self.data=read_table(self.path,self.sheet.get(),int(self.header.get()))
            opts=['']+self.headers; auto=guess(self.headers)
            for f,c in self.combos.items(): c['values']=opts; self.vars[f].set(auto[f])
            self.loaded=(self.sheet.get(),self.header.get())
            self.info.config(text=f'{len(self.data):,} nonblank data rows loaded')
        except Exception as e: messagebox.showerror('Import error',str(e),parent=self)
    def accept(self):
        try:
            if self.loaded!=(self.sheet.get(),self.header.get()): raise ValueError('Click Read headings after changing sheet or header.')
            if not self.data: raise ValueError('No data rows.')
            self.result=standardise(self.data,{f:v.get() for f,v in self.vars.items()},self.source,self.path,self.sheet.get()); self.destroy()
        except Exception as e: messagebox.showerror('Mapping error',str(e),parent=self)

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.title('GST SMART RECON | ICAI AICA Level 2'); self.geometry('1280x800'); self.minsize(920,630); self.configure(bg=BG)
        style=ttk.Style(self); style.theme_use('clam')
        style.configure('.',font=('Segoe UI',10)); style.configure('TFrame',background=BG); style.configure('TLabel',background=BG,foreground=NAVY)
        style.configure('Section.TLabel',font=('Segoe UI',13,'bold')); style.configure('Primary.TButton',background=TEAL,foreground='white',padding=7); style.map('Primary.TButton',background=[('active','#006568')])
        style.configure('TButton',padding=5); style.configure('Treeview',rowheight=26,background='white',fieldbackground='white',foreground=NAVY); style.configure('Treeview.Heading',font=('Segoe UI',10,'bold'),background='#DCE7ED',foreground=NAVY)
        self.inputs={}; self.results=[]; self.run_info=None; self.busy=False; self.pending=queue.Queue()
        banner=tk.Frame(self,bg=NAVY,padx=18,pady=13); banner.pack(fill='x')
        tk.Label(banner,text='GST SMART RECON',font=('Segoe UI',23,'bold'),fg='white',bg=NAVY).pack(side='left')
        tk.Label(banner,text='GSTR-2B  /  PURCHASE REGISTER',font=('Segoe UI',10),fg='#A9D8DC',bg=NAVY).pack(side='right')
        main=ttk.Frame(self,padding=14); main.pack(fill='both',expand=True)
        config=ttk.Frame(main); config.pack(fill='x')
        self.client=tk.StringVar(value='Demo Entity'); self.period=tk.StringVar(value='April 2026'); self.amount=tk.StringVar(value='1.00'); self.days=tk.StringVar(value='0'); self.sim=tk.StringVar(value='85')
        for i,(label,var,w) in enumerate([('Entity',self.client,23),('Period label',self.period,17),('Amount tolerance (Rs.)',self.amount,10),('Date tolerance (days)',self.days,8),('Similarity %',self.sim,8)]):
            block=ttk.Frame(config); block.pack(side='left',padx=(0,12)); ttk.Label(block,text=label).pack(anchor='w'); ttk.Entry(block,textvariable=var,width=w).pack(anchor='w')
        files=ttk.Frame(main); files.pack(fill='x',pady=10)
        self.file_labels={}
        for source,caption in [('PR','Purchase Register'),('2B','GSTR-2B')]:
            block=ttk.Frame(files); block.pack(side='left',fill='x',expand=True,padx=(0,8)); ttk.Button(block,text='Import '+caption,command=lambda s=source:self.select(s)).pack(anchor='w'); label=ttk.Label(block,text='Not loaded'); label.pack(anchor='w'); self.file_labels[source]=label
        ttk.Button(files,text='Load dummy sample',command=self.demo).pack(side='left',padx=5)
        self.run_btn=ttk.Button(files,text='Reconcile',style='Primary.TButton',command=self.run); self.run_btn.pack(side='left')
        self.cards=ttk.Frame(main); self.cards.pack(fill='x',pady=(2,10)); self.card_values={}
        for key,label in [('pr','PR known tax'),('g2b','2B known tax'),('diff','PR minus 2B'),('matched','Exact + tolerance'),('review','Other results')]:
            card=tk.Frame(self.cards,bg='white',highlightthickness=1,highlightbackground='#D9E3E8',padx=10,pady=8); card.pack(side='left',fill='both',expand=True,padx=(0,5))
            tk.Label(card,text=label,bg='white',fg='#50677A',font=('Segoe UI',10)).pack(anchor='w')
            v=tk.StringVar(value='—'); tk.Label(card,textvariable=v,bg='white',fg=NAVY,font=('Segoe UI',17,'bold')).pack(anchor='w'); self.card_values[key]=v
        self.nb=ttk.Notebook(main); self.nb.pack(fill='both',expand=True)
        tab=ttk.Frame(self.nb,padding=8); self.nb.add(tab,text='Invoice results')
        bar=ttk.Frame(tab); bar.pack(fill='x',pady=(0,7))
        self.filter=tk.StringVar(value='All'); self.search=tk.StringVar(); self.decision=tk.StringVar(value='All decisions')
        ttk.Combobox(bar,textvariable=self.filter,values=('All',)+STATUSES,state='readonly',width=23).pack(side='left')
        ttk.Combobox(bar,textvariable=self.decision,values=('All decisions','Pending','Approved','Rejected','Reviewed'),state='readonly',width=15).pack(side='left',padx=6)
        ttk.Label(bar,text='Search').pack(side='left'); ttk.Entry(bar,textvariable=self.search,width=24).pack(side='left',padx=6)
        ttk.Button(bar,text='Review selected',command=self.review).pack(side='right')
        cols=('Status','GSTIN','PR invoice','2B invoice','PR tax','2B tax','Difference','Decision','Reason')
        self.tree=self.make_tree(tab,cols,[170,150,120,120,110,110,110,100,260]); self.tree.bind('<Double-1>',lambda e:self.review())
        for s in STATUSES:
            self.tree.tag_configure(s,background='#E4F3EB' if s=='Exact match' else '#FDF0D8' if s in ('Suggested match','Within tolerance','Duplicate / ambiguous','Amendment review') else '#FCE9E8' if s in ('Invalid data','Amount / date mismatch') else 'white')
        for v in (self.filter,self.search,self.decision): v.trace_add('write',lambda *_:self.refresh())
        tab2=ttk.Frame(self.nb,padding=8); self.nb.add(tab2,text='Supplier summary'); self.sup=self.make_tree(tab2,('GSTIN','PR rows','2B rows','PR known tax','2B known tax','Difference','Statuses'),[160,85,85,130,130,130,380])
        tab3=ttk.Frame(self.nb,padding=8); self.nb.add(tab3,text='Dashboard'); self.chart=tk.Canvas(tab3,bg='white',highlightthickness=0); self.chart.pack(fill='both',expand=True); self.chart.bind('<Configure>',lambda e:self.draw_chart())
        footer=ttk.Frame(main); footer.pack(fill='x',pady=(8,0)); self.status=tk.StringVar(value='Load two source files or try the dummy sample.'); ttk.Label(footer,textvariable=self.status).pack(side='left',fill='x',expand=True)
        ttk.Button(footer,text='Export Excel',command=lambda:self.export('xlsx')).pack(side='right',padx=4); ttk.Button(footer,text='Export PDF',command=lambda:self.export('pdf')).pack(side='right')
    def make_tree(self,parent,cols,widths):
        box=ttk.Frame(parent); box.pack(fill='both',expand=True)
        t=ttk.Treeview(box,columns=cols,show='headings',selectmode='browse')
        y=ttk.Scrollbar(box,orient='vertical',command=t.yview); x=ttk.Scrollbar(box,orient='horizontal',command=t.xview); t.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        y.pack(side='right',fill='y'); x.pack(side='bottom',fill='x'); t.pack(fill='both',expand=True)
        for col,w in zip(cols,widths): t.heading(col,text=col); t.column(col,width=w,minwidth=65,stretch=False)
        return t
    def replace_inputs(self,source,rows,name):
        self.inputs[source]=rows; self.file_labels[source].config(text=f'{name} | {len(rows):,} rows')
        self.results=[]; self.run_info=None; self.update_views()
    def select(self,source):
        if self.busy: return
        path=filedialog.askopenfilename(filetypes=[('Excel / CSV','*.xlsx *.xlsm *.csv')])
        if not path: return
        if self.results and not messagebox.askyesno('Replace results','Importing another file clears the current results and review notes. Continue?'): return
        try:
            dialog=ImportDialog(self,path,source); self.wait_window(dialog)
            if dialog.result is not None: self.replace_inputs(source,dialog.result,Path(path).name)
        except Exception as e: messagebox.showerror('Import',str(e))
    def demo(self):
        if self.busy: return
        if self.results and not messagebox.askyesno('Replace results','Clear current results and load dummy data?'): return
        try:
            for s,name in [('PR','Purchase_Register.xlsx'),('2B','GSTR_2B.xlsx')]:
                path=BASE/'sample_data'/name; sheet=sheet_names(path)[0]; h,d=read_table(path,sheet); self.replace_inputs(s,standardise(d,guess(h),s,path,sheet),name)
            self.client.set('Demo Entity (fictional)'); self.period.set('April 2026'); self.amount.set('1.00'); self.days.set('0'); self.sim.set('85'); self.status.set('Dummy inputs loaded. Click Reconcile.')
        except Exception as e: messagebox.showerror('Demo',str(e))
    def run(self):
        if self.busy: return
        if len(self.inputs)!=2: messagebox.showwarning('Input','Import both files first.'); return
        if self.results and not messagebox.askyesno('Run again','Running again clears review decisions. Continue?'): return
        try:
            a=Decimal(self.amount.get()); d=int(self.days.get()); s=float(self.sim.get())/100
            if not a.is_finite() or a<0 or d<0 or not 0<=s<=1: raise ValueError('Use non-negative tolerances and similarity between 0 and 100.')
            client=self.client.get().strip(); period=self.period.get().strip()
            if not client or not period: raise ValueError('Enter entity and period labels.')
        except Exception as e: messagebox.showerror('Settings',str(e)); return
        self.busy=True; self.run_btn.config(state='disabled'); self.status.set('Reconciling locally…')
        settings=f'Amount tolerance: INR {a} per component | Date tolerance: {d} days | Similarity: {s:.0%}'
        def work():
            try: self.pending.put((reconcile(self.inputs['PR'],self.inputs['2B'],a,d,s),(client,period,settings),None))
            except Exception as e: self.pending.put((None,None,str(e)))
        threading.Thread(target=work,daemon=True).start(); self.after(80,self.poll)
    def poll(self):
        try: rows,info,error=self.pending.get_nowait()
        except queue.Empty: self.after(80,self.poll); return
        self.busy=False; self.run_btn.config(state='normal')
        if error: self.status.set('Run failed; previous results retained.'); messagebox.showerror('Reconcile',error); return
        self.results=rows; self.run_info=info; self.update_views()
    @staticmethod
    def money(v): return 'Unknown' if v is None else f'{v:,.2f}'
    def update_views(self):
        t=totals(self.results); c=Counter(r.status for r in self.results); n=c['Exact match']+c['Within tolerance']
        for k,v in [('pr',self.money(t['pr']['Known ITC'])),('g2b',self.money(t['g2b']['Known ITC'])),('diff',self.money(t['pr']['Known ITC']-t['g2b']['Known ITC'])),('matched',n),('review',len(self.results)-n)]: self.card_values[k].set(v)
        self.sup.delete(*self.sup.get_children())
        for g,tt,cc in supplier_summary(self.results): self.sup.insert('','end',values=(g,tt['pr']['Rows'],tt['g2b']['Rows'],self.money(tt['pr']['Known ITC']),self.money(tt['g2b']['Known ITC']),self.money(tt['pr']['Known ITC']-tt['g2b']['Known ITC']),'; '.join(f'{k}: {v}' for k,v in sorted(cc.items()))))
        self.refresh(); self.draw_chart()
    def refresh(self):
        self.tree.delete(*self.tree.get_children()); visible=0; query=self.search.get().lower()
        for i,r in enumerate(self.results):
            if self.filter.get()!='All' and r.status!=self.filter.get(): continue
            if self.decision.get()!='All decisions' and r.decision!=self.decision.get(): continue
            p,g=r.pr,r.g2b; gst=(p or g).gstin; pt=p.total if p else Decimal(0); gt=g.total if g else Decimal(0)
            hay=' '.join([gst,p.invoice if p else '',g.invoice if g else '',p.supplier if p else '',g.supplier if g else '',r.note,r.flags]).lower()
            if query not in hay: continue
            self.tree.insert('','end',iid=str(i),values=(r.status,gst,p.invoice if p else '—',g.invoice if g else '—',self.money(pt),self.money(gt),self.money(pt-gt if pt is not None and gt is not None else None),r.decision,r.reason),tags=(r.status,)); visible+=1
        t=totals(self.results); self.status.set(f'{visible} of {len(self.results)} result records | PR {t["pr"]["Rows"]} rows / 2B {t["g2b"]["Rows"]} rows | Invalid monetary rows: {t["pr"]["Invalid amounts"]+t["g2b"]["Invalid amounts"]}' if self.run_info else 'Import both files, then reconcile.')
    def draw_chart(self):
        self.chart.delete('all'); c=Counter(r.status for r in self.results); w=max(400,self.chart.winfo_width()); h=max(320,self.chart.winfo_height())
        self.chart.create_text(18,20,text='Reconciliation status • result records',anchor='w',font=('Segoe UI',14,'bold'),fill=NAVY)
        maxcount=max(c.values(),default=1); step=min(39,(h-55)/len(STATUSES))
        for i,s in enumerate(STATUSES):
            y=48+i*step; end=210+(w-265)*c[s]/maxcount
            self.chart.create_text(18,y+9,text=s,anchor='w',fill=NAVY,font=('Segoe UI',10)); self.chart.create_rectangle(210,y,end,y+18,fill=TEAL,outline=''); self.chart.create_text(end+8,y+9,text=str(c[s]),anchor='w',fill=NAVY)
    def review(self):
        if self.busy or not self.tree.selection(): return
        r=self.results[int(self.tree.selection()[0])]
        dialog=tk.Toplevel(self); dialog.title('Review source records'); dialog.transient(self); dialog.grab_set(); dialog.geometry('720x600')
        frame=ttk.Frame(dialog,padding=14); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text=r.status,style='Section.TLabel').pack(anchor='w')
        text=tk.Text(frame,height=17,wrap='word',font=('Consolas',10)); text.pack(fill='both',expand=True,pady=8)
        for side,x in [('Purchase register',r.pr),('GSTR-2B',r.g2b)]:
            text.insert('end',side+'\n')
            if x: text.insert('end',f'{x.ident}\n{x.gstin} | {x.supplier} | {x.invoice} | {x.dt} | {x.kind}\n'+ ' | '.join(f'{f}: {self.money(x.amounts[f])}' for f in AMOUNTS)+'\n')
            else: text.insert('end','No paired source row\n')
            text.insert('end','\n')
        text.insert('end',r.reason+'\n'+r.flags+'\n'); text.configure(state='disabled')
        choices=('Pending','Approved','Rejected','Reviewed') if r.status=='Suggested match' else ('Pending','Reviewed')
        v=tk.StringVar(value=r.decision); ttk.Combobox(frame,textvariable=v,values=choices,state='readonly').pack(anchor='w')
        ttk.Label(frame,text='Review note (required for a decision; not legal ITC approval)').pack(anchor='w',pady=(8,2)); note=tk.Text(frame,height=4,wrap='word'); note.pack(fill='x'); note.insert('1.0',r.note)
        def save():
            n=note.get('1.0','end').strip()
            if v.get()!='Pending' and not n: messagebox.showwarning('Review','Enter a review note.',parent=dialog); return
            r.decision=v.get(); r.note=n; dialog.destroy(); self.refresh()
        ttk.Button(frame,text='Save review',style='Primary.TButton',command=save).pack(anchor='e',pady=10)
    def export(self,kind):
        if self.busy: return
        if not self.run_info: messagebox.showwarning('Export','Reconcile first.'); return
        path=filedialog.asksaveasfilename(defaultextension='.'+kind,filetypes=[(kind.upper(),'*.'+kind)],initialfile='GST_Reconciliation.'+kind)
        if not path: return
        try:
            (export_excel if kind=='xlsx' else export_pdf)(path,self.results,*self.run_info)
            messagebox.showinfo('Report saved',path)
        except Exception as e: messagebox.showerror('Export failed',str(e))
if __name__=='__main__':
    App().mainloop()
