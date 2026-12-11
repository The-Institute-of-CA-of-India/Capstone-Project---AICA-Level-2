"""
Learn recurring monthly entries (rent, AMC, interest, payroll, insurance...) from history and
flag months where an expected entry is MISSING (accrual / cut-off risk) or materially DIFFERENT.
"""
import numpy as np
import pandas as pd


def learn(gl, min_coverage=0.8, max_cv=0.25, min_months=6):
    """A (account, party) pair is 'recurring' if it appears in >=80% of months with stable amounts."""
    g = gl.groupby(["account_code", "account_name", "party", "month"])["amount"].sum().reset_index()
    all_months = sorted(gl["month"].unique())
    rows = []
    for (code, name, party), grp in g.groupby(["account_code", "account_name", "party"]):
        first = grp["month"].min()
        span = [m for m in all_months if m >= first]
        if len(span) < min_months:
            continue
        coverage = grp["month"].nunique() / len(span)
        amounts = grp["amount"]
        cv = amounts.std() / amounts.mean() if amounts.mean() else np.inf
        if coverage >= min_coverage and cv <= max_cv:
            rows.append(dict(account_code=code, account_name=name, party=party, first_month=first,
                             months_seen=grp["month"].nunique(), coverage_pct=coverage * 100,
                             typical_amount=amounts.tail(6).median(), cv=cv))
    return pd.DataFrame(rows)


def exceptions(gl, upto=None, deviation_pct=20.0, lookback=6):
    """Check each month (or months up to `upto`) for missing / deviating recurring entries."""
    pats = learn(gl)
    if pats.empty:
        return pats, pd.DataFrame()
    g = gl.groupby(["account_code", "party", "month"])["amount"].sum()
    all_months = sorted(gl["month"].unique())
    if upto is not None:
        all_months = [m for m in all_months if m <= upto]
    out = []
    for _, p in pats.iterrows():
        months = [m for m in all_months if m >= p["first_month"]]
        for i, m in enumerate(months):
            if i < 3:
                continue
            hist = [g.get((p["account_code"], p["party"], mm), np.nan) for mm in months[max(0, i - lookback):i]]
            hist = [h for h in hist if np.isfinite(h)]
            if not hist:
                continue
            exp = float(np.median(hist))
            act = g.get((p["account_code"], p["party"], m), 0.0)
            if act == 0:
                out.append(dict(month=m, account_code=p["account_code"], account_name=p["account_name"],
                                party=p["party"], expected=exp, actual=0.0, issue="MISSING - entry not booked",
                                deviation_pct=-100.0))
            else:
                dev = (act - exp) / exp * 100
                if abs(dev) >= deviation_pct and p["cv"] <= 0.08:  # only for very stable (fixed) entries
                    out.append(dict(month=m, account_code=p["account_code"], account_name=p["account_name"],
                                    party=p["party"], expected=exp, actual=act,
                                    issue="Amount differs from usual" + (" (possible double booking)" if 1.8 <= act / exp <= 2.2 else ""),
                                    deviation_pct=dev))
    ex = pd.DataFrame(out)
    if not ex.empty:
        ex = ex.sort_values(["month", "issue"], ascending=[False, True]).reset_index(drop=True)
    return pats, ex
