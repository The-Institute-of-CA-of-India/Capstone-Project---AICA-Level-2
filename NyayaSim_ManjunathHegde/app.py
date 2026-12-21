"""
app.py - NyayaSim
=================
AI-Powered Virtual Income Tax Appellate Tribunal
Prepare. Argue. Defend. Learn.
Developed by CA Manjunath M. Hegde

This is the Streamlit user interface. It only handles screens and buttons;
the real work is done by:

    document_processor.py  - reading PDF / DOCX / TXT with page references
    ai_engine.py           - Google Gemini calls, prompts, JSON validation
    hearing_engine.py      - hearing state, turn-taking, fact checks, guards
    report_generator.py    - Word (.docx) order and reports
    demo_case.py           - fictional demo case + offline demonstration mode
    ui_components.py       - SVG artwork, courtroom HTML, voice player, charts

Run with:  streamlit run app.py   (or double-click run.bat on Windows)
"""

from __future__ import annotations

import json
import os
from datetime import datetime

import pandas as pd
import streamlit as st

try:  # optional .env support (GEMINI_API_KEY=..., NYAYASIM_MODEL=...)
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import ai_engine as ai
import demo_case as dc
import document_processor as dp
import hearing_engine as he
import report_generator as rg
import ui_components as ui

st.set_page_config(page_title="NyayaSim - Virtual ITAT", page_icon="⚖️", layout="wide",
                   initial_sidebar_state="expanded")
ui.load_css()

PAGES = ["Home", "Case Preparation", "Virtual Courtroom", "Judgment & Evaluation", "Settings", "About"]

CASE_FIELDS = [
    ("assessee", "Name of assessee"), ("assessment_year", "Assessment year"), ("appeal_number", "Appeal number"),
    ("bench", "ITAT bench"), ("appellant", "Appellant"), ("respondent", "Respondent"),
    ("high_court", "Jurisdictional High Court"), ("nature", "Nature of dispute"),
    ("amount", "Amount disputed (Rs.)"), ("sections", "Relevant sections"), ("background", "Additional background"),
]

# Largest amount of document text sent in one analysis request (characters).
MATERIAL_LIMIT = 160_000
CHUNK = 25_000


# ===========================================================================
# Session state
# ===========================================================================

CASE_KEYS = {"case": {}, "pages": [], "files": {}, "doc_warnings": [], "fact_rules": [], "brief": None,
             "brief_approved": False, "hearing": None, "order": None, "scorecard": None, "pressure": None,
             "is_demo": False, "analysis_notes": [], "last_spoken_id": None, "show_evidence": False}


def init_state():
    env_key = os.getenv("GEMINI_API_KEY", "").strip()
    defaults = {
        "api_key": env_key, "key_from_env": bool(env_key),
        "model": os.getenv("NYAYASIM_MODEL", ai.DEFAULT_MODEL), "max_calls": 60, "api_calls": 0,
        "api_status": "Not tested", "voice_on": True, "speech_rate": 1.0, "default_length": "Quick",
        "default_temperament": "Professional", "offline_mode": False, "privacy_ack": False,
        "nav": "Home", "goto": None, "show_resume": False, "confirm": None, "autosave_on": True, "flash": None, "clear_input": False, "pending_text": "",
    }
    for k, v in {**defaults, **CASE_KEYS}.items():
        if k not in st.session_state:
            st.session_state[k] = v if not isinstance(v, (dict, list)) else type(v)(v)


def reset_case():
    for k, v in CASE_KEYS.items():
        st.session_state[k] = v if not isinstance(v, (dict, list)) else type(v)(v)


AUTOSAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "saved_hearings")
AUTOSAVE_FILE = os.path.join(AUTOSAVE_DIR, "autosave_latest.json")


def has_work() -> bool:
    """True when discarding the session would lose a brief or a hearing."""
    h = st.session_state.hearing
    return bool(st.session_state.brief or (h and h.get("started")))


def autosave():
    """
    Protects against an accidental browser refresh (which starts a new Streamlit session).
    The current case is written to saved_hearings/autosave_latest.json on THIS computer only
    (the folder is git-ignored). It can be switched off in Settings.
    """
    if not st.session_state.autosave_on or not has_work():
        return
    try:
        os.makedirs(AUTOSAVE_DIR, exist_ok=True)
        with open(AUTOSAVE_FILE, "wb") as fh:
            fh.write(export_state())
    except OSError:
        pass  # autosave is a convenience; never interrupt the hearing


def confirm_bar(where: str):
    """Asks before discarding an existing brief or hearing."""
    action = st.session_state.confirm
    if not action:
        return
    label = {"new": "start a new appeal", "demo": "load the demonstration case"}[action]
    st.warning(f"You have a case brief or hearing in progress. Do you want to discard it and {label}? "
               "Use Save hearing first if you need it.")
    c1, c2 = st.columns(2)
    if c1.button("Yes, discard and continue", type="primary", key=f"confirm_yes_{where}"):
        st.session_state.confirm = None
        if action == "new":
            reset_case()
            st.session_state.goto = "Case Preparation"
        else:
            load_demo()
        st.rerun()
    if c2.button("Cancel", key=f"confirm_no_{where}"):
        st.session_state.confirm = None
        st.rerun()


def go(page: str):
    """Navigation request. Applied at the start of the next run, before the sidebar radio is drawn
    (Streamlit does not allow a widget's value to be changed after the widget has been drawn)."""
    st.session_state.goto = page


def flash(message: str, kind: str = "success"):
    st.session_state.flash = (kind, message)


def show_flash():
    if st.session_state.flash:
        kind, message = st.session_state.flash
        getattr(st, kind)(message)
        st.session_state.flash = None


def amount_text(value) -> str:
    amount = ai.to_amount(value)
    return f"Rs. {he.format_inr(amount)}" if amount else "-"


# ===========================================================================
# AI access helpers
# ===========================================================================

def ai_access(purpose: str):
    """
    Decide how an AI task will run. Returns (ok, client, offline).
      live     -> client is a GeminiClient
      offline  -> pre-written demonstration responses (demo case only)
    """
    if st.session_state.offline_mode:
        if st.session_state.is_demo:
            return True, None, True
        st.error("Offline demonstration mode only supports the built-in demonstration case. "
                 "Turn it off in Settings and add a Gemini API key for your own cases.")
        return False, None, False
    if not st.session_state.api_key:
        st.error(f"An API key is required to {purpose}. Open Settings to add your Gemini API key, "
                 "or enable the offline demonstration mode for the demo case.")
        return False, None, False
    if not st.session_state.privacy_ack:
        st.warning("Please acknowledge the external processing notice (tick the box) before sending material to the AI.")
        return False, None, False
    try:
        client = ai.GeminiClient(st.session_state.api_key, st.session_state.model, st.session_state.max_calls)
    except ai.AIError as exc:
        st.error(str(exc))
        return False, None, False
    client.calls = st.session_state.api_calls
    return True, client, False


def sync_calls(client):
    if client is not None:
        st.session_state.api_calls = client.calls


def privacy_box(key: str):
    if st.session_state.offline_mode:
        return
    ui.notice("<b>External processing notice.</b> When you start an AI action, the relevant extracted text, your "
              "case particulars and your hearing submissions are sent to Google's Gemini API for processing. "
              "Nothing is sent when you merely upload a file. Please use fictional or anonymised documents.")
    st.session_state.privacy_ack = st.checkbox(
        "I understand and agree to send the relevant case material to the configured cloud AI provider.",
        value=st.session_state.privacy_ack, key=key)


# ===========================================================================
# Save / resume
# ===========================================================================

