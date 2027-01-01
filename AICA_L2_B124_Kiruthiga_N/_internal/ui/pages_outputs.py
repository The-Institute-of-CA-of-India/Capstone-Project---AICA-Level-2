"""Output pages: Tax Computation, Old vs New Regime, Advance Tax & Interest, and Reports."""

from __future__ import annotations

import streamlit as st

from core.advance_tax import compute_advance_tax_and_interest
from core.formatters import format_inr
from core.models import TaxCase, TaxPaymentItem
from core.tax_rules import SECTION_MAP, cite
from reports.excel_report import generate_excel_report
from reports.pdf_report import generate_pdf_report
from ui.styles import kpi_card, render_page_header


def render_tax_computation(
    case: TaxCase,
    comparison: dict,
    selected_regime: str,
    adv_tax_old: dict | None = None,
    adv_tax_new: dict | None = None,
):
    old_res = comparison["old"]
    new_res = comparison["new"]
    meta = comparison["metadata"]
    tp = case.profile.tax_period
    rec = comparison["recommended_regime"]

    # Inline credit & filing date controls so 234A/234F update right here
    render_page_header(
        "Tax Computation – Old vs New Regime (Side-by-Side)",
        f"Complete deterministic computation for both regimes on one page ({meta['legislation']}).",
        badges=[
            f"Recommended: {rec} Regime",
            f"Tax Savings: {format_inr(comparison['tax_savings'])}",
        ],
    )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        case.credits.tds = c1.number_input("TDS Deducted (₹)", min_value=0.0, value=float(case.credits.tds), step=5_000.0, key="tc_tds")
        case.credits.tcs = c2.number_input("TCS Collected (₹)", min_value=0.0, value=float(case.credits.tcs), step=1_000.0, key="tc_tcs")
        default_due = meta["default_due_date_audit"] if case.profile.is_audit_case else meta["default_due_date_non_audit"]
        case.profile.return_due_date = c3.date_input("Return Due Date", value=case.profile.return_due_date or default_due, key="tc_due")
        case.profile.expected_filing_date = c4.date_input("Expected / Actual Filing Date", value=case.profile.expected_filing_date or default_due, key="tc_file")

    # Compute interest/234F fresh for both regimes using current inline dates/credits
    at_old = compute_advance_tax_and_interest(case, old_res)
    at_new = compute_advance_tax_and_interest(case, new_res)

    st.success(f"### ✅ Recommended Regime: **{rec} Tax Regime** — Saves **{format_inr(comparison['tax_savings'])}** in total tax liability.")
    if comparison.get("business_note"):
        st.info(comparison["business_note"])

    rows = [
        ("1. Income from Salary", old_res["salary"]["taxable_salary"], new_res["salary"]["taxable_salary"], cite("standard_deduction", tp)),
        ("2. Income from House Property", old_res["house_property"]["taxable_hp_income"], new_res["house_property"]["taxable_hp_income"], cite("hp_deductions", tp)),
        ("3. Business or Professional Income", old_res["business"]["taxable_business_income"], new_res["business"]["taxable_business_income"], cite("presumptive", tp)),
        ("4. Capital Gains (incl. Special Rate)", old_res["capital_gains"]["total_capital_gains_gti"], new_res["capital_gains"]["total_capital_gains_gti"], cite("ltcg_equity", tp)),
        ("5. Income from Other Sources", old_res["other_sources"]["total_other_sources"], new_res["other_sources"]["total_other_sources"], cite("family_pension", tp)),
        ("6. Gross Total Income (GTI)", old_res["gross_total_income"], new_res["gross_total_income"], ""),
        ("7. Less: Eligible Deductions", -old_res["total_deductions"], -new_res["total_deductions"], "Chapter VI-A / 2025 Act"),
        ("8. Total Taxable Income (Rounded ₹10)", old_res["total_taxable_income"], new_res["total_taxable_income"], cite("rounding", tp)),
        ("9. Tax on Normal-Rate Income (Slabs)", old_res["normal_tax"], new_res["normal_tax"], "Old Slabs vs Sec. 202 / 115BAC"),
        ("10. Tax on Special-Rate Capital Gains", old_res["special_cg_tax"], new_res["special_cg_tax"], "111A/112/112A or 196/197/198"),
        ("11. Less: Rebate", -old_res["rebate"], -new_res["rebate"], cite("rebate", tp)),
        ("12. Add: Surcharge (after Marginal Relief)", old_res["surcharge"], new_res["surcharge"], "10%/15%/25%/37% (15% cap CG/Div)"),
        ("13. Add: Health & Education Cess (4%)", old_res["cess"], new_res["cess"], "4% on Tax + Surcharge"),
        ("14. Total Tax Liability (Rounded ₹10)", old_res["total_tax_liability"], new_res["total_tax_liability"], cite("rounding", tp)),
        ("15. Less: TDS & TCS", -old_res["total_tds_tcs"], -new_res["total_tds_tcs"], ""),
        ("16. Less: Advance & Self-Assessment Tax Paid", -at_old["total_direct_paid"], -at_new["total_direct_paid"], ""),
        ("17. Add: Interest u/s 234A / Sec. 423", at_old["interest_234a"], at_new["interest_234a"], cite("234A", tp)),
        ("18. Add: Interest u/s 234B / Sec. 424", at_old["interest_234b"], at_new["interest_234b"], cite("234B", tp)),
        ("19. Add: Interest u/s 234C / Sec. 425", at_old["interest_234c"], at_new["interest_234c"], cite("234C", tp)),
        ("20. Add: Late Filing Fee u/s 234F / Sec. 428", at_old["fee_234f"], at_new["fee_234f"], cite("234F", tp)),
        ("21. Final Net Tax Payable / (Refund Due)", at_old["net_position_signed"], at_new["net_position_signed"], "Incl. Interest & 234F Fee"),
    ]
    st.dataframe(
        [
            {
                "Particulars": label,
                "Old Regime": format_inr(ov),
                "New Regime": format_inr(nv),
                "Statutory Reference": ref,
            }
            for label, ov, nv, ref in rows
        ],
        width="stretch",
        hide_index=True,
        height=760,
    )

    if at_new["triggered_234f"] or at_old["triggered_234f"]:
        st.warning(
            f"**Late Filing Fee ({at_new['labels']['sec_234f']}):** "
            f"Old Regime = {format_inr(at_old['fee_234f'])} | New Regime = {format_inr(at_new['fee_234f'])}. "
            f"{at_new['fee_234f_note']}"
        )

    # Side-by-side KPI strip for both regimes
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Old Regime – Final Position",
                 format_inr(at_old["final_tax_payable"] if at_old["final_tax_payable"] > 0 else -at_old["refund_due"]),
                 "Payable" if at_old["final_tax_payable"] > 0 else "Refund Due",
                 "red" if at_old["final_tax_payable"] > 0 else "green")
    with k2:
        kpi_card("New Regime – Final Position",
                 format_inr(at_new["final_tax_payable"] if at_new["final_tax_payable"] > 0 else -at_new["refund_due"]),
                 "Payable" if at_new["final_tax_payable"] > 0 else "Refund Due",
                 "red" if at_new["final_tax_payable"] > 0 else "green")
    with k3:
        kpi_card("Rebate (Old / New)", f"{format_inr(old_res['rebate'])} / {format_inr(new_res['rebate'])}", "Sec. 87A / Sec. 156")
    with k4:
        kpi_card("Eff. Tax Rate (Old / New)", f"{old_res['effective_tax_rate_pct']}% / {new_res['effective_tax_rate_pct']}%", "Total Tax / GTI")

    # Side-by-side Slab Breakdowns
    st.markdown("#### Normal-Rate Slab Tax Breakdown (Side-by-Side)")
    sc1, sc2 = st.columns(2)
    with sc1:
        st.markdown("**Old Regime Slabs**")
        st.dataframe(
            [{"Slab": r["slab"], "Rate": f"{r['rate_pct']:.0f}%", "Taxable": format_inr(r["taxable_amount"]), "Tax": format_inr(r["tax"])} for r in old_res["slab_breakdown"]],
            width="stretch",
            hide_index=True,
        )
    with sc2:
        st.markdown("**New Regime Slabs**")
        st.dataframe(
            [{"Slab": r["slab"], "Rate": f"{r['rate_pct']:.0f}%", "Taxable": format_inr(r["taxable_amount"]), "Tax": format_inr(r["tax"])} for r in new_res["slab_breakdown"]],
            width="stretch",
            hide_index=True,
        )

    if old_res["special_cg_gti"] > 0 or new_res["special_cg_gti"] > 0:
        st.markdown("#### Special-Rate Capital Gains Tax Breakdown (Both Regimes)")
        cg1, cg2 = st.columns(2)
        with cg1:
            st.markdown("**Old Regime**")
            st.dataframe(
                [{"Category": r["label"], "Taxable Gain": format_inr(r["amount"]), "Rate": r["rate"], "Tax": format_inr(r["tax"])} for r in old_res["special_cg_breakdown"]],
                width="stretch",
                hide_index=True,
            )
        with cg2:
            st.markdown("**New Regime**")
            st.dataframe(
                [{"Category": r["label"], "Taxable Gain": format_inr(r["amount"]), "Rate": r["rate"], "Tax": format_inr(r["tax"])} for r in new_res["special_cg_breakdown"]],
                width="stretch",
                hide_index=True,
            )

    all_warnings = list(dict.fromkeys(old_res["warnings"] + new_res["warnings"]))
    for w in all_warnings:
        st.warning(w)


