import json
from datetime import datetime
from pathlib import Path

import streamlit as st

from ai_agent_app.web_agent import WebAgent
from ai_agent_app.ai_engine import GEMINI_MODEL

AUDIT_FILE = Path.home() / ".ai_agent" / "audit_log.jsonl"

st.set_page_config(page_title="AI Agent", layout="centered")
from ai_agent_app.setup_gate import ensure_setup
ensure_setup()

st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 820px;}
[data-testid="stChatMessage"] {
    border-radius: 14px; padding: 0.8rem 1rem; margin-bottom: 0.5rem;
}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 14px;}
div.stButton > button {border-radius: 10px; font-weight: 600;}
section[data-testid="stSidebar"] {border-right: 1px solid #E2E8F0;}
</style>
""", unsafe_allow_html=True)

@st.cache_resource
def get_agent():
    return WebAgent()


agent = get_agent()

for key, default in (("messages", []), ("pending", None), ("audit", [])):
    if key not in st.session_state:
        st.session_state[key] = default


def fmt_time(value: str) -> str:
    try:
        if len(value) == 10:
            return datetime.fromisoformat(value).strftime("%a %d %b (all day)")
        dt = datetime.fromisoformat(value)
        if dt.tzinfo:
            dt = dt.astimezone()
        return dt.strftime("%a %d %b, %I:%M %p")
    except Exception:
        return value


def format_result(res: dict) -> str:
    if "error" in res:
        return f"**{res['error']}**"
    if "events" in res:
        if not res["events"]:
            return "You have no events in the next 7 days."
        lines = [
            f"- **{e['summary']}**: {fmt_time(e['start'])} to {fmt_time(e['end'])}"
            for e in res["events"]
        ]
        return res["message"] + "\n\n" + "\n".join(lines)
    status = res.get("status")
    if status == "created":
        text = "Event created in Google Calendar."
        if res.get("link"):
            text += f" [Open it]({res['link']})"
        return text
    if status == "saved":
        d = res["draft"]
        return (f"Draft saved in your Gmail Drafts folder (not sent).\n\n"
                f"**To:** {d['to']}\n\n**Subject:** {d['subject']}\n\n{d['body']}")
    if status == "sent":
        return f"Email sent to {res['email']['to']}."
    return res.get("message", str(res))


def log_decision(proposal: dict, approved: bool):
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "action": proposal["action"],
        "approved": approved,
        "details": proposal["details"],
    }
    st.session_state.audit.append(entry)
    try:
        AUDIT_FILE.parent.mkdir(exist_ok=True)
        with AUDIT_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass


def add_message(role: str, text: str):
    st.session_state.messages.append({"role": role, "text": text})


# ---------- Sidebar ----------
with st.sidebar:
    st.header("Approval log")
    if not st.session_state.audit:
        st.caption("No decisions yet.")
    for e in reversed(st.session_state.audit):
        verdict = "Approved" if e["approved"] else "Rejected"
        st.write(f"**{verdict}**: {e['action']}  \n{e['time']}")
    st.divider()
    st.caption(f"Model: {GEMINI_MODEL}")
    if st.button("Clear chat"):
        st.session_state.messages = []
        st.session_state.pending = None
        st.rerun()

# ---------- Main page ----------
st.markdown("""
<div style="background: linear-gradient(135deg, #2563EB, #7C3AED);
            padding: 1.4rem 1.6rem; border-radius: 16px; color: white;
            margin-bottom: 1.2rem;">
  <div style="font-size: 1.7rem; font-weight: 700;">AI Agent</div>
  <div style="opacity: 0.92;">Your calendar and email assistant.
  Nothing is created or sent without your approval.</div>
</div>
""", unsafe_allow_html=True)
if not st.session_state.messages:
    st.info("Try: 'what's on my calendar this week', "
            "'schedule a project review tomorrow at 3pm', or "
            "'send an email to someone@example.com saying hello'.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["text"])

pending = st.session_state.pending
if pending:
    d = pending["details"]
    with st.container(border=True):
        st.subheader("Approval needed")
        st.write(pending["label"])
        if pending["action"] == "create_event":
            st.write(f"**Title:** {d['summary']}")
            st.write(f"**Start:** {fmt_time(d['start'])}")
            st.write(f"**End:** {fmt_time(d['end'])}")
            st.write(f"**Description:** {d['description']}")
        else:
            st.write(f"**To:** {d['to']}")
            st.write(f"**Subject:** {d['subject']}")
            st.write(d["body"])
        col1, col2 = st.columns(2)
        approve = col1.button("Approve", type="primary", use_container_width=True)
        reject = col2.button("Reject", use_container_width=True)

    if approve:
        st.session_state.pending = None
        with st.spinner("Working..."):
            result = agent.execute(pending)
        log_decision(pending, True)
        add_message("assistant", format_result(result))
        st.rerun()
    if reject:
        st.session_state.pending = None
        log_decision(pending, False)
        add_message("assistant", "Cancelled. Nothing was done.")
        st.rerun()

prompt = st.chat_input("Ask me about your calendar or email...",
                       disabled=pending is not None)
if prompt:
    add_message("user", prompt)
    with st.spinner("Thinking..."):
        proposal = agent.propose(prompt)
    if proposal["kind"] == "approval":
        st.session_state.pending = proposal
        add_message("assistant", "I need your approval for this action.")
    else:
        add_message("assistant", format_result(proposal["result"]))
    st.rerun()