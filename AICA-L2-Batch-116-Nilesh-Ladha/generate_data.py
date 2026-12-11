"""
generate_data.py
Creates 24 months (Apr-2024 to Mar-2026) of realistic dummy accounting data for a
fictional company, "Shakti Precision Components Pvt Ltd" (auto-component manufacturer, Pune).

Outputs (in ./data):
  chart_of_accounts.xlsx   - GL accounts mapped to reporting heads
  gl_transactions.xlsx     - ~7,000 journal lines with vendor, invoice, user, timestamp
  trial_balance_monthly.xlsx - monthly P&L movement + month-end balance sheet balances
  budget.xlsx              - monthly budget for P&L accounts

Planted issues (so the demo always has something to find) are listed in
data/planted_issues.txt - keep that file for your own reference, do not show it in the demo.

All names are fictional. Run:  python generate_data.py
"""
import os
import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
MONTHS = pd.period_range("2024-04", "2026-03", freq="M")
APPROVAL_LIMIT = 50_000

# ----------------------------------------------------------------------------------------
# Chart of accounts: code, name, type, head, nature
# base = typical monthly amount (Rs), growth = annual growth, season = monthly profile key,
# n = transactions per month, vendors = party pool, recurring = fixed monthly entry
# ----------------------------------------------------------------------------------------
SEASON = {
    "flat":     [1.00] * 12,
    # index 0 = April ... 11 = March
    "sales":    [0.92, 0.95, 0.93, 0.90, 0.92, 0.98, 1.08, 1.10, 0.98, 1.02, 1.04, 1.18],
    "summer":   [1.18, 1.25, 1.15, 0.95, 0.92, 0.94, 0.95, 0.92, 0.90, 0.92, 0.98, 1.04],
    "monsoon":  [0.85, 0.90, 1.05, 1.35, 1.40, 1.25, 0.95, 0.85, 0.85, 0.85, 0.85, 0.95],
    "bonus":    [1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.55, 1.00, 1.00, 1.00, 1.00, 1.00],
    "audit":    [1.60, 1.80, 1.20, 0.70, 0.70, 1.10, 0.70, 0.70, 0.70, 0.70, 0.70, 1.20],
    "festive":  [0.80, 0.80, 0.80, 0.80, 0.85, 1.00, 1.90, 1.60, 1.00, 0.90, 0.90, 1.05],
}

V = {  # fictional party pools
    "customers": ["Vega Motors Ltd", "Orion Auto Pvt Ltd", "Nexa Tractors Ltd", "Pratap Two-Wheelers Ltd",
                  "Kaveri Engineering Ltd", "Sunrise Agro Equipments", "Trident Commercial Vehicles"],
    "steel": ["Shree Ganesh Steel Traders", "Mahalaxmi Castings", "Deccan Alloys Pvt Ltd", "Konkan Metal Mart"],
    "consum": ["Om Sai Industrial Supplies", "Bharat Tools Corporation", "Precision Abrasives Co",
               "Rajlaxmi Packaging", "Unique Lubricants"],
    "power": ["Pune Industrial Power Supply"],
    "fuel": ["Highway Fuel Station", "Krishna Petroleum"],
    "repairs": ["ABC Engineering Works", "Sahyadri Machine Services", "Swift Electricals", "Kalpana Hydraulics"],
    "freight": ["Deccan Freight Carriers", "Speedway Roadlines", "Ashirwad Transport Co"],
    "rent": ["Joshi Estates LLP"],
    "security": ["Shield Security Services"],
    "it": ["Cloudnine Infotech", "ByteServe Solutions"],
    "telecom": ["Connect Telecom Services"],
    "prof": ["Mehta & Kulkarni Associates", "Legalwise Advocates"],
    "audit": ["Desai Patil & Co, Chartered Accountants"],
    "travel": ["Yatra Point Travels", "Hotel Kohinoor Residency", "Employee Reimbursement"],
    "insurance": ["Suraksha General Insurance Co"],
    "bank": ["Western Co-operative Bank"],
    "admin": ["Stationery World", "Pantry Needs Mart", "Clean Sweep Facility Services", "Courier Express"],
    "payroll_staff": ["Payroll - Staff"],
    "payroll_workers": ["Payroll - Workers"],
    "pf": ["EPFO / ESIC Contributions"],
    "misc": ["Various", "Petty Cash"],
    "adv": ["Brandwave Media", "Expo India Events"],
    "csr": ["Gyan Jyoti Foundation"],
    "scrap": ["Shiv Scrap Dealers"],
    "consult": ["Nimbus Strategy Consultants"],
}

