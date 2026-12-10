"""Server-side Indian Income Tax Calculation Engine (Income Tax Act, 1961).

Mirrors the front-end TaxEngine rules with exact rounding parity across:
- FY 2026-27 (AY 2027-28)
- FY 2025-26 (AY 2026-27)
- FY 2024-25 (AY 2025-26)
- FY 2023-24 (AY 2024-25)
Supports Old vs New Regime, Presumptive Taxation (44AD, 44ADA, 44AE),
Section 87A Rebate & Marginal Relief, Surcharge & Marginal Relief, and Family Optimization.
"""

from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Any


FINANCIAL_YEARS: dict[str, dict[str, Any]] = {
    "2026-27": {
        "ay": "2027-28",
        "label": "FY 2026-27 (AY 2027-28) - Latest",
        "newRegimeStdDeduction": 75000,
        "oldRegimeStdDeduction": 50000,
        "newRegime87ALimit": 700000,
        "newRegimeMax87ARebate": 25000,
        "oldRegime87ALimit": 500000,
        "oldRegimeMax87ARebate": 12500,
        "newRegimeSlabs": [
            {"upTo": 300000, "rate": 0.00},
            {"upTo": 700000, "rate": 0.05},
            {"upTo": 1000000, "rate": 0.10},
            {"upTo": 1200000, "rate": 0.15},
            {"upTo": 1500000, "rate": 0.20},
            {"upTo": math.inf, "rate": 0.30},
        ],
    },
    "2025-26": {
        "ay": "2026-27",
        "label": "FY 2025-26 (AY 2026-27)",
        "newRegimeStdDeduction": 75000,
        "oldRegimeStdDeduction": 50000,
        "newRegime87ALimit": 700000,
        "newRegimeMax87ARebate": 25000,
        "oldRegime87ALimit": 500000,
        "oldRegimeMax87ARebate": 12500,
        "newRegimeSlabs": [
            {"upTo": 300000, "rate": 0.00},
            {"upTo": 700000, "rate": 0.05},
            {"upTo": 1000000, "rate": 0.10},
            {"upTo": 1200000, "rate": 0.15},
            {"upTo": 1500000, "rate": 0.20},
            {"upTo": math.inf, "rate": 0.30},
        ],
    },
    "2024-25": {
        "ay": "2025-26",
        "label": "FY 2024-25 (AY 2025-26)",
        "newRegimeStdDeduction": 75000,
        "oldRegimeStdDeduction": 50000,
        "newRegime87ALimit": 700000,
        "newRegimeMax87ARebate": 25000,
        "oldRegime87ALimit": 500000,
        "oldRegimeMax87ARebate": 12500,
        "newRegimeSlabs": [
            {"upTo": 300000, "rate": 0.00},
            {"upTo": 700000, "rate": 0.05},
            {"upTo": 1000000, "rate": 0.10},
            {"upTo": 1200000, "rate": 0.15},
            {"upTo": 1500000, "rate": 0.20},
            {"upTo": math.inf, "rate": 0.30},
        ],
    },
    "2023-24": {
        "ay": "2024-25",
        "label": "FY 2023-24 (AY 2024-25)",
        "newRegimeStdDeduction": 50000,
        "oldRegimeStdDeduction": 50000,
        "newRegime87ALimit": 700000,
        "newRegimeMax87ARebate": 25000,
        "oldRegime87ALimit": 500000,
        "oldRegimeMax87ARebate": 12500,
        "newRegimeSlabs": [
            {"upTo": 300000, "rate": 0.00},
            {"upTo": 600000, "rate": 0.05},
            {"upTo": 900000, "rate": 0.10},
            {"upTo": 1200000, "rate": 0.15},
            {"upTo": 1500000, "rate": 0.20},
            {"upTo": math.inf, "rate": 0.30},
        ],
    },
}


def round_half_up(value: float) -> int:
    """Round using JS Math.round semantics (half towards +infinity)."""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _num(val: Any, default: float = 0.0) -> float:
    """Coerce optional input into float safely."""
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def format_currency_short(val: float) -> str:
    """Format slab boundary amounts in Indian Lakh/Crore shorthand."""
    if val == 0:
        return "₹0"
    if val >= 10000000:
        rem = val % 10000000
        return f"₹{val / 10000000:.0f} Cr" if rem == 0 else f"₹{val / 10000000:.2f} Cr"
    if val >= 100000:
        rem = val % 100000
        return f"₹{val / 100000:.0f} L" if rem == 0 else f"₹{val / 100000:.2f} L"
    if val >= 1000:
        return f"₹{val / 1000:.0f}k"
    return f"₹{int(val)}"


