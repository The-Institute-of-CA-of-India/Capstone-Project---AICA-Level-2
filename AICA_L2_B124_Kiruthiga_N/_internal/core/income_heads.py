"""Exact Python calculation engines for all five heads of income."""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Tuple

from core.formatters import get_financial_year_for_date
from core.models import (
    BusinessInput,
    CapitalAssetItem,
    CapitalGainsInput,
    HousePropertyItem,
    OtherSourcesInput,
    SalaryInput,
    TaxpayerProfile,
)
from core.tax_rules import (
    CG_REFORM_DATE,
    CII_TABLE,
    DEBT_MF_50AA_DATE,
    FAMILY_PENSION_CAP_NEW,
    FAMILY_PENSION_CAP_OLD,
    LTCG_112A_EXEMPTION,
    MAX_HP_INTER_HEAD_LOSS_OLD,
    MAX_PROF_TAX_OLD,
    MAX_SOP_COUNT,
    MAX_SOP_INTEREST_OLD,
    RATE_LTCG_112A,
    RATE_LTCG_112_NO_INDEX,
    RATE_LTCG_112_WITH_INDEX,
    RATE_STCG_111A,
    STD_DEDUCTION_NEW,
    STD_DEDUCTION_OLD,
    cite,
)


def compute_salary(sal: SalaryInput, regime: str, tax_period: str) -> dict:
    """Compute Income from Salary for Old or New Regime."""
    gross_salary = (
        sal.basic_salary
        + sal.da_forming_part
        + sal.da_not_forming_part
        + sal.hra_received
        + sal.special_allowance
        + sal.bonus_commission
        + sal.other_taxable_allowances
        + sal.perquisites
        + sal.gratuity_received
        + sal.leave_encashment_received
        + sal.pension
        + sal.other_salary_income
    )

    # Statutory retirement exemptions (available in both regimes within Act limits)
    gratuity_exempt_allowed = min(max(0.0, sal.gratuity_exempt), max(0.0, sal.gratuity_received))
    leave_exempt_allowed = min(max(0.0, sal.leave_encashment_exempt), max(0.0, sal.leave_encashment_received))

    # HRA Exemption (Old Regime only)
    hra_salary_base = sal.basic_salary + sal.da_forming_part
    hra_pct = 0.50 if sal.is_metro_city else 0.40
    hra_calc_1 = max(0.0, sal.hra_received)
    hra_calc_2 = hra_pct * hra_salary_base
    hra_calc_3 = max(0.0, sal.rent_paid - 0.10 * hra_salary_base)
    eligible_hra_if_old = min(hra_calc_1, hra_calc_2, hra_calc_3) if sal.hra_received > 0 and sal.rent_paid > 0 else 0.0

    warnings: List[str] = []
    if regime == "Old":
        hra_exemption = eligible_hra_if_old
        other_exemptions = max(0.0, sal.other_old_regime_exemptions)
        std_ded_cap = STD_DEDUCTION_OLD
        prof_tax_allowed = min(max(0.0, sal.professional_tax), MAX_PROF_TAX_OLD)
    else:
        hra_exemption = 0.0
        other_exemptions = 0.0
        std_ded_cap = STD_DEDUCTION_NEW
        prof_tax_allowed = 0.0
        if eligible_hra_if_old > 0:
            warnings.append(f"HRA exemption of ₹{eligible_hra_if_old:,.0f} is disallowed under the New Regime.")
        if sal.professional_tax > 0:
            warnings.append("Professional tax deduction is disallowed under the New Regime.")
        if sal.other_old_regime_exemptions > 0:
            warnings.append("Other Old-Regime salary exemptions (LTA/allowances) are disallowed under the New Regime.")

    total_exemptions = gratuity_exempt_allowed + leave_exempt_allowed + hra_exemption + other_exemptions
    net_salary_after_exemptions = max(0.0, gross_salary - total_exemptions)
    std_deduction = min(std_ded_cap, net_salary_after_exemptions)
    taxable_salary = max(0.0, net_salary_after_exemptions - std_deduction - prof_tax_allowed)

    return {
        "gross_salary": gross_salary,
        "gratuity_exempt": gratuity_exempt_allowed,
        "leave_encashment_exempt": leave_exempt_allowed,
        "hra_breakdown": {
            "actual_hra": hra_calc_1,
            "pct_of_salary": hra_calc_2,
            "rent_minus_10pct": hra_calc_3,
            "eligible_old_regime": eligible_hra_if_old,
            "rate_used": "50% (Metro)" if sal.is_metro_city else "40% (Non-Metro)",
        },
        "hra_exemption": hra_exemption,
        "other_exemptions": other_exemptions,
        "total_exemptions": total_exemptions,
        "net_salary_before_deductions": net_salary_after_exemptions,
        "standard_deduction": std_deduction,
        "professional_tax": prof_tax_allowed,
        "taxable_salary": taxable_salary,
        "salary_for_nps": hra_salary_base,
        "warnings": warnings,
        "references": {
            "standard_deduction": cite("standard_deduction", tax_period),
            "hra": cite("hra", tax_period),
            "professional_tax": cite("professional_tax", tax_period),
        },
    }


