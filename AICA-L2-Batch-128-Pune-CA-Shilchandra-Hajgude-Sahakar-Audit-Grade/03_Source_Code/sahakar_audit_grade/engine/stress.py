"""
Financial stress scenarios. Adjusts the underlying INPUTS (not the marks), recomputes the Tier-1
metrics and computed marks, keeps Tier-2/3 marks unchanged, and shows the composite impact.
Concept demonstration with stated simplifying assumptions - not a validated statutory calculator.
"""
from __future__ import annotations
import copy
from typing import Dict, List

from .ratios import compute_metrics
from .scoring import propose_computed, component_scores
from .composite import composite_rating

SCENARIO_FIELDS = [
    {"key": "additional_provisioning", "label": "Additional NPA provisioning required (Rs)", "unit": "INR",
     "assumption": "Reduces net profit, owned funds and Tier I capital by the same amount; increases provisions held; CRAR falls by (amount / RWA)."},
    {"key": "npa_slippage", "label": "Fresh slippage to NPA (Rs)", "unit": "INR",
     "assumption": "Adds to gross NPA; provision required rises by 10% of the slippage (sub-standard rate); provisions held unchanged."},
    {"key": "deposit_withdrawal_pct", "label": "Deposit withdrawal (% of total deposits)", "unit": "pct",
     "assumption": "Withdrawal spread pro-rata across current, savings and time deposits; met from cash and bank balances, then liquid securities; total assets fall by the same amount."},
    {"key": "investment_depreciation", "label": "Depreciation on investments to be provided (Rs)", "unit": "INR",
     "assumption": "Reduces net profit, owned funds and Tier I capital; CRAR falls by (amount / RWA)."},
    {"key": "capital_infusion", "label": "Fresh share capital raised (Rs)", "unit": "INR",
     "assumption": "Adds to owned funds, Tier I capital, cash and total assets; CRAR rises by (amount / RWA)."},
    {"key": "interest_income_drop_pct", "label": "Fall in interest income (%)", "unit": "pct",
     "assumption": "Reduces interest income and net profit by the same rupee amount (no tax effect)."},
]

def _g(inp, k, y="CY"):
    v = (inp.get(k) or {}).get(y)
    return None if v in (None, "") else float(v)

def _add(inp, k, delta, y="CY"):
    v = _g(inp, k, y)
    if v is not None:
        inp[k][y] = v + delta

def apply_scenario(inputs: Dict[str, dict], scenario: Dict[str, float]) -> Dict[str, dict]:
    inp = copy.deepcopy(inputs)
    rwa = _g(inp, "risk_weighted_assets")
    def crar_adj(delta_capital):
        if rwa and _g(inp, "crar_pct") is not None:
            inp["crar_pct"]["CY"] = _g(inp, "crar_pct") + 100.0 * delta_capital / rwa
    x = float(scenario.get("additional_provisioning") or 0)
    if x:
        _add(inp, "npa_provision_held", x); _add(inp, "net_profit", -x); _add(inp, "owned_funds", -x); _add(inp, "tier1_capital", -x)
        _add(inp, "provisions_and_contingencies", x); crar_adj(-x)
    x = float(scenario.get("npa_slippage") or 0)
    if x:
        _add(inp, "gross_npa", x); _add(inp, "npa_provision_required", 0.10 * x)
    p = float(scenario.get("deposit_withdrawal_pct") or 0)
    inp["_shortfall"] = 0.0
    if p:
        td = _g(inp, "total_deposits") or 0.0
        w = td * p / 100.0
        for k in ("current_deposits", "savings_deposits", "time_deposits", "total_deposits", "deposits_maturing_30d", "non_primary_deposits"):
            v = _g(inp, k)
            if v is not None and td:
                inp[k]["CY"] = v * (1 - p / 100.0)
        # fund the outflow from liquid assets in order; whatever cannot be funded is a liquidity shortfall (reported, not hidden)
        rem = w; funded = 0.0
        for k in ("cash_in_hand", "bank_current_balances", "money_at_call", "interbank_placements_30d", "liquid_securities", "investments_maturing_30d"):
            v = _g(inp, k)
            if v is None or rem <= 0:
                continue
            take = min(v, rem); inp[k]["CY"] = v - take; rem -= take; funded += take
        inp["_shortfall"] = rem
        _add(inp, "total_assets", -funded)
        bb = _g(inp, "balances_with_banks")
        if bb is not None:
            inp["balances_with_banks"]["CY"] = max(0.0, bb - min(bb, funded))
        inv = _g(inp, "investments_total")
        if inv is not None:
            # liquid securities / investments<=30d used above sit inside total investments
            used_inv = sum(min(_g(inputs, k) or 0.0, max(0.0, (_g(inputs, k) or 0.0) - (_g(inp, k) or 0.0))) for k in ("liquid_securities", "investments_maturing_30d"))
            inp["investments_total"]["CY"] = max(0.0, inv - used_inv)
    x = float(scenario.get("investment_depreciation") or 0)
    if x:
        _add(inp, "net_profit", -x); _add(inp, "owned_funds", -x); _add(inp, "tier1_capital", -x); _add(inp, "provisions_and_contingencies", x); crar_adj(-x)
    x = float(scenario.get("capital_infusion") or 0)
    if x:
        _add(inp, "owned_funds", x); _add(inp, "tier1_capital", x); _add(inp, "cash_in_hand", x); _add(inp, "total_assets", x); crar_adj(x)
    p = float(scenario.get("interest_income_drop_pct") or 0)
    if p:
        ii = _g(inp, "interest_income") or 0.0
        d = ii * p / 100.0
        _add(inp, "interest_income", -d); _add(inp, "net_profit", -d)
    return inp