def get_old_regime_slabs(age_category: str) -> list[dict[str, float]]:
    """Return Old Regime slabs based on age category."""
    if age_category == "super_senior":
        return [
            {"upTo": 500000, "rate": 0.00},
            {"upTo": 1000000, "rate": 0.20},
            {"upTo": math.inf, "rate": 0.30},
        ]
    if age_category == "senior":
        return [
            {"upTo": 300000, "rate": 0.00},
            {"upTo": 500000, "rate": 0.05},
            {"upTo": 1000000, "rate": 0.20},
            {"upTo": math.inf, "rate": 0.30},
        ]
    return [
        {"upTo": 250000, "rate": 0.00},
        {"upTo": 500000, "rate": 0.05},
        {"upTo": 1000000, "rate": 0.20},
        {"upTo": math.inf, "rate": 0.30},
    ]


def get_age_category(assessee_type: str, age: Any) -> str:
    """Resolve age category string from assessee type and numeric age."""
    if assessee_type == "huf":
        return "normal"
    num_age = _num(age, 30.0) or 30.0
    if num_age >= 80:
        return "super_senior"
    if num_age >= 60:
        return "senior"
    return "normal"


def calculate_slab_tax(income: float, slabs: list[dict[str, float]]) -> dict[str, Any]:
    """Compute progressive slab tax and breakdown rows."""
    if income <= 0:
        return {"tax": 0.0, "breakdown": []}

    remaining = income
    tax = 0.0
    previous_limit = 0.0
    breakdown: list[dict[str, Any]] = []

    for slab in slabs:
        if remaining <= 0:
            break
        up_to = slab["upTo"]
        slab_span = math.inf if math.isinf(up_to) else up_to - previous_limit
        taxable_in_slab = min(remaining, slab_span)

        if taxable_in_slab > 0:
            slab_tax = taxable_in_slab * slab["rate"]
            tax += slab_tax
            upper_label = "Above" if math.isinf(up_to) else format_currency_short(up_to)
            breakdown.append(
                {
                    "range": f"{format_currency_short(previous_limit)} - {upper_label}",
                    "rate": f"{slab['rate'] * 100:.0f}%",
                    "taxableAmount": taxable_in_slab,
                    "slabTax": slab_tax,
                }
            )
            remaining -= taxable_in_slab

        if math.isinf(up_to):
            break
        previous_limit = up_to

    return {"tax": tax, "breakdown": breakdown}


def calculate_surcharge(taxable_income: float, base_tax: float, regime: str) -> dict[str, Any]:
    """Compute income tax surcharge with marginal relief."""
    if taxable_income <= 5000000 or base_tax <= 0:
        return {"surchargeRate": 0, "surcharge": 0, "marginalRelief": 0}

    rate = 0.0
    threshold = 5000000.0
    if taxable_income > 50000000:
        rate = 0.25 if regime == "new" else 0.37
        threshold = 50000000.0
    elif taxable_income > 20000000:
        rate = 0.25
        threshold = 20000000.0
    elif taxable_income > 10000000:
        rate = 0.15
        threshold = 10000000.0
    elif taxable_income > 5000000:
        rate = 0.10
        threshold = 5000000.0

    raw_surcharge = base_tax * rate
    excess_income = taxable_income - threshold
    marginal_relief = 0.0
    if raw_surcharge > excess_income:
        marginal_relief = max(0.0, raw_surcharge - excess_income)
        raw_surcharge = max(0.0, raw_surcharge - marginal_relief)

    return {
        "surchargeRate": rate,
        "surcharge": round_half_up(raw_surcharge),
        "marginalRelief": round_half_up(marginal_relief),
    }


