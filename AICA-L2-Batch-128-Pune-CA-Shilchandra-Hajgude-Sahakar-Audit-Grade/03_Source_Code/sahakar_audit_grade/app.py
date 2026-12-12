"""
Sahakar Audit Grade - AI-assisted CAMELSC audit-classification workbench for
urban co-operative banks (Maharashtra).

Run:  streamlit run app.py
"""
from __future__ import annotations
import io
import json
import os
import datetime as dt

import pandas as pd
import streamlit as st

from engine.inputs import FIELDS, GROUPS, FIELD_INDEX, validate, empty_inputs, zero_confirmations
from engine.ratios import compute_metrics
from engine.scoring import (load_framework, parameter_index, iter_parameters, propose_computed, merge_proposals, accept_proposal,
                            set_decision, component_scores, tier_summary, new_decision, RationaleRequired)
from engine.composite import composite_rating, what_if
from engine.checks import run_checks
from engine.readiness import readiness, current_sig, _zeros_sig
from engine.session_store import (new_session, log_event, to_json, from_json, is_locked, set_stage, reopen, verify_chain, snapshot_hash,
                                  approval_valid, invalidate_approval, ApprovalBlocked)
from engine.validation import validate_relationships, fingerprint as vfingerprint
from engine.approval import assess, approve_engagement, approved_assessment, file_sha256
from engine import tb_mapper, ai_assist, regulatory, stress, modes
import hashlib
from engine.export_excel import build_workbook
from engine.report_docx import build_report, build_requisition

HERE = os.path.dirname(os.path.abspath(__file__))
FW_PATH = os.path.join(HERE, "config", "framework_camelsc_ucb_2005.json")
RULES_PATH = os.path.join(HERE, "config", "tb_mapping_rules.json")
DEMO_PATH = os.path.join(HERE, "demo", "demo_bank_inputs.json")
DEMO_DEC_PATH = os.path.join(HERE, "demo", "demo_decisions.json")
VERSION = "1.0.2"
KNOWN_MODELS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5", "claude-fable-5-2"]

st.set_page_config(page_title="Sahakar Audit Grade", page_icon="🏦", layout="wide")
st.markdown("""<style>
  .stApp h1, .stApp h2, .stApp h3 {font-family: 'Times New Roman', serif;}
  div[data-testid="stMetricValue"] {font-size: 1.4rem;}
  .tierbox {border:1px solid #999; padding:0.6rem 0.9rem; border-radius:4px; margin-bottom:0.5rem; background:#fafafa;}
  .draftbar {border:2px solid #000; padding:0.3rem 0.8rem; font-weight:bold; letter-spacing:0.08em; margin-bottom:0.4rem;}
</style>""", unsafe_allow_html=True)

# ------------------------------------------------------------------ state helpers
@st.cache_resource
def _framework():
    return load_framework(FW_PATH)

FW = _framework()
PIDX = parameter_index(FW)
COMP_BY_CODE = {c["code"]: c for c in FW["components"]}
TABLES = regulatory.load_tables()
FW_HASH = file_sha256(FW_PATH)                                   # full SHA-256 of the framework JSON
REG_PATH = os.path.join(HERE, "config", "regulatory_tables.json")
REG_HASH = file_sha256(REG_PATH)
REG_VERSION = TABLES.get("version", "")
VSTATUS = modes.load_validation_status()
PRO_ALLOWED, PRO_REASON = modes.professional_allowed(VSTATUS)

def S() -> dict:
    if "s" not in st.session_state:
        st.session_state["s"] = new_session(FW["framework_id"])
    return st.session_state["s"]

def clear_widget_state():
    for k in list(st.session_state.keys()):
        if k.startswith("w_") or k.startswith("in_"):
            del st.session_state[k]

def recompute():
    s = S()
    metrics = compute_metrics(s["inputs"], s["bank"].get("as_on", ""))
    props = propose_computed(FW, metrics)
    before = {pid: ((s["decisions"].get(pid) or {}).get("final"), (s["decisions"].get(pid) or {}).get("status")) for pid in props}
    merge_proposals(s["decisions"], props)
    for pid, prop in props.items():
        d = s["decisions"][pid]
        if before[pid] != (d.get("final"), d.get("status")) and d.get("status") == "proposed":
            log_event(s, "computed", f"Proposal: {prop.get('proposed_band')}", pid, before[pid][0], d.get("final"), by="tool")
    st.session_state["metrics"] = metrics
    st.session_state["validation"] = validate_relationships(s["inputs"])
    # an approved file whose data changed is no longer approved
    if s.get("stage") == "approved":
        chk = approval_valid(s, FW_HASH, REG_HASH)
        if not chk["valid"]:
            invalidate_approval(s, chk["reason"])
    return metrics

def MODE() -> str:
    return modes.effective_mode(S(), VSTATUS)

def engagement_sig() -> str:
    b = S()["bank"]; return f"{b.get('name', '')}|{b.get('fy', '')}"

def consent_ok() -> bool:
    """Consent is tied to the engagement (bank + FY); switching engagements clears it. Re-evaluated on every call."""
    return bool(st.session_state.get("ai_consent")) and st.session_state.get("ai_consent_sig") == engagement_sig()

def privacy_sig() -> str:
    """Engagement + every setting that shapes an outbound payload. A prepared payload is valid only under the signature it was prepared with."""
    b = S()["bank"]
    return "|".join([b.get("name", ""), b.get("fy", ""), b.get("as_on", ""), str(bool(st.session_state.get("ai_pseudonymise", True))),
                     str(bool(st.session_state.get("ai_redact", True))), st.session_state.get("model", ""), str(bool(consent_ok()))])

def ai_transmit(fn, pending: dict, *args, **kwargs):
    """Every external AI call goes through the engine's transmission gate immediately before the call: consent NOW, payload not stale, hash intact, key present."""
    return ai_assist.transmit(fn, pending, privacy_sig(), consent_ok(), st.session_state.get("api_key", ""), *args, **kwargs)

def discard_stale_payloads():
    for key in ("pending_ai", "pending_review", "pending_narr"):
        pend = st.session_state.get(key)
        if pend and pend.get("sig") != privacy_sig():
            st.session_state.pop(key, None)

def metrics():
    if "metrics" not in st.session_state:
        return recompute()
    return st.session_state["metrics"]

def validation():
    if "validation" not in st.session_state:
        recompute()
    return st.session_state["validation"]

def ai_prepare(kind: str, obj, key: str = "pending_ai"):
    """Stage 1 of the privacy workflow: sanitise and STORE the complete payload; nothing is transmitted."""
    if not st.session_state.get("api_key"):
        st.warning("No API key configured (sidebar)."); return None
    if not consent_ok():
        st.warning("Tick the transmission consent in the sidebar (AI assistant) for THIS engagement before any AI function runs."); return None
    s_ = S()
    payload, counts, preview = ai_assist.prepare_payload(kind, obj, s_["bank"].get("name", ""), s_["bank"].get("short_name", ""),
                                                         redact_pii=st.session_state.get("ai_redact", True), pseudonymise_bank=st.session_state.get("ai_pseudonymise", True))
    h = hashlib.sha256(preview.encode("utf-8")).hexdigest()
    st.session_state[key] = {"kind": kind, "payload": payload, "preview": preview, "hash": h, "counts": counts, "sig": privacy_sig()}
    log_event(s_, "ai", f"{kind}: payload prepared and shown for review ({len(preview)} chars, redactions {counts}, sha256 {h[:16]}); NOT transmitted", by="tool")
    return st.session_state[key]

def ai_show_pending(key: str = "pending_ai"):
    """Shows the complete prepared payload and returns it only when the auditor explicitly confirms transmission of exactly that payload."""
    pend = st.session_state.get(key)
    if not pend:
        return None
    if pend.get("sig") != privacy_sig():
        st.session_state.pop(key, None); st.warning("Engagement or privacy settings changed - the prepared payload was discarded; prepare again."); return None
    st.markdown(f"**Stage 2 - review the complete payload for '{pend['kind']}'** ({len(pend['preview']):,} characters; redactions: {pend['counts'] or 'none'}; SHA-256 {pend['hash'][:16]}…). Nothing has been sent.")
    st.text_area("Complete payload (exactly what will be transmitted - read-only)", pend["preview"], height=320, key=f"{key}_view", disabled=True)
    c1, c2, c3 = st.columns(3)
    c1.download_button("Download payload for the file", pend["preview"], file_name=f"ai_payload_{pend['kind'].replace(' ', '_')}_{pend['hash'][:8]}.json", mime="application/json", width="stretch")
    ok_now, why = ai_assist.transmission_check(pend, privacy_sig(), consent_ok(), st.session_state.get("api_key", ""))
    go = c2.button(f"Transmit exactly this payload ({pend['hash'][:8]}…)", type="primary", key=f"{key}_go", width="stretch", disabled=not ok_now)
    if not ok_now:
        c2.caption(f"Blocked: {why}")
    if c3.button("Discard payload", key=f"{key}_discard", width="stretch"):
        st.session_state.pop(key, None); st.rerun()
    if go and ok_now:
        log_event(S(), "ai", f"{pend['kind']}: transmission confirmed by the auditor; payload sha256 {pend['hash']}", by="auditor")
        st.session_state.pop(key, None)
        return pend
    return None