def compute_house_property(properties: List[HousePropertyItem], regime: str, tax_period: str) -> dict:
    """Compute Income / Loss from House Property supporting multiple properties."""
    rows: List[dict] = []
    warnings: List[str] = []
    sop_count = 0
    sop_interest_total_raw = 0.0
    sop_cap_aggregate = MAX_SOP_INTEREST_OLD

    # First pass: enforce max 2 self-occupied properties rule
    effective_types: List[str] = []
    any_30k_cap = False
    for p in properties:
        if p.property_type == "Self-Occupied":
            sop_count += 1
            if sop_count <= MAX_SOP_COUNT:
                effective_types.append("Self-Occupied")
                if p.sop_interest_cap_30k:
                    any_30k_cap = True
            else:
                effective_types.append("Deemed Let-Out")
                warnings.append(
                    f"'{p.label}' treated as Deemed Let-Out: maximum {MAX_SOP_COUNT} properties can be claimed as Self-Occupied ({cite('hp_annual_value', tax_period)})."
                )
        else:
            effective_types.append(p.property_type)

    # Track aggregate SOP interest pool under Old Regime
    sop_interest_remaining_pool = 30_000.0 if (any_30k_cap and sop_count == 1) else sop_cap_aggregate
    if any_30k_cap and sop_count > 1:
        warnings.append(
            "Note: One self-occupied property has the ₹30,000 interest cap flag set; verify exact pre-1999 / repair loan allocation."
        )

    net_total_before_interhead = 0.0

    for p, eff_type in zip(properties, effective_types):
        own_factor = max(0.0, min(100.0, p.ownership_pct)) / 100.0
        exp_rent_share = max(0.0, p.expected_rent) * own_factor
        act_rent_share = max(0.0, p.annual_rental_income) * own_factor
        muni_tax_share = max(0.0, p.municipal_taxes_paid) * own_factor
        interest_share = max(0.0, p.housing_loan_interest) * own_factor

        if eff_type == "Self-Occupied":
            gav = 0.0
            muni_allowed = 0.0
            nav = 0.0
            std_ded_30 = 0.0
            if regime == "Old":
                per_prop_cap = 30_000.0 if p.sop_interest_cap_30k else sop_interest_remaining_pool
                interest_allowed = min(interest_share, per_prop_cap, sop_interest_remaining_pool)
                sop_interest_remaining_pool = max(0.0, sop_interest_remaining_pool - interest_allowed)
            else:
                interest_allowed = 0.0
                if interest_share > 0:
                    warnings.append(
                        f"'{p.label}': Self-occupied housing loan interest (₹{interest_share:,.0f}) is disallowed under the New Regime."
                    )
        else:
            if eff_type == "Let-Out":
                gav = max(exp_rent_share, act_rent_share)
            else:  # Deemed Let-Out
                gav = exp_rent_share
            muni_allowed = muni_tax_share
            nav = max(0.0, gav - muni_allowed)
            std_ded_30 = round(0.30 * nav, 2)
            interest_allowed = interest_share

        income_prop = nav - std_ded_30 - interest_allowed
        net_total_before_interhead += income_prop

        rows.append(
            {
                "label": p.label,
                "declared_type": p.property_type,
                "effective_type": eff_type,
                "ownership_pct": p.ownership_pct,
                "gav": gav,
                "municipal_taxes": muni_allowed,
                "nav": nav,
                "std_deduction_30pct": std_ded_30,
                "interest_claimed": interest_share,
                "interest_allowed": interest_allowed,
                "income_or_loss": income_prop,
            }
        )

    # Apply inter-head loss restriction
    carry_forward_loss = 0.0
    if net_total_before_interhead < 0:
        total_loss = abs(net_total_before_interhead)
        if regime == "Old":
            if total_loss > MAX_HP_INTER_HEAD_LOSS_OLD:
                taxable_hp_income = -MAX_HP_INTER_HEAD_LOSS_OLD
                carry_forward_loss = total_loss - MAX_HP_INTER_HEAD_LOSS_OLD
                warnings.append(
                    f"House property loss capped at ₹{MAX_HP_INTER_HEAD_LOSS_OLD:,.0f} for inter-head set-off under Old Regime. "
                    f"Balance ₹{carry_forward_loss:,.0f} may be carried forward for 8 tax years ({cite('cf_hp_loss', tax_period)})."
                )
            else:
                taxable_hp_income = net_total_before_interhead
        else:
            taxable_hp_income = 0.0
            carry_forward_loss = total_loss
            warnings.append(
                f"Under the New Regime, net house property loss of ₹{total_loss:,.0f} cannot be set off against other heads of income. "
                f"Carry forward for up to 8 tax years ({cite('cf_hp_loss', tax_period)})."
            )
    else:
        taxable_hp_income = net_total_before_interhead

    return {
        "properties": rows,
        "net_before_interhead_cap": net_total_before_interhead,
        "taxable_hp_income": taxable_hp_income,
        "carry_forward_hp_loss": carry_forward_loss,
        "warnings": warnings,
        "references": {
            "annual_value": cite("hp_annual_value", tax_period),
            "deductions": cite("hp_deductions", tax_period),
            "loss_setoff": cite("setoff_inter", tax_period),
        },
    }


