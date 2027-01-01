"""Deterministic financial calculation engine for FinSight AI (Phase 1).
All monetary values INR lakhs. No AI dependency.
"""
from dataclasses import dataclass
from pathlib import Path
from math import isfinite
from openpyxl import load_workbook

TOL=0.0001
YEARS=['2023-24','2024-25','2025-26']
OPENING='2022-23 opening'
BS=['Share capital','Reserves','Long-term debt','Short-term debt','Trade payables','Other current liabilities','Net PPE','Other non-current assets','Inventory','Receivables','Cash','Other current assets']
PL=['Revenue','Materials consumed','Direct manufacturing costs','Employee expenses','Administration','Selling expenses','Depreciation','Finance costs','Tax expense']
AD=['Credit sales','Credit purchases','Capex','Dividends','Tax paid','Interest paid','Days convention']
CF=['PBT','Depreciation','Finance costs','Inventory movement','Receivable movement','Other current assets movement','Payables movement','Other current liabilities movement','Tax paid','Operating cash flow','Capex','Other non-current assets movement','Investing cash flow','Debt movement','Interest paid','Dividends','Financing cash flow','Net cash movement','Opening cash','Closing cash']
DEFAULT_THRESHOLDS={
    'Current ratio':('higher',1.5,1.0),'Quick ratio':('higher',1.0,0.8),
    'Debt/equity':('lower',1.0,2.0),'Interest coverage':('higher',4.0,2.0),
    'CFO/PAT':('higher',1.0,0.75),'Debt/EBITDA':('lower',2.0,3.0),
    'Free cash flow':('sign',0.0,0.0)}
class ValidationError(ValueError):
    def __init__(self, errors):
        self.errors=errors
        super().__init__('\n'.join(errors))
@dataclass
class Analysis:
    company: str
    industry: str
    years: list
    bs: dict
    pl: dict
    cash: dict
    metrics: dict
    common_size: dict
    checks: list
    warnings: list
    additional: dict

def div(n,d,scale=1):
    return n/d*scale if d>0 else None

def avg(x,y): return (x+y)/2

def _read_table(wb,name,labels,periods,errors,optional=False):
    if name not in wb.sheetnames:
        if not optional: errors.append(f'Missing sheet: {name}')
        return {}
    ws=wb[name]
    header=[ws.cell(1,c).value for c in range(2,2+len(periods))]
    if header!=periods: errors.append(f'{name}: period alignment must be {periods}; found {header}')
    rows={}
    for r in range(2,ws.max_row+1):
        label=ws.cell(r,1).value
        if label is None: continue
        if label in rows:
            errors.append(f'{name}: duplicate row {label}'); continue
        rows[label]=r
    result={p:{} for p in periods}
    for label in labels:
        if label not in rows:
            errors.append(f'{name}: missing row {label}')
            continue
        for c,period in enumerate(periods,2):
            v=ws.cell(rows[label],c).value
            if optional and v is None:
                continue
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v):
                errors.append(f'{name} / {label} / {period}: enter a finite numeric value (zero if applicable)')
            else: result[period][label]=float(v)
    return result

def _bs_totals(b):
    e=b['Share capital']+b['Reserves']; d=b['Long-term debt']+b['Short-term debt']
    ca=sum(b[k] for k in ['Inventory','Receivables','Cash','Other current assets'])
    cl=sum(b[k] for k in ['Short-term debt','Trade payables','Other current liabilities'])
    assets=ca+b['Net PPE']+b['Other non-current assets']
    return dict(b,**{'Equity':e,'Total debt':d,'Current assets':ca,'Current liabilities':cl,
                      'Total assets':assets,'Total equity and liabilities':e+b['Long-term debt']+cl,
                      'Capital employed':assets-cl})

