"""AuditLens AI | Offline ledger scrutiny for AICA Level 2.
Run: python auditlens.py. Importing this module does not start the GUI.
"""
from __future__ import annotations
import math, os, queue, threading, traceback
from dataclasses import dataclass, asdict
from pathlib import Path
from datetime import date
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

BASE = Path(__file__).resolve().parent
SAMPLE = BASE / 'Sample_Ledger.xlsx'
FIELDS = ['Transaction ID','Date','Voucher No','Vendor','Invoice No','Ledger','Narration','Amount']
RULES = {'Duplicate invoice':35,'High value':25,'Weekend posting':10,'Round amount':10,'Potential split':25,'Year-end posting':10,'ML anomaly':25}
@dataclass(frozen=True)
class Settings:
    high_value: float = 500000
    round_multiple: float = 10000
    approval_limit: float = 100000
    year_end: str = '2026-03-31'
    year_end_days: int = 7
    contamination: float = .02
    def validate(self):
        if not all(math.isfinite(x) and x > 0 for x in (self.high_value,self.round_multiple,self.approval_limit)):
            raise ValueError('Amounts and multiples must be positive, finite numbers.')
        date.fromisoformat(self.year_end)
        if not 1 <= self.year_end_days <= 90 or not .001 <= self.contamination <= .5:
            raise ValueError('Year-end days must be 1–90 and anomaly proportion 0.1–50%.')

def validate_ledger(raw):
    df=raw.copy(); df.columns=[str(x).strip() for x in df.columns]
    if df.columns.duplicated().any(): raise ValueError('Duplicate column headings.')
    missing=[x for x in FIELDS if x not in df.columns]
    if missing: raise ValueError('Missing columns: '+', '.join(missing))
    df=df[FIELDS].dropna(how='all').reset_index(drop=True)
    if len(df)==0: raise ValueError('No transactions found.')
    if len(df)>100000: raise ValueError('Maximum 100,000 transactions per run.')
    for col in ['Transaction ID','Voucher No','Vendor','Ledger','Invoice No','Narration']:
        df[col]=df[col].fillna('').astype(str).str.strip()
    bad_text=df[['Transaction ID','Voucher No','Vendor','Ledger']].eq('').any(axis=1)
    dates=pd.to_datetime(df['Date'],format='mixed',dayfirst=False,errors='coerce')
    amounts=pd.to_numeric(df['Amount'].astype(str).str.replace(',','',regex=False),errors='coerce')
    bad=bad_text|dates.isna()|amounts.isna()|~np.isfinite(amounts)
    if bad.any(): raise ValueError(f'{int(bad.sum())} invalid row(s). Excel/CSV row numbers: '+', '.join(map(str,(np.flatnonzero(bad.to_numpy())[:12]+2)))+'. Check required text, dates and numeric amounts.')
    if df['Transaction ID'].duplicated().any(): raise ValueError('Transaction ID must be unique. Do not remove duplicate invoices; assign unique transaction IDs.')
    df['Date']=dates.dt.normalize(); df['Amount']=amounts.astype(float).round(2)
    return df

def load_ledger(path):
    path=Path(path)
    if path.suffix.lower()=='.csv': raw=pd.read_csv(path,dtype=str,keep_default_na=False,encoding='utf-8-sig')
    elif path.suffix.lower()=='.xlsx':
        with pd.ExcelFile(path,engine='openpyxl') as book:
            sheet='Ledger' if 'Ledger' in book.sheet_names else book.sheet_names[0]
            raw=pd.read_excel(book,sheet_name=sheet,dtype=object)
    else: raise ValueError('Select an .xlsx or .csv file.')
    return validate_ledger(raw)

