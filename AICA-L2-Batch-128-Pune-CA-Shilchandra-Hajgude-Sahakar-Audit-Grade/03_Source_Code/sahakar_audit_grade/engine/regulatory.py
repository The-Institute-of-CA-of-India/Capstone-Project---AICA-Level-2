"""Regulatory reference logic: UCB tier, applicable minimum CRAR, PCA indicator flags, document requisition."""
from __future__ import annotations
import datetime as _dt
import json
import os
from typing import Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
TABLES_PATH = os.path.join(os.path.dirname(HERE), "config", "regulatory_tables.json")

def load_tables(path: str = TABLES_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def suggest_tier(deposits_prev_fy_crore: Optional[float], unit_or_salary_earners: bool = False, tables: Optional[dict] = None) -> Optional[int]:
    if unit_or_salary_earners:
        return 1
    if deposits_prev_fy_crore is None:
        return None
    tables = tables or load_tables()
    for t in tables["ucb_tiers"]["tiers"]:
        if t["deposit_max_crore"] is None or deposits_prev_fy_crore <= t["deposit_max_crore"]:
            return t["tier"]
    return None

def parse_date(s: str) -> Optional[_dt.date]:
    """Strict: returns None for blank or unparseable text (callers must treat None as 'not determined', never 'today')."""
    if not s:
        return None
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return _dt.datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            continue
    return None

_parse_date = parse_date

def applicable_mrl(tier: Optional[int], as_on: str, tables: Optional[dict] = None) -> Optional[dict]:
    """Statutory minimum CRAR applicable to the tier on the balance-sheet date, with its source. None if tier or date is not determined."""
    if tier not in (1, 2, 3, 4):
        return None
    d = parse_date(as_on)
    if d is None:
        return None
    tables = tables or load_tables()
    best = None
    for row in tables["minimum_crar"]["schedule"]:
        if row["tier"] != tier:
            continue
        eff = _dt.datetime.strptime(row["effective_from"], "%Y-%m-%d").date()
        if eff <= d and (best is None or eff >= best[0]):
            best = (eff, row["mrl_pct"])
    if best is None:
        return None
    return {"tier": tier, "as_on": d.isoformat(), "mrl_pct": best[1], "effective_from": best[0].isoformat(), "source": tables["minimum_crar"]["source"]}

def _hit(v: float, t: dict) -> bool:
    lo, hi = t.get("min"), t.get("max")
    if lo is not None and (v < lo or (v == lo and not t.get("min_incl", True))):
        return False
    if hi is not None and (v > hi or (v == hi and not t.get("max_incl", True))):
        return False
    return True

def pca_indicators(metrics: Dict, inputs: Dict, tier: Optional[int], as_on: str = "", under_aid: bool = False, tables: Optional[dict] = None) -> dict:
    """Numerical risk-threshold flags only. CRAR is measured against the STATUTORY minimum (metric 'statutory_mrl_pct'), never an override.
    'applicable' reports the framework's own applicability (tier, effective date, AID exclusion) separately from numerical breaches."""
    tables = tables or load_tables()
    pca = tables["pca_indicators"]
    crar = metrics.get("crar_pct_raw").value if metrics.get("crar_pct_raw") else None
    mrl = metrics.get("statutory_mrl_pct").value if metrics.get("statutory_mrl_pct") else None
    net_npa = metrics.get("net_npa_pct").value if metrics.get("net_npa_pct") else None
    np_cy = (inputs.get("net_profit") or {}).get("CY"); np_py = (inputs.get("net_profit") or {}).get("PY")
    vals = {
        "crar_shortfall_bps": None if crar is None or mrl is None else max(0.0, (mrl - crar) * 100.0),
        "net_npa_pct": net_npa,
        "consecutive_loss_years": None if np_cy in (None, "") or np_py in (None, "") else (2 if (float(np_cy) < 0 and float(np_py) < 0) else (1 if float(np_cy) < 0 else 0)),
    }
    rows = []
    for ind in ("CRAR", "Net NPA", "Profitability"):
        ths = [t for t in pca["thresholds"] if t["indicator"] == ind]
        key = ths[0]["key"]; v = vals.get(key)
        hit = None
        if v is not None:
            for t in sorted(ths, key=lambda x: -x["threshold"]):   # highest threshold first; bands are disjoint anyway
                if _hit(v, t):
                    hit = t; break
        rows.append({"indicator": ind, "value": v, "value_label": _label(key, v), "threshold_breached": hit["threshold"] if hit else None,
                     "rule": hit["rule"] if hit else ("Within threshold" if v is not None else "Not computable - inputs missing")})
    d = parse_date(as_on)
    eff = _dt.datetime.strptime(pca["effective_from"], "%Y-%m-%d").date()
    reasons = []
    if tier not in pca["applies_to_tiers"]:
        reasons.append("bank is Tier 1 (or tier not entered) - framework covers Tier 2-4 only")
    if d is None:
        reasons.append("balance-sheet date not determined")
    elif d < eff:
        reasons.append(f"position date precedes the framework's effective date {eff.isoformat()}")
    if under_aid:
        reasons.append("bank is under All Inclusive Directions - excepted from the framework")
    return {"applicable": not reasons, "applicability_notes": reasons, "rows": rows, "disclaimer": pca["disclaimer"], "source": pca["source"], "verify_note": pca["verify_note"]}

def _label(key, v):
    if v is None:
        return "n/a"
    if key == "crar_shortfall_bps":
        return f"{v:.0f} bps below minimum" if v > 0 else "at or above minimum"
    if key == "net_npa_pct":
        return f"{v:.2f}%"
    return f"{int(v)} consecutive loss year(s)"

# ------------------------------------------------------------------ document requisition
EVIDENCE_DOCS = {
    "C": ["CRAR computation statement as on the balance-sheet date (Annex / OSS return)", "Share-linking norm in bye-laws / loan policy and sample share ledger"],
    "A": ["NPA statement with IRAC classification and provision required vs held", "Gross-to-net NPA reconciliation (OIR, DICGC/ECGC claims pending, part payments in suspense)",
          "Board-approved loan policy and investment policy with dates of last review", "Top-20 borrower / group exposure statement", "Directors' declarations of relatives; loan ledger search report",
          "Concurrent audit reports for treasury", "Investment classification (HTM/AFS/HFT), valuation and IDR working"],
    "M": ["Directors' profiles and training records", "Board agenda index vs RBI calendar of reviews; action-taken reports", "Delegation of powers chart", "Minutes of Loan, Investment, Audit and other committees", "Recruitment policy and departmental permissions"],
    "E": ["Audited profit and loss account with schedules", "Appropriation statement approved by AGM; dividend register"],
    "L": ["Structural liquidity statements (all months) and interest-rate sensitivity statements", "ALCO constitution and minutes", "Fortnightly CRR / SLR returns and any RBI penalty correspondence", "Investment statement showing Government securities share in SLR"],
    "S": ["Audit Committee minutes", "RBI inspection report and compliance submissions", "Sec. 82 rectification report and pending-observation tracker", "Internal inspection calendar and reports; concurrent and IS audit reports", "OSS / XBRL return filing acknowledgements", "Balancing certificates, inter-branch / inter-bank reconciliations, suspense ageing", "Fraud register, complaint register"],
    "O": ["Election certificate of the Board (SCEA) and bye-laws", "Minute book of Board meetings with attendance; agenda dispatch register", "AGM notice, attendance register and minutes; Registrar's extension order if any",
          "Members' register (Form I), J-list, share certificate register, nomination register, share suspense ledger", "Receipts for contributions to State Co-op Banks' Association and UCB Federation",
          "Recruitment permissions and backlog certificate", "Provision schedule under Sec. 65 and profit distribution resolution", "Security arrangements: alarm AMC, guard contracts, key register, surprise-check reports"],
}

def requisition(framework: dict, inputs_missing: List[str], decisions: Dict[str, dict], bank: dict) -> dict:
    """Bank-specific information requisition: missing inputs + documents for unscored / unevidenced parameters."""
    pending_by_comp: Dict[str, List[str]] = {}
    for comp in framework["components"]:
        for grp in comp["groups"]:
            for p in grp["parameters"]:
                d = decisions.get(p["id"]) or {}
                if p["tier"] == "computed":
                    continue
                if d.get("final") is None or not (d.get("evidence_ref") or "").strip():
                    pending_by_comp.setdefault(comp["code"], []).append(f"{p['id']} {p['title']}")
    docs = []
    for code, items in pending_by_comp.items():
        docs.append({"component": next(c["name"] for c in framework["components"] if c["code"] == code), "documents": EVIDENCE_DOCS.get(code, []), "for_parameters": items})
    return {"bank": bank, "missing_inputs": inputs_missing, "document_requests": docs}
