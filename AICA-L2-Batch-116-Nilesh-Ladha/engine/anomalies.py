"""
Audit analytics on GL transactions:
  - Machine-learning anomaly scoring (Isolation Forest) with plain-English reason codes
  - Benford's Law first-digit test (Nigrini MAD conformity)
  - Approval-limit splitting (bills just below the authorisation threshold)
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

# Nigrini (2012) MAD thresholds for first-digit test
BENFORD_MAD = [(0.006, "Close conformity"), (0.012, "Acceptable conformity"),
               (0.015, "Marginally acceptable"), (np.inf, "Nonconformity - investigate")]


def features(gl):
    g = gl.copy()
    g["log_amt"] = np.log1p(g["amount"].abs())
    stats = g.groupby("account_code")["log_amt"].agg(["median", "std"]).rename(columns={"median": "acc_med", "std": "acc_sd"})
    g = g.join(stats, on="account_code")
    g["amt_z_in_account"] = (g["log_amt"] - g["acc_med"]) / g["acc_sd"].replace(0, np.nan).fillna(1)
    g["dow"] = g["posting_datetime"].dt.day_of_week
    g["is_sunday"] = (g["dow"] == 6).astype(int)
    g["hour"] = g["posting_datetime"].dt.hour + g["posting_datetime"].dt.minute / 60
    g["off_hours"] = ((g["hour"] < 8) | (g["hour"] >= 21)).astype(int)
    a = g["amount"].abs()
    g["is_round"] = ((a >= 10_000) & (a % 10_000 == 0)).astype(int)
    vc = g["party"].value_counts()
    g["party_freq"] = np.log1p(g["party"].map(vc))
    uc = g["posted_by"].value_counts()
    g["user_rarity"] = 1 / g["posted_by"].map(uc)
    pa = g.groupby(["party", "account_code"]).size()
    g["party_account_freq"] = np.log1p(pd.Series(list(zip(g.party, g.account_code))).map(pa).values)
    g["narr_len"] = g["narration"].fillna("").astype(str).str.len()
    g["days_to_month_end"] = (g["posting_datetime"].dt.days_in_month - g["posting_datetime"].dt.day)
    return g


FEATURES = ["amt_z_in_account", "is_sunday", "off_hours", "is_round", "party_freq", "user_rarity",
            "party_account_freq", "narr_len", "days_to_month_end"]

# Audit red-flag points (explainable rules) - combined with the ML score
RULE_POINTS = {"amount": 25, "sunday": 20, "off_hours": 20, "round": 10, "rare_user": 25,
               "rare_party": 15, "vague": 10}


def score(gl, contamination=0.01, random_state=7):
    """
    Hybrid risk score per transaction (0-100):
      ml_score   - Isolation Forest (unsupervised ML): how 'isolated' the entry is vs all others
      rule_score - audit red-flag points (Sunday, odd hour, round sum, rare user, ...)
      risk_score - 50/50 blend; top `contamination` share is marked is_anomaly
    """
    g = features(gl)
    X = g[FEATURES].fillna(0).values
    model = IsolationForest(n_estimators=300, contamination=contamination, random_state=random_state)
    model.fit(X)
    raw = -model.score_samples(X)
    g["ml_score"] = ((raw - raw.min()) / (raw.max() - raw.min()) * 100).round(1)
    flags = pd.DataFrame({
        "amount": g["amt_z_in_account"] > 2.5, "sunday": g["is_sunday"] == 1, "off_hours": g["off_hours"] == 1,
        "round": g["is_round"] == 1, "rare_user": g["user_rarity"] > 0.05,
        "rare_party": g["party_account_freq"] < np.log1p(3), "vague": g["narr_len"] < 15})
    g["rule_score"] = sum(flags[k].astype(int) * v for k, v in RULE_POINTS.items()).clip(upper=100)
    g["anomaly_score"] = (0.5 * g["ml_score"] + 0.5 * g["rule_score"]).round(1)
    cutoff = g["anomaly_score"].quantile(1 - contamination)
    g["is_anomaly"] = g["anomaly_score"] >= cutoff
    g["reasons"] = g.apply(_reasons, axis=1)
    return g


def _reasons(r):
    out = []
    if r["amt_z_in_account"] > 2.5:
        out.append("Amount far above normal for this account")
    if r["is_sunday"]:
        out.append("Posted on a Sunday")
    if r["off_hours"]:
        out.append(f"Posted at odd hour ({r['posting_datetime']:%H:%M})")
    if r["is_round"]:
        out.append("Round-sum amount")
    if r["user_rarity"] > 0.05:
        out.append(f"Rare / unusual user '{r['posted_by']}'")
    if r["party_account_freq"] < np.log1p(3):
        out.append("Party rarely used for this account")
    if r["narr_len"] < 15:
        out.append("Vague / short narration")
    return "; ".join(out) if out else "Unusual combination of attributes"


def benford(gl, min_amount=10):
    a = gl["amount"].abs()
    a = a[a >= min_amount]
    first = a.astype(str).str.lstrip("0.").str[0].astype(int)
    first = first[first > 0]
    digits = np.arange(1, 10)
    expected = np.log10(1 + 1 / digits)
    observed = first.value_counts(normalize=True).reindex(digits, fill_value=0).values
    counts = first.value_counts().reindex(digits, fill_value=0).values
    n = len(first)
    mad = float(np.mean(np.abs(observed - expected)))
    chi2 = float(np.sum((counts - expected * n) ** 2 / (expected * n)))
    verdict = next(label for t, label in BENFORD_MAD if mad <= t)
    # z-statistic per digit (Nigrini) to show which digits deviate
    z = (np.abs(observed - expected) - 1 / (2 * n)) / np.sqrt(expected * (1 - expected) / n)
    table = pd.DataFrame({"digit": digits, "expected_pct": expected * 100, "observed_pct": observed * 100,
                          "count": counts, "z_stat": z, "significant": z > 1.96})
    return dict(table=table, mad=mad, chi2=chi2, n=n, verdict=verdict)


def benford_by(gl, by="account_code", min_n=100):
    rows = []
    for k, grp in gl.groupby(by):
        if len(grp) < min_n:
            continue
        b = benford(grp)
        name = grp["account_name"].iloc[0] if by == "account_code" else k
        rows.append(dict(key=k, name=name, n=b["n"], mad=b["mad"], verdict=b["verdict"]))
    return pd.DataFrame(rows).sort_values("mad", ascending=False) if rows else pd.DataFrame()


def threshold_splitting(gl, limit=50_000, band_pct=1.0, min_count=3, window_days=45):
    """Bills between (100-band)% and 100% of the approval limit, clustered by party."""
    lo = limit * (1 - band_pct / 100)
    near = gl[(gl["amount"] >= lo) & (gl["amount"] < limit)].copy()
    if near.empty:
        return pd.DataFrame(), near
    near = near.sort_values("posting_datetime")
    out = []
    for party, grp in near.groupby("party"):
        if len(grp) < min_count:
            continue
        span = (grp["posting_datetime"].max() - grp["posting_datetime"].min()).days
        dense = any(((grp["posting_datetime"] - t).dt.days.between(0, window_days)).sum() >= min_count
                    for t in grp["posting_datetime"])
        out.append(dict(party=party, bills=len(grp), total=grp["amount"].sum(), first=grp["posting_datetime"].min().date(),
                        last=grp["posting_datetime"].max().date(), span_days=span, clustered=dense,
                        accounts=", ".join(sorted(grp["account_name"].unique()))))
    summary = pd.DataFrame(out).sort_values("bills", ascending=False) if out else pd.DataFrame()
    return summary, near
