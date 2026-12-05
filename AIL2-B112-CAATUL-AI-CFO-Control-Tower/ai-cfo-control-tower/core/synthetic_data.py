"""
Synthetic financial data generator — ABC Industries Private Limited.

ABC Industries Private Limited is a FICTIONAL Indian company created solely
for demonstration of this capstone application. All figures below are
synthetic and randomly generated (seeded for reproducibility); they do not
represent any real company, client, or financial data. Reporting currency: INR.

Deliberate exceptions are seeded into the General Ledger (duplicates,
round-figure postings, weekend postings, unusual month-end postings, unusual
debit/credit movements) so Module 1 has real anomalies to detect. An answer
key of what was planted is written separately to tests/_fixtures_answer_key.json
for our own test validation — it is NOT loaded by the app, so the detector is
tested honestly rather than against its own crib sheet.
"""

from __future__ import annotations

import json
import os
import random
from datetime import date, timedelta

import numpy as np
import pandas as pd

COMPANY_NAME = "ABC Industries Private Limited"
CURRENCY = "INR"
SEED = 42

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE_DIR = os.path.join(HERE, "..", "data", "sample")
FIXTURES_DIR = os.path.join(HERE, "..", "tests")

CUSTOMER_NAMES = [
    "Nova Retail Chain Ltd", "Pinnacle Insurance Co", "Swastik Logistics Pvt Ltd",
    "Meridian Telecom Services", "Garuda Energy Ltd", "Bluewave Bank Ltd",
    "Horizon Healthcare Pvt Ltd", "Trident Manufacturing Co", "Oceanic Shipping Ltd",
    "Civic Municipal Corporation", "State Transport Undertaking", "Regional Power Distribution Co",
    "Apex Consumer Durables", "Silverline Textiles Ltd", "Crestline Pharma Pvt Ltd",
    "National Housing Finance Ltd", "Zenith Airlines Pvt Ltd", "Coastal Ports Authority",
    "Prime Motors India Ltd", "Falcon Technologies Pvt Ltd", "Everest Cement Ltd",
    "Lotus Hospitality Group", "Sunrise FMCG Ltd", "Ganga Agro Processing Ltd",
    "Metro Water Board",
]

VENDOR_NAMES = [
    "Shree Infra Facilities Services", "Quickserve IT Solutions Pvt Ltd",
    "National Security Guards Pvt Ltd", "CleanDesk Housekeeping Services",
    "PowerGrid Electrical Contractors", "Reliable Office Supplies",
    "SwiftNet Telecom Pvt Ltd", "Capital HR Staffing Solutions",
    "Everyday Caterers Pvt Ltd", "Metro Cab & Fleet Services",
    "Aarav Stationery Mart", "Horizon Facility Management",
    "BlueSky Travel Desk", "Sterling Legal Associates",
    "Apex Payroll Processors", "Compass Audit & Tax Advisors",
    "Reddy Electricals & Repairs", "Vendor Print & Packaging Co",
    "Secure Data Shredding Services", "GreenLine AMC Services",
]

REVENUE_LEDGERS = [
    "Service Income - Govt BPO Operations",
    "Service Income - Private Sector BPO Operations",
    "Other Operating Income",
]

DIRECT_COST_LEDGERS = [
    "Direct Manpower Cost - Operations",
    "Telecom & Connectivity Cost",
    "Software & Tools Licence Cost",
]

OPEX_LEDGERS = [
    "Salaries & Wages", "Staff Welfare Expenses", "Rent", "Electricity Charges",
    "Repairs & Maintenance - Office", "Travelling & Conveyance",
    "Professional & Consultancy Fees", "Printing & Stationery",
    "Telephone & Internet Expenses", "Insurance", "Office & General Expenses",
    "Bank Charges", "Business Promotion Expenses", "Director's Remuneration",
    "Security & Housekeeping Charges", "Recruitment & Training Expenses",
]

NON_OPERATING_LEDGERS = ["Interest on Term Loan", "Depreciation & Amortisation"]

BS_CONTRA_LEDGERS = [
    "Sundry Debtors", "Sundry Creditors", "Bank Account - HDFC Bank",
    "Bank Account - ICICI Bank", "Cash in Hand", "TDS Receivable",
    "GST Input Tax Credit", "GST Output Liability", "TDS Payable",
    "Provision for Expenses",
]

VOUCHER_TYPES = ["Sales", "Purchase", "Payment", "Receipt", "Journal", "Contra"]


def _rng(seed=SEED):
    return np.random.default_rng(seed)


def _weekday_name(d: date) -> str:
    return d.strftime("%A")


