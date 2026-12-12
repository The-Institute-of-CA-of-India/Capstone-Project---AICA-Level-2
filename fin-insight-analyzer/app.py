import importlib.util
import subprocess
import sys

# Auto-install missing libraries if launched directly via `streamlit run app.py`
_AUTO_DEPS = [
    ("pandas", "pandas"),
    ("numpy", "numpy"),
    ("plotly", "plotly"),
    ("pymupdf", "pymupdf"),
    ("pdfplumber", "pdfplumber"),
    ("sklearn", "scikit-learn"),
    ("rapidfuzz", "rapidfuzz"),
    ("openpyxl", "openpyxl"),
    ("jinja2", "jinja2"),
]
_MISSING = [pip for mod, pip in _AUTO_DEPS if importlib.util.find_spec(mod) is None]
if _MISSING:
    subprocess.check_call([sys.executable, "-m", "pip", "install", *_MISSING])

from typing import Dict, List

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from ai_mapper import CANONICAL_ACCOUNTS, get_code_options
from database import (
    DB_PATH,
    delete_company,
    delete_filing,
    get_available_bases,
    get_company_filings,
    get_company_financial_matrix,
    get_label_memory,
    init_db,
    list_companies,
    save_filing_and_facts,
    save_label_memory,
    upsert_company,
)
from exporters import generate_excel_workbook, generate_offline_html_dashboard
from financial_engine import (
    build_peer_comparison,
    compute_financial_model,
    format_inr_cr,
    generate_management_alerts,
)
from pdf_extractor import (
    UNIT_MULTIPLIERS,
    detect_pdf_profile,
    extract_financials_from_pdf,
    merge_multi_pdf_extractions,
)
from sample_data import load_demo_companies

st.set_page_config(
    page_title="FinInsight — Corporate Financial & Peer Analyzer",
    layout="wide",
    initial_sidebar_state="expanded",
)
init_db()

# --- Custom Styling ---
st.markdown(
    """
    <style>
    .alert-box { padding: 12px 16px; border-radius: 8px; margin-bottom: 10px; border-left: 5px solid #64748b; }
    .alert-CRITICAL { background: #fef2f2; border-left-color: #dc2626; color: #7f1d1d; }
    .alert-WATCH { background: #fffbeb; border-left-color: #d97706; color: #78350f; }
    .alert-STRENGTH { background: #f0fdf4; border-left-color: #16a34a; color: #14532d; }
    </style>
    """,
    unsafe_allow_html=True,
)


# =========================================================
# Plotly Chart Builders (shared by live UI & offline HTML)
# =========================================================
def fig_rev_ebitda_pat(derived: pd.DataFrame, ratios: pd.DataFrame) -> go.Figure:
    yrs = derived.columns.tolist()
    fig = go.Figure()
    fig.add_trace(go.Bar(x=yrs, y=derived.loc["Revenue (₹ Cr)"], name="Revenue (₹ Cr)", marker_color="#1e3a5f"))
    fig.add_trace(go.Bar(x=yrs, y=derived.loc["EBITDA (₹ Cr)"], name="EBITDA (₹ Cr)", marker_color="#0ea5e9"))
    fig.add_trace(go.Bar(x=yrs, y=derived.loc["PAT (₹ Cr)"], name="PAT (₹ Cr)", marker_color="#10b981"))
    fig.add_trace(
        go.Scatter(
            x=yrs,
            y=ratios.loc["EBITDA Margin (%)"],
            name="EBITDA Margin (%)",
            yaxis="y2",
            mode="lines+markers",
            line=dict(color="#f59e0b", width=3),
        )
    )
    fig.update_layout(
        title="Revenue, EBITDA & PAT Growth with EBITDA Margin (%)",
        barmode="group",
        yaxis=dict(title="INR Crores"),
        yaxis2=dict(title="Margin (%)", overlaying="y", side="right"),
        legend=dict(orientation="h", y=-0.2),
        height=410,
        margin=dict(t=50, b=60),
    )
    return fig