def results():
    m = metrics(); s = S()
    rows = component_scores(FW, s["decisions"], m)
    comp = composite_rating(FW, rows)
    flags = run_checks(FW, s["decisions"], m, PIDX)
    return m, rows, comp, flags

def ai_unverified_in_use() -> int:
    s = S(); n = 0
    for pid, sg in s.get("ai_suggestions", {}).items():
        d = s["decisions"].get(pid) or {}
        if d.get("final") is not None and d.get("proposed_by") == "ai" and d.get("status") == "accepted" and sg.get("status") not in ("verified", "confirmed"):
            n += 1
    return n

def load_demo(with_marks: bool = False):
    with open(DEMO_PATH, "r", encoding="utf-8") as f:
        demo = json.load(f)
    s = new_session(FW["framework_id"])
    s["bank"].update(demo["bank"]); s["inputs"] = demo["inputs"]
    for k, v in empty_inputs().items():
        s["inputs"].setdefault(k, v)
    st.session_state["s"] = s
    clear_widget_state()
    log_event(s, "session", "Demo bank loaded (fictional data)", by="tool")
    recompute()
    if with_marks and os.path.exists(DEMO_DEC_PATH):
        with open(DEMO_DEC_PATH, "r", encoding="utf-8") as f:
            dd = json.load(f)
        for pid, v in dd.items():
            if pid in PIDX:
                try:
                    set_decision(s["decisions"], PIDX[pid], v["final"], v.get("rationale", ""), v.get("evidence_ref", ""), choice_index=v.get("choice_index"), by="demo")
                except RationaleRequired:
                    pass
        log_event(s, "session", f"Sample auditor marks loaded for {len(dd)} evidence / judgement parameters (fictional)", by="tool")

def fmt_inr(v):
    if v is None:
        return ""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    if abs(v) >= 1e7:
        return f"₹{v/1e7:,.2f} cr"
    if abs(v) >= 1e5:
        return f"₹{v/1e5:,.2f} lakh"
    return f"₹{v:,.0f}"

def fmt_val(v, unit):
    if v is None:
        return "—"
    if v == float("inf"):
        return "∞"
    if unit in ("pct", "pp"):
        return f"{v:,.2f}{'%' if unit == 'pct' else ' pp'}"
    if unit == "x":
        return f"{v:,.2f}x"
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"

def flash(kind: str, msg: str):
    st.session_state["flash"] = (kind, msg)

def show_flash():
    f = st.session_state.pop("flash", None)
    if f:
        getattr(st, f[0])(f[1])

def narrative_ctx(s, m, rows, comp):
    return {"bank": s["bank"], "metrics": {k: v.value for k, v in m.items()}, "components": rows, "composite": {k: v for k, v in comp.items() if k != "rows"},
            "judgement_rationales": {pid: {"title": PIDX[pid]["title"], "marks": d.get("final"), "max": PIDX[pid]["max"], "rationale": d.get("rationale"), "evidence": d.get("evidence_ref")}
                                     for pid, d in s["decisions"].items() if pid in PIDX and PIDX[pid]["tier"] != "computed" and d.get("final") is not None}}

# ------------------------------------------------------------------ sidebar
s = S()
LOCKED = is_locked(s)
with st.sidebar:
    st.title("Sahakar Audit Grade")
    st.caption(f"AI-assisted CAMELSC audit classification for urban co-operative banks · v{VERSION}")
    st.caption("Compute with precision. Assess with evidence. Conclude with judgement.")
    with st.expander("Engagement", expanded=True):
        s["bank"]["name"] = st.text_input("Bank name", s["bank"].get("name", ""), disabled=LOCKED)
        c1, c2 = st.columns(2)
        s["bank"]["fy"] = c1.text_input("Financial year", s["bank"].get("fy", ""), disabled=LOCKED)
        new_as_on = c2.text_input("As on (dd-mm-yyyy)", s["bank"].get("as_on", ""), disabled=LOCKED)
        if new_as_on != s["bank"].get("as_on", ""):
            s["bank"]["as_on"] = new_as_on; recompute()
        s["bank"]["auditor"] = st.text_input("Audit firm", s["bank"].get("auditor", ""), disabled=LOCKED)
        if st.button("Load demo bank (fictional data)", width="stretch"):
            load_demo(); st.rerun()
        if st.button("Load demo bank with sample auditor marks", width="stretch", help="Pre-fills Tier 2 and Tier 3 with illustrative marks and rationales so the full workflow can be seen in a minute."):
            load_demo(with_marks=True); st.rerun()
    with st.expander("Save / load session"):
        st.download_button("Download session (.json)", to_json(s), file_name=f"SAG_session_{dt.date.today()}.json", mime="application/json", width="stretch")
        up = st.file_uploader("Load a saved session", type=["json"], key="sess_up")
        if up is not None and st.button("Load this session", width="stretch"):
            try:
                loaded = from_json(up.getvalue().decode("utf-8"), FW_HASH, REG_HASH, FW); st.session_state["s"] = loaded; clear_widget_state(); st.session_state.pop("pending_ai", None); recompute()
                flash("success" if loaded.get("stage") != "review" or not loaded.get("approval_history") else "warning",
                      "Session loaded." + ("" if loaded.get("stage") == "approved" or not loaded.get("approval_history") else " The imported approval was re-verified and found invalid - the file is back in review (see audit trail).")); st.rerun()
            except Exception as e:
                st.error(f"Could not load: {e}")
    with st.expander("Mode", expanded=False):
        cur_mode = MODE()
        st.markdown(f"**{'DEMONSTRATION' if cur_mode != modes.PRO else 'PROFESSIONAL USE'} mode**")
        if PRO_ALLOWED:
            want = st.radio("Mode", [modes.DEMO, modes.PRO], index=0 if cur_mode == modes.DEMO else 1, format_func=lambda m: "Demonstration" if m == modes.DEMO else "Professional use", label_visibility="collapsed", disabled=LOCKED)
            if want != s["settings"].get("mode", modes.DEMO):
                s["settings"]["mode"] = want; log_event(s, "session", f"Mode set to {want}"); st.rerun()
        else:
            s["settings"]["mode"] = modes.DEMO
            st.caption(f"Professional-use mode is enabled by the firm's sign-off record ({PRO_REASON}). In demonstration mode every report is marked DEMONSTRATION ONLY - NOT FOR STATUTORY USE. All features, including the simulated approval workflow, work in this mode.")
    with st.expander("AI assistant (optional, cloud)"):
        st.caption("Local-first: everything runs on this machine. The AI functions (evidence reading, critical review, narrative drafting) transmit data to Anthropic only through a two-stage workflow: prepare and review the complete sanitised payload, then confirm transmission of exactly that payload. Consent is per engagement.")
        st.session_state["api_key"] = st.text_input("Anthropic API key (never saved in the working paper)", type="password", value=st.session_state.get("api_key", ""))
        mchoice = st.selectbox("Model", KNOWN_MODELS + ["custom…"], index=(KNOWN_MODELS.index(st.session_state.get("model", ai_assist.DEFAULT_MODEL)) if st.session_state.get("model", ai_assist.DEFAULT_MODEL) in KNOWN_MODELS else len(KNOWN_MODELS)))
        if mchoice == "custom…":
            st.session_state["model"] = st.text_input("Custom model id", value=st.session_state.get("model", ai_assist.DEFAULT_MODEL))
        else:
            st.session_state["model"] = mchoice
        if st.button("List models available to my key", disabled=not st.session_state.get("api_key"), width="stretch", help="Calls the Models API with your key only; no engagement data is sent."):
            ids, err = ai_assist.list_models(st.session_state.get("api_key", ""))
            if err:
                st.error(err)
            else:
                st.session_state["available_models"] = ids
        if st.session_state.get("available_models"):
            ok_model = st.session_state["model"] in st.session_state["available_models"]
            st.caption(("✅ " if ok_model else "⚠️ ") + f"'{st.session_state['model']}' {'is' if ok_model else 'is NOT'} in the models listed for this key: " + ", ".join(st.session_state["available_models"][:8]) + ("…" if len(st.session_state["available_models"]) > 8 else ""))
        st.session_state["ai_pseudonymise"] = st.checkbox("Replace the bank's name with 'the Bank' in every payload", value=st.session_state.get("ai_pseudonymise", True))
        st.session_state["ai_redact"] = st.checkbox("Redact PAN / Aadhaar / phone / account numbers / e-mail", value=st.session_state.get("ai_redact", True))
        if st.session_state.get("ai_consent_sig") not in (None, engagement_sig()):
            st.session_state["ai_consent"] = False; st.session_state.pop("pending_ai", None)
            st.warning("Engagement changed - consent was cleared; reconfirm for this engagement.")
        consent = st.checkbox(f"I consent to transmit sanitised data of THIS engagement ({engagement_sig()[:40] or 'unnamed'}) to Anthropic, after reviewing each payload", value=bool(st.session_state.get("ai_consent")) and st.session_state.get("ai_consent_sig") == engagement_sig())
        st.session_state["ai_consent"] = consent; st.session_state["ai_consent_sig"] = engagement_sig() if consent else None
        discard_stale_payloads()
    ts = tier_summary(FW, s["decisions"])
    st.markdown("**Progress**")
    for t, label in (("computed", "Tier 1 · computed"), ("evidence", "Tier 2 · evidence"), ("judgement", "Tier 3 · judgement")):
        n, d = ts[t]["n"], ts[t]["done"]
        st.progress(d / n if n else 0.0, text=f"{label}: {d}/{n}")
    st.caption(f"Stage: **{s.get('stage', 'draft').upper()}**")

