"""Advance Tax instalment schedule & interest engine (234A/B/C and 423/424/425)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import List

from core.formatters import calculate_age_on_date, round_down_100, round_to_10
from core.models import TaxCase, TaxPaymentItem
from core.tax_rules import (
    ADVANCE_TAX_THRESHOLD,
    INTEREST_RATE_MONTHLY,
    get_period_metadata,
)


def _calendar_months_from_first(start_date: date, end_date: date) -> int:
    """Count English calendar months (or part thereof) from start_date (1st of month) to end_date inclusive."""
    if end_date < start_date:
        return 0
    return (end_date.year - start_date.year) * 12 + (end_date.month - start_date.month) + 1


def compute_advance_tax_and_interest(
    case: TaxCase,
    regime_result: dict,
    expected_filing_date: date | None = None,
    return_due_date: date | None = None,
) -> dict:
    """Compute Advance Tax instalments and interest u/s 234A/B/C (1961 Act) / 423/424/425 (2025 Act)."""
    profile = case.profile
    meta = get_period_metadata(profile.tax_period)
    age = calculate_age_on_date(profile.dob, meta["age_as_on"]) if profile.dob else 0

    due_date = return_due_date or profile.return_due_date or (
        meta["default_due_date_audit"] if profile.is_audit_case else meta["default_due_date_non_audit"]
    )
    filing_date = expected_filing_date or profile.expected_filing_date or due_date

    total_tax = regime_result["total_tax_liability"]
    tds = regime_result["tds"]
    tcs = regime_result["tcs"]
    assessed_tax = max(0.0, total_tax - tds - tcs)

    # Check senior citizen exemption (Sec 207(2) of 1961 Act / 2025 Act equivalent)
    has_biz = profile.has_business_income or regime_result["business"]["taxable_business_income"] > 0
    is_senior_exempt = (
        profile.category == "Individual"
        and profile.residential_status == "Resident"
        and age >= 60
        and not has_biz
    )
    is_below_threshold = assessed_tax < ADVANCE_TAX_THRESHOLD
    is_presumptive = bool(regime_result["business"]["is_presumptive"])

    advance_tax_applicable = (not is_senior_exempt) and (not is_below_threshold)

    exemption_reason = None
    if is_senior_exempt:
        exemption_reason = (
            "Resident Senior Citizen (age ≥ 60) with NO business/professional income is exempt from paying Advance Tax "
            "(Sec. 207(2) / 2025 Act equivalent). Self-assessment tax may be paid before filing return."
        )
    elif is_below_threshold:
        exemption_reason = (
            f"Net tax after TDS/TCS (₹{assessed_tax:,.0f}) is below the ₹10,000 threshold for Advance Tax."
        )

    # Separate payments into Advance Tax (paid on/before 31 March of tax year) vs Post-Year (Self-Assessment)
    period_end = meta["period_end"]
    all_payments: List[TaxPaymentItem] = sorted(
        [p for p in case.credits.payments if p.amount > 0],
        key=lambda x: x.payment_date,
    )
    adv_payments = [p for p in all_payments if p.payment_date <= period_end and p.payment_type == "Advance Tax"]
    # Also treat any payment made on/before period_end as reducing 234B/234C if labeled Advance Tax
    post_year_payments = [p for p in all_payments if p not in adv_payments]

    total_adv_paid = sum(p.amount for p in adv_payments)
    total_post_year_paid = sum(p.amount for p in post_year_payments)
    total_tax_paid_direct = total_adv_paid + total_post_year_paid

    # Instalment schedule
    schedule_defs = [meta["presumptive_instalment"]] if is_presumptive else meta["instalment_dates"]
    instalment_rows: List[dict] = []
    prev_target = 0.0
    interest_234c_total = 0.0

    for label, inst_date, target_pct, safe_pct, months in schedule_defs:
        cum_target = round(assessed_tax * target_pct, 2) if advance_tax_applicable else 0.0
        incremental_due = max(0.0, cum_target - prev_target)
        prev_target = cum_target

        cum_paid_by_date = sum(p.amount for p in adv_payments if p.payment_date <= inst_date)
        shortfall_vs_target = max(0.0, cum_target - cum_paid_by_date)
        excess_paid = max(0.0, cum_paid_by_date - cum_target)

        # 234C safe-harbour check (12% for Jun, 36% for Sep)
        safe_threshold = assessed_tax * safe_pct
        if advance_tax_applicable and cum_paid_by_date < safe_threshold:
            shortfall_base = round_down_100(shortfall_vs_target)
            inst_interest = round(shortfall_base * INTEREST_RATE_MONTHLY * months, 2)
        else:
            shortfall_base = 0.0
            inst_interest = 0.0

        interest_234c_total += inst_interest
        instalment_rows.append(
            {
                "instalment": label,
                "due_date": inst_date,
                "target_pct": int(target_pct * 100),
                "safe_harbour_pct": int(safe_pct * 100),
                "cumulative_target": cum_target,
                "incremental_target": incremental_due,
                "cumulative_paid": cum_paid_by_date,
                "shortfall": shortfall_vs_target,
                "excess": excess_paid,
                "shortfall_rounded_100": shortfall_base,
                "months": months if inst_interest > 0 else 0,
                "interest_234c": inst_interest,
            }
        )

    # 234B / Sec 424 Interest calculation (with month-by-month reduction for post-year self-assessment payments)
    interest_start = meta["interest_start_date"]  # 1st April following the tax year
    ninety_pct_threshold = 0.90 * assessed_tax
    triggered_234b = advance_tax_applicable and (total_adv_paid < ninety_pct_threshold)

    workings_234b: List[dict] = []
    interest_234b_total = 0.0

    if triggered_234b:
        # Walk month by month from 1 April to filing_date
        if filing_date >= interest_start:
            running_paid = total_adv_paid
            total_months_234b = _calendar_months_from_first(interest_start, filing_date)
            cur_year, cur_month = interest_start.year, interest_start.month

            # Group consecutive months with identical balance for clean CA-style workings
            seg_start = date(cur_year, cur_month, 1)
            seg_months = 0
            seg_shortfall = round_down_100(max(0.0, assessed_tax - running_paid))

            for m_idx in range(total_months_234b):
                m_start = date(cur_year, cur_month, 1)
                # Next month start
                if cur_month == 12:
                    next_y, next_m = cur_year + 1, 1
                else:
                    next_y, next_m = cur_year, cur_month + 1
                m_end = date(next_y, next_m, 1) - timedelta(days=1)

                # Under Sec 234B(2), self-assessment tax paid DURING a month reduces shortfall from the NEXT month
                cur_shortfall = round_down_100(max(0.0, assessed_tax - running_paid))
                if cur_shortfall != seg_shortfall and seg_months > 0:
                    seg_int = round(seg_shortfall * INTEREST_RATE_MONTHLY * seg_months, 2)
                    interest_234b_total += seg_int
                    workings_234b.append(
                        {
                            "period": f"{seg_start.strftime('%b %Y')} – {(m_start - timedelta(days=1)).strftime('%b %Y')}",
                            "base_shortfall": seg_shortfall,
                            "months": seg_months,
                            "rate": "1% p.m.",
                            "interest": seg_int,
                        }
                    )
                    seg_start = m_start
                    seg_months = 0
                    seg_shortfall = cur_shortfall

                seg_months += 1

                # Apply self-assessment payments made during this month (takes effect from next month)
                paid_this_month = sum(
                    p.amount for p in post_year_payments if m_start <= p.payment_date <= min(m_end, filing_date)
                )
                running_paid += paid_this_month
                cur_year, cur_month = next_y, next_m

            if seg_months > 0 and seg_shortfall > 0:
                seg_int = round(seg_shortfall * INTEREST_RATE_MONTHLY * seg_months, 2)
                interest_234b_total += seg_int
                last_label = filing_date.strftime("%b %Y")
                period_str = seg_start.strftime("%b %Y") if seg_months == 1 else f"{seg_start.strftime('%b %Y')} – {last_label}"
                workings_234b.append(
                    {
                        "period": period_str,
                        "base_shortfall": seg_shortfall,
                        "months": seg_months,
                        "rate": "1% p.m.",
                        "interest": seg_int,
                    }
                )
        else:
            # Current calculation before 1 April of following year (projected)
            workings_234b.append(
                {
                    "period": f"From {interest_start.strftime('%d %b %Y')} (if unpaid)",
                    "base_shortfall": round_down_100(max(0.0, assessed_tax - total_adv_paid)),
                    "months": 0,
                    "rate": "1% p.m.",
                    "interest": 0.0,
                }
            )

    # 234A / Sec 423 Interest for delay in filing return beyond due date
    delay_start = due_date + timedelta(days=1)
    paid_on_or_before_due = sum(p.amount for p in all_payments if p.payment_date <= due_date)
    base_234a = round_down_100(max(0.0, assessed_tax - paid_on_or_before_due))
    triggered_234a = filing_date > due_date and base_234a > 0
    months_234a = _calendar_months_from_first(delay_start, filing_date) if triggered_234a else 0
    if triggered_234a and delay_start.day != 1:
        # Handle custom non-end-of-month due date conservatively
        months_234a = max(1, (filing_date.year - delay_start.year) * 12 + (filing_date.month - delay_start.month) + (1 if filing_date.day >= delay_start.day else 0))
    interest_234a_total = round(base_234a * INTEREST_RATE_MONTHLY * months_234a, 2) if triggered_234a else 0.0

    # 234F / Sec 428 Late Filing Fee for delay in filing return beyond due date
    total_taxable_income = regime_result["total_taxable_income"]
    basic_exemption = regime_result["basic_exemption"]
    triggered_234f = filing_date > due_date and total_taxable_income > basic_exemption
    if triggered_234f:
        fee_234f = 1_000.0 if total_taxable_income <= 500_000.0 else 5_000.0
        fee_234f_note = (
            f"Filed after due date ({due_date.strftime('%d-%b-%Y')}): "
            + ("₹1,000 fee (total income ≤ ₹5,00,000)." if total_taxable_income <= 500_000.0 else "₹5,000 fee (total income > ₹5,00,000).")
        )
    elif filing_date > due_date and total_taxable_income <= basic_exemption:
        fee_234f = 0.0
        fee_234f_note = (
            f"Nil — total income ({total_taxable_income:,.0f}) does not exceed basic exemption limit ({basic_exemption:,.0f}); "
            "verify if mandatory filing exceptions apply."
        )
    else:
        fee_234f = 0.0
        fee_234f_note = "Nil — return filed on or before due date."

    # Totals & rounding (Sec 288B style)
    total_interest_raw = interest_234a_total + interest_234b_total + interest_234c_total
    total_interest = round(total_interest_raw, 2)
    total_interest_and_fees = round(total_interest + fee_234f, 2)
    balance_advance_tax = max(0.0, assessed_tax - total_adv_paid)
    net_position_signed = round(assessed_tax - total_tax_paid_direct + total_interest_and_fees, 2)
    final_payable_incl_interest = round_to_10(max(0.0, net_position_signed))
    refund_due = round_to_10(max(0.0, -net_position_signed))

    notes = [
        "Note: Other statutory penalties (e.g., under-reporting/misreporting) and section-specific interests not covered above may apply separately depending on circumstances.",
    ]
    if regime_result["capital_gains"]["total_capital_gains_gti"] > 0 or regime_result["other_sources"]["dividend_income"] > 0:
        notes.append(
            "Proviso Exception (Sec. 234C / Sec. 425): Shortfall arising from unexpected Capital Gains or Dividend income may be exempt from deferment interest if paid in the remaining instalments (or by 31 March)."
        )

    return {
        "regime": regime_result["regime"],
        "tax_period": profile.tax_period,
        "labels": {
            "sec_234a": meta["sec_234a_label"],
            "sec_234b": meta["sec_234b_label"],
            "sec_234c": meta["sec_234c_label"],
            "sec_234f": meta["sec_234f_label"],
        },
        "total_tax_liability": total_tax,
        "tds": tds,
        "tcs": tcs,
        "assessed_tax": assessed_tax,
        "advance_tax_applicable": advance_tax_applicable,
        "is_presumptive": is_presumptive,
        "is_senior_exempt": is_senior_exempt,
        "exemption_reason": exemption_reason,
        "advance_tax_paid": total_adv_paid,
        "post_year_paid": total_post_year_paid,
        "total_direct_paid": total_tax_paid_direct,
        "balance_advance_tax": balance_advance_tax,
        "instalments": instalment_rows,
        "ninety_pct_threshold": ninety_pct_threshold,
        "triggered_234b": triggered_234b,
        "interest_234b": interest_234b_total,
        "workings_234b": workings_234b,
        "interest_234c": interest_234c_total,
        "due_date": due_date,
        "filing_date": filing_date,
        "base_234a": base_234a,
        "months_234a": months_234a,
        "triggered_234a": triggered_234a,
        "interest_234a": interest_234a_total,
        "triggered_234f": triggered_234f,
        "fee_234f": fee_234f,
        "fee_234f_note": fee_234f_note,
        "total_interest": total_interest,
        "total_interest_and_fees": total_interest_and_fees,
        "net_position_signed": net_position_signed,
        "final_tax_payable": final_payable_incl_interest,
        "refund_due": refund_due,
        "notes": notes,
        "payments_sorted": all_payments,
    }