def render_regime_comparison(case: TaxCase, comparison: dict):
    old_res, new_res = comparison["old"], comparison["new"]
    rec = comparison["recommended_regime"]
    render_page_header(
        "Old vs New Tax Regime Comparison",
        f"Executive client summary under {comparison['metadata']['legislation']}.",
        badges=[f"Recommended: {rec} Regime", f"Annual Tax Savings: {format_inr(comparison['tax_savings'])}"],
    )

    st.success(f"### ✅ Recommended Regime: **{rec} Tax Regime** — Saves **{format_inr(comparison['tax_savings'])}** in total tax liability.")
    if comparison.get("business_note"):
        st.info(comparison["business_note"])

    rows = [
        ("Gross Total Income", old_res["gross_total_income"], new_res["gross_total_income"]),
        ("Exemptions (Salary / Family Pension)", old_res["total_exemptions"], new_res["total_exemptions"]),
        ("Deductions (Chapter VI-A / 2025 Act)", old_res["total_deductions"], new_res["total_deductions"]),
        ("Total Taxable Income", old_res["total_taxable_income"], new_res["total_taxable_income"]),
        ("Income Tax (Normal + Special CG)", old_res["tax_before_rebate"], new_res["tax_before_rebate"]),
        ("Less: Rebate (Sec. 87A / Sec. 156)", old_res["rebate"], new_res["rebate"]),
        ("Add: Surcharge (after Marginal Relief)", old_res["surcharge"], new_res["surcharge"]),
        ("Add: Health & Education Cess (4%)", old_res["cess"], new_res["cess"]),
        ("Total Tax Liability", old_res["total_tax_liability"], new_res["total_tax_liability"]),
        ("Less: TDS / TCS", old_res["total_tds_tcs"], new_res["total_tds_tcs"]),
        ("Net Tax Payable / (Refundable)", old_res["net_tax_payable"], new_res["net_tax_payable"]),
    ]

    def _diff_label(ov, nv):
        d = nv - ov
        if abs(d) < 1:
            return "—"
        return f"New {'lower' if d < 0 else 'higher'} by {format_inr(abs(d))}"

    st.dataframe(
        [{"Particulars": lbl, "Old Regime": format_inr(ov), "New Regime": format_inr(nv), "Comparison": _diff_label(ov, nv)} for lbl, ov, nv in rows],
        width="stretch",
        hide_index=True,
    )