def compute_business(biz: BusinessInput, tax_period: str) -> dict:
    """Compute Profits and Gains from Business or Profession (same base across regimes)."""
    warnings: List[str] = []
    presumptive_eligible = False
    min_presumptive_income = 0.0
    total_turnover = max(0.0, biz.gross_receipts_digital) + max(0.0, biz.gross_receipts_cash)

    if biz.mode == "Direct":
        taxable_income = max(0.0, biz.direct_final_income)
        details = {"mode": "Direct Final Income", "direct_income": taxable_income}
    elif biz.mode == "Presumptive" or biz.is_presumptive:
        cash_ratio = (biz.gross_receipts_cash / total_turnover) if total_turnover > 0 else 0.0
        if "44AD" in biz.presumptive_type and "ADA" not in biz.presumptive_type:
            limit = 30_000_000.0 if cash_ratio <= 0.05 else 20_000_000.0
            presumptive_eligible = total_turnover <= limit
            if not presumptive_eligible:
                warnings.append(
                    f"Turnover ₹{total_turnover:,.0f} exceeds Sec. 44AD / Sec. 58 presumptive limit (₹{limit:,.0f}). Tax audit / regular books may apply."
                )
            min_presumptive_income = round(0.06 * biz.gross_receipts_digital + 0.08 * biz.gross_receipts_cash, 2)
        else:  # 44ADA - Profession
            limit = 7_500_000.0 if cash_ratio <= 0.05 else 5_000_000.0
            presumptive_eligible = total_turnover <= limit
            if not presumptive_eligible:
                warnings.append(
                    f"Gross receipts ₹{total_turnover:,.0f} exceed Sec. 44ADA / Sec. 58 presumptive limit (₹{limit:,.0f}). Tax audit / regular books may apply."
                )
            min_presumptive_income = round(0.50 * total_turnover, 2)

        taxable_income = max(min_presumptive_income, biz.declared_profit_override)
        details = {
            "mode": f"Presumptive ({biz.presumptive_type})",
            "total_turnover": total_turnover,
            "cash_pct": round(cash_ratio * 100, 2),
            "min_presumptive_income": min_presumptive_income,
            "declared_profit": taxable_income,
            "turnover_limit": limit,
        }
    else:
        # Detailed P&L adjustments
        taxable_income = (
            biz.net_profit_pl
            + biz.depreciation_book
            - biz.depreciation_it_act
            + biz.disallowable_expenses
            - biz.allowable_deductions
            + biz.other_business_income
        )
        details = {
            "mode": "Detailed P&L Reconciliation",
            "net_profit_pl": biz.net_profit_pl,
            "add_book_depreciation": biz.depreciation_book,
            "less_it_depreciation": biz.depreciation_it_act,
            "add_disallowable": biz.disallowable_expenses,
            "less_allowable": biz.allowable_deductions,
            "other_business_income": biz.other_business_income,
        }

    is_presumptive_flag = (biz.mode == "Presumptive") or biz.is_presumptive

    return {
        "mode": details["mode"],
        "details": details,
        "taxable_business_income": max(0.0, taxable_income),
        "raw_business_income": taxable_income,
        "is_presumptive": is_presumptive_flag and presumptive_eligible,
        "presumptive_requested": is_presumptive_flag,
        "presumptive_eligible": presumptive_eligible,
        "warnings": warnings,
        "references": {
            "presumptive": cite("presumptive", tax_period),
        },
    }