COA = [
    # code, name, type, head, nature, base, growth, season, n, vendor_key, recurring
    (4001, "Sales - Domestic",                "PL", "Revenue from Operations", "Income", 25_500_000, 0.12, "sales", 60, "customers", False),
    (4002, "Sales - Export",                  "PL", "Revenue from Operations", "Income", 4_300_000, 0.18, "sales", 10, "customers", False),
    (4010, "Scrap Sales",                     "PL", "Revenue from Operations", "Income", 420_000, 0.08, "flat", 4, "scrap", False),
    (4101, "Interest Income",                 "PL", "Other Income", "Income", 85_000, 0.05, "flat", 1, "bank", True),
    (4102, "Misc Income",                     "PL", "Other Income", "Income", 40_000, 0.00, "flat", 2, "misc", False),
    (5001, "Raw Material Consumed - Steel",   "PL", "Cost of Materials Consumed", "Expense", 9_800_000, 0.13, "sales", 45, "steel", False),
    (5002, "Raw Material Consumed - Castings","PL", "Cost of Materials Consumed", "Expense", 2_600_000, 0.12, "sales", 20, "steel", False),
    (5010, "Consumables & Stores",            "PL", "Cost of Materials Consumed", "Expense", 780_000, 0.10, "sales", 25, "consum", False),
    (5020, "Packing Materials",               "PL", "Cost of Materials Consumed", "Expense", 410_000, 0.10, "sales", 12, "consum", False),
    (5101, "Salaries - Staff",                "PL", "Employee Benefits Expense", "Expense", 2_100_000, 0.09, "bonus", 1, "payroll_staff", True),
    (5102, "Wages - Workers",                 "PL", "Employee Benefits Expense", "Expense", 2_650_000, 0.08, "bonus", 1, "payroll_workers", True),
    (5103, "Contribution to PF & ESIC",       "PL", "Employee Benefits Expense", "Expense", 520_000, 0.08, "flat", 1, "pf", True),
    (5104, "Staff Welfare",                   "PL", "Employee Benefits Expense", "Expense", 160_000, 0.06, "festive", 8, "admin", False),
    (5201, "Power & Electricity",             "PL", "Power & Fuel", "Expense", 1_450_000, 0.10, "summer", 1, "power", True),
    (5202, "Diesel for DG Set",               "PL", "Power & Fuel", "Expense", 210_000, 0.05, "summer", 6, "fuel", False),
    (5301, "Repairs - Plant & Machinery",     "PL", "Other Expenses", "Expense", 520_000, 0.07, "monsoon", 12, "repairs", False),
    (5302, "Repairs - Building",              "PL", "Other Expenses", "Expense", 150_000, 0.05, "monsoon", 4, "repairs", False),
    (5303, "Annual Maintenance Contracts",    "PL", "Other Expenses", "Expense", 95_000, 0.05, "flat", 1, "repairs", True),
    (5401, "Freight Outward",                 "PL", "Other Expenses", "Expense", 640_000, 0.11, "sales", 30, "freight", False),
    (5402, "Freight Inward",                  "PL", "Other Expenses", "Expense", 380_000, 0.10, "sales", 18, "freight", False),
    (5501, "Factory Rent",                    "PL", "Other Expenses", "Expense", 450_000, 0.00, "flat", 1, "rent", True),
    (5502, "Security Charges",                "PL", "Other Expenses", "Expense", 135_000, 0.05, "flat", 1, "security", True),
    (5601, "IT & Software Subscriptions",     "PL", "Other Expenses", "Expense", 120_000, 0.12, "flat", 3, "it", False),
    (5602, "Telephone & Internet",            "PL", "Other Expenses", "Expense", 38_000, 0.03, "flat", 1, "telecom", True),
    (5701, "Legal & Professional Fees",       "PL", "Other Expenses", "Expense", 210_000, 0.06, "flat", 3, "prof", False),
    (5702, "Audit Fees",                      "PL", "Other Expenses", "Expense", 60_000, 0.05, "audit", 1, "audit", False),
    (5801, "Travelling & Conveyance",         "PL", "Other Expenses", "Expense", 240_000, 0.08, "flat", 20, "travel", False),
    (5802, "Insurance",                       "PL", "Other Expenses", "Expense", 70_000, 0.05, "flat", 1, "insurance", True),
    (5803, "Printing & Stationery",           "PL", "Other Expenses", "Expense", 42_000, 0.04, "flat", 6, "admin", False),
    (5804, "Office & Housekeeping Expenses",  "PL", "Other Expenses", "Expense", 115_000, 0.05, "flat", 10, "admin", False),
    (5805, "Advertisement & Business Promotion","PL", "Other Expenses", "Expense", 140_000, 0.10, "festive", 3, "adv", False),
    (5806, "CSR Expenditure",                 "PL", "Other Expenses", "Expense", 55_000, 0.10, "flat", 1, "csr", False),
    (5807, "Bank Charges",                    "PL", "Finance Costs", "Expense", 22_000, 0.03, "flat", 4, "bank", False),
    (5808, "Miscellaneous Expenses",          "PL", "Other Expenses", "Expense", 48_000, 0.03, "flat", 8, "misc", False),
    (5901, "Interest on Term Loan",           "PL", "Finance Costs", "Expense", 380_000, -0.10, "flat", 1, "bank", True),
    (5902, "Interest on Working Capital",     "PL", "Finance Costs", "Expense", 190_000, 0.06, "sales", 1, "bank", True),
    (5951, "Depreciation",                    "PL", "Depreciation & Amortisation", "Expense", 820_000, 0.06, "flat", 1, "misc", True),
]