def fig_returns_dupont(ratios: pd.DataFrame) -> go.Figure:
    yrs = ratios.columns.tolist()
    fig = go.Figure()
    for metric, color in [("ROE (%)", "#1e3a5f"), ("ROCE (%)", "#0ea5e9"), ("ROA (%)", "#10b981")]:
        fig.add_trace(
            go.Scatter(x=yrs, y=ratios.loc[metric], name=metric, mode="lines+markers", line=dict(width=3, color=color))
        )
    fig.update_layout(
        title="Capital Return Trajectory: ROE, ROCE & ROA (%)",
        yaxis_title="Percentage (%)",
        legend=dict(orientation="h", y=-0.2),
        height=390,
        margin=dict(t=50, b=60),
    )
    return fig


def fig_dupont_drivers(ratios: pd.DataFrame) -> go.Figure:
    yrs = ratios.columns.tolist()
    fig = go.Figure()
    fig.add_trace(
        go.Bar(x=yrs, y=ratios.loc["DuPont: Net Margin (%)"], name="Net Margin (%)", marker_color="#3b82f6")
    )
    fig.add_trace(
        go.Scatter(
            x=yrs,
            y=ratios.loc["DuPont: Asset Turnover (x)"],
            name="Asset Turnover (x)",
            yaxis="y2",
            mode="lines+markers",
            line=dict(color="#10b981", width=3),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=yrs,
            y=ratios.loc["DuPont: Equity Multiplier (x)"],
            name="Equity Multiplier (x)",
            yaxis="y2",
            mode="lines+markers",
            line=dict(color="#ef4444", width=3, dash="dot"),
        )
    )
    fig.update_layout(
        title="3-Step DuPont Drivers of ROE",
        yaxis=dict(title="Net Margin (%)"),
        yaxis2=dict(title="Multiple (x)", overlaying="y", side="right"),
        legend=dict(orientation="h", y=-0.2),
        height=390,
        margin=dict(t=50, b=60),
    )
    return fig


def fig_liquidity_leverage(ratios: pd.DataFrame) -> go.Figure:
    yrs = ratios.columns.tolist()
    fig = go.Figure()
    fig.add_trace(go.Bar(x=yrs, y=ratios.loc["Current Ratio (x)"], name="Current Ratio (x)", marker_color="#0ea5e9"))
    fig.add_trace(go.Bar(x=yrs, y=ratios.loc["Debt-to-Equity (x)"], name="Debt-to-Equity (x)", marker_color="#ef4444"))
    fig.add_trace(
        go.Scatter(
            x=yrs,
            y=ratios.loc["Interest Coverage Ratio (x)"],
            name="Interest Coverage (x)",
            yaxis="y2",
            mode="lines+markers",
            line=dict(color="#1e3a5f", width=3),
        )
    )
    fig.update_layout(
        title="Liquidity, Leverage & Debt Service Cushion",
        barmode="group",
        yaxis=dict(title="Ratio (x)"),
        yaxis2=dict(title="Interest Coverage (x)", overlaying="y", side="right"),
        legend=dict(orientation="h", y=-0.2),
        height=390,
        margin=dict(t=50, b=60),
    )
    return fig


def fig_working_capital_cycle(ratios: pd.DataFrame) -> go.Figure:
    yrs = ratios.columns.tolist()
    fig = go.Figure()
    fig.add_trace(go.Bar(x=yrs, y=ratios.loc["Inventory Days (DIO)"], name="Inventory Days (DIO)", marker_color="#6366f1"))
    fig.add_trace(go.Bar(x=yrs, y=ratios.loc["Receivable Days (DSO)"], name="Receivable Days (DSO)", marker_color="#f59e0b"))
    fig.add_trace(go.Bar(x=yrs, y=-ratios.loc["Payable Days (DPO)"], name="Payable Days (-DPO)", marker_color="#10b981"))
    fig.add_trace(
        go.Scatter(
            x=yrs,
            y=ratios.loc["Cash Conversion Cycle (Days)"],
            name="Net CCC (Days)",
            mode="lines+markers",
            line=dict(color="#0f172a", width=3),
        )
    )
    fig.update_layout(
        title="Working Capital Efficiency: Cash Conversion Cycle (Days)",
        barmode="relative",
        yaxis_title="Days",
        legend=dict(orientation="h", y=-0.2),
        height=390,
        margin=dict(t=50, b=60),
    )
    return fig


