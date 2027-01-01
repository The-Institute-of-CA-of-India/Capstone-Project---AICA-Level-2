"""Complete tax computation engine for Old and New Regimes with marginal relief."""

from __future__ import annotations

from typing import List, Tuple

from core.deductions import compute_deductions
from core.formatters import calculate_age_on_date, round_to_10
from core.income_heads import (
    compute_business,
    compute_capital_gains,
    compute_house_property,
    compute_other_sources,
    compute_salary,
)
from core.models import TaxCase
from core.tax_rules import (
    CESS_RATE,
    MAX_SURCHARGE_SPECIAL_RATE,
    NEW_REGIME_SLABS,
    RATE_LTCG_112A,
    RATE_LTCG_112_NO_INDEX,
    RATE_LTCG_112_WITH_INDEX,
    RATE_STCG_111A,
    REBATE_NEW_MAX,
    REBATE_NEW_THRESHOLD,
    REBATE_OLD_MAX,
    REBATE_OLD_THRESHOLD,
    SURCHARGE_NEW_TIERS,
    SURCHARGE_OLD_TIERS,
    cite,
    get_old_regime_slabs,
    get_period_metadata,
)


def _compute_slab_tax(income: float, slabs: List[Tuple[float | None, float]]) -> Tuple[float, List[dict]]:
    """Compute progressive slab tax and return row-by-row breakdown."""
    remaining = max(0.0, income)
    prev_limit = 0.0
    total_tax = 0.0
    breakdown: List[dict] = []

    for upper, rate in slabs:
        if upper is None:
            band_income = remaining
            band_label = f"Above ₹{prev_limit:,.0f}"
        else:
            width = upper - prev_limit
            band_income = min(remaining, width)
            band_label = f"₹{prev_limit:,.0f} – ₹{upper:,.0f}" if prev_limit == 0 else f"₹{prev_limit + 1:,.0f} – ₹{upper:,.0f}"

        band_tax = round(band_income * rate, 2)
        total_tax += band_tax
        breakdown.append(
            {
                "slab": band_label,
                "rate_pct": rate * 100,
                "taxable_amount": band_income,
                "tax": band_tax,
            }
        )
        remaining = max(0.0, remaining - band_income)
        if upper is not None:
            prev_limit = upper
        if remaining <= 0 and upper is None:
            break

    return round(total_tax, 2), breakdown


def _compute_surcharge_with_marginal_relief(
    total_income: float,
    normal_tax: float,
    dividend_tax_portion: float,
    special_cg_tax: float,
    regime: str,
    slabs: List[Tuple[float | None, float]],
) -> dict:
    """Compute surcharge with 15% cap on special-rate CG/dividends and marginal relief."""
    tiers = SURCHARGE_NEW_TIERS if regime == "New" else SURCHARGE_OLD_TIERS
    base_tax_total = normal_tax + special_cg_tax
    if total_income <= 5_000_000 or base_tax_total <= 0:
        return {
            "rate_pct": 0.0,
            "surcharge_raw": 0.0,
            "marginal_relief": 0.0,
            "surcharge_final": 0.0,
            "note": "Not applicable (Total Income ≤ ₹50,00,000).",
        }

    # Determine applicable tier rate on non-special income & threshold below
    applicable_rate = 0.0
    threshold = 0.0
    prev_rate = 0.0
    for thr, r in tiers:
        if total_income > thr:
            prev_rate = applicable_rate
            applicable_rate = r
            threshold = thr

    special_capped_tax = special_cg_tax + dividend_tax_portion
    other_normal_tax = max(0.0, normal_tax - dividend_tax_portion)

    capped_rate = min(applicable_rate, MAX_SURCHARGE_SPECIAL_RATE)
    surcharge_raw = round(other_normal_tax * applicable_rate + special_capped_tax * capped_rate, 2)

    # Marginal relief check: tax + surcharge at total_income <= (tax + surcharge at threshold) + (total_income - threshold)
    # Approximate threshold tax proportionally preserving special income cap conservatism
    tax_at_thr_normal, _ = _compute_slab_tax(min(threshold, total_income), slabs)
    if prev_rate > 0:
        surcharge_at_thr = tax_at_thr_normal * prev_rate
    else:
        surcharge_at_thr = 0.0
    # More accurate benchmark for marginal relief
    excess_income = total_income - threshold
    if special_cg_tax > 0:
        # Approximate tax + surcharge at threshold preserving normal vs special mix
        est_tax_at_thr = tax_at_thr_normal * (other_normal_tax / max(1.0, normal_tax)) if normal_tax > 0 else 0.0
        total_at_thr = est_tax_at_thr + (est_tax_at_thr * prev_rate)
    else:
        total_at_thr = tax_at_thr_normal + surcharge_at_thr

    total_with_surcharge = base_tax_total + surcharge_raw
    max_allowed_total = total_at_thr + excess_income
    marginal_relief = 0.0
    if surcharge_raw > 0 and special_cg_tax == 0 and total_with_surcharge > max_allowed_total:
        marginal_relief = round(total_with_surcharge - max_allowed_total, 2)
        surcharge_final = max(0.0, round(surcharge_raw - marginal_relief, 2))
    else:
        extra_surcharge = surcharge_raw - (base_tax_total * prev_rate)
        if special_cg_tax > 0 and extra_surcharge > excess_income:
            marginal_relief = round(extra_surcharge - excess_income, 2)
            surcharge_final = max(0.0, round(surcharge_raw - marginal_relief, 2))
        else:
            surcharge_final = surcharge_raw

    note = f"{applicable_rate * 100:.0f}% on normal income"
    if special_capped_tax > 0 and applicable_rate > MAX_SURCHARGE_SPECIAL_RATE:
        note += f"; capped at 15% on dividend / Sec. 111A / 112 / 112A"
    if marginal_relief > 0:
        note += f" (Marginal relief ₹{marginal_relief:,.0f} applied)"

    return {
        "rate_pct": applicable_rate * 100,
        "surcharge_raw": surcharge_raw,
        "marginal_relief": marginal_relief,
        "surcharge_final": surcharge_final,
        "note": note,
    }


