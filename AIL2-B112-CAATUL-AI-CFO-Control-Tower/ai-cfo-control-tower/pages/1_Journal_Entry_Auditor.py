"""Module 1 — AI Journal Entry Auditor (Streamlit page)."""

import os

import streamlit as st

from core import ai_commentary, db, journal_auditor as ja
from ui_common import (download_excel_button, inject_base_css, load_excel_input,
                        page_header, risk_badge, synthetic_data_note)

SAMPLE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "sample",
                           "General_Ledger_Sep2025.xlsx")

st.set_page_config(page_title="Journal Entry Auditor", page_icon="🔍", layout="wide")
inject_base_css()
page_header("Module 1 — AI Journal Entry Auditor",
            "Identify unusual and potentially erroneous accounting entries")
synthetic_data_note()

st.markdown(
    "Upload a General Ledger extract (columns: `Date, Voucher_No, Ledger_Name, Narration, "
    "Voucher_Type, Debit_Amount, Credit_Amount`), or use the bundled synthetic sample."
)

gl_df = load_excel_input("Upload General Ledger (Excel/CSV)", SAMPLE_PATH, "General Ledger",
                          key="gl", help_text="Required columns listed above.")

if gl_df is not None:
    problems = ja.validate_gl(gl_df)
    if problems:
        for p in problems:
            st.error(p)
    else:
        st.success(f"Loaded {len(gl_df):,} General Ledger rows.")
        analyze = st.button("Analyze", type="primary", key="analyze_ja")

        if analyze or "journal_audit" in st.session_state:
            with st.spinner("Running anomaly detection..."):
                result = ja.run_audit(gl_df)
            summary, exceptions = result["summary"], result["exceptions"]

            st.subheader("Results Dashboard")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Entries", f"{summary['total_entries']:,}")
            c2.metric("Flagged for Review", f"{summary['total_flagged']:,}")
            c3.metric("High Risk", summary["high"])
            c4.metric("Medium / Low Risk", f"{summary['medium']} / {summary['low']}")

            if not exceptions.empty:
                st.subheader("Exception Report")
                display_df = exceptions.copy()
                display_df["Risk_Level_Badge"] = display_df["Risk_Level"].apply(risk_badge)
                st.markdown(
                    display_df[["Date", "Voucher_No", "Ledger_Name", "Txn_Amount",
                                 "Exception_Type", "Risk_Level_Badge", "Flag_Reason"]]
                    .rename(columns={"Risk_Level_Badge": "Risk"})
                    .to_html(escape=False, index=False),
                    unsafe_allow_html=True,
                )

                st.subheader("Recommended Audit Procedures")
                for exc_type in sorted(exceptions["Exception_Type"].str.split(", ").explode().unique()):
                    st.markdown(f"- **{exc_type}**: {ja.recommended_procedure(exc_type)}")

                st.subheader("AI-Generated Explanation")
                status = ai_commentary.availability_status()
                if not status["available"]:
                    st.caption(f"ℹ️ AI commentary running in offline mode: {status['reason']}")
                if st.button("Generate AI commentary", key="ai_ja"):
                    preview = exceptions.head(15)[
                        ["Exception_Type", "Risk_Level", "Ledger_Name", "Txn_Amount"]
                    ].to_csv(index=False)
                    with st.spinner("Contacting Gemini..." if status["available"]
                                     else "Building offline summary..."):
                        ai_result = ai_commentary.explain_journal_exceptions(summary, preview)
                    st.session_state.setdefault("journal_audit", {})["ai_commentary"] = ai_result
                    st.markdown(ai_result.text)
                    if ai_result.source == "offline" and ai_result.error:
                        st.caption(f"Technical detail (why this fell back to offline mode): "
                                    f"{ai_result.error}")
                elif st.session_state.get("journal_audit", {}).get("ai_commentary"):
                    cached = st.session_state["journal_audit"]["ai_commentary"]
                    st.markdown(cached.text)
                    if cached.source == "offline" and cached.error:
                        st.caption(f"Technical detail (why this fell back to offline mode): "
                                    f"{cached.error}")

                st.subheader("Download")
                download_excel_button({"Exception Report": exceptions}, "GL_Exception_Report.xlsx",
                                        "Download Exception Report (Excel)", key="dl_ja")
            else:
                st.info("No exceptions flagged for this ledger.")

            st.session_state["journal_audit"] = {
                **st.session_state.get("journal_audit", {}),
                "summary": summary, "exceptions": exceptions,
            }
            log = db.log_analysis_run("journal_entry_auditor",
                                        getattr(gl_df, "attrs", {}).get("source", "uploaded/sample"),
                                        summary)
            st.caption(f"Run logged to {log.get('backend')} store.")
else:
    st.info("Upload a file or click 'Use sample data' to begin.")
