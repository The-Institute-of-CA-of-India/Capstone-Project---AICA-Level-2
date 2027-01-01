"""Professional CA software styling (white, light grey, mild blue palette)."""

from __future__ import annotations

import streamlit as st


CUSTOM_CSS = """
<style>
    .stApp { background-color: #F4F7FB; color: #1E293B; }
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1E3A5F 0%, #244775 100%);
        color: #FFFFFF;
    }
    /* Keep sidebar copy light, but let controls set readable foreground colors. */
    section[data-testid="stSidebar"] > div { color: #F1F5F9; }
    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h1,
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
    section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 { color: #F1F5F9 !important; }
    section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div {
        background-color: #FFFFFF !important;
        border-color: #CBD5E1 !important;
    }
    section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] span,
    section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] input {
        color: #1E293B !important;
        -webkit-text-fill-color: #1E293B !important;
    }
    section[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"],
    section[data-testid="stSidebar"] .stButton button {
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        background: #2E6BA6 !important;
        border: 1px solid #6FA0D0 !important;
        opacity: 1 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] *,
    section[data-testid="stSidebar"] .stButton button * {
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        opacity: 1 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover,
    section[data-testid="stSidebar"] .stButton button:hover {
        background: #397CB9 !important;
        border-color: #A7C5E2 !important;
    }
    section[data-testid="stSidebar"] .stRadio label {
        padding: 6px 10px;
        border-radius: 6px;
        transition: background 0.15s;
    }
    section[data-testid="stSidebar"] .stRadio label:hover { background: rgba(255,255,255,0.12); }

    .ca-header {
        background: #FFFFFF;
        border: 1px solid #DCE6F2;
        border-left: 5px solid #2E6BA6;
        border-radius: 10px;
        padding: 16px 22px;
        margin-bottom: 18px;
        box-shadow: 0 1px 4px rgba(30,58,95,0.06);
    }
    .ca-header h1 {
        color: #1E3A5F;
        font-size: 1.55rem;
        font-weight: 700;
        margin: 0 0 4px 0;
    }
    .ca-header p { color: #52677E; font-size: 0.88rem; margin: 0; }

    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #DCE6F2;
        border-top: 3px solid #2E6BA6;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 12px;
        box-shadow: 0 1px 3px rgba(30,58,95,0.05);
    }
    .kpi-card.green { border-top-color: #1E8E5A; background: #F2FBF6; }
    .kpi-card.amber { border-top-color: #C77D12; background: #FFFBF2; }
    .kpi-card.red { border-top-color: #C62828; background: #FFF5F5; }
    .kpi-label {
        font-size: 0.74rem;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #5C7088;
        font-weight: 600;
        margin-bottom: 4px;
    }
    .kpi-value {
        font-size: 1.28rem;
        font-weight: 700;
        color: #1E3A5F;
        line-height: 1.25;
    }
    .kpi-sub { font-size: 0.74rem; color: #64748B; margin-top: 4px; }

    .badge-pill {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
        background: #E7F1FA;
        color: #1E3A5F;
        border: 1px solid #C6DCEF;
        margin-right: 6px;
    }
    .badge-green { background: #E6F6ED; color: #166534; border-color: #BBF7D0; }
    .badge-amber { background: #FEF3C7; color: #92400E; border-color: #FDE68A; }

    .section-card {
        background: #FFFFFF;
        border: 1px solid #DCE6F2;
        border-radius: 10px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }
</style>
"""


def inject_styles():
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str, badges: list[str] | None = None):
    badge_html = ""
    if badges:
        badge_html = "<div style='margin-top:8px;'>" + "".join(
            f"<span class='badge-pill'>{b}</span>" for b in badges
        ) + "</div>"
    st.markdown(
        f"<div class='ca-header'><h1>{title}</h1><p>{subtitle}</p>{badge_html}</div>",
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str, sub: str = "", variant: str = ""):
    cls = f"kpi-card {variant}".strip()
    sub_html = f"<div class='kpi-sub'>{sub}</div>" if sub else ""
    st.markdown(
        f"<div class='{cls}'><div class='kpi-label'>{label}</div>"
        f"<div class='kpi-value'>{value}</div>{sub_html}</div>",
        unsafe_allow_html=True,
    )