def generate_general_ledger(year: int, month: int, n_entries: int = 480, seed: int = SEED):
    """Generate one month of GL postings with deliberately planted exceptions.

    Returns (df, exceptions) where exceptions is a list of dicts describing
    what was planted and why, keyed by Voucher_No — used only by our own
    tests, never shipped to the app's sample data.
    """
    rng = _rng(seed)
    random.seed(seed)

    start = date(year, month, 1)
    end = date(year + (month == 12), (month % 12) + 1, 1) - timedelta(days=1)
    n_days = (end - start).days + 1
    weekdays_only = [i for i in range(n_days) if (start + timedelta(days=i)).weekday() < 5]

    rows = []
    exceptions = []
    voucher_counter = 1000

    def new_voucher():
        nonlocal voucher_counter
        voucher_counter += 1
        return f"V{year}{month:02d}-{voucher_counter}"

    def add_row(d, ledger, narration, vtype, debit=0.0, credit=0.0, voucher=None):
        v = voucher or new_voucher()
        rows.append({
            "Date": d, "Voucher_No": v, "Ledger_Name": ledger, "Narration": narration,
            "Voucher_Type": vtype, "Debit_Amount": round(debit, 2), "Credit_Amount": round(credit, 2),
        })
        return v

    # --- Base population of "normal" transactions ---
    # Routine business postings happen on working days; weekend dates are reserved for the
    # deliberately planted "weekend posting" exceptions below, so that flag carries real signal.
    for _ in range(n_entries):
        day_offset = int(rng.choice(weekdays_only))
        d = start + timedelta(days=day_offset)
        category = rng.choice(["revenue", "direct_cost", "opex", "debtor_receipt", "creditor_payment"],
                               p=[0.18, 0.12, 0.35, 0.18, 0.17])

        if category == "revenue":
            ledger = rng.choice(REVENUE_LEDGERS)
            cust = rng.choice(CUSTOMER_NAMES)
            amt = float(rng.normal(450000, 180000))
            amt = max(25000, amt)
            v = new_voucher()
            add_row(d, ledger, f"Being service income invoiced to {cust}", "Sales", credit=amt, voucher=v)
            add_row(d, "Sundry Debtors", f"Being service income invoiced to {cust}", "Sales", debit=amt, voucher=v)

        elif category == "direct_cost":
            ledger = rng.choice(DIRECT_COST_LEDGERS)
            amt = float(max(5000, rng.normal(120000, 50000)))
            v = new_voucher()
            add_row(d, ledger, f"Being {ledger.lower()} for the month", "Purchase", debit=amt, voucher=v)
            add_row(d, "Sundry Creditors", f"Being {ledger.lower()} booked", "Purchase", credit=amt, voucher=v)

        elif category == "opex":
            ledger = rng.choice(OPEX_LEDGERS)
            amt = float(max(2000, rng.normal(65000, 40000)))
            vend = rng.choice(VENDOR_NAMES)
            v = new_voucher()
            add_row(d, ledger, f"Being {ledger.lower()} paid/payable to {vend}", "Journal", debit=amt, voucher=v)
            add_row(d, "Sundry Creditors", f"Being {ledger.lower()} payable to {vend}", "Journal", credit=amt, voucher=v)

        elif category == "debtor_receipt":
            cust = rng.choice(CUSTOMER_NAMES)
            amt = float(max(20000, rng.normal(380000, 150000)))
            bank = rng.choice(["Bank Account - HDFC Bank", "Bank Account - ICICI Bank"])
            v = new_voucher()
            add_row(d, bank, f"Being amount received from {cust}", "Receipt", debit=amt, voucher=v)
            add_row(d, "Sundry Debtors", f"Being amount received from {cust}", "Receipt", credit=amt, voucher=v)

        else:  # creditor_payment
            vend = rng.choice(VENDOR_NAMES)
            amt = float(max(10000, rng.normal(140000, 60000)))
            bank = rng.choice(["Bank Account - HDFC Bank", "Bank Account - ICICI Bank"])
            v = new_voucher()
            add_row(d, "Sundry Creditors", f"Being payment made to {vend}", "Payment", debit=amt, voucher=v)
            add_row(d, bank, f"Being payment made to {vend}", "Payment", credit=amt, voucher=v)

    # --- Planted exception #1: duplicate-looking transactions ---
    # Duplicate an ENTIRE voucher (both debit and credit legs) under a new voucher number,
    # so the GL stays balanced — this mirrors a real "invoice booked twice" scenario.
    all_vouchers = sorted({r["Voucher_No"] for r in rows})
    dup_source_vouchers = rng.choice(all_vouchers, size=6, replace=False)
    for src_voucher in dup_source_vouchers:
        src_legs = [r for r in rows if r["Voucher_No"] == src_voucher]
        v = new_voucher()
        for leg in src_legs:
            rows.append({**leg, "Voucher_No": v})
        first_leg = src_legs[0]
        exceptions.append({"voucher_no": v, "type": "duplicate_transaction",
                            "reason": f"Near-duplicate of voucher {src_voucher} ({first_leg['Ledger_Name']} "
                                      f"on {first_leg['Date']}), same amount, both legs reposted."})

    # --- Planted exception #2: round-figure transactions on expense ledgers ---
    for _ in range(10):
        d = start + timedelta(days=int(rng.integers(0, n_days)))
        ledger = rng.choice(OPEX_LEDGERS)
        amt = float(rng.choice([100000, 200000, 250000, 500000, 1000000, 1500000]))
        vend = rng.choice(VENDOR_NAMES)
        v = add_row(d, ledger, f"Being {ledger.lower()} paid to {vend} (round sum)", "Journal", debit=amt)
        add_row(d, "Sundry Creditors", f"Being {ledger.lower()} payable to {vend}", "Journal", credit=amt, voucher=v)
        exceptions.append({"voucher_no": v, "type": "round_figure_transaction",
                            "reason": f"Suspiciously round amount (INR {amt:,.0f}) for an expense ledger."})

    # --- Planted exception #3: weekend postings ---
    weekend_days = [start + timedelta(days=i) for i in range(n_days)
                    if (start + timedelta(days=i)).weekday() >= 5]
    for _ in range(8):
        d = random.choice(weekend_days) if weekend_days else start
        ledger = rng.choice(OPEX_LEDGERS + DIRECT_COST_LEDGERS)
        amt = float(max(15000, rng.normal(90000, 30000)))
        vend = rng.choice(VENDOR_NAMES)
        v = add_row(d, ledger, f"Being {ledger.lower()} booked for {vend}", "Journal", debit=amt)
        add_row(d, "Sundry Creditors", f"Being {ledger.lower()} payable to {vend}", "Journal", credit=amt, voucher=v)
        exceptions.append({"voucher_no": v, "type": "weekend_posting",
                            "reason": f"Posted on a {_weekday_name(d)} ({d}); unusual for routine operating expense."})

    # --- Planted exception #4: unusual month-end postings (last 2 days, large one-off provisions) ---
    for _ in range(6):
        d = end - timedelta(days=int(rng.integers(0, 2)))
        amt = float(rng.normal(850000, 200000))
        v = add_row(d, "Provision for Expenses", "Being year-end style provision entry passed at month-end",
                    "Journal", credit=amt)
        add_row(d, rng.choice(OPEX_LEDGERS), "Being provision for expenses not yet invoiced",
                 "Journal", debit=amt, voucher=v)
        exceptions.append({"voucher_no": v, "type": "unusual_month_end_posting",
                            "reason": f"Large provision (INR {amt:,.0f}) passed in the last 2 days of the month."})

    # --- Planted exception #5: unusual debit/credit direction (expense ledger credited / reversed) ---
    for _ in range(5):
        d = start + timedelta(days=int(rng.integers(0, n_days)))
        ledger = rng.choice(OPEX_LEDGERS)
        amt = float(max(40000, rng.normal(175000, 60000)))
        v = add_row(d, ledger, "Being reversal of earlier expense entry — reason not evidenced",
                    "Journal", credit=amt)
        add_row(d, "Sundry Creditors", "Being reversal of earlier expense booking", "Journal", debit=amt, voucher=v)
        exceptions.append({"voucher_no": v, "type": "unusual_debit_credit_movement",
                            "reason": f"Expense ledger '{ledger}' credited (reversed) INR {amt:,.0f} with no "
                                      f"supporting cross-reference."})

    df = pd.DataFrame(rows).sort_values(["Date", "Voucher_No"]).reset_index(drop=True)
    return df, exceptions


