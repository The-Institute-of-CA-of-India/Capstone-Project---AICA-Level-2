"""Load, validate and shape the uploaded Excel files."""
import os
import numpy as np
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

REQUIRED = {
    "coa": ["account_code", "account_name", "type", "reporting_head", "nature"],
    "tb": ["month", "account_code", "account_name", "amount"],
    "gl": ["txn_id", "posting_datetime", "account_code", "account_name", "party", "invoice_no", "amount"],
    "budget": ["month", "account_code", "budget"],
}

HEAD_ORDER = ["Revenue from Operations", "Other Income", "Cost of Materials Consumed",
              "Employee Benefits Expense", "Power & Fuel", "Other Expenses", "Finance Costs",
              "Depreciation & Amortisation"]


def _read(src):
    if src is None:
        return None
    if hasattr(src, "name") and str(src.name).lower().endswith(".csv"):
        return pd.read_csv(src)
    if isinstance(src, str) and src.lower().endswith(".csv"):
        return pd.read_csv(src)
    return pd.read_excel(src)


def validate(df, kind):
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    missing = [c for c in REQUIRED[kind] if c not in df.columns]
    if missing:
        raise ValueError(f"{kind.upper()} file is missing columns: {', '.join(missing)}")
    return df


def load(coa=None, tb=None, gl=None, budget=None, use_sample=False):
    """Each argument is a file path or uploaded file object. use_sample loads ./data."""
    if use_sample:
        coa = os.path.join(DATA_DIR, "chart_of_accounts.xlsx")
        tb = os.path.join(DATA_DIR, "trial_balance_monthly.xlsx")
        gl = os.path.join(DATA_DIR, "gl_transactions.xlsx")
        budget = os.path.join(DATA_DIR, "budget.xlsx")
    d = {}
    d["coa"] = validate(_read(coa), "coa")
    d["tb"] = validate(_read(tb), "tb")
    d["gl"] = validate(_read(gl), "gl") if gl is not None else None
    d["budget"] = validate(_read(budget), "budget") if budget is not None else None

    d["tb"]["month"] = pd.PeriodIndex(pd.to_datetime(d["tb"]["month"].astype(str)), freq="M")
    if d["budget"] is not None:
        d["budget"]["month"] = pd.PeriodIndex(pd.to_datetime(d["budget"]["month"].astype(str)), freq="M")
    if d["gl"] is not None:
        g = d["gl"]
        g["posting_datetime"] = pd.to_datetime(g["posting_datetime"])
        g["month"] = g["posting_datetime"].dt.to_period("M")
        g["date"] = g["posting_datetime"].dt.date
        g["party"] = g["party"].fillna("").astype(str)
        g["invoice_no"] = g["invoice_no"].fillna("").astype(str)
        if "narration" not in g:
            g["narration"] = ""
        if "posted_by" not in g:
            g["posted_by"] = "unknown"
    # normalise COA labels so 'P&L', 'Profit and Loss', 'income', 'Revenue' etc. all work
    c = d["coa"]
    typ = c["type"].astype(str).str.upper().str.replace(r"[^A-Z]", "", regex=True)
    c["type"] = np.where(typ.isin(["BS", "BALANCESHEET", "B"]), "BS", "PL")
    nat = c["nature"].astype(str).str.strip().str.lower()
    c["nature"] = np.select([nat.str.startswith(("inc", "rev")), nat.str.startswith("exp"),
                             nat.str.startswith("ass"), nat.str.startswith(("lia", "equ", "cap"))],
                            ["Income", "Expense", "Asset", "Liability"], default="Expense")
    c["reporting_head"] = c["reporting_head"].where(c["reporting_head"].astype(str).str.strip().ne(""), None)
    d["coa"] = c
    # Dr/Cr sign convention: many ERPs export income as negative (credit). Make income & expense positive.
    pl_codes = set(c.loc[c["type"] == "PL", "account_code"])
    for key in ("tb", "gl"):
        df = d[key]
        if df is None:
            continue
        med = df[df.account_code.isin(pl_codes)].groupby("account_code")["amount"].median()
        flip = set(med[med < 0].index)
        if flip:
            df.loc[df.account_code.isin(flip), "amount"] = -df.loc[df.account_code.isin(flip), "amount"]
        d[key] = df
    if d["budget"] is not None:
        med = d["budget"].groupby("account_code")["budget"].median()
        flip = set(med[med < 0].index)
        d["budget"].loc[d["budget"].account_code.isin(flip), "budget"] *= -1
    # accounts appearing in TB but missing from COA are added as unmapped
    known = set(d["coa"].account_code)
    extra = d["tb"][~d["tb"].account_code.isin(known)][["account_code", "account_name"]].drop_duplicates()
    if len(extra):
        extra = extra.assign(type="PL", reporting_head=None, nature="Expense")
        d["coa"] = pd.concat([d["coa"], extra], ignore_index=True)
    return d