def render_advance_tax(case: TaxCase, comparison: dict, adv_tax: dict, selected_regime: str):
    meta = comparison["metadata"]
    render_page_header(
        "Advance Tax, Interest & Late Fee Calculator",
        f"Instalment schedule ({'Presumptive – 15 March' if adv_tax['is_presumptive'] else 'Ordinary – 4 Instalments'}), statutory interest & Sec. 234F/428 fee.",
        badges=[f"Regime: {selected_regime}", adv_tax["labels"]["sec_234b"], adv_tax["labels"]["sec_234c"], adv_tax["labels"]["sec_234f"]],
    )

    with st.container(border=True):
        st.markdown("##### Return Filing Dates & Credits")
        f1, f2, f3, f4 = st.columns(4)
        case.credits.tds = f1.number_input("TDS (₹)", min_value=0.0, value=float(case.credits.tds), step=5_000.0, key="at_tds")
        case.credits.tcs = f2.number_input("TCS (₹)", min_value=0.0, value=float(case.credits.tcs), step=1_000.0, key="at_tcs")
        default_due = meta["default_due_date_audit"] if case.profile.is_audit_case else meta["default_due_date_non_audit"]
        case.profile.return_due_date = f3.date_input("Return Due Date", value=case.profile.return_due_date or default_due, key="at_due")
        case.profile.expected_filing_date = f4.date_input("Expected / Actual Filing Date", value=case.profile.expected_filing_date or default_due, key="at_file")

    with st.container(border=True):
        ph1, ph2 = st.columns([3, 1])
        ph1.markdown("##### Actual Advance Tax / Self-Assessment Payments")
        if ph2.button("➕ Add Payment"):
            case.credits.payments.append(TaxPaymentItem(payment_date=meta["instalment_dates"][0][1], amount=0.0, payment_type="Advance Tax"))
            st.rerun()

        del_p = None
        for idx, pay in enumerate(case.credits.payments):
            pc1, pc2, pc3, pc4, pc5 = st.columns([1.8, 1.8, 1.8, 2.2, 0.6])
            pay.payment_date = pc1.date_input("Payment Date", value=pay.payment_date, key=f"pay_dt_{idx}")
            pay.amount = pc2.number_input("Amount (₹)", min_value=0.0, value=float(pay.amount), step=5_000.0, key=f"pay_amt_{idx}")
            pay.payment_type = pc3.selectbox("Type", ["Advance Tax", "Self-Assessment Tax"], index=0 if pay.payment_type == "Advance Tax" else 1, key=f"pay_typ_{idx}")
            pay.challan_note = pc4.text_input("Challan / BSR Note", value=pay.challan_note, key=f"pay_nt_{idx}")
            if pc5.button("🗑️", key=f"pay_del_{idx}"):
                del_p = idx
        if del_p is not None:
            case.credits.payments.pop(del_p)
            st.rerun()

    if adv_tax["exemption_reason"]:
        st.success(adv_tax["exemption_reason"])

    # Summary KPIs
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        kpi_card("Assessed Tax", format_inr(adv_tax["assessed_tax"]), f"Total Tax: {format_inr(adv_tax['total_tax_liability'])}")
    with k2:
        kpi_card("Int. – Delay Filing", format_inr(adv_tax["interest_234a"]), adv_tax["labels"]["sec_234a"], "red" if adv_tax["interest_234a"] > 0 else "")
    with k3:
        kpi_card("Int. – Adv. Tax Default", format_inr(adv_tax["interest_234b"]), adv_tax["labels"]["sec_234b"], "red" if adv_tax["interest_234b"] > 0 else "")
    with k4:
        kpi_card("Int. – Deferment", format_inr(adv_tax["interest_234c"]), adv_tax["labels"]["sec_234c"], "red" if adv_tax["interest_234c"] > 0 else "")
    with k5:
        kpi_card("Late Filing Fee", format_inr(adv_tax["fee_234f"]), adv_tax["labels"]["sec_234f"], "amber" if adv_tax["fee_234f"] > 0 else "")

    st.markdown("#### Instalment-wise Schedule & Deferment Interest (234C / Sec. 425)")
    st.dataframe(
        [
            {
                "Instalment": r["instalment"],
                "Due Date": r["due_date"].strftime("%d-%b-%Y"),
                "Target %": f"{r['target_pct']}%",
                "Safe Harbour": f"{r['safe_harbour_pct']}%",
                "Cum. Target": format_inr(r["cumulative_target"]),
                "Incremental Due": format_inr(r["incremental_target"]),
                "Cum. Paid": format_inr(r["cumulative_paid"]),
                "Shortfall": format_inr(r["shortfall"]),
                "Excess": format_inr(r["excess"]),
                "Months": r["months"],
                "Interest": format_inr(r["interest_234c"]),
            }
            for r in adv_tax["instalments"]
        ],
        width="stretch",
        hide_index=True,
    )

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown(f"#### {adv_tax['labels']['sec_234b']} Workings")
        st.caption(f"90% Threshold: {format_inr(adv_tax['ninety_pct_threshold'])} | Advance Tax Paid: {format_inr(adv_tax['advance_tax_paid'])}")
        if adv_tax["workings_234b"]:
            st.dataframe(
                [{"Period": w["period"], "Shortfall Base (₹100 floor)": format_inr(w["base_shortfall"]), "Months": w["months"], "Rate": w["rate"], "Interest": format_inr(w["interest"])} for w in adv_tax["workings_234b"]],
                width="stretch",
                hide_index=True,
            )
        else:
            st.success("No interest triggered under Section 234B / Section 424.")

    with col_b:
        st.markdown(f"#### {adv_tax['labels']['sec_234a']} & {adv_tax['labels']['sec_234f']}")
        st.caption(f"Due Date: {adv_tax['due_date'].strftime('%d-%b-%Y')} | Filing Date: {adv_tax['filing_date'].strftime('%d-%b-%Y')}")
        if adv_tax["triggered_234a"]:
            st.warning(
                f"234A/423 Delay of **{adv_tax['months_234a']} month(s)** on unpaid tax base **{format_inr(adv_tax['base_234a'])}** "
                f"@ 1% p.m. = **{format_inr(adv_tax['interest_234a'])}**."
            )
        else:
            st.success("234A/423: Nil interest.")
        if adv_tax["triggered_234f"]:
            st.warning(f"234F/428 Late Filing Fee: **{format_inr(adv_tax['fee_234f'])}** — {adv_tax['fee_234f_note']}")
        else:
            st.success(f"234F/428 Late Filing Fee: Nil — {adv_tax['fee_234f_note']}")

    final_val = adv_tax["final_tax_payable"]
    if final_val > 0:
        st.error(
            f"### Final Net Tax Payable (incl. Interest {format_inr(adv_tax['total_interest'])} + Fee 234F/428 {format_inr(adv_tax['fee_234f'])}): **{format_inr(final_val)}**"
        )
    else:
        st.success(
            f"### Net Refund Due: **{format_inr(adv_tax['refund_due'])}**  "
            f"(Interest: {format_inr(adv_tax['total_interest'])}, Fee 234F/428: {format_inr(adv_tax['fee_234f'])})"
        )

    for n in adv_tax["notes"]:
        st.caption(f"ℹ️ {n}")


