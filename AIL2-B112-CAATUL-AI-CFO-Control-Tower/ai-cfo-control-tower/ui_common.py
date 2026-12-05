"""
Streamlit-specific display helpers shared across the home dashboard and all four module pages.

Deliberately kept OUT of core/ — core/ is pure pandas with zero UI dependency so it stays
testable without a running Streamlit server (see core/__init__.py docstring).
"""

from __future__ import annotations

import io
from typing import Optional

import pandas as pd
import streamlit as st

NAVY = "#0A1F44"
GOLD = "#C9A227"
WHITE = "#FFFFFF"
RISK_COLORS = {"High": "#B3261E", "Medium": "#C9A227", "Low": "#2E7D32"}

COMPANY_NAME = "ABC Industries Private Limited"
REPORTING_PERIOD = "September 2025 (vs August 2025)"


def inject_base_css():
    st.markdown(
        f"""
        <style>
        /* Force this app to be treated as a LIGHT page by the browser itself.
           Without this, Windows/Chrome/Edge "dark mode for web content" can silently
           force-invert form control colors (number/text inputs) to match a dark system
           theme, even though our own CSS and Streamlit theme both say light + navy text
           on white. That produces exactly "I type and nothing appears" — the typed
           characters are there, just rendered in a color the browser chose, not us. */
        :root, html, body {{ color-scheme: light only; }}

        /* Belt-and-suspenders: explicitly set visible, high-contrast colors directly on
           every text-entry widget, so typed/entered values are always readable regardless
           of theme cascading between the sidebar and main body, or browser dark-mode
           overrides on specific widgets. */
        [data-testid="stNumberInput"] input,
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stDateInput"] input,
        [data-testid="stSelectbox"] div[data-baseweb="select"] * {{
            color: {NAVY} !important;
            background-color: {WHITE} !important;
            -webkit-text-fill-color: {NAVY} !important;
        }}

        /* Sidebar nav fix — done directly in CSS rather than via config.toml's
           [theme.sidebar] table, because that table is only honoured by newer Streamlit
           releases than the one this project pins (1.40.1, chosen for pandas/numpy wheel
           compatibility). [data-testid="stSidebar"] has been a stable Streamlit internal
           hook across many releases, so this works regardless of theme-table support. */
        [data-testid="stSidebar"] {{
            background-color: {NAVY} !important;
        }}
        [data-testid="stSidebar"] * {{
            color: {WHITE} !important;
        }}
        [data-testid="stSidebarNav"] a {{
            border-radius: 6px;
        }}
        [data-testid="stSidebarNav"] a[aria-current="page"] {{
            background-color: rgba(201, 162, 39, 0.28) !important;
        }}
        [data-testid="stSidebarNav"] a:hover {{
            background-color: rgba(255, 255, 255, 0.08) !important;
        }}

        /* Responsive safety net: when the sidebar is open it narrows the main content
           area. Long titles/labels should wrap onto a new line rather than being clipped
           or forced into horizontal overflow/scroll. */
        .ct-header, .ct-header h1, .ct-header p,
        .ct-kpi, .ct-kpi .label, .ct-kpi .value {{
            max-width: 100%;
            overflow-wrap: break-word;
            word-break: break-word;
            white-space: normal;
        }}
        @media (max-width: 900px) {{
            .ct-header h1 {{ font-size: 1.2rem; }}
            .ct-kpi .value {{ font-size: 1.2rem; }}
        }}

        .ct-header {{
            background-color: {NAVY};
            color: {WHITE};
            padding: 1.1rem 1.5rem;
            border-radius: 10px;
            margin-bottom: 1.2rem;
            border-left: 6px solid {GOLD};
        }}
        .ct-header h1 {{ margin: 0; font-size: 1.5rem; color: {WHITE}; }}
        .ct-header p {{ margin: 0.2rem 0 0 0; color: #D6DEEE; font-size: 0.9rem; }}
        .ct-kpi {{
            background-color: {WHITE};
            border: 1px solid #E3E7EF;
            border-left: 5px solid {GOLD};
            border-radius: 8px;
            padding: 0.9rem 1rem;
            box-shadow: 0 1px 2px rgba(10,31,68,0.06);
        }}
        .ct-kpi .label {{ color: #5B6B88; font-size: 0.78rem; text-transform: uppercase;
                            letter-spacing: 0.04em; }}
        .ct-kpi .value {{ color: {NAVY}; font-size: 1.5rem; font-weight: 700; }}
        .ct-badge {{
            display: inline-block; padding: 0.15rem 0.6rem; border-radius: 999px;
            color: white; font-size: 0.75rem; font-weight: 600;
        }}
        .ct-synthetic-note {{
            background-color: #FFF8E6; border: 1px solid {GOLD}; border-radius: 6px;
            padding: 0.5rem 0.8rem; font-size: 0.82rem; color: #6B5300; margin-bottom: 1rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def page_header(title: str, subtitle: str = ""):
    st.markdown(
        f"""<div class="ct-header"><h1>{title}</h1>
        {f'<p>{subtitle}</p>' if subtitle else ''}</div>""",
        unsafe_allow_html=True,
    )


def synthetic_data_note():
    st.markdown(
        f"""<div class="ct-synthetic-note">All sample data in this application is
        <b>synthetically generated</b> for <b>{COMPANY_NAME}</b>, a fictional company created
        for demonstration purposes only. It does not represent any real company or client
        data.</div>""",
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str, column=None):
    target = column if column is not None else st
    target.markdown(
        f"""<div class="ct-kpi"><div class="label">{label}</div>
        <div class="value">{value}</div></div>""",
        unsafe_allow_html=True,
    )


def risk_badge(level: str) -> str:
    color = RISK_COLORS.get(level, "#5B6B88")
    return f'<span class="ct-badge" style="background-color:{color}">{level}</span>'


def format_inr(amount) -> str:
    try:
        return f"INR {amount:,.0f}"
    except (TypeError, ValueError):
        return str(amount)


def dataframe_to_excel_bytes(sheets: dict) -> bytes:
    """sheets: {sheet_name: DataFrame} -> xlsx bytes, ready for st.download_button."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name[:31], index=False)
    buffer.seek(0)
    return buffer.read()


def download_excel_button(sheets: dict, filename: str, label: str, key: str):
    data = dataframe_to_excel_bytes(sheets)
    st.download_button(label=label, data=data, file_name=filename,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key=key)


def load_excel_input(label: str, sample_path: str, sheet_name, key: str,
                      help_text: Optional[str] = None):
    """Shared upload-or-sample-data widget pattern used by all four module pages.
    Returns a pandas DataFrame (or dict of DataFrames if sheet_name is a list), or None."""
    col1, col2 = st.columns([3, 1])
    with col1:
        uploaded = st.file_uploader(label, type=["xlsx", "csv"], key=f"upload_{key}",
                                      help=help_text)
    with col2:
        st.write("")
        st.write("")
        use_sample = st.button("Use sample data", key=f"sample_{key}")

    if uploaded is not None:
        try:
            if uploaded.name.lower().endswith(".csv"):
                return pd.read_csv(uploaded)
            if isinstance(sheet_name, list):
                return {s: pd.read_excel(uploaded, sheet_name=s, skiprows=1) for s in sheet_name}
            return pd.read_excel(uploaded, sheet_name=sheet_name, skiprows=1)
        except Exception as exc:
            st.error(f"Could not read the uploaded file: {exc}")
            return None

    if use_sample or st.session_state.get(f"used_sample_{key}", False):
        st.session_state[f"used_sample_{key}"] = True
        try:
            if isinstance(sheet_name, list):
                return {s: pd.read_excel(sample_path, sheet_name=s, skiprows=1) for s in sheet_name}
            return pd.read_excel(sample_path, sheet_name=sheet_name, skiprows=1)
        except Exception as exc:
            st.error(f"Could not read the bundled sample file: {exc}")
            return None

    return None