# ------------------------------------------------------------------ header
m, rows, comp, flags = results()
h1, h2, h3, h4 = st.columns([3, 1, 1, 1])
h1.markdown(f"## {s['bank'].get('name') or 'Audit classification workbench'}")
h1.caption(FW["name"])
h2.metric("Weighted average", f"{comp['weighted_average']:.2f}")
h3.metric("Audit class", comp["grade"] or "—", help=comp["note"])
h4.metric("Pending / proposed", f"{comp['pending_count']} / {sum(len(r['proposed']) for r in rows)}")
if LOCKED:
    a = s.get("approval") or {}
    chk = approval_valid(s, FW_HASH, REG_HASH)
    st.markdown(f'<div class="draftbar">{"DEMONSTRATION ONLY — NOT FOR STATUTORY USE · " if MODE() != modes.PRO else ""}{"SIMULATED " if MODE() != modes.PRO else ""}APPROVED AND LOCKED — {a.get("by", "")} ({a.get("designation", "")}), {a.get("at", "")[:16]} · integrity {"verified" if chk["valid"] else "FAILED: " + chk["reason"]}. Reopen from the Approval tab to revise.</div>', unsafe_allow_html=True)
else:
    st.markdown(f'<div class="draftbar">{"DEMONSTRATION ONLY — NOT FOR STATUTORY USE · " if MODE() != modes.PRO else ""}DRAFT — NOT FOR SIGNING</div>', unsafe_allow_html=True)
show_flash()

tabs = st.tabs(["Start here", "1 · Inputs", "2 · Tier 1 · Computed", "3 · Tier 2 · Evidence", "4 · Tier 3 · Judgement",
                "5 · Composite & checks", "6 · Stress & RBI indicators", "7 · Approval & reports"])

# ================================================================== TAB 0  Start
with tabs[0]:
    st.markdown("""
#### What this workbench does
A statutory auditor of an urban co-operative bank in Maharashtra must award an **audit class (A/B/C/D)** under Rule 69(9) of the MCS Rules, 1961, using the
Commissioner's CAMELSC marksheet — seven components, 136 line items, weighted to a composite score. Today this is a hand-filled Excel sheet.
This tool does not "automate the audit class". It splits the marksheet into three tiers and treats each honestly:
""")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown('<div class="tierbox"><b>Tier 1 · Computed (31)</b><br>Ratios are calculated from the financial inputs and placed in the marksheet band with explicit inclusive / exclusive boundaries. Every figure carries its formula and working. A missing input leaves the parameter <i>pending</i> — it never scores.</div>', unsafe_allow_html=True)
    with c2:
        st.markdown('<div class="tierbox"><b>Tier 2 · Evidence (49)</b><br>Facts that live in records. The optional AI reads the minutes and reports you upload and <i>proposes</i> a mark with a verbatim citation; the tool then <b>independently verifies</b> that the quote exists in the document, on the page cited, for the right year, and that the mark is in range. You accept or override.</div>', unsafe_allow_html=True)
    with c3:
        st.markdown('<div class="tierbox"><b>Tier 3 · Judgement (56)</b><br>No automation: the engine refuses to store a mark without your written rationale. These rationales become the Basis-of-Classification annexure.</div>', unsafe_allow_html=True)
    st.markdown("""
Then: composite rating with the official rounding rule, **consistency checks** that challenge but never score, an **AI critical-review** pass, financial **stress scenarios**,
RBI **PCA indicator** flags, a **hash-chained audit trail**, a **readiness checklist** that gates approval, and exports — the formula-linked marksheet workbook (Excel),
the classification report with Basis of Classification (Word; watermarked DRAFT until approved), the information requisition, and the session JSON as the working paper.

**Quick start:** click *Load demo bank with sample auditor marks* in the sidebar → walk through tabs 1 to 7. The demo bank is fictional.
""")
    st.info("Scope note: NPA identification and provisioning are taken from the bank's IRAC statement / the auditor's own NPA working. This tool classifies the bank, not the loans. "
            "Every parameter's logic is listed in config/validation_master.xlsx for CA verification against the original circular.")