def analyse(path):
    errors=[]; warnings=[]; checks=[]
    try: wb=load_workbook(path,data_only=True,read_only=False)
    except Exception as ex: raise ValidationError([f'Cannot read Excel workbook: {ex}']) from ex
    try:
        profile={}
        if 'Company_Profile' in wb.sheetnames:
            profile=dict((r[0],r[1]) for r in wb['Company_Profile'].iter_rows(min_row=2,max_col=2,values_only=True) if r[0])
        else: errors.append('Missing Company_Profile')
        if not str(profile.get('Company') or '').strip(): errors.append('Company_Profile: enter company name')
        if profile.get('Currency')!='INR lakhs': errors.append('Company_Profile: currency must be INR lakhs')
        bs=_read_table(wb,'Balance_Sheet',BS,[OPENING]+YEARS,errors)
        pl=_read_table(wb,'Profit_and_Loss',PL,YEARS,errors)
        ad=_read_table(wb,'Additional_Data',AD,YEARS,errors)
        cf_input=_read_table(wb,'Cash_Flow',CF,YEARS,errors,optional=True)
    finally: wb.close()
    if errors: raise ValidationError(errors)
    for y,b in bs.items():
        for k,v in b.items():
            if k!='Reserves' and v<0: errors.append(f'{y}: {k} cannot be negative in this simplified template')
    for y in YEARS:
        for k,v in pl[y].items():
            if v<0: errors.append(f'{y}: {k} must be nonnegative in this simplified template')
        for k,v in ad[y].items():
            if v<0: errors.append(f'{y}: {k} must be nonnegative')
        if ad[y]['Days convention']!=365: errors.append(f'{y}: days convention must be 365')
        if ad[y]['Credit sales']>pl[y]['Revenue']+TOL: errors.append(f'{y}: credit sales exceed revenue')
    if errors: raise ValidationError(errors)
    bs={y:_bs_totals(b) for y,b in bs.items()}
    def check(y,k,d):
        checks.append((y,k,d))
        if abs(d)>TOL: errors.append(f'{y}: {k} difference {d:,.6f} INR lakhs (must be zero)')
    for y,b in bs.items(): check(y,'Balance sheet',b['Total assets']-b['Total equity and liabilities'])
    metrics={}; cash={}; common={}
    prev=OPENING; prior_rev=None
    for y in YEARS:
        b=bs[y]; o=bs[prev]; p=pl[y]; a=ad[y]
        rev=p['Revenue']; mat=p['Materials consumed']; cogs=mat+p['Direct manufacturing costs']
        gp=rev-cogs; ebitda=gp-p['Employee expenses']-p['Administration']-p['Selling expenses']
        ebit=ebitda-p['Depreciation']; pbt=ebit-p['Finance costs']; pat=pbt-p['Tax expense']
        p.update({'COGS':cogs,'Gross profit':gp,'EBITDA':ebitda,'EBIT':ebit,'PBT':pbt,'PAT':pat})
        check(y,'Retained earnings rollforward',b['Reserves']-o['Reserves']-pat+a['Dividends'])
        check(y,'PPE rollforward',b['Net PPE']-o['Net PPE']-a['Capex']+p['Depreciation'])
        check(y,'Share capital unchanged (simplified model)',b['Share capital']-o['Share capital'])
        c={'PBT':pbt,'Depreciation':p['Depreciation'],'Finance costs':p['Finance costs'],
           'Inventory movement':o['Inventory']-b['Inventory'],'Receivable movement':o['Receivables']-b['Receivables'],
           'Other current assets movement':o['Other current assets']-b['Other current assets'],
           'Payables movement':b['Trade payables']-o['Trade payables'],
           'Other current liabilities movement':b['Other current liabilities']-o['Other current liabilities'],
           'Tax paid':-a['Tax paid']}
        cfo=sum(c.values())
        c.update({'Operating cash flow':cfo,'Capex':-a['Capex'],'Other non-current assets movement':o['Other non-current assets']-b['Other non-current assets']})
        cfi=c['Capex']+c['Other non-current assets movement']
        c.update({'Investing cash flow':cfi,'Debt movement':b['Total debt']-o['Total debt'],'Interest paid':-a['Interest paid'],'Dividends':-a['Dividends']})
        cff=c['Debt movement']+c['Interest paid']+c['Dividends']
        c.update({'Financing cash flow':cff,'Net cash movement':cfo+cfi+cff,'Opening cash':o['Cash'],'Closing cash':o['Cash']+cfo+cfi+cff})
        check(y,'Cash reconciliation',c['Closing cash']-b['Cash'])
        for k,v in cf_input.get(y,{}).items(): check(y,'Supplied cash flow: '+k,v-c[k])
        cash[y]=c
        av_e=avg(o['Equity'],b['Equity']); av_a=avg(o['Total assets'],b['Total assets'])
        av_ce=avg(o['Capital employed'],b['Capital employed'])
        inv=div(cogs,avg(o['Inventory'],b['Inventory']))
        rec=div(a['Credit sales'],avg(o['Receivables'],b['Receivables']))
        pay=div(a['Credit purchases'],avg(o['Trade payables'],b['Trade payables']))
        ids=div(365,inv) if inv is not None else None
        rds=div(365,rec) if rec is not None else None
        pds=div(365,pay) if pay is not None else None
        cycle=ids+rds if ids is not None and rds is not None else None
        cc=cycle-pds if cycle is not None and pds is not None else None
        at=div(rev,av_a); pm=div(pat,rev,100); em=div(av_a,av_e) if min(o['Equity'],b['Equity'])>0 else None
        if min(o['Equity'],b['Equity'])<=0: warnings.append(f'{y}: nonpositive equity; debt/equity (if closing equity nonpositive), ROE and DuPont multiples may be unavailable.')
        if ebitda<=0: warnings.append(f'{y}: nonpositive EBITDA; debt/EBITDA is unavailable.')
        m={'Revenue':rev,'Gross profit':gp,'EBITDA':ebitda,'EBIT':ebit,'PBT':pbt,'PAT':pat,
           'Gross margin %':div(gp,rev,100),'EBITDA margin %':div(ebitda,rev,100),
           'EBIT margin %':div(ebit,rev,100),'PBT margin %':div(pbt,rev,100),'PAT margin %':pm,
           'Current ratio':div(b['Current assets'],b['Current liabilities']),
           'Quick ratio':div(b['Receivables']+b['Cash'],b['Current liabilities']),
           'Cash ratio':div(b['Cash'],b['Current liabilities']),
           'Net working capital':b['Current assets']-b['Current liabilities'],'Debt/equity':div(b['Total debt'],b['Equity']),
           'Debt/assets':div(b['Total debt'],b['Total assets']),'Interest coverage':div(ebit,p['Finance costs']),
           'Debt/EBITDA':div(b['Total debt'],ebitda),'ROCE %':div(ebit,av_ce,100),
           'ROE %':div(pat,av_e,100) if em is not None else None,'ROA %':div(pat,av_a,100),
           'Inventory turnover':inv,'Receivables turnover':rec,'Payables turnover':pay,'Asset turnover':at,
           'Fixed asset turnover':div(rev,avg(o['Net PPE'],b['Net PPE'])),
           'Inventory days':ids,'Receivable days':rds,'Payable days':pds,'Operating cycle':cycle,'Cash conversion cycle':cc,
           'Operating cash flow':cfo,'CFO/PAT':div(cfo,pat),'Free cash flow':cfo-a['Capex'],
           'CFO margin %':div(cfo,rev,100),'Capex coverage':div(cfo,a['Capex']),
           'Equity multiplier':em,'DuPont ROE %':pm*at*em if all(v is not None for v in (pm,at,em)) else None,
           'Revenue growth %':(rev/prior_rev-1)*100 if prior_rev is not None and prior_rev>0 else None,
           'Cash release: 15 receivable days':a['Credit sales']/365*15,'Cash release: 10 inventory days':cogs/365*10,
           'Cash release: 10 payable days':a['Credit purchases']/365*10,'Material savings: 2%':mat*.02,
           'Interest savings: 1 pp':b['Total debt']*.01,'EBITDA uplift: 2 pp':rev*.02}
        metrics[y]=m
        common[y]={**{f'P&L: {k}':div(v,rev,100) for k,v in p.items()},
                   **{f'BS: {k}':div(v,b['Total assets'],100) for k,v in b.items()}}
        for k,v in m.items():
            if v is None and not (y==YEARS[0] and k=='Revenue growth %'):
                warnings.append(f'{y}: {k} unavailable (nonpositive or missing denominator).')
        prior_rev=rev; prev=y
    if errors: raise ValidationError(errors)
    return Analysis(str(profile['Company']),str(profile.get('Industry') or ''),YEARS,bs,pl,cash,metrics,common,checks,warnings,ad)

