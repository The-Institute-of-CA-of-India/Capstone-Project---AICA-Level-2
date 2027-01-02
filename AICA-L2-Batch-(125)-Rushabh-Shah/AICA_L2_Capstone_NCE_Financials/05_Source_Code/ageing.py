"""Age of trade receivables and payables, first-in first-out on the year's Tally vouchers."""
from datetime import date

BUCKETS = ["0-45 days", "46-90 days", "91-180 days", "181-365 days", "1 year or more"]
LIMITS = [45, 90, 180, 364]

def age(d, name):
    """(amount per bucket, amount that the vouchers cannot explain) for a ledger's closing balance."""
    L = d["ledgers"][name]
    closing, opening = L["cy"], L.get("open", 0.0)
    sign = 1 if closing > 0 else -1
    asof = date(d["fy_start"] + 1, 3, 31)
    left, out = abs(closing), [0.0] * len(BUCKETS)
    bills = [(day, a * sign) for day, a in d["scan"]["party"].get(name, []) if a * sign > 0]
    for day, a in sorted(bills, reverse=True):          # newest bills are the ones still unpaid
        if left <= 0.004: break
        take = min(left, a)
        days = (asof - date(int(day[:4]), int(day[4:6]), int(day[6:8]))).days
        out[next((i for i, lim in enumerate(LIMITS) if days <= lim), len(LIMITS))] += take
        left -= take
    brought = min(left, max(opening * sign, 0.0))       # still unpaid from before 1 April
    out[-1] += brought
    rest = left - brought
    return [round(x, 2) for x in out], (round(rest, 2) if rest > 0.5 else 0.0)