def _months_held(start: date, end: date) -> float:
    """Compute approximate months held between purchase and sale dates."""
    if end <= start:
        return 0.0
    days = (end - start).days
    return round(days / 30.4375, 2)


def _get_cii_for_year(fy: str) -> Tuple[int, bool]:
    """Return CII value for an FY string; clamp to 2001-02 = 100 for pre-2001 acquisitions."""
    if fy in CII_TABLE:
        return CII_TABLE[fy], True
    start_year = int(fy.split("-")[0])
    if start_year < 2001:
        return 100, True
    # Future/unnotified year fallback
    latest_fy = sorted(CII_TABLE.keys())[-1]
    return CII_TABLE[latest_fy], False


def _evaluate_asset(item: CapitalAssetItem, profile: TaxpayerProfile, tax_period: str) -> dict:
    """Classify and compute gain/tax option for a single capital asset transfer."""
    holding_days = max(0, (item.sale_date - item.purchase_date).days)
    holding_months = _months_held(item.purchase_date, item.sale_date)
    net_consideration = max(0.0, item.sale_consideration - item.transfer_expenses)
    plain_cost = max(0.0, item.purchase_cost) + max(0.0, item.cost_of_improvement)
    gain_no_index_gross = net_consideration - plain_cost
    gain_no_index = (
        max(0.0, gain_no_index_gross - item.exemption_claimed)
        if gain_no_index_gross > 0
        else gain_no_index_gross
    )

    cat = item.asset_category
    notes: List[str] = []
    indexation_used = False
    indexation_eligible = False
    tax_option_selected = ""
    indexed_gain = None
    cii_buy = None
    cii_sell = None
    bucket = "normal_stcg"  # "stcg_111a", "ltcg_112a", "ltcg_112_std", "ltcg_112_idx20", "normal_stcg"

    if cat == "Debt Mutual Fund":
        if item.purchase_date >= DEBT_MF_50AA_DATE:
            is_lt = False
            bucket = "normal_stcg"
            notes.append(f"Acquired on/after 1 Apr 2023: deemed STCG at slab rate ({cite('debt_mf_50aa', tax_period)}).")
        else:
            is_lt = holding_months > 24 if item.sale_date >= CG_REFORM_DATE else holding_months > 36
            bucket = "ltcg_112_std" if is_lt else "normal_stcg"
            notes.append("Pre-1 Apr 2023 Debt MF: taxed at 12.5% without indexation if long-term (post-23 Jul 2024 transfer).")
    elif cat == "Listed Equity / Equity MF":
        is_lt = holding_months > 12
        bucket = "ltcg_112a" if is_lt else "stcg_111a"
        notes.append(
            f"Holding > 12 months → {cite('ltcg_equity', tax_period)}." if is_lt else f"Holding ≤ 12 months → {cite('stcg_equity', tax_period)}."
        )
    elif cat == "Land & Building":
        is_lt = holding_months > 24
        if not is_lt:
            bucket = "normal_stcg"
            notes.append("Holding ≤ 24 months → STCG taxed at normal slab rates.")
        else:
            # Grandfathering rule: Resident Individual / HUF acquiring before 23 July 2024
            is_res_ind_huf = profile.residential_status == "Resident" and profile.category in ("Individual", "HUF")
            if is_res_ind_huf and item.purchase_date < CG_REFORM_DATE:
                indexation_eligible = True
                buy_fy = get_financial_year_for_date(item.purchase_date)
                sell_fy = get_financial_year_for_date(item.sale_date)
                cii_buy, ok_buy = _get_cii_for_year(buy_fy)
                cii_sell, ok_sell = _get_cii_for_year(sell_fy)
                if not ok_sell:
                    notes.append(f"CII for FY {sell_fy} not notified; fallback to latest available CII {cii_sell}. Verify.")

                indexed_cost_acq = item.purchase_cost * (cii_sell / cii_buy)
                imp_cost = item.cost_of_improvement
                if imp_cost > 0 and item.improvement_date:
                    imp_fy = get_financial_year_for_date(item.improvement_date)
                    cii_imp, _ = _get_cii_for_year(imp_fy)
                    indexed_cost_imp = imp_cost * (cii_sell / cii_imp)
                else:
                    indexed_cost_imp = imp_cost

                indexed_gain_gross = net_consideration - (indexed_cost_acq + indexed_cost_imp)
                indexed_gain = (
                    max(0.0, indexed_gain_gross - item.exemption_claimed)
                    if indexed_gain_gross > 0
                    else indexed_gain_gross
                )
                # Compare tax ONLY (loss cannot be carried forward using indexation option under grandfathering proviso!)
                tax_no_index = max(0.0, gain_no_index) * RATE_LTCG_112_NO_INDEX
                tax_with_index = max(0.0, indexed_gain) * RATE_LTCG_112_WITH_INDEX

                if gain_no_index > 0 and tax_with_index < tax_no_index:
                    indexation_used = True
                    bucket = "ltcg_112_idx20"
                    tax_option_selected = "20% with Indexation (Beneficial Grandfathering)"
                    notes.append(
                        f"Pre-23 Jul 2024 property: 20% w/ indexation (tax ₹{tax_with_index:,.0f}) is lower than 12.5% w/o indexation (tax ₹{tax_no_index:,.0f}). CII {cii_buy} → {cii_sell}."
                    )
                else:
                    indexation_used = False
                    bucket = "ltcg_112_std"
                    tax_option_selected = "12.5% without Indexation (Beneficial)"
                    if gain_no_index <= 0:
                        notes.append("Capital loss reported without indexation (grandfathering indexation option reduces tax liability only, not for creating loss).")
                    else:
                        notes.append(
                            f"Pre-23 Jul 2024 property: 12.5% w/o indexation (tax ₹{tax_no_index:,.0f}) ≤ 20% w/ indexation (tax ₹{tax_with_index:,.0f})."
                        )
            else:
                bucket = "ltcg_112_std"
                tax_option_selected = "12.5% without Indexation"
                if item.purchase_date >= CG_REFORM_DATE:
                    notes.append("Acquired on/after 23 Jul 2024 → Indexation not permitted; taxed at 12.5%.")
                else:
                    notes.append("Non-Resident taxpayer → Indexation option not available; taxed at 12.5%.")
    else:  # Gold & Jewellery / Other Capital Asset
        threshold_mo = 24 if item.sale_date >= CG_REFORM_DATE else 36
        is_lt = holding_months > threshold_mo
        bucket = "ltcg_112_std" if is_lt else "normal_stcg"
        tax_option_selected = "12.5% without Indexation" if is_lt else "Normal Slab Rate"
        notes.append(
            f"Holding {'>' if is_lt else '≤'} {threshold_mo} months → {'LTCG at 12.5% (no indexation)' if is_lt else 'STCG at normal slab rates'}."
        )

    final_gain = indexed_gain if (indexation_used and indexed_gain is not None) else gain_no_index

    return {
        "label": item.label,
        "category": cat,
        "purchase_date": item.purchase_date,
        "sale_date": item.sale_date,
        "holding_days": holding_days,
        "holding_months": holding_months,
        "classification": "LTCG" if is_lt else "STCG",
        "bucket": bucket,
        "net_consideration": net_consideration,
        "plain_cost": plain_cost,
        "exemption_claimed": item.exemption_claimed,
        "gain_no_index": gain_no_index,
        "indexed_gain": indexed_gain,
        "indexation_eligible": indexation_eligible,
        "indexation_used": indexation_used,
        "cii_buy": cii_buy,
        "cii_sell": cii_sell,
        "final_gain": final_gain,
        "tax_option": tax_option_selected or (
            "20% (Sec 111A/196)" if bucket == "stcg_111a"
            else "12.5% > ₹1.25L (Sec 112A/198)" if bucket == "ltcg_112a"
            else "12.5% (Sec 112/197)" if bucket == "ltcg_112_std"
            else "20% w/ Index (Sec 112/197)" if bucket == "ltcg_112_idx20"
            else "Normal Slab Rate"
        ),
        "notes": " ".join(notes),
    }