def fig_cashflow_quality(derived: pd.DataFrame, ratios: pd.DataFrame) -> go.Figure:
    yrs = derived.columns.tolist()
    fig = go.Figure()
    fig.add_trace(go.Bar(x=yrs, y=derived.loc["EBITDA (₹ Cr)"], name="EBITDA (₹ Cr)", marker_color="#94a3b8"))
    fig.add_trace(go.Bar(x=yrs, y=derived.loc["Operating Cash Flow (₹ Cr)"], name="Operating Cash Flow (CFO)", marker_color="#0ea5e9"))
    fig.add_trace(go.Bar(x=yrs, y=derived.loc["Free Cash Flow (₹ Cr)"], name="Free Cash Flow (FCF)", marker_color="#10b981"))
    fig.add_trace(
        go.Scatter(
            x=yrs,
            y=ratios.loc["CFO / EBITDA (%)"],
            name="CFO / EBITDA (%)",
            yaxis="y2",
            mode="lines+markers",
            line=dict(color="#1e3a5f", width=3),
        )
    )
    fig.update_layout(
        title="Cash Realization: EBITDA vs. CFO vs. Free Cash Flow",
        barmode="group",
        yaxis=dict(title="INR Crores"),
        yaxis2=dict(title="CFO / EBITDA (%)", overlaying="y", side="right"),
        legend=dict(orientation="h", y=-0.2),
        height=400,
        margin=dict(t=50, b=60),
    )
    return fig


def fig_altman_z(ratios: pd.DataFrame) -> go.Figure:
    yrs = ratios.columns.tolist()
    vals = ratios.loc["Altman Z''-Score"]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=yrs,
            y=vals,
            mode="lines+markers+text",
            text=[f"{v:.2f}" if pd.notna(v) else "" for v in vals],
            textposition="top center",
            line=dict(color="#1e3a5f", width=3),
            name="Altman Z''-Score",
        )
    )
    fig.add_hline(y=2.6, line_dash="dash", line_color="#16a34a", annotation_text="Safe Zone (> 2.6)")
    fig.add_hline(y=1.1, line_dash="dash", line_color="#dc2626", annotation_text="Distress Zone (< 1.1)")
    fig.update_layout(
        title="Financial Health Trajectory (Altman Z''-Score — Corporate Model)",
        yaxis_title="Z''-Score",
        height=380,
        margin=dict(t=50, b=40),
    )
    return fig


def fig_peer_radar(peer_df: pd.DataFrame, comp_names: List[str]) -> go.Figure:
    metrics = ["EBITDA Margin (%)", "ROCE (%)", "ROE (%)", "Current Ratio (x)", "Altman Z''-Score"]
    avail = [m for m in metrics if m in peer_df.index]
    fig = go.Figure()
    for comp in comp_names:
        raw = [float(peer_df.loc[m, comp]) if pd.notna(peer_df.loc[m, comp]) else 0.0 for m in avail]
        norm = []
        for idx, m in enumerate(avail):
            row_vals = [abs(float(peer_df.loc[m, c])) for c in comp_names if pd.notna(peer_df.loc[m, c])]
            mx = max(row_vals) if row_vals else 1.0
            norm.append(round((max(raw[idx], 0.0) / (mx if mx > 0 else 1.0)) * 100.0, 1))
        fig.add_trace(go.Scatterpolar(r=norm + [norm[0]], theta=avail + [avail[0]], fill="toself", name=comp))
    fig.update_layout(
        title="Normalized Peer Scorecard (100 = Group Leader per Metric)",
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        legend=dict(orientation="h", y=-0.2),
        height=420,
    )
    return fig


def fig_peer_scatter(peer_df: pd.DataFrame, comp_names: List[str]) -> go.Figure:
    rows = []
    for c in comp_names:
        rev_val = peer_df.loc["Revenue (₹ Cr)", c]
        rev_size = max(float(rev_val), 10.0) if pd.notna(rev_val) else 10.0
        rows.append({
            "Company": c,
            "EBITDA Margin (%)": peer_df.loc["EBITDA Margin (%)", c],
            "ROCE (%)": peer_df.loc["ROCE (%)", c],
            "Revenue (₹ Cr)": rev_size,
        })
    sdf = pd.DataFrame(rows).dropna()
    fig = px.scatter(
        sdf,
        x="EBITDA Margin (%)",
        y="ROCE (%)",
        size="Revenue (₹ Cr)",
        color="Company",
        text="Company",
        title="Strategic Positioning: EBITDA Margin vs. ROCE (Bubble = Revenue)",
        height=420,
    )
    fig.update_traces(textposition="top center")
    return fig