def export_state() -> bytes:
    return he.export_session({k: st.session_state[k] for k in he.SAVE_KEYS}, st.session_state.api_key)


def import_state(raw: bytes) -> str | None:
    """Validate and load a saved hearing. Returns an error message or None."""
    data, error = he.validate_import(raw)
    if error:
        return error
    reset_case()
    for key in he.SAVE_KEYS:
        if data.get(key) is not None:
            st.session_state[key] = data[key]
    st.session_state.is_demo = bool(data.get("is_demo"))
    st.session_state.brief_approved = bool(data.get("brief_approved"))
    if st.session_state.is_demo:
        st.session_state.files = {n: b for n, _c, b in dc.demo_documents()}
    return None


def load_demo():
    reset_case()
    pages, warnings, files = [], [], {}
    for name, category, data in dc.demo_documents():
        p, w = dp.extract_file(data, name, category)
        pages += p
        warnings += w
        files[name] = data
    st.session_state.update({"case": dict(dc.DEMO_CASE_DETAILS), "pages": pages, "files": files,
                             "doc_warnings": warnings, "fact_rules": [dict(r) for r in dc.DEMO_FACT_RULES],
                             "is_demo": True, "goto": "Case Preparation"})
    flash(f"Demonstration case loaded: {len(files)} fictional documents, {len(pages)} pages extracted locally. "
          "Next: click ANALYSE CASE.")


# ===========================================================================
# Sidebar
# ===========================================================================

def sidebar():
    with st.sidebar:
        ui.show('<div class="ns-brand"><div class="t">NYAYASIM</div><div class="s">Virtual Income Tax Appellate Tribunal</div></div>')
        st.radio("Navigation", PAGES, key="nav", label_visibility="collapsed")
        case = st.session_state.case
        hearing = st.session_state.hearing
        if case or st.session_state.pages:
            brief = st.session_state.brief or {}
            name = case.get("assessee") or brief.get("assessee_name") or "Untitled case"
            ay = case.get("assessment_year") or brief.get("assessment_year") or "-"
            amount = case.get("amount") or sum(ai.to_amount(a.get("amount")) for a in brief.get("disputed_additions", []))
            stage = he.stage_name(hearing) if hearing and hearing.get("started") else "Not commenced"
            subs = hearing["user_turns"] if hearing else 0
            ui.show(f'<div class="ns-side-card"><div class="k">Case</div><div class="v">{ui.esc(name)}</div>'
                    f'<div class="k">Assessment year</div><div class="v">{ui.esc(ay)}</div>'
                    f'<div class="k">Amount disputed</div><div class="v">{ui.esc(amount_text(amount))}</div>'
                    f'<div class="k">Hearing stage</div><div class="v">{ui.esc(stage)}</div>'
                    f'<div class="k">Arguments submitted</div><div class="v">{subs}</div></div>')
        if st.session_state.offline_mode:
            dot, status = "#8B2635", "Offline demonstration mode"
        elif not st.session_state.api_key:
            dot, status = "#8B2635", "No API key"
        elif st.session_state.api_status == "Connected":
            dot, status = "#287D65", f"Connected · {st.session_state.model}"
        else:
            dot, status = "#C9A84C", f"Key entered ({st.session_state.api_status.lower()})"
        ui.show(f'<div class="ns-side-card"><div class="k">AI connection</div><div class="v">'
                f'<span class="ns-dot" style="background:{dot}"></span>{ui.esc(status)}</div>'
                f'<div class="k">AI calls this session</div><div class="v">{st.session_state.api_calls} / '
                f'{st.session_state.max_calls}</div></div>')
        if case or st.session_state.pages:
            st.download_button("Save hearing (JSON)", export_state(), file_name=save_name(),
                               mime="application/json", width="stretch", key="side_save")
            if st.button("Start new case", width="stretch", key="side_new"):
                if has_work():
                    st.session_state.confirm = "new"
                else:
                    reset_case()
                    st.session_state.goto = "Case Preparation"
                st.rerun()
            if st.session_state.confirm:
                confirm_bar("side")
        ui.show('<div style="text-align:center;color:#7E88A3;font-size:.72rem;margin-top:1rem">'
                'Developed by<br><b style="color:#C9A84C;font-family:Cormorant Garamond,serif;font-size:1rem">'
                'CA Manjunath M. Hegde</b></div>')


def save_name() -> str:
    name = (st.session_state.case.get("assessee") or "case").replace(" ", "_").replace(".", "")
    return f"NyayaSim_{name}_{datetime.now():%Y%m%d_%H%M}.json"


# ===========================================================================
# HOME
# ===========================================================================

def page_home():
    ui.show(f"""<div class="ns-hero"><div>
      <div class="ns-eyebrow">Litigation preparation &amp; advocacy training</div>
      <div class="ns-title">NYAYA<span>SIM</span></div>
      <div class="ns-sub">AI-Powered Virtual Income Tax Appellate Tribunal</div>
      <div class="ns-tag">PREPARE. ARGUE. DEFEND. LEARN.</div>
      <div class="ns-rule"></div>
      <div class="ns-intro">NyayaSim is an AI-powered litigation preparation and advocacy training platform that
      enables tax professionals to rehearse income-tax appellate proceedings in a simulated judicial environment.</div>
      <div class="ns-rule"></div>
      <div class="ns-credit">Developed by<br><b>CA Manjunath M. Hegde</b></div>
    </div><div>{ui.HERO_SVG}</div></div>""")
    st.write("")
    c1, c2, c3 = st.columns(3)
    if c1.button("Start New Appeal", type="primary", width="stretch"):
        if has_work():
            st.session_state.confirm = "new"
        else:
            reset_case()
            st.session_state.goto = "Case Preparation"
        st.rerun()
    if c2.button("Load Demonstration Case", width="stretch"):
        if has_work():
            st.session_state.confirm = "demo"
        else:
            with st.spinner("Preparing the fictional Section 68 appeal..."):
                load_demo()
        st.rerun()
    if c3.button("Resume Saved Hearing", width="stretch"):
        st.session_state.show_resume = not st.session_state.show_resume
    confirm_bar("home")
    if os.path.exists(AUTOSAVE_FILE) and not has_work():
        saved_at = datetime.fromtimestamp(os.path.getmtime(AUTOSAVE_FILE)).strftime("%d %b %Y, %I:%M %p")
        ui.notice(f"An automatically saved session from <b>{saved_at}</b> was found on this computer "
                  "(for example after a browser refresh).")
        if st.button("Recover autosaved session"):
            with open(AUTOSAVE_FILE, "rb") as fh:
                error = import_state(fh.read())
            if error:
                st.error(error)
            else:
                st.session_state.goto = "Virtual Courtroom" if st.session_state.hearing else "Case Preparation"
                flash("Autosaved session recovered.")
                st.rerun()
    if st.session_state.show_resume:
        up = st.file_uploader("Upload a NyayaSim saved hearing (.json)", type=["json"], key="resume_up")
        if up is not None and st.button("Restore this hearing", type="primary"):
            error = import_state(up.getvalue())
            if error:
                st.error(error)
            else:
                st.session_state.show_resume = False
                st.session_state.goto = "Virtual Courtroom" if st.session_state.hearing else "Case Preparation"
                flash("Hearing restored." + ("" if st.session_state.is_demo else
                      " Page images are unavailable until the original PDFs are uploaded again; extracted text is available."))
                st.rerun()
    show_flash()
    features = [
        ("analysis", "Intelligent Case Analysis", "Reads assessment orders, CIT(A) orders and paper books with page-level references and prepares an editable case brief."),
        ("hearing", "Interactive Virtual Hearing", "Argue before a Judicial Member and an Accountant Member while a Departmental Representative challenges you."),
        ("order", "AI-Generated Simulated Order", "A reasoned, ground-wise simulated order based on the record and the arguments actually advanced."),
        ("score", "Advocacy Performance Evaluation", "A 100-point scorecard with transcript references, factual errors and better answers."),
    ]
    ui.show('<div class="ns-features">' + "".join(
        f'<div class="ns-feature">{ui.FEATURE_ICONS[i]}<div class="h">{ui.esc(h)}</div><div class="d">{ui.esc(d)}</div></div>'
        for i, h, d in features) + "</div>")
    ui.show('<div class="ns-disclaimer">Educational simulation only. NyayaSim does not constitute an authentic '
            'judicial proceeding, is not affiliated with any tribunal, government body or professional institute, and '
            'does not provide legal advice. AI output may be inaccurate and must be professionally verified.</div>')