def compute_capital_gains(cg: CapitalGainsInput, profile: TaxpayerProfile, tax_period: str) -> dict:
    """Compute Capital Gains across equity & non-equity assets with statutory loss set-off."""
    asset_rows: List[dict] = []
    warnings: List[str] = []

    buckets: Dict[str, float] = {
        "normal_stcg": 0.0,
        "stcg_111a": cg.equity_stcg_111a_direct,
        "ltcg_112a": cg.equity_ltcg_112a_direct,
        "ltcg_112_std": 0.0,
        "ltcg_112_idx20": 0.0,
    }

    for item in cg.assets:
        res = _evaluate_asset(item, profile, tax_period)
        asset_rows.append(res)
        buckets[res["bucket"]] += res["final_gain"]

    # Collect current year losses & brought-forward losses
    stcl_pool = max(0.0, cg.bf_stcl)
    ltcl_pool = max(0.0, cg.bf_ltcl)

    for k in ("normal_stcg", "stcg_111a"):
        if buckets[k] < 0:
            stcl_pool += abs(buckets[k])
            buckets[k] = 0.0

    for k in ("ltcg_112a", "ltcg_112_std", "ltcg_112_idx20"):
        if buckets[k] < 0:
            ltcl_pool += abs(buckets[k])
            buckets[k] = 0.0

    # Set off LTCL ONLY against LTCG (priority: highest marginal tax rate first: 20% idx -> 12.5% 112 -> 12.5% 112A)
    ltcl_used = 0.0
    for k in ("ltcg_112_idx20", "ltcg_112_std", "ltcg_112a"):
        if ltcl_pool <= 0:
            break
        used = min(ltcl_pool, buckets[k])
        buckets[k] -= used
        ltcl_pool -= used
        ltcl_used += used

    # Set off STCL against STCG then LTCG (priority: highest effective rate first)
    stcl_used = 0.0
    for k in ("normal_stcg", "stcg_111a", "ltcg_112_idx20", "ltcg_112_std", "ltcg_112a"):
        if stcl_pool <= 0:
            break
        used = min(stcl_pool, buckets[k])
        buckets[k] -= used
        stcl_pool -= used
        stcl_used += used

    if stcl_pool > 0 or ltcl_pool > 0:
        warnings.append(
            f"Unabsorbed capital loss to carry forward for up to 8 tax years ({cite('cf_cap_loss', tax_period)}): "
            f"STCL ₹{stcl_pool:,.0f}, LTCL ₹{ltcl_pool:,.0f} (timely ITR filing mandatory)."
        )

    # Exemption of ₹1,25,000 on aggregate LTCG u/s 112A / Sec 198
    ltcg_112a_exemption_used = min(LTCG_112A_EXEMPTION, buckets["ltcg_112a"])
    ltcg_112a_taxable = max(0.0, buckets["ltcg_112a"] - ltcg_112a_exemption_used)

    total_cg_gti = sum(buckets.values())
    special_rate_cg_total = buckets["stcg_111a"] + buckets["ltcg_112a"] + buckets["ltcg_112_std"] + buckets["ltcg_112_idx20"]

    return {
        "assets": asset_rows,
        "buckets_after_setoff": buckets,
        "normal_stcg": buckets["normal_stcg"],
        "stcg_111a": buckets["stcg_111a"],
        "ltcg_112a_gross": buckets["ltcg_112a"],
        "ltcg_112a_exemption": ltcg_112a_exemption_used,
        "ltcg_112a_taxable": ltcg_112a_taxable,
        "ltcg_112_std": buckets["ltcg_112_std"],
        "ltcg_112_idx20": buckets["ltcg_112_idx20"],
        "total_capital_gains_gti": total_cg_gti,
        "special_rate_cg_total": special_rate_cg_total,
        "stcl_setoff_used": stcl_used,
        "ltcl_setoff_used": ltcl_used,
        "cf_stcl": stcl_pool,
        "cf_ltcl": ltcl_pool,
        "warnings": warnings,
        "references": {
            "stcg_111a": cite("stcg_equity", tax_period),
            "ltcg_112a": cite("ltcg_equity", tax_period),
            "ltcg_112": cite("ltcg_other", tax_period),
            "setoff": cite("setoff_intra", tax_period),
            "carry_forward": cite("cf_cap_loss", tax_period),
            "cii": cite("cii", tax_period),
        },
    }


