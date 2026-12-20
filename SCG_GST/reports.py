"""Excel and PDF outputs. All amounts in INR; known totals exclude invalid cells."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
from datetime import datetime
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, LongTable
from recon_engine import AMOUNTS, STATUSES, totals, supplier_summary

NAVY='18344B'; TEAL='007F80'
def value(v): return float(v) if isinstance(v,Decimal) else v
def add_sheet(wb,name,headers,rows):
    ws=wb.create_sheet(name)
    ws.append(headers)
    for row in rows:
        ws.append([value(v) for v in row])
        for cell in ws[ws.max_row]:
            if isinstance(cell.value,str):
                # Treat all user-supplied content as literal (including Excel formula-like strings).
                cell.data_type='s'
            elif isinstance(cell.value,float): cell.number_format='#,##0.00;[Red](#,##0.00)'
    for c in ws[1]:
        c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor=NAVY); c.alignment=Alignment(wrap_text=True)
    ws.row_dimensions[1].height=32
    for i in range(1,len(headers)+1):
        longest=max([len(str(ws.cell(r,i).value or '')) for r in range(1,min(ws.max_row,150)+1)])
        ws.column_dimensions[get_column_letter(i)].width=min(60,max(14,longest+2))
    ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
    return ws
DETAIL=['Status','Decision','Review note','Reason','Similarity','Review flags']
SIDE=['File','Sheet','Row','GSTIN','Supplier','Document no','Date','Type','RCM','Period','Original document','Original date','ITC remark']+list(AMOUNTS)+['Known total tax','Validation']
HEADERS=DETAIL+[f'{side} {f}' for side in ['PR','2B'] for f in SIDE]+['PR minus 2B '+f for f in AMOUNTS]
def flatten(x):
    if not x: return [None]*len(SIDE)
    return [x.file,x.sheet,x.row,x.gstin,x.supplier,x.invoice,x.dt.isoformat() if x.dt else None,x.kind,x.rcm,x.period,x.original,x.original_date,x.itc]+[x.amounts[f] for f in AMOUNTS]+[x.total,'; '.join(x.errors)]
def detail(r):
    return [r.status,r.decision,r.note,r.reason,r.score,r.flags]+flatten(r.pr)+flatten(r.g2b)+[r.diff(f) for f in AMOUNTS]

def export_excel(path,rows,client,period,settings):
    wb=Workbook(); wb.remove(wb.active)
    t=totals(rows); count=Counter(r.status for r in rows)
    add_sheet(wb,'Run information',['Item','Value'],[
        ('Client / entity',client),('Period label',period),('Generated',datetime.now().isoformat(timespec='seconds')),
        ('Settings',settings),('Note','Known monetary totals exclude invalid cells; no legal ITC determination.'),
        ('Difference convention','PR minus 2B; an absent side is zero; invalid mapped amounts stay blank.'),
        ('Source rows','Every imported nonblank row appears once; suggested pairs are not confirmed.'),
        ('Credit notes','CN amounts converted to negative absolute values.'),('Cess','Unmapped CESS assumed zero; mapped blank is invalid.'),
        ('PR rows',t['pr']['Rows']),('2B rows',t['g2b']['Rows']),
        ('PR rows with invalid amounts',t['pr']['Invalid amounts']),('2B rows with invalid amounts',t['g2b']['Invalid amounts'])])
    add_sheet(wb,'Tax summary',['Component','PR known INR','2B known INR','Difference INR'],[(f,t['pr'][f],t['g2b'][f],t['pr'][f]-t['g2b'][f]) for f in (*AMOUNTS,'Known ITC')])
    ws=add_sheet(wb,'Status summary',['Status','Result records'],[(s,count[s]) for s in STATUSES])
    chart=BarChart(); chart.type='bar'; chart.title='Reconciliation status'; chart.add_data(Reference(ws,min_col=2,min_row=1,max_row=ws.max_row),titles_from_data=True); chart.set_categories(Reference(ws,min_col=1,min_row=2,max_row=ws.max_row)); chart.legend=None; chart.width=19; chart.height=11; ws.add_chart(chart,'D2')
    add_sheet(wb,'All results',HEADERS,[detail(r) for r in rows])
    for s in STATUSES:
        add_sheet(wb,s[:31].replace('/','-'),HEADERS,[detail(r) for r in rows if r.status==s])
    add_sheet(wb,'Supplier summary',['GSTIN','PR rows','2B rows','PR known tax','2B known tax','Difference','Status counts'],[(g,t['pr']['Rows'],t['g2b']['Rows'],t['pr']['Known ITC'],t['g2b']['Known ITC'],t['pr']['Known ITC']-t['g2b']['Known ITC'], '; '.join(f'{k}: {v}' for k,v in sorted(c.items()))) for g,t,c in supplier_summary(rows)])
    add_sheet(wb,'Supplier follow-up',HEADERS,[detail(r) for r in rows if r.status in ('PR only','Amount / date mismatch','Duplicate / ambiguous','Suggested match','Amendment review') and r.decision!='Approved'])
    add_sheet(wb,'Review decisions',HEADERS,[detail(r) for r in rows if r.decision!='Pending'])
    wb.save(path)

def fmt(v): return 'Unknown' if v is None else f'{v:,.2f}'
def export_pdf(path,rows,client,period,settings):
    styles=getSampleStyleSheet(); styles['BodyText'].fontSize=9; styles['BodyText'].leading=12
    small=styles['BodyText']; navy=colors.HexColor('#'+NAVY)
    def p(s): return Paragraph(escape(str(s)),small)
    def table(head,data,widths):
        t=LongTable([[p(h) for h in head]]+[[p(x) for x in row] for row in data],colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DCE9ED')),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F1F5F7')]),('LINEBELOW',(0,0),(-1,0),1,navy),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
        return t
    ts=totals(rows); c=Counter(r.status for r in rows)
    summary=table(['Component','PR known','2B known','Difference'],[(f,fmt(ts['pr'][f]),fmt(ts['g2b'][f]),fmt(ts['pr'][f]-ts['g2b'][f])) for f in (*AMOUNTS,'Known ITC')],[107,93,93,93])
    classifications=table(['Status','Records'],[(s,c[s]) for s in STATUSES],[255,85])
    combined=Table([[Paragraph('Tax summary (INR)',styles['Heading2']),Paragraph('Result classification',styles['Heading2'])],[summary,classifications]],colWidths=[405,350],hAlign='LEFT')
    combined.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),0)]))
    story=[Paragraph('GST SMART RECON',styles['Title']),Paragraph('GSTR-2B vs purchase register | Reconciliation report',styles['Heading2']),p(f'Entity: {client} | Period: {period} | {datetime.now():%d %b %Y %H:%M}'),p(settings),Spacer(1,12),p('Review aid only. Known totals exclude invalid cells; matching does not establish ITC eligibility. All amounts are INR. Difference = PR minus 2B.'),Spacer(1,12),
    Paragraph('Source controls',styles['Heading2']),p(f"PR: {ts['pr']['Rows']} rows ({ts['pr']['Invalid amounts']} with invalid amounts). 2B: {ts['g2b']['Rows']} rows ({ts['g2b']['Invalid amounts']} with invalid amounts)."),Spacer(1,8),combined,Spacer(1,10),p('Result records include paired and unpaired items. An approved suggestion remains classified as a suggestion with a separate review decision.'),PageBreak(),
    Paragraph('Supplier summary',styles['Heading2']),table(['GSTIN','PR rows','2B rows','PR known tax','2B known tax','Difference'],[(g or '(blank)',t['pr']['Rows'],t['g2b']['Rows'],fmt(t['pr']['Known ITC']),fmt(t['g2b']['Known ITC']),fmt(t['pr']['Known ITC']-t['g2b']['Known ITC'])) for g,t,_ in supplier_summary(rows)],[160,70,70,115,115,115]),PageBreak(),Paragraph('Invoice-level review',styles['Heading2'])]
    def ref(x): return f'{x.gstin} / {x.invoice} ({x.kind}) | {x.file}:{x.sheet}:{x.row}' if x else '-'
    story.append(table(['PR reference','2B reference','Status / decision','Tax PR / 2B','Reason / flags / review note'],[(ref(r.pr),ref(r.g2b),r.status+' / '+r.decision,fmt(r.pr.total if r.pr else Decimal(0))+' / '+fmt(r.g2b.total if r.g2b else Decimal(0)),r.reason+'; '+r.flags+('; Note: '+r.note if r.note else '')) for r in rows],[155,155,105,100,250]))
    def footer(canvas,doc):
        canvas.setFont('Helvetica',8); canvas.setFillColor(navy); canvas.drawString(36,20,'GST SMART RECON | Confidential local working paper'); canvas.drawRightString(806,20,f'Page {doc.page}')
    SimpleDocTemplate(str(path),pagesize=landscape(A4),leftMargin=36,rightMargin=36,topMargin=32,bottomMargin=35).build(story,onFirstPage=footer,onLaterPages=footer)
