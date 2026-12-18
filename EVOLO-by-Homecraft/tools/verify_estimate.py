#!/usr/bin/env python3
"""Independent check of an EVOLO cost estimate exported as CSV.

Re-computes every line amount, the subtotal, contingency, GST split (CGST+SGST or IGST),
the grand total and the payment schedule from the rates and quantities in the file, and
reports any difference. It uses only the Python standard library.

Usage:
    python tools/verify_estimate.py samples/sample-cost-estimate.csv

Exit code 0 means every check passed; 1 means at least one mismatch was found.
"""
import csv
import re
import sys
from decimal import Decimal, ROUND_HALF_UP

TOL = Decimal("0.01")


def d(value: str) -> Decimal:
    return Decimal(str(value).strip() or "0")


def r2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def main(path: str) -> int:
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rows = [row for row in csv.reader(fh)]
    except OSError as exc:
        print(f"Cannot open '{path}': {exc.strerror}")
        return 2

    items, summary, schedule = [], {}, {}
    header_seen = False
    in_schedule = False
    for row in rows:
        if not row or not any(c.strip() for c in row):
            continue
        if row[0] == "Section":
            header_seen = True
            continue
        if row[0] == "Payment schedule":
            in_schedule = True
            continue
        if in_schedule and len(row) >= 2:
            schedule[row[0]] = d(row[1])
            continue
        if header_seen and len(row) >= 6 and row[0] and row[1]:
            items.append((row[1], d(row[2]), row[3], d(row[4]), d(row[5])))
        elif header_seen and len(row) >= 6 and not row[0] and row[4]:
            summary[row[4]] = d(row[5])

    problems = []

    def check(label, stated, computed):
        ok = abs(stated - computed) <= TOL
        print(f"{'OK  ' if ok else 'FAIL'} {label}: stated {stated}  recomputed {computed}")
        if not ok:
            problems.append(label)

    if not items:
        print("No line items found. Is this an EVOLO cost estimate CSV?")
        return 1

    line_total = Decimal("0")
    for name, qty, unit, rate, amount in items:
        check(f"line '{name[:48]}'", amount, r2(qty * rate))
        line_total += amount

    subtotal = summary.get("Subtotal")
    if subtotal is None:
        print("FAIL Subtotal row missing")
        return 1
    check("subtotal = sum of lines", subtotal, r2(line_total))

    cont_key = next((k for k in summary if k.startswith("Contingency")), None)
    cont_pct = Decimal(re.search(r"([\d.]+)%", cont_key).group(1))
    contingency = r2(subtotal * cont_pct / 100)
    check(f"contingency {cont_pct}%", summary[cont_key], contingency)
    taxable = r2(subtotal + contingency)
    check("taxable value", summary["Taxable value"], taxable)

    if "IGST" in " ".join(summary):
        key = next(k for k in summary if k.startswith("IGST"))
        rate = Decimal(re.search(r"([\d.]+)%", key).group(1))
        gst = r2(taxable * rate / 100)
        check(f"IGST {rate}%", summary[key], gst)
    else:
        ck = next(k for k in summary if k.startswith("CGST"))
        sk = next(k for k in summary if k.startswith("SGST"))
        half = Decimal(re.search(r"([\d.]+)%", ck).group(1))
        gst = r2(taxable * (half * 2) / 100)
        cgst = r2(gst / 2)
        check(f"CGST {half}%", summary[ck], cgst)
        check(f"SGST {half}%", summary[sk], gst - cgst)

    total = r2(taxable + gst)
    check("grand total", summary["Grand total"], total)

    if schedule:
        s_sum = sum(schedule.values())
        check("payment schedule adds up to grand total", s_sum, total)

    budget = summary.get("Client budget")
    if budget is not None:
        label = "Under budget by" if "Under budget by" in summary else "Over budget by"
        diff = abs(budget - total)
        check(f"budget variance ({label.lower()})", summary[label], diff)

    print()
    if problems:
        print(f"{len(problems)} check(s) FAILED: " + "; ".join(problems))
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