def render_reports(
    case: TaxCase,
    comparison: dict,
    adv_tax: dict,
    selected_regime: str,
    adv_tax_old: dict | None = None,
    adv_tax_new: dict | None = None,
):
    render_page_header(
        "Reports & Statutory Exports",
        "Download polished CA-ready PDF Computation Statement (with all 5 heads detailed!) and 9-sheet Excel workbook.",
        badges=["PDF (ReportLab)", "Excel (9 Worksheets)", f"Regime: {selected_regime}"],
    )

    safe_name = "".join(ch if ch.isalnum() else "_" for ch in case.profile.name).strip("_") or "Taxpayer"
    pdf_bytes = generate_pdf_report(case, comparison, adv_tax, selected_regime)
    xlsx_bytes = generate_excel_report(case, comparison, adv_tax, selected_regime)

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.markdown("### 📄 PDF Tax Computation Report")
            st.write("Includes taxpayer details, **detailed workings for all 5 income heads**, deductions, side-by-side Old vs New comparison, advance tax schedule, interest (234A/B/C), late filing fee (234F/428), final payable/refund, and statutory references.")
            st.download_button(
                "⬇️ Download PDF Report",
                data=pdf_bytes,
                file_name=f"CATaxEdge_{safe_name}_{selected_regime}.pdf",
                mime="application/pdf",
                width="stretch",
                type="primary",
            )

    with c2:
        with st.container(border=True):
            st.markdown("### 📊 Excel Working Workbook (.xlsx)")
            st.write("Includes 9 formatted worksheets: Tax Comparison, Salary, House Property, Business & Profession, Capital Gains, Other Sources, Deductions, Advance Tax/Interest/234F, and Statutory Mapping.")
            st.download_button(
                "⬇️ Download Excel Workbook",
                data=xlsx_bytes,
                file_name=f"CATaxEdge_{safe_name}_{selected_regime}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
                type="primary",
            )

    st.markdown("#### Quick Reference: Income-tax Act, 1961 vs Income-tax Act, 2025 Mapping")
    st.dataframe(
        [
            {"Provision": m.topic, "IT Act, 1961": m.act_1961, "IT Act, 2025": m.act_2025, "Verified": "Yes" if m.verified else "Verify", "Notes": m.notes}
            for m in SECTION_MAP.values()
        ],
        width="stretch",
        hide_index=True,
    )
