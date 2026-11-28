"""Run: python -m unittest -v test_auditlens (optional GUI smoke: see README)."""
import unittest, tempfile
from pathlib import Path
from dataclasses import replace
import pandas as pd
import numpy as np
from openpyxl import load_workbook
from auditlens import *

class TestAuditLens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=load_ledger(SAMPLE); cls.r,cls.m=analyse(cls.d)
    def test_input_and_truth(self):
        self.assertEqual(len(self.d),10000)
        truth=pd.read_excel(SAMPLE,sheet_name='Planted Exceptions'); x=self.r.set_index('Transaction ID')
        self.assertEqual(len(truth),80)
        for i,k in truth.itertuples(index=False,name=None): self.assertTrue(x.loc[i,k],(i,k))
    def test_rule_counts(self):
        self.assertEqual([int(self.r[k].sum()) for k in RULES],[20,10,10,10,20,10,200])
    def test_summary(self):
        s=summary(self.r); self.assertEqual(s['Flagged transactions'],251); self.assertEqual(sum(s[k] for k in ['High risk','Medium risk','Low risk','Clear']),10000)
        self.assertAlmostEqual(s['Gross ledger value'],116202103.00,places=2)
        self.assertAlmostEqual(s['Flagged gross value'],12934473.26,places=2)
    def test_reproducibility(self):
        r,_=analyse(self.d); pd.testing.assert_frame_equal(r,self.r)
    def test_thresholds(self):
        r,_=analyse(self.d,replace(Settings(),high_value=1000000)); self.assertEqual(int(r['High value'].sum()),0)
        with self.assertRaises(ValueError): analyse(self.d,replace(Settings(),approval_limit=0))
    def test_missing_columns(self):
        with self.assertRaises(ValueError): validate_ledger(self.d.drop(columns='Amount'))
    def test_bad_values(self):
        for col,value in [('Date','not a date'),('Amount','NaN'),('Vendor',''),('Amount','inf')]:
            d=self.d.head(5).astype(object).copy(); d.loc[0,col]=value
            with self.assertRaises(ValueError):validate_ledger(d)
    def test_duplicate_id(self):
        d=self.d.head(5).copy(); d.loc[1,'Transaction ID']=d.loc[0,'Transaction ID']
        with self.assertRaises(ValueError):validate_ledger(d)
    def test_small_and_credit(self):
        d=self.d.head(3).copy(); d['Vendor']='Same';d['Invoice No']='A'; d['Amount']=[100,-100,100]
        r,m=analyse(d); self.assertEqual(r['Duplicate invoice'].tolist(),[True,False,True]);self.assertEqual(int(r['ML anomaly'].sum()),0);self.assertIn('disabled',m)
    def test_blank_invoice(self):
        d=self.d.head(3).copy();d['Vendor']='Same';d['Invoice No']='';d['Amount']=100
        r,_=analyse(d);self.assertEqual(int(r['Duplicate invoice'].sum()),0)
    def test_csv(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'data.csv';self.d.head(5).to_csv(p,index=False);d=load_ledger(p);self.assertEqual(len(d),5)
    def test_export(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'audit.xlsx';d=self.r.copy();d.loc[0,'Narration']='=1+1';export_report(p,d,Settings(),SAMPLE,self.m)
            w=load_workbook(p,read_only=True);self.assertEqual(w.sheetnames,['Summary','Rule Counts','Settings','Exceptions','All Transactions']);self.assertEqual(w['Exceptions'].max_row,252);self.assertEqual(w['All Transactions'].max_row,10001);self.assertEqual(w['All Transactions']['G2'].data_type,'s');w.close()
if __name__=='__main__':unittest.main(verbosity=2)