def classify(value,spec):
    if value is None: return 'Unavailable'
    direction,healthy,caution=spec
    if direction=='sign': return 'Healthy' if value>0 else 'Caution' if value==0 else 'High risk'
    if direction=='higher': return 'Healthy' if value>=healthy else 'Caution' if value>=caution else 'High risk'
    return 'Healthy' if value<=healthy else 'Caution' if value<=caution else 'High risk'

def validate_thresholds(thresholds):
    if set(thresholds)!=set(DEFAULT_THRESHOLDS): raise ValueError('All seven risk metrics required')
    for k,(direction,h,c) in thresholds.items():
        if direction != DEFAULT_THRESHOLDS[k][0] or not all(isfinite(v) for v in (h,c)):
            raise ValueError(f'Invalid threshold for {k}')
        if direction!='sign' and (h<0 or c<0 or (direction=='higher' and h<c) or (direction=='lower' and h>c)):
            raise ValueError(f'Invalid threshold ordering for {k}')
        if direction=='sign' and (h!=0 or c!=0): raise ValueError('FCF uses positive/zero/negative')

def risks(a,thresholds=None):
    thresholds=thresholds or DEFAULT_THRESHOLDS
    validate_thresholds(thresholds)
    return {y:{k:classify(a.metrics[y][k],v) for k,v in thresholds.items()} for y in a.years}

