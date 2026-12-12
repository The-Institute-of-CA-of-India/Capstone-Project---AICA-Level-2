"""
Financial relationship validation. Runs on the inputs before any ratio is proposed.

errors   -> block: the dependent metrics are suppressed (None) and the readiness checklist is red.
warnings -> flag: shown to the auditor, must be acknowledged before approval.
Each finding names the input keys involved so the app can highlight them and the metrics engine can suppress them.
"""
from __future__ import annotations
import math
from typing import Dict, List, Tuple, Any
from .inputs import get, FIELD_INDEX, FIELDS

COUNT_FIELDS = ("directors_total", "directors_trained", "expert_directors", "branches_total", "branches_computerised", "staff_total", "staff_trained")
MAY_BE_NEGATIVE = ("net_profit",)

def _to_float(v) -> Tuple[Any, str]:
    """Return (value or None, error or ''). Accepts int/float/numeric strings (commas allowed). Rejects everything else."""
    if v is None or v == "":
        return None, ""
    if isinstance(v, bool):
        return None, "boolean is not a number"
    if isinstance(v, (int, float)):
        f = float(v)
    else:
        try:
            f = float(str(v).replace(",", "").strip())
        except (TypeError, ValueError):
            return None, f"'{v}' is not a number"
    if math.isnan(f) or math.isinf(f):
        return None, "non-finite number"
    return f, ""

def normalise_inputs(inp: Dict[str, dict]) -> Tuple[Dict[str, dict], List[dict]]:
    """Type-check and normalise every input BEFORE any calculation. Invalid values become None (not provided)
    in the returned copy and are reported as errors, so dependent metrics stay pending and can never score."""
    clean: Dict[str, dict] = {}; errors: List[dict] = []
    for f in FIELDS:
        src = inp.get(f.key) or {}
        clean[f.key] = {}
        for y in f.years.split(","):
            raw = src.get(y)
            if f.unit in ("months", "text"):
                clean[f.key][y] = None if raw in (None, "") else str(raw)
                continue
            val, err = _to_float(raw)
            if err:
                errors.append({"keys": [f.key], "message": f"{f.label} [{y}]: {err}", "blocks": []}); clean[f.key][y] = None; continue
            if val is None:
                clean[f.key][y] = None; continue
            if f.unit == "tier":
                if val != int(val) or int(val) not in (1, 2, 3, 4):
                    errors.append({"keys": [f.key], "message": f"{f.label}: must be exactly 1, 2, 3 or 4", "blocks": []}); val = None
                else:
                    val = int(val)
            elif f.unit == "flag":
                if val not in (0.0, 1.0):
                    errors.append({"keys": [f.key], "message": f"{f.label}: enter 1 or 0", "blocks": []}); val = None
                else:
                    val = int(val)
            elif f.unit == "count" or f.key in COUNT_FIELDS:
                if val < 0 or val != int(val):
                    errors.append({"keys": [f.key], "message": f"{f.label} [{y}]: must be a non-negative whole number", "blocks": []}); val = None
                else:
                    val = int(val)
            elif f.unit == "pct":
                if not (-100.0 <= val <= 1000.0):
                    errors.append({"keys": [f.key], "message": f"{f.label} [{y}]: implausible percentage", "blocks": []}); val = None
            elif f.unit == "INR":
                if val < 0 and f.key not in MAY_BE_NEGATIVE:
                    errors.append({"keys": [f.key], "message": f"{f.label} [{y}]: negative amount", "blocks": []}); val = None
            clean[f.key][y] = val
    # months string: 12 non-negative integers
    bm = (clean.get("board_meetings_by_month") or {}).get("CY")
    if bm not in (None, ""):
        try:
            counts = [int(float(x)) for x in str(bm).replace(";", ",").split(",") if str(x).strip() != ""]
            if len(counts) != 12 or any(c < 0 for c in counts) or any(float(x) != int(float(x)) for x in str(bm).replace(";", ",").split(",") if str(x).strip() != ""):
                raise ValueError
        except ValueError:
            errors.append({"keys": ["board_meetings_by_month"], "message": "Board meetings per month: enter exactly 12 non-negative whole numbers (Apr..Mar)", "blocks": []}); clean["board_meetings_by_month"]["CY"] = None
    return clean, errors

def _v(inp, k, y="CY"):
    v = get(inp, k, y)
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return float("nan")