# ================================================================== TAB 1  Inputs
with tabs[1]:
    st.markdown("#### Financial and structural inputs (amounts in rupees)")
    st.caption("Audit rule: a blank means *not provided* and the dependent parameter stays pending. Enter 0 only when the figure is verified nil — zeros in sensitive fields must be confirmed below.")
    mrl_m = m.get("mrl_pct")
    st.markdown(f"**Minimum required CRAR in use:** {fmt_val(mrl_m.value, 'pct') if mrl_m and mrl_m.value is not None else 'not determined'} — {mrl_m.formula if mrl_m else ''}")
    sub = st.radio("Input method", ["Enter / edit by group", "Upload trial balance (auto-map)", "Excel template"], horizontal=True, label_visibility="collapsed")
    if sub == "Enter / edit by group":
        with st.form("inputs_form"):
            for grp in GROUPS:
                fields = [f for f in FIELDS if f.group == grp]
                with st.expander(grp, expanded=(grp in ("Regulatory position", "Capital", "NPA & provisions"))):
                    for f in fields:
                        cols = st.columns([5, 2, 2])
                        cols[0].markdown(f"**{f.label}**" + (f"  \n<small>{f.help}</small>" if f.help else ""), unsafe_allow_html=True)
                        cur = s["inputs"].get(f.key, {})
                        if f.unit in ("months", "text"):
                            st.session_state.setdefault(f"in_{f.key}_CY", cur.get("CY") or "")
                            cols[1].text_input("CY", key=f"in_{f.key}_CY", label_visibility="collapsed", disabled=LOCKED)
                        elif f.unit == "flag":
                            fopts = [None, 0, 1]
                            curv = cur.get("CY"); curv = int(float(curv)) if curv not in (None, "") else None
                            st.session_state.setdefault(f"in_{f.key}_CY", fopts.index(curv) if curv in fopts else 0)
                            cols[1].selectbox("Flag", range(3), format_func=lambda i: ["— select —", "No (0)", "Yes (1)"][i], key=f"in_{f.key}_CY", label_visibility="collapsed", disabled=LOCKED)
                        elif f.unit == "tier":
                            opts = [None, 1, 2, 3, 4]
                            curv = cur.get("CY"); curv = int(float(curv)) if curv not in (None, "") else None
                            st.session_state.setdefault(f"in_{f.key}_CY", opts.index(curv) if curv in opts else 0)
                            cols[1].selectbox("Tier", range(len(opts)), format_func=lambda i: "— select —" if opts[i] is None else f"Tier {opts[i]}", key=f"in_{f.key}_CY", label_visibility="collapsed", disabled=LOCKED)
                            dep = (s["inputs"].get("deposits_prev_fy") or {}).get("CY")
                            usf = (s["inputs"].get("unit_or_salary_ucb") or {}).get("CY")
                            sug = regulatory.suggest_tier(float(dep) / 1e7 if dep not in (None, "") else None, usf in (1, 1.0), TABLES)
                            cols[2].caption(f"Suggested: Tier {sug}" + (" (unit / salary earners' UCB)" if usf in (1, 1.0) else " (from previous-FY deposits)") if sug else "Enter previous-FY deposits (or the unit / salary-earners flag) for a suggestion")
                        else:
                            st.session_state.setdefault(f"in_{f.key}_CY", None if cur.get("CY") in (None, "") else float(cur.get("CY")))
                            cols[1].number_input("Current year", key=f"in_{f.key}_CY", value=None, step=1.0 if f.unit != "pct" else 0.01, format="%.2f", label_visibility="collapsed", placeholder="CY", disabled=LOCKED)
                            if "PY" in f.years:
                                st.session_state.setdefault(f"in_{f.key}_PY", None if cur.get("PY") in (None, "") else float(cur.get("PY")))
                                cols[2].number_input("Previous year", key=f"in_{f.key}_PY", value=None, step=1.0, format="%.2f", label_visibility="collapsed", placeholder="PY", disabled=LOCKED)
            submitted = st.form_submit_button("Save inputs and recompute Tier 1", type="primary", disabled=LOCKED)
        if submitted:
            changed = 0
            for f in FIELDS:
                for y in f.years.split(","):
                    k = f"in_{f.key}_{y}"
                    if k in st.session_state:
                        v = st.session_state[k]
                        if f.unit in ("months", "text"):
                            v = (v or "").strip() or None
                        elif f.unit == "tier":
                            v = [None, 1, 2, 3, 4][int(v)] if v is not None else None
                        elif f.unit == "flag":
                            v = [None, 0, 1][int(v)] if v is not None else None
                        old = s["inputs"].setdefault(f.key, {}).get(y)
                        if old != v:
                            s["inputs"][f.key][y] = v; changed += 1
            log_event(s, "inputs", f"{changed} input value(s) saved", by="auditor")
            recompute(); flash("success", f"Saved {changed} value(s). Tier-1 proposals refreshed — acknowledge them in Tier 1."); st.rerun()
        probs = validate(s["inputs"])
        if probs:
            with st.expander(f"{len(probs)} required input(s) missing or invalid — dependent parameters stay pending", expanded=False):
                st.write("\n".join(f"- {p}" for p in probs))
        else:
            st.success("All required inputs present.")
        if regulatory.parse_date(s["bank"].get("as_on", "")) is None:
            st.error("Balance-sheet date (sidebar, dd-mm-yyyy) is missing or invalid — the statutory minimum CRAR cannot be determined.")
        vf = validation()
        if vf["errors"]:
            with st.expander(f"⛔ {len(vf['errors'])} financial-relationship error(s) — the affected ratios are suppressed until corrected", expanded=True):
                for e in vf["errors"]:
                    st.markdown(f"- **{e['message']}**  \n  <small>inputs: {', '.join(FIELD_INDEX[k].label for k in e['keys'] if k in FIELD_INDEX)}</small>", unsafe_allow_html=True)
        if vf["warnings"]:
            sig_w = vfingerprint({"warnings": vf["warnings"]}); ack = s["settings"].get("warnings_ack_sig") == sig_w
            with st.expander(f"⚠️ {len(vf['warnings'])} reconciliation warning(s)" + (" ✓ acknowledged" if ack else " — acknowledge before approval"), expanded=not ack):
                for w in vf["warnings"]:
                    st.markdown(f"- {w['message']}")
                if not ack and st.button("I have reviewed these warnings", disabled=LOCKED):
                    s["settings"]["warnings_ack_sig"] = sig_w; log_event(s, "inputs", f"{len(vf['warnings'])} validation warning(s) acknowledged"); st.rerun()
        zeros = zero_confirmations(s["inputs"])
        if zeros:
            conf = s["settings"].get("zeros_confirmed_sig") == _zeros_sig(zeros)
            with st.expander(f"{len(zeros)} field(s) entered as zero — confirm each is a verified nil" + (" ✓ confirmed" if conf else ""), expanded=not conf):
                st.write("\n".join(f"- {z}" for z in zeros))
                if not conf and st.button("I confirm these zeros are verified nil balances", disabled=LOCKED):
                    s["settings"]["zeros_confirmed_sig"] = _zeros_sig(zeros); log_event(s, "inputs", f"Zero values confirmed as verified nil: {len(zeros)} field(s)"); st.rerun()

    elif sub == "Upload trial balance (auto-map)":
        st.caption("Upload the CBS trial balance (xlsx/csv). Ledger heads are mapped to standard fields by editable keyword rules (config/tb_mapping_rules.json). Signs are preserved; abnormal (negative) balances are flagged. Review the mapping, then apply.")
        c1, c2 = st.columns([2, 1])
        tb_file = c1.file_uploader("Trial balance file", type=["xlsx", "xls", "csv"], key="tb_up", disabled=LOCKED)
        c2.download_button("Download sample TB (csv)", tb_mapper.sample_tb_csv(), file_name="sample_trial_balance.csv", mime="text/csv")
        if tb_file is not None:
            try:
                tb = tb_mapper.read_tb(tb_file.getvalue(), tb_file.name)
                rules = tb_mapper.load_rules(RULES_PATH)
                mapped = tb_mapper.map_tb(tb, rules)
                abnormal = int((mapped["amount"] < 0).sum()) if "amount" in mapped else 0
                st.write(f"{len(mapped)} ledger rows read; {int((mapped['field'] != 'unmapped').sum())} mapped, {int((mapped['field'] == 'unmapped').sum())} unmapped; {abnormal} abnormal (negative) balance(s).")
                options = ["unmapped"] + [f.key for f in FIELDS if f.unit == "INR"]
                edited = st.data_editor(mapped, column_config={"field": st.column_config.SelectboxColumn("Mapped field", options=options, required=True),
                                                               "amount": st.column_config.NumberColumn("Amount (signed)", format="%.2f")},
                                        disabled=["ledger", "side", "rule", "abnormal"], width="stretch", height=420, key="tb_editor")
                sums = tb_mapper.aggregate(edited)
                st.markdown("**Totals that will be written to the current-year inputs**")
                st.dataframe(pd.DataFrame([{"Field": FIELD_INDEX[k].label if k in FIELD_INDEX else k, "Key": k, "Amount": v, "Formatted": fmt_inr(v)} for k, v in sums.items()]), width="stretch", hide_index=True)
                if st.button("Apply mapped totals to current-year inputs", type="primary", disabled=LOCKED):
                    n = 0
                    for k, v in sums.items():
                        if k in FIELD_INDEX:
                            s["inputs"].setdefault(k, {})["CY"] = v; n += 1
                    clear_widget_state(); log_event(s, "inputs", f"Trial balance '{tb_file.name}' mapped: {n} fields written", by="tool"); recompute()
                    flash("success", f"{n} fields updated from the trial balance. Items the TB cannot supply (tier, CRAR, RWA, NPA figures, maturity buckets, governance counts) still need manual entry."); st.rerun()
            except Exception as e:
                st.error(f"Could not read the trial balance: {e}")

    else:
        c1, c2 = st.columns(2)
        tmpl = pd.DataFrame([{"group": f.group, "key": f.key, "field": f.label, "unit": f.unit, "CY": (s["inputs"].get(f.key) or {}).get("CY"),
                              "PY": (s["inputs"].get(f.key) or {}).get("PY") if "PY" in f.years else None, "help": f.help} for f in FIELDS])
        bio = io.BytesIO()
        with pd.ExcelWriter(bio, engine="openpyxl") as xw:
            tmpl.to_excel(xw, index=False, sheet_name="Inputs")
        c1.download_button("Download input template (.xlsx, pre-filled with current values)", bio.getvalue(), file_name="SAG_input_template.xlsx", width="stretch")
        upx = c2.file_uploader("Upload filled template", type=["xlsx"], key="tmpl_up", disabled=LOCKED)
        if upx is not None and st.button("Apply template values", type="primary", disabled=LOCKED):
            df = pd.read_excel(upx)
            n = 0
            for _, r in df.iterrows():
                k = str(r.get("key", "")).strip()
                if k in FIELD_INDEX:
                    for y in ("CY", "PY"):
                        if y in df.columns and y in FIELD_INDEX[k].years.split(","):
                            v = r.get(y)
                            if pd.notna(v):
                                s["inputs"].setdefault(k, {})[y] = (str(v) if FIELD_INDEX[k].unit == "months" else float(v)); n += 1
            clear_widget_state(); log_event(s, "inputs", f"Template '{upx.name}' applied: {n} values", by="tool"); recompute()
            flash("success", f"{n} values applied."); st.rerun()