def compute_regime(case: TaxCase, regime: str) -> dict:
    """Run complete tax computation for a single regime ('Old' or 'New')."""
    profile = case.profile
    meta = get_period_metadata(profile.tax_period)
    age = calculate_age_on_date(profile.dob, meta["age_as_on"]) if profile.dob else 0
    is_res_ind = profile.category == "Individual" and profile.residential_status == "Resident"
    is_res_ind_huf = profile.category in ("Individual", "HUF") and profile.residential_status == "Resident"

    # 1. Five Heads of Income
    sal = compute_salary(case.salary, regime, profile.tax_period)
    hp = compute_house_property(case.properties, regime, profile.tax_period)
    biz = compute_business(case.business, profile.tax_period)
    cg = compute_capital_gains(case.capital_gains, profile, profile.tax_period)
    os_res = compute_other_sources(case.other_sources, regime, profile.tax_period)

    # Normal-rate income (before deductions)
    normal_gti_raw = (
        sal["taxable_salary"]
        + hp["taxable_hp_income"]
        + biz["taxable_business_income"]
        + cg["normal_stcg"]
        + os_res["total_other_sources"]
    )
    normal_gti = max(0.0, normal_gti_raw)
    special_cg_gti = cg["special_rate_cg_total"]
    gross_total_income = normal_gti + special_cg_gti

    # 2. Deductions (against normal GTI only)
    ded = compute_deductions(
        case.deductions,
        profile,
        age,
        sal["salary_for_nps"],
        case.other_sources,
        normal_gti,
        regime,
    )

    normal_taxable_income = max(0.0, normal_gti - ded["total_allowed"])
    total_taxable_raw = normal_taxable_income + special_cg_gti
    total_taxable_income = round_to_10(total_taxable_raw)

    # 3. Slabs & Unexhausted Basic Exemption Shift for Resident Individual/HUF
    if regime == "New":
        slabs = NEW_REGIME_SLABS
        basic_exemption = 400_000.0
    else:
        slabs, basic_exemption = get_old_regime_slabs(age, profile.category, profile.residential_status)

    unexhausted_basic = max(0.0, basic_exemption - normal_taxable_income) if is_res_ind_huf else 0.0

    # Shift unexhausted basic exemption to special-rate CG (order: 20% 111A -> 20% 112 idx -> 12.5% 112 -> 12.5% 112A)
    rem_shift = unexhausted_basic
    stcg_111a_after_shift = max(0.0, cg["stcg_111a"] - rem_shift)
    rem_shift = max(0.0, rem_shift - cg["stcg_111a"])

    ltcg_112_idx_after_shift = max(0.0, cg["ltcg_112_idx20"] - rem_shift)
    rem_shift = max(0.0, rem_shift - cg["ltcg_112_idx20"])

    ltcg_112_std_after_shift = max(0.0, cg["ltcg_112_std"] - rem_shift)
    rem_shift = max(0.0, rem_shift - cg["ltcg_112_std"])

    # Note: 112A exemption ₹1.25L applies on gross 112A; basic exemption shift applies to remaining taxable 112A
    ltcg_112a_taxable_after_shift = max(0.0, cg["ltcg_112a_taxable"] - rem_shift)

    # 4. Normal-rate Tax
    normal_tax, slab_breakdown = _compute_slab_tax(normal_taxable_income, slabs)

    # 5. Special-rate Capital Gains Tax
    tax_111a = round(stcg_111a_after_shift * RATE_STCG_111A, 2)
    tax_112_idx = round(ltcg_112_idx_after_shift * RATE_LTCG_112_WITH_INDEX, 2)
    tax_112_std = round(ltcg_112_std_after_shift * RATE_LTCG_112_NO_INDEX, 2)
    tax_112a = round(ltcg_112a_taxable_after_shift * RATE_LTCG_112A, 2)
    special_cg_tax = round(tax_111a + tax_112_idx + tax_112_std + tax_112a, 2)

    total_tax_before_rebate = round(normal_tax + special_cg_tax, 2)

    # 6. Rebate u/s 87A (1961 Act) / Sec 156 (2025 Act) — Resident Individuals ONLY; NOT on special-rate CG
    rebate_amount = 0.0
    rebate_marginal_relief = 0.0
    rebate_note = "Not eligible"

    if is_res_ind:
        if regime == "New":
            if normal_taxable_income <= REBATE_NEW_THRESHOLD:
                rebate_amount = min(normal_tax, REBATE_NEW_MAX)
                rebate_note = f"Full rebate on normal income ≤ ₹12,00,000 ({cite('rebate', profile.tax_period)})."
            else:
                excess = normal_taxable_income - REBATE_NEW_THRESHOLD
                if normal_tax > excess:
                    rebate_marginal_relief = round(normal_tax - excess, 2)
                    rebate_amount = rebate_marginal_relief
                    rebate_note = f"Marginal relief applied: normal tax capped at excess above ₹12L (₹{excess:,.0f})."
                else:
                    rebate_note = "Normal taxable income exceeds marginal relief phase-out (~₹12,70,588)."
            if special_cg_tax > 0:
                rebate_note += " Special-rate CG tax is excluded from rebate."
        else:
            if total_taxable_income <= REBATE_OLD_THRESHOLD:
                # In Old Regime, rebate applies on normal tax + 111A + 112 (NOT 112A)
                eligible_tax_for_rebate = normal_tax + tax_111a + tax_112_std + tax_112_idx
                rebate_amount = min(eligible_tax_for_rebate, REBATE_OLD_MAX)
                rebate_note = f"Old Regime rebate up to ₹12,500 (total income ≤ ₹5,00,000)."
            else:
                rebate_note = "Total income exceeds ₹5,00,000."
    else:
        rebate_note = "Rebate available only to Resident Individuals."

    # Deduct rebate from normal tax first, then (Old Regime only) remaining eligible special tax
    tax_after_rebate = max(0.0, round(total_tax_before_rebate - rebate_amount, 2))
    normal_tax_after_rebate = max(0.0, round(normal_tax - rebate_amount, 2))
    rem_rebate_on_special = max(0.0, rebate_amount - normal_tax)
    special_tax_after_rebate = max(0.0, round(special_cg_tax - rem_rebate_on_special, 2))

    # Proportional dividend tax portion (for 15% surcharge cap)
    dividend_share_ratio = (
        min(1.0, os_res["dividend_income"] / max(1.0, normal_taxable_income))
        if normal_taxable_income > 0
        else 0.0
    )
    dividend_tax_portion = round(normal_tax_after_rebate * dividend_share_ratio, 2)

    # 7. Surcharge & Marginal Relief
    surcharge_info = _compute_surcharge_with_marginal_relief(
        total_taxable_income,
        normal_tax_after_rebate,
        dividend_tax_portion,
        special_tax_after_rebate,
        regime,
        slabs,
    )
    surcharge = surcharge_info["surcharge_final"]

    # 8. Health & Education Cess (4%)
    cess = round((tax_after_rebate + surcharge) * CESS_RATE, 2)
    total_tax_raw = tax_after_rebate + surcharge + cess
    total_tax_liability = round_to_10(total_tax_raw)

    # 9. Credits (TDS / TCS)
    tds = max(0.0, case.credits.tds)
    tcs = max(0.0, case.credits.tcs)
    net_tax_after_tds_tcs = total_tax_liability - tds - tcs

    warnings: List[str] = []
    warnings.extend(sal["warnings"])
    warnings.extend(hp["warnings"])
    warnings.extend(biz["warnings"])
    warnings.extend(cg["warnings"])
    if ded["cap_warning"]:
        warnings.append(ded["cap_warning"])

    return {
        "regime": regime,
        "tax_period": profile.tax_period,
        "age": age,
        "basic_exemption": basic_exemption,
        "salary": sal,
        "house_property": hp,
        "business": biz,
        "capital_gains": cg,
        "other_sources": os_res,
        "deductions": ded,
        "heads_summary": {
            "Salary": sal["taxable_salary"],
            "House Property": hp["taxable_hp_income"],
            "Business / Profession": biz["taxable_business_income"],
            "Capital Gains": cg["total_capital_gains_gti"],
            "Other Sources": os_res["total_other_sources"],
        },
        "total_exemptions": sal["total_exemptions"] + os_res["family_pension_deduction"],
        "normal_gti": normal_gti,
        "special_cg_gti": special_cg_gti,
        "gross_total_income": gross_total_income,
        "total_deductions": ded["total_allowed"],
        "normal_taxable_income": normal_taxable_income,
        "total_taxable_income": total_taxable_income,
        "unexhausted_basic_shift": unexhausted_basic,
        "slab_breakdown": slab_breakdown,
        "normal_tax": normal_tax,
        "special_cg_breakdown": [
            {"label": f"STCG Equity ({cite('stcg_equity', profile.tax_period)})", "amount": stcg_111a_after_shift, "rate": "20%", "tax": tax_111a},
            {"label": f"LTCG Equity > ₹1.25L ({cite('ltcg_equity', profile.tax_period)})", "amount": ltcg_112a_taxable_after_shift, "rate": "12.5%", "tax": tax_112a},
            {"label": f"LTCG Other Assets ({cite('ltcg_other', profile.tax_period)})", "amount": ltcg_112_std_after_shift, "rate": "12.5%", "tax": tax_112_std},
            {"label": f"LTCG Property Grandfathered ({cite('ltcg_other', profile.tax_period)})", "amount": ltcg_112_idx_after_shift, "rate": "20% w/ Index", "tax": tax_112_idx},
        ],
        "special_cg_tax": special_cg_tax,
        "tax_before_rebate": total_tax_before_rebate,
        "rebate": rebate_amount,
        "rebate_marginal_relief": rebate_marginal_relief,
        "rebate_note": rebate_note,
        "tax_after_rebate": tax_after_rebate,
        "surcharge_info": surcharge_info,
        "surcharge": surcharge,
        "cess": cess,
        "total_tax_liability": total_tax_liability,
        "tds": tds,
        "tcs": tcs,
        "total_tds_tcs": tds + tcs,
        "net_tax_payable": net_tax_after_tds_tcs,
        "effective_tax_rate_pct": round((total_tax_liability / gross_total_income) * 100, 2) if gross_total_income > 0 else 0.0,
        "warnings": warnings,
    }


def compute_full_comparison(case: TaxCase) -> dict:
    """Compute both Old and New regimes and recommend the optimal legal option."""
    old = compute_regime(case, "Old")
    new = compute_regime(case, "New")

    if new["total_tax_liability"] < old["total_tax_liability"]:
        recommended = "New"
        savings = old["total_tax_liability"] - new["total_tax_liability"]
    elif old["total_tax_liability"] < new["total_tax_liability"]:
        recommended = "Old"
        savings = new["total_tax_liability"] - old["total_tax_liability"]
    else:
        recommended = "New"  # Default regime when tax is equal
        savings = 0.0

    # Legal eligibility note for taxpayers with business/professional income
    business_note = None
    if case.profile.has_business_income or new["business"]["taxable_business_income"] > 0:
        business_note = (
            "Taxpayer has business/professional income: opting out of the default New Regime (via Form 10-IEA / equivalent 2025 Act form) "
            "can be exercised once and withdrawn once in a lifetime."
        )

    return {
        "old": old,
        "new": new,
        "recommended_regime": recommended,
        "tax_savings": round(savings, 2),
        "business_note": business_note,
        "metadata": get_period_metadata(case.profile.tax_period),
    }