# ===========================================================================
# CASE PREPARATION
# ===========================================================================

def build_material(pages, client, notes):
    """All pages if they fit; otherwise large documents are summarised section-wise (with source tags kept)."""
    if dp.total_chars(pages) <= MATERIAL_LIMIT:
        return dp.format_pages(pages)
    by_doc: dict[str, list] = {}
    for p in pages:
        by_doc.setdefault(p["doc"], []).append(p)
    parts, summary_calls = [], 0
    for doc, doc_pages in by_doc.items():
        if dp.total_chars(doc_pages) <= CHUNK:
            parts.append(dp.format_pages(doc_pages))
            continue
        chunk, size = [], 0
        for p in doc_pages + [None]:
            if p is not None and size + len(p["text"]) <= CHUNK:
                chunk.append(p)
                size += len(p["text"])
                continue
            if chunk:
                if summary_calls < 10:
                    summary = ai.summarise_chunk(client, dp.format_pages(chunk))
                    summary_calls += 1
                    parts.append(f"[SECTION SUMMARY OF {doc}, PDF PAGES {chunk[0]['page']}-{chunk[-1]['page']}]\n{summary}")
                    notes.append(f"{doc}: pages {chunk[0]['page']}-{chunk[-1]['page']} were summarised section-wise (large document).")
                else:
                    notes.append(f"{doc}: pages {chunk[0]['page']}-{chunk[-1]['page']} were NOT processed (summary limit reached).")
            chunk, size = ([p], len(p["text"])) if p is not None else ([], 0)
    material = "\n\n".join(parts)
    if len(material) > MATERIAL_LIMIT:
        notes.append("Material exceeded the size limit after summarisation; the final portion was truncated.")
        material = material[:MATERIAL_LIMIT]
    return material


def page_case_prep():
    ui.page_head("Case Preparation", "Particulars · documents · AI case brief")
    show_flash()
    if st.session_state.is_demo:
        ui.notice("<b>Demonstration case loaded.</b> All documents are fictional training material.")
    case = st.session_state.case
    left, right = st.columns([1.05, 1], gap="large")

    # ---- case particulars ----
    with left:
        ui.show('<div class="ns-panel-title">Case particulars</div>')
        with st.form("case_form"):
            values = {}
            cols = st.columns(2)
            for i, (key, label) in enumerate(CASE_FIELDS):
                target = cols[i % 2] if key not in ("nature", "background", "sections") else st
                current = case.get(key, "")
                if key == "amount" and current not in ("", None):
                    current = he.format_inr(ai.to_amount(current))
                if key in ("background", "nature"):
                    values[key] = target.text_area(label, value=str(current), height=90)
                else:
                    values[key] = target.text_input(label, value=str(current))
            if st.form_submit_button("Save case particulars", type="primary"):
                values["amount"] = ai.to_amount(values["amount"]) if values["amount"] else ""
                st.session_state.case = {k: v for k, v in values.items()}
                flash("Case particulars saved.")
                st.rerun()

    # ---- documents ----
    with right:
        ui.show('<div class="ns-panel-title">Appeal documents</div>')
        uploads = st.file_uploader("Upload PDF, DOCX or TXT files (processed locally - nothing is sent to AI on upload)",
                                   type=["pdf", "docx", "txt"], accept_multiple_files=True, key="uploader")
        if uploads:
            chosen = {}
            for f in uploads:
                chosen[f.name] = st.selectbox(f"Category for {f.name}", dp.DOCUMENT_CATEGORIES,
                                              index=dp.DOCUMENT_CATEGORIES.index(dp.guess_category(f.name)),
                                              key=f"cat_{f.name}")
            if st.button("Extract text from these documents", type="primary"):
                added = 0
                for f in uploads:
                    data = f.getvalue()
                    pages, warnings = dp.extract_file(data, f.name, chosen[f.name])
                    st.session_state.pages = [p for p in st.session_state.pages if p["doc"] != f.name] + pages
                    if f.name.lower().endswith(".pdf"):
                        st.session_state.files[f.name] = data
                    st.session_state.doc_warnings = [w for w in st.session_state.doc_warnings
                                                     if not w.startswith(f.name)] + warnings
                    added += len(pages)
                st.session_state.brief_approved = False
                flash(f"{added} page(s) extracted with document and page references.")
                st.rerun()
        with st.expander("Paste case details or legal material manually"):
            label = st.text_input("Label for the pasted material", value="Pasted_Material.txt")
            pasted = st.text_area("Paste text here", height=150)
            if st.button("Add pasted text"):
                pages = dp.pasted_text_pages(pasted, label or "Pasted_Material.txt")
                if pages:
                    st.session_state.pages = [p for p in st.session_state.pages if p["doc"] != pages[0]["doc"]] + pages
                    flash(f"Added {len(pages)} part(s) of pasted material.")
                    st.rerun()
                else:
                    st.warning("Nothing to add.")

    pages = st.session_state.pages
    if pages:
        st.markdown("#### Document index")
        st.dataframe(pd.DataFrame(dp.document_index(pages)), width="stretch", hide_index=True)
        for w in st.session_state.doc_warnings:
            st.warning(w)
        q = st.text_input("Search within the uploaded documents", placeholder="e.g. 10.08.2021, NRO, salary, Rule 29")
        if q:
            hits = dp.search_pages(pages, q, top_k=8)
            if not hits:
                st.info("No matching pages.")
            for p, score in hits:
                st.markdown(f"**{p['doc']} - page {p['page']}** · relevance {score}  \n{dp.snippet(p['text'], q)}")
    else:
        st.info("Add documents (or load the demonstration case from Home) to begin.")

    # ---- analysis ----
    st.markdown("#### AI case analysis")
    privacy_box("ack_prep")
    c1, c2 = st.columns(2)
    if c1.button("ANALYSE CASE", type="primary", width="stretch", disabled=not pages):
        ok, client, offline = ai_access("analyse the case")
        if ok:
            notes = []
            try:
                with st.spinner("Reading the record and preparing the case brief..."):
                    if offline:
                        brief = dc.offline_brief()
                    else:
                        material = build_material(pages, client, notes)
                        brief = ai.analyse_case(client, st.session_state.case, material)
                st.session_state.brief = brief
                st.session_state.brief_approved = False
                st.session_state.analysis_notes = notes
                for k, src in (("assessee", "assessee_name"), ("assessment_year", "assessment_year"),
                               ("appeal_number", "appeal_number"), ("bench", "bench"), ("appellant", "appellant"),
                               ("respondent", "respondent"), ("high_court", "jurisdictional_high_court")):
                    if not st.session_state.case.get(k) and brief.get(src) and "not available" not in brief[src].lower():
                        st.session_state.case[k] = brief[src]
                if not st.session_state.case.get("amount"):
                    total = sum(ai.to_amount(a.get("amount")) for a in brief["disputed_additions"])
                    if total:
                        st.session_state.case["amount"] = total
                flash("Case brief prepared" + (" (offline pre-written brief)." if offline else ". Please review and approve it below."))
            except ai.AIError as exc:
                st.error(str(exc))
            finally:
                sync_calls(client)
            if st.session_state.brief:
                st.rerun()
    if c2.button("PRESSURE TEST MY CASE", width="stretch", disabled=not pages):
        ok, client, offline = ai_access("pressure-test the case")
        if ok:
            try:
                with st.spinner("Examining the case as a demanding Bench would..."):
                    if offline:
                        st.session_state.pressure = dc.offline_pressure()
                    else:
                        brief_text = he.brief_to_text(st.session_state.brief) if st.session_state.brief else "(brief not yet prepared)"
                        material = build_material(pages, client, [])
                        st.session_state.pressure = ai.pressure_test(client, brief_text, material)
                flash("Pressure test complete.")
                st.rerun()
            except ai.AIError as exc:
                st.error(str(exc))
            finally:
                sync_calls(client)

    for n in st.session_state.analysis_notes:
        st.warning(n)
    if st.session_state.brief:
        show_brief(st.session_state.brief)
    if st.session_state.pressure:
        show_pressure(st.session_state.pressure)
    ui.footer()


