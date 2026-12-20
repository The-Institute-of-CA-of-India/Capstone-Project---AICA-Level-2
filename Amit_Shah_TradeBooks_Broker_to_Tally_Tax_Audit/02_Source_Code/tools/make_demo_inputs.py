"""Builds sample_data/inputs/Demo_Inputs.xlsx: a complete (fictitious) trial balance for the demo HUF - the broker
ledgers produced by TradeBooks plus bank, cash, TDS, an unsecured loan, salary, audit fees and drawings - together with
other-source income, TDS, brought-forward losses, clause 31 loans and previous-year figures. Also writes the demo CA
profile used for the statements and Form 3CB / 3CD.

Run:  python tools/make_demo_inputs.py
"""
import sys, glob, json
from pathlib import Path
import pandas as pd
from openpyxl import load_workbook
HERE = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(HERE))
from tradebooks.readers import load_folder
from tradebooks import engine, nce

def main():
    d = load_folder(sorted(glob.glob(str(HERE / 'sample_data' / '*.xlsx')))); r = engine.run(d, engine.Settings())
    tb = nce.broker_tb(r)
    tb.loc[tb.ledger == nce.BANK_LED, ['ledger', 'group', 'chain']] = ['HDFC Bank - Savings A/c', 'Bank Accounts', 'Bank Accounts > Current Assets']
    extra = [  # ledger, group, chain, opening, closing   (Dr +, Cr -)
        ('Cash in Hand', 'Cash-in-Hand', 'Cash-in-Hand > Current Assets', 10000.0, 18500.0),
        ('TDS Receivable', 'Current Assets', 'Current Assets', 0.0, 2500.0),
        ('Unsecured Loan - Raj Traders', 'Unsecured Loans', 'Unsecured Loans > Loans (Liability)', -300000.0, -500000.0),
        ('Audit Fees Payable', 'Current Liabilities', 'Current Liabilities', 0.0, -15000.0),
        ('Salary to Staff', 'Indirect Expenses', 'Indirect Expenses', 0.0, 120000.0),
        ('Audit Fees', 'Indirect Expenses', 'Indirect Expenses', 0.0, 15000.0),
        ('Bank Charges', 'Indirect Expenses', 'Indirect Expenses', 0.0, 1180.0),
    ]
    ex = pd.DataFrame(extra, columns=['ledger', 'group', 'chain', 'opening', 'closing'])
    bank = tb.ledger == 'HDFC Bank - Savings A/c'
    tb.loc[bank, 'opening'] = 3200000.0
    tb.loc[bank, 'closing'] = 3200000.0 + float(tb.loc[bank, 'closing'].iloc[0]) - 120000 - 1180 + 200000 - 8500 - 15000 * 0
    full = pd.concat([tb, ex], ignore_index=True)
    cap = full.ledger == 'Capital Account'
    full.loc[cap, ['opening', 'closing']] = 0.0
    cap_open = -full.opening.sum()
    full.loc[cap, ['opening', 'closing']] = cap_open
    draw = 240000.0                                  # drawings for the year; the bank closing is the balancing figure
    full = pd.concat([full, pd.DataFrame([{'ledger': 'Drawings', 'group': 'Capital Account', 'chain': 'Capital Account', 'opening': 0.0, 'closing': draw}])], ignore_index=True)
    bank = full.ledger == 'HDFC Bank - Savings A/c'
    full.loc[bank, 'closing'] = round(float(full.loc[bank, 'closing'].iloc[0]) - full.closing.sum(), 2)
    out = HERE / 'sample_data' / 'inputs'; out.mkdir(exist_ok=True)
    p = out / 'Demo_Inputs.xlsx'; nce.write_template(p)
    wb = load_workbook(p)
    for name in nce.TEMPLATE_SHEETS:
        ws = wb[name]
        if ws.max_row > 1: ws.delete_rows(2, ws.max_row)
    ws = wb['Trial_Balance']
    for x in full.itertuples():
        prim = x.chain.split(' > ')[-1]
        ws.append([x.ledger, x.group, prim, round(float(x.opening), 2), round(float(x.closing), 2)])
    wb['Other_Sources'].append(['Interest on savings bank account', 6240]); wb['Other_Sources'].append(['Interest on income-tax refund', 85])
    wb['TDS'].append(['Demo Industries Ltd (dividend)', 'JPRD00000A', 25000, 2500])
    wb['BF_Losses'].append(['2024-25', 'Business', 85000, '143(1)', '2024-11-15'])
    wb['Clause31a_Loans_Taken'].append(['Raj Traders', 'Plot 7, Demo Industrial Area, Jaipur', 'AAAFR0000R', 200000, 'No', 500000, 'Net banking'])
    for k, v in (('Turnover', 9850000), ('Gross profit', 1120000), ('Net profit', 905000), ('Stock-in-trade', 2478439.5)):
        wb['Previous_Year'].append([k, v])
    wb.save(p)
    prof = nce.AuditInfo(firm_name='Shah Amit & Associates', firm_frn='021348C', partner='Amit Shah', membership_no='401265',
                         firm_address='D-34, Jyoti Marg, Bapu Nagar, Jaipur - 302015', place='Jaipur', report_date='20/12/2026',
                         assessee_address='12, Demo Colony, Malviya Nagar, Jaipur - 302017', books_address='12, Demo Colony, Malviya Nagar, Jaipur - 302017',
                         father_name='-', residential_status='Resident')
    prof.save(out / 'ca_profile_demo.json')
    print('written', p, 'capital opening', round(cap_open, 2), 'drawings', round(draw, 2))

if __name__ == '__main__':
    main()