def fig_indexed_growth(company_models: Dict[str, Dict[str, pd.DataFrame]], metric: str = "Revenue (₹ Cr)") -> go.Figure:
    fig = go.Figure()
    for comp, mdl in company_models.items():
        d = mdl["derived"]
        if d.empty or metric not in d.index:
            continue
        s = d.loc[metric].dropna()
        if s.empty or abs(float(s.iloc[0])) < 1e-6:
            continue
        indexed = (s / float(s.iloc[0])) * 100.0
        fig.add_trace(go.Scatter(x=indexed.index.tolist(), y=indexed.values, mode="lines+markers", name=comp, line=dict(width=3)))
    fig.update_layout(
        title=f"Indexed Multi-Year Trajectory: {metric} (Base Year = 100)",
        yaxis_title="Index (Base = 100)",
        legend=dict(orientation="h", y=-0.2),
        height=390,
    )
    return fig


# =========================================================
# Sidebar: Company, Basis, Peers & Database Controls
# =========================================================
st.sidebar.title("FinInsight Analyzer")
st.sidebar.caption("Corporate BS + P&L + Cash Flow | 100% Offline")

companies_df = list_companies()

if companies_df.empty:
    st.sidebar.info("Database is empty. Upload Annual Report PDFs or load the 5-year demo dataset below.")
if st.sidebar.button("Load 5-Yr Demo Dataset (3 Peers)", width="stretch"):
    n = load_demo_companies()
    st.sidebar.success(f"Loaded {n} corporate peer companies (FY21–FY25) into SQLite.")
    st.rerun()

st.sidebar.divider()
selected_company_name = None
selected_company_id = None
selected_basis = "Consolidated"
selected_peers: List[str] = []

if not companies_df.empty:
    comp_map = dict(zip(companies_df["name"], companies_df["id"]))
    selected_company_name = st.sidebar.selectbox("Focus Company", companies_df["name"].tolist())
    selected_company_id = int(comp_map[selected_company_name])

    avail_bases = get_available_bases(selected_company_id)
    if not avail_bases:
        avail_bases = ["Consolidated"]
    selected_basis = st.sidebar.radio(
        "Reporting Basis (Prefers Consolidated)",
        avail_bases,
        index=0,
        horizontal=True,
    )

    peer_choices = [n for n in companies_df["name"].tolist() if n != selected_company_name]
    selected_peers = st.sidebar.multiselect(
        "Compare Against Peer Companies",
        peer_choices,
        default=peer_choices[:2] if len(peer_choices) >= 1 else [],
    )

    with st.sidebar.expander("SQLite Database Manager"):
        filings_df = get_company_filings(selected_company_id)
        if not filings_df.empty:
            st.dataframe(filings_df[["fiscal_year", "basis", "original_unit"]], width="stretch", hide_index=True)
            del_fy = st.selectbox(
                "Delete a specific filing",
                ["-- Select --"] + [f"{r.id} | {r.fiscal_year} ({r.basis})" for r in filings_df.itertuples()],
            )
            if del_fy != "-- Select --" and st.button("Delete Selected Filing", width="stretch"):
                delete_filing(int(del_fy.split("|")[0].strip()))
                st.rerun()
        if st.button(f"Delete Company: {selected_company_name}", type="secondary", width="stretch"):
            delete_company(selected_company_id)
            st.rerun()


# =========================================================
# Main Tabs
# =========================================================
st.title("Corporate Financial Intelligence & Peer Benchmarking Platform")

tabs = st.tabs(
    [
        "1. Upload & Verify PDFs",
        "2. Executive Overview & Decisions",
        "3. Profitability & DuPont",
        "4. Capital Structure & Working Capital",
        "5. Cash Flow & Health",
        "6. Peer Comparison",
        "7. Export (Excel + Offline HTML)",
    ]
)