def analyse(raw, settings=Settings()):
    settings.validate(); df=validate_ledger(raw); n=len(df)
    a=df['Amount'].abs(); positive=df['Amount']>0
    vendor=df['Vendor'].str.casefold(); invoice=df['Invoice No'].str.casefold(); ledger=df['Ledger'].str.casefold()
    duplicate=(pd.DataFrame({'v':vendor,'i':invoice}).loc[positive & invoice.ne('')].duplicated(keep=False)).reindex(df.index,fill_value=False)
    eligible=positive & a.ge(.7*settings.approval_limit) & a.lt(settings.approval_limit)
    cand=pd.DataFrame({'v':vendor,'d':df['Date'],'a':a}).loc[eligible]
    grp=cand.groupby(['v','d'])['a']; split=(grp.transform('size').ge(2)&grp.transform('sum').ge(settings.approval_limit)).reindex(df.index,fill_value=False)
    end=pd.Timestamp(settings.year_end)
    rules=pd.DataFrame({'Duplicate invoice':duplicate,'High value':a.ge(settings.high_value),'Weekend posting':df['Date'].dt.dayofweek.ge(5),'Round amount':a.ge(settings.round_multiple)&np.isclose(np.mod(a,settings.round_multiple),0,atol=.005,rtol=0),'Potential split':split,'Year-end posting':df['Date'].between(end-pd.Timedelta(days=settings.year_end_days-1),end)})
    # Only numeric behavioural features, no ground-truth labels or rule outputs.
    med=a.groupby(ledger).transform('median').clip(lower=1)
    features=pd.DataFrame({'log_amount':np.log1p(a),'log_relative_amount':np.log1p(a/med),'weekday':df['Date'].dt.dayofweek,'day_of_month':df['Date'].dt.day,'vendor_frequency':vendor.map(vendor.value_counts(normalize=True)),'credit':df['Amount'].lt(0).astype(int)})
    model_status='Isolation Forest disabled: fewer than 20 rows.'
    if n>=20:
        model=IsolationForest(n_estimators=100,contamination=settings.contamination,random_state=42,n_jobs=1)
        labels=model.fit_predict(features); ml=labels==-1; score=-model.decision_function(features)
        model_status=f'Isolation Forest: 100 trees, seed 42, target anomaly rate {settings.contamination:.1%}.'
    else: ml=np.zeros(n,dtype=bool); score=np.zeros(n)
    rules['ML anomaly']=ml
    df['Risk Score']=sum(rules[k].astype(int)*v for k,v in RULES.items()).clip(upper=100)
    df['Risk']=np.select([df['Risk Score'].ge(50),df['Risk Score'].ge(25),df['Risk Score'].gt(0)],['High','Medium','Low'],default='Clear')
    df['Findings']=['; '.join(k for k,val in zip(RULES,row) if val) for row in rules.to_numpy()]
    df['ML Score']=np.round(score,6)
    df['Gross Amount']=a
    for name in RULES: df[name]=rules[name].astype(bool)
    return df, model_status

def summary(df):
    flagged=df[df['Risk']!='Clear']
    return {'Transactions':len(df),'Gross ledger value':float(df['Gross Amount'].sum()),'Flagged transactions':len(flagged),'Flagged gross value':float(flagged['Gross Amount'].sum()),'High risk':int(df['Risk'].eq('High').sum()),'Medium risk':int(df['Risk'].eq('Medium').sum()),'Low risk':int(df['Risk'].eq('Low').sum()),'Clear':int(df['Risk'].eq('Clear').sum())}

