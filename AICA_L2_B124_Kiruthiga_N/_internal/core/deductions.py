"""Chapter VI-A (1961 Act) / Chapter VIII (2025 Act) deductions with regime eligibility engine."""

from __future__ import annotations

from typing import List

from core.models import DeductionsInput, OtherSourcesInput, TaxpayerProfile
from core.tax_rules import cite


def compute_deductions(
    ded: DeductionsInput,
    profile: TaxpayerProfile,
    age: int,
    salary_for_nps: float,
    other_sources: OtherSourcesInput,
    normal_gti: float,
    regime: str,
) -> dict:
    """Evaluate all claimed deductions, statutory caps, and regime restrictions."""
    tax_period = profile.tax_period
    is_senior_resident = (
        profile.category == "Individual" and profile.residential_status == "Resident" and age >= 60
    )
    items: List[dict] = []

    def add_item(code: str, label: str, section_key: str, claimed: float, eligible: float, allowed: float, reason: str):
        items.append(
            {
                "code": code,
                "label": label,
                "reference": cite(section_key, tax_period),
                "claimed": max(0.0, claimed),
                "eligible": max(0.0, eligible),
                "allowed": max(0.0, allowed),
                "reason": reason,
            }
        )

    # 80C / Sec 123
    cap_80c = 150_000.0
    elig_80c = min(ded.sec_80c, cap_80c)
    if regime == "Old":
        reason = f"Capped at ₹1,50,000" if ded.sec_80c > cap_80c else ("Allowed" if ded.sec_80c > 0 else "Not claimed")
        add_item("80C", "LIC / PPF / ELSS / EPF / Housing Principal", "80C", ded.sec_80c, elig_80c, elig_80c, reason)
    else:
        add_item("80C", "LIC / PPF / ELSS / EPF / Housing Principal", "80C", ded.sec_80c, elig_80c, 0.0,
                 "Disallowed under New Regime" if ded.sec_80c > 0 else "Not available in New Regime")

    # 80D / Sec 126
    self_cap = 50_000.0 if is_senior_resident else 25_000.0
    parents_cap = 50_000.0 if ded.parents_senior else 25_000.0
    d_claimed = ded.sec_80d_self_family + ded.sec_80d_parents
    elig_80d = min(ded.sec_80d_self_family, self_cap) + min(ded.sec_80d_parents, parents_cap)
    if regime == "Old":
        cap_note = f"Caps: Self ₹{self_cap:,.0f} + Parents ₹{parents_cap:,.0f}"
        add_item("80D", "Health Insurance Premium", "80D", d_claimed, elig_80d, elig_80d,
                 cap_note if d_claimed > elig_80d else ("Allowed" if d_claimed > 0 else "Not claimed"))
    else:
        add_item("80D", "Health Insurance Premium", "80D", d_claimed, elig_80d, 0.0,
                 "Disallowed under New Regime" if d_claimed > 0 else "Not available in New Regime")

    # 80CCD(1B) / Sec 124(1B)
    cap_1b = 50_000.0
    elig_1b = min(ded.sec_80ccd_1b, cap_1b)
    if regime == "Old":
        add_item("80CCD(1B)", "Additional NPS Contribution (Self)", "80CCD1B", ded.sec_80ccd_1b, elig_1b, elig_1b,
                 "Capped at ₹50,000" if ded.sec_80ccd_1b > cap_1b else ("Allowed" if ded.sec_80ccd_1b > 0 else "Not claimed"))
    else:
        add_item("80CCD(1B)", "Additional NPS Contribution (Self)", "80CCD1B", ded.sec_80ccd_1b, elig_1b, 0.0,
                 "Disallowed under New Regime" if ded.sec_80ccd_1b > 0 else "Not available in New Regime")

    # 80CCD(2) / Sec 124(2) - ALLOWED IN BOTH REGIMES!
    if regime == "New":
        nps_pct = 0.14  # Finance (No. 2) Act 2024: raised to 14% for all employees under New Regime
        pct_note = "14% of Basic + DA"
    else:
        nps_pct = 0.14 if profile.is_govt_employee else 0.10
        pct_note = "14% of Basic + DA (Govt)" if profile.is_govt_employee else "10% of Basic + DA (Non-Govt)"
    nps_cap = round(nps_pct * salary_for_nps, 2) if salary_for_nps > 0 else 0.0
    elig_2 = min(ded.sec_80ccd_2, nps_cap) if (ded.sec_80ccd_2 > 0 and salary_for_nps > 0) else 0.0
    if ded.sec_80ccd_2 > 0 and salary_for_nps == 0:
        reason_2 = "Requires Salary (Basic + DA) to compute eligible %"
    elif ded.sec_80ccd_2 > nps_cap:
        reason_2 = f"Allowed in both regimes; capped at {pct_note} (₹{nps_cap:,.0f})"
    elif ded.sec_80ccd_2 > 0:
        reason_2 = f"Allowed under {regime} Regime (within {pct_note})"
    else:
        reason_2 = f"Allowed in both regimes (up to {pct_note})"
    add_item("80CCD(2)", "Employer NPS Contribution", "80CCD2", ded.sec_80ccd_2, elig_2, elig_2, reason_2)

    # 80E / Sec 129
    if regime == "Old":
        add_item("80E", "Interest on Higher Education Loan", "80E", ded.sec_80e, ded.sec_80e, ded.sec_80e,
                 "Allowed (no monetary cap)" if ded.sec_80e > 0 else "Not claimed")
    else:
        add_item("80E", "Interest on Higher Education Loan", "80E", ded.sec_80e, ded.sec_80e, 0.0,
                 "Disallowed under New Regime" if ded.sec_80e > 0 else "Not available in New Regime")

    # 80TTA / 80TTB / Sec 153
    if is_senior_resident:
        ttb_claimed = (other_sources.savings_bank_interest + other_sources.fd_interest) if ded.sec_80tta_ttb_auto else ded.sec_80ttb_manual
        ttb_cap = 50_000.0
        elig_ttb = min(ttb_claimed, ttb_cap)
        if regime == "Old":
            add_item("80TTB", "Interest on Deposits (Senior Citizen)", "80TTB", ttb_claimed, elig_ttb, elig_ttb,
                     "Capped at ₹50,000" if ttb_claimed > ttb_cap else ("Allowed" if ttb_claimed > 0 else "Nil"))
        else:
            add_item("80TTB", "Interest on Deposits (Senior Citizen)", "80TTB", ttb_claimed, elig_ttb, 0.0,
                     "Disallowed under New Regime" if ttb_claimed > 0 else "Not available in New Regime")
    else:
        tta_claimed = other_sources.savings_bank_interest if ded.sec_80tta_ttb_auto else ded.sec_80tta_manual
        tta_cap = 10_000.0
        elig_tta = min(tta_claimed, tta_cap)
        if regime == "Old":
            add_item("80TTA", "Savings Bank Interest Deduction", "80TTA", tta_claimed, elig_tta, elig_tta,
                     "Capped at ₹10,000" if tta_claimed > tta_cap else ("Allowed" if tta_claimed > 0 else "Nil"))
        else:
            add_item("80TTA", "Savings Bank Interest Deduction", "80TTA", tta_claimed, elig_tta, 0.0,
                     "Disallowed under New Regime" if tta_claimed > 0 else "Not available in New Regime")

    # Other Deductions (80DD/80DDB/80U)
    if regime == "Old":
        add_item("Other", ded.other_deductions_label or "Other Chapter VI-A Deductions", "80U_other",
                 ded.other_deductions, ded.other_deductions, ded.other_deductions,
                 "Allowed (verify supporting certificates)" if ded.other_deductions > 0 else "Not claimed")
    else:
        add_item("Other", ded.other_deductions_label or "Other Chapter VI-A Deductions", "80U_other",
                 ded.other_deductions, ded.other_deductions, 0.0,
                 "Disallowed under New Regime" if ded.other_deductions > 0 else "Not available in New Regime")

    # Compute subtotal before 80G to determine Adjusted GTI for 10% qualifying limit
    subtotal_allowed_before_80g = sum(i["allowed"] for i in items)
    adjusted_gti = max(0.0, normal_gti - subtotal_allowed_before_80g)

    # 80G / Sec 133
    rate_factor = 1.0 if ded.sec_80g_rate == 100 else 0.50
    if ded.sec_80g_qualifying_capped:
        qualifying = min(ded.sec_80g_amount, 0.10 * adjusted_gti)
    else:
        qualifying = ded.sec_80g_amount
    elig_80g = round(qualifying * rate_factor, 2)
    if regime == "Old":
        reason_g = (
            f"{ded.sec_80g_rate}% deduction" + (" (10% Adj. GTI cap applied)" if ded.sec_80g_qualifying_capped and ded.sec_80g_amount > 0.10 * adjusted_gti else "")
            if ded.sec_80g_amount > 0 else "Not claimed"
        )
        add_item("80G", f"Charitable Donations ({ded.sec_80g_rate}%)", "80G", ded.sec_80g_amount, elig_80g, elig_80g, reason_g)
    else:
        add_item("80G", f"Charitable Donations ({ded.sec_80g_rate}%)", "80G", ded.sec_80g_amount, elig_80g, 0.0,
                 "Disallowed under New Regime" if ded.sec_80g_amount > 0 else "Not available in New Regime")

    total_claimed = sum(i["claimed"] for i in items)
    raw_allowed = sum(i["allowed"] for i in items)
    # Chapter VI-A deductions CANNOT exceed normal-rate GTI (excluding special-rate CG)
    final_allowed = min(raw_allowed, max(0.0, normal_gti))
    cap_warning = None
    if raw_allowed > max(0.0, normal_gti):
        cap_warning = (
            f"Total deductions (₹{raw_allowed:,.0f}) capped at normal-rate Gross Total Income (₹{max(0.0, normal_gti):,.0f}); "
            "deductions cannot be claimed against special-rate capital gains (111A/112/112A)."
        )

    return {
        "items": items,
        "total_claimed": round(total_claimed, 2),
        "raw_allowed": round(raw_allowed, 2),
        "total_allowed": round(final_allowed, 2),
        "adjusted_gti": round(adjusted_gti, 2),
        "cap_warning": cap_warning,
    }
