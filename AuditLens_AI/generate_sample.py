"""Reproduce synthetic source rows and planted rule expectations (seed 42).
The supplied Excel workbook is built from these rows; no real client data.
"""
from datetime import date,timedelta
import random

def generate():
    rng=random.Random(42); dates=[date(2025,4,1)+timedelta(days=i) for i in range(358) if (date(2025,4,1)+timedelta(days=i)).weekday()<5]
    ledgers=['Office supplies','Freight','Repairs & maintenance','Professional fees','Utilities','Inventory purchases','Travel','IT services']
    rows=[]; truth=[]
    for i in range(10000):
        d=rng.choice(dates); vendor=f'Vendor {rng.randint(1,240):03d}'; ledger=rng.choice(ledgers); a=round(rng.lognormvariate(9.0,.75),2); a=min(a,65000); a=round(a+.13,2)
        if rng.random()<.025:a=-a
        rows.append([f'TXN-{i+1:05d}',d.isoformat(),f'VCH-{i+1:05d}',vendor,f'INV-{i+1:05d}',ledger,f'{ledger} - routine transaction',a])
    def mark(i,rule):truth.append([rows[i][0],rule])
    for i in range(0,20,2):
        rows[i+1][3]=rows[i][3]; rows[i+1][4]=rows[i][4]; rows[i][7]=rows[i+1][7]=12345.67+i; mark(i,'Duplicate invoice');mark(i+1,'Duplicate invoice')
    for i in range(20,30):rows[i][7]=750001.25+i*1000;mark(i,'High value')
    for i in range(30,40):rows[i][1]='2025-08-16';mark(i,'Weekend posting')
    for i in range(40,50):rows[i][7]=20000.0;mark(i,'Round amount')
    for i in range(50,70,2):
        for j in [i,i+1]:rows[j][1]='2025-09-15';rows[j][3]=f'Vendor SPLIT-{i:02d}';rows[j][7]=85000.0+j+.37;mark(j,'Potential split')
    for i in range(70,80):rows[i][1]='2026-03-30';mark(i,'Year-end posting')
    rng.shuffle(rows)
    return rows,truth