# ---------------------------------------------------------
# TAB 1: Upload & Verify PDFs (1–5+ Years, Digital & Scanned)
# ---------------------------------------------------------
with tabs[0]:
    st.subheader("Ingest Corporate Annual Reports or Financial Statement PDFs (1 to 5+ Years)")
    st.caption(
        "Supports full MCA / listed Annual Reports and scanned PDFs. "
        "Extracts Consolidated statements by default (switchable to Standalone), auto-maps Schedule III line items offline, and saves verified figures to SQLite."
    )

    col_c1, col_c2, col_c3 = st.columns([2, 1.5, 1])
    with col_c1:
        in_company = st.text_input("Company Name", value=selected_company_name or "", placeholder="e.g., Infosys Ltd or ABC Manufacturing Pvt Ltd")
    with col_c2:
        in_sector = st.text_input("Industry / Sector", value="Manufacturing / Corporate")
    with col_c3:
        in_basis = st.selectbox("Preferred Basis", ["Consolidated", "Standalone"], index=0)

    uploaded_pdfs = st.file_uploader(
        "Browse & Select Annual Report / Financial Statement PDF(s) (1 to 5+ files)",
        type=["pdf"],
        accept_multiple_files=True,
    )

    col_o1, col_o2, col_o3 = st.columns([1.2, 1.4, 1])
    with col_o1:
        unit_choice = st.selectbox("Reporting Unit", ["Auto-Detect"] + list(UNIT_MULTIPLIERS.keys()), index=0)
    with col_o2:
        manual_pages = st.text_input(
            "Target Page Range (Recommended for large scanned PDFs)",
            placeholder="Leave blank for auto-detect, or enter e.g. 142-150",
        )
    with col_o3:
        force_ocr = st.checkbox("Force Offline OCR (Scanned PDF)", value=False)

    if uploaded_pdfs:
        if st.button("Extract & AI-Map Selected PDF(s)", type="primary", width="stretch"):
            if not in_company.strip():
                st.error("Please enter a Company Name first.")
            else:
                lbl_mem = get_label_memory()
                extracted_dfs: List[pd.DataFrame] = []
                logs: List[str] = []
                progress = st.progress(0)
                for idx, up in enumerate(uploaded_pdfs):
                    pdf_bytes = up.read()
                    prof = detect_pdf_profile(pdf_bytes)
                    fallback_fy = f"FY{25 - idx}"
                    with st.spinner(f"Parsing {up.name} ({prof['total_pages']} pages, {'Scanned' if prof['is_scanned'] else 'Digital'})..."):
                        try:
                            df_one, meta = extract_financials_from_pdf(
                                pdf_bytes=pdf_bytes,
                                preferred_basis=in_basis,
                                unit_override=None if unit_choice == "Auto-Detect" else unit_choice,
                                manual_pages=manual_pages,
                                force_ocr=force_ocr,
                                label_memory=lbl_mem,
                                fallback_year=fallback_fy,
                            )
                            extracted_dfs.append(df_one)
                            logs.append(
                                f"**{up.name}** -> Pages parsed: `{meta['pages_parsed']}` | "
                                f"Unit: `{meta['unit_used']}` | OCR used: `{meta['used_ocr']}` | "
                                f"Years: `{meta['years']}` | Lines mapped: `{len(df_one)}`"
                            )
                        except Exception as exc:
                            st.error(f"Could not process {up.name}: {exc}")
                            logs.append(f"**{up.name}** -> Error: `{exc}`")
                    progress.progress((idx + 1) / len(uploaded_pdfs))

                merged_df = merge_multi_pdf_extractions(extracted_dfs)
                st.session_state["staging_df"] = merged_df
                st.session_state["staging_meta"] = {
                    "company": in_company.strip(),
                    "sector": in_sector.strip(),
                    "basis": in_basis,
                    "files": ", ".join(u.name for u in uploaded_pdfs),
                    "unit": unit_choice,
                    "logs": logs,
                }

    with st.expander("Need to enter or adjust figures manually without a PDF?"):
        man_years_str = st.text_input("Fiscal Years (comma-separated)", value="FY23, FY24, FY25")
        if st.button("Load Blank Corporate Schedule III Template"):
            if not in_company.strip():
                st.error("Enter a Company Name above first.")
            else:
                yrs = [y.strip() for y in man_years_str.split(",") if y.strip()]
                rows = []
                for acct in CANONICAL_ACCOUNTS:
                    rec = {
                        "statement": acct["statement"],
                        "canonical_code": acct["code"],
                        "standard_name": acct["label"],
                        "raw_label": acct["label"],
                        "confidence": 1.0,
                    }
                    for y in yrs:
                        rec[y] = 0.0
                    rows.append(rec)
                st.session_state["staging_df"] = pd.DataFrame(rows)
                st.session_state["staging_meta"] = {
                    "company": in_company.strip(),
                    "sector": in_sector.strip(),
                    "basis": in_basis,
                    "files": "Manual Entry",
                    "unit": "INR Crores",
                    "logs": ["Loaded blank Corporate Schedule III template (INR Crores)."],
                }

    if "staging_df" in st.session_state:
        meta = st.session_state["staging_meta"]
        st.divider()
        st.markdown("### Verification Grid (All figures normalized to INR Crores)")
        for line in meta["logs"]:
            st.markdown(f"- {line}")

        sdf = st.session_state["staging_df"]
        if sdf.empty:
            st.warning(
                "No Schedule III rows were automatically extracted from the selected pages. "
                "Try entering the exact financial statement page numbers (e.g., `142-150`) above, "
                "enable **Force Offline OCR** if it is a scanned PDF, or use the manual template."
            )
        else:
            st.info(
                "Review extracted figures and AI-mapped codes below. You can edit any cell directly; "
                "corrections to `canonical_code` are automatically saved to the app's offline AI memory."
            )
            edited = st.data_editor(
                sdf,
                width="stretch",
                num_rows="dynamic",
                column_config={
                    "statement": st.column_config.SelectboxColumn("Stmt", options=["BS", "PL", "CF"], width="small"),
                    "canonical_code": st.column_config.SelectboxColumn("Canonical Code", options=get_code_options()),
                    "confidence": st.column_config.ProgressColumn("AI Conf.", min_value=0.0, max_value=1.0),
                },
            )
            if st.button("Save Verified Financials to SQLite Database", type="primary", width="stretch"):
                cid = upsert_company(meta["company"], meta["sector"])
                meta_cols = {"statement", "canonical_code", "standard_name", "raw_label", "confidence"}
                yr_cols = [c for c in edited.columns if c not in meta_cols]

                for _, row in edited.iterrows():
                    if row.get("canonical_code") and row.get("raw_label"):
                        save_label_memory(str(row["raw_label"]), str(row["statement"]), str(row["canonical_code"]))

                saved_years = []
                for yr in yr_cols:
                    facts = []
                    for _, row in edited.iterrows():
                        val = row[yr]
                        if pd.notna(val) and row.get("canonical_code") not in (None, "", "UNMAPPED"):
                            facts.append(
                                {
                                    "statement": row["statement"],
                                    "canonical_code": row["canonical_code"],
                                    "raw_label": row.get("raw_label", ""),
                                    "amount_cr": float(val),
                                    "confidence": float(row.get("confidence", 1.0)),
                                }
                            )
                    if facts:
                        save_filing_and_facts(
                            company_id=cid,
                            fiscal_year=str(yr),
                            basis=meta["basis"],
                            facts=facts,
                            source_file=meta["files"],
                            original_unit=meta["unit"],
                        )
                        saved_years.append(str(yr))

                del st.session_state["staging_df"]
                st.success(f"Saved {meta['company']} ({meta['basis']}) for years: {', '.join(saved_years)} to SQLite!")
                st.rerun()