def generate_pl(current: bool, seed: int = SEED):
    """Simplified Schedule III style P&L lines for a BPO services company."""
    rng = _rng(seed if current else seed + 1)
    base = {
        "Revenue from Operations": 1.0,
        "Other Income": 0.015,
        "Direct Operating Cost": -0.42,
        "Employee Benefit Expense": -0.22,
        "Other Operating Expenses": -0.09,
        "Depreciation & Amortisation": -0.035,
        "Finance Cost": -0.02,
    }
    revenue_base = 9_60_00_000  # ~INR 9.6 crore/month base
    if not current:
        revenue_base *= 0.97  # previous month slightly lower revenue

    rows = []
    for head, ratio in base.items():
        noise = rng.normal(1.0, 0.04)
        amt = revenue_base * ratio * noise
        if current and head == "Other Operating Expenses":
            amt *= 1.55  # deliberate adverse spike this month for variance analysis to catch
        if current and head == "Revenue from Operations":
            amt *= 0.985  # slight revenue dip this month
        rows.append({"Head": head, "Amount_INR": round(amt, 0)})
    return pd.DataFrame(rows)


def compute_pl_subtotals(pl_df: pd.DataFrame) -> pd.DataFrame:
    vals = dict(zip(pl_df["Head"], pl_df["Amount_INR"]))
    revenue = vals.get("Revenue from Operations", 0) + vals.get("Other Income", 0)
    gross_profit = revenue + vals.get("Direct Operating Cost", 0)
    ebitda = gross_profit + vals.get("Employee Benefit Expense", 0) + vals.get("Other Operating Expenses", 0)
    ebit = ebitda + vals.get("Depreciation & Amortisation", 0)
    pbt = ebit + vals.get("Finance Cost", 0)
    extra = pd.DataFrame([
        {"Head": "Total Income", "Amount_INR": round(revenue, 0)},
        {"Head": "Gross Profit", "Amount_INR": round(gross_profit, 0)},
        {"Head": "EBITDA", "Amount_INR": round(ebitda, 0)},
        {"Head": "EBIT", "Amount_INR": round(ebit, 0)},
        {"Head": "Profit Before Tax (PBT)", "Amount_INR": round(pbt, 0)},
    ])
    return pd.concat([pl_df, extra], ignore_index=True)


