"""
History-aware variance analysis.

Instead of a fixed rule ("flag if > 10%"), each account gets an EXPECTED value for the period
built from its own history:
    expected = same period last year x recent growth trend   (seasonal-naive with trend)
and a NORMAL RANGE from how far the account usually deviates from that expectation
(robust standard deviation of past errors). The z-score = (actual vs expected) / normal range.

  Red   : |z| >= 3 and amount is material
  Amber : |z| >= 2 and amount is material
  Green : otherwise
The fixed "Excel rule" (MoM change > 10% and > materiality) is reported alongside for comparison.
"""
import numpy as np
import pandas as pd

from . import loader


def _params(freq):
    return (12, 3) if freq == "M" else (4, 1)  # seasonal lag, trend window


def expected_series(s, freq="M"):
    """Return expected value for every point in s where it can be computed (NaN elsewhere)."""
    lag, w = _params(freq)
    v = s.values.astype(float)
    exp = np.full(len(v), np.nan)
    for t in range(len(v)):
        if t >= lag + w:
            recent = np.median(v[t - w:t])
            base = np.median(v[t - lag - w:t - lag])
            growth = recent / base if base > 0 else 1.0
            growth = float(np.clip(growth, 0.5, 2.0))
            exp[t] = v[t - lag] * growth
        elif t >= 3:
            exp[t] = np.median(v[max(0, t - 6):t])
    return pd.Series(exp, index=s.index)


def robust_sigma(pct_errors, floor):
    e = pd.Series(pct_errors).dropna()
    e = e[np.isfinite(e)]
    if len(e) < 3:
        return max(floor, float(e.abs().mean()) if len(e) else 0.10)
    mad = float(np.median(np.abs(e - np.median(e)))) * 1.4826
    return max(mad, floor)


def zscore_matrix(m, freq="M"):
    """Account x period matrix of z-scores (history-based), used for the heatmap."""
    floor = 0.02 if freq == "M" else 0.03
    out = pd.DataFrame(index=m.index, columns=m.columns, dtype=float)
    for idx, row in m.iterrows():
        exp = expected_series(row, freq)
        pct = (row - exp) / exp.replace(0, np.nan)
        for j, col in enumerate(m.columns):
            hist = pct.iloc[:j]
            lag, w = _params(freq)
            if j < lag + w or np.isnan(exp.iloc[j]) or hist.notna().sum() < 3:
                continue
            sig = robust_sigma(hist, floor)
            out.loc[idx, col] = pct.iloc[j] / sig if np.isfinite(pct.iloc[j]) else np.nan
    return out