def run_stress(framework: dict, session: dict, scenario: Dict[str, float], as_on: str = "") -> dict:
    base_inputs = session["inputs"]; dec = session["decisions"]
    adj_inputs = apply_scenario(base_inputs, scenario)
    shortfall_tmp = adj_inputs.get("_shortfall", 0.0)
    adj_inputs.pop("_shortfall", None)
    m0, m1 = compute_metrics(base_inputs, as_on), compute_metrics(adj_inputs, as_on)
    adj_inputs["_shortfall"] = shortfall_tmp
    p0, p1 = propose_computed(framework, m0), propose_computed(framework, m1)
    # decisions under stress: computed params take the new proposal; others unchanged
    dec1 = copy.deepcopy(dec)
    for pid, prop in p1.items():
        d = dec1.setdefault(pid, {})
        d["final"] = prop["proposed"]; d["proposed"] = prop["proposed"]; d["proposed_band"] = prop["proposed_band"]; d["status"] = "stress"
    rows0 = component_scores(framework, dec, m0); rows1 = component_scores(framework, dec1, m1)
    c0, c1 = composite_rating(framework, rows0), composite_rating(framework, rows1)
    metric_rows = []
    for key in ("crar_pct", "net_npa_pct", "provision_adequacy_pct", "roa_pct", "roof_pct", "nim_pct", "cost_income_pct", "liquid_assets_to_stl_pct", "prime_assets_pct", "now_impairment_pct"):
        a, b = m0.get(key), m1.get(key)
        metric_rows.append({"metric": (a or b).label if (a or b) else key, "base": a.value if a else None, "stress": b.value if b else None})
    param_rows = [{"id": pid, "base_marks": p0[pid]["proposed"], "stress_marks": p1[pid]["proposed"], "base_band": p0[pid]["proposed_band"], "stress_band": p1[pid]["proposed_band"]}
                  for pid in p1 if p0.get(pid) and (p0[pid]["proposed"] != p1[pid]["proposed"])]
    comp_rows = [{"component": r0["name"], "base": r0["total"], "stress": r1["total"]} for r0, r1 in zip(rows0, rows1)]
    shortfall = float(adj_inputs.pop("_shortfall", 0.0) or 0.0)
    return {"base": c0, "stress": c1, "metrics": metric_rows, "changed_params": param_rows, "components": comp_rows,
            "liquidity_shortfall": shortfall,
            "label": "Indicative stressed CAMELSC score - not a revised statutory classification",
            "assumptions": [f["assumption"] for f in SCENARIO_FIELDS if scenario.get(f["key"])]}
