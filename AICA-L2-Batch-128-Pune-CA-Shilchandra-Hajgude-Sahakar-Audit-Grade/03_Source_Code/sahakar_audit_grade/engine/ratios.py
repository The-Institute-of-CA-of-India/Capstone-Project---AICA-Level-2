"""
Tier-1 metric computation. Every metric returns a Metric with the value AND
the working (formula, numerator, denominator) so the auditor can trace it on
the Basis-of-Classification annexure.

Audit rule (strict): a metric is None whenever ANY input it depends on is not
provided, or when a financial-relationship validation error blocks it. Nothing
is silently defaulted to zero; averages and growth rates need both years.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, Optional, List, Set
from .inputs import get
from .regulatory import applicable_mrl, parse_date
from .validation import validate_relationships, blocked_metrics, normalise_inputs

@dataclass
class Metric:
    key: str
    label: str
    value: Optional[float]
    unit: str = "pct"
    formula: str = ""
    working: Dict[str, Optional[float]] = field(default_factory=dict)
    note: str = ""

    def as_dict(self):
        return {"key": self.key, "label": self.label, "value": self.value, "unit": self.unit,
                "formula": self.formula, "working": self.working, "note": self.note}

MISSING = "One or more inputs not provided - pending (enter 0 only when verified nil)."

def _pct(n: Optional[float], d: Optional[float]) -> Optional[float]:
    if n is None or d is None or d == 0:
        return None
    return round(100.0 * n / d, 4)

def _avg(a: Optional[float], b: Optional[float]) -> Optional[float]:
    """Average of two year-end balances; None unless BOTH are provided."""
    if a is None or b is None:
        return None
    return (a + b) / 2.0

def _growth(cy: Optional[float], py: Optional[float]) -> Optional[float]:
    if cy is None or py is None or py == 0:
        return None
    return round(100.0 * (cy - py) / py, 4)

def _sum(*xs: Optional[float]) -> Optional[float]:
    """Strict sum: None if any term is None."""
    if any(x is None for x in xs):
        return None
    return float(sum(xs))

def compute_metrics(inp: Dict[str, dict], as_on: str = "") -> Dict[str, Metric]:
    findings = validate_relationships(inp)          # includes type / finiteness / count errors
    inp, _ = normalise_inputs(inp)                  # calculations run only on the normalised copy (invalid -> None)
    g = lambda k, y="CY": get(inp, k, y)
    m: Dict[str, Metric] = {}
    blocked: Set[str] = blocked_metrics(findings)
    block_all = "all" in blocked

    def put(mt: Metric) -> None:
        if block_all or mt.key in blocked:
            mt.value = None
            mt.note = (mt.note + " " if mt.note else "") + "Suppressed: a financial-relationship validation error involves this metric's inputs."
        m[mt.key] = mt

    # ---------------- Regulatory position
    crar = g("crar_pct")
    tier = g("ucb_tier")   # already validated: int 1-4 or None
    reg = applicable_mrl(tier, as_on)
    statutory_mrl = reg["mrl_pct"] if reg else None
    stat_src = (f"RBI schedule: Tier {tier}, {reg['mrl_pct']:g}% effective {reg['effective_from']}" if reg
                else ("Not determined - enter the bank's RBI tier" if tier is None else "Not determined - balance-sheet date missing or invalid (dd-mm-yyyy)"))
    m["statutory_mrl_pct"] = Metric("statutory_mrl_pct", "Statutory minimum CRAR % (RBI)", statutory_mrl, "pct", stat_src, {"Tier": tier, "As on": as_on})
    override = g("mrl_override_pct")
    reason = str(g("mrl_override_reason") or "").strip(); ref = str(g("mrl_override_reference") or "").strip()
    if override not in (None, "") and reason and ref:
        mrl, mrl_src = float(override), f"CAMELSC scoring benchmark overridden to {float(override):g}% - reason: {reason}; reference: {ref}"
    elif override not in (None, ""):
        mrl, mrl_src = None, "Override entered without reason and regulatory reference - C1 cannot be scored until both are recorded"
    else:
        mrl, mrl_src = statutory_mrl, stat_src
    m["mrl_pct"] = Metric("mrl_pct", "Minimum CRAR % used for the C1 band", mrl, "pct", mrl_src, {"Statutory MRL": statutory_mrl, "Override": override})
    m["crar_pct_raw"] = Metric("crar_pct_raw", "CRAR % (as entered)", crar, "pct", "As per CRAR statement")
    put(Metric("crar_pct", "CRAR %", crar if (mrl is not None and crar is not None) else None, "pct", "As per CRAR statement; banded against the C1 benchmark",
               {"CRAR %": crar, "Benchmark %": mrl}, "" if (mrl is not None and crar is not None) else "Benchmark or CRAR not determined - C1 pending."))
    m["crar_excess_pp"] = Metric("crar_excess_pp", "CRAR excess over statutory minimum (pp)", None if crar is None or statutory_mrl is None else round(crar - statutory_mrl, 4), "pp")

    t1, t2 = g("tier1_capital"), g("tier2_capital")
    if t1 is None or t2 is None:
        ratio, rnote = None, "Tier I or Tier II not provided - pending (enter 0 if Tier II is verified nil)."
    elif t2 == 0:
        ratio, rnote = float("inf"), "Tier II verified nil -> ratio treated as infinite (best band)."
    else:
        ratio, rnote = round(t1 / t2, 4), ""
    put(Metric("tier1_to_tier2", "Tier I : Tier II", ratio, "x", "Tier I capital / Tier II capital", {"Tier I": t1, "Tier II": t2}, rnote))

    gp, rwa = g("general_provision_standard_assets"), g("risk_weighted_assets")
    put(Metric("general_provision_pct_rwa", "General provision % of RWA", _pct(gp, rwa), "pct", "General provision on standard assets / RWA x 100", {"General provision": gp, "RWA": rwa}))

    npf, stat, other = g("net_profit"), g("statutory_reserve_transfer"), g("other_reserve_transfers")
    balance = None if (npf is None or stat is None) else npf - stat
    put(Metric("plough_back_pct", "% of balance net profit ploughed back to reserves", _pct(other, balance), "pct",
               "Transfers to other reserves / (Net profit - statutory reserve transfer) x 100",
               {"Other reserve transfers": other, "Net profit": npf, "Statutory reserve": stat, "Balance net profit": balance},
               "" if None not in (other, npf, stat) else MISSING))

    cap_cy = _sum(t1, t2)
    t1p, t2p = g("tier1_capital", "PY"), g("tier2_capital", "PY")
    cap_py = _sum(t1p, t2p)
    g_cap, g_rwa = _growth(cap_cy, cap_py), _growth(rwa, g("risk_weighted_assets", "PY"))
    diff = None if g_cap is None or g_rwa is None else round(g_cap - g_rwa, 4)
    put(Metric("capital_growth_minus_rwa_growth_pp", "Capital-funds growth minus RWA growth (pp)", diff, "pp",
               "Growth % in (Tier I + Tier II) minus growth % in RWA",
               {"Capital funds CY": cap_cy, "Capital funds PY": cap_py, "Growth capital %": g_cap, "RWA CY": rwa, "RWA PY": g("risk_weighted_assets", "PY"), "Growth RWA %": g_rwa},
               "" if diff is not None else "Needs Tier I, Tier II and RWA for both years."))

    of, ero = g("owned_funds"), g("now_erosion")
    put(Metric("now_impairment_pct", "Impairment in net owned funds %", None if ero is None else _pct(ero, of), "pct", "Erosion / owned funds x 100",
               {"Erosion": ero, "Owned funds": of}, "" if ero is not None else "Erosion not provided - pending (enter 0 only when verified nil)."))

    # ---------------- Asset quality (RBI net NPA definition)
    gnpa, prov, gadv = g("gross_npa"), g("npa_provision_held"), g("gross_advances")
    oir, claims, partpay = g("interest_suspense_oir"), g("dicgc_claims_pending"), g("part_payments_suspense")
    deductions = _sum(prov, oir, claims, partpay)
    net_npa = None if gnpa is None or deductions is None else gnpa - deductions
    net_adv = None if gadv is None or deductions is None else gadv - deductions
    put(Metric("net_npa_pct", "Net NPA / Net advances %", _pct(net_npa, net_adv), "pct",
               "(Gross NPA - [provisions + interest suspense/OIR + DICGC/ECGC claims pending + part payments in suspense]) / (Gross advances - same deductions) x 100",
               {"Gross NPA": gnpa, "Provisions held": prov, "Interest suspense / OIR": oir, "DICGC/ECGC claims pending": claims, "Part payments in suspense": partpay,
                "Total deductions": deductions, "Net NPA": net_npa, "Gross advances": gadv, "Net advances": net_adv},
               "" if deductions is not None else "One or more RBI deduction items not provided - pending (enter 0 when verified nil)."))
    put(Metric("gross_npa_pct", "Gross NPA %", _pct(gnpa, gadv), "pct", "Gross NPA / Gross advances x 100", {"Gross NPA": gnpa, "Gross advances": gadv}))

    rec, open_npa = g("npa_recovered_during_year"), g("gross_npa", "PY")
    put(Metric("npa_recovery_pct", "NPA recovery % of opening NPA", _pct(rec, open_npa), "pct",
               "Recovery + up-gradation (incl. interest) / Gross NPA at beginning of year x 100", {"Recovered / upgraded": rec, "Opening gross NPA": open_npa}))

    npi, nslr = g("non_performing_investments"), g("non_slr_investments")
    if npi is None or nslr is None:
        npi_v, npi_note = None, MISSING
    elif nslr == 0:
        npi_v, npi_note = 0.0, "No non-SLR investments -> NPI ratio nil."
    else:
        npi_v, npi_note = _pct(npi, nslr), ""
    put(Metric("npi_pct_non_slr", "NPI % of non-SLR investments", npi_v, "pct", "Non-performing investments / Non-SLR investments x 100", {"NPI": npi, "Non-SLR investments": nslr}, npi_note))

    req = g("npa_provision_required")
    if req is None or prov is None:
        adequacy, anote = None, "Provision required / held not provided - pending."
    elif req == 0:
        adequacy, anote = 100.0, "Provision required verified nil."
    else:
        adequacy, anote = _pct(prov, req), ""
    put(Metric("provision_adequacy_pct", "Provision Adequacy Ratio (held % of required)", adequacy, "pct",
               "Provision held / provision required (IRAC) x 100 - distinct from Provision Coverage Ratio", {"Provision held": prov, "Provision required": req}, anote))
    m["provision_coverage_ratio_pct"] = Metric("provision_coverage_ratio_pct", "Provision Coverage Ratio (provisions % of gross NPA)", _pct(prov, gnpa), "pct",
                                               "Provisions held / Gross NPA x 100 (information only)", {"Provisions held": prov, "Gross NPA": gnpa})

    # ---------------- Earnings
    ta_cy, ta_py = g("total_assets"), g("total_assets", "PY")
    avg_ta = _avg(ta_cy, ta_py)
    put(Metric("roa_pct", "Return on average total assets %", _pct(npf, avg_ta), "pct", "Net profit / average total assets x 100",
               {"Net profit": npf, "Total assets CY": ta_cy, "Total assets PY": ta_py, "Average": avg_ta}, "" if avg_ta is not None else "Both years' total assets needed."))

    ea_cy = _sum(g("gross_advances"), g("investments_total"), g("balances_with_banks"))
    ea_py = _sum(g("gross_advances", "PY"), g("investments_total", "PY"), g("balances_with_banks", "PY"))
    avg_ea = _avg(ea_cy, ea_py)
    put(Metric("roea_pct", "Return on average earning assets %", _pct(npf, avg_ea), "pct", "Net profit / average (advances + investments + bank balances) x 100",
               {"Net profit": npf, "Earning assets CY": ea_cy, "Earning assets PY": ea_py, "Average": avg_ea}, "" if avg_ea is not None else "Both years' advances, investments and bank balances needed."))

    avg_of = _avg(of, g("owned_funds", "PY"))
    put(Metric("roof_pct", "Return on average owned funds %", _pct(npf, avg_of), "pct", "Net profit / average owned funds x 100",
               {"Net profit": npf, "Owned funds CY": of, "Owned funds PY": g("owned_funds", "PY"), "Average": avg_of}, "" if avg_of is not None else "Both years' owned funds needed."))

    ii, ie = g("interest_income"), g("interest_expense")
    nii = None if ii is None or ie is None else ii - ie
    put(Metric("nim_pct", "Net interest margin %", _pct(nii, avg_ea), "pct", "(Interest income - interest expended) / average earning assets x 100",
               {"Interest income": ii, "Interest expended": ie, "NII": nii, "Average earning assets": avg_ea}))

    nii_inc, opex, dep = g("non_interest_income"), g("operating_expenses"), g("depreciation")
    non_int_exp = _sum(opex, dep)
    put(Metric("non_int_income_to_non_int_exp_pct", "Non-interest income % of non-interest expenses", _pct(nii_inc, non_int_exp), "pct",
               "Non-interest income / (operating expenses + depreciation) x 100", {"Non-interest income": nii_inc, "Operating expenses": opex, "Depreciation": dep}))

    div = g("dividend_proposed")
    retained = None if (npf is None or div is None) else npf - div
    put(Metric("retained_earnings_pct", "Retained earnings % of net profit", _pct(retained, npf), "pct", "(Net profit - dividend) / net profit x 100",
               {"Net profit": npf, "Dividend": div, "Retained": retained}, "" if retained is not None else MISSING))

    op_profit = None if None in (nii, nii_inc, opex, dep) else nii + nii_inc - opex - dep
    put(Metric("op_profit_pct_avg_assets", "Operating profit % of average total assets", _pct(op_profit, avg_ta), "pct",
               "(NII + non-interest income - operating expenses - depreciation) / average total assets x 100", {"Operating profit": op_profit, "Average total assets": avg_ta}))

    total_op_income = None if nii is None or nii_inc is None else nii + nii_inc
    put(Metric("cost_income_pct", "Cost-income ratio %", _pct(non_int_exp, total_op_income), "pct",
               "(Operating expenses + depreciation) / (NII + non-interest income) x 100", {"Operating expenses + depreciation": non_int_exp, "NII": nii, "Non-interest income": nii_inc}))

    # ---------------- Liquidity
    td, npd = g("total_deposits"), g("non_primary_deposits")
    primary = None if (td is None or npd is None) else td - npd
    put(Metric("primary_deposit_pct", "Primary deposits % of total deposits", _pct(primary, td), "pct",
               "(Total deposits - deposits of societies/firms/business) / total deposits x 100", {"Total deposits": td, "Non-primary deposits": npd, "Primary deposits": primary}))
    put(Metric("net_loans_to_primary_deposits_pct", "Net loans % of primary deposits", _pct(net_adv, primary), "pct",
               "(Gross advances - RBI deductions) / primary deposits x 100", {"Net advances": net_adv, "Primary deposits": primary}))
    put(Metric("time_deposit_pct", "Time deposits % of total deposits", _pct(g("time_deposits"), td), "pct", "Time deposits / total deposits x 100",
               {"Time deposits": g("time_deposits"), "Total deposits": td}))
    put(Metric("volatile_liab_pct", "Borrowings % of total assets", _pct(g("borrowings"), ta_cy), "pct", "Borrowings / total assets x 100",
               {"Borrowings": g("borrowings"), "Total assets": ta_cy}))

    liquid = _sum(g("cash_in_hand"), g("bank_current_balances"), g("money_at_call"), g("interbank_placements_30d"), g("liquid_securities"), g("investments_maturing_30d"))
    sav = g("savings_deposits")
    stl = _sum(g("current_deposits"), None if sav is None else 0.25 * sav, g("deposits_maturing_30d"), g("borrowings_maturing_30d"))
    put(Metric("liquid_assets_to_stl_pct", "Liquid assets % of short-term liabilities", _pct(liquid, stl), "pct",
               "(Cash + bank CA balances + call money + inter-bank placements<=30d + HFT/AFS securities + investments<=30d) / (Current deposits + 25% savings + deposits<=30d + borrowings<=30d) x 100",
               {"Liquid assets": liquid, "Short-term liabilities": stl, "Current deposits": g("current_deposits"), "25% of savings": None if sav is None else 0.25 * sav,
                "Deposits maturing <=30d": g("deposits_maturing_30d")}, "" if (liquid is not None and stl is not None) else MISSING))
    prime = _sum(g("cash_in_hand"), g("bank_current_balances"), g("money_at_call"), g("interbank_placements_30d"), g("liquid_securities"))
    put(Metric("prime_assets_pct", "Prime assets % of total assets", _pct(prime, ta_cy), "pct",
               "(Cash + bank CA balances + call money + inter-bank placements<=30d + liquid securities) / total assets x 100", {"Prime assets": prime, "Total assets": ta_cy}))
    put(Metric("market_liab_pct", "Market liabilities % of total assets", _pct(g("money_market_liabilities"), ta_cy), "pct",
               "Money-market deposit liabilities / total assets x 100", {"Money-market liabilities": g("money_market_liabilities"), "Total assets": ta_cy}))

    # ---------------- Co-operation
    dt, dtr = g("directors_total"), g("directors_trained")
    put(Metric("directors_trained_pct", "% of directors trained", _pct(dtr, dt), "pct", "Directors trained / total directors x 100", {"Trained": dtr, "Total": dt}))
    put(Metric("expert_directors_count", "Expert directors", g("expert_directors"), "count"))

    months = g("board_meetings_by_month")
    gap = None
    if months not in (None, ""):
        try:
            counts = [int(float(x)) for x in str(months).replace(";", ",").split(",") if str(x).strip() != ""]
            if len(counts) != 12 or any(c < 0 for c in counts):
                raise ValueError
            run = best = 0
            for c in counts:
                run = run + 1 if c == 0 else 0
                best = max(best, run)
            gap = best
            m["board_meetings_total"] = Metric("board_meetings_total", "Board meetings held in the year", sum(counts), "count")
        except ValueError:
            gap = None
    put(Metric("max_gap_months_without_board_meeting", "Longest run of months without a Board meeting", gap, "months", "Derived from 12 month-wise meeting counts",
               {"Month-wise counts": months}, "" if gap is not None else "Enter exactly 12 non-negative monthly counts (Apr..Mar)."))
    put(Metric("board_attendance_pct", "Average Board attendance %", g("board_attendance_pct"), "pct"))

    bt, bc = g("branches_total"), g("branches_computerised")
    if bt is None or bc is None:
        comp_v, comp_note = None, MISSING
    elif bt == 0:
        comp_v, comp_note = 100.0, "No branches - HO only; treated as fully computerised only if HO is computerised (confirm)."
    else:
        comp_v, comp_note = _pct(bc, bt), ""
    put(Metric("branches_computerised_pct", "% branches computerised", comp_v, "pct", "Computerised branches / total branches x 100", {"Computerised": bc, "Total": bt}, comp_note))

    put(Metric("cost_of_mgmt_pct_wc", "Cost of management % of working capital", _pct(opex, ta_cy), "pct",
               "Operating expenses (excl. interest, provisions, depreciation) / working capital (total assets) x 100", {"Cost of management": opex, "Working capital": ta_cy}))

    st, strn = g("staff_total"), g("staff_trained")
    shortfall = None; tr_note = ""
    if None in (st, strn, dt, dtr):
        tr_note = "Director and staff training counts needed to test the 15-mark deduction - pending."
    else:
        pool = st + dt; trained = strn + dtr
        shortfall = 1.0 if pool and ((pool - trained) / pool) >= (1.0 / 3.0) else 0.0
        tr_note = f"{pool - trained:.0f} of {pool:.0f} directors, officers and employees not trained ({(pool - trained) / pool:.0%})." if pool else "No directors or staff recorded."
    put(Metric("staff_training_shortfall", "1/3rd or more of directors, officers and employees not trained (1 = deduction applies)", shortfall, "flag",
               "(directors + staff not trained) / (directors + staff) >= 1/3 -> deduct 15 marks (marksheet note I-B)",
               {"Directors trained": dtr, "Directors": dt, "Staff trained": strn, "Staff": st}, tr_note))
    npy = g("net_profit", "PY")
    m["consecutive_loss_years"] = Metric("consecutive_loss_years", "Consecutive loss years (CY, PY)", None if npf is None or npy is None else (2 if npf < 0 and npy < 0 else (1 if npf < 0 else 0)), "count")
    m["_validation"] = Metric("_validation", "Validation findings", float(len(findings["errors"])), "count", "", {"errors": len(findings["errors"]), "warnings": len(findings["warnings"])})
    return m
