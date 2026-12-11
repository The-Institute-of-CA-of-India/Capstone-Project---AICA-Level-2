"""Exact and fuzzy duplicate payment detection."""
import re

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

STOP = {"pvt", "ltd", "private", "limited", "llp", "co", "company", "and", "the", "&", "works", "engg",
        "engineering", "services", "traders", "enterprises", "corporation", "corp", "inc"}


def norm_party(s):
    s = re.sub(r"[^a-z0-9 ]", "", str(s).lower().replace(".", ""))
    return " ".join(w for w in s.split() if w not in STOP)


def norm_inv(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower()).lstrip("0")


def exact(gl):
    g = gl[gl["invoice_no"].astype(str).str.len() > 0]
    key = ["party", "invoice_no", "amount"]
    d = g[g.duplicated(key, keep=False)].sort_values(key + ["posting_datetime"])
    if d.empty:
        return pd.DataFrame()
    d = d.assign(group=d.groupby(key).ngroup() + 1, match_type="Exact (same party, invoice, amount)", similarity=100)
    return d


def inv_digits(s):
    d = re.sub(r"\D", "", str(s)).lstrip("0")
    return d if len(d) >= 3 else ""


def fuzzy(gl, name_threshold=80, inv_threshold=90, amount_tol_pct=0.5, window_days=90):
    """
    Possible duplicates where the party name and/or invoice number were keyed differently
    ("ABC Engineering Works" INV-1042 vs "A.B.C. Engg. Works" INV1042) for the same amount.

    Scales to large GLs (about 200,000 lines in seconds) by blocking: only entries whose invoice
    numbers share the same digits are compared (INV-1042, INV1042 and inv 01042 all -> 1042),
    then amount within the tolerance, dates within the window, and text similarity are checked.
    """
    g = gl[gl["amount"] > 0].copy()
    g["_d"] = g["invoice_no"].map(inv_digits)
    g = g[g["_d"] != ""]
    g = g[g.groupby("_d")["_d"].transform("size") >= 2]
    if g.empty:
        return pd.DataFrame()
    g = g.sort_values(["_d", "amount"]).reset_index(drop=True)
    key = g["_d"].to_numpy()
    amt = g["amount"].to_numpy(dtype=float)
    ts = g["posting_datetime"].to_numpy()
    party = g["party"].astype(str).to_numpy()
    inv = g["invoice_no"].astype(str).to_numpy()
    tol = 1 + amount_tol_pct / 100
    window = np.timedelta64(window_days, "D")
    pairs = []
    n = len(g)
    for i in range(n):
        for j in range(i + 1, min(n, i + 400)):
            if key[j] != key[i] or amt[j] > amt[i] * tol:
                break
            if party[i] == party[j] and inv[i] == inv[j]:
                continue  # exact duplicates are reported separately
            if abs(ts[j] - ts[i]) > window:
                continue
            is_ = fuzz.ratio(norm_inv(inv[i]), norm_inv(inv[j]))
            if is_ < inv_threshold:
                continue
            pa, pb = norm_party(party[i]), norm_party(party[j])
            ns = fuzz.token_set_ratio(pa, pb) if pa and pb else 0
            if ns < name_threshold:
                continue
            x, y = (g.iloc[i], g.iloc[j]) if ts[i] <= ts[j] else (g.iloc[j], g.iloc[i])
            pairs.append(dict(txn_a=x["txn_id"], date_a=x["posting_datetime"].date(), party_a=x["party"],
                              invoice_a=x["invoice_no"], txn_b=y["txn_id"], date_b=y["posting_datetime"].date(),
                              party_b=y["party"], invoice_b=y["invoice_no"], amount=x["amount"],
                              account=x["account_name"], name_similarity=ns, invoice_similarity=is_,
                              days_apart=abs((x["posting_datetime"] - y["posting_datetime"]).days)))
    return pd.DataFrame(pairs).sort_values("amount", ascending=False) if pairs else pd.DataFrame()


def summary(gl):
    ex = exact(gl)
    fz = fuzzy(gl)
    exact_amt = 0.0
    if not ex.empty:
        exact_amt = float(ex.groupby("group")["amount"].apply(lambda s: s.sum() - s.iloc[0]).sum())
    fuzzy_amt = float(fz["amount"].sum()) if not fz.empty else 0.0
    return dict(exact=ex, fuzzy=fz, exact_groups=0 if ex.empty else ex["group"].nunique(),
                fuzzy_pairs=len(fz), amount_at_risk=exact_amt + fuzzy_amt)