def compute_other_sources(os_in: OtherSourcesInput, regime: str, tax_period: str) -> dict:
    """Compute Income from Other Sources including family pension standard deduction."""
    fp_cap = FAMILY_PENSION_CAP_OLD if regime == "Old" else FAMILY_PENSION_CAP_NEW
    fp_deduction = min(os_in.family_pension / 3.0, fp_cap) if os_in.family_pension > 0 else 0.0
    taxable_fp = max(0.0, os_in.family_pension - fp_deduction)

    total_taxable = (
        max(0.0, os_in.savings_bank_interest)
        + max(0.0, os_in.fd_interest)
        + max(0.0, os_in.dividend_income)
        + taxable_fp
        + max(0.0, os_in.other_interest)
        + max(0.0, os_in.other_taxable_income)
    )

    return {
        "savings_bank_interest": max(0.0, os_in.savings_bank_interest),
        "fd_interest": max(0.0, os_in.fd_interest),
        "dividend_income": max(0.0, os_in.dividend_income),
        "family_pension_gross": max(0.0, os_in.family_pension),
        "family_pension_deduction": round(fp_deduction, 2),
        "family_pension_taxable": round(taxable_fp, 2),
        "other_interest": max(0.0, os_in.other_interest),
        "other_taxable_income": max(0.0, os_in.other_taxable_income),
        "total_other_sources": round(total_taxable, 2),
        "references": {
            "family_pension": cite("family_pension", tax_period),
        },
    }
