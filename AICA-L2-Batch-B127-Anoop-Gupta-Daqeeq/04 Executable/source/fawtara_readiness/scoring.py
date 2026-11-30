"""Turn findings into one risk score, tier and recommended action per record.

CFO logic: effort goes where invoices will actually be issued. A dormant
record with ten errors is cheaper to block than to fix, so dormant records
are routed to "Block" instead of the clean-up queue.
"""

import pandas as pd

from .catalogue import CATALOGUE, CATEGORIES, SEVERITY_ORDER, SEVERITY_WEIGHT, owner_of

TIERS = ["P1 Fix before go-live", "P2 High", "P3 Medium", "P4 Low", "Clean"]


def enrich_findings(findings: list) -> pd.DataFrame:
    f = pd.DataFrame(findings)
    if f.empty:
        return pd.DataFrame(columns=["record_id", "entity", "customer_code", "code", "category",
                                     "severity", "error", "field", "current_value", "proposed_value",
                                     "how_to_fix", "owner", "auto_fixable"])
    f = f.drop_duplicates(subset=["record_id", "code", "field"])
    f["category"] = f["code"].map(lambda c: CATEGORIES[CATALOGUE[c].category])
    f["severity"] = f["code"].map(lambda c: CATALOGUE[c].severity)
    f["error"] = f["code"].map(lambda c: CATALOGUE[c].title)
    f["how_to_fix"] = f["code"].map(lambda c: CATALOGUE[c].fix)
    f["owner"] = f["code"].map(owner_of)
    f["auto_fixable"] = f["code"].map(lambda c: "Yes" if CATALOGUE[c].auto_fixable else "No")
    f["_sev_rank"] = f["severity"].map(SEVERITY_ORDER.index)
    f = f.sort_values(["_sev_rank", "code", "entity", "record_id"]).drop(columns="_sev_rank")
    cols = ["record_id", "entity", "customer_code", "code", "category", "severity", "error", "field",
            "current_value", "proposed_value", "how_to_fix", "owner", "auto_fixable"]
    return f[cols].reset_index(drop=True)


def score_records(p: pd.DataFrame, f: pd.DataFrame) -> pd.DataFrame:
    base = p[["record_id", "entity", "customer_code", "name_en", "_vatin", "_ptype",
              "_active", "_dormant", "last_txn_date"]].copy()
    if f.empty:
        agg = pd.DataFrame(columns=["record_id", "risk_score", "worst", "codes", "issues"])
    else:
        g = f.assign(w=f["severity"].map(SEVERITY_WEIGHT)).groupby("record_id")
        agg = pd.DataFrame({
            "risk_score": g["w"].sum().clip(upper=100),
            "worst": g["severity"].agg(lambda s: min(s, key=SEVERITY_ORDER.index)),
            "codes": g["code"].agg(lambda s: ", ".join(sorted(set(s)))),
            "issues": g["code"].nunique(),
        }).reset_index()
    out = base.merge(agg, on="record_id", how="left")
    out["risk_score"] = out["risk_score"].fillna(0).astype(int)
    out["issues"] = out["issues"].fillna(0).astype(int)
    out["codes"] = out["codes"].fillna("")
    out["worst"] = out["worst"].fillna("")

    def tier(r):
        if r["worst"] == "Critical":
            return TIERS[0]
        if r["worst"] == "High":
            return TIERS[1]
        if r["worst"] == "Medium":
            return TIERS[2]
        if r["worst"] == "Low":
            return TIERS[3]
        return TIERS[4]

    def action(r):
        if not r["_active"]:
            return "Already blocked: no action"
        if r["_dormant"]:
            return "Block (dormant): do not clean"
        if r["tier"] == TIERS[0]:
            return "Fix before go-live"
        if r["tier"] == TIERS[1]:
            return "Fix in clean-up cycle"
        if r["tier"] in (TIERS[2], TIERS[3]):
            return "Fix when convenient"
        return "No action"

    out["tier"] = out.apply(tier, axis=1)
    out["action"] = out.apply(action, axis=1)
    out = out.rename(columns={"_vatin": "vatin", "_ptype": "party_type", "_active": "active", "_dormant": "dormant"})
    out["_t"] = out["tier"].map(TIERS.index)
    out = out.sort_values(["_t", "risk_score"], ascending=[True, False]).drop(columns=["_t", "worst"])
    return out.reset_index(drop=True)
