"""
Recommendation engine.

For every goal:
  1. horizon bucket: Short (<3 yrs), Medium (3-5 yrs), Long (>5 yrs)
     (an Emergency Fund is always Short)
  2. allocation % for (bucket, client's final risk category) from the editable rules
  3. the goal's monthly SIP (or step-up SIP / lumpsum) is split by that allocation
  4. each asset-class amount goes to the best eligible product category from the
     Product Master (eligibility: residential status, age, girl child, salaried,
     tax regime, goal type, minimum risk category, horizon)
Insurance gaps from the Goals screen are added as Term / Health insurance rows.

The result is only a starting point: the advisor edits rows and amounts, then accepts.
Saved in client["recommendation"]:
  {"date", "risk_category", "funding", "status": "Draft"|"Accepted", "notes",
   "rows": [{"goal", "product", "asset_class", "sip", "lumpsum", "cover", "notes"}]}
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from core import goals as gl
from core import risk_profile as rp
from core.calculations import CalcError
from core.formatting import inr
from data.clients import age_from_dob
from data.products import ASSET_CLASSES, CATEGORY_ORDER, product_label

FUNDING = ["Monthly SIP", "Step-up SIP", "Lumpsum today"]
GENERAL = "General"
PROTECTION = "Protection"


def horizon_bucket(years: float, goal_type: str = "") -> str:
    if goal_type == "Emergency Fund" or years < 3:
        return "Short"
    if years <= 5:
        return "Medium"
    return "Long"


def client_category(client: dict[str, Any]) -> tuple[str, str]:
    """(category, warning). Uses the latest saved risk profile; Moderate if none."""
    last = rp.latest(client)
    if last:
        return last["final_category"], ""
    return "Moderate", ("No risk profile saved – 'Moderate' is assumed. Complete the Risk "
                        "Profile first for a proper recommendation.")


# ----------------------------------------------------------------- eligibility
def eligibility_problem(p: dict[str, Any], client: dict[str, Any]) -> str:
    """Why the client cannot use product *p* ('' = eligible)."""
    if not p.get("active", True):
        return "Switched off in Product Master"
    per = client.get("personal", {})
    status = per.get("residential_status") or "Resident"
    if p.get("residential") and status not in p["residential"]:
        return f"Not available to {status}s"
    age = age_from_dob(per.get("dob", ""))
    if age is not None:
        if p.get("min_age") and age < int(p["min_age"]):
            return f"Minimum age {p['min_age']}"
        if p.get("max_age") and age > int(p["max_age"]):
            return f"Maximum age {p['max_age']}"
    req = p.get("requires", "")
    if req == "Girl child below 10":
        if not any(d.get("relation") == "Daughter" and int(d.get("age") or 99) < 10
                   for d in per.get("dependents", [])):
            return "Needs a daughter below 10 years"
    elif req == "Age 60+":
        if age is None or age < 60:
            return "Only for investors aged 60 or above"
    elif req == "Salaried":
        if per.get("occupation") != "Salaried":
            return "Only for salaried employees"
    elif req == "Old tax regime":
        if client.get("tax", {}).get("regime") != "Old":
            return "Tax benefit only under the old tax regime"
    return ""


def eligible_products(products: list[dict[str, Any]], client: dict[str, Any]
                      ) -> list[dict[str, Any]]:
    return [p for p in products if not eligibility_problem(p, client)]


def _cat_index(cat: str) -> int:
    return CATEGORY_ORDER.index(cat) if cat in CATEGORY_ORDER else 2


def candidates(products: list[dict[str, Any]], client: dict[str, Any], asset_class: str,
               bucket: str, goal_type: str, category: str) -> list[dict[str, Any]]:
    """Eligible products for one asset class and goal, best first."""
    out = []
    for p in products:
        if p.get("asset_class") != asset_class or eligibility_problem(p, client):
            continue
        if p.get("goal_types") and goal_type not in p["goal_types"]:
            continue
        if _cat_index(p.get("min_category", "Conservative")) > _cat_index(category):
            continue
        out.append(p)
    exact = [p for p in out if bucket in p.get("horizons", [])]
    pool = exact or out          # fall back to any horizon if nothing matches exactly
    # Goal-specific products (e.g. NPS for retirement, SSY for a daughter) come first
    return sorted(pool, key=lambda p: (0 if p.get("goal_types") else 1,
                                       int(p.get("priority", 5)), p.get("name", "")))


# ----------------------------------------------------------------- building
def _round(x: float, step: int = 100) -> float:
    return float(round(x / step) * step) if x > 0 else 0.0


def build(client: dict[str, Any], products: list[dict[str, Any]],
          rules: dict[str, dict[str, dict[str, float]]], funding: str = "Monthly SIP"
          ) -> dict[str, Any]:
    """Suggested recommendation for the client (advisor reviews and edits it)."""
    category, warning = client_category(client)
    warnings = [warning] if warning else []
    rows: list[dict[str, Any]] = []
    plan: list[dict[str, Any]] = []
    for g in client.get("goals", []):
        name = g.get("name") or g.get("type", "")
        try:
            res = gl.compute_goal(g)
        except CalcError as exc:
            warnings.append(f"{name}: {exc}")
            continue
        bucket = horizon_bucket(res["years"], g.get("type", ""))
        alloc = rules[bucket][category]
        if funding == "Lumpsum today":
            sip_total, lump_total = 0.0, res["lumpsum"]
        else:
            sip_total = res["stepup_sip"] if funding == "Step-up SIP" else res["sip"]
            lump_total = 0.0
        plan.append({"goal": name, "years": res["years"], "bucket": bucket,
                     "allocation": dict(alloc), "sip": sip_total, "lumpsum": lump_total})
        if sip_total <= 0 and lump_total <= 0:
            continue
        for ac in ASSET_CLASSES:
            pct = float(alloc.get(ac, 0))
            if pct <= 0:
                continue
            cands = candidates(products, client, ac, bucket, g.get("type", ""), category)
            if not cands:
                warnings.append(f"{name}: no eligible {ac} product in the Product Master "
                                f"– {pct:g}% left unallocated.")
                continue
            # Split larger equity amounts across two categories for diversification
            big = (sip_total * pct / 100 >= 5000) or (lump_total * pct / 100 >= 500000)
            parts = [(cands[0], 1.0)]
            if ac == "Equity" and len(cands) > 1 and big:
                parts = [(cands[0], 0.6), (cands[1], 0.4)]
            for p, share in parts:
                rows.append({
                    "goal": name, "product": product_label(p), "asset_class": ac,
                    "sip": _round(sip_total * pct / 100 * share),
                    "lumpsum": _round(lump_total * pct / 100 * share, 1000),
                    "cover": 0.0, "notes": f"{pct * share:g}% of goal ({bucket} term)",
                })
    # Protection rows from the Goals screen's insurance needs
    prot = client.get("protection") or {}
    if prot.get("life"):
        life = gl.life_cover(client, client.get("goals", []), prot["life"])
        if life["gap"] > 0:
            rows.append(_insurance_row(products, client, "Term Insurance",
                                       life["suggested_term"],
                                       f"Life cover gap ({life['method']})"))
    if prot.get("health"):
        h = gl.health_cover(client, prot["health"])
        if h["gap"] > 0:
            rows.append(_insurance_row(products, client, "Health Insurance", h["gap"],
                                       "Health cover gap – new policy or super top-up"))
    if not client.get("goals"):
        warnings.append("No goals saved – add goals on the Goals screen first.")
    for r in rows:
        r["notes"] = (r["notes"] + "  " + min_investment_note(r, products)).strip()
    return {"date": datetime.now().isoformat(timespec="seconds"), "risk_category": category,
            "funding": funding, "status": "Draft", "notes": "", "rows": rows,
            "plan": plan, "warnings": warnings}


def _insurance_row(products: list[dict[str, Any]], client: dict[str, Any], starts: str,
                   cover: float, note: str) -> dict[str, Any]:
    match = next((p for p in products if p.get("asset_class") == "Insurance"
                  and p.get("name", "").startswith(starts)), None)
    label = product_label(match) if match else f"Insurance – {starts}"
    return {"goal": PROTECTION, "product": label, "asset_class": "Insurance", "sip": 0.0,
            "lumpsum": 0.0, "cover": float(cover), "notes": note}


def find_product(products: list[dict[str, Any]], label: str) -> dict[str, Any] | None:
    return next((p for p in products if product_label(p) == label), None)


def min_investment_note(row: dict[str, Any], products: list[dict[str, Any]]) -> str:
    p = find_product(products, row.get("product", ""))
    if not p:
        return ""
    m = float(p.get("min_investment") or 0)
    amt = float(row.get("sip") or 0) or float(row.get("lumpsum") or 0)
    if m and 0 < amt < m:
        return f"⚠ below minimum {inr(m)}"
    return ""


def totals_by_class(rows: list[dict[str, Any]], products: list[dict[str, Any]]
                    ) -> dict[str, dict[str, float]]:
    """{'Equity': {'sip': .., 'lumpsum': ..}, ...} for the allocation pie / report."""
    out: dict[str, dict[str, float]] = {ac: {"sip": 0.0, "lumpsum": 0.0}
                                        for ac in ASSET_CLASSES}
    for r in rows:
        p = find_product(products, r.get("product", ""))
        ac = (p or {}).get("asset_class") or r.get("asset_class", "Other")
        if ac not in out:
            continue
        out[ac]["sip"] += float(r.get("sip") or 0)
        out[ac]["lumpsum"] += float(r.get("lumpsum") or 0)
    return out
