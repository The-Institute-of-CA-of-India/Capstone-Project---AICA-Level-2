"""
Consistency checks ("reconsider" flags).

These never change a mark. They point out where a judgement mark sits oddly
against hard numbers or against another judgement, so the auditor can either
revise the mark or document why the facts justify it.
"""
from __future__ import annotations
from typing import Dict, List, Optional
from .ratios import Metric

def _final(decisions: Dict[str, dict], pid: str) -> Optional[float]:
    d = decisions.get(pid) or {}
    return d.get("final")

def _pct_of_max(decisions: Dict[str, dict], pidx: Dict[str, dict], pid: str) -> Optional[float]:
    f = _final(decisions, pid)
    if f is None:
        return None
    mx = float(pidx[pid]["max"])
    return 100.0 * f / mx if mx else None

def _mv(metrics: Dict[str, Metric], key: str) -> Optional[float]:
    m = metrics.get(key)
    return None if m is None else m.value

def run_checks(framework: dict, decisions: Dict[str, dict], metrics: Dict[str, Metric], pidx: Dict[str, dict]) -> List[dict]:
    flags: List[dict] = []

    import hashlib, json as _json
    def flag(severity: str, params: List[str], title: str, detail: str, key: str = ""):
        key = key or ("chk_" + "".join(ch for ch in title.lower() if ch.isalnum() or ch == " ").replace(" ", "_")[:60])
        # fingerprint = the facts behind the flag: the finals of the parameters involved and the detail text (which embeds the metric values)
        basis = {pid: (decisions.get(pid) or {}).get("final") for pid in params}
        fp = hashlib.sha256(_json.dumps({"basis": basis, "detail": detail}, sort_keys=True, default=str).encode()).hexdigest()[:16]
        flags.append({"key": key, "severity": severity, "params": params, "title": title, "detail": detail, "fingerprint": fp})

    net_npa = _mv(metrics, "net_npa_pct"); gross_npa = _mv(metrics, "gross_npa_pct")
    rec = _mv(metrics, "npa_recovery_pct"); cir = _mv(metrics, "cost_income_pct"); nim = _mv(metrics, "nim_pct")
    roa = _mv(metrics, "roa_pct"); cov = _mv(metrics, "provision_adequacy_pct"); liq = _mv(metrics, "liquid_assets_to_stl_pct")
    gap = _mv(metrics, "max_gap_months_without_board_meeting"); att = _mv(metrics, "board_attendance_pct")

    # 1. High NPA vs generous credit-management marks
    credit_mgmt = [p for p in ("A3B1", "A3B2", "A3B5") if _pct_of_max(decisions, pidx, p) is not None]
    if net_npa is not None and net_npa > 8 and credit_mgmt:
        avg = sum(_pct_of_max(decisions, pidx, p) for p in credit_mgmt) / len(credit_mgmt)
        if avg >= 75:
            flag("high", credit_mgmt, "High net NPA but credit management scored well",
                 f"Net NPA is {net_npa:.2f}% yet quality of portfolio / appraisal / early-warning items average {avg:.0f}% of maximum. Record the specific evidence that supports these marks or reconsider.")

    # 2. Provision shortfall vs IRAC compliance mark
    if cov is not None and cov < 100 and (_pct_of_max(decisions, pidx, "A5A") or 0) >= 100:
        flag("high", ["A5A", "A5B"], "Provision shortfall but full marks for IRAC compliance",
             f"Provision held is only {cov:.1f}% of provision required, while 'RBI IRAC instructions followed properly' has full marks.")

    # 3. Low recovery vs special NPA-recovery initiative mark
    if rec is not None and rec < 10 and (_pct_of_max(decisions, pidx, "M1C3") or 0) >= 80:
        flag("medium", ["M1C3", "A2"], "Weak recovery but Board credited with special NPA-recovery initiative",
             f"NPA recovery is {rec:.1f}% of opening NPA; M1C3 has {_final(decisions, 'M1C3'):g}/5. Describe the initiative and why it has not yet shown in recovery.")

    # 4. Poor earnings vs high CEO / senior management marks
    if (roa is not None and roa < 0.2) or (nim is not None and nim < 2.5):
        ceo = [p for p in ("M2C", "M2D", "M2E") if _pct_of_max(decisions, pidx, p) is not None]
        if ceo:
            avg = sum(_pct_of_max(decisions, pidx, p) for p in ceo) / len(ceo)
            if avg >= 90:
                flag("medium", ceo, "Weak earnings but near-full marks for senior management effectiveness",
                     f"ROA {roa if roa is not None else 'n/a'}%, NIM {nim if nim is not None else 'n/a'}%; leadership / integrity / problem-solving items average {avg:.0f}%. Integrity may be high while effectiveness is not - split the reasoning in the rationale.")

    # 5. Cost-income ratio vs cost-of-management / IT marks
    if cir is not None and cir > 75 and (_pct_of_max(decisions, pidx, "M2K") or 0) >= 80:
        flag("low", ["M2K", "E7"], "High cost-income ratio but full marks for use of modern management tools",
             f"Cost-income ratio is {cir:.1f}%. If tools are in place, note why costs remain high (e.g. one-time CBS migration).")

    # 6. Liquidity stock ratio vs flow-approach marks
    if liq is not None and liq < 100 and (_pct_of_max(decisions, pidx, "L2A") or 0) >= 90:
        flag("medium", ["L2A", "L1E"], "Liquid assets below short-term liabilities but maturity mismatches scored as within tolerance",
             f"Liquid assets cover only {liq:.0f}% of short-term liabilities. Attach the structural-liquidity statement that supports the L2A mark.")

    # 7. Board meeting regularity vs governance conduct marks
    if gap is not None and gap >= 2 and (_pct_of_max(decisions, pidx, "M1B1") or 0) >= 80:
        flag("medium", ["M1B1", "O1D"], "Board did not meet for 2+ consecutive months but 'conduct of the Board' scored high",
             f"Longest gap without a Board meeting: {gap:.0f} months.")
    if att is not None and att < 60 and (_pct_of_max(decisions, pidx, "M1A2") or 0) >= 80:
        flag("low", ["M1A2", "O1G"], "Low Board attendance but high cohesiveness mark", f"Average attendance {att:.0f}%.")

    # 8. Compliance mark vs pending rectification (needs auditor input; we check the evidence field)
    d = decisions.get("S2A") or {}
    if (d.get("final") or 0) >= 4 and not (d.get("evidence_ref") or "").strip():
        flag("low", ["S2A"], "Compliance effectiveness scored 4+/5 without an evidence reference",
             "Cite the compliance report / Sec. 82 rectification report and the count of pending observations.")

    # 8b. Computed proposals not yet acknowledged
    prop = [pid for pid, dd in decisions.items() if dd.get("status") == "proposed" and pid in pidx]
    if prop:
        flag("low", prop, f"{len(prop)} computed proposal(s) not yet acknowledged by the auditor",
             "Open Tier 1 and accept (or override with a reason) each proposal; a proposal is provisional until acknowledged.", key="chk_unacknowledged_proposals")

    # 9. Judgement marks without rationale
    missing = [pid for pid, p in pidx.items() if p["tier"] == "judgement" and (decisions.get(pid) or {}).get("final") is not None
               and not ((decisions.get(pid) or {}).get("rationale") or "").strip()]
    if missing:
        flag("high", missing, f"{len(missing)} judgement mark(s) recorded without a written rationale",
             "Every Tier-3 mark must carry the auditor's reasoning before the classification is finalised.")

    # 10. Overrides of computed marks without rationale
    ov = [pid for pid, dd in decisions.items() if dd.get("status") == "overridden" and not (dd.get("rationale") or "").strip() and pid in pidx]
    if ov:
        flag("medium", ov, f"{len(ov)} computed proposal(s) overridden without a reason", "State why the computed band does not reflect the position (e.g. one-off item, data correction).")

    # 11. Uniformly maximal judgement marks
    j = [pid for pid, p in pidx.items() if p["tier"] == "judgement" and (decisions.get(pid) or {}).get("final") is not None]
    if len(j) >= 20:
        full = sum(1 for pid in j if abs(float(decisions[pid]["final"]) - float(pidx[pid]["max"])) < 1e-9)
        if full / len(j) >= 0.9:
            flag("medium", [], "90%+ of judgement items at full marks",
                 f"{full} of {len(j)} judgement items are at maximum. A reviewer will expect differentiated marking supported by observations in the audit report.")
    # 12. Component-level: strong management vs weak earnings
    comp_tot = {}
    for comp in framework["components"]:
        tot = 0.0
        for grp in comp["groups"]:
            for p in grp["parameters"]:
                f = _final(decisions, p["id"])
                tot += f or 0.0
        comp_tot[comp["code"]] = tot
    if comp_tot.get("E", 100) < 50 and comp_tot.get("M", 0) >= 70:
        flag("medium", ["E", "M"], "Management scored 70+ while Earning Appraisal is below 50",
             f"Management {comp_tot['M']:.1f}/100 against Earnings {comp_tot['E']:.1f}/100. A reviewer will ask how management quality is reconciled with weak earnings; state the structural reasons (NIM compression, one-time costs, provisioning) in the Basis of Classification.")

    order = {"high": 0, "medium": 1, "low": 2}
    flags.sort(key=lambda f: order[f["severity"]])
    return flags
