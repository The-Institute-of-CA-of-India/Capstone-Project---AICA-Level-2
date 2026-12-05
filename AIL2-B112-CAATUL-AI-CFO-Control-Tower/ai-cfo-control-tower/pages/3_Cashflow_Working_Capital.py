"""Module 3 — Cash Flow and Working Capital Intelligence (Streamlit page)."""

import os

import altair as alt
import streamlit as st

from core import ai_commentary, cashflow as cf, db
from ui_common import (NAVY, download_excel_button, format_inr, inject_base_css, load_excel_input,
                        page_header, synthetic_data_note)

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "sample")

st.set_page_config(page_title="Cash Flow & Working Capital", page_icon="💵", layout="wide")
inject_base_css()
page_header("Module 3 — Cash Flow and Working Capital Intelligence",
            "Improve liquidity management and working capital monitoring")
synthetic_data_note()

st.caption("Note on assumptions and limitations:")
for a in cf.FORECAST_ASSUMPTIONS:
    st.caption(f"• {a}")

min_threshold = st.number_input("Minimum operating cash threshold (INR)",
                                  min_value=0, value=cf.DEFAULT_MIN_CASH_THRESHOLD, step=500_000)

col1, col2 = st.columns(2)
with col1:
    st.markdown("**Customer Ageing**")
    cust_ageing = load_excel_input("Upload", os.path.join(SAMPLE_DIR, "Customer_Ageing_Sep2025.xlsx"),
                                     "Customer Ageing", key="cust_ageing")
with col2:
    st.markdown("**Vendor Ageing**")
    vend_ageing = load_excel_input("Upload", os.path.join(SAMPLE_DIR, "Vendor_Ageing_Sep2025.xlsx"),
                                     "Vendor Ageing", key="vend_ageing")

st.markdown("**Opening Balance & 13-Week Forecast Inputs**")
cf_inputs = load_excel_input("Upload", os.path.join(SAMPLE_DIR, "Cashflow_Inputs_Sep2025.xlsx"),
                               ["Opening Balance", "Weekly Forecast Inputs"], key="cf_inputs")

ready = cust_ageing is not None and vend_ageing is not None and cf_inputs is not None
if not ready:
    st.info("Load Customer Ageing, Vendor Ageing and Cash Flow Inputs (or use sample data for each).")
else:
    problems = (cf.validate_ageing(cust_ageing, "Customer Ageing")
                + cf.validate_ageing(vend_ageing, "Vendor Ageing")
                + cf.validate_cashflow_inputs(cf_inputs["Weekly Forecast Inputs"]))
    if problems:
        for p in problems:
            st.error(p)
    else:
        analyze = st.button("Analyze", type="primary", key="analyze_cf")
        if analyze or "cashflow_result" in st.session_state:
            opening_balance = float(cf_inputs["Opening Balance"].iloc[0, 0])
            weekly = cf_inputs["Weekly Forecast Inputs"]

            ageing_sum = cf.ageing_summary(cust_ageing)
            overdue = cf.overdue_receivables(cust_ageing)
            major = cf.major_customer_exposures(cust_ageing)
            priority = cf.collection_priority(cust_ageing)
            wc = cf.working_capital_indicators(cust_ageing, vend_ageing)
            forecast = cf.thirteen_week_forecast(opening_balance, weekly, min_threshold)
            shortfalls = cf.shortfall_weeks(forecast)
            recs = cf.cash_recommendations(forecast, overdue)

            st.subheader("Working Capital Snapshot")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Receivables", format_inr(wc["total_receivables"]))
            c2.metric("Total Payables", format_inr(wc["total_payables"]))
            c3.metric("Overdue (61+ days)", f"{ageing_sum['overdue_pct']}%")
            c4.metric("Weeks Below Threshold", len(shortfalls))

            st.subheader("Customer Ageing — Overdue Receivables (61+ days)")
            st.dataframe(overdue.style.format({"Overdue_61Plus_INR": "{:,.0f}",
                                                 "Total_Outstanding_INR": "{:,.0f}"}),
                         use_container_width=True)

            st.subheader("Major Customer Exposures (≥10% of total receivables)")
            if not major.empty:
                st.dataframe(major.style.format({"Total_Outstanding_INR": "{:,.0f}"}),
                             use_container_width=True)
            else:
                st.caption("No single customer concentration above 10% detected.")

            st.subheader("Collection Priority")
            st.dataframe(priority, use_container_width=True)

            st.subheader("13-Week Cash Flow Forecast")
            # NOTE: st.line_chart() treats text x-axis labels ("Week 1", "Week 2", ...) as
            # categories and sorts them ALPHABETICALLY by default — which puts "Week 10"
            # right after "Week 1" and before "Week 2". The underlying forecast data is
            # already in correct chronological order, so we use an explicit Altair chart
            # with sort=<the dataframe's own row order> to preserve it on the x-axis.
            week_order = forecast["Week"].tolist()
            forecast_chart = (
                alt.Chart(forecast[["Week", "Closing_Balance_INR"]])
                .mark_line(point=True, color=NAVY)
                .encode(
                    x=alt.X("Week:N", sort=week_order, title="Week"),
                    y=alt.Y("Closing_Balance_INR:Q", title="Closing Balance (INR)"),
                    tooltip=["Week", alt.Tooltip("Closing_Balance_INR:Q", format=",.0f",
                                                   title="Closing Balance (INR)")],
                )
                .properties(height=320)
            )
            st.altair_chart(forecast_chart, use_container_width=True)
            st.dataframe(forecast.style.format({
                "Expected_Collections_INR": "{:,.0f}", "Expected_Payments_INR": "{:,.0f}",
                "Net_Movement_INR": "{:,.0f}", "Closing_Balance_INR": "{:,.0f}",
                "Shortfall_vs_Threshold_INR": "{:,.0f}",
            }), use_container_width=True)

            st.subheader("Cash Management Recommendations (Python-derived)")
            for r in recs:
                st.markdown(f"- {r}")

            st.subheader("AI Commentary")
            status = ai_commentary.availability_status()
            if not status["available"]:
                st.caption(f"ℹ️ AI commentary running in offline mode: {status['reason']}")
            if st.button("Generate AI liquidity note", key="ai_cf"):
                with st.spinner("Contacting Gemini..." if status["available"]
                                 else "Building offline summary..."):
                    ai_result = ai_commentary.explain_cashflow(
                        forecast.to_csv(index=False), recs, wc)
                st.session_state.setdefault("cashflow_result", {})["ai_commentary"] = ai_result
                st.markdown(ai_result.text)
            elif st.session_state.get("cashflow_result", {}).get("ai_commentary"):
                st.markdown(st.session_state["cashflow_result"]["ai_commentary"].text)

            st.subheader("Download Cash Flow Report")
            download_excel_button(
                {"13-Week Forecast": forecast, "Overdue Receivables": overdue,
                 "Collection Priority": priority}, "Cashflow_Report_Sep2025.xlsx",
                "Download Cash Flow Report (Excel)", key="dl_cf")

            st.session_state["cashflow_result"] = {
                **st.session_state.get("cashflow_result", {}),
                "forecast": forecast, "wc_indicators": wc, "overdue": overdue, "recs": recs,
            }
            log = db.log_analysis_run("cashflow_working_capital", "uploaded/sample",
                                        {"shortfall_weeks": len(shortfalls)})
            st.caption(f"Run logged to {log.get('backend')} store.")