# ================================================================== TAB 2  Tier 1
with tabs[2]:
    st.markdown("#### Tier 1 · Computed parameters")
    st.caption("Proposals come straight from the inputs and are PROVISIONAL until you acknowledge them. Range bands are interpolated linearly; you may fix any mark inside the band. Overriding needs a reason.")
    table = []
    for comp_ in FW["components"]:
        for grp in comp_["groups"]:
            for p in grp["parameters"]:
                if p["tier"] != "computed":
                    continue
                d = s["decisions"].get(p["id"]) or {}
                mt = m.get(p["metric"])
                table.append({"Id": p["id"], "Parameter": (p["title"][:58] + "…") if len(p["title"]) > 60 else p["title"],
                              "Value": fmt_val(mt.value if mt else None, mt.unit if mt else "pct"), "Band": (d.get("proposed_band") or "—")[:46],
                              "Proposed": d.get("proposed"), "Final": d.get("final"), "Max": p["max"], "Status": d.get("status", "pending")})
    n_prop = sum(1 for t in table if t["Status"] == "proposed")
    ca, cb = st.columns([3, 1])
    ca.dataframe(pd.DataFrame(table), width="stretch", hide_index=True, height=min(900, 40 + 35 * len(table)),
                 column_config={"Id": st.column_config.TextColumn(width="small"), "Parameter": st.column_config.TextColumn(width="large"),
                                "Value": st.column_config.TextColumn(width="small"), "Band": st.column_config.TextColumn(width="medium"),
                                "Proposed": st.column_config.NumberColumn(format="%.2f", width="small"), "Final": st.column_config.NumberColumn(format="%.2f", width="small"),
                                "Max": st.column_config.NumberColumn(format="%g", width="small"), "Status": st.column_config.TextColumn(width="small")})
    cb.metric("Awaiting acknowledgement", n_prop)
    if cb.button(f"Accept all {n_prop} remaining proposals", disabled=LOCKED or n_prop == 0, width="stretch",
                 help="Records an explicit acceptance for each proposal in the audit trail. Use only after reviewing the table."):
        k = 0
        for t in table:
            if t["Status"] == "proposed":
                accept_proposal(s["decisions"], PIDX[t["Id"]]); log_event(s, "tier1", "Computed proposal accepted (bulk)", t["Id"], t["Proposed"], t["Proposed"]); k += 1
        flash("success", f"{k} proposals accepted and logged."); st.rerun()
    cb.caption("Pending = inputs missing; proposed = not yet acknowledged; accepted / overridden = acknowledged.")
    st.markdown("##### Review / acknowledge / override")
    pid = st.selectbox("Parameter", [t["Id"] + " · " + PIDX[t["Id"]]["title"] for t in table])
    pid = pid.split(" · ")[0]; p = PIDX[pid]; d = s["decisions"].get(pid) or new_decision(); mt = m.get(p["metric"])
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown(f"**{p['title']}** — max {p['max']:g} — status **{d.get('status', 'pending')}**")
        st.write(d.get("explanation", ""))
        if mt:
            st.caption("Formula: " + mt.formula)
            if mt.working:
                st.dataframe(pd.DataFrame([{"Item": k, "Value": (fmt_inr(v) if isinstance(v, (int, float)) and abs(v) > 1000 else v)} for k, v in mt.working.items()]), hide_index=True, width="stretch")
            if mt.note:
                st.caption(mt.note)
        if p.get("note"):
            st.caption("Note: " + p["note"])
        with st.expander("Band table (boundaries as applied)"):
            st.table(pd.DataFrame([{"Band": b["label"], "Lower": ("" if b.get("min") is None else (">= " if b.get("min_incl") else "> ") + str(b.get("min"))),
                                    "Upper": ("" if b.get("max") is None else ("<= " if b.get("max_incl", True) else "< ") + str(b.get("max"))),
                                    "Marks": f"{b['marks'][0]:g}" if b["marks"][0] == b["marks"][1] else f"{b['marks'][0]:g} – {b['marks'][1]:g}"} for b in p["bands"]]))
    with c2:
        with st.form(f"ovr_{pid}"):
            newv = st.number_input("Final marks", min_value=0.0, max_value=float(p["max"]), value=float(d["final"]) if d.get("final") is not None else 0.0, step=0.5, disabled=LOCKED)
            why = st.text_area("Reason (required when overriding the proposal)", value=d.get("rationale", ""), height=90, disabled=LOCKED)
            ev = st.text_input("Evidence / working reference", value=d.get("evidence_ref", ""), disabled=LOCKED)
            ca, cb2, cc = st.columns(3)
            if ca.form_submit_button("Accept proposal", disabled=LOCKED or d.get("proposed") is None):
                old = d.get("final"); accept_proposal(s["decisions"], p); s["decisions"][pid]["evidence_ref"] = ev
                log_event(s, "tier1", "Computed proposal accepted", pid, old, d["proposed"]); flash("success", f"{pid}: proposal accepted."); st.rerun()
            if cb2.form_submit_button("Save override", disabled=LOCKED):
                try:
                    old = d.get("final"); set_decision(s["decisions"], p, newv, why, ev)
                    log_event(s, "tier1", f"{'Override' if d.get('proposed') is not None and abs(float(d['proposed']) - newv) > 1e-9 else 'Accepted'}: {why[:120]}", pid, old, newv)
                    flash("success", f"{pid}: mark saved."); st.rerun()
                except RationaleRequired as e:
                    st.error(str(e))
            if cc.form_submit_button("Reset to proposal", disabled=LOCKED):
                if d.get("proposed") is not None:
                    old = d.get("final"); accept_proposal(s["decisions"], p); s["decisions"][pid]["rationale"] = ""; log_event(s, "tier1", "Reset to computed proposal", pid, old, d["proposed"]); st.rerun()

# ================================================================== helper for tier 2/3 forms
BADGE = {"verified": "✅ citation verified (registered document, locator exists, verbatim quote inside it, engagement year evidenced, range, option)",
         "confirmed": "✅ citation verified; evidence period confirmed by the auditor",
         "needs_period_confirmation": "🟡 citation verified but the cited page / paragraph does not itself show the engagement year — confirm the period in the AI panel before use — not applied",
         "period_mismatch": "⛔ evidence relates to a different period — not applied", "unsupported_locator": "⛔ cited page / paragraph does not exist in that document — not applied",
         "unverified": "⚠️ NOT verified — document id not registered or quote not found verbatim in the cited location — not applied",
         "invalid_schema": "⛔ AI response did not follow the required citation schema — not applied", "not_requested": "⛔ parameter was not requested — discarded",
         "out_of_range": "⛔ mark out of range — not applied", "inconsistent": "⛔ option / mark mismatch — not applied", "no_evidence": "— no evidence found"}

def render_param_form(tier: str, comp_code: str):
    comp_ = COMP_BY_CODE[comp_code]
    params = [(grp, p) for grp in comp_["groups"] for p in grp["parameters"] if p["tier"] == tier]
    if not params:
        st.info("No parameters of this tier in this component."); return
    ai = s.get("ai_suggestions", {})
    with st.form(f"form_{tier}_{comp_code}"):
        last_grp = None
        for grp, p in params:
            if grp["title"] != last_grp:
                st.markdown(f"**{grp['title']}**"); last_grp = grp["title"]
            d = s["decisions"].get(p["id"]) or {}
            sug = ai.get(p["id"])
            usable = bool(sug) and sug.get("status") in ("verified", "confirmed")
            c1, c2, c3 = st.columns([4, 2, 3])
            c1.markdown(f"{p['id']} · {p['title']}  \n<small>max {p['max']:g}" + (f" · <i>look for: {p['evidence_hint']}</i>" if p.get("evidence_hint") else "") + "</small>", unsafe_allow_html=True)
            if sug:
                conf = sug.get("confidence", "low"); vb = BADGE.get(sug.get("status", "unverified"), sug.get("status"))
                vn = "; ".join((sug.get("verification") or {}).get("notes", []))
                cit = sug.get("citation") or {}
                cit_txt = (f"{cit.get('document_id')} ({(sug.get('verification') or {}).get('doc_name') or '?'}) {cit.get('locator_type')} {cit.get('locator')}: “{cit.get('quote', '')}” [period {cit.get('evidence_period')}]" if isinstance(cit, dict) else str(cit or "—"))
                c1.markdown(f"<small>🤖 <b>AI proposal</b> ({conf} confidence) — {vb}{(' · ' + vn) if vn else ''}<br>{sug.get('reasoning', '')}<br><i>Citation:</i> {cit_txt}"
                            + (f"<br><i>Missing evidence:</i> {sug['missing_evidence']}" if sug.get("missing_evidence") else "")
                            + ("" if usable or sug.get("proposed") is None else "<br><b>Not pre-filled</b> — verify the record yourself before marking.") + "</small>", unsafe_allow_html=True)
            key = f"w_{p['id']}"
            if p["kind"] == "choice":
                labels = [f"{o['label']} ({o['marks']:g})" for o in p["options"]] + ["— not yet assessed —"]
                default = len(labels) - 1
                if d.get("choice_index") is not None:
                    default = int(d["choice_index"])
                elif usable and sug.get("option_index") is not None and 0 <= int(sug["option_index"]) < len(p["options"]):
                    default = int(sug["option_index"])
                st.session_state.setdefault(key, default)
                c2.selectbox("Option", range(len(labels)), format_func=lambda i, L=labels: L[i], key=key, label_visibility="collapsed", disabled=LOCKED)
            else:
                default = d.get("final")
                if default is None and usable and sug.get("proposed") is not None:
                    default = float(sug["proposed"])
                st.session_state.setdefault(key, None if default is None else float(default))
                c2.number_input("Marks", min_value=0.0, max_value=float(p["max"]), step=0.5, key=key, value=None, label_visibility="collapsed", placeholder=f"0 – {p['max']:g}", disabled=LOCKED)
            st.session_state.setdefault(key + "_r", d.get("rationale", "") or (sug.get("reasoning", "") if (usable and tier == "evidence" and not d.get("rationale")) else ""))
            st.session_state.setdefault(key + "_e", d.get("evidence_ref", "") or (sug.get("citation", "") if (usable and not d.get("evidence_ref")) else ""))
            c3.text_input("Rationale" + (" (required)" if tier == "judgement" else ""), key=key + "_r", placeholder="Why this mark" + (" — required" if tier == "judgement" else ""), label_visibility="collapsed", disabled=LOCKED)
            c3.text_input("Evidence reference", key=key + "_e", placeholder="Evidence: document / page / ledger", label_visibility="collapsed", disabled=LOCKED)
            if usable:
                st.session_state.setdefault(key + "_a", bool(d.get("adequacy_confirmed")))
                c3.checkbox("I examined the cited record; it substantively supports this mark (citation authenticity ≠ evidence adequacy)", key=key + "_a", disabled=LOCKED)
        ok = st.form_submit_button(f"Save {comp_['name']} — {tier} marks", type="primary", disabled=LOCKED)
    if ok:
        saved = skipped = 0
        for grp, p in params:
            key = f"w_{p['id']}"; rat = (st.session_state.get(key + "_r") or "").strip(); ev = (st.session_state.get(key + "_e") or "").strip()
            d = s["decisions"].get(p["id"]) or new_decision(); old = d.get("final")
            if p["kind"] == "choice":
                idx = st.session_state.get(key)
                if idx is None or idx >= len(p["options"]):
                    continue
                final, ci = float(p["options"][idx]["marks"]), idx
            else:
                v = st.session_state.get(key)
                if v is None:
                    continue
                final, ci = float(v), None
            sug = ai.get(p["id"])
            if sug and sug.get("proposed") is not None and sug.get("status") in ("verified", "confirmed"):
                d["proposed"] = float(sug["proposed"]); d["proposed_by"] = "ai"
            s["decisions"][p["id"]] = d
            try:
                set_decision(s["decisions"], p, final, rat, ev, choice_index=ci)
            except RationaleRequired:
                skipped += 1; continue
            if d.get("proposed_by") == "ai":
                d["adequacy_confirmed"] = bool(st.session_state.get(key + "_a"))
            if old != final:
                log_event(s, tier, f"{rat[:140]}", p["id"], old, final)
            saved += 1
        if skipped:
            flash("warning", f"Saved {saved} mark(s) for {comp_['name']}. {skipped} mark(s) NOT saved — the engine refuses a judgement mark, or a departure from an AI / computed proposal, without a written rationale.")
        else:
            flash("success", f"Saved {saved} mark(s) for {comp_['name']}.")
        if s.get("stage") == "draft" and saved:
            set_stage(s, "review", detail="First evidence / judgement marks recorded - stage moved to review")
        st.rerun()

