"""Red-Team Financial Analyst — Executive CFO & Indian CA Forensic Dashboard."""

from __future__ import annotations

import os
import sys
from typing import Any, Dict

# Ensure project root (or PyInstaller _MEIPASS) is on sys.path
_BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.data_loader import (
    diagnose_live_connection,
    fetch_yfinance_company,
    generate_excel_template,
    get_demo_listed_company,
    get_demo_private_company,
    load_uploaded_files,
)
from core.exporter import generate_excel_report, generate_pdf_report
from core.forensics import run_forensic_analysis
from core.indas_mca import analyze_roc_charges, scan_accounting_standards
from core.llm_redteam import generate_redteam_memo
from core.valuation import compute_dcf_valuation

# -----------------------------------------------------------------------------
# Page Config & Dark-Navy Executive CFO Styling
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Red-Team Financial Analyst",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .stApp {
        background: linear-gradient(180deg, #091020 0%, #0D172B 100%);
        color: #F1F5F9;
    }
    section[data-testid="stSidebar"] {
        background-color: #0D1629;
        border-right: 1px solid #1E293B;
    }
    .hero-header {
        background: linear-gradient(135deg, #0F2142 0%, #162E58 60%, #0E2344 100%);
        border: 1px solid #233B66;
        border-radius: 12px;
        padding: 18px 24px;
        margin-bottom: 18px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
    }
    .hero-title {
        font-size: 1.55rem;
        font-weight: 800;
        color: #F8FAFC;
        letter-spacing: -0.02em;
        margin: 0;
    }
    .hero-sub {
        font-size: 0.88rem;
        color: #94A3B8;
        margin-top: 4px;
    }
    .verdict-pill {
        padding: 8px 16px;
        border-radius: 999px;
        font-weight: 800;
        font-size: 0.88rem;
        letter-spacing: 0.04em;
        text-align: center;
        display: inline-block;
    }
    .verdict-high { background: rgba(239, 68, 68, 0.18); color: #FCA5A5; border: 1px solid #EF4444; }
    .verdict-watch { background: rgba(245, 158, 11, 0.18); color: #FCD34D; border: 1px solid #F59E0B; }
    .verdict-clean { background: rgba(34, 197, 94, 0.18); color: #86EFAC; border: 1px solid #22C55E; }

    .kpi-card {
        background: #111C33;
        border: 1px solid #1E3256;
        border-radius: 10px;
        padding: 14px 16px;
        min-height: 98px;
    }
    .kpi-label {
        font-size: 0.76rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #94A3B8;
        font-weight: 600;
    }
    .kpi-val {
        font-size: 1.45rem;
        font-weight: 800;
        color: #F8FAFC;
        margin-top: 4px;
    }
    .kpi-sub {
        font-size: 0.78rem;
        color: #64748B;
        margin-top: 2px;
    }
    .banner-info {
        background: rgba(56, 189, 248, 0.10);
        border-left: 4px solid #38BDF8;
        padding: 12px 16px;
        border-radius: 6px;
        margin-bottom: 14px;
        font-size: 0.90rem;
    }
    .memo-box {
        background: #111C33;
        border: 1px solid #223557;
        border-radius: 10px;
        padding: 18px 20px;
        margin-bottom: 14px;
    }
    .memo-bull { border-top: 3px solid #22C55E; }
    .memo-bear { border-top: 3px solid #EF4444; }
    .memo-q { border-top: 3px solid #38BDF8; }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def _kpi_card(label: str, value: str, sub: str = "", accent: str = "#F8FAFC") -> str:
    return (
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-val" style="color:{accent};">{value}</div>'
        f'<div class="kpi-sub">{sub}</div>'
        f"</div>"
    )


def _style_severity(val: str) -> str:
    s = str(val).upper()
    if s in ("HIGH", "RED FLAG"):
        return "background-color: rgba(239,68,68,0.22); color: #FCA5A5; font-weight: 700;"
    if s in ("MEDIUM", "WATCH"):
        return "background-color: rgba(245,158,11,0.22); color: #FCD34D; font-weight: 700;"
    return "background-color: rgba(34,197,94,0.18); color: #86EFAC; font-weight: 700;"


def _plotly_dark_layout(fig: go.Figure, title: str, yaxis_title: str = "") -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color="#F8FAFC")),
        paper_bgcolor="rgba(17,28,51,0.85)",
        plot_bgcolor="rgba(17,28,51,0.45)",
        font=dict(color="#CBD5E1", size=12),
        xaxis=dict(gridcolor="#1E293B", linecolor="#334155"),
        yaxis=dict(title=yaxis_title, gridcolor="#1E293B", linecolor="#334155"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=45, r=25, t=55, b=40),
    )
    return fig


# -----------------------------------------------------------------------------
# Sidebar Controls
# -----------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🛡️ Red-Team Financial Analyst `v2.0`")
    st.caption("Indian CA Forensic, Ind AS / AS, MCA ROC & DCF Engine")
    st.divider()

    # 1. Entity Type Toggle
    entity_choice = st.radio(
        "1. Entity Type",
        options=["Listed Company (Ind AS)", "Private Limited Company (AS / Ind AS)"],
        index=0,
    )
    entity_type = "Listed" if entity_choice.startswith("Listed") else "Private"

    # 2. Data Mode Selector
    st.markdown("### 2. Data Ingestion")
    company_data: Dict[str, Any]

    if entity_type == "Listed":
        data_mode = st.selectbox(
            "Data Source",
            options=[
                "Load Built-in Demo Listed Company (Offline)",
                "Live NSE/BSE Ticker",
                "Upload Client Files",
            ],
        )
        if data_mode == "Load Built-in Demo Listed Company (Offline)":
            company_data = get_demo_listed_company()
        elif data_mode == "Live NSE/BSE Ticker":
            preset = st.selectbox(
                "Quick-Select NSE Company",
                options=[
                    "KOTHARIPET.NS",
                    "RELIANCE.NS",
                    "TCS.NS",
                    "FINPIPE.NS",
                    "INFY.NS",
                    "HDFCBANK.NS",
                    "ITC.NS",
                    "Custom Ticker / Name...",
                ],
                index=0,
            )
            if preset == "Custom Ticker / Name...":
                ticker_input = st.text_input(
                    "Enter NSE / BSE Ticker or Company Name",
                    value="KOTHARIPET.NS",
                    help="Examples: KOTHARIPET.NS, RELIANCE.NS, TCS.NS, TATAMOTORS, or 'Kothari Petrochemicals'",
                )
            else:
                ticker_input = st.text_input(
                    "NSE / BSE Ticker (Editable)",
                    value=preset,
                    help="Supports NSE/BSE symbols (.NS/.BO) or Indian company names.",
                )

            with st.expander("Network / Corporate Proxy Diagnostics", expanded=False):
                proxy_input = st.text_input(
                    "HTTP/HTTPS Proxy URL (Optional)",
                    value="",
                    placeholder="http://proxy.company.com:8080",
                    help="Leave blank for automatic Windows proxy & WinHTTP detection.",
                )
                if st.button("🔧 Test Live Connection", width="stretch"):
                    with st.spinner("Testing Screener.in & Yahoo Finance across Windows network layers..."):
                        diag = diagnose_live_connection(proxy_url=proxy_input)
                    for k, v in diag.items():
                        if v.startswith("OK"):
                            st.success(f"**{k}:** {v}")
                        else:
                            st.error(f"**{k}:** {v}")

            fetch_clicked = st.button("🚀 Fetch Live Financials", type="primary", width="stretch")
            auto_key = f"{ticker_input.strip().upper()}|{proxy_input.strip()}"
            if fetch_clicked or st.session_state.get("live_last_key") != auto_key:
                if ticker_input.strip():
                    with st.spinner(f"Fetching live audited financials for {ticker_input.strip()}..."):
                        st.session_state["live_company_data"] = fetch_yfinance_company(
                            ticker_input.strip(), proxy_url=proxy_input
                        )
                        st.session_state["live_last_key"] = auto_key

            if "live_company_data" in st.session_state:
                company_data = st.session_state["live_company_data"]
            else:
                company_data = get_demo_listed_company()
        else:
            st.download_button(
                "📥 Download Excel Input Template (.xlsx)",
                data=generate_excel_template("Listed"),
                file_name="RedTeam_Listed_Template.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
            )
            client_name = st.text_input("Client Company Name (Optional)", value="")
            fin_upload = st.file_uploader("Upload Financials (.xlsx, .csv, .pdf)", type=["xlsx", "xls", "csv", "pdf"])
            roc_upload = st.file_uploader("Upload ROC Charge Register (.csv, .xlsx)", type=["csv", "xlsx", "xls"])
            if fin_upload is not None or roc_upload is not None:
                company_data = load_uploaded_files(fin_upload, roc_upload, "Listed", client_name)
            else:
                st.info("Upload client files above, or inspect the Demo Listed Company.")
                company_data = get_demo_listed_company()
    else:
        # Private Limited: hide NSE/BSE ticker; provide Tally/AOC-4 Excel template
        data_mode = st.selectbox(
            "Data Source",
            options=[
                "Load Built-in Demo Private Limited Company (Offline)",
                "Upload Client Files",
            ],
        )
        st.download_button(
            "📥 Download Standardized Excel Input Template (.xlsx)",
            data=generate_excel_template("Private"),
            file_name="RedTeam_Tally_AOC4_Template.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            help="Pre-labeled Balance_Sheet, PnL, Cash_Flow & ROC_Charges tabs for 3–5 years of Tally/AOC-4 numbers.",
        )
        if data_mode == "Load Built-in Demo Private Limited Company (Offline)":
            company_data = get_demo_private_company()
        else:
            client_name = st.text_input("Private Company Name (Optional)", value="")
            fin_upload = st.file_uploader(
                "Upload Tally / AOC-4 Financials (.xlsx, .csv, .pdf)",
                type=["xlsx", "xls", "csv", "pdf"],
            )
            roc_upload = st.file_uploader("Upload MCA ROC Charge Register (.csv, .xlsx)", type=["csv", "xlsx", "xls"])
            if fin_upload is not None or roc_upload is not None:
                company_data = load_uploaded_files(fin_upload, roc_upload, "Private", client_name)
            else:
                st.info("Download the Tally/AOC-4 template above, fill & upload, or inspect the Demo Private Company.")
                company_data = get_demo_private_company()

    # 3. Optional AI Red-Teamer Settings
    st.divider()
    st.markdown("### 3. AI Red-Teamer Settings")
    llm_provider = st.selectbox(
        "Memo Engine Provider",
        options=[
            "Rule-Based Offline Engine (Default)",
            "Google Gemini",
            "OpenAI",
            "Local Ollama",
        ],
    )
    llm_api_key = ""
    llm_model = ""
    if llm_provider != "Rule-Based Offline Engine (Default)":
        if llm_provider in ("Google Gemini", "OpenAI"):
            llm_api_key = st.text_input(f"{llm_provider} API Key", type="password")
        default_model = (
            "gemini-2.5-flash"
            if llm_provider == "Google Gemini"
            else ("gpt-4o-mini" if llm_provider == "OpenAI" else "llama3.1")
        )
        llm_model = st.text_input("Model Name", value=default_model)


# -----------------------------------------------------------------------------
# Run Deterministic Core Analytics
# -----------------------------------------------------------------------------
forensics = run_forensic_analysis(company_data)
compliance = scan_accounting_standards(company_data)
roc = analyze_roc_charges(company_data)

meta = company_data["meta"]
df_fin: pd.DataFrame = company_data["financials"]
kpis = forensics["kpis"]

# Hero Header Banner
verdict = kpis["verdict"]
verdict_cls = "verdict-high" if verdict == "HIGH RISK" else ("verdict-watch" if verdict == "WATCHLIST" else "verdict-clean")
entity_badge = "LISTED ENTITY" if entity_type == "Listed" else "PRIVATE LIMITED"

st.markdown(
    f"""
    <div class="hero-header">
        <div>
            <div class="hero-title">{meta['company_name']}</div>
            <div class="hero-sub">
                <b>{entity_badge}</b> &nbsp;|&nbsp; {meta['cin_or_ticker']} &nbsp;|&nbsp; {meta['sector']}
                &nbsp;|&nbsp; Framework: <b>{compliance['framework_short']}</b> &nbsp;|&nbsp; Source: {meta['source']}
            </div>
        </div>
        <div>
            <span class="verdict-pill {verdict_cls}">
                RED-TEAM RISK: {kpis['risk_score']}/100 &bull; {verdict}
            </span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

for warn_msg in company_data.get("warnings", []):
    st.warning(warn_msg)

# -----------------------------------------------------------------------------
# 5 Executive Tabs
# -----------------------------------------------------------------------------
tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "📊 1. Executive Scorecard",
        "🚩 2. Forensic Red-Teaming",
        "⚖️ 3. Ind AS / AS & MCA ROC",
        "💎 4. DCF Valuation & Sensitivity",
        "📑 5. Red-Team Report & Export",
    ]
)

# =============================================================================
# TAB 1: Executive Scorecard & Financial Overview
# =============================================================================
with tab1:
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.markdown(_kpi_card("Revenue CAGR", f"{kpis['revenue_cagr_pct']:.1f}%", f"{kpis['latest_year']}: ₹{kpis['revenue']:,.1f} Cr", "#38BDF8"), unsafe_allow_html=True)
    c2.markdown(_kpi_card("EBITDA Margin", f"{kpis['ebitda_margin_pct']:.1f}%", f"EBITDA: ₹{kpis['ebitda']:,.1f} Cr"), unsafe_allow_html=True)
    c3.markdown(_kpi_card("PAT Margin", f"{kpis['pat_margin_pct']:.1f}%", f"PAT: ₹{kpis['pat']:,.1f} Cr"), unsafe_allow_html=True)
    cfo_col = "#F87171" if kpis["cfo_pat_ratio"] < 0.80 else "#4ADE80"
    c4.markdown(_kpi_card("3Y CFO / PAT", f"{kpis['cfo_pat_ratio']:.2f}x", f"Latest CFO: ₹{kpis['cfo']:,.1f} Cr", cfo_col), unsafe_allow_html=True)
    de_col = "#FBBF24" if kpis["debt_to_equity"] > 1.2 else "#F8FAFC"
    c5.markdown(_kpi_card("Debt / Equity", f"{kpis['debt_to_equity']:.2f}x", f"Debt: ₹{kpis['total_debt']:,.1f} Cr", de_col), unsafe_allow_html=True)
    risk_col = "#F87171" if verdict == "HIGH RISK" else ("#FBBF24" if verdict == "WATCHLIST" else "#4ADE80")
    c6.markdown(_kpi_card("Red-Team Score", f"{kpis['risk_score']} / 100", f"Verdict: {verdict}", risk_col), unsafe_allow_html=True)

    st.markdown("")
    ch1, ch2 = st.columns(2)

    with ch1:
        fig_perf = go.Figure()
        fig_perf.add_trace(go.Bar(x=df_fin.index, y=df_fin["Revenue"], name="Revenue (₹ Cr)", marker_color="#38BDF8"))
        fig_perf.add_trace(go.Bar(x=df_fin.index, y=df_fin["PAT"], name="PAT (₹ Cr)", marker_color="#A78BFA"))
        fig_perf.add_trace(
            go.Scatter(
                x=df_fin.index,
                y=df_fin["CFO"],
                name="Operating Cash Flow (₹ Cr)",
                mode="lines+markers",
                line=dict(color="#F97316", width=3),
                marker=dict(size=8),
            )
        )
        fig_perf.update_layout(barmode="group")
        st.plotly_chart(_plotly_dark_layout(fig_perf, "5-Year Revenue vs. PAT vs. Operating Cash Flow", "INR Crores"), width="stretch")

    with ch2:
        wc_df = forensics["working_capital"]
        fig_wc = go.Figure()
        fig_wc.add_trace(go.Scatter(x=wc_df.index, y=wc_df["DSO"], name="DSO (Debtor Days)", mode="lines+markers", line=dict(color="#EF4444", width=3)))
        fig_wc.add_trace(go.Scatter(x=wc_df.index, y=wc_df["DIO"], name="DIO (Inventory Days)", mode="lines+markers", line=dict(color="#F59E0B", width=3)))
        fig_wc.add_trace(go.Scatter(x=wc_df.index, y=wc_df["DPO"], name="DPO (Payable Days)", mode="lines+markers", line=dict(color="#22C55E", width=3)))
        fig_wc.add_trace(go.Scatter(x=wc_df.index, y=wc_df["CCC"], name="Cash Conversion Cycle", mode="lines+markers", line=dict(color="#38BDF8", width=2, dash="dot")))
        st.plotly_chart(_plotly_dark_layout(fig_wc, "Working Capital Cycle Efficiency (Days)", "Days"), width="stretch")

    with st.expander("📋 Standardized 5-Year Financial Statement Snapshot (INR Crores)", expanded=False):
        key_cols = [
            "Revenue", "EBITDA", "PAT", "CFO", "Capex",
            "Cash_and_Equivalents", "Trade_Receivables", "Inventory", "Trade_Payables",
            "Short_Term_Borrowings", "Long_Term_Borrowings", "Net_Worth", "Total_Assets",
        ]
        st.dataframe(df_fin[key_cols].T.style.format("₹{:,.2f}"), width="stretch")

# =============================================================================
# TAB 2: Adversarial Red-Teaming & Forensic Engine
# =============================================================================
with tab2:
    beneish = forensics["beneish"]
    altman = forensics["altman"]

    fc1, fc2, fc3, fc4 = st.columns(4)
    m_val = beneish["m_score"]
    m_str = f"{m_val:.2f}" if m_val is not None else "N/A"
    m_col = "#F87171" if beneish["flag"] else "#4ADE80"
    fc1.markdown(_kpi_card("Beneish M-Score", m_str, "Flag if > -1.78", m_col), unsafe_allow_html=True)

    z_col = "#F87171" if altman["severity"] == "HIGH" else ("#FBBF24" if altman["severity"] == "MEDIUM" else "#4ADE80")
    fc2.markdown(_kpi_card(altman["model"], f"{altman['score']:.2f}", altman["zone"], z_col), unsafe_allow_html=True)
    fc3.markdown(_kpi_card("High-Severity Flags", str(forensics["high_risk_count"]), f"Medium Flags: {forensics['medium_risk_count']}", "#F87171" if forensics["high_risk_count"] > 0 else "#4ADE80"), unsafe_allow_html=True)
    fc4.markdown(_kpi_card("Cash Conversion Cycle", f"{kpis['ccc']:.0f} Days", f"DSO {kpis['dso']:.0f}d | DIO {kpis['dio']:.0f}d | DPO {kpis['dpo']:.0f}d", "#38BDF8"), unsafe_allow_html=True)

    st.markdown("### 🚩 Forensic Red-Flag Register")
    rf_df = forensics["red_flag_register"]
    st.dataframe(
        rf_df.style.map(_style_severity, subset=["Severity"]),
        width="stretch",
        hide_index=True,
    )

    bc1, bc2 = st.columns(2)
    with bc1:
        if beneish["components"]:
            comp_df = pd.DataFrame(
                {"Variable": list(beneish["components"].keys()), "Value": list(beneish["components"].values())}
            )
            fig_b = go.Figure(
                go.Bar(
                    x=comp_df["Variable"],
                    y=comp_df["Value"],
                    marker_color=["#F87171" if v > 1.15 else "#38BDF8" for v in comp_df["Value"]],
                    text=[f"{v:.2f}" for v in comp_df["Value"]],
                    textposition="outside",
                )
            )
            st.plotly_chart(_plotly_dark_layout(fig_b, "Beneish M-Score 8-Variable Breakdown", "Index Value"), width="stretch")
    with bc2:
        alt_df = pd.DataFrame(
            {"Component": list(altman["components"].keys()), "Ratio": list(altman["components"].values())}
        )
        fig_a = go.Figure(
            go.Bar(
                x=alt_df["Component"],
                y=alt_df["Ratio"],
                marker_color="#A78BFA",
                text=[f"{v:.2f}" for v in alt_df["Ratio"]],
                textposition="outside",
            )
        )
        st.plotly_chart(_plotly_dark_layout(fig_a, f"{altman['model']} Components", "Ratio"), width="stretch")

# =============================================================================
# TAB 3: Accounting Standards Compliance & MCA / ROC Charge Mapper
# =============================================================================
with tab3:
    st.markdown(
        f'<div class="banner-info"><b>Auto-Selected Accounting Framework: {compliance["framework_name"]}</b><br/>'
        f'{compliance["framework_reason"]}</div>',
        unsafe_allow_html=True,
    )

    st.markdown(f"### ⚖️ {compliance['framework_short']} Compliance Diagnostic Matrix")
    st.dataframe(
        compliance["checks_df"].style.map(_style_severity, subset=["Status"]),
        width="stretch",
        hide_index=True,
    )

    st.divider()
    st.markdown("### 🏛️ MCA / ROC Index of Charges vs. Reported Secured Debt")

    rc1, rc2, rc3, rc4 = st.columns(4)
    rc1.markdown(_kpi_card("Open ROC Charges", f"₹{roc['open_charges_cr']:,.1f} Cr", f"{roc['open_count']} Open Facilities", "#F59E0B"), unsafe_allow_html=True)
    rc2.markdown(_kpi_card("Reported Secured Debt", f"₹{roc['reported_secured_debt_cr']:,.1f} Cr", f"Total Debt: ₹{roc['reported_total_debt_cr']:,.1f} Cr", "#38BDF8"), unsafe_allow_html=True)
    var_col = "#F87171" if abs(roc["variance_cr"]) > 1.0 else "#4ADE80"
    rc3.markdown(_kpi_card("Reconciliation Variance", f"₹{roc['variance_cr']:+,.1f} Cr", f"{roc['variance_pct']:+.1f}% vs. Secured Debt", var_col), unsafe_allow_html=True)
    rc4.markdown(_kpi_card("MCA Reconciliation Status", roc["status"].split("(")[0].strip(), f"Satisfied: ₹{roc['satisfied_charges_cr']:,.1f} Cr ({roc['satisfied_count']})", var_col), unsafe_allow_html=True)

    st.markdown("")
    rm1, rm2 = st.columns([1.2, 1.8])
    with rm1:
        fig_roc = go.Figure(
            go.Bar(
                x=["Open ROC Charges", "Reported Secured Debt", "Satisfied ROC Charges"],
                y=[roc["open_charges_cr"], roc["reported_secured_debt_cr"], roc["satisfied_charges_cr"]],
                marker_color=["#F59E0B", "#38BDF8", "#22C55E"],
                text=[
                    f"₹{roc['open_charges_cr']:,.1f} Cr",
                    f"₹{roc['reported_secured_debt_cr']:,.1f} Cr",
                    f"₹{roc['satisfied_charges_cr']:,.1f} Cr",
                ],
                textposition="outside",
            )
        )
        st.plotly_chart(_plotly_dark_layout(fig_roc, "ROC Charge Bridge (INR Crores)", "INR Crores"), width="stretch")
    with rm2:
        st.markdown("#### 🔍 Automated ROC Audit Findings")
        for finding in roc["findings"]:
            if "RED FLAG" in roc["status"] or "Pending CHG-4" in finding or "Stale" in finding:
                st.error(finding)
            else:
                st.info(finding)

    if not roc["roc_df"].empty:
        st.markdown("#### 📄 MCA Charge Register Extract")
        st.dataframe(roc["roc_df"], width="stretch", hide_index=True)

# =============================================================================
# TAB 4: Interactive DCF Valuation & Sensitivity
# =============================================================================
with tab4:
    st.markdown("### 🎛️ Interactive 5-Year FCFF DCF Drivers")
    default_growth = min(max(round(kpis["revenue_cagr_pct"] * 0.65, 1), 6.0), 18.0)
    default_ebitda = min(max(round(kpis["ebitda_margin_pct"], 1), 10.0), 30.0)
    default_capex = min(max(round(float(df_fin.iloc[-1]["Capex"] / max(df_fin.iloc[-1]["Revenue"], 1.0) * 100.0), 1), 2.0), 6.5)
    default_wacc = 12.5 if entity_type == "Listed" else 14.0
    sk = f"{entity_type}_{meta['company_name']}"

    s1, s2, s3 = st.columns(3)
    rev_growth = s1.slider("5-Year Revenue Growth (%)", 0.0, 30.0, float(default_growth), 0.5, key=f"g_{sk}")
    ebitda_margin = s2.slider("Target EBITDA Margin (%)", 4.0, 45.0, float(default_ebitda), 0.5, key=f"m_{sk}")
    tax_rate = s3.slider("Effective Tax Rate (% — Sec 115BAA)", 15.0, 35.0, 25.17, 0.25, key=f"t_{sk}")

    s4, s5, s6 = st.columns(3)
    capex_pct = s4.slider("Capex (% of Revenue)", 1.0, 20.0, float(default_capex), 0.5, key=f"c_{sk}")
    wacc_pct = s5.slider("WACC (%)", 8.0, 22.0, float(default_wacc), 0.5, key=f"w_{sk}")
    term_growth = s6.slider("Terminal Growth Rate (%)", 2.0, 7.0, 4.5, 0.25, key=f"tg_{sk}")

    dlom_pct = 20.0
    if entity_type == "Private":
        dlom_pct = st.slider(
            "DLOM — Discount for Lack of Marketability (% | Rule 11UA / FEMA / Deal Review)",
            0.0,
            40.0,
            20.0,
            1.0,
            key=f"dlom_{sk}",
        )

    valuation = compute_dcf_valuation(
        company_data=company_data,
        rev_growth_pct=rev_growth,
        ebitda_margin_pct=ebitda_margin,
        tax_rate_pct=tax_rate,
        capex_pct_rev=capex_pct,
        wacc_pct=wacc_pct,
        terminal_growth_pct=term_growth,
        dlom_pct=dlom_pct,
    )
    base_v = valuation["base"]

    st.markdown("")
    vc1, vc2, vc3, vc4 = st.columns(4)
    if entity_type == "Listed":
        cmp = meta.get("share_price") or 0.0
        mos = base_v["margin_of_safety_pct"]
        mos_str = f"{mos:+.1f}%" if mos is not None else "N/A"
        mos_col = "#4ADE80" if (mos is not None and mos >= 15.0) else ("#FBBF24" if (mos is not None and mos >= 0.0) else "#F87171")
        vc1.markdown(_kpi_card("Enterprise Value", f"₹{base_v['enterprise_value']:,.1f} Cr", f"PV(TV): ₹{base_v['pv_terminal_value']:,.1f} Cr", "#38BDF8"), unsafe_allow_html=True)
        vc2.markdown(_kpi_card("Equity Value", f"₹{base_v['pre_dlom_equity_value']:,.1f} Cr", f"Less Net Debt: ₹{base_v['net_debt']:,.1f} Cr"), unsafe_allow_html=True)
        vc3.markdown(_kpi_card("Intrinsic Value / Share", f"₹{base_v['value_per_share']:,.2f}", f"Current Market Price: ₹{cmp:,.2f}", "#A78BFA"), unsafe_allow_html=True)
        vc4.markdown(_kpi_card("Margin of Safety", mos_str, "Positive = Undervalued vs. CMP", mos_col), unsafe_allow_html=True)
    else:
        vc1.markdown(_kpi_card("Pre-DLOM Enterprise Value", f"₹{base_v['enterprise_value']:,.1f} Cr", f"Less Net Debt: ₹{base_v['net_debt']:,.1f} Cr", "#38BDF8"), unsafe_allow_html=True)
        vc2.markdown(_kpi_card("Pre-DLOM Equity Value", f"₹{base_v['pre_dlom_equity_value']:,.1f} Cr", f"Paid-up Shares: {meta['shares_cr']:.2f} Cr"), unsafe_allow_html=True)
        vc3.markdown(_kpi_card(f"Post-DLOM ({dlom_pct:.0f}%) Fair Value", f"₹{base_v['post_dlom_equity_value']:,.1f} Cr", "Marketability-Adjusted Equity", "#4ADE80"), unsafe_allow_html=True)
        vc4.markdown(_kpi_card("Fair Value / Equity Share", f"₹{base_v['value_per_share']:,.2f}", "Rule 11UA / FEMA / Deal Reference", "#A78BFA"), unsafe_allow_html=True)

    st.markdown("### ⚖️ Bear / Base / Bull Valuation Summary")
    st.dataframe(valuation["scenarios_df"], width="stretch", hide_index=True)

    # 2D Sensitivity Heatmap
    sens = valuation["sensitivity_df"]
    z_vals = sens.values
    text_vals = [[f"₹{v:,.0f}" if pd.notna(v) else "N/A" for v in row] for row in z_vals]
    fig_hm = go.Figure(
        data=go.Heatmap(
            z=z_vals,
            x=list(sens.columns),
            y=list(sens.index),
            text=text_vals,
            texttemplate="%{text}",
            colorscale="Tealgrn",
            colorbar=dict(title="₹ / Share"),
        )
    )
    hm_title = (
        f"2D Valuation Sensitivity: WACC vs. Terminal Growth (Post-DLOM Fair Value / Share in ₹)"
        if entity_type == "Private"
        else "2D Valuation Sensitivity: WACC vs. Terminal Growth (Intrinsic Value / Share in ₹)"
    )
    fig_hm = _plotly_dark_layout(fig_hm, hm_title, "WACC (%)")
    fig_hm.update_xaxes(title="Terminal Growth Rate (%)")
    st.plotly_chart(fig_hm, width="stretch")

    with st.expander("📅 5-Year Projected FCFF Schedule (Base Case, INR Crores)", expanded=False):
        st.dataframe(base_v["projection_df"], width="stretch", hide_index=True)

# =============================================================================
# TAB 5: Red-Team Report & One-Click Export
# =============================================================================
with tab5:
    memo_key = f"memo_{meta['company_name']}_{entity_type}_{llm_provider}_{llm_model}"
    col_btn, col_stat = st.columns([1.2, 3.0])
    run_ai = col_btn.button("🔄 Refresh Red-Team Memo", type="primary", width="stretch")

    if run_ai or memo_key not in st.session_state or llm_provider == "Rule-Based Offline Engine (Default)":
        with st.spinner("Generating Adversarial Red-Team Memo..."):
            memo = generate_redteam_memo(
                company_data=company_data,
                forensics=forensics,
                compliance=compliance,
                roc=roc,
                valuation=valuation,
                provider=llm_provider,
                api_key=llm_api_key,
                model_name=llm_model,
            )
            st.session_state[memo_key] = memo
    else:
        memo = st.session_state[memo_key]

    col_stat.caption(f"Active Memo Engine: **{memo['provider_used']}**")
    if memo.get("fallback_note"):
        st.info(memo["fallback_note"])

    m1, m2 = st.columns(2)
    with m1:
        st.markdown('<div class="memo-box memo-bull"><h4>🟢 Bull Case (Management Narrative)</h4></div>', unsafe_allow_html=True)
        st.markdown(memo["bull_case"])
    with m2:
        st.markdown('<div class="memo-box memo-bear"><h4>🔴 Bear / Forensic Case (Red-Team Rebuttal)</h4></div>', unsafe_allow_html=True)
        st.markdown(memo["bear_case"])

    st.markdown('<div class="memo-box memo-q"><h4>🎯 Top 10 Tough Questions for Management / Audit Committee</h4></div>', unsafe_allow_html=True)
    for idx, q in enumerate(memo["tough_questions"], start=1):
        st.markdown(f"**{idx}.** {q}")

    st.divider()
    st.markdown("### 📤 One-Click Boardroom Exports")
    safe_slug = "".join(ch if ch.isalnum() else "_" for ch in meta["company_name"]).strip("_")

    excel_bytes = generate_excel_report(company_data, forensics, compliance, roc, valuation)
    pdf_bytes = generate_pdf_report(company_data, forensics, compliance, roc, valuation, memo)

    dl1, dl2 = st.columns(2)
    dl1.download_button(
        label="📊 Download Excel Model (.xlsx)",
        data=excel_bytes,
        file_name=f"RedTeam_Model_{safe_slug}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        width="stretch",
    )
    dl2.download_button(
        label="📄 Download PDF Red-Team Report (.pdf)",
        data=pdf_bytes,
        file_name=f"RedTeam_Report_{safe_slug}.pdf",
        mime="application/pdf",
        type="primary",
        width="stretch",
    )
