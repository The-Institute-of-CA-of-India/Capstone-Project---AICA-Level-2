"""Input pages: Taxpayer Details, Income Details (5 expandable heads), and Deductions."""

from __future__ import annotations

from datetime import date

import streamlit as st

from core.formatters import calculate_age_on_date, format_inr, validate_pan
from core.models import CapitalAssetItem, HousePropertyItem, TaxCase
from core.tax_rules import SUPPORTED_TAX_PERIODS, cite, get_period_metadata
from ui.styles import render_page_header


def render_taxpayer_details(case: TaxCase):
    p = case.profile
    meta = get_period_metadata(p.tax_period)
    render_page_header(
        "Taxpayer Details",
        "Basic profile, tax period selection, and automatic statutory legislation mapping.",
        badges=[meta["tax_period"], meta["legislation"]],
    )

    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        p.name = c1.text_input("Taxpayer Name", value=p.name, key="profile_name")
        p.category = c2.selectbox("Taxpayer Category", ["Individual", "HUF"], index=0 if p.category == "Individual" else 1, key="profile_category")
        p.pan = c3.text_input("PAN (e.g., ABCPS1234K)", value=p.pan, key="profile_pan").upper().strip()
        if p.pan and not validate_pan(p.pan):
            st.warning("PAN format should match `AAAAA9999A` (5 letters, 4 digits, 1 letter).")

        c4, c5, c6 = st.columns(3)
        p.dob = c4.date_input("Date of Birth", value=p.dob, min_value=date(1920, 1, 1), max_value=date.today(), key="profile_dob")
        p.residential_status = c5.selectbox(
            "Residential Status",
            ["Resident", "RNOR", "Non-Resident"],
            index=["Resident", "RNOR", "Non-Resident"].index(p.residential_status),
            key="profile_residential_status",
        )
        p.tax_period = c6.selectbox(
            "Financial Year / Tax Year",
            SUPPORTED_TAX_PERIODS,
            index=SUPPORTED_TAX_PERIODS.index(p.tax_period),
            key="profile_tax_period",
        )

        # Refresh metadata after potential period switch
        meta = get_period_metadata(p.tax_period)
        age = calculate_age_on_date(p.dob, meta["age_as_on"]) if p.dob else None

        c7, c8, c9 = st.columns(3)
        c7.metric("Calculated Age (as on 31 Mar)", f"{age} years" if age is not None else "—")
        c8.metric("Assessment Year", meta["ay_label"])
        c9.metric("Applicable Act", meta["act_short"])

        st.info(f"**Auto-Selected Primary Legislation:** {meta['legislation']}")

        f1, f2, f3 = st.columns(3)
        p.has_business_income = f1.checkbox("Has Business / Professional Income?", value=p.has_business_income, key="profile_has_business")
        p.is_govt_employee = f2.checkbox("Government Employee? (affects 80CCD(2) Old Regime cap)", value=p.is_govt_employee, key="profile_is_govt_employee")
        p.is_audit_case = f3.checkbox("Tax Audit Applicable? (sets due date to 31 Oct)", value=p.is_audit_case, key="profile_is_audit_case")