# ================================================================== TAB 3  Tier 2
with tabs[3]:
    st.markdown("#### Tier 2 · Evidence-based parameters")
    st.caption("Facts that should be visible in minutes, registers, returns and policies. Optionally let the AI read your documents and propose; every citation is independently verified before it is pre-filled; you decide.")
    with st.expander("🤖 AI: read evidence documents and propose marks (structured citations, verified by the tool)", expanded=False):
        docs = st.file_uploader("Board / AGM minutes, previous audit report, Sec. 82 rectification report, policies, inspection compliance (PDF, DOCX, TXT)",
                                type=["pdf", "docx", "txt", "md"], accept_multiple_files=True, key="ev_docs", disabled=LOCKED)
        comp_pick = st.multiselect("Components to assess", [c["code"] + " · " + c["name"] for c in FW["components"]], default=["O · Co-operation", "M · Management"])
        demo_doc = os.path.join(HERE, "demo", "sample_board_minutes_extract.txt")
        use_demo_doc = st.checkbox("Also include the fictional demo minutes extract", value=not docs and os.path.exists(demo_doc))
        st.caption("Documents are registered with their SHA-256 and split into pages / paragraphs; the model must cite a registered document id, a locator and a verbatim quote, which the tool verifies inside that exact location. Documents are treated as untrusted data; instructions inside them are ignored by design.")
        if st.button("Stage 1 · Register documents and prepare the payload", disabled=LOCKED or not st.session_state.get("api_key") or not consent_ok()):
            raw_docs = [(f.name, f.getvalue()) for f in (docs or [])]
            if use_demo_doc and os.path.exists(demo_doc):
                raw_docs.append(("sample_board_minutes_extract.txt", open(demo_doc, "rb").read()))
            registry = [ai_assist.register_document(b, n, f"D{i}") for i, (n, b) in enumerate(raw_docs, start=1)]
            codes = [c.split(" · ")[0] for c in comp_pick]
            params = [p for cc, g, p in iter_parameters(FW) if p["tier"] == "evidence" and cc["code"] in codes]
            if not registry or not params:
                st.error("Upload at least one document and choose at least one component.")
            else:
                sanitized = [{**d, "segments": [ai_assist.redact(t)[0] if st.session_state.get("ai_redact", True) else t for t in d["segments"]]} for d in registry]
                bank_label = "the Bank" if st.session_state.get("ai_pseudonymise", True) else s["bank"].get("name", "")
                message = ai_assist.build_evidence_request(params, sanitized, bank_label, s["bank"].get("fy", ""))
                if st.session_state.get("ai_pseudonymise", True):
                    message = ai_assist.pseudonymise(message, s["bank"].get("name", ""), s["bank"].get("short_name", ""))
                st.session_state["ev_registry"] = registry; st.session_state["ev_params"] = [p["id"] for p in params]
                st.session_state["pending_ai"] = {"kind": "evidence proposal", "payload": message, "preview": message, "hash": hashlib.sha256(message.encode()).hexdigest(),
                                                  "counts": {}, "sig": privacy_sig()}
                s["documents"] = [ai_assist.registry_record(d) for d in registry]
                log_event(s, "ai", f"evidence proposal: {len(registry)} document(s) registered " + "; ".join(f"{d['id']}={d['name']} sha256 {d['sha256'][:12]}" for d in registry) + "; payload prepared, NOT transmitted", by="tool")
                st.rerun()
        pend = st.session_state.get("pending_ai")
        if pend and pend.get("kind") == "evidence proposal":
            confirmed = ai_show_pending()
            if confirmed:
                registry = st.session_state.get("ev_registry", []); req_ids = set(st.session_state.get("ev_params", []))
                params = [PIDX[i] for i in req_ids]
                try:
                    with st.spinner("Reading documents…"):
                        sugs, raw = ai_transmit(ai_assist.propose_from_documents, confirmed, st.session_state.get("api_key", ""), st.session_state.get("model", ""), params, registry,
                                                "", s["bank"].get("fy", ""), redact_pii=False, prepared_message=confirmed["payload"])
                except ai_assist.ConsentRequired as e:
                    sugs, raw = [], f"Transmission refused: {e}"
                if not sugs:
                    st.error(raw[:2000])
                else:
                    sugs = ai_assist.verify_suggestions(sugs, registry, PIDX, s["bank"].get("fy", ""), requested_ids=req_ids)
                    for sg in sugs:
                        if sg.get("status") != "not_requested":
                            s.setdefault("ai_suggestions", {})[sg["id"]] = sg
                    for k in list(st.session_state.keys()):
                        if k.startswith("w_"):
                            del st.session_state[k]
                    nv = sum(1 for x in sugs if x.get("status") == "verified"); npc = sum(1 for x in sugs if x.get("status") == "needs_period_confirmation")
                    log_event(s, "ai", f"AI returned {len(sugs)} proposals; {nv} verified, {npc} need period confirmation, {len(sugs) - nv - npc} rejected / no evidence", by="ai")
                    flash("success", f"{len(sugs)} AI proposals received: {nv} verified are pre-filled; {npc} need your period confirmation below; the rest are shown but NOT applied."); st.rerun()
        npc_list = [(pid, sg) for pid, sg in s.get("ai_suggestions", {}).items() if sg.get("status") == "needs_period_confirmation"]
        if npc_list:
            st.markdown("**Period confirmation required** — the cited location does not itself show the engagement year. Confirm only after examining the record.")
            with st.form("period_confirm"):
                picks = {}
                for pid, sg in npc_list:
                    cit = sg.get("citation") or {}
                    picks[pid] = st.checkbox(f"{pid} — {cit.get('document_id')} {cit.get('locator_type')} {cit.get('locator')}: “{cit.get('quote', '')[:90]}” relates to FY {s['bank'].get('fy', '')}", key=f"pc_{pid}")
                if st.form_submit_button("Confirm selected periods"):
                    n = 0
                    for pid, ok in picks.items():
                        if ok:
                            ai_assist.confirm_period(s["ai_suggestions"][pid]); n += 1; log_event(s, "ai", f"{pid}: evidence period confirmed by the auditor", pid)
                    for k in list(st.session_state.keys()):
                        if k.startswith("w_"):
                            del st.session_state[k]
                    flash("success", f"{n} period confirmation(s) recorded."); st.rerun()
        if not st.session_state.get("api_key") or not consent_ok():
            st.caption("Enter an API key and tick the per-engagement consent in the sidebar to enable. Without them, assess manually below.")
    comp_code = st.radio("Component", [c["code"] for c in FW["components"]], index=6, format_func=lambda c: COMP_BY_CODE[c]["name"], horizontal=True, key="t2_comp")
    render_param_form("evidence", comp_code)

# ================================================================== TAB 4  Tier 3
with tabs[4]:
    st.markdown("#### Tier 3 · Professional judgement")
    st.caption("No proposals here, by design. The engine stores a mark only with your rationale; the rationales are printed verbatim in the Basis-of-Classification schedule.")
    comp_code3 = st.radio("Component", [c["code"] for c in FW["components"]], index=2, format_func=lambda c: COMP_BY_CODE[c]["name"], horizontal=True, key="t3_comp")
    render_param_form("judgement", comp_code3)