def generate_budget_vs_actual(actual_pl: pd.DataFrame, seed: int = SEED):
    rng = _rng(seed + 2)
    rows = []
    for _, r in actual_pl.iterrows():
        head, actual = r["Head"], r["Amount_INR"]
        if head in ("Employee Benefit Expense",):
            budget = actual / rng.normal(1.12, 0.01)  # actual materially over budget (adverse)
        elif head in ("Direct Operating Cost",):
            budget = actual / rng.normal(0.95, 0.01)  # actual favourable vs budget
        else:
            budget = actual / rng.normal(1.0, 0.03)
        rows.append({"Head": head, "Budget_INR": round(budget, 0), "Actual_INR": round(actual, 0)})
    return pd.DataFrame(rows)


def generate_ageing(names, seed_offset, total_mean=950000, total_sd=550000, n_overdue_heavy=3,
                     anchors: dict | None = None, overdue_heavy_names: set | None = None):
    """anchors: {name: fixed Total_Outstanding_INR} — lets us plant specific concentration-risk
    customers (e.g. large government clients) instead of relying purely on random draws.
    overdue_heavy_names: names that should skew toward the older ageing buckets, by name rather
    than by list position (so anchor customers can also be made overdue-heavy if desired)."""
    rng = _rng(SEED + seed_offset)
    anchors = anchors or {}
    overdue_heavy_names = overdue_heavy_names or set()
    buckets = ["0-30 Days", "31-60 Days", "61-90 Days", "91-180 Days", "Above 180 Days"]
    rows = []
    for i, name in enumerate(names):
        if name in anchors:
            total = float(anchors[name])
        else:
            total = max(50000, rng.normal(total_mean, total_sd))
        if name in overdue_heavy_names or i < n_overdue_heavy:
            weights = rng.dirichlet([1, 1, 2, 4, 5])  # skewed heavily overdue
        else:
            weights = rng.dirichlet([6, 3, 1.2, 0.5, 0.2])  # mostly current
        amounts = (weights * total).round(0)
        row = {"Name": name}
        row.update({b: amt for b, amt in zip(buckets, amounts)})
        row["Total_Outstanding_INR"] = round(sum(amounts), 0)
        rows.append(row)
    return pd.DataFrame(rows)


def generate_cashflow_inputs(opening_balance=1_85_00_000, seed: int = SEED):
    rng = _rng(seed + 3)
    weeks = [f"Week {i+1}" for i in range(13)]
    collections = rng.normal(1_05_00_000, 18_00_000, size=13).clip(min=30_00_000)
    payments = rng.normal(1_00_00_000, 15_00_000, size=13).clip(min=30_00_000)
    # Plant a deliberate shortfall risk around week 7-8: a large payment (e.g. annual insurance /
    # statutory remittance) with collections dipping at the same time.
    payments[6] *= 1.9
    collections[7] *= 0.65
    df = pd.DataFrame({
        "Week": weeks,
        "Expected_Collections_INR": collections.round(0),
        "Expected_Payments_INR": payments.round(0),
    })
    return opening_balance, df