def validate_relationships(inp: Dict[str, dict]) -> Dict[str, List[dict]]:
    """Normalises first (type / finiteness / count / sign errors), then checks financial relationships on the clean copy."""
    inp, type_errors = normalise_inputs(inp)
    errors: List[dict] = list(type_errors); warnings: List[dict] = []
    def err(keys, msg, blocks):
        errors.append({"keys": keys, "message": msg, "blocks": blocks})
    def warn(keys, msg):
        warnings.append({"keys": keys, "message": msg})
    g = lambda k, y="CY": _v(inp, k, y)

    gnpa, gadv = g("gross_npa"), g("gross_advances")
    if gnpa is not None and gadv is not None and gnpa > gadv:
        err(["gross_npa", "gross_advances"], "Gross NPA exceeds gross advances", ["net_npa_pct", "gross_npa_pct", "npa_recovery_pct"])
    ded = [g("npa_provision_held"), g("interest_suspense_oir"), g("dicgc_claims_pending"), g("part_payments_suspense")]
    if gnpa is not None and all(x is not None for x in ded):
        tot = sum(ded)
        if tot > gnpa:
            err(["npa_provision_held", "interest_suspense_oir", "dicgc_claims_pending", "part_payments_suspense", "gross_npa"],
                f"NPA deductions ({tot:,.0f}) exceed gross NPA ({gnpa:,.0f}) - reconcile excess / ineligible deductions before net NPA can be scored", ["net_npa_pct", "net_loans_to_primary_deposits_pct"])
        if gadv is not None and gadv - tot < 0:
            err(["gross_advances"], "Net advances would be negative", ["net_npa_pct", "net_loans_to_primary_deposits_pct"])
    prov, req = g("npa_provision_held"), g("npa_provision_required")
    if prov is not None and gnpa is not None and prov > gnpa:
        warn(["npa_provision_held", "gross_npa"], "Provisions held exceed gross NPA - confirm that floating / excess provisions are correctly classified")

    dt, dtr = g("directors_total"), g("directors_trained")
    if dt is not None and dtr is not None and dtr > dt:
        err(["directors_trained", "directors_total"], "Directors trained exceed total directors", ["directors_trained_pct", "staff_training_shortfall"])
    st, strn = g("staff_total"), g("staff_trained")
    if st is not None and strn is not None and strn > st:
        err(["staff_trained", "staff_total"], "Employees trained exceed total employees", ["staff_training_shortfall"])
    ed = g("expert_directors")
    if ed is not None and dt is not None and ed > dt:
        err(["expert_directors", "directors_total"], "Expert directors exceed total directors", ["expert_directors_count"])
    bt, bc = g("branches_total"), g("branches_computerised")
    if bt is not None and bc is not None and bc > bt:
        err(["branches_computerised", "branches_total"], "Computerised branches exceed total branches", ["branches_computerised_pct"])
    att = g("board_attendance_pct")
    if att is not None and not (0 <= att <= 100):
        err(["board_attendance_pct"], "Board attendance % must be between 0 and 100", ["board_attendance_pct"])
    for k in ("crar_pct", "mrl_override_pct"):
        v = g(k)
        if v is not None and not (-100 <= v <= 100):
            err([k], f"{FIELD_INDEX[k].label}: implausible percentage", ["crar_pct"])

    td = g("total_deposits"); parts = [g("current_deposits"), g("savings_deposits"), g("time_deposits")]
    if td is not None and all(x is not None for x in parts):
        diff = td - sum(parts)
        if abs(diff) > max(1.0, 0.005 * td):
            warn(["total_deposits", "current_deposits", "savings_deposits", "time_deposits"], f"Current + savings + time deposits differ from total deposits by {diff:,.0f} - reconcile (other deposit heads?)")
    npd = g("non_primary_deposits")
    if td is not None and npd is not None and npd > td:
        err(["non_primary_deposits", "total_deposits"], "Non-primary deposits exceed total deposits", ["primary_deposit_pct", "net_loans_to_primary_deposits_pct"])

    t1, t2, rwa, crar = g("tier1_capital"), g("tier2_capital"), g("risk_weighted_assets"), g("crar_pct")
    if None not in (t1, t2, rwa, crar) and rwa > 0:
        implied = 100.0 * (t1 + t2) / rwa
        if abs(implied - crar) > 0.5:
            warn(["crar_pct", "tier1_capital", "tier2_capital", "risk_weighted_assets"], f"CRAR entered {crar:.2f}% differs from (Tier I + Tier II) / RWA = {implied:.2f}% by more than 0.5 pp - confirm deductions from capital / the CRAR statement")
    if t1 is not None and t2 is not None and t2 > t1:
        warn(["tier2_capital", "tier1_capital"], "Tier II capital exceeds Tier I - Tier II is reckoned only up to 100% of Tier I; confirm the CRAR statement")
    ta = g("total_assets")
    if ta is not None and td is not None and td > ta:
        err(["total_deposits", "total_assets"], "Total deposits exceed total assets", ["volatile_liab_pct", "prime_assets_pct", "market_liab_pct", "cost_of_mgmt_pct_wc", "roa_pct", "op_profit_pct_avg_assets"])
    inv, nslr = g("investments_total"), g("non_slr_investments")
    if inv is not None and nslr is not None and nslr > inv:
        err(["non_slr_investments", "investments_total"], "Non-SLR investments exceed total investments", ["npi_pct_non_slr"])
    npi = g("non_performing_investments")
    if npi is not None and nslr is not None and npi > nslr:
        err(["non_performing_investments", "non_slr_investments"], "Non-performing investments exceed non-SLR investments", ["npi_pct_non_slr"])
    npf, stat, div, oth = g("net_profit"), g("statutory_reserve_transfer"), g("dividend_proposed"), g("other_reserve_transfers")
    if npf is not None and npf > 0:
        if stat is not None and stat < 0.25 * npf - 1:
            warn(["statutory_reserve_transfer", "net_profit"], f"Statutory reserve transfer {stat:,.0f} is below 25% of net profit (Sec. 66) - confirm")
        if None not in (stat, div, oth) and stat + div + oth > npf + 1:
            err(["statutory_reserve_transfer", "dividend_proposed", "other_reserve_transfers", "net_profit"], "Appropriations exceed net profit", ["plough_back_pct", "retained_earnings_pct"])
    return {"errors": errors, "warnings": warnings}

def blocked_metrics(findings: Dict[str, List[dict]]) -> set:
    out = set()
    for e in findings.get("errors", []):
        out.update(e.get("blocks", []))
    return out

def fingerprint(findings: Dict[str, List[dict]]) -> str:
    import hashlib, json
    return hashlib.sha256(json.dumps(findings, sort_keys=True).encode()).hexdigest()[:16]
