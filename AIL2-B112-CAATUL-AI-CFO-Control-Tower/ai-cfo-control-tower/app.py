"""
AI-Powered CFO Finance Control Tower — Home Dashboard.

Run with:  streamlit run app.py
"""

import streamlit as st

from core import db
from ui_common import (COMPANY_NAME, REPORTING_PERIOD, inject_base_css, kpi_card,
                        page_header, risk_badge, synthetic_data_note)

st.set_page_config(page_title="AI-Powered CFO Finance Control Tower", page_icon="📊", layout="wide")
inject_base_css()

page_header("AI-Powered CFO Finance Control Tower",
            f"{COMPANY_NAME} &nbsp;|&nbsp; Reporting period: {REPORTING_PERIOD}")
synthetic_data_note()

ja = st.session_state.get("journal_audit")
mv = st.session_state.get("mis_variance")
cf = st.session_state.get("cashflow_result")

# --- Overall financial health + KPI row ---
st.subheader("Overall Financial Health")

col1, col2, col3, col4 = st.columns(4)
if mv:
    ratios = mv.get("ratios", {})
    kpi_card("EBITDA Margin", f"{ratios.get('EBITDA Margin %', '—')}%", col1)
    kpi_card("PBT Margin", f"{ratios.get('PBT Margin %', '—')}%", col2)
else:
    kpi_card("EBITDA Margin", "Run MIS module", col1)
    kpi_card("PBT Margin", "Run MIS module", col2)

if ja:
    s = ja["summary"]
    kpi_card("GL Exceptions Flagged", f"{s['total_flagged']} / {s['total_entries']}", col3)
else:
    kpi_card("GL Exceptions Flagged", "Run Auditor", col3)

if cf:
    shortfall_weeks_count = int(cf["forecast"]["Below_Minimum_Threshold"].sum())
    kpi_card("Weeks Below Cash Threshold (13-wk)", str(shortfall_weeks_count), col4)
else:
    kpi_card("Weeks Below Cash Threshold (13-wk)", "Run Cash Flow", col4)

st.write("")

# --- Financial risk summary ---
st.subheader("Financial Risk Summary")
risk_cols = st.columns(3)
with risk_cols[0]:
    st.markdown("**Journal Entry Risk**", unsafe_allow_html=True)
    if ja:
        s = ja["summary"]
        st.markdown(f"{risk_badge('High')} {s['high']} &nbsp; "
                    f"{risk_badge('Medium')} {s['medium']} &nbsp; "
                    f"{risk_badge('Low')} {s['low']}", unsafe_allow_html=True)
    else:
        st.caption("No audit run yet this session.")
with risk_cols[1]:
    st.markdown("**Working Capital Risk**", unsafe_allow_html=True)
    if cf:
        wc = cf["wc_indicators"]
        st.caption(f"Receivables: {wc['total_receivables']:,.0f} | "
                   f"Payables: {wc['total_payables']:,.0f}")
    else:
        st.caption("No cash flow run yet this session.")
with risk_cols[2]:
    st.markdown("**MIS Variance Risk**", unsafe_allow_html=True)
    if mv:
        sig_count = int(mv["mom_variance"]["Significant"].sum())
        st.caption(f"{sig_count} significant period-on-period movements flagged.")
    else:
        st.caption("No MIS run yet this session.")

st.write("")

# --- Module navigation ---
st.subheader("Modules")
nav_cols = st.columns(4)
with nav_cols[0]:
    st.page_link("pages/1_Journal_Entry_Auditor.py", label="1. Journal Entry Auditor", icon="🔍")
with nav_cols[1]:
    st.page_link("pages/2_MIS_Variance_Analyst.py", label="2. MIS & Variance Analyst", icon="📈")
with nav_cols[2]:
    st.page_link("pages/3_Cashflow_Working_Capital.py", label="3. Cash Flow & Working Capital", icon="💵")
with nav_cols[3]:
    st.page_link("pages/4_CFO_Executive_Assistant.py", label="4. CFO Executive Assistant", icon="🤖")

st.write("")

# --- Recent AI-generated insights ---
st.subheader("Recent AI-Generated Insights")
insight_shown = False
for key, title in [("journal_audit", "Journal Entry Auditor"),
                    ("mis_variance", "MIS & Variance Analyst"),
                    ("cashflow_result", "Cash Flow & Working Capital")]:
    data = st.session_state.get(key)
    if data and data.get("ai_commentary"):
        insight_shown = True
        with st.expander(f"{title} — {'Live AI' if data['ai_commentary'].is_live else 'Offline summary'}"):
            st.markdown(data["ai_commentary"].text)
if not insight_shown:
    st.info("Run a module to see AI-generated commentary here.")

st.write("")
with st.expander("Recent analysis runs (session log)"):
    runs = db.recent_runs()
    if runs:
        for r in runs:
            st.caption(f"{r['run_at']} — {r['module']} — {r['source_filename']}")
    else:
        st.caption("No runs logged yet.")