def build_trial_balance(gl_df: pd.DataFrame) -> pd.DataFrame:
    tb = gl_df.groupby("Ledger_Name", as_index=False)[["Debit_Amount", "Credit_Amount"]].sum()
    tb["Closing_Debit"] = (tb["Debit_Amount"] - tb["Credit_Amount"]).clip(lower=0).round(0)
    tb["Closing_Credit"] = (tb["Credit_Amount"] - tb["Debit_Amount"]).clip(lower=0).round(0)
    return tb.sort_values("Ledger_Name").reset_index(drop=True)


def generate_all(out_dir: str = SAMPLE_DIR, fixtures_dir: str = FIXTURES_DIR):
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(fixtures_dir, exist_ok=True)

    gl_df, exceptions = generate_general_ledger(2025, 9, n_entries=480)
    tb_df = build_trial_balance(gl_df)

    pl_current = compute_pl_subtotals(generate_pl(current=True))
    pl_previous = compute_pl_subtotals(generate_pl(current=False))
    bva_df = generate_budget_vs_actual(generate_pl(current=True))

    # Receivables scaled to be consistent with ~INR 9.6 crore/month revenue (≈70-75 day DSO,
    # realistic for a BPO with government-sector clients whose payment cycles run slow), with
    # two government clients deliberately concentrated and overdue-heavy — a genuine, common
    # treasury risk for a govt + private sector BPO, which Module 3 should surface.
    cust_ageing = generate_ageing(
        CUSTOMER_NAMES, seed_offset=10, total_mean=7_000_000, total_sd=3_000_000, n_overdue_heavy=3,
        anchors={"Civic Municipal Corporation": 42_000_000, "State Transport Undertaking": 33_000_000},
        overdue_heavy_names={"Civic Municipal Corporation", "State Transport Undertaking"},
    )
    vend_ageing = generate_ageing(VENDOR_NAMES, seed_offset=20, total_mean=420000, total_sd=220000,
                                    n_overdue_heavy=2)
    opening_balance, cf_df = generate_cashflow_inputs()

    files = {
        "General_Ledger_Sep2025.xlsx": {"General Ledger": gl_df},
        "Trial_Balance_Sep2025.xlsx": {"Trial Balance": tb_df},
        "PL_Current_Sep2025.xlsx": {"P&L": pl_current},
        "PL_Previous_Aug2025.xlsx": {"P&L": pl_previous},
        "Budget_vs_Actual_Sep2025.xlsx": {"Budget vs Actual": bva_df},
        "Customer_Ageing_Sep2025.xlsx": {"Customer Ageing": cust_ageing},
        "Vendor_Ageing_Sep2025.xlsx": {"Vendor Ageing": vend_ageing},
        "Cashflow_Inputs_Sep2025.xlsx": {
            "Opening Balance": pd.DataFrame([{"Opening_Cash_Bank_Balance_INR": opening_balance}]),
            "Weekly Forecast Inputs": cf_df,
        },
    }

    note = (f"SYNTHETIC DATA — {COMPANY_NAME}. Generated for demonstration purposes only. "
            f"Not real financial data. Currency: {CURRENCY}.")

    for fname, sheets in files.items():
        path = os.path.join(out_dir, fname)
        with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
            workbook = writer.book
            note_fmt = workbook.add_format({"italic": True, "font_color": "#7A5B00", "font_size": 9})
            header_fmt = workbook.add_format({"bold": True, "bg_color": "#0A1F44", "font_color": "#FFFFFF"})
            for sheet_name, df in sheets.items():
                df.to_excel(writer, sheet_name=sheet_name[:31], index=False, startrow=1)
                ws = writer.sheets[sheet_name[:31]]
                ws.write(0, 0, note, note_fmt)
                for col_idx, col_name in enumerate(df.columns):
                    ws.write(1, col_idx, col_name, header_fmt)
                    width = max(14, min(42, int(df[col_name].astype(str).str.len().max() or 14) + 2))
                    ws.set_column(col_idx, col_idx, width)

    with open(os.path.join(fixtures_dir, "_fixtures_answer_key.json"), "w") as f:
        json.dump({"planted_exceptions": exceptions, "company": COMPANY_NAME,
                    "note": "Internal test fixture only — not shipped with sample data, "
                            "not read by the app."}, f, indent=2, default=str)

    return list(files.keys())


if __name__ == "__main__":
    created = generate_all()
    print("Generated synthetic sample data files:")
    for c in created:
        print(" -", c)
