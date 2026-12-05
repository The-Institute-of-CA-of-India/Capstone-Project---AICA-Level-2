"""Module 2 — AI MIS and Variance Analyst (Streamlit page)."""

import os

import streamlit as st

from core import ai_commentary, db, mis_variance as mv
from core.synthetic_data import compute_pl_subtotals
from ui_common import (download_excel_button, inject_base_css, load_excel_input,
                        page_header, synthetic_data_note)

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "sample")

st.set_page_config(page_title="MIS & Variance Analyst", page_icon="📈", layout="wide")
inject_base_css()
page_header("Module 2 — AI MIS and Variance Analyst",
            "Automate management reporting and financial performance analysis")
synthetic_data_note()

st.markdown("Upload the current-period P&L, previous-period P&L and Budget vs Actual files, "
            "or use the bundled synthetic samples for each.")

col1, col2, col3 = st.columns(3)
with col1:
    st.markdown("**Current-Period P&L**")
    pl_current = load_excel_input("Upload", os.path.join(SAMPLE_DIR, "PL_Current_Sep2025.xlsx"),
                                    "P&L", key="pl_cur")
with col2:
    st.markdown("**Previous-Period P&L**")
    pl_previous = load_excel_input("Upload", os.path.join(SAMPLE_DIR, "PL_Previous_Aug2025.xlsx"),
                                     "P&L", key="pl_prev")
with col3:
    st.markdown("**Budget vs Actual**")
    bva_df = load_excel_input("Upload", os.path.join(SAMPLE_DIR, "Budget_vs_Actual_Sep2025.xlsx"),
                                "Budget vs Actual", key="bva")

ready = pl_current is not None and pl_previous is not None and bva_df is not None
if not ready:
    st.info("Load all three files (or use the sample data for each) to run the analysis.")
else:
    problems = (mv.validate_pl(pl_current, "Current P&L") + mv.validate_pl(pl_previous, "Previous P&L")
                + mv.validate_bva(bva_df))
    if problems:
        for p in problems:
            st.error(p)
    else:
        analyze = st.button("Analyze", type="primary", key="analyze_mv")
        if analyze or "mis_variance" in st.session_state:
            # The uploaded/sample current-period file may be a raw P&L without subtotals —
            # compute them consistently so ratios and variances always have EBITDA/PBT etc.
            pl_current_full = compute_pl_subtotals(pl_current) if "EBITDA" not in set(
                pl_current["Head"]) else pl_current
            pl_previous_full = compute_pl_subtotals(pl_previous) if "EBITDA" not in set(
                pl_previous["Head"]) else pl_previous

            mom = mv.period_over_period(pl_current_full, pl_previous_full)
            bv = mv.budget_vs_actual(bva_df)
            ratios = mv.key_ratios(pl_current_full)
            sig = mv.significant_movements(mom)

            st.subheader("Key Ratios")
            rc = st.columns(max(len(ratios), 1))
            for i, (k, v) in enumerate(ratios.items()):
                rc[i].metric(k, f"{v}%")

            st.subheader("Period-on-Period Variance (Month-on-Month)")
            st.dataframe(mom.style.format({
                "Previous_INR": "{:,.0f}", "Current_INR": "{:,.0f}",
                "Abs_Variance_INR": "{:,.0f}", "Pct_Variance": "{:.1f}%",
            }), use_container_width=True)

            st.subheader("Significant Movements (chart)")
            if not sig.empty:
                chart_df = sig.set_index("Head")[["Abs_Variance_INR"]]
                st.bar_chart(chart_df)
            else:
                st.caption("No movements crossed the materiality threshold this period.")

            st.subheader("Budget vs Actual")
            st.dataframe(bv.style.format({
                "Budget_INR": "{:,.0f}", "Actual_INR": "{:,.0f}",
                "Variance_INR": "{:,.0f}", "Pct_Variance": "{:.1f}%",
            }), use_container_width=True)

            st.subheader("Ask a question about financial performance")
            question = st.text_input("e.g. 'Why did EBITDA decline?' or 'What is the biggest variance?'",
                                       key="mv_question")
            if question:
                quick = mv.answer_query(question, mom, bv)
                if quick:
                    st.markdown(f"**Quick answer (Python, no AI call):** {quick}")
                status = ai_commentary.availability_status()
                if not status["available"]:
                    st.caption(f"ℹ️ AI commentary running in offline mode: {status['reason']}")
                if st.button("Ask Gemini for full commentary", key="ai_mv_q"):
                    with st.spinner("Contacting Gemini..." if status["available"]
                                     else "Building offline summary..."):
                        ai_result = ai_commentary.explain_variances(
                            sig.to_csv(index=False), ratios, bv.to_csv(index=False))
                    st.session_state.setdefault("mis_variance", {})["ai_commentary"] = ai_result
                    st.markdown(ai_result.text)
                    if ai_result.source == "offline" and ai_result.error:
                        st.caption(f"Technical detail (why this fell back to offline mode): "
                                   f"{ai_result.error}")

            st.subheader("AI Management Commentary")
            status = ai_commentary.availability_status()
            if st.button("Generate management commentary", key="ai_mv"):
                with st.spinner("Contacting Gemini..." if status["available"]
                                 else "Building offline summary..."):
                    ai_result = ai_commentary.explain_variances(
                        sig.to_csv(index=False), ratios, bv.to_csv(index=False))
                st.session_state.setdefault("mis_variance", {})["ai_commentary"] = ai_result
                st.markdown(ai_result.text)
                if ai_result.source == "offline" and ai_result.error:
                    st.caption(f"Technical detail (why this fell back to offline mode): "
                               f"{ai_result.error}")
            elif st.session_state.get("mis_variance", {}).get("ai_commentary"):
                cached = st.session_state["mis_variance"]["ai_commentary"]
                st.markdown(cached.text)
                if cached.source == "offline" and cached.error:
                    st.caption(f"Technical detail (why this fell back to offline mode): "
                               f"{cached.error}")

            st.subheader("Download MIS Report")
            download_excel_button(
                {"Month-on-Month": mom, "Budget vs Actual": bv,
                 "Significant Movements": sig}, "MIS_Report_Sep2025.xlsx",
                "Download MIS Report (Excel)", key="dl_mv")

            st.session_state["mis_variance"] = {
                **st.session_state.get("mis_variance", {}),
                "mom_variance": mom, "bva_variance": bv, "ratios": ratios,
            }
            log = db.log_analysis_run("mis_variance_analyst", "uploaded/sample",
                                        {"significant_movements": int(sig.shape[0]), "ratios": ratios})
            st.caption(f"Run logged to {log.get('backend')} store.")
