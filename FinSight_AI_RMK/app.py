"""FinSight AI – Windows-first desktop financial analysis workbench."""
import sys, threading, tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
try:
    import customtkinter as ctk
except ImportError:
    ctk=None
from engine import analyse, ValidationError, DEFAULT_THRESHOLDS, risks, scenario, validate_thresholds, fmt, cagr, offline_summary
from services import gemini_review, export_excel, export_pdf, approved_packet, send_webhook, ROLES

BASE=Path(getattr(sys,'_MEIPASS', Path(__file__).resolve().parent))
DATA=BASE/'data'
BG='#edf3f6'; NAVY='#17344a'; TEAL='#147e80'; LIGHT='#ffffff'; MUTED='#526879'
class FinSight:
    def __init__(self,root):
        self.root=root; self.a=None; self.thresholds=dict(DEFAULT_THRESHOLDS); self.approval=None; self.busy=False
        self.generation=0; self.scenarios=None; self.tabs={}; self.chart=None
        self.root.title('FinSight AI | Intelligent CFO Assistant')
        width=min(1200,self.root.winfo_screenwidth()-40);height=min(800,self.root.winfo_screenheight()-100)
        self.root.geometry(f'{width}x{height}'); self.root.minsize(960,610)
        style=ttk.Style(); style.theme_use('clam')
        style.configure('.',font=('Segoe UI',10),background=BG,foreground=NAVY)
        style.configure('TFrame',background=BG); style.configure('TLabel',background=BG,foreground=NAVY)
        style.configure('Header.TFrame',background=NAVY); style.configure('Header.TLabel',background=NAVY,foreground='white',font=('Segoe UI',20,'bold'))
        style.configure('Subhead.TLabel',background=NAVY,foreground='#b9dce1',font=('Segoe UI',10))
        style.configure('Title.TLabel',font=('Segoe UI',16,'bold')); style.configure('KPI.TLabel',font=('Segoe UI',19,'bold'),foreground=TEAL,background=LIGHT)
        style.configure('Tile.TFrame',background=LIGHT); style.configure('Tile.TLabel',background=LIGHT,foreground=MUTED)
        style.configure('Accent.TButton',background=TEAL,foreground='white',padding=(12,7)); style.map('Accent.TButton',background=[('active','#0d6668'),('disabled','#acb9be')])
        style.configure('TButton',padding=(11,6)); style.configure('TNotebook.Tab',padding=(12,8),font=('Segoe UI',10,'bold'))
        style.configure('Treeview',rowheight=26,background=LIGHT,fieldbackground=LIGHT,font=('Segoe UI',10))
        style.configure('Treeview.Heading',background='#d7e7ec',foreground=NAVY,font=('Segoe UI',10,'bold'))
        style.map('Treeview',background=[('selected','#2f7182')],foreground=[('selected','white')])
        head=ttk.Frame(root,style='Header.TFrame',padding=(22,14)); head.pack(fill='x')
        ttk.Label(head,text='FinSight AI',style='Header.TLabel').pack(anchor='w')
        ttk.Label(head,text='Intelligent CFO Assistant  |  Python calculates. AI interprets. The Chartered Accountant validates.',style='Subhead.TLabel').pack(anchor='w')
        toolbar=ttk.Frame(root,padding=(16,12)); toolbar.pack(fill='x')
        ttk.Button(toolbar,text='Load sample',style='Accent.TButton',command=lambda:self.load(DATA/'FinSight_Sample_Data.xlsx')).pack(side='left',padx=(0,8))
        ttk.Button(toolbar,text='Import Excel',command=self.choose).pack(side='left',padx=(0,8))
        ttk.Button(toolbar,text='Save blank template',command=self.template).pack(side='left')
        self.company=tk.StringVar(value='No company loaded'); ttk.Label(toolbar,textvariable=self.company,style='Title.TLabel').pack(side='right')
        self.nb=ttk.Notebook(root);self.nb.pack(fill='both',expand=True,padx=16,pady=(0,10))
        for name in ['Dashboard','Validation','Statements','Ratios','Common size','Working capital','DuPont','Risk','What-if','AI & review','Export']:
            f=ttk.Frame(self.nb,padding=14); self.nb.add(f,text=name);self.tabs[name]=f
        self.status=tk.StringVar(value='Load the sample or import the approved Excel template to begin.')
        ttk.Label(root,textvariable=self.status,anchor='w',wraplength=1100,padding=(16,8)).pack(fill='x')
        self.setup_static()
        self.clear_data()
    def set_status(self,s): self.status.set(s)
    def invalidate(self,*_):
        self.approval=None
        self.approval_var.set('Pending CA review')
    def template(self):
        import shutil
        dest=filedialog.asksaveasfilename(defaultextension='.xlsx',initialfile='FinSight_Blank_Template.xlsx',filetypes=[('Excel workbook','*.xlsx')])
        if dest:
            try: shutil.copyfile(DATA/'FinSight_Blank_Template.xlsx',dest); self.set_status('Blank template saved.')
            except Exception as e: messagebox.showerror('Template',str(e))
    def choose(self):
        f=filedialog.askopenfilename(filetypes=[('Excel workbook','*.xlsx')])
        if f: self.load(f)
    def clear_data(self):
        for name in ['Dashboard','Validation','Statements','Ratios','Common size','Working capital','DuPont','Risk']:
            for w in self.tabs[name].winfo_children(): w.destroy()
        if self.chart is not None:
            self.chart.clear(); self.chart=None
        self.scenarios=None
    def load(self,path):
        self.generation+=1; self.a=None;self.invalidate();self.clear_data()
        self.note.delete('1.0','end')
        self.scenario_out.delete(*self.scenario_out.get_children())
        self.company.set('Validating workbook...')
        try: self.a=analyse(path)
        except ValidationError as e:
            self.company.set('Import rejected')
            self.set_status('Validation failed. Correct the workbook; no reports or AI analysis can be generated.')
            f=self.tabs['Validation'];ttk.Label(f,text='Workbook rejected',style='Title.TLabel').pack(anchor='w',pady=(0,10))
            self.table(f,['Validation errors'],[[x] for x in e.errors],first_width=1000)
            self.nb.select(f);return
        except Exception as e:
            self.company.set('Import failed'); messagebox.showerror('Import failed',str(e));return
        self.company.set(self.a.company)
        self.refresh_views()
        self.note.insert('1.0',offline_summary(self.a,self.thresholds))
        self.set_status(f'Validated {len(self.a.checks)} checks. Offline analysis ready; review is pending.')
        self.run_scenario(); self.nb.select(self.tabs['Dashboard'])
    def table(self,parent,headers,rows,first_width=300):
        holder=ttk.Frame(parent);holder.pack(fill='both',expand=True,pady=(7,0))
        tree=ttk.Treeview(holder,columns=[str(i) for i in range(len(headers))],show='headings')
        vs=ttk.Scrollbar(holder,orient='vertical',command=tree.yview);hs=ttk.Scrollbar(holder,orient='horizontal',command=tree.xview)
        tree.configure(yscrollcommand=vs.set,xscrollcommand=hs.set)
        for i,h in enumerate(headers):
            tree.heading(str(i),text=h)
            tree.column(str(i),width=first_width if i==0 else 155,anchor='w' if i==0 else 'e',stretch=True)
        tree.tag_configure('odd',background='#f2f6f8')
        tree.tag_configure('High risk',background='#fbe0dd',foreground='#8c2822')
        tree.tag_configure('Caution',background='#fff1d2',foreground='#76510b')
        tree.tag_configure('Healthy',background='#e3f2e9',foreground='#226646')
        for i,row in enumerate(rows):
            vals=[fmt(v) if isinstance(v,(int,float)) or v is None else str(v) for v in row]
            tag=vals[-1] if vals[-1] in ('High risk','Caution','Healthy') else ('odd' if i%2 else '')
            tree.insert('','end',values=vals,tags=(tag,))
        tree.grid(row=0,column=0,sticky='nsew');vs.grid(row=0,column=1,sticky='ns');hs.grid(row=1,column=0,sticky='ew')
        holder.columnconfigure(0,weight=1);holder.rowconfigure(0,weight=1);return tree
    def heading(self,f,title,caption=''):
        ttk.Label(f,text=title,style='Title.TLabel').pack(anchor='w')
        if caption: ttk.Label(f,text=caption,wraplength=1040).pack(anchor='w',pady=(3,8))
    def matrix(self,f,d,keys=None,years=None):
        years=years or self.a.years; keys=keys or list(d[years[-1]])
        return self.table(f,['Metric / line item']+years,[[k]+[d[y].get(k) for y in years] for k in keys])
    def refresh_views(self):
        a=self.a; y=a.years[-1]; m=a.metrics[y]
        self.dashboard()
        f=self.tabs['Validation'];self.heading(f,'Validation passed',f'{len(a.checks)} checks passed at tolerance 0.0001. Recomputed from input; supplied validation values are not trusted.')
        self.table(f,['Period','Check','Difference (INR lakhs)'],a.checks,first_width=130)
        if a.warnings: ttk.Label(f,text='Warnings: '+' | '.join(a.warnings),wraplength=1020).pack(anchor='w',pady=5)
        f=self.tabs['Statements'];self.heading(f,'Comparative financial statements','INR lakhs; opening balance sheet shown separately.')
        n=ttk.Notebook(f); n.pack(fill='both',expand=True)
        for label,d,ys in [('Balance sheet',a.bs,list(a.bs)),('Profit and loss',a.pl,a.years),('Cash flow',a.cash,a.years)]:
            sub=ttk.Frame(n,padding=4);n.add(sub,text=label);self.matrix(sub,d,years=ys)
        f=self.tabs['Ratios'];self.heading(f,'Ratios and trends','N/A = unavailable; percentages marked %, turnover and coverage in multiples, days as labelled.')
        self.matrix(f,a.metrics)
        f=self.tabs['Common size'];self.heading(f,'Common-size financial statements','P&L as % of revenue; balance sheet as % of total assets.')
        self.matrix(f,a.common_size)
        f=self.tabs['Working capital'];self.heading(f,'Working capital and cash management','365-day convention; turnover uses opening/closing averages.')
        self.matrix(f,a.metrics,['Net working capital','Inventory turnover','Receivables turnover','Payables turnover','Inventory days','Receivable days','Payable days','Operating cycle','Cash conversion cycle','Operating cash flow','Free cash flow','CFO/PAT','CFO margin %','Capex coverage'])
        f=self.tabs['DuPont'];self.heading(f,'DuPont decomposition','ROE = PAT margin × asset turnover × equity multiplier. Unavailable if equity is nonpositive.')
        self.matrix(f,a.metrics,['PAT margin %','Asset turnover','Equity multiplier','DuPont ROE %','ROE %','ROA %','ROCE %'])
        self.risk_view()
    def dashboard(self):
        f=self.tabs['Dashboard'];a=self.a;y=a.years[-1];m=a.metrics[y]
        self.heading(f,'Financial overview',f'{a.company} | {y} | INR lakhs except ratios and percentages')
        cards=ttk.Frame(f);cards.pack(fill='x',pady=(6,12))
        for i,(label,value) in enumerate([('Revenue',fmt(m['Revenue'])),('EBITDA margin',fmt(m['EBITDA margin %'])+'%'),('Current ratio',fmt(m['Current ratio'])+'×'),('Free cash flow',fmt(m['Free cash flow']))]):
            tile=ttk.Frame(cards,padding=12,style='Tile.TFrame');tile.grid(row=0,column=i,sticky='ew',padx=(0,7));cards.columnconfigure(i,weight=1)
            ttk.Label(tile,text=label,style='Tile.TLabel').pack(anchor='w');ttk.Label(tile,text=value,style='KPI.TLabel').pack(anchor='w')
        try:
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            self.chart=Figure(figsize=(10,3.2),dpi=100,facecolor=BG,layout='constrained');axs=self.chart.subplots(1,2)
            xs=a.years
            for k,color in [('Revenue','#147e80'),('EBITDA','#6c8da3'),('PAT','#bb7045')]:
                axs[0].plot(xs,[a.metrics[p][k] for p in xs],marker='o',label=k,color=color)
            axs[0].set_title('Profitability | INR lakhs');axs[0].legend(fontsize=8);axs[0].grid(alpha=.2)
            for k,color in [('EBITDA margin %','#147e80'),('PAT margin %','#bb7045')]:
                axs[1].plot(xs,[a.metrics[p][k] for p in xs],marker='o',label=k,color=color)
            axs[1].set_title('Margins | %');axs[1].legend(fontsize=8);axs[1].grid(alpha=.2)
            canvas=FigureCanvasTkAgg(self.chart,master=f);canvas.draw();canvas.get_tk_widget().pack(fill='both',expand=True)
        except Exception as e:
            ttk.Label(f,text='Chart unavailable; all numerical results remain in Ratios.').pack(anchor='w')
        r=risks(a,self.thresholds)[y]
        ttk.Label(f,text=f'Revenue CAGR: {fmt(cagr(a,"Revenue"))}%    |    Cash conversion cycle: {fmt(m["Cash conversion cycle"])} days    |    Latest risk flags: {sum(v=="High risk" for v in r.values())} high risk, {sum(v=="Caution" for v in r.values())} caution',wraplength=1000).pack(anchor='w',pady=8)
    def risk_view(self):
        f=self.tabs['Risk']
        for w in f.winfo_children(): w.destroy()
        self.heading(f,'Risk assessment','Thresholds are illustrative and configurable; not industry or regulatory benchmarks.')
        ttk.Button(f,text='Edit risk thresholds',command=self.edit_thresholds).pack(anchor='w')
        r=risks(self.a,self.thresholds); y=self.a.years[-1]
        self.table(f,['Metric','Latest value',*self.a.years],[[k,self.a.metrics[y][k]]+[r[p][k] for p in self.a.years] for k in self.thresholds])
    def edit_thresholds(self):
        w=tk.Toplevel(self.root);w.title('Risk thresholds');w.transient(self.root);frame=ttk.Frame(w,padding=16);frame.pack(fill='both',expand=True);entries={}
        for col,label in enumerate(['Metric','Direction','Healthy','Caution']): ttk.Label(frame,text=label).grid(row=0,column=col,padx=6,pady=5)
        for i,(k,(d,h,c)) in enumerate(self.thresholds.items(),1):
            ttk.Label(frame,text=k).grid(row=i,column=0,sticky='w');ttk.Label(frame,text=d).grid(row=i,column=1)
            e1=ttk.Entry(frame,width=10);e2=ttk.Entry(frame,width=10);e1.insert(0,str(h));e2.insert(0,str(c));e1.grid(row=i,column=2,padx=5,pady=4);e2.grid(row=i,column=3,padx=5)
            if d=='sign': e1.configure(state='disabled');e2.configure(state='disabled')
            entries[k]=(d,e1,e2)
        def save():
            try:
                t={k:(d,float(h.get()),float(c.get())) for k,(d,h,c) in entries.items()};validate_thresholds(t)
            except Exception as e: messagebox.showerror('Thresholds',str(e),parent=w);return
            self.thresholds=t; self.generation+=1; self.invalidate()
            self.note.delete('1.0','end'); self.note.insert('1.0',offline_summary(self.a,t))
            self.risk_view()
            for child in self.tabs['Dashboard'].winfo_children(): child.destroy()
            if self.chart is not None: self.chart.clear()
            self.dashboard();w.destroy();self.set_status('Thresholds updated; CA approval reset.')
        ttk.Button(frame,text='Apply thresholds',style='Accent.TButton',command=save).grid(row=8,column=0,columnspan=4,pady=12)
    def setup_static(self):
        f=self.tabs['What-if'];self.heading(f,'What-if simulator','Independent estimates for latest fiscal year. Cash releases are not profit; material savings and margin uplift may overlap. Do not sum indiscriminately.')
        grid=ttk.Frame(f);grid.pack(fill='x');self.inputs=[]
        fields=[('Reduce receivable days',15),('Reduce inventory days',10),('Extend payable days',10),('Material savings %',2),('Interest rate reduction (pp)',1),('EBITDA margin uplift (pp)',2)]
        self.fields=fields;self.scenario_vars=[]
        for i,(label,value) in enumerate(fields):
            r=i//2;c=(i%2)*2
            ttk.Label(grid,text=label).grid(row=r,column=c,sticky='w',padx=6,pady=5);v=tk.StringVar(value=str(value));self.scenario_vars.append(v);e=ttk.Entry(grid,width=12,textvariable=v);e.grid(row=r,column=c+1,padx=8);self.inputs.append(e)
            v.trace_add('write',lambda *_:self.scenario_changed())
        ttk.Button(f,text='Calculate scenario',style='Accent.TButton',command=self.run_scenario).pack(anchor='w',pady=9)
        self.scenario_out=self.table(f,['Independent effect','INR lakhs'],[])
        f=self.tabs['AI & review'];self.heading(f,'AI interpretation and CA review','Offline note is calculated locally. Sending verified data to Gemini is optional and requires explicit consent. AI text is unverified until reviewed.')
        toolbar=ttk.Frame(f);toolbar.pack(fill='x')
        self.role=tk.StringVar(value='Financial analyst');ttk.Combobox(toolbar,textvariable=self.role,values=list(ROLES),state='readonly',width=21).pack(side='left')
        ttk.Label(toolbar,text='Gemini model (optional)').pack(side='left',padx=(12,4));self.model=ttk.Entry(toolbar,width=24);self.model.pack(side='left')
        self.ai_button=ttk.Button(toolbar,text='Ask Gemini',style='Accent.TButton',command=self.ask);self.ai_button.pack(side='left',padx=6)
        ttk.Button(toolbar,text='Restore offline note',command=self.restore).pack(side='left')
        ttk.Label(f,text='Question for Ask Your CFO (optional)').pack(anchor='w',pady=(8,3));self.question=ttk.Entry(f);self.question.pack(fill='x')
        ttk.Label(f,text='Editable review note').pack(anchor='w',pady=(9,3))
        self.note=tk.Text(f,wrap='word',font=('Segoe UI',11),bg='white',fg=NAVY,padx=10,pady=10,undo=True)
        self.note.pack(fill='both',expand=True);self.note.bind('<<Modified>>',self.note_modified)
        bottom=ttk.Frame(f);bottom.pack(fill='x',pady=(10,0))
        self.approval_var=tk.StringVar(value='Pending CA review')
        ttk.Button(bottom,text='Approve reviewed note',style='Accent.TButton',command=self.approve).pack(side='left')
        ttk.Label(bottom,textvariable=self.approval_var).pack(side='left',padx=12)
        f=self.tabs['Export'];self.heading(f,'Approved reporting and delivery','Exports require validated inputs and explicit CA approval. Any change to the review note, thresholds, or scenario resets approval.')
        ttk.Button(f,text='Export management PDF',style='Accent.TButton',command=lambda:self.export('pdf')).pack(anchor='w',pady=6)
        ttk.Button(f,text='Export analysis Excel',command=lambda:self.export('xlsx')).pack(anchor='w',pady=6)
        ttk.Separator(f).pack(fill='x',pady=20)
        ttk.Label(f,text='n8n webhook',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Paste the webhook URL from your own n8n workflow. The approved report is sent as JSON only after confirmation.',wraplength=900).pack(anchor='w',pady=8)
        self.webhook=ttk.Entry(f);self.webhook.pack(fill='x');ttk.Button(f,text='Send approved report',command=self.webhook_send).pack(anchor='w',pady=8)
    def scenario_changed(self):
        self.scenarios=None; self.scenario_out.delete(*self.scenario_out.get_children());self.invalidate()
    def run_scenario(self):
        if not self.a: return
        try:
            x=[float(e.get()) for e in self.inputs];s=scenario(self.a,self.a.years[-1],*x)
        except ValueError as e: messagebox.showerror('Scenario',str(e));return
        self.scenarios={**{label:v for (label,_),v in zip(self.fields,x)},**s}
        self.scenario_out.delete(*self.scenario_out.get_children())
        for k,v in s.items():self.scenario_out.insert('','end',values=(k,fmt(v)))
        self.invalidate()
    def note_modified(self,_):
        if self.note.edit_modified():
            self.note.edit_modified(False);self.invalidate()
    def restore(self):
        if not self.a:return
        self.note.delete('1.0','end');self.note.insert('1.0',offline_summary(self.a,self.thresholds));self.invalidate()
    def ask(self):
        if not self.a: messagebox.showwarning('AI','Load a valid workbook first');return
        if self.busy:return
        if not messagebox.askyesno('External data transmission','Send verified financial metrics and your question to Google Gemini? Use synthetic or explicitly authorised data only. AI output must be independently reviewed.'):return
        self.busy=True; self.ai_button.configure(state='disabled');self.set_status('Requesting Gemini interpretation...')
        a=self.a;t=dict(self.thresholds);r=self.role.get();q=self.question.get();model=self.model.get();g=self.generation
        def worker():
            try: name,answer=gemini_review(a,t,r,q,model,True);result=(name,answer)
            except Exception as e: result=(None, f'{type(e).__name__}: Gemini unavailable. Check API key, model, quota and Internet. Offline figures are unchanged.')
            self.root.after(0,lambda:self.finish_ai(g,result))
        threading.Thread(target=worker,daemon=True).start()
    def finish_ai(self,g,result):
        self.busy=False;self.ai_button.configure(state='normal')
        if g!=self.generation:self.set_status('AI result discarded because the data or thresholds changed.');return
        name,answer=result
        if name:
            self.note.delete('1.0','end');self.note.insert('1.0',f'Gemini draft ({name}) — verify against deterministic metrics before approval.\n\n'+answer);self.invalidate();self.set_status('AI draft ready for CA review.')
        else:self.set_status(answer);messagebox.showwarning('Gemini unavailable',answer)
    def approve(self):
        if not self.a: messagebox.showwarning('Review','Load a valid workbook first');return
        note=self.note.get('1.0','end-1c')
        if not note.strip():messagebox.showwarning('Review','Review note is empty');return
        if messagebox.askyesno('CA approval','Confirm that you personally checked the figures, AI claims (if any), assumptions, and the written note. This is not an audit opinion.'):
            self.note.edit_modified(False);self.approval=(self.generation,note)
            self.approval_var.set('CA review confirmed');self.set_status('Approved for export and optional webhook delivery.')
    def note_approved(self):
        note=self.note.get('1.0','end-1c')
        if not self.a or self.approval!=(self.generation,note):raise PermissionError('Validate input and approve the current review note first.')
        return note
    def export(self,ext):
        try:note=self.note_approved()
        except PermissionError as e:messagebox.showwarning('Approval required',str(e));return
        path=filedialog.asksaveasfilename(defaultextension='.'+ext,initialfile='FinSight_Approved_Report.'+ext,filetypes=[(ext.upper(),'*.'+ext)])
        if not path:return
        try:
            (export_pdf if ext=='pdf' else export_excel)(self.a,self.thresholds,note,True,path,self.scenarios);self.set_status('Report saved: '+path)
        except Exception as e:messagebox.showerror('Export failed',str(e))
    def webhook_send(self):
        try:note=self.note_approved();packet=approved_packet(self.a,self.thresholds,note,True)
        except PermissionError as e:messagebox.showwarning('Approval required',str(e));return
        url=self.webhook.get().strip()
        if not messagebox.askyesno('Send approved report','Send your approved financial metrics and note to the specified webhook? Ensure the receiving workflow and recipients are authorised.'):return
        self.set_status('Sending approved report...')
        def work():
            try:status=send_webhook(url,packet,True);msg=f'Webhook accepted report (HTTP {status}). Confirm delivery in n8n.'
            except Exception as e:msg='Webhook failed. Verify URL, network and active workflow.'
            self.root.after(0,lambda:self.set_status(msg))
        threading.Thread(target=work,daemon=True).start()

def main():
    if ctk:
        ctk.set_appearance_mode('light'); root=ctk.CTk()
    else: root=tk.Tk()
    FinSight(root);root.mainloop()
if __name__=='__main__': main()