def unmapped(coa):
    return coa[coa["reporting_head"].isna() | (coa["reporting_head"].astype(str).str.strip() == "")]


def apply_mapping(coa, mapping):
    """mapping: {account_code: head}"""
    coa = coa.copy()
    for code, head in mapping.items():
        coa.loc[coa.account_code == code, "reporting_head"] = head
    return coa


def to_quarter(period):
    """Indian FY quarter label, e.g. 2025-04 -> 'FY26 Q1'."""
    fy = period.year + 1 if period.month >= 4 else period.year
    q = ((period.month - 4) % 12) // 3 + 1
    return f"FY{str(fy)[-2:]} Q{q}"


def fy_label(period):
    fy = period.year + 1 if period.month >= 4 else period.year
    return f"FY{str(fy-1)[-2:]}-{str(fy)[-2:]}"


def pl_matrix(d, level="account", freq="M"):
    """Rows = accounts (or heads), columns = periods; P&L accounts only. Natural signs (all positive)."""
    tb = d["tb"].merge(d["coa"][["account_code", "type", "reporting_head", "nature"]], on="account_code", how="left")
    tb = tb[tb["type"] == "PL"].copy()
    tb["reporting_head"] = tb["reporting_head"].fillna("Unmapped")
    tb["period"] = tb["month"] if freq == "M" else tb["month"].map(to_quarter)
    key = ["account_code", "account_name", "reporting_head", "nature"] if level == "account" else ["reporting_head"]
    m = tb.pivot_table(index=key, columns="period", values="amount", aggfunc="sum", fill_value=0.0)
    if freq == "Q":  # keep only complete quarters (3 months)
        counts = tb.groupby("period")["month"].nunique()
        m = m[[c for c in m.columns if counts.get(c, 0) == 3]]
    return m


def budget_matrix(d, freq="M"):
    if d["budget"] is None:
        return None
    b = d["budget"].copy()
    b["period"] = b["month"] if freq == "M" else b["month"].map(to_quarter)
    return b.pivot_table(index="account_code", columns="period", values="budget", aggfunc="sum", fill_value=0.0)


def pl_summary(d, freq="M"):
    """Head-level P&L with derived lines: Total Income, Total Expenses, EBITDA, PBT."""
    m = pl_matrix(d, level="head", freq=freq)
    heads = m.index.tolist()
    get = lambda h: m.loc[h] if h in heads else 0 * m.iloc[0]
    rev = get("Revenue from Operations")
    oi = get("Other Income")
    income = rev + oi
    exp_heads = [h for h in heads if h not in ("Revenue from Operations", "Other Income")]
    expenses = m.loc[exp_heads].sum()
    ebitda = income - (expenses - get("Finance Costs") - get("Depreciation & Amortisation"))
    pbt = income - expenses
    out = pd.DataFrame({"Revenue from Operations": rev, "Other Income": oi, "Total Income": income,
                        "Cost of Materials Consumed": get("Cost of Materials Consumed"),
                        "Employee Benefits Expense": get("Employee Benefits Expense"),
                        "Power & Fuel": get("Power & Fuel"), "Other Expenses": get("Other Expenses"),
                        "Unmapped": get("Unmapped"),
                        "Finance Costs": get("Finance Costs"),
                        "Depreciation & Amortisation": get("Depreciation & Amortisation"),
                        "Total Expenses": expenses, "EBITDA": ebitda, "Profit Before Tax": pbt}).T
    out.loc["EBITDA Margin %"] = (ebitda / rev.replace(0, pd.NA) * 100).astype(float)
    out.loc["Material Cost % of Revenue"] = (get("Cost of Materials Consumed") / rev.replace(0, pd.NA) * 100).astype(float)
    out.loc["Employee Cost % of Revenue"] = (get("Employee Benefits Expense") / rev.replace(0, pd.NA) * 100).astype(float)
    return out


def bs_snapshot(d):
    tb = d["tb"].merge(d["coa"][["account_code", "type", "reporting_head"]], on="account_code", how="left")
    return tb[tb["type"] == "BS"].pivot_table(index=["reporting_head", "account_name"], columns="month",
                                             values="amount", aggfunc="sum")


def fmt_inr(x, decimals=0):
    """Indian digit grouping: 12,34,567"""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "-"
    neg = x < 0
    x = abs(round(x, decimals))
    s = f"{x:.{decimals}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    out = whole + ("." + frac if frac else "")
    return ("-" if neg else "") + out


def lakhs(x):
    try:
        return f"{float(x)/1e5:,.2f} L"
    except (TypeError, ValueError):
        return "-"