# =========================================================
# Guard for Analytics Tabs when DB is empty
# =========================================================
if selected_company_id is None:
    for t in tabs[1:]:
        with t:
            st.info("Upload at least one Annual Report in Tab 1 or click **Load 5-Yr Demo Dataset (3 Peers)** in the sidebar to explore the dashboard.")
    st.stop()

focus_matrix_full = get_company_financial_matrix(selected_company_id, selected_basis)
if focus_matrix_full.empty:
    for t in tabs[1:]:
        with t:
            st.warning(f"No {selected_basis} filings found for {selected_company_name}.")
    st.stop()

all_years = focus_matrix_full.columns.tolist()
chosen_years = st.sidebar.multiselect("Filter Fiscal Years", all_years, default=all_years)
if not chosen_years:
    chosen_years = all_years
focus_matrix = focus_matrix_full[sorted(chosen_years)]
focus_model = compute_financial_model(focus_matrix)

comp_name_to_id = dict(zip(companies_df["name"], companies_df["id"]))
peer_models: Dict[str, Dict[str, pd.DataFrame]] = {selected_company_name: focus_model}
for p_name in selected_peers:
    pid = int(comp_name_to_id[p_name])
    p_bases = get_available_bases(pid)
    use_basis = selected_basis if selected_basis in p_bases else (p_bases[0] if p_bases else "Consolidated")
    p_mat = get_company_financial_matrix(pid, use_basis)
    if not p_mat.empty:
        peer_models[p_name] = compute_financial_model(p_mat)