def analyse(d, period, freq="M", materiality=100_000, z_red=3.0, z_amber=2.0, excel_pct=10.0):
    """Variance table for one period. period: pd.Period (M) or 'FY26 Q3' (Q)."""
    m = loader.pl_matrix(d, level="account", freq=freq)
    cols = list(m.columns)
    if period not in cols:
        raise ValueError(f"Period {period} not in data")
    j = cols.index(period)
    lag, _ = _params(freq)
    bud = loader.budget_matrix(d, freq)
    floor = 0.02 if freq == "M" else 0.03
    rows = []
    for idx, row in m.iterrows():
        code, name, head, nature = idx
        actual = row.iloc[j]
        prev = row.iloc[j - 1] if j >= 1 else np.nan
        ly = row.iloc[j - lag] if j >= lag else np.nan
        exp = expected_series(row, freq)
        e = exp.iloc[j]
        pct = (row - exp) / exp.replace(0, np.nan)
        sig = robust_sigma(pct.iloc[:j], floor)
        dev = (actual - e) / e if (e and np.isfinite(e) and e != 0) else np.nan
        z = dev / sig if np.isfinite(dev) else np.nan
        b = bud.loc[code, period] if (bud is not None and code in bud.index and period in bud.columns) else np.nan
        diff_exp = actual - e if np.isfinite(e) else np.nan
        material = abs(diff_exp) >= materiality if np.isfinite(diff_exp) else False
        hist_vals = row.iloc[:j]
        seasonal_model = j >= lag + _params(freq)[1]
        confidence = "High" if seasonal_model else ("Low" if j >= 3 else "Insufficient")
        no_base = (not np.isfinite(e)) or abs(e) < 1
        new_item = j >= 3 and abs(actual) >= materiality and (
            no_base or bool((hist_vals.iloc[-min(j, 6):].abs() < 1).all()))
        if confidence == "Insufficient":
            status = "Green"
        elif new_item:
            status, diff_exp = "Red", actual
        elif np.isfinite(z) and abs(z) >= z_red and material:
            status = "Red" if confidence == "High" else "Amber"
        elif np.isfinite(z) and abs(z) >= z_amber and material:
            status = "Amber"
        else:
            status = "Green"
        mom = (actual - prev) / prev * 100 if prev else np.nan
        excel_flag = bool(np.isfinite(mom) and abs(mom) > excel_pct and abs(actual - prev) >= materiality)
        # adverse? income below expectation or expense above expectation
        adverse = (diff_exp < 0) if nature == "Income" else (diff_exp > 0)
        rows.append(dict(
            account_code=code, account_name=name, reporting_head=head, nature=nature,
            actual=actual, previous=prev, mom_pct=mom, same_period_ly=ly,
            yoy_pct=(actual - ly) / ly * 100 if ly else np.nan,
            budget=b, budget_var=actual - b if np.isfinite(b) else np.nan,
            budget_var_pct=(actual - b) / b * 100 if (np.isfinite(b) and b) else np.nan,
            expected=e, vs_expected=diff_exp, vs_expected_pct=dev * 100 if np.isfinite(dev) else np.nan,
            normal_band_pct=sig * 100, z_score=z, status=status,
            note=("New account / no comparable history" if new_item else
                  "Not enough history to judge" if confidence == "Insufficient" else
                  "Low confidence (< 1 year of history)" if confidence == "Low" else ""),
            confidence=confidence,
            direction="Adverse" if adverse else "Favourable", excel_rule_flag=excel_flag,
        ))
    df = pd.DataFrame(rows)
    order = {"Red": 0, "Amber": 1, "Green": 2}
    df["_o"] = df["status"].map(order)
    df["_a"] = -df["z_score"].abs().fillna(0)
    return df.sort_values(["_o", "_a"]).drop(columns=["_o", "_a"]).reset_index(drop=True)


def comparison_stats(vt):
    """How the smart method differs from the fixed Excel rule (good slide for the presentation)."""
    smart = set(vt.loc[vt.status != "Green", "account_name"])
    excel = set(vt.loc[vt.excel_rule_flag, "account_name"])
    return dict(
        smart_flags=len(smart), excel_flags=len(excel),
        excel_only=sorted(excel - smart),   # likely false alarms (seasonal / normal noise)
        smart_only=sorted(smart - excel),   # subtle but abnormal moves Excel misses
        both=sorted(smart & excel),
    )


def _period_months(period, freq):
    if freq == "M":
        return [period]
    fy = int("20" + period[2:4])
    q = int(period[-1])
    start = pd.Period(f"{fy-1}-04", "M") + (q - 1) * 3
    return [start + k for k in range(3)]


def drivers(d, account_code, period, freq="M", top=5):
    """Explain a variance from GL detail: party-wise change vs previous period, big items, new parties."""
    gl = d.get("gl")
    if gl is None:
        return None
    cur_m = _period_months(period, freq)
    prev_m = [p - (1 if freq == "M" else 3) for p in cur_m]
    g = gl[gl.account_code == account_code]
    cur = g[g.month.isin(cur_m)]
    prv = g[g.month.isin(prev_m)]
    hist = g[(g.month < min(cur_m)) & (g.month >= min(cur_m) - 6)]
    by = pd.DataFrame({"current": cur.groupby("party")["amount"].sum(),
                       "previous": prv.groupby("party")["amount"].sum()}).fillna(0)
    by["change"] = by["current"] - by["previous"]
    by = by.reindex(by["change"].abs().sort_values(ascending=False).index).head(top)
    big = cur.nlargest(top, "amount")[["date" if "date" in cur else "posting_datetime", "party", "invoice_no",
                                       "narration", "amount", "posted_by"]]
    new_parties = sorted(set(cur.party) - set(hist.party) - set(prv.party))
    return dict(party_change=by.reset_index().rename(columns={"index": "party"}), largest=big,
                new_parties=new_parties, n_current=len(cur), n_previous=len(prv),
                current_total=cur.amount.sum(), previous_total=prv.amount.sum())
