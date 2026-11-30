"""Balances file for duplicate review (v3.0).

An optional export of party code, entity and balance (trial balance or AR/AP
ageing). Within each duplicate cluster the survivor becomes the code holding a
balance (the most recently active one if several do); zero-balance codes merge
into it. Only three columns are read.
"""

from pathlib import Path

import pandas as pd

from .loader import read_any
from .normalise import clean_text

SYN = {
    "entity": ["entity", "company", "company code", "bukrs", "org", "organisation", "business unit"],
    "code": ["party code", "customer code", "supplier code", "vendor code", "account", "account code", "code",
             "customer", "vendor", "supplier", "kunnr", "lifnr", "ledger code", "customer id", "vendor id"],
    "balance": ["balance", "closing balance", "amount", "balance amount", "outstanding", "net balance",
                "balance (omr)", "balance omr", "amount in lc", "balance in local currency", "total due"],
}


def _norm(h):
    return " ".join(str(h).strip().lower().replace("_", " ").split())


def map_columns(cols):
    out = {}
    normed = {c: _norm(c) for c in cols}
    for field, syns in SYN.items():
        for c, n in normed.items():
            if c not in out.values() and n in syns:
                out[field] = c
                break
        if field not in out:
            for c, n in normed.items():
                if c not in out.values() and any(s in n for s in syns if len(s) > 4):
                    out[field] = c
                    break
    return out


def _amount(v):
    s = clean_text(v).replace(",", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace("OMR", "").replace("RO", "").strip()
    if s.endswith("-"):                     # SAP style 1,234.000-
        neg, s = True, s[:-1]
    try:
        x = float(s) if s else 0.0
    except ValueError:
        return None
    return -x if neg else x


def load_balances(path) -> pd.DataFrame:
    """Returns entity, code, balance (summed per entity+code). Raises ValueError if columns are not found."""
    df = read_any(Path(path))
    m = map_columns(df.columns)
    if "code" not in m or "balance" not in m:
        raise ValueError("The balances file needs a party code column and a balance column. Found: "
                         + ", ".join(map(str, df.columns)))
    out = pd.DataFrame({"entity": df[m["entity"]].map(clean_text) if "entity" in m else "",
                        "code": df[m["code"]].map(clean_text),
                        "balance": df[m["balance"]].map(_amount)})
    bad = int(out["balance"].isna().sum())
    out["balance"] = out["balance"].fillna(0.0)
    out = out[out["code"] != ""].groupby(["entity", "code"], as_index=False)["balance"].sum()
    out.attrs["unreadable"] = bad
    out.attrs["has_entity"] = "entity" in m
    return out


def apply_balances(clusters: pd.DataFrame, bal: pd.DataFrame) -> pd.DataFrame:
    """Adds balance, balance_status, survivor_reason and re-picks suggested_survivor per cluster.

    Survivor rule (v3.2): 1 the code with an open balance; 2 if several codes hold balances, the most
    recently active one (larger balance on a tie); 3 otherwise the engine's pick (most complete, then most
    recent, then the main entity). A code used by several entities sums its balances across them.
    """
    c = clusters.copy()
    if c.empty:
        return c
    by_entity = bal.attrs.get("has_entity", True) and (bal["entity"] != "").any()
    if by_entity:
        look = {}
        for e, k, v in bal[["entity", "code", "balance"]].itertuples(index=False):
            look[(str(e), str(k))] = look.get((str(e), str(k)), 0.0) + v
    else:
        look = {}
        for k, v in zip(bal["code"].astype(str), bal["balance"]):
            look[k] = look.get(k, 0.0) + v
    vals = []
    for ents, code in zip(c["entity"].astype(str), c["customer_code"].astype(str)):
        if by_entity:
            hits = [look[(e, code)] for e in ents.split(", ") if (e, code) in look]
            vals.append(sum(hits) if hits else None)
        else:
            vals.append(look.get(code))
    c["balance_status"] = ["No balance data" if v is None else ("Zero" if abs(v) < 0.0005 else "Has balance")
                           for v in vals]
    c["balance"] = pd.to_numeric(pd.Series(vals, index=c.index, dtype="object"), errors="coerce")
    c["survivor_reason"] = ""
    last = pd.to_datetime(c["last_txn_date"].replace("", None), errors="coerce") if "last_txn_date" in c else None
    for cid, g in c.groupby("cluster_id"):
        withbal = g[g["balance_status"] == "Has balance"]
        idx = g.index
        if len(withbal) >= 1:
            if len(withbal) > 1 and last is not None:
                order = sorted(withbal.index, key=lambda i: (last.get(i) if pd.notna(last.get(i)) else pd.Timestamp.min,
                                                            abs(c.at[i, "balance"])), reverse=True)
                surv = order[0]
            else:
                surv = withbal["balance"].abs().idxmax()
            amt = c.at[surv, "balance"]
            c.loc[idx, "suggested_survivor"] = ""
            c.at[surv, "suggested_survivor"] = "Yes"
            c.at[surv, "survivor_reason"] = (f"Has balance {amt:,.3f}" + ("; most recently active" if len(withbal) > 1 else ""))
            if len(withbal) > 1:
                for i in withbal.index:
                    if i != surv:
                        c.at[i, "survivor_reason"] = "Transfer balance before merge"
        else:
            surv = g.index[g["suggested_survivor"] == "Yes"]
            if len(surv):
                c.at[surv[0], "survivor_reason"] = "Most complete record (no balances)"
    return c