latest_year = focus_matrix.columns[-1]
peer_comp_df = (
    build_peer_comparison(peer_models, selected_company_name, latest_year)
    if len(peer_models) > 1
    else pd.DataFrame()
)
alerts = generate_management_alerts(selected_company_name, focus_model, peer_comp_df)

chart_rev = fig_rev_ebitda_pat(focus_model["derived"], focus_model["ratios"])
chart_ret = fig_returns_dupont(focus_model["ratios"])
chart_dup = fig_dupont_drivers(focus_model["ratios"])
chart_liq = fig_liquidity_leverage(focus_model["ratios"])
chart_ccc = fig_working_capital_cycle(focus_model["ratios"])
chart_cf = fig_cashflow_quality(focus_model["derived"], focus_model["ratios"])
chart_z = fig_altman_z(focus_model["ratios"])


# ---------------------------------------------------------
# TAB 2: Executive Overview & Management Decision Signals
# ---------------------------------------------------------
with tabs[1]:
    st.subheader(f"{selected_company_name} — Executive Overview ({selected_basis} | {latest_year})")
    d = focus_model["derived"]
    r = focus_model["ratios"]

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Revenue", format_inr_cr(d.loc["Revenue (₹ Cr)", latest_year]), f"{r.loc['Revenue Growth YoY (%)', latest_year]:.1f}% YoY" if pd.notna(r.loc["Revenue Growth YoY (%)", latest_year]) else None)
    k2.metric("EBITDA Margin", f"{r.loc['EBITDA Margin (%)', latest_year]:.2f}%" if pd.notna(r.loc["EBITDA Margin (%)", latest_year]) else "N/A")
    k3.metric("PAT", format_inr_cr(d.loc["PAT (₹ Cr)", latest_year]), f"{r.loc['PAT Growth YoY (%)', latest_year]:.1f}% YoY" if pd.notna(r.loc["PAT Growth YoY (%)", latest_year]) else None)
    k4.metric("ROCE", f"{r.loc['ROCE (%)', latest_year]:.1f}%" if pd.notna(r.loc["ROCE (%)", latest_year]) else "N/A")
    k5.metric("Debt / Equity", f"{r.loc['Debt-to-Equity (x)', latest_year]:.2f}x" if pd.notna(r.loc["Debt-to-Equity (x)", latest_year]) else "N/A")
    k6.metric("Free Cash Flow", format_inr_cr(d.loc["Free Cash Flow (₹ Cr)", latest_year]))

    st.divider()
    col_left, col_right = st.columns([1.35, 1])
    with col_left:
        st.plotly_chart(chart_rev, width="stretch")
    with col_right:
        st.markdown("### Management Attention & Decision Signals")
        if not alerts:
            st.success("All monitored financial health indicators are within standard comfort thresholds.")
        for al in alerts:
            st.markdown(
                f"""<div class="alert-box alert-{al['severity']}">
                <strong>[{al['severity']}] {al['area']}</strong><br/>
                {al['finding']}<br/>
                <em>Action:</em> {al['action']}
                </div>""",
                unsafe_allow_html=True,
            )

    st.markdown("### Multi-Year Financial Summary (INR Crores)")
    st.dataframe(d.round(2), width="stretch")


# ---------------------------------------------------------
# TAB 3: Profitability & 3-Step DuPont Analysis
# ---------------------------------------------------------
with tabs[2]:
    st.subheader(f"Profitability, Margin Structure & DuPont Decomposition ({selected_basis})")
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(chart_ret, width="stretch")
    with c2:
        st.plotly_chart(chart_dup, width="stretch")

    st.markdown("### Common-Size Statement of Profit & Loss (% of Revenue)")
    st.dataframe(focus_model["common_size_pl"].round(2), width="stretch")


# ---------------------------------------------------------
# TAB 4: Capital Structure & Working Capital Cycle
# ---------------------------------------------------------
with tabs[3]:
    st.subheader(f"Liquidity, Solvency & Working Capital Efficiency ({selected_basis})")
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(chart_liq, width="stretch")
    with c2:
        st.plotly_chart(chart_ccc, width="stretch")

    st.markdown("### Common-Size Balance Sheet (% of Total Assets)")
    st.dataframe(focus_model["common_size_bs"].round(2), width="stretch")