# Balance sheet accounts (closing balances only)
BS = [
    (1001, "Property, Plant & Equipment (Net)", "BS", "Non-current Assets", "Asset", 98_000_000),
    (1101, "Inventories",                       "BS", "Current Assets", "Asset", 21_000_000),
    (1102, "Trade Receivables",                 "BS", "Current Assets", "Asset", 34_000_000),
    (1103, "Cash & Bank Balances",              "BS", "Current Assets", "Asset", 6_500_000),
    (1104, "Other Current Assets",              "BS", "Current Assets", "Asset", 4_200_000),
    (2001, "Share Capital",                     "BS", "Equity", "Liability", 25_000_000),
    (2002, "Reserves & Surplus",                "BS", "Equity", "Liability", 62_000_000),
    (2101, "Term Loan",                         "BS", "Non-current Liabilities", "Liability", 30_000_000),
    (2201, "Working Capital Borrowings",        "BS", "Current Liabilities", "Liability", 15_000_000),
    (2202, "Trade Payables",                    "BS", "Current Liabilities", "Liability", 22_000_000),
    (2203, "Other Current Liabilities",         "BS", "Current Liabilities", "Liability", 9_700_000),
]

USERS_NORMAL = ["priya.k", "rahul.s", "anita.d", "vikram.p"]
NARR = {
    "Income": ["Invoice raised for supply of components", "Sales as per dispatch", "Export shipment invoice"],
    "Expense": ["Being bill booked", "Invoice accounted", "Expense for the month", "As per bill", "Payment booked"],
}


def season_factor(key, period):
    idx = (period.month - 4) % 12  # April = 0
    return SEASON[key][idx]


