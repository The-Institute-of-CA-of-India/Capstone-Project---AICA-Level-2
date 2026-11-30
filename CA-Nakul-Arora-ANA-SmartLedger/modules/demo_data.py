"""Synthetic demonstration ledger for a FICTIONAL Indian business.

No real client names, PAN, GSTIN or bank details are used. Clean rows are generated so that they
trigger no rule under the default configuration; exceptions are then injected deliberately and
recorded in an expected-results table used by the automated tests.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

import pandas as pd

DEMO_ENTITY = "Kaveri Handloom Traders (Fictional Demo Entity)"
PERIOD = (date(2025, 4, 1), date(2026, 3, 31))

# ledger: (side, low, high, parties, narration templates)
LEDGERS = {
    "Purchases - Fabric": ("Dr", 40_000, 160_000, ["Alpha Yarn Suppliers", "Meridian Weaves", "Deccan Cotton Mills"],
                           ["Purchase of cotton fabric vide bill {n}", "Purchase of silk yarn vide bill {n}"]),
    "Sales - Domestic": ("Cr", 50_000, 180_000, ["Riverside Retail Stores", "Orchid Fashion House", "Lotus Garments",
                                                  "Northstar Boutique"],
                         ["Sale of handloom sarees vide invoice {n}", "Sale of cotton fabric vide invoice {n}"]),
    "Freight Inward": ("Dr", 2_000, 6_000, ["Swift Roadlines", "Coastal Carriers"],
                       ["Freight on inward consignment LR {n}"]),
    "Rent": ("Dr", 42_000, 46_000, ["Sunbeam Properties"], ["Rent for godown premises for the month"]),
    "Salaries": ("Dr", 15_000, 35_000, ["Staff Payroll"], ["Salary paid to staff for the month"]),
    "Electricity Charges": ("Dr", 6_000, 12_000, ["State Power Distribution Co"], ["Electricity bill for godown"]),
    "Telephone & Internet": ("Dr", 1_500, 3_500, ["Skyline Telecom"], ["Broadband and telephone bill"]),
    "Travelling Expenses": ("Dr", 3_000, 9_000, ["Horizon Travels"], ["Travel to supplier location for sourcing"]),
    "Office Expenses": ("Dr", 800, 2_500, ["City Stationers", "Corner Mart"], ["Office consumables purchased"]),
    "Repairs & Maintenance": ("Dr", 2_500, 7_500, ["Prime Engineering Works"], ["Repair of looms and machinery"]),
    "Professional Fees": ("Dr", 10_000, 25_000, ["Lexicon Consultants"], ["Professional fees for compliance work"]),
    "Bank Charges": ("Dr", 100, 600, ["Bank"], ["Bank charges debited"]),
    "Advertisement": ("Dr", 5_000, 15_000, ["Brightside Media"], ["Advertisement in trade magazine"]),
    "Staff Welfare": ("Dr", 1_000, 3_000, ["Annapurna Caterers"], ["Refreshments for staff meeting"]),
    "Printing & Stationery": ("Dr", 700, 2_000, ["City Stationers"], ["Printing of invoices and letterheads"]),
}
WEIGHTS = {"Purchases - Fabric": 14, "Sales - Domestic": 16, "Freight Inward": 8, "Rent": 3, "Salaries": 6,
           "Electricity Charges": 3, "Telephone & Internet": 3, "Travelling Expenses": 5, "Office Expenses": 6,
           "Repairs & Maintenance": 4, "Professional Fees": 3, "Bank Charges": 5, "Advertisement": 3,
           "Staff Welfare": 4, "Printing & Stationery": 3}
PREFIX = {"Dr": "PV", "Cr": "SV"}


def _weekday_in_period(rng: random.Random) -> date:
    span = (PERIOD[1] - PERIOD[0]).days
    while True:
        d = PERIOD[0] + timedelta(days=rng.randint(0, span))
        if d.weekday() < 5:
            return d


def _clean_amount(rng: random.Random, low: float, high: float) -> float:
    while True:
        amt = round(rng.uniform(low, high), 2)
        if amt % 1000 != 0:  # never an accidental round figure
            return amt


def _clean_row(rng, ledger=None) -> dict:
    ledger = ledger or rng.choices(list(WEIGHTS), weights=list(WEIGHTS.values()))[0]
    side, low, high, parties, narrs = LEDGERS[ledger]
    amt = _clean_amount(rng, low, high)
    return {
        "Date": _weekday_in_period(rng), "Voucher No": "", "Ledger Name": ledger,
        "Party Name": rng.choice(parties), "Narration": rng.choice(narrs).format(n=rng.randint(1000, 9999)),
        "Debit": amt if side == "Dr" else 0.0, "Credit": amt if side == "Cr" else 0.0, "_expected": set(),
    }


def _next_weekend(d: date, target: int) -> date:
    return d + timedelta(days=(target - d.weekday()) % 7 or 7) if d.weekday() != target else d


def generate_demo_ledger(n_clean: int = 455, seed: int = 2025) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (ledger_df, expected_results_df). Ledger uses user-facing column names."""
    rng = random.Random(seed)
    rows = [_clean_row(rng) for _ in range(n_clean)]
    injected: list[dict] = []

    def inject(row: dict, cats: set[str], note: str):
        row["_expected"] = set(cats)
        row["_note"] = note
        injected.append(row)

    # Duplicates: exact copies of existing clean rows (new voucher number assigned later)
    for i in rng.sample(range(n_clean), 4):
        dup = dict(rows[i])
        inject(dup, {"DUPLICATE"}, f"Duplicate of an existing {dup['Ledger Name']} entry")

    for _ in range(6):
        r = _clean_row(rng, rng.choice(["Office Expenses", "Travelling Expenses", "Staff Welfare", "Freight Inward"]))
        r["Narration"] = rng.choice(["", "-", "NA"])
        inject(r, {"MISSING_NARRATION"}, "Narration removed")

    missing_vch = []
    for _ in range(5):
        r = _clean_row(rng, rng.choice(["Repairs & Maintenance", "Advertisement", "Electricity Charges"]))
        missing_vch.append(r)
        inject(r, {"MISSING_VOUCHER"}, "Voucher number left blank")

    for led, amt in [("Office Expenses", 18_450.75), ("Travelling Expenses", 64_380.40),
                     ("Repairs & Maintenance", 58_725.10), ("Staff Welfare", 21_990.35)]:
        r = _clean_row(rng, led)
        r["Debit"] = amt
        inject(r, {"LARGE_AMOUNT"}, f"Amount far above typical {led} entries")

    for led, amt in [("Purchases - Fabric", 100_000), ("Purchases - Fabric", 150_000),
                     ("Sales - Domestic", 200_000), ("Purchases - Fabric", 120_000), ("Sales - Domestic", 50_000)]:
        r = _clean_row(rng, led)
        side = LEDGERS[led][0]
        r["Debit"], r["Credit"] = (float(amt), 0.0) if side == "Dr" else (0.0, float(amt))
        inject(r, {"ROUND_AMOUNT"}, "Round amount")

    for i in range(6):
        r = _clean_row(rng)
        r["Date"] = _next_weekend(r["Date"], 5 + i % 2)
        if r["Date"] > PERIOD[1]:
            r["Date"] -= timedelta(days=7)
        inject(r, {"WEEKEND"}, "Posted on a weekend")

    personal = [("Staff Welfare", "School fees for director's daughter", 18_500.00),
                ("Travelling Expenses", "Family vacation to Goa - air tickets", 42_750.00 + 0.5),
                ("Office Expenses", "Gold coin purchased for Diwali", 9_850.25),
                ("Telephone & Internet", "Netflix subscription annual plan", 1_499.00),
                ("Staff Welfare", "Gym membership of proprietor", 2_400.75)]
    for led, narr, amt in personal:
        r = _clean_row(rng, led)
        r["Narration"], r["Debit"] = narr, amt
        cats = {"PERSONAL_EXPENSE"}
        inject(r, cats, "Personal-looking narration")
    # 42,750.50 in Travelling Expenses (median ~6,000) is also unusually large by design
    injected[-4]["_expected"].add("LARGE_AMOUNT")
    # 18,500 in Staff Welfare (median ~2,000) is also unusually large by design
    injected[-5]["_expected"].add("LARGE_AMOUNT")

    for led in ["Freight Inward", "Bank Charges", "Office Expenses"]:
        r = _clean_row(rng, led)
        r["Debit"] = -r["Debit"]
        inject(r, {"NEGATIVE_AMOUNT"}, "Negative debit instead of reversal")

    for led in ["Sales - Domestic", "Purchases - Fabric", "Freight Inward"]:
        r = _clean_row(rng, led)
        r["Debit"] = r["Credit"] = max(r["Debit"], r["Credit"])
        r["Credit"] = round(r["Credit"] * 0.37, 2)
        inject(r, {"BOTH_DR_CR"}, "Both debit and credit on one line")

    for d in [date(2025, 3, 28), date(2025, 3, 31), date(2026, 4, 2), date(2026, 4, 7)]:
        r = _clean_row(rng)
        r["Date"] = d
        inject(r, {"OUT_OF_PERIOD"}, "Dated outside FY 2025-26")

    # Multi-exception rows (demonstrate de-duplicated exposure)
    r = _clean_row(rng, "Purchases - Fabric")
    r["Date"], r["Debit"], r["Narration"] = date(2025, 9, 14), 250_000.0, ""
    inject(r, {"WEEKEND", "ROUND_AMOUNT", "MISSING_NARRATION"}, "Sunday, round, no narration")
    r = _clean_row(rng, "Travelling Expenses")
    r["Date"], r["Narration"], r["Debit"] = date(2025, 12, 27), "Personal holiday trip hotel booking", 8_650.80
    inject(r, {"WEEKEND", "PERSONAL_EXPENSE"}, "Saturday personal expense")
    r = _clean_row(rng, "Advertisement")
    r["Debit"] = 300_000.0
    inject(r, {"LARGE_AMOUNT", "ROUND_AMOUNT"}, "Large round advertisement payment")
    r = _clean_row(rng, "Repairs & Maintenance")
    r["Debit"] = 150_000.0
    missing_vch.append(r)
    inject(r, {"LARGE_AMOUNT", "ROUND_AMOUNT", "MISSING_VOUCHER"}, "Large round repair without voucher")

    all_rows = rows + injected
    all_rows.sort(key=lambda x: x["Date"])
    counters = {"PV": 0, "SV": 0}
    for row in all_rows:
        pref = "SV" if row["Credit"] > 0 and row["Debit"] == 0 else "PV"
        counters[pref] += 1
        row["Voucher No"] = f"{pref}/25-26/{counters[pref]:04d}"
    for row in missing_vch:
        row["Voucher No"] = ""

    ledger = pd.DataFrame(all_rows)
    expected = []
    for idx, row in ledger.iterrows():
        for cat in sorted(row["_expected"]):
            expected.append({"source_row": idx + 2, "voucher_no": row["Voucher No"] or "(blank)",
                             "date": row["Date"].isoformat(), "ledger": row["Ledger Name"],
                             "amount": max(abs(row["Debit"]), abs(row["Credit"])), "expected_category": cat,
                             "note": row.get("_note", "")})
    ledger = ledger.drop(columns=["_expected", "_note"])
    ledger["Date"] = pd.to_datetime(ledger["Date"]).dt.strftime("%d-%m-%Y")
    return ledger, pd.DataFrame(expected)
