"""Second check: applies the follow-up rules in Python and compares them with the Excel "Check" sheet.

Run:  pip install openpyxl
      python python/verify.py
"""
import re
import sys
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

FILE = Path(__file__).resolve().parent.parent / "data" / "Dummy_Invoices.xlsx"
EMAIL = re.compile(r"[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+")


def decide(row, as_of):
    """Return DRAFT, FIX or SKIP for one invoice."""
    status = str(row["Status"] or "").strip().lower()
    due, amount = row["Due Date"], row["Amount INR"]
    if status == "paid":
        return "SKIP"
    if status != "unpaid" or not isinstance(due, (date, datetime)):
        return "FIX"
    if (as_of - due).days <= 0:
        return "SKIP"
    if not isinstance(amount, (int, float)) or amount <= 0:
        return "FIX"
    return "DRAFT" if EMAIL.fullmatch(str(row["Owner Email"] or "").strip()) else "FIX"


def main():
    book = load_workbook(FILE, data_only=True)
    head, *lines = book["Invoices"].iter_rows(values_only=True)
    check = book["Check"]
    as_of = check["B4"].value
    excel = {r[0]: r[3] for r in check.iter_rows(min_row=12, max_row=21, values_only=True)}
    if None in excel.values() or None in excel:
        sys.exit("Open the Excel file once, save it, and run again.")

    wrong = 0
    drafts = 0
    for line in lines:
        row = dict(zip(head, line))
        if not row["Invoice No"]:
            continue
        mine = decide(row, as_of)
        same = mine == excel.get(row["Invoice No"])
        wrong += not same
        drafts += row["Amount INR"] if mine == "DRAFT" else 0
        print(f'{row["Invoice No"]}  {row["Customer"]:<17} {mine:<6} {"matches Excel" if same else "DOES NOT MATCH"}')
    print(f"\nAmount in drafts: Rs {drafts:,}   Mismatches: {wrong}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
