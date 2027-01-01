"""Executive dashboard page with KPI summary cards and interactive Plotly charts."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from core.formatters import format_inr, format_inr_compact
from core.models import TaxCase
from ui.styles import kpi_card, render_page_header


def render_dashboard(case: TaxCase, comparison: dict, adv_tax: dict, selected_regime: str):
    meta = comparison["metadata"]
    old_res = comparison["old"]
    new_res = comparison["new"]
    active = comparison[selected_regime.lower()]
    rec = comparison["recommended_regime"]

    render_page_header(
        "CATaxEdge – Executive Dashboard",
        f"Taxpayer: {case.profile.name} ({case.profile.pan.upper()})  |  {meta['legislation']}",
        badges=[
            meta["tax_period"],
            f"AY: {meta['ay_label']}",
            f"Age: {active['age']} yrs",
            f"Active Regime: {selected_regime}",
        ],
    )

    # Prominent Final Tax Payable / Refund Due Banner
    is_payable = adv_tax["final_tax_payable"] > 0
    is_refund = adv_tax["refund_due"] > 0
    net_label = "Final Net Tax Payable" if is_payable else ("Net Tax Refund Due" if is_refund else "Nil Balance Payable / Refund")
    net_amount = adv_tax["final_tax_payable"] if is_payable else adv_tax["refund_due"]
    net_sub = (
        f"After TDS ({format_inr(adv_tax['tds'])}), TCS ({format_inr(adv_tax['tcs'])}), "
        f"Advance Tax ({format_inr(adv_tax['advance_tax_paid'])}), Self-Assessment ({format_inr(adv_tax['post_year_paid'])}), "
        f"Interest 234A/B/C ({format_inr(adv_tax['total_interest'])}) & Late Fee 234F/428 ({format_inr(adv_tax['fee_234f'])})."
    )
    if is_payable:
        st.error(f"### 💰 {net_label} ({selected_regime} Regime): **{format_inr(net_amount)}**\n{net_sub}")
    else:
        st.success(f"### ✅ {net_label} ({selected_regime} Regime): **{format_inr(net_amount)}**\n{net_sub}")

    # Row 1: Income & Regime KPIs
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        kpi_card("Gross Total Income", format_inr(active["gross_total_income"]), f"{selected_regime} Regime")
    with c2:
        kpi_card("Total Taxable Income", format_inr(active["total_taxable_income"]), f"Ded: {format_inr_compact(active['total_deductions'])}")
    with c3:
        kpi_card("Tax – Old Regime", format_inr(old_res["total_tax_liability"]), f"Eff. rate {old_res['effective_tax_rate_pct']}%",
                 "green" if rec == "Old" else "")
    with c4:
        kpi_card("Tax – New Regime", format_inr(new_res["total_tax_liability"]), f"Eff. rate {new_res['effective_tax_rate_pct']}%",
                 "green" if rec == "New" else "")
    with c5:
        kpi_card("Recommended Regime", f"{rec} Regime", f"Saves {format_inr(comparison['tax_savings'])}", "green")

    # Row 2: Advance Tax, Interest, Fee & Final Net Position KPIs
    d1, d2, d3, d4, d5, d6 = st.columns(6)
    with d1:
        kpi_card("Assessed Tax", format_inr(adv_tax["assessed_tax"]), "After TDS / TCS")
    with d2:
        kpi_card("Adv. + Self-Assmt Paid", format_inr(adv_tax["total_direct_paid"]), f"Adv: {format_inr_compact(adv_tax['advance_tax_paid'])}")
    with d3:
        sec_b = "Sec. 424 / 234B" if meta["is_2025_act"] else "Sec. 234B"
        kpi_card(f"Int. {sec_b}", format_inr(adv_tax["interest_234b"]),
                 "Triggered (<90%)" if adv_tax["triggered_234b"] else "Nil",
                 "red" if adv_tax["interest_234b"] > 0 else "")
    with d4:
        sec_c = "Sec. 425 / 234C" if meta["is_2025_act"] else "Sec. 234C"
        kpi_card(f"Int. {sec_c}", format_inr(adv_tax["interest_234c"]),
                 "Deferment" if adv_tax["interest_234c"] > 0 else "Nil",
                 "red" if adv_tax["interest_234c"] > 0 else "")
    with d5:
        sec_f = "Sec. 428 / 234F" if meta["is_2025_act"] else "Sec. 234F"
        kpi_card(f"Fee {sec_f}", format_inr(adv_tax["fee_234f"]),
                 f"234A/423: {format_inr_compact(adv_tax['interest_234a'])}",
                 "amber" if adv_tax["fee_234f"] > 0 else "")
    with d6:
        kpi_card(
            "Final Payable" if is_payable else "Refund Due",
            format_inr(net_amount),
            "Incl. int. & 234F fee",
            "red" if is_payable else "green",
        )

    if comparison.get("business_note"):
        st.info(comparison["business_note"])
    if adv_tax.get("exemption_reason"):
        st.success(adv_tax["exemption_reason"])

    # Charts Row
    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown("#### Income Composition (Positive Heads)")
        heads = {k: max(0.0, v) for k, v in active["heads_summary"].items() if v > 0}
        if heads:
            fig_pie = go.Figure(
                data=[
                    go.Pie(
                        labels=list(heads.keys()),
                        values=list(heads.values()),
                        hole=0.46,
                        marker_colors=["#1E3A5F", "#2E6BA6", "#4F94CD", "#7AB8E8", "#A9D2F2"],
                        textinfo="label+percent",
                        hovertemplate="%{label}: ₹%{value:,.0f}<extra></extra>",
                    )
                ]
            )
            fig_pie.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=10), paper_bgcolor="rgba(0,0,0,0)", showlegend=False)
            st.plotly_chart(fig_pie, width="stretch")
        else:
            st.info("Enter income under any of the five heads to view composition.")

    with col_r:
        st.markdown("#### Old vs New Tax Regime Comparison")
        cats = ["Taxable Income", "Normal + CG Tax", "Total Tax Liability", "Net Payable"]
        old_vals = [old_res["total_taxable_income"], old_res["tax_after_rebate"], old_res["total_tax_liability"], max(0.0, old_res["net_tax_payable"])]
        new_vals = [new_res["total_taxable_income"], new_res["tax_after_rebate"], new_res["total_tax_liability"], max(0.0, new_res["net_tax_payable"])]
        fig_bar = go.Figure(
            data=[
                go.Bar(name="Old Regime", x=cats, y=old_vals, marker_color="#64748B", text=[format_inr_compact(v) for v in old_vals], textposition="outside"),
                go.Bar(name="New Regime", x=cats, y=new_vals, marker_color="#2E6BA6", text=[format_inr_compact(v) for v in new_vals], textposition="outside"),
            ]
        )
        fig_bar.update_layout(
            barmode="group",
            height=320,
            margin=dict(l=10, r=10, t=25, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            yaxis=dict(gridcolor="#E2E8F0"),
        )
        st.plotly_chart(fig_bar, width="stretch")

    # Advance Tax Instalment Chart
    st.markdown("#### Advance Tax Cumulative Target vs Actual Paid")
    inst_labels = [r["instalment"] for r in adv_tax["instalments"]]
    targets = [r["cumulative_target"] for r in adv_tax["instalments"]]
    paids = [r["cumulative_paid"] for r in adv_tax["instalments"]]
    fig_at = go.Figure(
        data=[
            go.Bar(name="Cumulative Target", x=inst_labels, y=targets, marker_color="#1E3A5F", text=[format_inr_compact(v) for v in targets], textposition="outside"),
            go.Bar(name="Cumulative Paid", x=inst_labels, y=paids, marker_color="#1E8E5A", text=[format_inr_compact(v) for v in paids], textposition="outside"),
        ]
    )
    fig_at.update_layout(
        barmode="group",
        height=300,
        margin=dict(l=10, r=10, t=25, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(gridcolor="#E2E8F0"),
    )
    st.plotly_chart(fig_at, width="stretch")