# ---------------------------------------------------------
# TAB 5: Cash Flow Quality & Altman Z''-Score
# ---------------------------------------------------------
with tabs[4]:
    st.subheader(f"Earnings Quality, Cash Generation & Financial Health ({selected_basis})")
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(chart_cf, width="stretch")
    with c2:
        st.plotly_chart(chart_z, width="stretch")

    st.markdown("### Complete Ratio & Efficiency Schedule")
    st.dataframe(focus_model["ratios"].round(2), width="stretch")


# ---------------------------------------------------------
# TAB 6: Multi-Company Peer Benchmarking
# ---------------------------------------------------------
with tabs[5]:
    st.subheader("Multi-Company Peer Comparison & Benchmarking")
    if len(peer_models) < 2:
        st.info("Select one or more peer companies in the left sidebar (or upload additional companies in Tab 1) to enable peer benchmarking.")
    else:
        comp_names = list(peer_models.keys())
        peer_yr = st.selectbox("Benchmark Fiscal Year", sorted(chosen_years, reverse=True), index=0)
        active_peer_df = build_peer_comparison(peer_models, selected_company_name, peer_yr)

        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(fig_peer_radar(active_peer_df, comp_names), width="stretch")
        with c2:
            st.plotly_chart(fig_peer_scatter(active_peer_df, comp_names), width="stretch")

        idx_metric = st.selectbox(
            "Multi-Year Indexed Comparison (Base Year = 100)",
            ["Revenue (₹ Cr)", "EBITDA (₹ Cr)", "PAT (₹ Cr)", "Operating Cash Flow (₹ Cr)"],
        )
        st.plotly_chart(fig_indexed_growth(peer_models, idx_metric), width="stretch")

        st.markdown(f"### Side-by-Side Peer Matrix — {peer_yr}")
        st.dataframe(active_peer_df.round(2), width="stretch")


# ---------------------------------------------------------
# TAB 7: Export Center (Live-Formula Excel + Offline HTML)
# ---------------------------------------------------------
with tabs[6]:
    st.subheader("Download Management Deliverables")
    st.write(
        "Export a formatted **Excel workbook** (with live Excel formulas for ratios and peer averages) "
        "and a **100% offline interactive HTML dashboard** that opens in any browser without Python or internet access."
    )

    export_figs = [chart_rev, chart_ret, chart_dup, chart_liq, chart_ccc, chart_cf, chart_z]
    if len(peer_models) > 1 and not peer_comp_df.empty:
        export_figs.append(fig_peer_radar(peer_comp_df, list(peer_models.keys())))
        export_figs.append(fig_indexed_growth(peer_models, "Revenue (₹ Cr)"))

    safe_slug = "".join(ch if ch.isalnum() else "_" for ch in selected_company_name).strip("_")

    col_e1, col_e2, col_e3 = st.columns(3)
    with col_e1:
        xlsx_bytes = generate_excel_workbook(
            company_name=selected_company_name,
            basis=selected_basis,
            matrix=focus_matrix,
            model=focus_model,
            alerts=alerts,
            peer_df=peer_comp_df if not peer_comp_df.empty else None,
            peer_year=latest_year,
        )
        st.download_button(
            label="Download Live-Formula Excel (.xlsx)",
            data=xlsx_bytes,
            file_name=f"{safe_slug}_{selected_basis}_Analysis.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            width="stretch",
        )

    with col_e2:
        html_bytes = generate_offline_html_dashboard(
            company_name=selected_company_name,
            basis=selected_basis,
            model=focus_model,
            alerts=alerts,
            figures=export_figs,
            peer_df=peer_comp_df if not peer_comp_df.empty else None,
            peer_year=latest_year,
        )
        st.download_button(
            label="Download Offline Interactive HTML (.html)",
            data=html_bytes,
            file_name=f"{safe_slug}_{selected_basis}_Offline_Dashboard.html",
            mime="text/html",
            type="primary",
            width="stretch",
        )

    with col_e3:
        if DB_PATH.exists():
            st.download_button(
                label="Backup SQLite Database (.db)",
                data=DB_PATH.read_bytes(),
                file_name="financials.db",
                mime="application/octet-stream",
                width="stretch",
            )
