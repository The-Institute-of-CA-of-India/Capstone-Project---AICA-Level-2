"""Module 4 — AI CFO Executive Assistant (Streamlit page).

Conversational interface over the outputs of Modules 1-3. Grounded strictly in whatever has
already been computed and stored in st.session_state this session — if a module hasn't been
run yet, the assistant is instructed (via core/ai_commentary.py's system prompt) to say so
explicitly rather than invent an answer.
"""

import streamlit as st

from core import ai_commentary
from ui_common import inject_base_css, page_header, synthetic_data_note

st.set_page_config(page_title="CFO Executive Assistant", page_icon="🤖", layout="wide")
inject_base_css()
page_header("Module 4 — AI CFO Executive Assistant",
            "Ask questions across the Journal Auditor, MIS & Variance, and Cash Flow modules")
synthetic_data_note()

SUGGESTED_QUESTIONS = [
    "What are the five most significant financial risks?",
    "Which customers require immediate collection follow-up?",
    "What are the reasons for the decline in EBITDA?",
    "Which journal entries require investigation?",
    "What is the projected cash position over the next four weeks?",
    "What are the significant adverse budget variances?",
    "What actions should the CFO prioritise this month?",
]


def build_context_bundle() -> str:
    parts = []

    ja = st.session_state.get("journal_audit")
    if ja and "summary" in ja:
        s = ja["summary"]
        parts.append(f"[Journal Entry Auditor] Total entries: {s['total_entries']}, "
                      f"flagged: {s['total_flagged']} (High: {s['high']}, Medium: {s['medium']}, "
                      f"Low: {s['low']}).")
        if "exceptions" in ja and not ja["exceptions"].empty:
            top = ja["exceptions"].sort_values(
                "Risk_Level", key=lambda c: c.map({"High": 3, "Medium": 2, "Low": 1}),
                ascending=False).head(10)
            parts.append("Top flagged journal entries:\n" +
                          top[["Voucher_No", "Ledger_Name", "Txn_Amount", "Exception_Type",
                               "Risk_Level"]].to_csv(index=False))
    else:
        parts.append("[Journal Entry Auditor] Not yet run this session — no data available.")

    mv = st.session_state.get("mis_variance")
    if mv and "ratios" in mv:
        parts.append(f"[MIS & Variance Analyst] Key ratios: {mv['ratios']}.")
        if "mom_variance" in mv:
            sig = mv["mom_variance"][mv["mom_variance"]["Significant"]]
            parts.append("Significant month-on-month movements:\n" +
                          sig[["Head", "Abs_Variance_INR", "Pct_Variance", "Movement"]].to_csv(index=False))
        if "bva_variance" in mv:
            adverse_bva = mv["bva_variance"][
                (mv["bva_variance"]["Significant"]) & (mv["bva_variance"]["Movement"] == "Adverse")]
            parts.append("Adverse Budget vs Actual variances:\n" +
                          adverse_bva[["Head", "Budget_INR", "Actual_INR", "Variance_INR"]].to_csv(index=False))
    else:
        parts.append("[MIS & Variance Analyst] Not yet run this session — no data available.")

    cf = st.session_state.get("cashflow_result")
    if cf and "forecast" in cf:
        shortfall_weeks = cf["forecast"][cf["forecast"]["Below_Minimum_Threshold"]]
        parts.append(f"[Cash Flow] Working capital: {cf['wc_indicators']}.")
        parts.append("13-week forecast:\n" +
                      cf["forecast"][["Week", "Closing_Balance_INR", "Below_Minimum_Threshold"]]
                      .to_csv(index=False))
        if not cf["overdue"].empty:
            parts.append("Overdue receivables (61+ days):\n" +
                          cf["overdue"].head(10).to_csv(index=False))
        parts.append(f"Python-derived cash recommendations: {cf.get('recs', [])}")
    else:
        parts.append("[Cash Flow & Working Capital] Not yet run this session — no data available.")

    return "\n\n".join(parts)


status = ai_commentary.availability_status()
if not status["available"]:
    st.caption(f"ℹ️ Running in offline mode: {status['reason']}")

any_module_run = any(st.session_state.get(k) for k in
                      ["journal_audit", "mis_variance", "cashflow_result"])
if not any_module_run:
    st.warning("No modules have been run yet this session. Run Modules 1-3 first for the "
               "assistant to answer with real figures — you can still ask, but answers will "
               "say the relevant analysis hasn't been run yet.")

st.markdown("**Try a suggested question:**")
btn_cols = st.columns(len(SUGGESTED_QUESTIONS[:4]))
for i, q in enumerate(SUGGESTED_QUESTIONS[:4]):
    if btn_cols[i].button(q, key=f"sq_{i}"):
        st.session_state["cfo_pending_question"] = q
btn_cols2 = st.columns(len(SUGGESTED_QUESTIONS[4:]))
for i, q in enumerate(SUGGESTED_QUESTIONS[4:]):
    if btn_cols2[i].button(q, key=f"sq2_{i}"):
        st.session_state["cfo_pending_question"] = q

if "cfo_chat_history" not in st.session_state:
    st.session_state["cfo_chat_history"] = []

for role, text in st.session_state["cfo_chat_history"]:
    with st.chat_message(role):
        st.markdown(text)

pending = st.session_state.pop("cfo_pending_question", None)
typed = st.chat_input("Ask the CFO Executive Assistant a question...")
question = pending or typed

if question:
    st.session_state["cfo_chat_history"].append(("user", question))
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Thinking..." if status["available"] else "Building offline response..."):
            context = build_context_bundle()
            result = ai_commentary.cfo_assistant_answer(question, context)
        st.markdown(result.text)
        if not result.is_live:
            if result.error:
                st.caption(f"Technical detail (why this fell back to offline mode): "
                           f"{result.error}")
            else:
                st.caption("(offline mode — set GEMINI_API_KEY for live AI answers)")
    st.session_state["cfo_chat_history"].append(("assistant", result.text))
