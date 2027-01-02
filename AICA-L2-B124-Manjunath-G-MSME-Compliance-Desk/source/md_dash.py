"""MSME Compliance Desk - figures for the dashboard.

You do not need to open this file. Run app.py.
"""
from collections import defaultdict
from datetime import date

import md_calc as calc
from md_db import fy_start, fy_end, rupees

BUCKETS = [("late", "Overdue"), ("week", "7 days"), ("fortnight", "15 days"), ("month", "30 days"), ("later", "Later")]
STATUS = ["Micro or small", "Not covered", "Pending"]


def bucket(x):
    """Where a bill stands today. None when its time has not started."""
    if x["late"] is None:
        return None
    return "late" if x["late"] > 0 else "week" if x["late"] >= -7 else "fortnight" if x["late"] >= -15 else "month" if x["late"] >= -30 else "later"


def rows(dues, pending=False):
    """Unpaid bills of micro and small suppliers, and of pending vendors if asked."""
    keep = (calc.COUNTED, calc.OLD) + ((calc.DECIDE,) if pending else ())
    return [x for x in dues if x["r"]["cls"] in keep]


def by_bucket(mine):
    out = {k: [0, 0] for k, _ in BUCKETS}
    for x in mine:
        b = bucket(x)
        if b:
            out[b][0] += x["unpaid"]
            out[b][1] += 1
    return out


def by_vendor(mine, top=6):
    """The vendors with the most unpaid. The rest are added together."""
    out = defaultdict(lambda: [0, 0, 0])
    for x in mine:
        v = out[x["b"]["vendor"]]
        v[0] += x["unpaid"]
        v[1] += 1
        v[2] += x["unpaid"] if (x["late"] or 0) > 0 else 0
    every = sorted(out.items(), key=lambda i: (-i[1][0], i[0].lower()))
    first, rest = (every, []) if len(every) <= top else (every[:top - 1], every[top - 1:])
    if rest:
        first.append((None, [sum(v[i] for _, v in rest) for i in range(3)] + [len(rest)]))
    return first


def payments(book, rules, fy):
    """Each payment to a micro or small supplier in the year: (month, vendor, bill, date, amount, days late)."""
    out = []
    for b in book.bills:
        r = calc.work_bill(book, b, rules)
        if r["cls"] not in (calc.COUNTED, calc.OLD) or not r["due"]:
            continue
        for p in r["parts"]:
            if p["on"] and p["kind"] != "Debit note" and fy_start(fy) <= p["on"] <= min(fy_end(fy), book.upto):
                out.append(dict(month=p["on"][:7], vendor=b["vendor"], b=b, on=p["on"], amount=p["amount"], due=r["due"], late=(date.fromisoformat(p["on"]) - date.fromisoformat(r["due"])).days, kind=p["kind"]))
    return sorted(out, key=lambda x: (x["on"], x["vendor"]))


def by_month(paid, fy):
    y = int(fy[:4])
    months = [f"{y if m > 3 else y + 1}-{m:02d}" for m in (4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3)]
    out = {m: [0, 0] for m in months}
    for x in paid:
        out[x["month"]][x["late"] > 0] += x["amount"]
    return [(m, date(int(m[:4]), int(m[5:]), 1).strftime("%b"), v) for m, v in out.items()]


def pay_now(mine, amount):
    """What an amount paid today would do, best tax saving first."""
    plan, rest = calc.plan_payment(mine, amount, "", None)
    hit = [x for x in mine if x["b"]["id"] in plan]
    paid = {k: v[0][0] for k, v in plan.items()}
    saved = sum(int(x["saved"] * paid[x["b"]["id"]] / x["unpaid"]) for x in hit)
    return dict(rows=hit, paid=paid, saved=saved, rest=rest, full=sum(paid[x["b"]["id"]] == x["unpaid"] for x in hit))


def status(vendors, traders=False):
    """Vendors by MSME status, from the vendor list. traders = traders are included under Rules."""
    out = {k: [] for k in STATUS}
    for v in vendors:
        k = "Pending" if v["status"] == "Pending" or v["status"] == "Verified" and not v["cat"] else "Micro or small" if v["status"] == "Verified" and v["cat"] != "Medium" and (traders or v["activity"] != "Trader") else "Not covered"
        out[k].append(v)
    return out


def tip(name, amount, count, one="bill"):
    return [name, f"Rs. {rupees(amount)}", f"{count} {one}{'' if count == 1 else 's'}. Click to see them."]