def render_income_details(case: TaxCase, comparison: dict, selected_regime: str):
    tp = case.profile.tax_period
    active = comparison[selected_regime.lower()]
    render_page_header(
        "Income Details – Five Heads of Income",
        "Enter income details inside each expandable section. Calculations update live for both regimes.",
        badges=[f"Active View: {selected_regime} Regime", f"GTI: {format_inr(active['gross_total_income'])}"],
    )

    # A. SALARY
    with st.expander(f"A. Income from Salary  —  Taxable ({selected_regime}): {format_inr(active['salary']['taxable_salary'])}", expanded=True):
        s = case.salary
        c1, c2, c3 = st.columns(3)
        s.basic_salary = c1.number_input("Basic Salary (₹)", min_value=0.0, value=float(s.basic_salary), step=10_000.0)
        s.da_forming_part = c2.number_input("DA – Forming Part of Salary (₹)", min_value=0.0, value=float(s.da_forming_part), step=5_000.0)
        s.da_not_forming_part = c3.number_input("DA – Not Forming Part (₹)", min_value=0.0, value=float(s.da_not_forming_part), step=5_000.0)

        c4, c5, c6 = st.columns(3)
        s.hra_received = c4.number_input("HRA Received (₹)", min_value=0.0, value=float(s.hra_received), step=5_000.0)
        s.rent_paid = c5.number_input("Actual Rent Paid (₹)", min_value=0.0, value=float(s.rent_paid), step=5_000.0)
        s.is_metro_city = c6.checkbox("Metro City? (Delhi/Mumbai/Kolkata/Chennai)", value=s.is_metro_city)

        c7, c8, c9 = st.columns(3)
        s.special_allowance = c7.number_input("Special Allowance (₹)", min_value=0.0, value=float(s.special_allowance), step=10_000.0)
        s.bonus_commission = c8.number_input("Bonus & Commission (₹)", min_value=0.0, value=float(s.bonus_commission), step=10_000.0)
        s.other_taxable_allowances = c9.number_input("Other Taxable Allowances (₹)", min_value=0.0, value=float(s.other_taxable_allowances), step=5_000.0)

        c10, c11, c12 = st.columns(3)
        s.perquisites = c10.number_input("Perquisites (₹)", min_value=0.0, value=float(s.perquisites), step=5_000.0)
        s.pension = c11.number_input("Pension (₹)", min_value=0.0, value=float(s.pension), step=5_000.0)
        s.other_salary_income = c12.number_input("Other Salary Income (₹)", min_value=0.0, value=float(s.other_salary_income), step=5_000.0)

        c13, c14, c15 = st.columns(3)
        s.gratuity_received = c13.number_input("Gratuity Received (₹)", min_value=0.0, value=float(s.gratuity_received), step=5_000.0)
        s.gratuity_exempt = c14.number_input("Gratuity Exempt Portion (₹)", min_value=0.0, value=float(s.gratuity_exempt), step=5_000.0)
        s.professional_tax = c15.number_input("Professional Tax Paid (₹, max ₹2,500)", min_value=0.0, value=float(s.professional_tax), step=200.0)

        c16, c17, c18 = st.columns(3)
        s.leave_encashment_received = c16.number_input("Leave Encashment Received (₹)", min_value=0.0, value=float(s.leave_encashment_received), step=5_000.0)
        s.leave_encashment_exempt = c17.number_input("Leave Encashment Exempt (₹)", min_value=0.0, value=float(s.leave_encashment_exempt), step=5_000.0)
        s.other_old_regime_exemptions = c18.number_input("Other Exemptions (LTA etc., Old only)", min_value=0.0, value=float(s.other_old_regime_exemptions), step=5_000.0)

        sal_old = comparison["old"]["salary"]
        sal_new = comparison["new"]["salary"]
        st.caption(
            f"**Summary:** Gross: {format_inr(sal_old['gross_salary'])}  |  "
            f"Eligible HRA ({sal_old['hra_breakdown']['rate_used']}): {format_inr(sal_old['hra_breakdown']['eligible_old_regime'])} ({cite('hra', tp)})  |  "
            f"Std Ded: ₹50,000 (Old) / ₹75,000 (New) ({cite('standard_deduction', tp)})  |  "
            f"Taxable: **{format_inr(sal_old['taxable_salary'])}** (Old) / **{format_inr(sal_new['taxable_salary'])}** (New)"
        )

    # B. HOUSE PROPERTY
    with st.expander(f"B. Income from House Property  —  Taxable ({selected_regime}): {format_inr(active['house_property']['taxable_hp_income'])}", expanded=False):
        b1, b2 = st.columns([1, 4])
        if b1.button("➕ Add Property"):
            case.properties.append(HousePropertyItem(label=f"Property {len(case.properties) + 1}"))
            st.rerun()
        b2.caption(f"Ref: {cite('hp_annual_value', tp)} | {cite('hp_deductions', tp)} (Max 2 Self-Occupied; SOP loan interest disallowed in New Regime).")

        to_remove = None
        for idx, prop in enumerate(case.properties):
            with st.container(border=True):
                h1, h2, h3, h4 = st.columns([3, 2, 1.5, 0.8])
                prop.label = h1.text_input("Property Name", value=prop.label, key=f"hp_lbl_{idx}")
                prop.property_type = h2.selectbox(
                    "Type",
                    ["Self-Occupied", "Let-Out", "Deemed Let-Out"],
                    index=["Self-Occupied", "Let-Out", "Deemed Let-Out"].index(prop.property_type),
                    key=f"hp_type_{idx}",
                )
                prop.ownership_pct = h3.number_input("Ownership %", min_value=0.0, max_value=100.0, value=float(prop.ownership_pct), key=f"hp_own_{idx}")
                if h4.button("🗑️", key=f"hp_del_{idx}", help="Remove property"):
                    to_remove = idx

                p1, p2, p3, p4 = st.columns(4)
                prop.annual_rental_income = p1.number_input("Annual Rent Received (₹)", min_value=0.0, value=float(prop.annual_rental_income), step=10_000.0, key=f"hp_rent_{idx}")
                prop.expected_rent = p2.number_input("Expected Rent / ALV (₹)", min_value=0.0, value=float(prop.expected_rent), step=10_000.0, key=f"hp_exp_{idx}")
                prop.municipal_taxes_paid = p3.number_input("Municipal Taxes Paid (₹)", min_value=0.0, value=float(prop.municipal_taxes_paid), step=1_000.0, key=f"hp_muni_{idx}")
                prop.housing_loan_interest = p4.number_input("Housing Loan Interest (₹)", min_value=0.0, value=float(prop.housing_loan_interest), step=5_000.0, key=f"hp_int_{idx}")
                if prop.property_type == "Self-Occupied":
                    prop.sop_interest_cap_30k = st.checkbox("Loan for repair/pre-1999 (₹30,000 cap instead of ₹2L)?", value=prop.sop_interest_cap_30k, key=f"hp_30k_{idx}")

        if to_remove is not None:
            case.properties.pop(to_remove)
            st.rerun()

        hp_rows = active["house_property"]["properties"]
        if hp_rows:
            st.dataframe(
                [
                    {
                        "Property": r["label"],
                        "Effective Type": r["effective_type"],
                        "GAV": format_inr(r["gav"]),
                        "NAV": format_inr(r["nav"]),
                        "30% Std Ded": format_inr(r["std_deduction_30pct"]),
                        "Interest Allowed": format_inr(r["interest_allowed"]),
                        "Income / (Loss)": format_inr(r["income_or_loss"]),
                    }
                    for r in hp_rows
                ],
                width="stretch",
                hide_index=True,
            )
        for w in active["house_property"]["warnings"]:
            st.warning(w)

    # C. BUSINESS OR PROFESSION
    with st.expander(f"C. Profits & Gains from Business or Profession  —  Taxable: {format_inr(active['business']['taxable_business_income'])}", expanded=False):
        b = case.business
        b.mode = st.radio("Computation Mode", ["Detailed", "Direct", "Presumptive"], index=["Detailed", "Direct", "Presumptive"].index(b.mode), horizontal=True)
        b.is_presumptive = (b.mode == "Presumptive")

        if b.mode == "Direct":
            b.direct_final_income = st.number_input("Direct Taxable Business / Professional Income (₹)", min_value=0.0, value=float(b.direct_final_income), step=10_000.0)
        elif b.mode == "Presumptive":
            st.caption(f"Ref: {cite('presumptive', tp)} — Eligible taxpayers pay Advance Tax in a single 100% instalment by 15 March.")
            pr1, pr2 = st.columns(2)
            b.presumptive_type = pr1.selectbox("Scheme", ["44AD - Business", "44ADA - Profession"], index=0 if "44AD" in b.presumptive_type and "ADA" not in b.presumptive_type else 1)
            b.declared_profit_override = pr2.number_input("Declared Profit (leave 0 for statutory min %)", min_value=0.0, value=float(b.declared_profit_override), step=10_000.0)
            pr3, pr4 = st.columns(2)
            b.gross_receipts_digital = pr3.number_input("Digital / Bank Turnover or Receipts (₹)", min_value=0.0, value=float(b.gross_receipts_digital), step=50_000.0)
            b.gross_receipts_cash = pr4.number_input("Cash Turnover or Receipts (₹)", min_value=0.0, value=float(b.gross_receipts_cash), step=10_000.0)
        else:
            d1, d2, d3 = st.columns(3)
            b.net_profit_pl = d1.number_input("Net Profit as per P&L (₹)", value=float(b.net_profit_pl), step=10_000.0)
            b.depreciation_book = d2.number_input("Add: Book Depreciation (₹)", min_value=0.0, value=float(b.depreciation_book), step=5_000.0)
            b.depreciation_it_act = d3.number_input("Less: IT Act Depreciation (₹)", min_value=0.0, value=float(b.depreciation_it_act), step=5_000.0)
            d4, d5, d6 = st.columns(3)
            b.disallowable_expenses = d4.number_input("Add: Disallowable Expenses (₹)", min_value=0.0, value=float(b.disallowable_expenses), step=5_000.0)
            b.allowable_deductions = d5.number_input("Less: Allowable Deductions (₹)", min_value=0.0, value=float(b.allowable_deductions), step=5_000.0)
            b.other_business_income = d6.number_input("Add: Other Business Income (₹)", min_value=0.0, value=float(b.other_business_income), step=5_000.0)

        for w in active["business"]["warnings"]:
            st.warning(w)

    # D. CAPITAL GAINS
    with st.expander(f"D. Capital Gains  —  Total in GTI: {format_inr(active['capital_gains']['total_capital_gains_gti'])}", expanded=False):
        cg = case.capital_gains
        st.markdown("**Quick Equity Summary (STT-Paid Listed Shares / Equity MF)**")
        eq1, eq2, eq3, eq4 = st.columns(4)
        cg.equity_stcg_111a_direct = eq1.number_input("Equity STCG (111A / 196) – 20%", value=float(cg.equity_stcg_111a_direct), step=10_000.0)
        cg.equity_ltcg_112a_direct = eq2.number_input("Equity LTCG (112A / 198) – 12.5% > ₹1.25L", value=float(cg.equity_ltcg_112a_direct), step=10_000.0)
        cg.bf_stcl = eq3.number_input("B/F Short-Term Capital Loss (₹)", min_value=0.0, value=float(cg.bf_stcl), step=5_000.0)
        cg.bf_ltcl = eq4.number_input("B/F Long-Term Capital Loss (₹)", min_value=0.0, value=float(cg.bf_ltcl), step=5_000.0)

        st.markdown("**Detailed Capital Asset Transfers (Property, Gold, Debt MF, Equity, Other)**")
        if st.button("➕ Add Capital Asset"):
            cg.assets.append(CapitalAssetItem(label=f"Asset {len(cg.assets) + 1}"))
            st.rerun()

        del_cg = None
        asset_cats = ["Land & Building", "Gold & Jewellery", "Debt Mutual Fund", "Listed Equity / Equity MF", "Other Capital Asset"]
        for idx, item in enumerate(cg.assets):
            with st.container(border=True):
                a1, a2, a3, a4, a5 = st.columns([2.5, 2.2, 1.5, 1.5, 0.6])
                item.label = a1.text_input("Asset Description", value=item.label, key=f"cg_lbl_{idx}")
                item.asset_category = a2.selectbox("Category", asset_cats, index=asset_cats.index(item.asset_category), key=f"cg_cat_{idx}")
                item.purchase_date = a3.date_input("Purchase Date", value=item.purchase_date, key=f"cg_buy_{idx}")
                item.sale_date = a4.date_input("Sale Date", value=item.sale_date, key=f"cg_sell_{idx}")
                if a5.button("🗑️", key=f"cg_del_{idx}"):
                    del_cg = idx

                v1, v2, v3, v4, v5 = st.columns(5)
                item.sale_consideration = v1.number_input("Sale Value (₹)", min_value=0.0, value=float(item.sale_consideration), step=50_000.0, key=f"cg_sv_{idx}")
                item.purchase_cost = v2.number_input("Purchase Cost (₹)", min_value=0.0, value=float(item.purchase_cost), step=50_000.0, key=f"cg_pc_{idx}")
                item.transfer_expenses = v3.number_input("Transfer Exp. (₹)", min_value=0.0, value=float(item.transfer_expenses), step=5_000.0, key=f"cg_te_{idx}")
                item.cost_of_improvement = v4.number_input("Improvement Cost (₹)", min_value=0.0, value=float(item.cost_of_improvement), step=10_000.0, key=f"cg_ci_{idx}")
                item.exemption_claimed = v5.number_input("Exemption (54/54EC/54F)", min_value=0.0, value=float(item.exemption_claimed), step=25_000.0, key=f"cg_ex_{idx}")
                if item.cost_of_improvement > 0:
                    item.improvement_date = st.date_input("Improvement Date (for CII if eligible)", value=item.improvement_date or item.purchase_date, key=f"cg_id_{idx}")

        if del_cg is not None:
            cg.assets.pop(del_cg)
            st.rerun()

        cg_res = active["capital_gains"]
        if cg_res["assets"]:
            st.dataframe(
                [
                    {
                        "Asset": r["label"],
                        "Class": r["classification"],
                        "Gain (No Index)": format_inr(r["gain_no_index"]),
                        "Indexed Gain": format_inr(r["indexed_gain"]) if r["indexed_gain"] is not None else "N/A",
                        "Taxable Gain": format_inr(r["final_gain"]),
                        "Rule Selected": r["tax_option"],
                    }
                    for r in cg_res["assets"]
                ],
                width="stretch",
                hide_index=True,
            )
            for r in cg_res["assets"]:
                st.caption(f"• **{r['label']}:** {r['notes']}")
        for w in cg_res["warnings"]:
            st.warning(w)

    # E. OTHER SOURCES
    with st.expander(f"E. Income from Other Sources  —  Taxable ({selected_regime}): {format_inr(active['other_sources']['total_other_sources'])}", expanded=False):
        os_in = case.other_sources
        o1, o2, o3 = st.columns(3)
        os_in.savings_bank_interest = o1.number_input("Savings Bank Interest (₹)", min_value=0.0, value=float(os_in.savings_bank_interest), step=1_000.0)
        os_in.fd_interest = o2.number_input("Fixed Deposit Interest (₹)", min_value=0.0, value=float(os_in.fd_interest), step=5_000.0)
        os_in.dividend_income = o3.number_input("Dividend Income (₹)", min_value=0.0, value=float(os_in.dividend_income), step=5_000.0)
        o4, o5, o6 = st.columns(3)
        os_in.family_pension = o4.number_input("Family Pension Received (₹)", min_value=0.0, value=float(os_in.family_pension), step=5_000.0)
        os_in.other_interest = o5.number_input("Other Interest Income (₹)", min_value=0.0, value=float(os_in.other_interest), step=2_000.0)
        os_in.other_taxable_income = o6.number_input("Other Taxable Income (₹)", min_value=0.0, value=float(os_in.other_taxable_income), step=5_000.0)

        st.caption(
            f"Family Pension Deduction ({cite('family_pension', tp)}): "
            f"Old = {format_inr(comparison['old']['other_sources']['family_pension_deduction'])} (cap ₹15,000) | "
            f"New = {format_inr(comparison['new']['other_sources']['family_pension_deduction'])} (cap ₹25,000)"
        )