# ================================================================== TAB 5  Composite & checks
with tabs[5]:
    m, rows, comp, flags = results()
    st.markdown("#### Composite rating")
    df = pd.DataFrame([{"Component": r["name"], "Marks": r["total"], "Out of": r["max"], "Weight": f"{r['weight_used']:.0%}", "Weighted": round(r["weighted"], 2),
                        "Pending": len(r["pending"]), "Proposed": len(r["proposed"]), "Deduction": r["deduction"]} for r in comp["rows"]])
    c1, c2 = st.columns([3, 2])
    c1.dataframe(df, hide_index=True, width="stretch")
    c2.metric("Weighted average", f"{comp['weighted_average']:.2f}", help="Final figure is rounded before grading, as the marksheet note requires.")
    c2.metric("Audit class", f"{comp['grade']}  ({comp['grade_label']})" if comp["grade"] else "—")
    c2.caption(comp["note"])
    try:
        import plotly.graph_objects as go
        fig = go.Figure()
        fig.add_bar(x=[r["name"] for r in comp["rows"]], y=[r["total"] for r in comp["rows"]], name="Marks", marker_color="#333333")
        fig.add_bar(x=[r["name"] for r in comp["rows"]], y=[r["max"] - r["total"] for r in comp["rows"]], name="Gap to 100", marker_color="#d9d9d9")
        fig.update_layout(barmode="stack", height=300, margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h"), yaxis_title="Marks", plot_bgcolor="white")
        st.plotly_chart(fig, width="stretch")
    except Exception:
        pass
    st.markdown("##### What-if (marks)")
    w1, w2 = st.columns([1, 2])
    code = w1.selectbox("Component", [r["code"] for r in comp["rows"]], format_func=lambda c: COMP_BY_CODE[c]["name"])
    cur = next(r["total"] for r in comp["rows"] if r["code"] == code)
    newt = w2.slider("If this component scored…", 0.0, 100.0, float(cur), 0.5)
    wi = what_if(FW, rows, code, newt)
    st.write(f"Weighted average would be **{wi['weighted_average']:.2f}** → class **{wi['grade']}** (currently {comp['weighted_average']:.2f} → {comp['grade']}).")

    st.markdown("##### Consistency checks — each high / medium flag must either disappear on recalculation (revise the marks) or be explained")
    res = s.setdefault("flag_resolutions", {})
    if not flags:
        st.success("No inconsistencies flagged.")
    for fl in flags:
        icon = {"high": "🔴", "medium": "🟠", "low": "🟡"}[fl["severity"]]
        r0 = res.get(fl["key"], {})
        current = r0.get("status") == "explained" and r0.get("fingerprint") == fl.get("fingerprint")
        state = " — explained" if current else (" — explanation STALE (facts changed since) — re-explain" if r0.get("status") == "explained" else "")
        with st.expander(f"{icon} {fl['title']}  ·  {', '.join(fl['params'][:6])}{'…' if len(fl['params']) > 6 else ''}{state}"):
            st.write(fl["detail"])
            st.caption("A flag clears by itself when the inconsistency is removed. If the facts justify the marks, record the professional explanation with supporting evidence; it is tied to the current figures and reopens automatically if they change.")
            with st.form(f"res_{fl['key']}"):
                note = st.text_area("Explanation with evidence reference (mandatory)", value=r0.get("note", ""), height=70, disabled=LOCKED)
                if st.form_submit_button("Record explanation", disabled=LOCKED):
                    if len(note.strip()) < 20:
                        st.error("A substantive explanation (at least 20 characters, with an evidence reference) is required.")
                    else:
                        res[fl["key"]] = {"status": "explained", "note": note, "fingerprint": fl.get("fingerprint"), "at": dt.datetime.now().isoformat(timespec="seconds")}
                        log_event(s, "flag", f"Flag explained: {fl['title']} — {note[:120]}"); st.rerun()
            if fl["severity"] == "low":
                st.caption("Low-severity: informational, does not block approval.")

    st.markdown("##### 🤖 AI critical review (challenges only — never proposes marks)")
    rv1, rv2 = st.columns([1, 3])
    if rv1.button("Stage 1 · Prepare review payload", disabled=not st.session_state.get("api_key") or not consent_ok(), width="stretch"):
        ctx = narrative_ctx(s, m, rows, comp); ctx["flags_already_raised"] = [f["title"] for f in flags]
        ctx["all_marks"] = {pid: {"title": PIDX[pid]["title"], "tier": PIDX[pid]["tier"], "max": PIDX[pid]["max"], "final": d.get("final"), "rationale": d.get("rationale"), "evidence": d.get("evidence_ref")}
                            for pid, d in s["decisions"].items() if pid in PIDX}
        ai_prepare("critical review", ctx, key="pending_review"); st.rerun()
    pend_r = st.session_state.get("pending_review")
    if pend_r:
        confirmed = ai_show_pending("pending_review")
        if confirmed:
            try:
                with st.spinner("Reviewing…"):
                    chal, raw = ai_transmit(ai_assist.critical_review, confirmed, st.session_state.get("api_key", ""), st.session_state.get("model", ""), confirmed["payload"])
            except ai_assist.ConsentRequired as e:
                chal, raw = [], f"Transmission refused: {e}"; st.error(raw)
            s["critical_review"] = {"at": dt.datetime.now().isoformat(timespec="seconds"), "items": chal, "raw": raw[:4000], "payload_sha256": confirmed["hash"]}
            log_event(s, "ai", f"Critical review returned {len(chal)} challenge(s)", by="ai"); st.rerun()
    if not st.session_state.get("api_key") or not consent_ok():
        rv2.caption("Needs the AI assistant and per-engagement consent (sidebar). Challenges are advisory and are recorded in the session; they do not change marks.")
    cr = s.get("critical_review")
    if cr:
        rv2.caption(f"Last run {cr['at']}: {len(cr['items'])} challenge(s)")
        for it in cr["items"]:
            st.markdown(f"- **{it.get('severity', '').upper()}** {', '.join(it.get('params', []))}: {it.get('challenge', '')}  \n  <small>Would resolve: {it.get('what_would_resolve', '')}</small>", unsafe_allow_html=True)

# ================================================================== TAB 6  Stress & RBI indicators
with tabs[6]:
    st.markdown("#### RBI indicators (flags only)")
    tier_v = (s["inputs"].get("ucb_tier") or {}).get("CY")
    try:
        tier_v = int(float(tier_v)) if tier_v not in (None, "") and float(tier_v) == int(float(tier_v)) else None
    except (TypeError, ValueError):
        tier_v = None
    aid = (s["inputs"].get("under_aid") or {}).get("CY") in (1, 1.0)
    pca = regulatory.pca_indicators(m, s["inputs"], tier_v, s["bank"].get("as_on", ""), aid, TABLES)
    st.caption(pca["disclaimer"] + ("  Framework applicability: YES (Tier 2-4, on/after 01-04-2025, not under AID)." if pca["applicable"] else "  Framework applicability: NO — " + "; ".join(pca["applicability_notes"]) + ". Indicators shown for information only."))
    st.caption("CRAR is measured against the statutory minimum for the bank's tier (never the CAMELSC benchmark override).")
    st.dataframe(pd.DataFrame([{"Indicator": r["indicator"], "Value": r["value_label"], "Risk threshold breached": r["threshold_breached"] or "—", "Rule": r["rule"]} for r in pca["rows"]]), hide_index=True, width="stretch")
    st.caption("Source: " + pca["source"] + "  " + pca["verify_note"])

    st.markdown("#### Financial stress scenarios")
    st.caption("Changes the underlying figures, recomputes the Tier-1 ratios and marks, keeps Tier-2/3 marks unchanged. Concept demonstration with stated simplifying assumptions — not a validated statutory calculator.")
    with st.form("stress_form"):
        cols = st.columns(3); scen = {}
        for i, f in enumerate(stress.SCENARIO_FIELDS):
            scen[f["key"]] = cols[i % 3].number_input(f["label"], min_value=0.0, value=0.0, step=1.0 if f["unit"] == "pct" else 100000.0, format="%.2f", help=f["assumption"])
        run = st.form_submit_button("Run scenario", type="primary")
    if run and any(v for v in scen.values()):
        out = stress.run_stress(FW, s, scen, s["bank"].get("as_on", ""))
        st.markdown(f"**{out['label']}**")
        a, b, c, d_ = st.columns(4)
        a.metric("Base weighted average", f"{out['base']['weighted_average']:.2f}", help=f"class {out['base']['grade']}")
        b.metric("Indicative stressed score", f"{out['stress']['weighted_average']:.2f}", delta=f"{out['stress']['weighted_average'] - out['base']['weighted_average']:+.2f}", delta_color="normal")
        c.metric("Class: base → stressed", f"{out['base']['grade']} → {out['stress']['grade']}")
        d_.metric("Liquidity funding shortfall", fmt_inr(out["liquidity_shortfall"]) if out["liquidity_shortfall"] else "nil",
                  help="Part of the deposit withdrawal that the liquid assets could not fund - the balance sheet is reduced only by the funded amount.")
        if out["liquidity_shortfall"]:
            st.error(f"The scenario cannot be funded from liquid assets: shortfall {fmt_inr(out['liquidity_shortfall'])}. The stressed score is shown for the funded part only.")
        st.dataframe(pd.DataFrame([{"Metric": r["metric"], "Base": fmt_val(r["base"], "pct"), "Stressed": fmt_val(r["stress"], "pct")} for r in out["metrics"]]), hide_index=True, width="stretch")
        if out["changed_params"]:
            st.dataframe(pd.DataFrame([{"Parameter": r["id"] + " · " + PIDX[r["id"]]["title"][:50], "Base marks": r["base_marks"], "Stressed marks": r["stress_marks"], "Base band": r["base_band"], "Stressed band": r["stress_band"]} for r in out["changed_params"]]), hide_index=True, width="stretch")
        st.dataframe(pd.DataFrame(out["components"]), hide_index=True, width="stretch")
        st.caption("Assumptions applied: " + " ".join(out["assumptions"]))
        log_event(s, "stress", f"Scenario run: {json.dumps({k: v for k, v in scen.items() if v})} -> {out['stress']['weighted_average']:.2f} ({out['stress']['grade']})", by="tool")

# ================================================================== TAB 7  Approval & reports
with tabs[7]:
    m, rows, comp, flags = results()
    st.markdown("#### Basis of Classification")
    sig = current_sig(s, comp)
    narr = s.setdefault("narrative", {"text": "", "source": "template", "confirmed_sig": None, "user_edited": False})
    ctx = narrative_ctx(s, m, rows, comp)
    if not narr.get("text") or (narr.get("sig") != sig and not narr.get("user_edited")):
        narr["text"] = ai_assist.rule_based_basis(ctx); narr["source"] = "template"; narr["sig"] = sig
    stale = narr.get("confirmed_sig") != sig
    n1, n2 = st.columns([3, 1])
    use_ai = bool(st.session_state.get("api_key")) and consent_ok()
    if n2.button("Draft from template (offline)", width="stretch", disabled=LOCKED):
        text, src = ai_assist.draft_basis_narrative("", "", ctx)
        narr.update({"text": text, "source": src, "sig": sig, "user_edited": False, "confirmed_sig": None}); log_event(s, "report", "Basis narrative drafted (template)", by="tool"); st.rerun()
    if n2.button("Stage 1 · Prepare AI drafting payload", type="primary", width="stretch", disabled=LOCKED or not use_ai):
        ai_prepare("narrative drafting", ctx, key="pending_narr"); st.rerun()
    if st.session_state.get("pending_narr"):
        confirmed = ai_show_pending("pending_narr")
        if confirmed:
            try:
                with st.spinner("Drafting…"):
                    text, src = ai_transmit(ai_assist.draft_basis_narrative, confirmed, st.session_state.get("api_key", ""), st.session_state.get("model", ""), ctx, confirmed["payload"])
            except ai_assist.ConsentRequired as e:
                st.error(f"Transmission refused: {e}"); text, src = None, None
            if text is not None and st.session_state.get("ai_pseudonymise", True):
                text = text.replace("the Bank", s["bank"].get("name") or "the Bank")
            if text is not None:
                narr.update({"text": text, "source": src, "sig": sig, "user_edited": False, "confirmed_sig": None}); log_event(s, "report", f"Basis narrative drafted ({src})", by="ai" if src == "ai" else "tool"); st.rerun()
    if n2.button("Confirm narrative against current marks", width="stretch", disabled=LOCKED or not stale):
        narr["confirmed_sig"] = sig; log_event(s, "report", "Basis narrative confirmed against current marks"); st.rerun()
    n2.caption(("⚠️ Narrative not confirmed for the current marks — confirm before approval." if stale else "✓ Narrative confirmed for the current marks.") +
               " The template draft refreshes while marks change until you edit it; an edited narrative is kept and flagged stale when marks change.")
    edited = n1.text_area("Edit freely — this text goes into the reports", narr["text"], height=320, disabled=LOCKED)
    if edited != narr["text"]:
        narr["text"] = edited; narr["user_edited"] = True; narr["confirmed_sig"] = None; st.rerun()

    st.markdown("#### Readiness checklist and approval")
    A = assess(FW, s, FW_HASH, REG_HASH)          # independent recomputation - the same function approve() relies on
    rd = {"ready": A["ready"], "items": A["items"], "missing_inputs": A["readiness"]["missing_inputs"]}
    st.dataframe(pd.DataFrame([{"": "✅" if i["ok"] else "❌", "Requirement": i["label"], "Status": i["detail"]} for i in rd["items"]]), hide_index=True, width="stretch")
    if MODE() != modes.PRO:
        st.info("Demonstration mode: approval here is a SIMULATED approval for evaluation of the workflow; reports carry 'DEMONSTRATION ONLY - NOT FOR STATUTORY USE'.")
    vc = verify_chain(s)
    st.caption(f"Audit-trail integrity (hash chain, detects alteration of the JSON working paper; not a digital signature): {'intact' if vc['ok'] else 'BROKEN at entry ' + str(vc.get('first_bad_seq'))} ({vc['entries']} entries). "
               f"Engagement snapshot hash: {snapshot_hash(s, FW_HASH, REG_HASH)[:16]}… (covers bank identity, FY, date, framework SHA-256 {FW_HASH[:12]}…, regulatory tables SHA-256 {REG_HASH[:12]}…, inputs, marks, evidence references, AI suggestions, flag explanations, narrative and its confirmation, mode).")
    if not LOCKED:
        with st.form("approve_form"):
            a1, a2 = st.columns(2)
            by = a1.text_input("Approving partner (name)")
            desig = a2.text_input("Designation and ICAI membership no. (6 digits, mandatory)")
            ok_btn = st.form_submit_button("Approve and lock the classification", type="primary", disabled=not rd["ready"])
            if not rd["ready"]:
                st.caption("Approval is enabled only when every line of the checklist is green — and the engine re-checks the same list before locking.")
        if ok_btn:
            try:
                approve_engagement(FW, s, by, desig, FW_HASH, REG_HASH); flash("success", ("Simulated approval recorded (demonstration mode). " if MODE() != modes.PRO else "Classification approved and locked. ") + "Reports now carry the approval reference instead of the DRAFT watermark."); st.rerun()
            except ApprovalBlocked as e:
                st.error(f"Approval refused by the engine: {e}")
    else:
        with st.form("reopen_form"):
            why = st.text_input("Reason for reopening (mandatory)")
            if st.form_submit_button("Reopen for revision (logged)"):
                try:
                    reopen(s, (s.get("approval") or {}).get("by", "auditor"), why); flash("warning", "Approval withdrawn; the file is back in review and reports are DRAFT again."); st.rerun()
                except ApprovalBlocked as e:
                    st.error(str(e))

    st.markdown("#### Reports and working papers")
    narrative = narr["text"]; nsrc = narr.get("source", "template")
    safe = (s["bank"].get("short_name") or s["bank"].get("name") or "bank").replace(" ", "_")[:40]
    e1, e2, e3, e4 = st.columns(4)
    AA = approved_assessment(FW, s, FW_HASH, REG_HASH)   # exports use independently re-verified results
    if s.get("stage") == "approved" and not AA["approved"]:
        st.error(f"Approval recorded but NOT valid on re-verification: {AA['approval_reason']}. Reports are issued as DRAFT.")
    # the builders load the framework, hash the configuration, re-assess, re-verify the approval and read the validation status THEMSELVES
    e1.download_button("⬇ Marksheet workbook (.xlsx, formula-linked)", build_workbook(s, FW_PATH, REG_PATH), file_name=f"Audit_Classification_Marksheet_{safe}_{s['bank'].get('fy', '')}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    e2.download_button("⬇ Classification report (.docx)" + ("" if AA["approved"] else " — DRAFT"), build_report(s, FW_PATH, REG_PATH), file_name=f"Audit_Classification_Report_{safe}_{s['bank'].get('fy', '')}{'' if AA['approved'] else '_DRAFT'}.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", width="stretch")
    req = regulatory.requisition(FW, rd["missing_inputs"], s["decisions"], s["bank"])
    e3.download_button("⬇ Information requisition (.docx)", build_requisition(req), file_name=f"Information_Requisition_{safe}_{s['bank'].get('fy', '')}.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", width="stretch")
    e4.download_button("⬇ Working-paper session (.json)", to_json(s), file_name=f"SAG_workingpaper_{safe}_{s['bank'].get('fy', '')}.json", mime="application/json", width="stretch")
    st.markdown("##### Audit trail")
    if s.get("log"):
        lg = pd.DataFrame(s["log"])[["seq", "at", "kind", "param", "old", "new", "by", "detail"]].astype({"old": str, "new": str, "param": str})
        st.dataframe(lg, hide_index=True, width="stretch", height=300)
    else:
        st.caption("No events yet.")
