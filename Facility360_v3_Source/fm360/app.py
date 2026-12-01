"""Facility360 - facility management command centre for Goa.   Run:  streamlit run app.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import streamlit as st                                    # noqa: E402

st.set_page_config(page_title="Facility360", page_icon="🏢", layout="wide", initial_sidebar_state="expanded")
from ui import common as C                                # noqa: E402
from ui import p_analysis, p_exec, p_import               # noqa: E402

st.markdown(C.CSS, unsafe_allow_html=True)
P = st.Page
pages = {
    "Management": [P(p_exec.overview, title="Overview", icon="📊", default=True),
                   P(p_exec.goa_map, title="Goa Site Map", icon="🗺️", url_path="goa-map"),
                   P(p_exec.client360, title="Client 360", icon="🔎", url_path="client-360")],
    "Performance": [P(p_analysis.revenue, title="Revenue", icon="💰", url_path="revenue"),
                    P(p_analysis.margin, title="Gross Margin", icon="📈", url_path="gross-margin"),
                    P(p_analysis.shortage, title="Manpower Shortage", icon="👷", url_path="manpower-shortage"),
                    P(p_analysis.attrition, title="Attrition", icon="🚪", url_path="attrition"),
                    P(p_analysis.consumption, title="Consumables", icon="🧴", url_path="consumables"),
                    P(p_analysis.complaints, title="Complaints & SLA", icon="📣", url_path="complaints")],
    "Data": [P(p_import.import_data, title="Import Data", icon="⬆️", url_path="import")],
}
nav = st.navigation(pages, expanded=True)
with st.sidebar:
    st.markdown("### 🏢 Facility360")
    st.caption("Goa facility management · fictional demo data")
    ms = C.months()
    st.selectbox("Month", ms, index=ms.index(C.month()), key="month", format_func=C.fmt_month)
    st.caption("INR, ex-GST. Gross margin = revenue − labour − consumables − other direct cost.")
    with st.expander("Demo controls"):
        if st.button("Reset demo data", help="Reloads Jun-Nov 2026 base data; removes imports and added sites"):
            C.reset_demo()
            st.rerun()
nav.run()