def calculate_assessee_tax(assessee: dict[str, Any], fy_key: str) -> dict[str, Any]:
    """Compute full Old vs New tax comparison for a single assessee."""
    fy_config = FINANCIAL_YEARS.get(fy_key, FINANCIAL_YEARS["2026-27"])
    resolved_fy = fy_key if fy_key in FINANCIAL_YEARS else "2026-27"
    assessee_type = assessee.get("type") or "individual"
    age = int(_num(assessee.get("age"), 30) or 30)
    age_category = get_age_category(assessee_type, age)

    # 1. Salary Head
    salary = assessee.get("salary") or {}
    gross_salary = _num(salary.get("gross"))
    hra_exempt = _num(salary.get("hraExempt"))
    lta_exempt = _num(salary.get("ltaExempt"))
    prof_tax = _num(salary.get("profTax"))

    old_sal_ded = min(
        gross_salary,
        (fy_config["oldRegimeStdDeduction"] if gross_salary > 0 else 0) + hra_exempt + lta_exempt + prof_tax,
    )
    old_net_salary = max(0.0, gross_salary - old_sal_ded)

    new_sal_ded = min(gross_salary, fy_config["newRegimeStdDeduction"]) if gross_salary > 0 else 0.0
    new_net_salary = max(0.0, gross_salary - new_sal_ded)

    # 2. House Property Head
    hp = assessee.get("houseProperty") or {}
    self_loan_interest = _num(hp.get("selfLoanInterest"))
    let_out_rent = _num(hp.get("letOutRent"))
    municipal_taxes = _num(hp.get("municipalTaxes"))
    let_out_loan_interest = _num(hp.get("letOutLoanInterest"))

    net_annual_value = max(0.0, let_out_rent - municipal_taxes)
    let_out_std_ded = net_annual_value * 0.30
    let_out_income = net_annual_value - let_out_std_ded - let_out_loan_interest

    old_self_occupied_ded = min(200000.0, self_loan_interest)
    old_net_hp = let_out_income - old_self_occupied_ded
    new_net_hp = max(0.0, let_out_income)

    # 3. Business / Profession Head (PGBP)
    bus = assessee.get("business") or {}
    business_type = bus.get("type") or "none"
    business_profit = 0.0
    gross_receipts = 0.0
    declared_percentage = 0.0

    if business_type == "regular":
        gross_receipts = _num(bus.get("grossReceipts"))
        business_expenses = _num(bus.get("expenses"))
        business_profit = max(0.0, gross_receipts - business_expenses)
        declared_percentage = (business_profit / gross_receipts) * 100 if gross_receipts > 0 else 0.0
    elif business_type == "44ad":
        gross_receipts = _num(bus.get("grossReceipts"))
        declared_percentage = _num(bus.get("declaredPercentage"), 8.0) if bus.get("declaredPercentage") is not None else 8.0
        business_profit = max(0.0, gross_receipts * (declared_percentage / 100.0))
    elif business_type == "44ada":
        gross_receipts = _num(bus.get("grossReceipts"))
        declared_percentage = _num(bus.get("declaredPercentage"), 50.0) if bus.get("declaredPercentage") is not None else 50.0
        business_profit = max(0.0, gross_receipts * (declared_percentage / 100.0))
    elif business_type == "44ae":
        heavy_vehicles = _num(bus.get("heavyVehicles"))
        other_vehicles = _num(bus.get("otherVehicles"))
        business_profit = (other_vehicles * 7500 * 12) + (heavy_vehicles * 1000 * 12 * 12)
        gross_receipts = _num(bus.get("grossReceipts")) or business_profit
        declared_percentage = (business_profit / gross_receipts) * 100 if gross_receipts > 0 else 100.0

    # 4. Capital Gains Head
    cg = assessee.get("capitalGains") or {}
    stcg_special = _num(cg.get("stcg111A"))
    stcg_normal = _num(cg.get("stcgNormal"))
    ltcg_112a = _num(cg.get("ltcg112A"))
    ltcg_normal = _num(cg.get("ltcgNormal"))
    total_capital_gains = stcg_special + stcg_normal + ltcg_112a + ltcg_normal

    # 5. Other Sources Head
    os_data = assessee.get("otherSources") or {}
    savings_interest = _num(os_data.get("savingsInterest"))
    deposit_interest = _num(os_data.get("depositInterest"))
    dividend_income = _num(os_data.get("dividendIncome"))
    family_pension = _num(os_data.get("familyPension"))
    other_income_misc = _num(os_data.get("otherIncome"))

    old_family_pension_ded = min(15000.0, family_pension / 3.0) if family_pension > 0 else 0.0
    new_fp_cap = 25000.0 if fy_config["newRegimeStdDeduction"] == 75000 else 15000.0
    new_family_pension_ded = min(new_fp_cap, family_pension / 3.0) if family_pension > 0 else 0.0

    old_net_os = savings_interest + deposit_interest + dividend_income + (family_pension - old_family_pension_ded) + other_income_misc
    new_net_os = savings_interest + deposit_interest + dividend_income + (family_pension - new_family_pension_ded) + other_income_misc

    # Gross Total Income
    effective_old_hp = max(-200000.0, old_net_hp)
    old_gti = max(0.0, old_net_salary + effective_old_hp + business_profit + stcg_normal + old_net_os)
    new_gti = max(0.0, new_net_salary + new_net_hp + business_profit + stcg_normal + new_net_os)

    # 6. Chapter VI-A Deductions
    ded = assessee.get("deductions") or {}
    sec_80c = min(150000.0, _num(ded.get("sec80C")))
    sec_80ccd1b = min(50000.0, _num(ded.get("sec80CCD1B")))
    sec_80ccd2 = _num(ded.get("sec80CCD2"))

    is_self_senior = age >= 60
    sec_80d_self = min(50000.0 if is_self_senior else 25000.0, _num(ded.get("sec80DSelf")))
    are_parents_senior = ded.get("parentsAreSenior") is not False
    sec_80d_parents = min(50000.0 if are_parents_senior else 25000.0, _num(ded.get("sec80DParents")))
    total_80d = sec_80d_self + sec_80d_parents

    if age_category in ("senior", "super_senior"):
        sec_80tta_ttb = min(50000.0, savings_interest + deposit_interest)
    else:
        sec_80tta_ttb = min(10000.0, savings_interest)

    sec_80e = _num(ded.get("sec80E"))
    sec_80g = _num(ded.get("sec80G"))
    sec_80other = _num(ded.get("sec80Other"))

    total_old_deductions = sec_80c + sec_80ccd1b + sec_80ccd2 + total_80d + sec_80tta_ttb + sec_80e + sec_80g + sec_80other
    total_new_deductions = sec_80ccd2

    old_taxable_income = max(0.0, old_gti - total_old_deductions)
    new_taxable_income = max(0.0, new_gti - total_new_deductions)

    # 7. Old Regime Tax
    old_slabs = get_old_regime_slabs(age_category)
    old_slab_result = calculate_slab_tax(old_taxable_income, old_slabs)
    old_base_tax = old_slab_result["tax"]

    old_87a_rebate = 0.0
    if old_taxable_income <= fy_config["oldRegime87ALimit"]:
        old_87a_rebate = min(old_base_tax, fy_config["oldRegimeMax87ARebate"])
    old_tax_after_rebate = max(0.0, old_base_tax - old_87a_rebate)

    old_surcharge_res = calculate_surcharge(old_taxable_income, old_tax_after_rebate, "old")
    old_tax_plus_surcharge = old_tax_after_rebate + old_surcharge_res["surcharge"]
    old_cess = round_half_up(old_tax_plus_surcharge * 0.04)
    old_total_tax = round_half_up(old_tax_plus_surcharge) + old_cess

    # 8. New Regime Tax with 87A Marginal Relief
    new_slabs = fy_config["newRegimeSlabs"]
    new_slab_result = calculate_slab_tax(new_taxable_income, new_slabs)
    new_base_tax = new_slab_result["tax"]

    new_87a_rebate = 0.0
    new_marginal_relief_87a = 0.0
    if new_taxable_income <= fy_config["newRegime87ALimit"]:
        new_87a_rebate = min(new_base_tax, fy_config["newRegimeMax87ARebate"])
    elif new_taxable_income > fy_config["newRegime87ALimit"]:
        excess_income = new_taxable_income - fy_config["newRegime87ALimit"]
        if new_base_tax > excess_income:
            new_marginal_relief_87a = new_base_tax - excess_income
            new_base_tax = excess_income

    new_tax_after_rebate = max(0.0, new_base_tax - new_87a_rebate)
    new_surcharge_res = calculate_surcharge(new_taxable_income, new_tax_after_rebate, "new")
    new_tax_plus_surcharge = new_tax_after_rebate + new_surcharge_res["surcharge"]
    new_cess = round_half_up(new_tax_plus_surcharge * 0.04)
    new_total_tax = round_half_up(new_tax_plus_surcharge) + new_cess

    tax_diff = old_total_tax - new_total_tax
    recommended_regime = "old" if old_total_tax < new_total_tax else "new"

    active_choice = assessee.get("selectedRegime") or "auto"
    chosen_regime = recommended_regime if active_choice == "auto" else active_choice
    final_payable_tax = new_total_tax if chosen_regime == "new" else old_total_tax

    return {
        "assesseeId": assessee.get("id"),
        "name": assessee.get("name", ""),
        "type": assessee_type,
        "age": age,
        "ageCategory": age_category,
        "fy": resolved_fy,
        "ay": fy_config["ay"],
        "breakdown": {
            "salary": {
                "gross": gross_salary,
                "oldNet": old_net_salary,
                "newNet": new_net_salary,
                "oldDeduction": old_sal_ded,
                "newDeduction": new_sal_ded,
            },
            "houseProperty": {
                "selfHomeLoanInterest": self_loan_interest,
                "letOutRent": let_out_rent,
                "letOutNet": let_out_income,
                "oldNetHP": effective_old_hp,
                "newNetHP": new_net_hp,
            },
            "business": {
                "type": business_type,
                "grossReceipts": gross_receipts,
                "declaredPercentage": declared_percentage,
                "profit": business_profit,
            },
            "capitalGains": {
                "total": total_capital_gains,
                "stcgSpecial": stcg_special,
                "stcgNormal": stcg_normal,
                "ltcg112A": ltcg_112a,
                "ltcgNormal": ltcg_normal,
            },
            "otherSources": {
                "savingsInterest": savings_interest,
                "depositInterest": deposit_interest,
                "dividendIncome": dividend_income,
                "familyPension": family_pension,
                "oldNet": old_net_os,
                "newNet": new_net_os,
            },
        },
        "oldGrossTotalIncome": old_gti,
        "newGrossTotalIncome": new_gti,
        "totalOldDeductions": total_old_deductions,
        "totalNewDeductions": total_new_deductions,
        "deductionsDetail": {
            "sec80C": sec_80c,
            "sec80CCD1B": sec_80ccd1b,
            "sec80CCD2": sec_80ccd2,
            "sec80D": total_80d,
            "sec80TTA_TTB": sec_80tta_ttb,
            "sec80E": sec_80e,
            "sec80G": sec_80g,
            "sec80Other": sec_80other,
        },
        "oldRegime": {
            "taxableIncome": old_taxable_income,
            "baseTax": old_slab_result["tax"],
            "rebate87A": old_87a_rebate,
            "surcharge": old_surcharge_res["surcharge"],
            "surchargeRate": old_surcharge_res["surchargeRate"],
            "cess": old_cess,
            "totalTax": old_total_tax,
            "breakdown": old_slab_result["breakdown"],
        },
        "newRegime": {
            "taxableIncome": new_taxable_income,
            "baseTax": new_slab_result["tax"],
            "rebate87A": new_87a_rebate,
            "marginalRelief87A": new_marginal_relief_87a,
            "surcharge": new_surcharge_res["surcharge"],
            "surchargeRate": new_surcharge_res["surchargeRate"],
            "cess": new_cess,
            "totalTax": new_total_tax,
            "breakdown": new_slab_result["breakdown"],
        },
        "recommendedRegime": recommended_regime,
        "chosenRegime": chosen_regime,
        "taxSavings": abs(tax_diff),
        "isNewBetter": new_total_tax < old_total_tax,
        "isOldBetter": old_total_tax < new_total_tax,
        "isEqual": old_total_tax == new_total_tax,
        "finalPayableTax": final_payable_tax,
    }