def rand_date(period, weekday_only=True):
    days = pd.date_range(period.start_time, period.end_time.normalize(), freq="D")
    if weekday_only:
        days = days[days.day_of_week < 6]  # Mon-Sat working
    d = RNG.choice(days)
    hour = int(RNG.choice(range(9, 19)))
    minute = int(RNG.integers(0, 60))
    return pd.Timestamp(d) + pd.Timedelta(hours=hour, minutes=minute)


def inv_no(prefix):
    return f"{prefix}-{int(RNG.integers(1000, 9999))}"


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = []
    tid = 100000
    vol_shock = RNG.normal(1, 0.035, len(MONTHS))  # common demand shock: sales & materials move together

    for code, name, typ, head, nature, base, growth, skey, n, vkey, recurring in COA:
        vendors = V[vkey]
        prefix = "".join(w[0] for w in vendors[0].split()[:3]).upper()
        for i, p in enumerate(MONTHS):
            trend = (1 + growth) ** (i / 12)
            if skey == "sales":
                noise = vol_shock[i] * RNG.normal(1, 0.025)
            else:
                noise = RNG.normal(1, 0.03 if recurring else 0.06)
            month_total = base * trend * season_factor(skey, p) * noise
            # FY increments in April for payroll (step-up instead of smooth)
            if code in (5101, 5102, 5103):
                fy_step = 1.0 if i < 12 else (1 + growth)
                month_total = base * fy_step * season_factor(skey, p) * RNG.normal(1, 0.012)
            if code in (5501,):  # rent fixed, 5% escalation from Apr-2025
                month_total = base * (1.0 if i < 12 else 1.05)
            if code in (5303, 5502, 5602, 5802):  # fixed contracts
                month_total = base * (1.0 if i < 12 else 1.05)

            if recurring or n == 1:
                splits = np.array([1.0])
            else:
                k = max(1, int(RNG.poisson(n)))
                splits = RNG.dirichlet(np.ones(k) * 1.5)

            for s in splits:
                amt = round(month_total * s, 2)
                if amt < 50:
                    continue
                vendor = vendors[int(RNG.integers(0, len(vendors)))] if len(vendors) > 1 else vendors[0]
                if recurring:
                    ts = pd.Timestamp(p.end_time.normalize()) - pd.Timedelta(days=int(RNG.integers(0, 3)))
                    while ts.day_of_week == 6:  # month-end journals on last working day (not Sunday)
                        ts -= pd.Timedelta(days=1)
                    ts += pd.Timedelta(hours=int(RNG.integers(10, 18)), minutes=int(RNG.integers(0, 60)))
                    vtype = "Journal"
                else:
                    ts = rand_date(p)
                    vtype = "Sales" if nature == "Income" else "Purchase"
                tid += 1
                rows.append(dict(
                    txn_id=f"JV{tid}", posting_datetime=ts, account_code=code, account_name=name,
                    party=vendor, invoice_no=inv_no(prefix), voucher_type=vtype,
                    narration=RNG.choice(NARR[nature]) + (f" - {p.strftime('%b-%Y')}" if recurring else ""),
                    amount=amt, posted_by=RNG.choice(USERS_NORMAL),
                ))

    gl = pd.DataFrame(rows)
    planted = []

    def add(**kw):
        nonlocal tid
        tid += 1
        base = dict(txn_id=f"JV{tid}", voucher_type="Purchase", posted_by=RNG.choice(USERS_NORMAL))
        base.update(kw)
        return base

    extra = []
    # 1. Exact duplicate payment (Nov-2025, freight)
    dup = add(posting_datetime=pd.Timestamp("2025-11-12 15:20"), account_code=5401, account_name="Freight Outward",
              party="Speedway Roadlines", invoice_no="SR-7781", narration="Freight bill for Nov dispatches",
              amount=184_500.00)
    extra.append(dup)
    d2 = dict(dup); tid += 1; d2.update(txn_id=f"JV{tid}", posting_datetime=pd.Timestamp("2025-11-19 11:05"),
                                         posted_by="rahul.s")
    extra.append(d2)
    planted.append("Exact duplicate: Speedway Roadlines inv SR-7781 Rs 1,84,500 booked twice (12-Nov-2025 and 19-Nov-2025)")

    # 2. Fuzzy duplicate (Jan-2026, repairs) - vendor name & invoice formatted differently
    extra.append(add(posting_datetime=pd.Timestamp("2026-01-08 12:40"), account_code=5301,
                     account_name="Repairs - Plant & Machinery", party="ABC Engineering Works",
                     invoice_no="INV-1042", narration="Gearbox overhaul - CNC line 2", amount=236_000.00))
    extra.append(add(posting_datetime=pd.Timestamp("2026-01-27 16:10"), account_code=5301,
                     account_name="Repairs - Plant & Machinery", party="A.B.C. Engg. Works",
                     invoice_no="INV1042", narration="Overhaul gearbox CNC line-2", amount=236_000.00))
    planted.append("Fuzzy duplicate: 'ABC Engineering Works' INV-1042 vs 'A.B.C. Engg. Works' INV1042, Rs 2,36,000 (Jan-2026)")

    # 3. Missing rent accrual in Feb-2026
    feb = (gl.account_code == 5501) & (gl.posting_datetime.dt.to_period("M") == pd.Period("2026-02", "M"))
    gl = gl[~feb]
    planted.append("Missing recurring entry: Factory Rent (Joshi Estates LLP) not booked in Feb-2026")

    # 4. Weekend, late-night, round-sum entry by unusual user (Mar-2026)
    extra.append(add(posting_datetime=pd.Timestamp("2026-03-29 23:42"), account_code=5808,
                     account_name="Miscellaneous Expenses", party="Various", invoice_no="ADJ-001",
                     voucher_type="Journal", narration="adjustment", amount=500_000.00, posted_by="temp.user"))
    planted.append("Suspicious entry: Rs 5,00,000 'adjustment' to Misc Expenses on Sunday 29-Mar-2026 23:42 by temp.user")

    # 5. One-off spike: major breakdown repair Mar-2026
    extra.append(add(posting_datetime=pd.Timestamp("2026-03-17 14:05"), account_code=5301,
                     account_name="Repairs - Plant & Machinery", party="Kalpana Hydraulics",
                     invoice_no="KH-5520", narration="Hydraulic press breakdown - main cylinder replacement",
                     amount=850_000.00))
    planted.append("Spike: Repairs - P&M Rs 8,50,000 hydraulic press repair in Mar-2026 (possible capitalisation question)")

    # 6. New, unmapped account from Jan-2026
    for m, amt in [("2026-01", 300_000), ("2026-02", 300_000), ("2026-03", 450_000)]:
        extra.append(add(posting_datetime=pd.Timestamp(f"{m}-20 13:30"), account_code=5999,
                         account_name="Consultancy - Special Projects", party="Nimbus Strategy Consultants",
                         invoice_no=inv_no("NSC"), narration="Retainer for cost optimisation study",
                         amount=float(amt)))
    planted.append("New account 5999 'Consultancy - Special Projects' from Jan-2026 with no reporting head (unmapped)")

    # 7. Split invoices just below approval limit (Feb-Mar 2026)
    for d, a in [("2026-02-03", 49_800), ("2026-02-04", 49_950), ("2026-02-06", 49_700),
                 ("2026-03-02", 49_900), ("2026-03-03", 49_850)]:
        extra.append(add(posting_datetime=pd.Timestamp(f"{d} 17:55"), account_code=5010,
                         account_name="Consumables & Stores", party="Unique Lubricants",
                         invoice_no=inv_no("UL"), narration="Lubricants supply", amount=float(a),
                         posted_by="vikram.p"))
    planted.append(f"Threshold splitting: 5 bills from Unique Lubricants just below Rs {APPROVAL_LIMIT:,} approval limit (Feb-Mar 2026)")

    # 8. Abnormal salary jump in Mar-2026 (salary is normally very stable)
    m = (gl.account_code == 5101) & (gl.posting_datetime.dt.to_period("M") == pd.Period("2026-03", "M"))
    gl.loc[m, "amount"] = (gl.loc[m, "amount"] * 1.10).round(2)
    planted.append("Abnormal move: Salaries - Staff up ~10% in Mar-2026 with no increment cycle (stable account)")
    planted.append("Normal noise (should NOT be red): Power cost swings ~15-25% seasonally (summer peak)")

    gl = pd.concat([gl, pd.DataFrame(extra)], ignore_index=True)
    gl["posting_datetime"] = pd.to_datetime(gl["posting_datetime"])
    gl = gl.sort_values("posting_datetime").reset_index(drop=True)
    gl.insert(1, "date", gl["posting_datetime"].dt.date)
    gl.insert(2, "month", gl["posting_datetime"].dt.strftime("%Y-%m"))

    # Chart of accounts file (5999 deliberately has blank head)
    coa = pd.DataFrame([dict(account_code=c[0], account_name=c[1], type=c[2], reporting_head=c[3], nature=c[4])
                        for c in COA] +
                       [dict(account_code=b[0], account_name=b[1], type=b[2], reporting_head=b[3], nature=b[4])
                        for b in BS] +
                       [dict(account_code=5999, account_name="Consultancy - Special Projects", type="PL",
                             reporting_head=None, nature="Expense")])

    # Trial balance: P&L = month movement from GL; BS = synthetic closing balances
    pl = gl.groupby(["month", "account_code", "account_name"], as_index=False)["amount"].sum()
    bs_rows = []
    for i, p in enumerate(MONTHS):
        for code, name, typ, head, nature, base in BS:
            drift = {1001: -0.004, 1102: 0.010, 1101: 0.006, 1103: 0.0, 2101: -0.012, 2202: 0.008}.get(code, 0.003)
            val = base * (1 + drift) ** i * RNG.normal(1, 0.03)
            if code == 1102 and i >= 21:  # receivables build-up at year end
                val *= 1.12
            bs_rows.append(dict(month=p.strftime("%Y-%m"), account_code=code, account_name=name, amount=round(val, 2)))
    tb = pd.concat([pl, pd.DataFrame(bs_rows)], ignore_index=True).sort_values(["month", "account_code"])

    # Budget: plan for each P&L account (FY targets, smoother than actual)
    bud = []
    for code, name, typ, head, nature, base, growth, skey, n, vkey, recurring in COA:
        for i, p in enumerate(MONTHS):
            fy = 0 if i < 12 else 1
            target_growth = growth + (0.03 if nature == "Income" else -0.01)
            b = base * (1 + target_growth) ** fy * season_factor(skey, p)
            bud.append(dict(month=p.strftime("%Y-%m"), account_code=code, account_name=name, budget=round(b, -3)))
    budget = pd.DataFrame(bud)

    with pd.ExcelWriter(os.path.join(OUT, "chart_of_accounts.xlsx")) as w:
        coa.to_excel(w, index=False, sheet_name="COA")
    with pd.ExcelWriter(os.path.join(OUT, "gl_transactions.xlsx")) as w:
        gl.to_excel(w, index=False, sheet_name="GL")
    with pd.ExcelWriter(os.path.join(OUT, "trial_balance_monthly.xlsx")) as w:
        tb.to_excel(w, index=False, sheet_name="TB")
    with pd.ExcelWriter(os.path.join(OUT, "budget.xlsx")) as w:
        budget.to_excel(w, index=False, sheet_name="Budget")
    with open(os.path.join(OUT, "planted_issues.txt"), "w", encoding="utf-8") as f:
        f.write("PLANTED ISSUES - for presenter reference only\n\n" + "\n".join(f"{i+1}. {t}" for i, t in enumerate(planted)))

    print(f"GL lines: {len(gl):,} | TB rows: {len(tb):,} | Budget rows: {len(budget):,}")
    print("Files written to", OUT)


if __name__ == "__main__":
    main()
