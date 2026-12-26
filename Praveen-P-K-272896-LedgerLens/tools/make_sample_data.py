"""
Generates the demo dataset for LedgerLens.

The demo company is a fictitious manufacturing and trading entity. Anomalies are
deliberately planted so that every rule in the scrutiny engine has something to
find during the capstone demonstration.

Run:  python tools/make_sample_data.py
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(27)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(parents=True, exist_ok=True)

FY_START = date(2025, 4, 1)
FY_END = date(2026, 3, 31)

PARTIES = {
    "Purchases": [
        "Vaishnav Steels Pvt Ltd",
        "Kerala Polymers LLP",
        "Southern Packaging Co",
        "Anand Traders",
        "Malabar Metals Pvt Ltd",
    ],
    "Professional Charges": [
        "Nair & Associates",
        "Sreedhar Consultancy",
        "Legal Edge Advisors",
    ],
    "Contract Labour": [
        "Thomas Contractors",
        "Perinthalmanna Civil Works",
    ],
    "Transport Charges": [
        "Fast Track Logistics",
        "Nilambur Carriers",
    ],
    "Repairs & Maintenance": [
        "Sunrise Engineering Works",
        "Quick Fix Services",
    ],
    "Sales": [
        "Metro Distributors",
        "Calicut Retail Chain",
        "Kochi Super Mart",
        "Thrissur Wholesale Hub",
    ],
    "Sundry Expenses": [
        "Cash",
        "Petty Cash Imprest",
    ],
}

NARRATIONS = [
    "Being purchase of raw material as per invoice",
    "Being payment made against bill",
    "Being services availed for the month",
    "Being freight charges on inward material",
    "Being sale of finished goods",
    "Being expenses incurred for office",
]

VOUCHER_TYPES = {
    "Purchases": "Purchase",
    "Sales": "Sales",
    "Professional Charges": "Journal",
    "Contract Labour": "Journal",
    "Transport Charges": "Payment",
    "Repairs & Maintenance": "Payment",
    "Sundry Expenses": "Payment",
}


def random_date(start: date = FY_START, end: date = FY_END) -> date:
    return start + timedelta(days=random.randint(0, (end - start).days))


def rows_base() -> list[dict]:
    """Ordinary, unremarkable entries that form the bulk of the ledger."""
    out = []
    for ledger, parties in PARTIES.items():
        count = {"Purchases": 110, "Sales": 95}.get(ledger, 26)
        for _ in range(count):
            # Drawn log-uniformly so that the ordinary entries follow the shape
            # real accounting data takes, and the planted anomalies are what pulls
            # the Benford test away from conformity.
            amount = round(10 ** random.uniform(3.6, 5.8), 2)
            out.append(
                {
                    "date": random_date().isoformat(),
                    "voucher_no": "",
                    "voucher_type": VOUCHER_TYPES.get(ledger, "Journal"),
                    "ledger": ledger,
                    "party": random.choice(parties),
                    "debit": amount if ledger != "Sales" else 0,
                    "credit": amount if ledger == "Sales" else 0,
                    "narration": random.choice(NARRATIONS),
                    "mode": random.choice(["Bank", "Bank", "Bank", "Credit", "Cash"]),
                }
            )
    return out


def rows_planted() -> list[dict]:
    """Entries carrying the specific red flags the engine is built to catch."""
    out: list[dict] = []

    # 1. Round-sum provisions booked at the year end.
    for i, amt in enumerate([500_000, 250_000, 1_000_000, 300_000]):
        out.append(
            {
                "date": (FY_END - timedelta(days=i)).isoformat(),
                "voucher_no": "",
                "voucher_type": "Journal",
                "ledger": "Professional Charges",
                "party": "Sreedhar Consultancy",
                "debit": amt,
                "credit": 0,
                "narration": "",
                "mode": "Credit",
            }
        )

    # 2. Cash payments above the section 40A(3) limit.
    for amt in [35_000, 48_500, 22_000, 61_000]:
        out.append(
            {
                "date": random_date().isoformat(),
                "voucher_no": "",
                "voucher_type": "Payment",
                "ledger": "Sundry Expenses",
                "party": "Cash",
                "debit": amt,
                "credit": 0,
                "narration": "Being expenses paid in cash",
                "mode": "Cash",
            }
        )

    # 3. Transactions parked just under the Rs 10,000 cash threshold on the same day.
    split_day = date(2025, 11, 14)
    for n in range(6):
        out.append(
            {
                "date": split_day.isoformat(),
                "voucher_no": "",
                "voucher_type": "Payment",
                "ledger": "Repairs & Maintenance",
                "party": "Quick Fix Services",
                "debit": 9_500 + n * 100,
                "credit": 0,
                "narration": "Being repair charges paid",
                "mode": "Cash",
            }
        )

    # 4. Duplicate payment to the same party for the same amount within a week.
    dup_day = date(2025, 8, 12)
    for offset in (0, 4):
        out.append(
            {
                "date": (dup_day + timedelta(days=offset)).isoformat(),
                "voucher_no": "",
                "voucher_type": "Payment",
                "ledger": "Purchases",
                "party": "Anand Traders",
                "debit": 187_450.00,
                "credit": 0,
                "narration": "Being payment against invoice AT/2025/0912",
                "mode": "Bank",
            }
        )

    # 5. Contract payments crossing the 194C aggregate limit with no TDS ledger.
    for n in range(5):
        out.append(
            {
                "date": random_date(date(2025, 6, 1), date(2026, 1, 31)).isoformat(),
                "voucher_no": "",
                "voucher_type": "Journal",
                "ledger": "Contract Labour",
                "party": "Perinthalmanna Civil Works",
                "debit": 78_000 + n * 1_500,
                "credit": 0,
                "narration": "Being civil work charges for the month",
                "mode": "Credit",
            }
        )

    # 6. Sunday and holiday postings.
    sundays = [d for d in (FY_START + timedelta(days=i) for i in range(365)) if d.weekday() == 6]
    for d in random.sample(sundays, 7):
        out.append(
            {
                "date": d.isoformat(),
                "voucher_no": "",
                "voucher_type": "Journal",
                "ledger": "Purchases",
                "party": "Malabar Metals Pvt Ltd",
                "debit": round(random.uniform(90_000, 420_000), 2),
                "credit": 0,
                "narration": "Being purchase booked",
                "mode": "Credit",
            }
        )

    # 7. Entries with no narration at all.
    for _ in range(9):
        out.append(
            {
                "date": random_date().isoformat(),
                "voucher_no": "",
                "voucher_type": "Journal",
                "ledger": random.choice(["Purchases", "Transport Charges"]),
                "party": random.choice(PARTIES["Purchases"]),
                "debit": round(random.uniform(15_000, 260_000), 2),
                "credit": 0,
                "narration": "",
                "mode": "Credit",
            }
        )

    # 8. A party that is dormant all year and then receives a large March entry.
    out.append(
        {
            "date": date(2026, 3, 29).isoformat(),
            "voucher_no": "",
            "voucher_type": "Journal",
            "ledger": "Purchases",
            "party": "Horizon Supply Agency",
            "debit": 2_450_000.00,
            "credit": 0,
            "narration": "Being material purchased",
            "mode": "Credit",
        }
    )

    # 9. Same amount moving out and back in, a fortnight apart.
    out.append(
        {
            "date": date(2025, 9, 3).isoformat(),
            "voucher_no": "",
            "voucher_type": "Payment",
            "ledger": "Purchases",
            "party": "Kerala Polymers LLP",
            "debit": 975_000.00,
            "credit": 0,
            "narration": "Being advance paid",
            "mode": "Bank",
        }
    )
    out.append(
        {
            "date": date(2025, 9, 18).isoformat(),
            "voucher_no": "",
            "voucher_type": "Receipt",
            "ledger": "Purchases",
            "party": "Kerala Polymers LLP",
            "debit": 0,
            "credit": 975_000.00,
            "narration": "Being advance refunded",
            "mode": "Bank",
        }
    )

    return out


def main() -> None:
    rows = rows_base() + rows_planted()
    rows.sort(key=lambda r: r["date"])
    for i, row in enumerate(rows, start=1):
        row["voucher_no"] = f"{row['voucher_type'][:3].upper()}/{i:04d}"

    ledger_path = DATA / "sample_ledger.csv"
    with ledger_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "date",
                "voucher_no",
                "voucher_type",
                "ledger",
                "party",
                "debit",
                "credit",
                "narration",
                "mode",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    trial_balance = [
        ("Share Capital", 0, 5_000_000),
        ("Reserves & Surplus", 0, 8_420_000),
        ("Long Term Borrowings", 0, 12_500_000),
        ("Short Term Borrowings", 0, 6_800_000),
        ("Trade Payables", 0, 9_250_000),
        ("Other Current Liabilities", 0, 1_480_000),
        ("Property Plant & Equipment", 18_600_000, 0),
        ("Inventories", 7_900_000, 0),
        ("Trade Receivables", 11_350_000, 0),
        ("Cash & Bank Balances", 1_240_000, 0),
        ("Short Term Loans & Advances", 2_060_000, 0),
        ("Revenue from Operations", 0, 48_600_000),
        ("Other Income", 0, 310_000),
        ("Cost of Materials Consumed", 31_900_000, 0),
        ("Employee Benefit Expenses", 5_240_000, 0),
        ("Finance Costs", 1_980_000, 0),
        ("Depreciation", 1_720_000, 0),
        ("Other Expenses", 4_610_000, 0),
    ]
    tb_path = DATA / "sample_trial_balance.csv"
    with tb_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["ledger", "debit", "credit"])
        writer.writerows(trial_balance)

    print(f"Wrote {len(rows)} ledger rows to {ledger_path}")
    print(f"Wrote {len(trial_balance)} trial balance rows to {tb_path}")


if __name__ == "__main__":
    main()
