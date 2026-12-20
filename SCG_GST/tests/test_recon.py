import unittest, tempfile, csv
from pathlib import Path
from decimal import Decimal
from collections import Counter
from openpyxl import load_workbook
from recon_engine import *
from reports import export_excel, export_pdf
from make_demo import dummy_gstin,row,build

def convert(rows,side):
    return standardise([(i+2,dict(zip(FIELDS,r))) for i,r in enumerate(rows)],{f:f for f in FIELDS},side,side+'.xlsx','Invoices')

class ReconciliationTests(unittest.TestCase):
    def test_exact(self):
        p,g=convert([row(1,'A1')],'PR'),convert([row(1,'A1')],'2B')
        self.assertEqual(reconcile(p,g)[0].status,'Exact match')
    def test_tolerance_per_component(self):
        p,g=convert([row(1,'A1')],'PR'),convert([row(1,'A1',1001,0,91,91)],'2B')
        self.assertEqual(reconcile(p,g)[0].status,'Within tolerance')
        self.assertEqual(reconcile(p,g,0)[0].status,'Amount / date mismatch')
    def test_date_tolerance(self):
        p,g=convert([row(1,'A1')],'PR'),convert([row(1,'A1',dt='06/04/2026')],'2B')
        self.assertEqual(reconcile(p,g)[0].status,'Amount / date mismatch')
        self.assertEqual(reconcile(p,g,date_tol=1)[0].status,'Within tolerance')
    def test_tax_head_mismatch(self):
        p,g=convert([row(1,'A1')],'PR'),convert([row(1,'A1',1000,180,0,0)],'2B')
        self.assertEqual(reconcile(p,g)[0].status,'Amount / date mismatch')
        self.assertEqual(reconcile(p,g)[0].diff('IGST'),Decimal('-180'))
    def test_unmatched_and_total(self):
        r=reconcile(convert([row(1,'A1')],'PR'),convert([row(2,'B1')],'2B'))
        self.assertEqual({x.status for x in r},{'PR only','2B only'})
        self.assertEqual(totals(r)['pr']['Known ITC'],Decimal(180))
    def test_duplicate(self):
        p,g=convert([row(1,'A1'),row(1,'A1')],'PR'),convert([row(1,'A1')],'2B')
        r=reconcile(p,g); self.assertEqual(len(r),3); self.assertTrue(all(x.status=='Duplicate / ambiguous' for x in r))
    def test_invalid_duplicate_quarantine(self):
        invalid=row(1,'A1'); invalid[11]='bad'
        p,g=convert([row(1,'A1'),invalid],'PR'),convert([row(1,'A1')],'2B')
        self.assertEqual(Counter(r.status for r in reconcile(p,g)),{'Duplicate / ambiguous':2,'Invalid data':1})
    def test_amendment_reference_lookup(self):
        p=convert([row(1,'A1'),row(1,'AMD1',kind='Amendment',original='A1',origdate='05/04/2026')],'PR')
        r=reconcile(p,[])
        self.assertIn('1 referenced source row(s)',next(x.reason for x in r if x.status=='Amendment review'))
    def test_fuzzy(self):
        p,g=convert([row(1,'INV/001')],'PR'),convert([row(1,'INV001')],'2B')
        r=reconcile(p,g); self.assertEqual(r[0].status,'Suggested match'); self.assertEqual(r[0].decision,'Pending')
    def test_exact_before_fuzzy(self):
        p,g=convert([row(1,'INV/001'),row(1,'INV001')],'PR'),convert([row(1,'INV001')],'2B')
        self.assertEqual({x.status for x in reconcile(p,g)},{'Exact match','PR only'})
    def test_ambiguous_fuzzy(self):
        p,g=convert([row(1,'INV/001'),row(1,'INV-001')],'PR'),convert([row(1,'INV001')],'2B')
        self.assertEqual(Counter(x.status for x in reconcile(p,g)),{'PR only':2,'2B only':1})
    def test_credit_note(self):
        x=convert([row(1,'CN1',500,0,45,45,kind='Credit Note')],'PR')[0]
        self.assertEqual(x.total,Decimal('-90')); self.assertEqual(x.amounts['Taxable Value'],Decimal('-500'))
    def test_debit_note_separate(self):
        p,g=convert([row(1,'A1',kind='Debit Note')],'PR'),convert([row(1,'A1')],'2B')
        self.assertEqual(len(reconcile(p,g)),2)
    def test_amendment(self):
        r=reconcile(convert([row(1,'A1',kind='Amendment',original='B1')],'PR'),[])
        self.assertEqual(r[0].status,'Amendment review'); self.assertIn('B1',r[0].reason)
    def test_validation(self):
        raw=row(1,'A1'); raw[0]='BAD'; raw[2]=''; raw[3]='not date'; raw[11]='bad'
        r=reconcile(convert([raw],'PR'),[])[0]
        self.assertEqual(r.status,'Invalid data'); self.assertIsNone(r.diff('IGST')); self.assertEqual(totals([r])['pr']['Invalid amounts'],1)
    def test_gstin_checksum(self):
        s=dummy_gstin(1); self.assertTrue(gstin_valid(s)); self.assertFalse(gstin_valid(s[:-1]+('A' if s[-1]!='A' else 'B')))
    def test_rcm_and_itc_flags(self):
        p,g=convert([row(1,'A1',rcm='Yes')],'PR'),convert([row(1,'A1',remark='Not available')],'2B')
        flags=reconcile(p,g)[0].flags; self.assertIn('RCM classification differs',flags); self.assertIn('Not available',flags)
    def test_period_flag(self):
        p,g=convert([row(1,'A1',period='Mar')],'PR'),convert([row(1,'A1',period='Apr')],'2B')
        self.assertIn('Period differs',reconcile(p,g)[0].flags)
    def test_mapping(self):
        m=guess(['GSTIN of supplier','Invoice number','Taxable value','Integrated Tax','Central Tax','State/UT Tax','Invoice date'])
        self.assertTrue(all(m[f] for f in REQUIRED))
        with self.assertRaises(ValueError): standardise([],{},'PR','x','s')
    def test_csv_and_header(self):
        with tempfile.TemporaryDirectory() as temp:
            f=Path(temp)/'a.csv'; f.write_text('Title\nGSTIN,Invoice number\nA,0001\n',encoding='utf-8')
            h,d=read_table(f,'CSV',2); self.assertEqual(d[0][0],3); self.assertEqual(d[0][1]['Invoice number'],'0001')
    def test_blank_tax_not_zero(self):
        raw=row(1,'A1'); raw[11]=''
        x=convert([raw],'PR')[0]; self.assertIsNone(x.amounts['IGST']); self.assertTrue(x.errors)
    def test_invalid_tolerance(self):
        with self.assertRaises(ValueError): reconcile([],[],Decimal('NaN'))
    def test_sample_and_reports(self):
        (p,g),r=build(); self.assertEqual(len(p),16); self.assertEqual(len(g),14)
        self.assertEqual(sorted(x.ident for x in p+g), sorted(x.ident for a in r for x in (a.pr,a.g2b) if x))
        self.assertEqual(set(a.status for a in r),set(STATUSES))
        self.assertEqual(sum(t['pr']['Known ITC'] for _,t,_ in supplier_summary(r)),totals(r)['pr']['Known ITC'])
        with tempfile.TemporaryDirectory() as temp:
            x=Path(temp)/'test.xlsx'; pdf=Path(temp)/'test.pdf'
            export_excel(x,r,'=1+1','April','test'); export_pdf(pdf,r,'Demo','April','test')
            wb=load_workbook(x); self.assertEqual(wb['Run information']['B2'].data_type,'s'); self.assertEqual(wb['All results'].max_row,len(r)+1)
            self.assertEqual(wb['Review decisions'].max_row,2); wb.close(); self.assertTrue(pdf.read_bytes().startswith(b'%PDF'))
if __name__=='__main__': unittest.main()