def export_report(path, df, settings, source, model_status):
    wb=Workbook(); ws=wb.active; ws.title='Summary'
    def add_rows(ws, rows):
        start=ws.max_row if ws._cells else 0
        for row_number,row in enumerate(rows,start+1):
            for col_number,v in enumerate(row,1):
                v=v.to_pydatetime() if isinstance(v,pd.Timestamp) else (v.item() if isinstance(v,np.generic) else v)
                c=ws.cell(row_number,col_number,v)
                # Treat formula-like user text as text, not executable Excel formulas.
                if isinstance(c.value,str) and c.value.startswith(('=','+','-','@')): c.data_type='s'
    add_rows(ws,[['Metric','Value'],*summary(df).items(),['Source',Path(source).name],['Model',model_status],['Note','Flags are review leads, not findings of fraud. Gross values are absolute amounts; rules may overlap.']])
    for r in [3,5]: ws.cell(r,2).number_format='#,##0.00'
    rc=wb.create_sheet('Rule Counts'); add_rows(rc,[['Rule','Flagged rows','Gross amount (INR)'],*[(k,int(df[k].sum()),float(df.loc[df[k],'Gross Amount'].sum())) for k in RULES]])
    for c in rc['C'][1:]: c.number_format='#,##0.00'
    cfg=wb.create_sheet('Settings'); add_rows(cfg,[['Parameter','Value'],*asdict(settings).items(),['Risk levels','High >= 50; Medium 25–49; Low 1–24; Clear 0'],['Weights','; '.join(f'{k}: {v}' for k,v in RULES.items())]])
    cols=FIELDS+['Risk','Risk Score','Findings','ML Score']+list(RULES)
    for name, data in [('Exceptions',df[df.Risk.ne('Clear')].sort_values('Risk Score',ascending=False)),('All Transactions',df)]:
        sheet=wb.create_sheet(name); extra=['Review Status','Auditor Remarks'] if name=='Exceptions' else []
        add_rows(sheet,[cols+extra]); add_rows(sheet,(list(r)+(['Open',''] if extra else []) for r in data[cols].itertuples(index=False,name=None)))
        for c in sheet['B'][1:]: c.number_format='yyyy-mm-dd'
        for c in sheet['H'][1:]: c.number_format='#,##0.00;[Red](#,##0.00)'
    for sh in wb:
        sh.freeze_panes='A2'; sh.auto_filter.ref=sh.dimensions
        for c in sh[1]: c.fill=PatternFill('solid',fgColor='16354A'); c.font=Font(bold=True,color='FFFFFF'); c.alignment=Alignment(vertical='center',wrap_text=True)
        sh.row_dimensions[1].height=30
        for i,c in enumerate(sh[1],1):
            width=20 if sh.title in ('Exceptions','All Transactions') else 28
            if c.value in ('Findings','Narration','Auditor Remarks'): width=48
            if sh.title=='Summary' and i==2: width=96
            if sh.title=='Settings' and i==2: width=96
            sh.column_dimensions[get_column_letter(i)].width=width
    wb.save(path)

def inr(n):
    return f'INR {n/1e7:,.2f} Cr' if abs(n)>=1e7 else (f'INR {n/1e5:,.2f} L' if abs(n)>=1e5 else f'INR {n:,.2f}')