def scenario(a,year,receivable=15,inventory=10,payable=10,material=2,interest=1,margin=2):
    args=[receivable,inventory,payable,material,interest,margin]
    if not all(isfinite(v) and v>=0 for v in args): raise ValueError('Enter finite, nonnegative scenario assumptions')
    if max(receivable,inventory,payable)>365 or max(material,interest,margin)>100: raise ValueError('Days cannot exceed 365; rates cannot exceed 100%')
    m=a.metrics[year]; b=a.bs[year]; p=a.pl[year]; add=a.additional[year]
    return {'Receivables cash release':add['Credit sales']/365*receivable,
            'Inventory cash release':p['COGS']/365*inventory,
            'Payables cash release':add['Credit purchases']/365*payable,
            'Material cost savings':p['Materials consumed']*material/100,
            'Annual interest savings':b['Total debt']*interest/100,
            'Annual EBITDA uplift':m['Revenue']*margin/100}

def cagr(a,k):
    first=a.metrics[a.years[0]].get(k); last=a.metrics[a.years[-1]].get(k)
    return ((last/first)**(1/(len(a.years)-1))-1)*100 if first is not None and first>0 and last is not None and last>=0 else None

def fmt(v): return 'N/A' if v is None else f'{v:,.2f}'
def offline_summary(a,thresholds=None):
    y0,y1=a.years[0],a.years[-1]; m=a.metrics[y1]; m0=a.metrics[y0]; r=risks(a,thresholds)[y1]
    return ('Verified financial review (offline)\n'
            f'{a.company} | INR lakhs | {y1}\n'
            f'Revenue: {fmt(m0["Revenue"])} ({y0}) to {fmt(m["Revenue"])} ({y1}); CAGR {fmt(cagr(a,"Revenue"))}%.\n'
            f'EBITDA margin: {fmt(m0["EBITDA margin %"])}% to {fmt(m["EBITDA margin %"])}%; PAT: {fmt(m0["PAT"])} to {fmt(m["PAT"])}.\n'
            f'Cash conversion cycle: {fmt(m0["Cash conversion cycle"])} to {fmt(m["Cash conversion cycle"])} days; CFO: {fmt(m["Operating cash flow"])}; FCF: {fmt(m["Free cash flow"])}.\n'
            'Risk flags (illustrative thresholds, not industry benchmarks): '+ '; '.join(f'{k}: {v}' for k,v in r.items())+
            '\nReview: investigate material and operating cost trends, ageing of receivables/inventory, financing obligations and cash forecasts as applicable. Do not infer causes from ratios alone. CA review required.')
