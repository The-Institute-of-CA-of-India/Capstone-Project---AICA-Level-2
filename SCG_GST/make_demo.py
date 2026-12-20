"""Create fictional input files and example outputs. No live client data."""
from pathlib import Path
from openpyxl import Workbook
from recon_engine import FIELDS, read_table, guess, standardise, reconcile
from reports import add_sheet, export_excel, export_pdf
import csv

BASE=Path(__file__).resolve().parent
def dummy_gstin(n):
    # Fabricated illustrative identifiers, not checked against a registration database.
    chars='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'; s=f'08ZZZZZ{n:04d}Z1Z'
    total=sum((v//36+v%36) for v in (chars.index(c)*(1 if i%2==0 else 2) for i,c in enumerate(s)))
    return s+chars[(-total)%36]

def row(n,inv,base=1000,igst=0,cgst=90,sgst=90,cess=0,dt='05/04/2026',kind='Invoice',rcm='No',period='Apr 2026',original='',origdate='',remark=''):
    return [dummy_gstin(n),f'Fictional Supplier {n}',inv,dt,kind,rcm,period,original,origdate,remark,base,igst,cgst,sgst,cess]

def build():
    pr=[row(1,'INV-001'),row(1,'INV-002',1000,0,90,90),
        row(2,'INV-003',2000,360,0,0),row(3,'PR-004'),row(4,'INV/005'),
        row(5,'DUP-006'),row(5,'DUP-006'),row(6,'CN-007',500,0,45,45,kind='Credit Note'),
        row(7,'DN-008',400,72,0,0,kind='Debit Note'),
        row(8,'RCM-009',1000,0,90,90,rcm='Yes'),
        row(9,'AMD-010',1500,0,135,135,kind='Amendment',original='INV-010',origdate='01/04/2026'),
        row(10,'BAD-011',1000,'not a number',90,90),
        row(11,'DATE-012'),row(12,'CESS-013',1000,0,90,90,12),
        row(13,'PER-014',1000,0,90,90,period='Mar 2026'),
        row(9,'INV-010')]
    g=[row(1,'INV-001'),row(1,'INV-002',1000.50,0,90.25,90.25),
       row(2,'INV-003',2000,350,0,0),row(3,'2B-004',1500,0,135,135),
       row(4,'INV005'),row(5,'DUP-006'),row(6,'CN-007',-500,0,-45,-45,kind='Credit Note'),
       row(7,'DN-008',400,72,0,0,kind='Debit Note'),row(8,'RCM-009',1000,0,90,90,rcm='Yes',remark='Check RCM'),
       row(9,'AMD-010',1500,0,135,135,kind='Amendment',original='INV-010',origdate='01/04/2026'),
       row(11,'DATE-012',dt='06/04/2026'),row(12,'CESS-013',1000,0,90,90,15),
       row(13,'PER-014',1000,0,90,90,remark='Not available - review'),row(9,'INV-010')]
    data=BASE/'sample_data'; reports=BASE/'sample_reports'; data.mkdir(exist_ok=True); reports.mkdir(exist_ok=True)
    parsed=[]
    for rows,side,name in [(pr,'PR','Purchase_Register'),(g,'2B','GSTR_2B')]:
        wb=Workbook(); wb.remove(wb.active); add_sheet(wb,'Invoices',list(FIELDS),rows); path=data/(name+'.xlsx'); wb.save(path)
        with open(data/(name+'.csv'),'w',encoding='utf-8-sig',newline='') as f: writer=csv.writer(f); writer.writerow(FIELDS); writer.writerows(rows)
        h,d=read_table(path,'Invoices'); parsed.append(standardise(d,guess(h),side,path,'Invoices'))
    results=reconcile(*parsed)
    for r in results:
        if r.status=='Suggested match': r.decision='Approved'; r.note='Demo only: manually checked fictional invoice reference.'
    settings='Amount tolerance: INR 1.00 per component | Date tolerance: 0 days | Similarity: 85%'
    export_excel(reports/'Demo_Reconciliation.xlsx',results,'Demo Entity (fictional)','April 2026',settings)
    export_pdf(reports/'Demo_Reconciliation.pdf',results,'Demo Entity (fictional)','April 2026',settings)
    return parsed,results
if __name__=='__main__': build()