class AuditLens(tk.Tk):
    BG='#F1F5F9'; NAVY='#142D40'; TEAL='#087F83'; TEXT='#173449'; MUTED='#526A7B'
    def __init__(self):
        super().__init__(); self.title('AuditLens AI | Intelligent Ledger Scrutiny'); self.geometry('1250x790'); self.minsize(1000,650); self.configure(bg=self.BG)
        self.data=None; self.result=None; self.source=None; self.model_status=''; self.settings=Settings(); self.jobs=queue.Queue(); self.page=0; self.filtered=None; self.busy=False
        self.style=ttk.Style(self); self.style.theme_use('clam'); self.style.configure('TFrame',background=self.BG); self.style.configure('TLabel',background=self.BG,foreground=self.TEXT,font=('Segoe UI',10)); self.style.configure('TButton',font=('Segoe UI',10),padding=(12,8)); self.style.configure('Accent.TButton',background=self.TEAL,foreground='white',borderwidth=0); self.style.map('Accent.TButton',background=[('active','#06676D'),('disabled','#8DAFB0')]); self.style.configure('Treeview',rowheight=30,font=('Segoe UI',10),background='white',fieldbackground='white',foreground=self.TEXT); self.style.configure('Treeview.Heading',font=('Segoe UI',10,'bold'),background='#DCE8EF',foreground=self.NAVY); self.style.configure('TNotebook',background=self.BG); self.style.configure('TNotebook.Tab',padding=(22,10),font=('Segoe UI',10,'bold'))
        header=tk.Frame(self,bg=self.NAVY,padx=22,pady=17); header.pack(fill='x'); tk.Label(header,text='AUDITLENS  /  AI',bg=self.NAVY,fg='white',font=('Segoe UI',22,'bold')).pack(side='left'); tk.Label(header,text='LEDGER SCRUTINY   |   AICA LEVEL 2   |   OFFLINE',bg=self.NAVY,fg='#BDE4E5',font=('Segoe UI',10)).pack(side='right')
        body=ttk.Frame(self,padding=16); body.pack(fill='both',expand=True)
        toolbar=ttk.Frame(body); toolbar.pack(fill='x',pady=(0,8))
        self.sample_btn=ttk.Button(toolbar,text='Load demo ledger',style='Accent.TButton',command=lambda:self.import_file(SAMPLE)); self.sample_btn.pack(side='left',padx=(0,6)); self.open_btn=ttk.Button(toolbar,text='Import Excel / CSV',command=self.choose); self.open_btn.pack(side='left',padx=6); self.run_btn=ttk.Button(toolbar,text='Run scrutiny',style='Accent.TButton',command=self.run_analysis,state='disabled'); self.run_btn.pack(side='left',padx=6); self.export_btn=ttk.Button(toolbar,text='Export working papers',command=self.export,state='disabled'); self.export_btn.pack(side='right'); self.status=tk.StringVar(value='Ready • Load the demo or import your ledger.'); ttk.Label(body,textvariable=self.status).pack(fill='x',pady=(0,8)); self.progress=ttk.Progressbar(body,mode='indeterminate'); self.progress.pack(fill='x',pady=(0,8))
        self.tabs=ttk.Notebook(body); self.tabs.pack(fill='both',expand=True); self.dashboard=ttk.Frame(self.tabs,padding=12); self.exceptions=ttk.Frame(self.tabs,padding=12); self.config=ttk.Frame(self.tabs,padding=16); self.about=ttk.Frame(self.tabs,padding=18)
        for tab,title in [(self.dashboard,'Overview'),(self.exceptions,'Transaction review'),(self.config,'Audit settings'),(self.about,'Methodology')]: self.tabs.add(tab,text=title)
        k=ttk.Frame(self.dashboard); k.pack(fill='x'); self.kpis=[]
        for i,title in enumerate(['TRANSACTIONS','GROSS LEDGER VALUE','FLAGGED ROWS','FLAGGED GROSS VALUE']):
            k.columnconfigure(i,weight=1,uniform='k'); f=tk.Frame(k,bg='white',highlightbackground='#DCE5EB',highlightthickness=1,padx=13,pady=13); f.grid(row=0,column=i,sticky='nsew',padx=5); tk.Label(f,text=title,bg='white',fg=self.MUTED,font=('Segoe UI',9,'bold')).pack(anchor='w'); v=tk.Label(f,text='—',bg='white',fg=self.NAVY,font=('Segoe UI',19,'bold')); v.pack(anchor='w',pady=(5,0)); self.kpis.append(v)
        charts=ttk.Frame(self.dashboard); charts.pack(fill='both',expand=True,pady=12); self.canvas=tk.Canvas(charts,bg='white',highlightthickness=1,highlightbackground='#DCE5EB'); self.canvas.pack(fill='both',expand=True); self.canvas.bind('<Configure>',lambda e:self.draw_chart()); self.model_label=ttk.Label(self.dashboard,text='No analysis yet.'); self.model_label.pack(anchor='w'); ttk.Label(self.dashboard,text='Flags are review leads, not proof of fraud. Gross amounts are absolute; rule categories overlap.').pack(anchor='w',pady=4)
        controls=ttk.Frame(self.exceptions); controls.pack(fill='x',pady=(0,8)); self.risk=tk.StringVar(value='Flagged only'); ttk.Label(controls,text='Risk').pack(side='left'); risk=ttk.Combobox(controls,textvariable=self.risk,values=['Flagged only','All','High','Medium','Low','Clear'],state='readonly',width=15); risk.pack(side='left',padx=6); risk.bind('<<ComboboxSelected>>',lambda e:self.filter_rows()); self.query=tk.StringVar(); ttk.Label(controls,text='Search vendor / voucher / finding').pack(side='left',padx=(16,6)); entry=ttk.Entry(controls,textvariable=self.query,width=30); entry.pack(side='left'); entry.bind('<Return>',lambda e:self.filter_rows()); ttk.Button(controls,text='Apply',command=self.filter_rows).pack(side='left',padx=6)
        table=ttk.Frame(self.exceptions); table.pack(fill='both',expand=True); columns=['Transaction ID','Date','Voucher No','Vendor','Amount','Risk','Risk Score','Findings']; self.tree=ttk.Treeview(table,columns=columns,show='headings'); sy=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview); sx=ttk.Scrollbar(table,orient='horizontal',command=self.tree.xview); self.tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set); self.tree.grid(row=0,column=0,sticky='nsew'); sy.grid(row=0,column=1,sticky='ns'); sx.grid(row=1,column=0,sticky='ew'); table.rowconfigure(0,weight=1); table.columnconfigure(0,weight=1)
        for col,w in zip(columns,[110,105,115,155,110,80,75,375]): self.tree.heading(col,text=col); self.tree.column(col,width=w,minwidth=65,anchor='e' if col in ('Amount','Risk Score') else 'w',stretch=False)
        for r,c in [('High','#FCE7E7'),('Medium','#FFF1D7'),('Low','#E1F2F1'),('Clear','#FFFFFF')]: self.tree.tag_configure(r,background=c)
        self.tree.bind('<Double-1>',self.detail); nav=ttk.Frame(self.exceptions); nav.pack(fill='x',pady=(8,0)); ttk.Button(nav,text='Previous',command=lambda:self.move(-1)).pack(side='left'); ttk.Button(nav,text='Next',command=lambda:self.move(1)).pack(side='left',padx=6); self.page_label=ttk.Label(nav,text='0 rows'); self.page_label.pack(side='left',padx=10); ttk.Label(nav,text='Double-click a row for details • Export includes all findings').pack(side='right')
        ttk.Label(self.config,text='Configurable audit thresholds',font=('Segoe UI',17,'bold')).pack(anchor='w',pady=(0,12)); form=ttk.Frame(self.config); form.pack(anchor='w'); self.setting_vars={}
        for i,(key,label,hint) in enumerate([('high_value','High value threshold (INR)','Absolute amount at or above threshold'),('round_multiple','Round amount multiple (INR)','Exact positive absolute multiples'),('approval_limit','Approval limit (INR)','Same vendor/day: each 70–<100% of limit; sum >= limit'),('year_end','Financial year-end (YYYY-MM-DD)','For FY 2025–26 use 2026-03-31'),('year_end_days','Year-end review days','Inclusive final N days'),('contamination','ML anomaly proportion (0.001–0.5)','0.02 targets about 2% of rows')]):
            ttk.Label(form,text=label).grid(row=i,column=0,sticky='w',pady=8,padx=(0,18)); var=tk.StringVar(value=str(getattr(self.settings,key))); self.setting_vars[key]=var; ttk.Entry(form,textvariable=var,width=18).grid(row=i,column=1,padx=8); ttk.Label(form,text=hint).grid(row=i,column=2,sticky='w',padx=8)
        ttk.Button(self.config,text='Restore defaults',command=self.restore).pack(anchor='w',pady=12); ttk.Label(self.config,text='Changes are applied only when Run scrutiny is clicked.').pack(anchor='w')
        ttk.Label(self.about,text='How AuditLens works',font=('Segoe UI',18,'bold')).pack(anchor='w',pady=(0,12)); methodology='1. Validate the input columns, unique transaction IDs, dates and amounts.\n\n2. Apply six transparent audit rules: duplicate vendor/invoice, high value, weekend, round amount, potential split and year-end posting.\n\n3. Fit Isolation Forest locally using transaction amount, relative amount, weekday, day of month, vendor frequency and credit indicator.\n\n4. Combine weighted flags into a capped 0–100 prioritisation score. High >= 50; Medium 25–49; Low 1–24; Clear 0.\n\n5. Review the exceptions and export evidence to Excel for auditor follow-up. No automatic fraud conclusion or accounting adjustment.\n\nInput: first sheet or Ledger sheet in .xlsx, or UTF-8 CSV. One row per transaction. Positive = payment/debit, negative = reversal/credit. Invoice No and Narration may be blank.\n\nNo API, cloud service or client data transmission. The sample is entirely synthetic.'; ttk.Label(self.about,text=methodology,wraplength=900,justify='left').pack(anchor='w')
        self.after(100,self.poll)
    def restore(self):
        for k,v in self.setting_vars.items(): v.set(str(getattr(Settings(),k)))
    def read_settings(self):
        v={k:x.get().strip() for k,x in self.setting_vars.items()}; s=Settings(float(v['high_value']),float(v['round_multiple']),float(v['approval_limit']),v['year_end'],int(v['year_end_days']),float(v['contamination'])); s.validate(); return s
    def choose(self):
        f=filedialog.askopenfilename(filetypes=[('Excel / CSV','*.xlsx *.csv'),('Excel','*.xlsx'),('CSV','*.csv')]);
        if f:self.import_file(f)
    def launch(self,kind,fn):
        if self.busy:return
        self.busy=True; self.progress.start(12)
        for b in [self.sample_btn,self.open_btn,self.run_btn,self.export_btn]: b.configure(state='disabled')
        def task():
            try:self.jobs.put((kind,fn(),None))
            except Exception as e:self.jobs.put((kind,None,str(e)))
        threading.Thread(target=task,daemon=True).start()
    def import_file(self,path):
        self.status.set('Validating input ledger…'); self.launch('import',lambda:(load_ledger(path),str(path)))
    def run_analysis(self):
        if self.data is None:return
        try:s=self.read_settings()
        except Exception as e:messagebox.showerror('Invalid settings',str(e));return
        self.status.set('Applying rules and fitting Isolation Forest…'); self.launch('analyse',lambda:(*analyse(self.data,s),s))
    def export(self):
        if self.result is None:return
        p=filedialog.asksaveasfilename(defaultextension='.xlsx',initialfile='AuditLens_Working_Papers.xlsx',filetypes=[('Excel workbook','*.xlsx')]);
        if p:self.status.set('Writing Excel report…');self.launch('export',lambda:(export_report(p,self.result,self.settings,self.source,self.model_status),p))
    def poll(self):
        try:
            kind,payload,error=self.jobs.get_nowait(); self.busy=False; self.progress.stop()
            if error:self.status.set('Operation failed. Review the message and retry.'); messagebox.showerror('AuditLens',error)
            elif kind=='import':
                self.data,self.source=payload;self.result=None;self.filtered=None; self.model_status=''; self.status.set(f'{Path(self.source).name} | {len(self.data):,} valid rows. Click Run scrutiny.'); self.refresh()
            elif kind=='analyse':
                self.result,self.model_status,self.settings=payload;self.status.set(f'Analysis complete | {len(self.result):,} rows | {int(self.result.Risk.ne("Clear").sum()):,} flagged'); self.refresh(); self.tabs.select(self.dashboard)
            else:self.status.set('Report saved: '+payload[1]);messagebox.showinfo('Export complete','Saved to:\n'+payload[1])
            for b in [self.sample_btn,self.open_btn]:b.configure(state='normal')
            self.run_btn.configure(state='normal' if self.data is not None else 'disabled');self.export_btn.configure(state='normal' if self.result is not None else 'disabled')
        except queue.Empty:pass
        self.after(100,self.poll)
    def refresh(self):
        vals=['—']*4 if self.result is None else [f'{len(self.result):,}',inr(self.result['Gross Amount'].sum()),f'{int(self.result.Risk.ne("Clear").sum()):,}',inr(self.result.loc[self.result.Risk.ne('Clear'),'Gross Amount'].sum())]
        for lbl,val in zip(self.kpis,vals):lbl.configure(text=val)
        self.model_label.configure(text=self.model_status or 'No analysis yet.');self.draw_chart();self.filter_rows()
    def draw_chart(self):
        c=self.canvas;c.delete('all');w=max(c.winfo_width(),300);h=max(c.winfo_height(),180)
        if self.result is None:c.create_text(w/2,h/2,text='Load a ledger and run scrutiny to populate the dashboard.',fill=self.MUTED,font=('Segoe UI',12));return
        d=self.result; left=int(w*.60); c.create_text(20,20,text='EXCEPTION COUNTS BY RULE',anchor='nw',fill=self.NAVY,font=('Segoe UI',12,'bold'));c.create_text(left+20,20,text='RISK DISTRIBUTION',anchor='nw',fill=self.NAVY,font=('Segoe UI',12,'bold'));c.create_line(left,20,left,h-15,fill='#DCE5EB'); counts=[int(d[k].sum()) for k in RULES]; scale=max(counts+[1]); step=max(19,(h-58)/7); label_width=145; maxbar=max(10,left-label_width-75)
        for i,(k,v) in enumerate(zip(RULES,counts)):
            y=52+i*step;c.create_text(20,y,text=k,anchor='w',fill=self.TEXT,font=('Segoe UI',10)); x=label_width;c.create_rectangle(x,y-6,x+maxbar*v/scale,y+6,fill=self.TEAL,outline='');c.create_text(x+maxbar*v/scale+7,y,text=f'{v:,}',anchor='w',fill=self.TEXT,font=('Segoe UI',10))
        for i,(r,color) in enumerate([('High','#C44141'),('Medium','#D38A25'),('Low','#168B82'),('Clear','#9EB2C0')]):
            v=int(d.Risk.eq(r).sum());y=60+i*max(25,(h-70)/5);x=left+20;c.create_text(x,y,text=r,anchor='w',fill=self.TEXT,font=('Segoe UI',10));c.create_text(w-20,y,text=f'{v:,} ({v/len(d):.1%})',anchor='e',fill=self.TEXT,font=('Segoe UI',10));c.create_rectangle(x,y+12,w-20,y+20,fill='#E5EDF2',outline='');c.create_rectangle(x,y+12,x+(w-20-x)*v/len(d),y+20,fill=color,outline='')
    def filter_rows(self):
        self.page=0
        if self.result is None:self.filtered=None
        else:
            d=self.result; r=self.risk.get(); q=self.query.get().strip().casefold(); mask=pd.Series(True,index=d.index)
            if r=='Flagged only':mask&=d.Risk.ne('Clear')
            elif r!='All':mask&=d.Risk.eq(r)
            if q:mask&=d[['Transaction ID','Voucher No','Vendor','Invoice No','Findings','Narration']].astype(str).apply(lambda col:col.str.casefold().str.contains(q,regex=False)).any(axis=1)
            self.filtered=d[mask].sort_values(['Risk Score','Gross Amount'],ascending=False,kind='stable')
        self.show_page()
    def move(self,direction):
        if self.filtered is not None:self.page=max(0,min(self.page+direction,max(0,(len(self.filtered)-1)//200)));self.show_page()
    def show_page(self):
        self.tree.delete(*self.tree.get_children()); d=self.filtered
        if d is None or d.empty:self.page_label.configure(text='0 rows');return
        start=self.page*200; stop=min(start+200,len(d))
        for idx,r in d.iloc[start:stop].iterrows(): self.tree.insert('', 'end',iid=str(idx),values=(r['Transaction ID'],r.Date.strftime('%Y-%m-%d'),r['Voucher No'],r.Vendor,f'{r.Amount:,.2f}',r.Risk,r['Risk Score'],r.Findings),tags=(r.Risk,))
        self.page_label.configure(text=f'{start+1:,}–{stop:,} of {len(d):,}')
    def detail(self,event=None):
        sel=self.tree.selection()
        if sel and self.result is not None:
            r=self.result.loc[int(sel[0])]; messagebox.showinfo('Transaction review','\n'.join(f'{k}: {r[k]}' for k in FIELDS+['Risk','Risk Score','Findings','ML Score']))

if __name__=='__main__':
    AuditLens().mainloop()
