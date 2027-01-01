"""CATaxEdge – Income Tax Computation and Advance Tax Calculator (Streamlit App)."""

from __future__ import annotations

import streamlit as st

from core.advance_tax import compute_advance_tax_and_interest
from core.sample_data import get_sample_case_names, load_sample_case
from core.storage import (
    delete_client,
    export_case_json,
    get_db_path,
    import_case_json,
    list_clients,
    load_client,
    save_client,
)
from core.tax_engine import compute_full_comparison
from ui.dashboard import render_dashboard
from ui.pages_inputs import render_deductions, render_income_details, render_taxpayer_details
from ui.pages_outputs import (
    render_advance_tax,
    render_regime_comparison,
    render_reports,
    render_tax_computation,
)
from ui.styles import inject_styles

st.set_page_config(
    page_title="CATaxEdge – Income Tax & Advance Tax Calculator",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_styles()

_PROFILE_WIDGET_KEYS = (
    "profile_name", "profile_category", "profile_pan", "profile_dob",
    "profile_residential_status", "profile_tax_period", "profile_has_business",
    "profile_is_govt_employee", "profile_is_audit_case",
)


def _load_blank_case_on_select() -> None:
    """Clear sample data as soon as the blank option is selected."""
    choice = st.session_state.get("sample_choice", "")
    if choice.startswith("1."):
        st.session_state.active_sample = choice
        st.session_state.tax_case = load_sample_case(choice)
        for key in _PROFILE_WIDGET_KEYS:
            st.session_state.pop(key, None)


# Start with the first listed scenario (Blank / Start Fresh).
if "tax_case" not in st.session_state:
    st.session_state.sample_names = get_sample_case_names()
    st.session_state.active_sample = st.session_state.sample_names[0]
    st.session_state.tax_case = load_sample_case(st.session_state.active_sample)

# Sidebar branding, sample loader, active regime & navigation
with st.sidebar:
    st.markdown("## 🧾 CATaxEdge")
    st.caption("Indian Income Tax & Advance Tax Suite\nIT Act, 2025 & 1961 | AICA L2 Capstone")
    st.divider()

    nav_options = [
        "1. Dashboard",
        "2. Taxpayer Details",
        "3. Income Details",
        "4. Deductions",
        "5. Tax Computation",
        "6. Old vs New Regime",
        "7. Advance Tax & Interest",
        "8. Reports",
    ]
    selected_page = st.radio("Navigation", nav_options, index=0)

    st.divider()
    selected_regime = st.radio("Active Regime View", ["New", "Old"], index=0, horizontal=True)

    st.divider()
    st.markdown("**Load Sample Case**")
    sample_choice = st.selectbox(
        "Sample Scenarios",
        st.session_state.sample_names,
        index=st.session_state.sample_names.index(st.session_state.active_sample),
        label_visibility="collapsed",
        key="sample_choice",
        on_change=_load_blank_case_on_select,
    )
    if st.button("Load Selected Case", width="stretch"):
        st.session_state.active_sample = sample_choice
        st.session_state.tax_case = load_sample_case(sample_choice)
        if sample_choice.startswith("1."):
            for key in _PROFILE_WIDGET_KEYS:
                st.session_state.pop(key, None)
        st.rerun()

    st.divider()
    with st.expander("💾 Saved Clients (Local DB)", expanded=False):
        if st.button("Save Current Client", width="stretch", type="primary"):
            saved = save_client(st.session_state.tax_case)
            st.success(f"Saved: {saved['name']} ({saved['pan']})")

        saved_list = list_clients()
        if saved_list:
            client_labels = {
                c["id"]: f"{c['name']} | {c['pan']} | {c['tax_period']}"
                for c in saved_list
            }
            chosen_id = st.selectbox(
                "Saved Records",
                options=list(client_labels.keys()),
                format_func=lambda cid: client_labels[cid],
                label_visibility="collapsed",
            )
            sc1, sc2 = st.columns(2)
            if sc1.button("Load", width="stretch", key="btn_load_client"):
                st.session_state.tax_case = load_client(chosen_id)
                st.success("Client loaded!")
                st.rerun()
            if sc2.button("Delete", width="stretch", key="btn_del_client"):
                delete_client(chosen_id)
                st.info("Client deleted.")
                st.rerun()
        else:
            st.caption("No clients saved yet.")

        cur_pan = (st.session_state.tax_case.profile.pan or "client").strip().upper()
        st.download_button(
            "Export JSON Backup",
            data=export_case_json(st.session_state.tax_case),
            file_name=f"CATaxEdge_{cur_pan}.json",
            mime="application/json",
            width="stretch",
        )
        uploaded_json = st.file_uploader("Import JSON Backup", type=["json"], key="import_client_json")
        if uploaded_json is not None:
            if st.button("Restore Uploaded JSON", width="stretch", key="btn_restore_json"):
                try:
                    st.session_state.tax_case = import_case_json(uploaded_json.getvalue())
                    st.success("JSON backup restored!")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Invalid backup file: {exc}")

        st.caption(f"Local DB: `{get_db_path().name}` (stays on your PC)")

    st.divider()
    st.caption("All calculations are deterministic Python functions. AI is never used to compute tax or interest.")

# Run deterministic engines
case = st.session_state.tax_case
comparison = compute_full_comparison(case)
adv_tax_old = compute_advance_tax_and_interest(case, comparison["old"])
adv_tax_new = compute_advance_tax_and_interest(case, comparison["new"])
adv_tax = adv_tax_new if selected_regime == "New" else adv_tax_old

# Route pages
if selected_page == "1. Dashboard":
    render_dashboard(case, comparison, adv_tax, selected_regime)
elif selected_page == "2. Taxpayer Details":
    render_taxpayer_details(case)
elif selected_page == "3. Income Details":
    render_income_details(case, comparison, selected_regime)
elif selected_page == "4. Deductions":
    render_deductions(case, comparison, selected_regime)
elif selected_page == "5. Tax Computation":
    render_tax_computation(case, comparison, selected_regime, adv_tax_old=adv_tax_old, adv_tax_new=adv_tax_new)
elif selected_page == "6. Old vs New Regime":
    render_regime_comparison(case, comparison)
elif selected_page == "7. Advance Tax & Interest":
    render_advance_tax(case, comparison, adv_tax, selected_regime)
elif selected_page == "8. Reports":
    render_reports(case, comparison, adv_tax, selected_regime, adv_tax_old=adv_tax_old, adv_tax_new=adv_tax_new)