def calculate_family_summary(assessees: list[dict[str, Any]], fy_key: str) -> dict[str, Any]:
    """Compute tax summary across all assessees in a family plan."""
    member_results = [calculate_assessee_tax(a, fy_key) for a in assessees]

    total_optimal = 0
    total_all_new = 0
    total_all_old = 0
    total_gross = 0.0
    total_taxable_optimal = 0.0
    total_deductions = 0.0

    for res in member_results:
        optimal_tax = min(res["oldRegime"]["totalTax"], res["newRegime"]["totalTax"])
        total_optimal += optimal_tax
        total_all_new += res["newRegime"]["totalTax"]
        total_all_old += res["oldRegime"]["totalTax"]
        total_gross += res["oldGrossTotalIncome"]
        total_deductions += res["totalOldDeductions"]
        total_taxable_optimal += (
            res["newRegime"]["taxableIncome"]
            if optimal_tax == res["newRegime"]["totalTax"]
            else res["oldRegime"]["taxableIncome"]
        )

    max_tax = max(total_all_new, total_all_old) if member_results else 0
    potential_savings = max_tax - total_optimal

    return {
        "memberResults": member_results,
        "totalFamilyTaxOptimal": total_optimal,
        "totalFamilyTaxAllNew": total_all_new,
        "totalFamilyTaxAllOld": total_all_old,
        "totalFamilyGrossIncome": total_gross,
        "totalFamilyTaxableIncomeOptimal": total_taxable_optimal,
        "totalFamilyDeductions": total_deductions,
        "potentialSavings": potential_savings,
        "memberCount": len(member_results),
    }


def serialize_financial_years() -> dict[str, Any]:
    """Convert FINANCIAL_YEARS into JSON-safe dictionary (math.inf -> None)."""
    out: dict[str, Any] = {}
    for fy_key, cfg in FINANCIAL_YEARS.items():
        slabs = [
            {"upTo": None if math.isinf(s["upTo"]) else s["upTo"], "rate": s["rate"]}
            for s in cfg["newRegimeSlabs"]
        ]
        out[fy_key] = {**cfg, "newRegimeSlabs": slabs}
    return out