def show_brief(brief: dict):
    st.markdown("### Case brief")
    if st.session_state.offline_mode and st.session_state.is_demo:
        ui.notice(dc.OFFLINE_LABEL, "offline")
    status = "Approved" if st.session_state.brief_approved else "Awaiting your review"
    ui.show(f'<div class="ns-panel"><b>{ui.esc(brief.get("assessee_name"))}</b> · AY {ui.esc(brief.get("assessment_year"))} · '
            f'{ui.esc(brief.get("appeal_number"))}<br><span style="color:#A9B1C6">{ui.esc(brief.get("applicable_statute"))}</span>'
            f'<br>{ui.chips([status], "green" if st.session_state.brief_approved else "")}</div>')
    adds = brief.get("disputed_additions", [])
    if adds:
        st.markdown("**Disputed additions**")
        df = pd.DataFrame([{"S. No.": a.get("sno"), "Section": a.get("section"), "Nature of addition": a.get("nature"),
                            "Amount": amount_text(a.get("amount")), "AO's reasoning": a.get("ao_reasoning"),
                            "CIT(A)'s finding": a.get("cita_finding"), "Status": a.get("status")} for a in adds])
        st.dataframe(df, width="stretch", hide_index=True)
    sections = [
        ("1-3. Assessee, assessment year and relevant provisions", "relevant_provisions"),
        ("4. Background of the case", "background"), ("5. Chronology of events", "chronology"),
        ("7. Grounds of appeal", "grounds_of_appeal"), ("8. Assessing Officer's reasoning", "ao_reasoning"),
        ("9. Findings of CIT(A)", "cita_findings"), ("10. Assessee's contentions", "assessee_contentions"),
        ("11. Revenue's contentions", "revenue_contentions"), ("12. Supporting evidence available", "evidence_available"),
        ("13. Missing evidence", "missing_evidence"), ("14. Factual inconsistencies", "factual_inconsistencies"),
        ("15. Relevant legal issues", "legal_issues"), ("16. Potential procedural issues", "procedural_issues"),
        ("Key facts - established, alleged or unresolved", "key_facts"),
    ]
    for title, key in sections:
        value = brief.get(key)
        if not value:
            continue
        with st.expander(title):
            if isinstance(value, list) and value and isinstance(value[0], dict):
                st.dataframe(pd.DataFrame(value), width="stretch", hide_index=True)
            elif isinstance(value, list):
                for v in value:
                    st.markdown(f"- {v}")
            else:
                st.write(value)

    with st.expander("Edit or correct the case brief", expanded=not st.session_state.brief_approved):
        with st.form("brief_form"):
            edited = dict(brief)
            for key in ("assessee_name", "assessment_year", "appeal_number", "applicable_statute"):
                edited[key] = st.text_input(key.replace("_", " ").title(), value=brief.get(key, ""))
            for key in ("background", "ao_reasoning", "cita_findings"):
                edited[key] = st.text_area(key.replace("_", " ").title(), value=brief.get(key, ""), height=100)
            for key in ("assessee_contentions", "revenue_contentions", "missing_evidence", "factual_inconsistencies",
                        "legal_issues", "procedural_issues"):
                text = st.text_area(key.replace("_", " ").title() + " (one per line)", value="\n".join(brief.get(key, [])), height=100)
                edited[key] = [t.strip() for t in text.split("\n") if t.strip()]
            st.markdown("Disputed additions")
            adds_df = pd.DataFrame(brief.get("disputed_additions") or [{"sno": 1, "section": "", "nature": "", "amount": 0,
                                                                         "ao_reasoning": "", "cita_finding": "", "status": ""}])
            edited_adds = st.data_editor(adds_df, num_rows="dynamic", width="stretch", key="adds_editor")
            st.markdown("Grounds of appeal")
            grounds_df = pd.DataFrame(brief.get("grounds_of_appeal") or [{"number": 1, "ground": ""}])
            edited_grounds = st.data_editor(grounds_df, num_rows="dynamic", width="stretch", key="grounds_editor")
            if st.form_submit_button("Save corrections and approve the brief", type="primary"):
                edited["disputed_additions"] = edited_adds.fillna("").to_dict("records")
                edited["grounds_of_appeal"] = edited_grounds.fillna("").to_dict("records")
                st.session_state.brief = ai.normalise_brief(edited)
                st.session_state.brief_approved = True
                flash("Case brief approved.")
                st.rerun()
    c1, c2 = st.columns(2)
    if c1.button("Approve brief as prepared", width="stretch", disabled=st.session_state.brief_approved):
        st.session_state.brief_approved = True
        st.rerun()
    if c2.button("PROCEED TO VIRTUAL COURTROOM", type="primary", width="stretch"):
        st.session_state.brief_approved = True
        st.session_state.goto = "Virtual Courtroom"
        st.rerun()


