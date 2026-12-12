"""
Trial-balance mapper: reads a CBS trial balance (xlsx / csv) and maps ledger
heads to the standard input fields using editable keyword rules.

Expected columns (any order, case-insensitive; the mapper guesses):
  - a ledger / head name column
  - either one 'Amount' column with a 'Side' column (L/A or Dr/Cr), or separate
    'Debit' / 'Credit' columns, or 'Liabilities' / 'Assets' amount columns.
"""
from __future__ import annotations
import io
import json
import re
from typing import Dict, List, Optional, Tuple
import pandas as pd

def load_rules(path: str) -> List[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)["rules"]

def _to_number(x) -> Optional[float]:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    s = re.sub(r"\s*(Dr|Cr)\.?$", "", s, flags=re.I)
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v

def read_tb(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """Return a normalised DataFrame: ledger, side (L/A/I/E/?), amount."""
    name = filename.lower()
    if name.endswith(".csv"):
        raw = pd.read_csv(io.BytesIO(file_bytes), dtype=str)
    else:
        raw = pd.read_excel(io.BytesIO(file_bytes), dtype=str)
    raw.columns = [str(c).strip() for c in raw.columns]
    cols = {c.lower(): c for c in raw.columns}

    def find(*cands):
        for cand in cands:
            for lc, orig in cols.items():
                if cand in lc:
                    return orig
        return None

    ledger_col = find("ledger", "head", "account", "particular", "name", "description")
    side_col = find("side", "type", "nature", "group")
    amount_col = find("amount", "balance", "closing")
    debit_col = find("debit", "dr")
    credit_col = find("credit", "cr")
    liab_col = find("liabilit")
    asset_col = find("asset")
    if ledger_col is None:
        ledger_col = raw.columns[0]

    rows = []
    for _, r in raw.iterrows():
        ledger = str(r.get(ledger_col, "")).strip()
        if not ledger or ledger.lower() in ("nan", "total", "grand total"):
            continue
        side, amount = "?", None
        if liab_col and asset_col and (liab_col != asset_col):
            lv, av = _to_number(r.get(liab_col)), _to_number(r.get(asset_col))
            if lv not in (None, 0):
                side, amount = "L", lv
            elif av not in (None, 0):
                side, amount = "A", av
        elif debit_col and credit_col and debit_col != credit_col:
            dv, cv = _to_number(r.get(debit_col)), _to_number(r.get(credit_col))
            if dv not in (None, 0):
                side, amount = "A", dv       # debit balance -> asset / expense
            elif cv not in (None, 0):
                side, amount = "L", cv       # credit balance -> liability / income
        elif amount_col:
            amount = _to_number(r.get(amount_col))
        if side_col:
            sv = str(r.get(side_col, "")).strip().upper()
            if sv in ("L", "LIABILITY", "LIABILITIES", "CR", "CREDIT"):
                side = "L"
            elif sv in ("A", "ASSET", "ASSETS", "DR", "DEBIT"):
                side = "A"
            elif sv in ("I", "INCOME"):
                side = "I"
            elif sv in ("E", "EXPENSE", "EXPENDITURE"):
                side = "E"
        if amount is None:
            continue
        # sign convention: a liability/income head with a debit balance, or an asset/expense head with a credit balance, is abnormal.
        abnormal = amount < 0
        rows.append({"ledger": ledger, "side": side, "amount": float(amount), "abnormal": abnormal})
    return pd.DataFrame(rows)

def map_tb(tb: pd.DataFrame, rules: List[dict]) -> pd.DataFrame:
    """Add 'field' (mapped input key or 'unmapped') and 'rule' columns."""
    out = tb.copy()
    fields, hits = [], []
    for _, r in out.iterrows():
        name = f" {str(r['ledger']).upper()} "
        side = r.get("side", "?")
        chosen, kw_hit = "unmapped", ""
        for rule in rules:
            rs = rule.get("side")
            if rs and side not in ("?",) and rs != side:
                continue
            for kw in rule["keywords"]:
                if kw.upper() in name:
                    chosen, kw_hit = rule["field"], kw
                    break
            if chosen != "unmapped":
                break
        fields.append(chosen); hits.append(kw_hit)
    out["field"] = fields; out["rule"] = hits
    return out

def aggregate(mapped: pd.DataFrame) -> Dict[str, float]:
    """Sum amounts per mapped field. Deposits: total = current + savings + time + other 'total_deposits' hits."""
    sums: Dict[str, float] = {}
    for _, r in mapped.iterrows():
        if r["field"] == "unmapped":
            continue
        sums[r["field"]] = sums.get(r["field"], 0.0) + float(r["amount"])   # signed: an abnormal balance reduces the total and is visible in the mapping table
    dep_parts = sum(sums.get(k, 0.0) for k in ("current_deposits", "savings_deposits", "time_deposits"))
    sums["total_deposits"] = sums.get("total_deposits", 0.0) + dep_parts
    inv_parts = sum(sums.get(k, 0.0) for k in ("liquid_securities", "non_slr_investments"))
    sums["investments_total"] = sums.get("investments_total", 0.0) + inv_parts
    bank_parts = sums.get("bank_current_balances", 0.0) + sums.get("interbank_placements_30d", 0.0) + sums.get("cash_in_hand", 0.0)
    sums["balances_with_banks"] = bank_parts
    return {k: round(v, 2) for k, v in sums.items()}

def sample_tb_csv() -> str:
    """A small fictional trial balance in the common CBS layout (for the demo)."""
    rows = [
        ("L", "SHARE CAPITAL A/C", 52500000), ("L", "ACCUMULATED STATUTORY RESERVE FUND", 38200000), ("L", "BUILDING FUND", 29600000),
        ("L", "BAD AND DOUBTFUL DEBTS RESERVE", 39800000), ("L", "CONTINGENT PROVISION AGAINST STANDARD ASSETS", 5200000),
        ("L", "INVESTMENT FLUCTUATION FUND", 9100000), ("L", "(CA) CURRENT DEPOSITS GENERAL", 161000000), ("L", "(SB) SAVINGS DEPOSITS GENERAL", 392000000),
        ("L", "FIXED DEPOSIT (LONG TERM)", 612000000), ("L", "REINVESTMENT DEPOSIT", 598000000), ("L", "RECURRING DEPOSIT", 84000000),
        ("L", "PIGMY DEPOSIT", 65000000), ("L", "INTEREST PAYABLE ON DEPOSITS", 1620000), ("L", "OVERDUE INTEREST RESERVE", 91000000),
        ("A", "CASH IN HAND", 31200000), ("A", "MAHARASHTRA BANK CRR CURRENT A/C", 21800000), ("A", "SBI CURRENT A/C NON CRR", 25000000),
        ("A", "FIXED DEPOSITS WITH BANKS (SLR)", 54000000), ("A", "INVESTMENT IN CENTRAL GOVT. SECURITIES", 396500000),
        ("A", "INVESTMENT IN TREASURY BILLS", 90500000), ("A", "NON SLR INVESTMENT - DEBT MUTUAL FUND", 134000000),
        ("A", "SECURED LOAN", 704000000), ("A", "UNSECURED LOAN", 18000000), ("A", "CASH CREDIT (CCR) GEN", 212000000),
        ("A", "SECURED GOLD LOAN", 148000000), ("A", "HOUSING LOAN", 166000000), ("A", "FIXED ASSETS", 62000000),
        ("E", "INTEREST PAID ON DEPOSITS", 112800000), ("E", "SALARIES AND ALLOWANCES", 21500000), ("E", "RENT TAXES AND INSURANCE", 6200000),
        ("E", "PRINTING AND STATIONERY", 900000), ("E", "DEPRECIATION", 4400000), ("E", "PROVISION FOR BAD AND DOUBTFUL DEBTS", 3800000),
        ("E", "INCOME TAX", 1260000), ("E", "OTHER EXPENSES", 6600000),
        ("I", "INTEREST RECD ON LOANS", 118600000), ("I", "INTEREST RECD ON INVESTMENTS", 45600000), ("I", "EXCHANGE AND COMMISSION", 2100000),
        ("I", "LOCKER RENT RECEIVED", 1800000), ("I", "MISC RECEIPTS", 2200000),
    ]
    out = io.StringIO()
    out.write("Side,Ledger,Amount\n")
    for s, l, a in rows:
        out.write(f"{s},{l},{a}\n")
    return out.getvalue()
