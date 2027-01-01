import json, os, tempfile, unittest, sys
from pathlib import Path
from unittest.mock import patch
from openpyxl import load_workbook
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import *
from services import *
DATA=Path(__file__).resolve().parents[1]/'data'
SAMPLE=DATA/'FinSight_Sample_Data.xlsx'
class Acceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.a=analyse(SAMPLE)
    def fixture(self,editor):
        folder=tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        p=Path(folder.name)/'test.xlsx'; w=load_workbook(SAMPLE);editor(w);w.save(p);return p
    def test_formula_contract(self):
        w=load_workbook(DATA/'FinSight_Formula_Test_Master.xlsx',data_only=True)
        count=0
        for row in list(w['Formula_and_Expected'].values)[1:]:
            for i,y in enumerate(YEARS):
                with self.subTest(metric=row[0],year=y):
                    got=self.a.metrics[y][row[0]]; expected=row[i+2]
                    if expected is None:self.assertIsNone(got)
                    else:self.assertAlmostEqual(got,expected,delta=TOL)
                    count+=1
        self.assertEqual(count,138);w.close()
    def test_reconciliations(self):
        self.assertEqual(len(self.a.checks),76)
        self.assertTrue(all(abs(x[2])<=TOL for x in self.a.checks))
    def test_missing_value(self):
        p=self.fixture(lambda w:setattr(w['Balance_Sheet']['B2'],'value',None))
        with self.assertRaisesRegex(ValidationError,'finite numeric'):analyse(p)
    def test_nonnumeric(self):
        p=self.fixture(lambda w:setattr(w['Profit_and_Loss']['B2'],'value','abc'))
        with self.assertRaisesRegex(ValidationError,'finite numeric'):analyse(p)
    def test_misaligned_periods(self):
        p=self.fixture(lambda w:setattr(w['Profit_and_Loss']['B1'],'value','2023'))
        with self.assertRaisesRegex(ValidationError,'period alignment'):analyse(p)
    def test_bad_balance(self):
        p=self.fixture(lambda w:setattr(w['Balance_Sheet']['C12'],'value',999))
        with self.assertRaisesRegex(ValidationError,'Balance sheet difference'):analyse(p)
    def test_bad_cash_flow(self):
        p=self.fixture(lambda w:setattr(w['Cash_Flow']['B11'],'value',999))
        with self.assertRaisesRegex(ValidationError,'Supplied cash flow'):analyse(p)
    def test_bad_equity_rollforward(self):
        def change(w):
            ws=w['Balance_Sheet'];ws['C3']=1001;ws['C4']=799
        with self.assertRaisesRegex(ValidationError,'Retained earnings rollforward'):analyse(self.fixture(change))
    def test_bad_ppe(self):
        def change(w):
            ws=w['Balance_Sheet'];ws['C8']=2001;ws['C9']=199
        with self.assertRaisesRegex(ValidationError,'PPE rollforward'):analyse(self.fixture(change))
    def test_blank_cash_flow_derived(self):
        def change(w):
            for row in w['Cash_Flow'].iter_rows(min_row=2,min_col=2):
                for c in row:c.value=None
        a=analyse(self.fixture(change));self.assertEqual(a.cash,self.a.cash)
    def test_blank_template_rejected(self):
        with self.assertRaises(ValidationError):analyse(DATA/'FinSight_Blank_Template.xlsx')
    def test_zero_denominator_or_turnover(self):
        p=self.fixture(lambda w:setattr(w['Additional_Data']['D2'],'value',0))
        a=analyse(p);self.assertEqual(a.metrics[YEARS[-1]]['Receivables turnover'],0)
        self.assertIsNone(a.metrics[YEARS[-1]]['Receivable days'])
        self.assertIsNone(div(1,0));self.assertIsNone(div(1,-1))
    def test_negative_equity(self):
        def change(w):
            ws=w['Balance_Sheet']
            for i in range(2,6):
                ws.cell(3,i).value-=3000;ws.cell(4,i).value+=3000
        a=analyse(self.fixture(change))
        self.assertIsNone(a.metrics[YEARS[-1]]['Debt/equity'])
        self.assertIsNone(a.metrics[YEARS[-1]]['DuPont ROE %'])
        self.assertTrue(a.warnings)
    def test_negative_ebitda(self):
        def change(w):
            w['Profit_and_Loss']['D3']=4740
            w['Balance_Sheet']['E3']=625
            w['Balance_Sheet']['E4']=2300
            for row in w['Cash_Flow'].iter_rows(min_row=2,min_col=2):
                for c in row:c.value=None
        a=analyse(self.fixture(change))
        self.assertEqual(a.metrics[YEARS[-1]]['EBITDA'],-100)
        self.assertIsNone(a.metrics[YEARS[-1]]['Debt/EBITDA'])
    def test_duplicate_row(self):
        def change(w):
            w['Balance_Sheet'].append(['Cash',65,200,180,150])
        with self.assertRaisesRegex(ValidationError,'duplicate row'):analyse(self.fixture(change))
    def test_risk_boundaries_and_changes(self):
        self.assertEqual(classify(1.5,DEFAULT_THRESHOLDS['Current ratio']),'Healthy')
        self.assertEqual(classify(1.0,DEFAULT_THRESHOLDS['Current ratio']),'Caution')
        self.assertEqual(classify(0.99,DEFAULT_THRESHOLDS['Current ratio']),'High risk')
        self.assertEqual(classify(None,DEFAULT_THRESHOLDS['Current ratio']),'Unavailable')
        self.assertEqual(classify(0,DEFAULT_THRESHOLDS['Free cash flow']),'Caution')
        t=dict(DEFAULT_THRESHOLDS);t['Current ratio']=('higher',1.4,1)
        self.assertEqual(risks(self.a,t)[YEARS[-1]]['Current ratio'],'Healthy')
        t['Current ratio']=('higher',0.5,1)
        with self.assertRaises(ValueError):risks(self.a,t)
    def test_scenarios_and_cagr(self):
        sc=scenario(self.a,YEARS[-1])
        self.assertAlmostEqual(sc['Receivables cash release'],279.452055,delta=TOL)
        self.assertAlmostEqual(sc['Inventory cash release'],128.493151,delta=TOL)
        self.assertAlmostEqual(sc['Payables cash release'],110.684932,delta=TOL)
        self.assertAlmostEqual(sc['Material cost savings'],74.8,delta=TOL)
        self.assertAlmostEqual(sc['Annual interest savings'],22,delta=TOL)
        self.assertAlmostEqual(sc['Annual EBITDA uplift'],136,delta=TOL)
        self.assertAlmostEqual(cagr(self.a,'Revenue'),16.619038,delta=TOL)
        with self.assertRaises(ValueError):scenario(self.a,YEARS[-1],receivable=-1)
    def test_offline(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':''}):
            self.assertIn('6,800.00',offline_summary(self.a));self.assertIn('13.24%',offline_summary(self.a))
            with self.assertRaisesRegex(ValueError,'GEMINI_API_KEY'):gemini_review(self.a,DEFAULT_THRESHOLDS,'Financial analyst',consent=True)
    def test_gemini_consent_and_payload_mock(self):
        with self.assertRaises(PermissionError):gemini_review(self.a,DEFAULT_THRESHOLDS,'Financial analyst')
        def fake(url,payload=None,headers=None,**kw):
            self.assertEqual(headers['x-goog-api-key'],'test-not-real')
            if payload is None: return 200,{'models':[{'name':'models/gemini-fake-flash','supportedGenerationMethods':['generateContent']}]}
            data=json.loads(payload['contents'][0]['parts'][0]['text'])['verified_data']
            self.assertEqual(data['metrics'][YEARS[-1]]['Revenue'],6800)
            self.assertIn('verified facts',payload['systemInstruction']['parts'][0]['text'])
            return 200,{'candidates':[{'content':{'parts':[{'text':'2025-26 Revenue: 6800 INR lakhs.'}]}}]}
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test-not-real'}):
            model,text=gemini_review(self.a,DEFAULT_THRESHOLDS,'Financial analyst',consent=True,requester=fake)
        self.assertEqual(model,'gemini-fake-flash');self.assertIn('6800',text)
    def test_gemini_failure_mock(self):
        def fake(*args,**kw):raise OSError('simulated connection error')
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test-not-real'}):
            with self.assertRaises(OSError):gemini_review(self.a,DEFAULT_THRESHOLDS,'Financial analyst',model='gemini-fake',consent=True,requester=fake)
        self.assertEqual(self.a.metrics[YEARS[-1]]['PAT'],345)
    def test_webhook_mock(self):
        note=offline_summary(self.a);p=approved_packet(self.a,DEFAULT_THRESHOLDS,note,True)
        with self.assertRaises(PermissionError):approved_packet(self.a,DEFAULT_THRESHOLDS,note,False)
        with self.assertRaises(PermissionError):send_webhook('https://example.invalid',p)
        with self.assertRaises(ValueError):send_webhook('http://example.invalid',p,True)
        def fake(url,data,**kw):
            self.assertEqual(data['verified']['metrics'][YEARS[-1]]['Revenue'],6800);return 200,{}
        self.assertEqual(send_webhook('https://example.invalid',p,True,fake),200)
    def test_exports_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'report.xlsx';pdf=Path(d)/'report.pdf'
            with self.assertRaises(PermissionError):export_excel(self.a,DEFAULT_THRESHOLDS,'draft',False,path)
            export_excel(self.a,DEFAULT_THRESHOLDS,offline_summary(self.a),True,path,scenario(self.a,YEARS[-1]))
            w=load_workbook(path,data_only=True); self.assertIn('Risk Flags',w.sheetnames)
            self.assertEqual(w['Ratios and Trends']['D2'].value,6800);w.close()
            export_pdf(self.a,DEFAULT_THRESHOLDS,offline_summary(self.a),True,pdf)
            self.assertTrue(pdf.read_bytes().startswith(b'%PDF'));self.assertGreater(pdf.stat().st_size,1000)
if __name__=='__main__':unittest.main(verbosity=2)