def show_pressure(report: dict):
    st.markdown("### Pressure test - preparation report")
    if report.get("offline"):
        ui.notice(dc.OFFLINE_LABEL, "offline")
    if report.get("overall_assessment"):
        ui.notice(ui.esc(report["overall_assessment"]))
    colours = {"Critical": "#8B2635", "High": "#B5612E", "Moderate": "#C9A84C", "Low": "#287D65"}
    for w in report.get("weaknesses", []):
        sev = w.get("severity", "Moderate")
        ui.show(f'<div class="ns-panel" style="border-left:4px solid {colours.get(sev)}"><span class="ns-chip" '
                f'style="border-color:{colours.get(sev)}">{ui.esc(sev)}</span> <b>{ui.esc(w.get("issue"))}</b><br>'
                f'<span style="color:#C9CEDA">{ui.esc(w.get("explanation"))}</span><br><i style="color:#A9B1C6">Remedy: '
                f'{ui.esc(w.get("remedy"))}</i> {ui.chips([w.get("source")])}</div>')
    with st.expander("Difficult questions likely from the Bench", expanded=True):
        for q in report.get("bench_questions", []):
            st.markdown(f"- **{q.get('asked_by', 'Bench')}:** {q.get('question')}  \n  _{q.get('why_it_matters', '')}_")
    for title, key in (("Likely objections of the Revenue", "revenue_objections"), ("Missing evidence", "missing_evidence"),
                       ("Contradictory facts", "contradictions"), ("Unsupported legal propositions", "unsupported_propositions"),
                       ("Suggestions for strengthening the appeal", "strengthening_suggestions")):
        if report.get(key):
            with st.expander(title):
                for v in report[key]:
                    st.markdown(f"- {v}")
    st.download_button("Download preparation report (Word)", rg.pressure_docx(report, st.session_state.case),
                       file_name="NyayaSim_Pressure_Test.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


# ===========================================================================
# VIRTUAL COURTROOM
# ===========================================================================

def page_courtroom():
    brief = st.session_state.brief
    case = st.session_state.case
    if not brief:
        ui.page_head("Virtual Courtroom")
        st.info("Please prepare and approve a case brief first.")
        st.button("Go to Case Preparation", on_click=go, args=("Case Preparation",))
        ui.footer()
        return
    hearing = st.session_state.hearing
    ui.court_header(case, brief)
    show_flash()
    if st.session_state.pop("scroll_top", False):
        ui.scroll_to_top()

    if not hearing or not hearing.get("started"):
        stage_idx = 0
        ui.stage_bar(stage_idx, he.STAGE_SHORT)
        ui.bench("")
        ui.parties("")
        st.write("")
        ui.show('<div class="ns-panel-title">Constitute the Bench</div>')
        c1, c2 = st.columns(2)
        temperament = c1.radio("Bench temperament", list(ai.TEMPERAMENTS),
                               index=list(ai.TEMPERAMENTS).index(st.session_state.default_temperament),
                               captions=["Patient; helpful clarifications; for beginners",
                                         "Realistic, balanced questioning",
                                         "Rigorous; demands precise page references"])
        length = c2.radio("Hearing length", list(he.LENGTHS), index=list(he.LENGTHS).index(st.session_state.default_length),
                          captions=[he.LENGTHS[k]["label"] for k in he.LENGTHS])
        if st.session_state.offline_mode:
            ui.notice(dc.OFFLINE_LABEL + ". The Bench's lines are pre-written rule-based responses.", "offline")
        if st.button("CALL THE MATTER", type="primary"):
            st.session_state.hearing = he.new_hearing(temperament, length)
            st.session_state.hearing["offline"] = st.session_state.offline_mode
            he.open_hearing(st.session_state.hearing, case, brief)
            st.session_state.order = None
            st.session_state.scorecard = None
            st.rerun()
        ui.footer()
        return

    ui.stage_bar(hearing["stage_index"], he.STAGE_SHORT)
    statements = [e for e in hearing["transcript"] if e["role"] != "ar"]
    latest = statements[-1] if statements else None
    active = latest["speaker"] if latest else ""

    main, side = st.columns([2.2, 1], gap="large")
    with main:
        ui.bench(active)
        ui.speech_panel(latest, dc.OFFLINE_LABEL)
        autoplay = bool(latest and st.session_state.voice_on and latest["id"] != st.session_state.last_spoken_id)
        if latest and st.session_state.voice_on:
            ui.tts_player(latest, st.session_state.speech_rate, autoplay)
            st.session_state.last_spoken_id = latest["id"]
        your_turn = bool(latest and latest.get("requires_response", True) and not hearing["reserved"])
        ui.parties(active, your_turn)
        argument_dock(hearing, case, brief)
    with side:
        case_file_panel(hearing, brief)

    with st.expander(f"Hearing transcript - court record ({len(hearing['transcript'])} entries)", expanded=False):
        view = st.radio("Show", ["All", "Bench", "Departmental Representative", "My submissions", "Fact-check flags"],
                        horizontal=True, label_visibility="collapsed", key="tr_filter")
        rows = hearing["transcript"]
        rows = {"All": rows, "Bench": [e for e in rows if e["role"] == "bench"],
                "Departmental Representative": [e for e in rows if e["role"] == "dr"],
                "My submissions": [e for e in rows if e["role"] == "ar"],
                "Fact-check flags": [e for e in rows if e.get("flags") or e.get("warnings")]}[view]
        ui.show(ui.transcript_html(rows))
        st.download_button("Download transcript (Word)", rg.transcript_docx(hearing, case),
                           file_name="NyayaSim_Transcript.docx",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    ui.footer()


def argument_dock(hearing, case, brief):
    ui.show('<div class="ct-dock"><div class="ct-dock-title">Authorised Representative - your submission</div></div>')
    if hearing["reserved"]:
        ui.notice("The matter has been <b>reserved for orders</b>. The Bench will now pronounce its simulated order.")
        if not st.session_state.order:
            if st.button("PRONOUNCE SIMULATED ORDER", type="primary", width="stretch"):
                pronounce(hearing, case, brief)
        else:
            c1, c2 = st.columns(2)
            c1.button("View order and evaluation", on_click=go, args=("Judgment & Evaluation",), type="primary",
                      width="stretch")
            if c2.button("Pronounce again (new AI calls)", width="stretch"):
                pronounce(hearing, case, brief)
        return

    if not st.session_state.offline_mode and not st.session_state.privacy_ack:
        privacy_box("ack_court")

    # Apply pending changes to the text box BEFORE the widget is created (Streamlit rule).
    if st.session_state.clear_input:
        st.session_state.arg_text = ""
        st.session_state.clear_input = False
    if st.session_state.pending_text:
        st.session_state.arg_text = (st.session_state.get("arg_text", "") + " " + st.session_state.pending_text).strip()
        st.session_state.pending_text = ""

    mcol1, mcol2 = st.columns([1.35, 1])
    with mcol1:
        audio = st.audio_input("Microphone - record your oral submission", key="mic")
    with mcol2:
        ui.show('<div class="mic-panel"><span>🎙&nbsp; Speak, then click <b>Transcribe recording</b>. The audio is sent to '
                'Gemini for transcription (external processing) and appears below for you to correct before submitting. '
                'Typing always works.</span></div>')
        transcribe = st.button("Transcribe recording", width="stretch", disabled=audio is None)
    if audio is not None and transcribe:
        if st.session_state.offline_mode:
            st.warning("Transcription needs the live Gemini connection. Please type your submission in offline mode.")
        else:
            ok, client, _ = ai_access("transcribe your voice")
            if ok:
                try:
                    with st.spinner("Transcribing..."):
                        st.session_state.pending_text = client.transcribe(audio.getvalue(), audio.type or "audio/wav")
                    st.rerun()
                except ai.AIError as exc:
                    st.error(f"Transcription failed: {exc} You can type your submission instead.")
                finally:
                    sync_calls(client)

    st.text_area("Oral / written argument", key="arg_text", height=130, label_visibility="collapsed",
                 placeholder="May it please the Honourable Bench... (type here, or dictate using the microphone)")
    limit = he.turn_limit_reached(hearing)
    row1 = st.columns(3)
    submit = row1[0].button("Submit Argument", type="primary", width="stretch", disabled=limit)
    if row1[1].button("Present Evidence", width="stretch", disabled=limit):
        st.session_state.show_evidence = not st.session_state.show_evidence
    clarify = row1[2].button("Seek Clarification", width="stretch", disabled=limit)
    row2 = st.columns(3)
    rejoin = row2[0].button("Request Rejoinder", width="stretch", disabled=limit)
    conclude = row2[1].button("Conclude Arguments", width="stretch")
    row2[2].download_button("Save Hearing", export_state(), file_name=save_name(), mime="application/json",
                            key="dock_save", width="stretch")
    target = he.LENGTHS[hearing["length"]]
    st.caption(f"Submissions: {hearing['user_turns']} (planned about {target['target']}, maximum {target['cap']}) · "
               f"Bench temperament: {hearing['temperament']} · AI calls: {st.session_state.api_calls}/{st.session_state.max_calls}")

    text = st.session_state.get("arg_text", "")
    if submit:
        run_action(hearing, case, brief, "submit", text)
    if clarify:
        run_action(hearing, case, brief, "clarification", text)
    if rejoin:
        run_action(hearing, case, brief, "rejoinder", text)
    if conclude:
        ok, client, offline = ai_access("conclude the hearing")
        if ok:
            try:
                with st.spinner("The Bench is considering..."):
                    res = he.conclude(hearing, case, brief, st.session_state.pages, st.session_state.fact_rules, text,
                                      client=client, offline_fn=dc.offline_turn if offline else None)
            finally:
                sync_calls(client)
            if res["ok"]:
                st.session_state.clear_input = True
                st.session_state.scroll_top = True
                st.rerun()
            st.error(res["message"])
    if st.session_state.show_evidence:
        evidence_panel(hearing, case, brief, text)


def run_action(hearing, case, brief, action, text, evidence_ref=None):
    ok, client, offline = ai_access("continue the hearing")
    if not ok:
        return
    try:
        with st.spinner("The Bench is considering your submission..."):
            res = he.process_action(hearing, case, brief, st.session_state.pages, st.session_state.fact_rules,
                                    action, text, client=client, offline_fn=dc.offline_turn if offline else None,
                                    evidence_ref=evidence_ref)
    finally:
        sync_calls(client)
    if res["ok"]:
        st.session_state.clear_input = True
        st.session_state.scroll_top = True
        if action == "evidence":
            st.session_state.show_evidence = False
        st.rerun()
    st.error(res["message"])


def evidence_panel(hearing, case, brief, text):
    pages = st.session_state.pages
    ui.show('<div class="ns-panel-title" style="margin-top:1rem">Present evidence to the Bench</div>')
    q = st.text_input("Search the record", key="ev_search", placeholder="keyword, amount or date")
    if q:
        for p, score in dp.search_pages(pages, q, top_k=5):
            st.markdown(f"- **{p['doc']} - page {p['page']}**: {dp.snippet(p['text'], q, 160)}")
    docs = list(dict.fromkeys(p["doc"] for p in pages))
    if not docs:
        st.info("No documents on record.")
        return
    c1, c2 = st.columns([2, 1])
    if "ev_doc" not in st.session_state:
        st.session_state.ev_doc = "10_Paper_Book.pdf" if "10_Paper_Book.pdf" in docs else docs[0]
    doc = c1.selectbox("Document", docs, key="ev_doc")
    numbers = [p["page"] for p in pages if p["doc"] == doc]
    if st.session_state.get("ev_page") not in numbers:
        st.session_state.ev_page = numbers[0]
    # Previous / next page buttons (applied before the page selector is drawn)
    nav = st.session_state.pop("ev_nav", 0)
    if nav:
        i = numbers.index(st.session_state.ev_page)
        st.session_state.ev_page = numbers[max(0, min(len(numbers) - 1, i + nav))]
    page_no = c2.selectbox("PDF page", numbers, key="ev_page")
    page = next(p for p in pages if p["doc"] == doc and p["page"] == page_no)
    ui.show(f'<div class="dv-head"><div class="t">{ui.esc(doc)}</div><div class="m">{ui.esc(page["category"])} · '
            f'PDF page {page_no} of {len(numbers)}</div></div>')
    n1, n2, _ = st.columns([1.4, 1.4, 3])
    if n1.button("◀ Previous page", disabled=page_no == numbers[0], width="stretch"):
        st.session_state.ev_nav = -1
        st.rerun()
    if n2.button("Next page ▶", disabled=page_no == numbers[-1], width="stretch"):
        st.session_state.ev_nav = 1
        st.rerun()
    v1, v2 = st.columns([1.1, 1])
    with v1:
        data = st.session_state.files.get(doc)
        image = dp.render_pdf_page(data, page_no) if data else None
        if image:
            st.image(image, caption=f"{doc} - PDF page {page_no}", width="stretch")
        else:
            st.caption("Page image unavailable (original PDF not uploaded in this session). Extracted text is shown.")
    with v2:
        ui.show(f'<div class="dv-text-label">Extracted text - exactly what the AI reads</div>'
                f'<div class="dv-text">{ui.esc(page["text"])}</div>')
    st.caption("Anything typed in the argument box will accompany the document. If empty, a standard reference is used: "
               f"\"I invite the attention of the Honourable Bench to page {page_no} of {doc}.\"")
    if st.button(f"Present {doc}, page {page_no} to the Bench", type="primary"):
        run_action(hearing, case, brief, "evidence", text, {"document": doc, "page": page_no})


def case_file_panel(hearing, brief):
    tabs = st.tabs(["Grounds", "Additions", "Evidence", "Brief", "Documents"])
    with tabs[0]:
        for g in brief.get("grounds_of_appeal", []):
            st.markdown(f"**{g.get('number')}.** {g.get('ground')}")
    with tabs[1]:
        for a in brief.get("disputed_additions", []):
            ui.show(f'<div class="ns-panel"><b>{ui.esc(amount_text(a.get("amount")))}</b> · Section {ui.esc(a.get("section"))}<br>'
                    f'<span style="color:#C9CEDA">{ui.esc(a.get("nature"))}</span><br>{ui.chips([a.get("status")])}</div>')
    with tabs[2]:
        st.markdown("**Fact-check log**")
        if not hearing["contradictions"] and not hearing["verified_facts"]:
            st.caption("No factual issues recorded yet.")
        for c in hearing["contradictions"]:
            kind = "green" if c["status"] == "corrected" else "red"
            refs = ", ".join(f"{r['document']} p.{r['page']}" for r in c["evidence"])
            ui.show(f'<div class="ns-panel">{ui.chips(["Corrected" if c["status"] == "corrected" else "Contradiction - open"], kind)}'
                    f'<br><i>"{ui.esc(c["quote"])}"</i><br><span style="color:#A9B1C6;font-size:.8rem">Record: {ui.esc(c["fact"])}'
                    f'<br>Source: {ui.esc(refs)}</span>'
                    + (f'<br><span style="color:#8FD3BE;font-size:.8rem">Correction: "{ui.esc(c["correction_quote"])}"</span>'
                       if c.get("correction_quote") else "") + '</div>')
        for f in hearing["verified_facts"]:
            ui.show(f'<div class="ns-panel">{ui.chips(["Consistent with record"], "green")}<br>'
                    f'<span style="font-size:.85rem">{ui.esc(f)}</span></div>')
        st.markdown("**Evidence presented**")
        for e in hearing["evidence_presented"]:
            st.markdown(f"- {e['document']}, page {e['page']}")
        if not hearing["evidence_presented"]:
            st.caption("None yet.")
    with tabs[3]:
        st.write(brief.get("background", ""))
        for k in brief.get("key_facts", [])[:12]:
            st.markdown(f"- {k.get('fact')} _({k.get('status')}; {k.get('source')})_")
    with tabs[4]:
        for r in dp.document_index(st.session_state.pages):
            st.markdown(f"- {r['Document']} · {r['Category']} · {r['Pages']} p.")


def pronounce(hearing, case, brief):
    ok, client, offline = ai_access("draft the simulated order")
    if not ok:
        return
    try:
        with st.spinner("The Bench is drafting its simulated order..."):
            if offline:
                st.session_state.order = dc.offline_order(hearing, case, brief)
            else:
                st.session_state.order = ai.generate_order(client, he.order_context(hearing, case, brief, st.session_state.pages))
        with st.spinner("Evaluating your advocacy..."):
            if offline:
                card = ai.normalise_scorecard(dc.offline_scorecard(hearing))
                card["offline"] = True
            else:
                card = ai.generate_scorecard(client, he.score_context(hearing, brief))
            st.session_state.scorecard = he.merge_fact_errors(card, hearing)
    except ai.AIError as exc:
        st.error(str(exc) + (" The order was generated; you can retry the evaluation on the Judgment page."
                             if st.session_state.order else ""))
        return
    finally:
        sync_calls(client)
    st.session_state.goto = "Judgment & Evaluation"
    st.rerun()


# ===========================================================================
# JUDGMENT & EVALUATION
# ===========================================================================

OUTCOME_COLOURS = {"Appeal allowed": "#287D65", "Appeal partly allowed": "#C9A84C",
                   "Matter restored for further verification": "#5B7DB1", "Appeal dismissed": "#8B2635",
                   "Insufficient material to reach a reasoned conclusion": "#6B7280"}


def page_judgment():
    ui.page_head("Judgment & Evaluation", "Simulated order · advocacy scorecard")
    show_flash()
    order, card, hearing, case = (st.session_state.order, st.session_state.scorecard,
                                  st.session_state.hearing, st.session_state.case)
    if not order:
        st.info("The simulated order will appear here after you conclude the hearing and click PRONOUNCE SIMULATED ORDER.")
        st.button("Go to the Virtual Courtroom", on_click=go, args=("Virtual Courtroom",))
        ui.footer()
        return
    t1, t2 = st.tabs(["Simulated Order", "Advocacy Scorecard"])
    with t1:
        show_order(order, case)
    with t2:
        if card:
            show_scorecard(card, hearing, case)
        else:
            st.warning("The evaluation has not been generated yet.")
            if st.button("Generate advocacy evaluation", type="primary"):
                ok, client, offline = ai_access("evaluate your advocacy")
                if ok:
                    try:
                        with st.spinner("Evaluating..."):
                            c = (ai.normalise_scorecard(dc.offline_scorecard(hearing)) if offline
                                 else ai.generate_scorecard(client, he.score_context(hearing, st.session_state.brief)))
                            if offline:
                                c["offline"] = True
                            st.session_state.scorecard = he.merge_fact_errors(c, hearing)
                        st.rerun()
                    except ai.AIError as exc:
                        st.error(str(exc))
                    finally:
                        sync_calls(client)
    ui.footer()


def show_order(order, case):
    colour = OUTCOME_COLOURS.get(order["outcome"], "#6B7280")
    c1, c2 = st.columns([3, 1])
    c1.markdown(f'<span class="outcome" style="background:{colour};color:#fff">{ui.esc(order["outcome"].upper())}</span>',
                unsafe_allow_html=True)
    c2.download_button("Download order (Word)", rg.order_docx(order, case), file_name="NyayaSim_Simulated_Order.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                       width="stretch", type="primary")
    if order.get("offline"):
        ui.notice(dc.OFFLINE_LABEL + " (template order).", "offline")

    def paras(text):
        return "".join(f"<p>{ui.esc(p)}</p>" for p in str(text).split("\n\n") if p.strip())
    body = [f'<div class="wm">SIMULATED JUDICIAL ORDER · FOR EDUCATIONAL PURPOSES ONLY · NOT AN AUTHENTIC ITAT ORDER</div>',
            f'<h3>{ui.esc(order.get("bench_title"))}</h3><h4>{ui.esc(order.get("appeal_line"))}</h4>',
            f'<p><b>Appellant:</b> {ui.esc(order.get("appellant"))}<br><b>Respondent:</b> {ui.esc(order.get("respondent"))}<br>'
            f'<b>Assessee by:</b> {ui.esc(order.get("appearances", {}).get("assessee"))}<br>'
            f'<b>Revenue by:</b> {ui.esc(order.get("appearances", {}).get("revenue"))}</p><h4>O R D E R</h4>']
    for title, key in (("Background", "background"), ("Brief facts", "brief_facts"), ("Findings of the Assessing Officer", "ao_findings"),
                       ("Findings of the CIT(A)", "cita_findings"), ("Submissions of the AR", "ar_submissions"),
                       ("Submissions of the DR", "dr_submissions")):
        if order.get(key):
            body.append(f'<div class="sec">{title}</div>{paras(order[key])}')
    if order.get("grounds"):
        body.append('<div class="sec">Grounds of appeal</div>' + "".join(f"<p>{i}. {ui.esc(g)}</p>" for i, g in enumerate(order["grounds"], 1)))
    if order.get("evidence_considered"):
        body.append('<div class="sec">Documentary evidence considered</div>' + "".join(f"<p>• {ui.esc(e)}</p>" for e in order["evidence_considered"]))
    body.append(f'<div class="sec">Discussion and findings</div>{paras(order.get("discussion", ""))}')
    if order.get("ground_wise"):
        rows = "".join(f"<tr><td>{ui.esc(g.get('ground'))}</td><td>{ui.esc(g.get('finding'))}</td><td><b>{ui.esc(g.get('decision'))}</b></td></tr>"
                       for g in order["ground_wise"])
        body.append('<div class="sec">Ground-wise summary</div><table style="width:100%;border-collapse:collapse;font-size:.85rem" border="1" cellpadding="6">'
                    f'<tr><th>Ground</th><th>Finding</th><th>Decision</th></tr>{rows}</table>')
    body.append(f'<div class="sec">Result</div>{paras(order.get("operative_conclusion", ""))}<p><b>In the result: {ui.esc(order["outcome"])}.</b></p>')
    if order.get("unverified_points"):
        body.append('<div class="sec">Requires further legal research or professional verification</div>' +
                    "".join(f"<p>• {ui.esc(u)}</p>" for u in order["unverified_points"]))
    body.append('<p style="text-align:center"><i>Pronounced in the simulated proceedings.</i></p>'
                '<p style="display:flex;justify-content:space-between"><b>JUDICIAL MEMBER (Simulated)</b><b>ACCOUNTANT MEMBER (Simulated)</b></p>')
    ui.show(f'<div class="paper">{"".join(body)}</div>')


def show_scorecard(card, hearing, case):
    if card.get("offline"):
        ui.notice(dc.OFFLINE_LABEL + " (transparent heuristic scoring).", "offline")
    c1, c2, c3 = st.columns([1, 1.6, 1.6])
    with c1:
        ui.show(ui.score_ring(card["overall"], card["grade"]))
        if card.get("normalised"):
            st.caption(f"Raw {card['raw_score']:g} of {card['applicable_max']} applicable marks, normalised to 100.")
        st.caption("Illustrative grade. The score measures advocacy only and is independent of the outcome.")
        st.download_button("Download report (Word)", rg.scorecard_docx(card, case, hearing),
                           file_name="NyayaSim_Advocacy_Report.docx", type="primary", width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    with c2:
        fig = ui.radar_chart(card["criteria"])
        if fig:
            st.plotly_chart(fig, width="stretch")
    with c3:
        st.plotly_chart(ui.bar_chart(card["criteria"]), width="stretch")
    ui.show(ui.criteria_cards(card["criteria"]))
    l, r = st.columns(2)
    for col, items in ((l, (("Strengths", "strengths"), ("Missed arguments", "missed_arguments"), ("Evidence that could have been better presented", "evidence_improvements"))),
                       (r, (("Weaknesses", "weaknesses"), ("Unanswered questions", "unanswered_questions"), ("Suggested improvements", "suggestions")))):
        with col:
            for title, key in items:
                if card.get(key):
                    with st.expander(title, expanded=key in ("strengths", "weaknesses")):
                        for v in card[key]:
                            st.markdown(f"- {v}")
    if card.get("factual_errors"):
        st.markdown("#### Factual errors and corrections")
        for f in card["factual_errors"]:
            kind = "green" if f.get("corrected") else "red"
            ui.show(f'<div class="ns-panel">{ui.chips(["Corrected during hearing" if f.get("corrected") else "Not corrected"], kind)}'
                    f'<br><b>Said:</b> <i>"{ui.esc(f.get("quote"))}"</i><br><span style="color:#C9CEDA">{ui.esc(f.get("error"))}</span>'
                    + (f'<br><b>Correction:</b> <i>"{ui.esc(f.get("correction_quote"))}"</i>' if f.get("correction_quote") else "") + "</div>")
    if card.get("better_answers"):
        st.markdown("#### WHAT YOU COULD HAVE SAID BETTER")
        for b in card["better_answers"]:
            ui.show(f'<div class="better"><div class="q">{ui.esc(b.get("question"))}</div>'
                    f'<div class="l">Your response</div><div class="v">{ui.esc(b.get("user_response"))}</div>'
                    f'<div class="l">Weakness</div><div class="v">{ui.esc(b.get("weakness"))}</div>'
                    f'<div class="l">Suggested improved response</div><div class="v" style="color:#F3E7C4">{ui.esc(b.get("improved_response"))}</div></div>')
    if card.get("summary"):
        ui.notice(ui.esc(card["summary"]))


# ===========================================================================
# SETTINGS
# ===========================================================================

def page_settings():
    ui.page_head("Settings", "AI connection · voice · hearing · privacy")
    show_flash()
    left, right = st.columns(2, gap="large")
    with left:
        ui.show('<div class="ns-panel-title">Google Gemini connection</div>')
        if st.session_state.key_from_env:
            st.caption("A key was loaded from your local .env file.")
        key = st.text_input("Gemini API key", value=st.session_state.api_key, type="password",
                            help="Kept only in this browser session's memory. Never written to saved files.")
        if key != st.session_state.api_key:
            st.session_state.api_key = key.strip()
            st.session_state.api_status = "Not tested"
        options = list(dict.fromkeys([st.session_state.model] + ai.SUGGESTED_MODELS)) + ["Other (type below)"]
        pick = st.selectbox("Model", options, index=0)
        custom = st.text_input("Custom model name", value="" if pick != "Other (type below)" else st.session_state.model,
                               disabled=pick != "Other (type below)")
        model = custom.strip() if pick == "Other (type below)" and custom.strip() else pick
        if model != "Other (type below)" and model != st.session_state.model:
            st.session_state.model = model
            st.session_state.api_status = "Not tested"
        if st.button("Test Connection", type="primary"):
            if not st.session_state.api_key:
                st.error("Please enter an API key first.")
            else:
                try:
                    client = ai.GeminiClient(st.session_state.api_key, st.session_state.model, 10_000)
                    with st.spinner("Contacting Gemini..."):
                        _reply, models = client.test_connection()
                    st.session_state.api_calls += client.calls
                    st.session_state.api_status = "Connected"
                    st.success(f"Connected successfully using '{st.session_state.model}'.")
                    if models:
                        with st.expander(f"{len(models)} Gemini models available to this key"):
                            st.write(", ".join(models))
                except ai.AIError as exc:
                    st.session_state.api_status = "Failed"
                    st.error(str(exc))
        st.session_state.max_calls = st.number_input("Maximum AI calls per session", 5, 500, st.session_state.max_calls, 5)
        st.caption(f"AI calls used so far: {st.session_state.api_calls}")
        st.session_state.offline_mode = st.toggle(
            "Offline demonstration mode (demo case only - pre-written responses, not AI)", value=st.session_state.offline_mode)
    with right:
        ui.show('<div class="ns-panel-title">Voice and hearing</div>')
        st.session_state.voice_on = st.toggle("Voice output (browser text-to-speech)", value=st.session_state.voice_on)
        st.session_state.speech_rate = st.slider("Speech rate", 0.6, 1.5, float(st.session_state.speech_rate), 0.05)
        st.session_state.default_length = st.selectbox("Default hearing duration", list(he.LENGTHS),
                                                       index=list(he.LENGTHS).index(st.session_state.default_length))
        st.session_state.default_temperament = st.selectbox("Default bench temperament", list(ai.TEMPERAMENTS),
                                                            index=list(ai.TEMPERAMENTS).index(st.session_state.default_temperament))
        ui.show('<div class="ns-panel-title" style="margin-top:1rem">Privacy</div>')
        ui.notice("Uploaded documents stay in this session's memory on your computer. Content is sent to Google only "
                  "when you start an AI action and have acknowledged the notice. Clearing the session removes the case, "
                  "transcript and key from memory.")
        st.session_state.autosave_on = st.toggle(
            "Autosave the current hearing on this computer (protects against an accidental browser refresh)",
            value=st.session_state.autosave_on)
        if st.button("Clear session (case, hearing, API key and autosave file)"):
            if os.path.exists(AUTOSAVE_FILE):
                os.remove(AUTOSAVE_FILE)
            for k in list(st.session_state.keys()):
                del st.session_state[k]
            st.rerun()
    ui.footer()


# ===========================================================================
# ABOUT
# ===========================================================================

def page_about():
    ui.page_head("About NyayaSim", "Academic capstone project")
    ui.show("""<div class="ns-panel"><div class="ns-panel-title">What it is</div>
    NyayaSim is an AI-powered litigation preparation and advocacy training platform. A Chartered Accountant uploads
    appeal documents, prepares a case brief, argues the appeal before a simulated ITAT Bench (a Judicial Member and an
    Accountant Member) opposed by a simulated Departmental Representative, receives a simulated order and a detailed
    evaluation of advocacy.</div>
    <div class="ns-panel"><div class="ns-panel-title">How it works</div>
    <b>Python</b> extracts text page-by-page with PyMuPDF (keeping the file name and page number), keeps the hearing
    state in Streamlit session memory, decides whose turn it is, runs deterministic fact checks on your statements,
    validates every AI reply and removes page references or authorities that are not in your documents.<br>
    <b>One AI model</b> (Google Gemini) plays three role-specific personalities through separate instructions and
    returns structured JSON.<br><b>python-docx</b> produces the Word order and reports; <b>Plotly</b> draws the scorecard.</div>
    <div class="ns-panel"><div class="ns-panel-title">Important limitations</div>
    Educational simulation only; not an authentic proceeding; not legal advice. The AI can make mistakes. It is
    instructed never to invent precedents, citations, evidence or page numbers, and Python checks flag unsupported
    authorities, but every output must be verified professionally. Where an exact legal position cannot be established,
    further legal research or professional verification is required.</div>
    <div class="ns-panel"><div class="ns-panel-title">Developer</div>
    Developed by <b>CA Manjunath M. Hegde</b> as an individual academic capstone project. This is not an official
    platform of any tribunal, government department or professional institute. The application was developed with
    AI assistance (Claude by Anthropic) and reviewed by the developer.</div>""")
    ui.footer()


# ===========================================================================
# Main
# ===========================================================================

def main():
    init_state()
    if st.session_state.goto:
        st.session_state.nav = st.session_state.goto
        st.session_state.goto = None
    sidebar()
    # Keep an unfinished argument when the user visits another screen (Streamlit otherwise
    # discards the state of widgets that are not on the current screen).
    if "arg_text" in st.session_state:
        st.session_state.arg_text = st.session_state.arg_text
    page = st.session_state.nav
    {"Home": page_home, "Case Preparation": page_case_prep, "Virtual Courtroom": page_courtroom,
     "Judgment & Evaluation": page_judgment, "Settings": page_settings, "About": page_about}[page]()
    autosave()


main()