def render_deductions(case: TaxCase, comparison: dict, selected_regime: str):
    d = case.deductions
    active = comparison[selected_regime.lower()]
    render_page_header(
        "Deductions (Chapter VI-A / Income-tax Act, 2025)",
        "Regime-specific restrictions are automatically applied. Verified 2025 Act section references are shown alongside.",
        badges=[
            f"Old Allowed: {format_inr(comparison['old']['total_deductions'])}",
            f"New Allowed: {format_inr(comparison['new']['total_deductions'])}",
        ],
    )

    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        d.sec_80c = c1.number_input("Sec. 80C / Sec. 123 (PPF, ELSS, LIC, max ₹1.5L)", min_value=0.0, value=float(d.sec_80c), step=10_000.0)
        d.sec_80d_self_family = c2.number_input("Sec. 80D / Sec. 126 – Self & Family", min_value=0.0, value=float(d.sec_80d_self_family), step=5_000.0)
        d.sec_80d_parents = c3.number_input("Sec. 80D / Sec. 126 – Parents", min_value=0.0, value=float(d.sec_80d_parents), step=5_000.0)

        c4, c5, c6 = st.columns(3)
        d.parents_senior = c4.checkbox("Parents are Senior Citizens (60+)?", value=d.parents_senior)
        d.sec_80ccd_1b = c5.number_input("Sec. 80CCD(1B) / Sec. 124(1B) – Self NPS (max ₹50k)", min_value=0.0, value=float(d.sec_80ccd_1b), step=5_000.0)
        d.sec_80ccd_2 = c6.number_input("Sec. 80CCD(2) / Sec. 124(2) – Employer NPS (BOTH Regimes!)", min_value=0.0, value=float(d.sec_80ccd_2), step=5_000.0)

        c7, c8, c9 = st.columns(3)
        d.sec_80e = c7.number_input("Sec. 80E / Sec. 129 – Education Loan Interest", min_value=0.0, value=float(d.sec_80e), step=5_000.0)
        d.sec_80g_amount = c8.number_input("Sec. 80G / Sec. 133 – Donations Amount", min_value=0.0, value=float(d.sec_80g_amount), step=5_000.0)
        d.sec_80g_rate = c9.selectbox("80G Deduction Rate", [50, 100], index=0 if d.sec_80g_rate == 50 else 1)

        c10, c11, c12 = st.columns(3)
        d.sec_80g_qualifying_capped = c10.checkbox("Apply 10% Adjusted GTI cap on 80G?", value=d.sec_80g_qualifying_capped)
        d.sec_80tta_ttb_auto = c11.checkbox("Auto-compute 80TTA / 80TTB (Sec. 153) from Interest", value=d.sec_80tta_ttb_auto)
        d.other_deductions = c12.number_input("Other Deductions (80DD/80DDB/80U)", min_value=0.0, value=float(d.other_deductions), step=5_000.0)

    if active["deductions"]["cap_warning"]:
        st.warning(active["deductions"]["cap_warning"])

    st.markdown(f"#### Deduction Eligibility Table ({selected_regime} Regime)")
    ded_rows = [
        {
            "Code": i["code"],
            "Deduction": i["label"],
            "Statutory Ref": i["reference"],
            "Claimed": format_inr(i["claimed"]),
            "Eligible": format_inr(i["eligible"]),
            "Allowed": format_inr(i["allowed"]),
            "Status / Reason": i["reason"],
        }
        for i in active["deductions"]["items"]
    ]
    st.dataframe(ded_rows, width="stretch", hide_index=True)
