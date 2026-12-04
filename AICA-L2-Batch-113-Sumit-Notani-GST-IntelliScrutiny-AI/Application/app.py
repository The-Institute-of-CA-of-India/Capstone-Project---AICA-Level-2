"""
GST IntelliScrutiny AI - Streamlit application
===============================================
AI-Powered GST Scrutiny, Reconciliation and Litigation Assistance System
AICA Level 2 - Batch 113 - Capstone Edition | Developed by CA Sumit Notani

Run:  python -m streamlit run app.py   (opens http://127.0.0.1:8501)
"""
from __future__ import annotations

import os
from decimal import Decimal

import pandas as pd
import streamlit as st

import prompts as P
from engine import (ALL_COLUMNS, APP_NAME, APP_VERSION, DRAFT_DISCLAIMER, HEADS, fmt_inr, fy_label,
                    itc_regime, parse_fy, parse_money, proceedings_regime, reconcile_source, result_to_facts)
from gemini_client import API_KEY_HELP, DEFAULT_MODEL, MODEL_CHOICES, GeminiClient
from legal_rag import LegalRetriever
from notice_parser import EMPTY_FIELDS, PDFError, extract_pdf_text, offline_extract
from reports import build_docx, build_pdf, build_xlsx
from workflows import (AI_LABEL, TEMPLATE_LABEL, ai_analyse_notice, ai_explain_reconciliation,
                       ai_reply, ai_verify_draft, deterministic_checks, legal_research, offline_reply)

try:
    import plotly.graph_objects as go
    HAVE_PLOTLY = True
except Exception:  # pragma: no cover
    HAVE_PLOTLY = False

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLE_CSV = os.path.join(ROOT, "Sample_Inputs", "sample.csv")
SAMPLE_PDF = os.path.join(ROOT, "Sample_Inputs", "sample_notice.pdf")

NAVY, TEAL, EMERALD, AMBER, RED = "#0B2545", "#13817D", "#2E9E5B", "#E8A33D", "#C0392B"

st.set_page_config(page_title=APP_NAME, page_icon="🧾", layout="wide", initial_sidebar_state="expanded")

st.markdown(f"""
<style>
.block-container {{padding-top: 1.4rem;}}
[data-testid="stSidebar"] {{background: linear-gradient(180deg, {NAVY} 0%, #134074 100%);}}
[data-testid="stSidebar"] * {{color: #FFFFFF !important;}}
[data-testid="stSidebar"] input, [data-testid="stSidebar"] textarea {{color:#000 !important;}}
.hero {{background: linear-gradient(120deg, {NAVY} 0%, {TEAL} 100%); padding: 18px 24px; border-radius: 14px;
        color: white; margin-bottom: 14px;}}
.hero h1 {{color: white; margin: 0; font-size: 1.9rem;}}
.hero p {{margin: 2px 0 0 0; opacity: .92;}}
.badge {{display:inline-block; background: rgba(255,255,255,.18); padding: 2px 10px; border-radius: 12px;
         font-size: .8rem; margin-top: 6px;}}
.card {{background: #FFFFFF; border-radius: 12px; padding: 14px 16px; border-left: 6px solid {TEAL};
        box-shadow: 0 1px 6px rgba(11,37,69,.12); margin-bottom: 10px; color: {NAVY};}}
.card .lbl {{font-size: .78rem; text-transform: uppercase; letter-spacing: .04em; color: #5a6b7d;}}
.card .val {{font-size: 1.45rem; font-weight: 700;}}
.card.green {{border-left-color: {EMERALD};}} .card.amber {{border-left-color: {AMBER};}}
.card.red {{border-left-color: {RED};}} .card.navy {{border-left-color: {NAVY};}}
.disclaimer {{background:#FFF4E0; border:1px solid {AMBER}; border-radius:10px; padding:10px 14px;
              font-size:.85rem; color:#5b3d00;}}
.srcbox {{background:#EEF6F6; border-radius:10px; padding:10px 14px; font-size:.88rem; color:{NAVY};}}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ helpers
def stretch(fn, *args, **kwargs):
    """Call a Streamlit element at full width on old and new Streamlit versions."""
    try:
        return fn(*args, width="stretch", **kwargs)
    except TypeError:
        return fn(*args, use_container_width=True, **kwargs)


def card(label, value, tone=""):
    st.markdown(f'<div class="card {tone}"><div class="lbl">{label}</div><div class="val">{value}</div></div>',
                unsafe_allow_html=True)


def hero(title, subtitle):
    st.markdown(f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p>'
                f'<span class="badge">AICA Level 2 – Batch 113 – Capstone Edition</span> '
                f'<span class="badge">Developed by CA Sumit Notani</span></div>', unsafe_allow_html=True)


def client() -> GeminiClient:
    return GeminiClient(st.session_state.api_key, st.session_state.model)


def ai_ready(show=True) -> bool:
    ok_key = bool(st.session_state.api_key.strip() or os.environ.get("GEMINI_API_KEY"))
    ok = ok_key and st.session_state.consent
    if show and not ok:
        if not ok_key:
            st.info("🔑 Gemini AI is not configured. Add your API key in **⚙️ API Settings** – "
                    "offline features continue to work.")
        else:
            st.info("🛡️ Please give the external-processing confirmation in **⚙️ API Settings** before "
                    "sending data to Gemini.")
    return ok


def ai_disclosure():
    st.caption("ℹ️ Clicking an AI button sends the selected information to Google Gemini (an external AI service). "
               + ("Identifiers (GSTIN, PAN, e-mail, phone, taxpayer name) are masked before sending."
                  if st.session_state.mask else "Identifier masking is OFF."))


def ai_box(title, body):
    """Show AI text safely: rendered as Markdown, any HTML in it is escaped (not executed)."""
    try:
        box = st.container(border=True)
    except TypeError:
        box = st.container()
    with box:
        st.markdown(f"**{title}**")
        st.markdown(body)


def money_df(rows, cols):
    df = pd.DataFrame(rows, columns=cols)
    for c in cols[1:]:
        df[c] = df[c].apply(lambda v: fmt_inr(v) if isinstance(v, (Decimal, int, float)) else v)
    return df


def load_demo():
    with open(SAMPLE_PDF, "rb") as f:
        ext = extract_pdf_text(f.read())
    st.session_state.notice_text = ext["text"]
    st.session_state.notice = offline_extract(ext["text"])
    st.session_state.notice_source = "Bundled synthetic notice – offline pattern extraction"
    st.session_state.recon = reconcile_source(SAMPLE_CSV, st.session_state.notice.get("financial_year"))
    st.session_state.recon_source = "Bundled synthetic data (Sample_Inputs/sample.csv)"
    st.session_state.is_demo = True


def init_state():
    defaults = {
        "api_key": "", "model": DEFAULT_MODEL, "mask": True, "consent": False,
        "notice": dict(EMPTY_FIELDS), "notice_text": "", "notice_source": "", "notice_verified": False,
        "recon": None, "recon_source": "", "recon_explain": "", "is_demo": False,
        "legal": None, "legal_query": "", "draft_editor": "", "draft_version": 0, "reply_source": "", "ai_findings": "",
        "case_status": "Under examination", "observations": "", "explanations": "",
        "last_ai_analysis": None, "ai_status": "Not tested",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v
    if "boot" not in st.session_state:
        st.session_state.boot = True
        try:
            load_demo()
        except Exception as e:  # pragma: no cover
            st.session_state.notice_source = f"Demo data could not be loaded: {e}"


@st.cache_resource
def retriever():
    return LegalRetriever()


init_state()

# ------------------------------------------------------------------ sidebar
PAGES = ["🏠 Dashboard", "📄 AI Notice Analyzer", "🧮 Reconciliation Engine", "⚖️ Legal Research (RAG)",
         "✍️ AI Reply Generator", "📥 Reports & Export", "⚙️ API Settings", "🛡️ Ethics, Limitations & About"]
with st.sidebar:
    st.markdown(f"## 🧾 {APP_NAME}")
    st.caption("From GST Notices to Intelligent Responses")
    page = st.radio("Navigate", PAGES, label_visibility="collapsed")
    st.markdown("---")
    ai_on = bool(st.session_state.api_key or os.environ.get("GEMINI_API_KEY"))
    st.markdown(f"**AI engine:** {'🟢 Key configured' if ai_on else '⚪ Offline mode'}")
    st.markdown(f"**Model:** `{st.session_state.model}`")
    st.markdown(f"**Connection test:** {st.session_state.ai_status}")
    if st.session_state.is_demo:
        st.markdown("**Data:** 🧪 Synthetic demo case")
    st.markdown("---")
    if st.button("🔄 Reload demonstration case"):
        load_demo()
        st.session_state.notice_verified = False
        st.rerun()
    st.caption(f"v{APP_VERSION}\nAICA Level 2 · Batch 113\nDeveloped by CA Sumit Notani\n"
               "Educational prototype – not endorsed by ICAI.")

notice = st.session_state.notice
recon = st.session_state.recon
fy_current = notice.get("financial_year") or (recon.financial_year if recon else "")


# ================================================================== DASHBOARD
if page == PAGES[0]:
    hero(APP_NAME, "AI-Powered GST Scrutiny, Reconciliation and Litigation Assistance System")
    if st.session_state.is_demo:
        st.markdown('<div class="disclaimer">🧪 Showing the <b>synthetic demonstration case</b> (fictional taxpayer). '
                    'All figures below are computed live by the reconciliation engine from '
                    '<code>Sample_Inputs/sample.csv</code>.</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        card("Taxpayer / case", notice.get("taxpayer_name") or "Not set", "navy")
    with c2:
        card("Financial year", fy_current or "Not set", "navy")
    with c3:
        card("Notice type", notice.get("notice_type") or "Not set", "navy")
    with c4:
        st.session_state.case_status = st.selectbox(
            "Current case status", ["Under examination", "Reply under preparation", "Reply under review",
                                    "Reply filed (offline)", "Closed"],
            index=["Under examination", "Reply under preparation", "Reply under review",
                   "Reply filed (offline)", "Closed"].index(st.session_state.case_status))

    if not recon or not recon.categories:
        st.warning("No reconciliation available yet. Run the **🧮 Reconciliation Engine** first.")
    else:
        o, i = recon.categories.get("OUTWARD"), recon.categories.get("ITC")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            card("Total discrepancy under examination", fmt_inr(recon.total_gross))
        with c2:
            card("Outward liability discrepancy", fmt_inr(o.gross_discrepancy) if o else "N/A")
        with c3:
            card("ITC discrepancy", fmt_inr(i.gross_discrepancy) if i else "N/A")
        with c4:
            card("Reconciling adjustments (verified)", fmt_inr(recon.total_valid_adjustments), "green")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            card("Unresolved discrepancy", fmt_inr(recon.total_unresolved),
                 "red" if recon.total_unresolved > 0 else "green")
        with c2:
            card("Reconciled", f"{recon.reconciled_pct}%" if recon.reconciled_pct is not None else "N/A", "green")
        with c3:
            card("Claimed but not counted", fmt_inr(recon.total_unsupported_adjustments), "amber")
        with c4:
            cnt = recon.issue_counts()
            card("Validation flags", f"{cnt['ERROR']} errors · {cnt['WARNING']} warnings",
                 "red" if cnt["ERROR"] else "amber")

        cats = [c for c in (o, i) if c]
        names = ["Outward liability" if c.category == "OUTWARD" else "ITC" for c in cats]
        left, right = st.columns([3, 2])
        with left:
            st.subheader("Gross discrepancy vs adjustments vs unresolved")
            if HAVE_PLOTLY:
                fig = go.Figure()
                fig.add_bar(name="Gross discrepancy", x=names, y=[float(c.gross_discrepancy) for c in cats],
                            marker_color=NAVY)
                fig.add_bar(name="Verified adjustments", x=names, y=[float(c.valid_adjustments) for c in cats],
                            marker_color=EMERALD)
                fig.add_bar(name="Unresolved", x=names, y=[float(c.unresolved) for c in cats], marker_color=RED)
                fig.update_layout(barmode="group", height=360, margin=dict(l=10, r=10, t=10, b=10),
                                  yaxis_title="₹", legend=dict(orientation="h", y=-0.15))
                stretch(st.plotly_chart, fig)
            else:
                st.bar_chart(pd.DataFrame({"Gross": [float(c.gross_discrepancy) for c in cats],
                                           "Adjustments": [float(c.valid_adjustments) for c in cats],
                                           "Unresolved": [float(c.unresolved) for c in cats]}, index=names))
        with right:
            st.subheader("Reconciliation position")
            if HAVE_PLOTLY and recon.total_gross > 0:
                fig = go.Figure(go.Pie(labels=["Reconciled (verified)", "Unresolved"],
                                       values=[float(recon.total_valid_adjustments),
                                               float(max(recon.total_unresolved, Decimal(0)))],
                                       hole=.55, marker_colors=[EMERALD, RED], sort=False))
                fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10),
                                  annotations=[dict(text=f"{recon.reconciled_pct}%", showarrow=False,
                                                    font_size=26)])
                stretch(st.plotly_chart, fig)
            else:
                st.metric("Reconciled", f"{recon.reconciled_pct}%")
        st.subheader("Issue-wise summary")
        rows = []
        for c in cats:
            rows.append([c.label, c.gross_discrepancy, c.valid_adjustments, c.unresolved,
                         f"{c.reconciled_pct}%" if c.reconciled_pct is not None else "N/A"])
        stretch(st.dataframe, money_df(rows, ["Issue", "Gross", "Verified adjustments", "Unresolved", "Reconciled %"]),
                hide_index=True)
        st.caption(f"Source: {st.session_state.recon_source}. {itc_regime(recon.fy_start)}")
    st.markdown(f'<div class="disclaimer">⚠️ {DRAFT_DISCLAIMER}</div>', unsafe_allow_html=True)


# ================================================================== NOTICE ANALYZER
elif page == PAGES[1]:
    hero("📄 AI GST Notice Analyzer", "Upload a GST notice (ASMT-10, DRC-01A, DRC-01, DRC-07 …) and extract the key particulars")
    c1, c2 = st.columns([3, 2])
    with c1:
        up = st.file_uploader("Upload GST notice / order (text-based PDF)", type=["pdf"])
    with c2:
        st.write("")
        st.write("")
        use_sample = st.button("📎 Use bundled synthetic ASMT-10 notice")
    if up is not None or use_sample:
        try:
            data = up.getvalue() if up is not None else open(SAMPLE_PDF, "rb").read()
            with st.spinner("Extracting text from PDF…"):
                ext = extract_pdf_text(data)
            for w in ext["warnings"]:
                st.warning(w)
            st.session_state.notice_text = ext["text"]
            st.success(f"Extracted {len(ext['text']):,} characters from {ext['pages']} page(s) using {ext['method']}.")
        except PDFError as e:
            st.error(f"❌ {e}")

    with st.expander("✏️ Or paste / edit the notice text manually (e.g. after OCR)",
                     expanded=not st.session_state.notice_text):
        txt = st.text_area("Notice text", value=st.session_state.notice_text, height=220)
        if txt != st.session_state.notice_text:
            st.session_state.notice_text = txt

    text = st.session_state.notice_text
    if text:
        c1, c2 = st.columns(2)
        with c1:
            if st.button("🔎 Offline extraction (pattern-based, no AI)"):
                st.session_state.notice = offline_extract(text)
                st.session_state.notice_source = "Offline pattern extraction"
                st.session_state.notice_verified = False
                st.rerun()
        with c2:
            ready = ai_ready(show=False)
            if st.button("🤖 Analyse with Gemini AI", disabled=not ready, type="primary"):
                prog = st.progress(10, text="Masking identifiers and preparing request…")
                local = offline_extract(text)
                prog.progress(35, text="Gemini is classifying the notice and extracting issues…")
                res, _ = ai_analyse_notice(client(), text, st.session_state.mask, local.get("taxpayer_name"))
                prog.progress(100, text="Done")
                if res.ok:
                    data = res.data
                    # identifiers masked before sending are restored from local extraction
                    for k in ("gstin", "taxpayer_name"):
                        if not data.get(k) or "[" in str(data.get(k)) or "{{" in str(data.get(k)):
                            data[k] = local.get(k)
                    st.session_state.notice = data
                    st.session_state.notice_source = f"AI analysis (Gemini – {res.model}) – requires verification"
                    st.session_state.notice_verified = False
                    st.session_state.last_ai_analysis = data
                    st.rerun()
                else:
                    st.error(f"AI analysis failed: {res.message} – you can continue with offline extraction.")
            if not ready:
                ai_ready(show=True)
            else:
                ai_disclosure()

    st.markdown("---")
    st.subheader("Notice particulars – review and edit (user verification required)")
    st.caption(f"Source: {st.session_state.notice_source or 'none'}  ·  "
               f"Status: {'✅ Verified by user' if st.session_state.notice_verified else '⏳ Not yet verified'}")
    n = st.session_state.notice
    with st.form("notice_form"):
        c1, c2, c3 = st.columns(3)
        f = {}
        with c1:
            f["taxpayer_name"] = st.text_input("Name of taxpayer", n.get("taxpayer_name") or "")
            f["gstin"] = st.text_input("GSTIN", n.get("gstin") or "")
            f["notice_type"] = st.text_input("Notice type", n.get("notice_type") or "")
            f["notice_reference"] = st.text_input("Notice reference no.", n.get("notice_reference") or "")
        with c2:
            f["notice_date"] = st.text_input("Date of notice", n.get("notice_date") or "")
            f["financial_year"] = st.text_input("Financial year (e.g. 2023-24)", n.get("financial_year") or "")
            f["tax_period"] = st.text_input("Tax period", n.get("tax_period") or "")
            f["response_deadline"] = st.text_input("Response deadline", n.get("response_deadline") or "")
        with c3:
            f["issuing_authority"] = st.text_input("Issuing authority", n.get("issuing_authority") or "")
            amt = {}
            for k, lbl in (("tax_amount", "Tax amount (₹)"), ("interest_amount", "Interest demanded (₹)"),
                           ("penalty_amount", "Penalty demanded (₹)"), ("total_demand", "Total demand (₹)")):
                amt[k] = st.text_input(lbl, "" if n.get(k) in (None, "") else str(n.get(k)))
        f["statutory_provisions"] = st.text_area("Statutory provisions (one per line)",
                                                 "\n".join(n.get("statutory_provisions") or []), height=90)
        f["allegations"] = st.text_area("Allegations / discrepancies raised by the department (one per line)",
                                        "\n".join(n.get("allegations") or []), height=110)
        f["documents_requested"] = st.text_area("Documents requested (one per line)",
                                                "\n".join(n.get("documents_requested") or []), height=90)
        st.caption("Allegations are the department's contentions – they are not treated as established liability.")
        saved = st.form_submit_button("✅ Save as verified particulars", type="primary")
    if saved:
        new = dict(n)
        for k in ("statutory_provisions", "allegations", "documents_requested"):
            new[k] = [x.strip() for x in f.pop(k).splitlines() if x.strip()]
        new.update({k: (v.strip() or None) for k, v in f.items()})
        bad = []
        for k, v in amt.items():
            if v.strip():
                try:
                    new[k] = float(parse_money(v))
                except ValueError:
                    bad.append(k)
            else:
                new[k] = None
        if new.get("financial_year") and parse_fy(new["financial_year"]) is None:
            st.error("Financial year format not recognised – use e.g. 2023-24.")
        elif bad:
            st.error("Invalid amount(s): " + ", ".join(bad))
        else:
            if new.get("financial_year"):
                new["financial_year"] = fy_label(parse_fy(new["financial_year"]))
            st.session_state.notice = new
            st.session_state.notice_verified = True
            st.success("Notice particulars saved as user-verified.")
            st.rerun()

    ai = st.session_state.last_ai_analysis
    if ai and ai.get("issues"):
        st.subheader("🤖 Issues identified by AI (P04)")
        for k, iss in enumerate(ai["issues"], 1):
            if not isinstance(iss, dict):
                continue
            with st.expander(f"Issue {k}: {iss.get('title', '')}"):
                st.write(f"**Allegation:** {iss.get('allegation', '')}")
                if iss.get("amount") is not None:
                    st.write(f"**Amount stated:** {iss.get('amount')}")
                st.write(f"**Provision:** {iss.get('provision') or 'Not stated'}")
                if iss.get("documents_needed"):
                    st.write("**Documents likely needed:** " + "; ".join(map(str, iss["documents_needed"])))
                if iss.get("points_for_examination"):
                    st.write("**Points for professional examination:** " +
                             "; ".join(map(str, iss["points_for_examination"])))
        if ai.get("summary"):
            st.info(f"AI summary: {ai['summary']}")
    fy_n = parse_fy(st.session_state.notice.get("financial_year"))
    if fy_n:
        st.markdown(f'<div class="srcbox">📌 {proceedings_regime(fy_n)}<br/>📌 {itc_regime(fy_n)}</div>',
                    unsafe_allow_html=True)


# ================================================================== RECONCILIATION
elif page == PAGES[2]:
    hero("🧮 GST Reconciliation Engine", "Deterministic Python Decimal engine – AI never calculates the figures")
    c1, c2, c3 = st.columns([3, 1.4, 1.4])
    with c1:
        up = st.file_uploader("Upload reconciliation input (standard CSV or Excel)", type=["csv", "xlsx"])
    with c2:
        fy_in = st.text_input("Financial year", value=fy_current or "")
    with c3:
        st.write("")
        st.write("")
        use_sample = st.button("📎 Use bundled synthetic data")
    tmpl = pd.DataFrame(columns=list(ALL_COLUMNS)).to_csv(index=False).encode()
    st.download_button("⬇️ Download blank CSV template", tmpl, "reconciliation_template.csv", "text/csv")
    with st.expander("ℹ️ Input format"):
        st.markdown(
            "- **category**: `OUTWARD` or `ITC`\n"
            "- **line_type** – reported figures: `GSTR1`, `GSTR3B` (outward); `GSTR3B_ITC`, `GSTR2B` or `GSTR2A` (ITC)\n"
            "- **line_type** – adjustments: `AMENDMENT`, `CREDIT_NOTE`, `TIMING`, `REVERSAL`, `RECLAIM`, `OTHER`\n"
            "- **igst / cgst / sgst / cess**: amounts in ₹ (Indian format such as 1,50,000 accepted)\n"
            "- Adjustments are positive amounts explaining the difference. They are counted only when "
            "`evidence_ref` is filled **and** `evidence_status` = `VERIFIED` (else shown as *claimed but not counted*).")
    if up is not None or use_sample:
        if fy_in and parse_fy(fy_in) is None:
            st.error("Financial year format not recognised – use e.g. 2023-24.")
        else:
            with st.spinner("Reconciling…"):
                src = up if up is not None else SAMPLE_CSV
                st.session_state.recon = reconcile_source(src, fy_in or None)
                st.session_state.recon_source = (f"Uploaded file: {up.name}" if up is not None
                                                 else "Bundled synthetic data (Sample_Inputs/sample.csv)")
                st.session_state.is_demo = up is None
                st.session_state.recon_explain = ""
            recon = st.session_state.recon

    if recon is None:
        st.info("Upload a file or use the bundled synthetic data.")
    else:
        st.caption(f"Source: {st.session_state.recon_source} · FY {recon.financial_year or 'not specified'}")
        cnt = recon.issue_counts()
        if recon.categories:
            st.subheader("Summary")
            rows = [[r[0], r[1], r[2], r[3]] for r in recon.summary_rows()]
            stretch(st.dataframe, money_df(rows, ["Particulars", "Outward liability", "ITC", "Total"]), hide_index=True)
            c1, c2, c3 = st.columns(3)
            with c1:
                card("Reconciliation percentage", f"{recon.reconciled_pct}%" if recon.reconciled_pct is not None
                     else "N/A (no adverse discrepancy)", "green")
            with c2:
                card("Unresolved percentage", f"{recon.unresolved_pct}%" if recon.unresolved_pct is not None
                     else "N/A", "red" if recon.total_unresolved > 0 else "green")
            with c3:
                card("Validation flags", f"{cnt['ERROR']} errors · {cnt['WARNING']} warnings · {cnt['INFO']} info",
                     "red" if cnt["ERROR"] else "amber")
            tabs = st.tabs([c.label for c in recon.categories.values()])
            for tab, c in zip(tabs, recon.categories.values()):
                with tab:
                    hw = pd.DataFrame({
                        "Head": [h.upper() for h in HEADS] + ["TOTAL"],
                        f"{c.source_a}": [fmt_inr(c.reported_a[h]) for h in HEADS] + [fmt_inr(sum(c.reported_a.values()))],
                        f"{c.source_b}": [fmt_inr(c.reported_b[h]) for h in HEADS] + [fmt_inr(sum(c.reported_b.values()))],
                        "Difference (A − B)": [fmt_inr(c.signed_difference[h]) for h in HEADS] +
                                              [fmt_inr(sum(c.signed_difference.values()))],
                        "Verified adjustments": [fmt_inr(c.valid_adjustments_by_head[h]) for h in HEADS] +
                                                [fmt_inr(c.valid_adjustments)],
                        "Unresolved": [fmt_inr(c.unresolved_by_head[h]) for h in HEADS] + [fmt_inr(c.unresolved)],
                    })
                    stretch(st.dataframe, hw, hide_index=True)
                    if c.note:
                        st.info(c.note)
        else:
            st.error("No category could be reconciled – see validation flags below.")

        st.subheader("Line items")
        items = pd.DataFrame([it.as_dict() for it in recon.items]) if recon.items else pd.DataFrame()
        if not items.empty:
            for h in list(HEADS) + ["total"]:
                items[h] = items[h].apply(fmt_inr)
            stretch(st.dataframe, items.drop(columns=["row_no"]), hide_index=True)

        st.subheader("Validation flags")
        if not recon.issues:
            st.success("No validation issues.")
        for iss in recon.issues:
            msg = f"**{iss.code}** {('· ' + iss.record_id) if iss.record_id else ''} — {iss.message}"
            (st.error if iss.severity == "ERROR" else st.warning if iss.severity == "WARNING" else st.info)(msg)

        st.subheader("🤖 AI explanation of results (P05)")
        st.caption("Gemini only explains the figures computed above; it is instructed not to alter them.")
        if ai_ready(show=True) and recon.categories:
            ai_disclosure()
            if st.button("Explain with Gemini AI", type="primary"):
                with st.spinner("Gemini is preparing the explanation…"):
                    res = ai_explain_reconciliation(client(), recon)
                st.session_state.recon_explain = res.text if res.ok else ""
                if not res.ok:
                    st.error(res.message)
        if st.session_state.recon_explain:
            ai_box("AI-generated explanation – verify before use", st.session_state.recon_explain)


# ================================================================== LEGAL RAG
elif page == PAGES[3]:
    hero("⚖️ GST Legal Research (RAG)", "Local TF-IDF retrieval over a curated knowledge base → source-grounded Gemini answer")
    rtv = retriever()
    st.caption(f"Knowledge base: {len(rtv.entries)} curated entries · Retrieval method: {rtv.method} · "
               "Summaries are preliminary research notes, not verbatim statutory extracts.")
    quick = ["Excess ITC in GSTR-3B compared to GSTR-2B", "GSTR-1 liability higher than GSTR-3B",
             "Time limit to reply to ASMT-10 scrutiny notice", "Which section applies for demand: 73, 74 or 74A?",
             "Interest on wrongly availed ITC", "Appeal against order and pre-deposit"]
    qc = st.columns(3)
    for k, q in enumerate(quick):
        if qc[k % 3].button(q, key=f"q{k}"):
            st.session_state.legal_query = q
    c1, c2 = st.columns([4, 1])
    with c1:
        query = st.text_input("Your GST legal query", value=st.session_state.legal_query)
    with c2:
        fy_q = st.text_input("Financial year", value=fy_current or "")
    use_ai = st.toggle("Use Gemini to draft a grounded answer", value=ai_ready(show=False),
                       disabled=not ai_ready(show=False))
    if use_ai:
        ai_disclosure()
    if st.button("🔍 Research", type="primary") and query.strip():
        if fy_q and parse_fy(fy_q) is None:
            st.error("Financial year format not recognised – use e.g. 2023-24.")
        else:
            with st.spinner("Retrieving statutory material…"):
                st.session_state.legal = legal_research(client(), rtv, query, fy_q or None, use_ai=use_ai)
                st.session_state.legal_query = query
    res = st.session_state.legal
    if res:
        if res.get("error"):
            st.warning(f"AI unavailable ({res['error']}) – showing offline retrieval result.")
        st.markdown(f"**Answer source:** {res['source']}")
        if res["source"].startswith("AI"):
            ai_box("AI answer – grounded on the sources listed below", res["answer"])
        else:
            ai_box("Offline retrieval result", "```text\n" + res["answer"] + "\n```")
        st.subheader("Retrieved statutory references")
        for k, h in enumerate(res["hits"], 1):
            e = h.entry
            with st.expander(f"[S{k}] {e['reference']} — {e['title']}  (relevance {h.score:.2f})"):
                st.write(e["summary"])
                st.caption(f"Applicable from FY {fy_label(e.get('applicable_from_fy'))}"
                           f"{' to FY ' + fy_label(e['applicable_to_fy']) if e.get('applicable_to_fy') else ' onwards'}"
                           f" · {e.get('effective_info', '')}")
                st.caption(f"🔎 Verification status: **{e['verification_status']}** · Official source: {e['source_url']}")
        if res["excluded"]:
            st.info("Excluded as not applicable to the selected FY: " +
                    "; ".join(x["reference"] for x in res["excluded"]))
        if not res["hits"]:
            st.warning("No relevant entry found in the local knowledge base – further legal verification required.")


# ================================================================== REPLY GENERATOR
elif page == PAGES[4]:
    hero("✍️ AI GST Reply Generator", "Issue-wise draft built from verified facts, engine figures and retrieved law")
    if not st.session_state.notice_verified:
        st.warning("Notice particulars have not been marked as user-verified (📄 AI Notice Analyzer → Save). "
                   "You may still draft, but verify the particulars first for a reliable reply.")
    if recon is None or not recon.categories:
        st.warning("No reconciliation results – the reply will contain placeholders for figures.")
    st.session_state.explanations = st.text_area(
        "Your explanations / instructions for the reply (facts approved by you)",
        value=st.session_state.explanations, height=120,
        placeholder="e.g. The difference arises because credit notes for March were reported in April GSTR-1 …")
    c1, c2 = st.columns(2)
    with c1:
        admit = st.checkbox("I authorise the draft to admit liability for specific amounts", value=False)
        if admit:
            st.warning("Admission authorised – ensure your explanations state exactly which amount is admitted.")
    with c2:
        prepared_by = st.text_input("Prepared by (for signature block)", "[CHARTERED ACCOUNTANT]")
    rtv = retriever()
    query = " ".join((notice.get("allegations") or [])[:4]) or "GSTR-1 GSTR-3B ITC GSTR-2B scrutiny reply"
    hits, _ = rtv.search(query + " " + (notice.get("notice_type") or ""), notice.get("financial_year"), top_k=5)

    b1, b2 = st.columns(2)
    with b1:
        ready = ai_ready(show=False)
        if st.button("🤖 Generate AI draft reply (Gemini)", type="primary", disabled=not ready):
            with st.spinner("Gemini is drafting the reply…"):
                res = ai_reply(client(), notice, recon, st.session_state.explanations, hits, admit,
                               st.session_state.mask)
            if res.ok:
                st.session_state.draft_editor = res.text
                st.session_state.draft_version += 1
                st.session_state.reply_source = f"{AI_LABEL} – model {res.model}"
                st.session_state.ai_findings = ""
                st.rerun()
            else:
                st.error(f"AI drafting failed: {res.message} Use the offline template instead.")
        if not ready:
            ai_ready(show=True)
        else:
            ai_disclosure()
    with b2:
        if st.button("📝 Generate offline template draft (no AI)"):
            st.session_state.draft_editor = offline_reply(notice, recon, st.session_state.explanations, hits,
                                                          {"prepared_by": prepared_by})
            st.session_state.reply_source = TEMPLATE_LABEL
            st.session_state.draft_version += 1
            st.session_state.ai_findings = ""
            st.rerun()

    if st.session_state.draft_editor:
        st.markdown(f"**Draft type:** {st.session_state.reply_source}")
        st.session_state.draft_editor = st.text_area(
            "Review and edit the draft (your edits are kept)", value=st.session_state.draft_editor,
            key=f"draft_widget_{st.session_state.draft_version}", height=520)
        st.subheader("🔍 Output verification")
        checks = deterministic_checks(st.session_state.draft_editor, recon, notice)
        if checks:
            for c in checks:
                st.warning(c)
        else:
            st.success("Deterministic checks passed: disclaimer present, amounts traceable to the engine, "
                       "unresolved amount mentioned, no risky phrases detected.")
        if ai_ready(show=False):
            if st.button("🤖 AI verification of draft (P09)"):
                with st.spinner("Gemini is reviewing the draft…"):
                    r = ai_verify_draft(client(), st.session_state.draft_editor, notice, recon, hits)
                st.session_state.ai_findings = r.text if r.ok else f"AI verification failed: {r.message}"
        if st.session_state.ai_findings:
            ai_box("AI verification findings", st.session_state.ai_findings)
        st.caption("Replies are never submitted to the GST portal by this application.")


# ================================================================== REPORTS
elif page == PAGES[5]:
    hero("📥 Reports & Export", "Editable Word reply · Excel reconciliation · Professional PDF report")
    st.session_state.observations = st.text_area("Professional observations (included in the PDF report)",
                                                 value=st.session_state.observations, height=100)
    findings = []
    if recon:
        findings += [f"{i.severity}: {i.message}" for i in recon.issues]
    if st.session_state.draft_editor:
        findings += ["Draft check: " + c for c in deterministic_checks(st.session_state.draft_editor, recon, notice)]
    legal_refs = [h.entry for h in st.session_state.legal["hits"]] if st.session_state.legal else []
    if not legal_refs:
        q = " ".join((notice.get("allegations") or [])[:4]) or "GSTR-1 GSTR-3B ITC scrutiny"
        legal_refs = [h.entry for h in retriever().search(q, notice.get("financial_year"), top_k=4)[0]]
    safe_name = (notice.get("taxpayer_name") or "case").replace(" ", "_")[:40]

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("#### 📊 Excel reconciliation")
        if recon and recon.items:
            stretch(st.download_button, "⬇️ Download Excel report", build_xlsx(recon, notice),
                    f"{safe_name}_reconciliation.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        else:
            st.info("Run the reconciliation first.")
    with c2:
        st.markdown("#### 📄 PDF analysis report")
        stretch(st.download_button, "⬇️ Download PDF report",
                build_pdf(notice, recon, findings, legal_refs, st.session_state.observations,
                          f"{notice.get('taxpayer_name') or 'Case'} – {notice.get('notice_type') or 'GST notice'} – "
                          f"FY {fy_current or 'N/A'}"),
                f"{safe_name}_analysis_report.pdf", "application/pdf")
    with c3:
        st.markdown("#### 📝 Word draft reply")
        if not st.session_state.draft_editor:
            st.info("Generate a draft in ✍️ AI Reply Generator first.")
        else:
            reviewed = st.checkbox("I confirm that I have professionally reviewed this draft and take "
                                   "responsibility for its contents.")
            st.caption("This confirmation is an educational workflow control; it does not by itself establish "
                       "correctness.")
            if reviewed:
                stretch(st.download_button, "⬇️ Download Word reply (.docx)",
                        build_docx(st.session_state.draft_editor, notice, recon, st.session_state.reply_source),
                        f"{safe_name}_draft_reply.docx",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            else:
                st.warning("Final draft export is locked until review is confirmed.")
    st.markdown(f'<div class="disclaimer">⚠️ {DRAFT_DISCLAIMER}</div>', unsafe_allow_html=True)


# ================================================================== SETTINGS
elif page == PAGES[6]:
    hero("⚙️ Gemini API Settings", "Genuine Generative AI via Google Gemini – with safe offline fallbacks")
    st.markdown(f"**How to get a key:** {API_KEY_HELP}")
    if "api_key_input" not in st.session_state:
        st.session_state.api_key_input = st.session_state.api_key

    def _clear_key():
        st.session_state.api_key = ""
        st.session_state.api_key_input = ""
        st.session_state.ai_status = "Not tested"

    kw = dict(type="password", key="api_key_input",
              help="Kept in memory for this browser session only. Never written to disk. Press Enter after "
                   "pasting or clearing.")
    try:  # stop the browser's password manager from re-filling the key
        key = st.text_input("Gemini API key", autocomplete="new-password", **kw)
    except TypeError:
        key = st.text_input("Gemini API key", **kw)
    st.button("🗑️ Clear key – switch to offline mode", on_click=_clear_key)
    opts = MODEL_CHOICES + ["Custom…"]
    model = st.selectbox("Model identifier", opts,
                         index=opts.index(st.session_state.model) if st.session_state.model in MODEL_CHOICES
                         else len(opts) - 1,
                         help="Recommended: gemini-3.5-flash-lite (tested). gemini-3.8-flash may be busy at peak times. "
                              "gemini-2.5 models work only for accounts that used them before.")
    if model == "Custom…":
        model = st.text_input("Custom model identifier", value=st.session_state.model)
    new_key, new_model = key.strip(), (model or DEFAULT_MODEL).strip()
    if (new_key, new_model) != (st.session_state.api_key, st.session_state.model):
        # key or model changed: update the sidebar status immediately
        st.session_state.api_key, st.session_state.model = new_key, new_model
        st.session_state.ai_status = "Not tested"
        st.rerun()
    st.session_state.mask = st.toggle("Mask identifiers (GSTIN, PAN, e-mail, phone, taxpayer name) before sending to AI",
                                      value=st.session_state.mask)
    st.session_state.consent = st.checkbox(
        "I confirm that the information I send to Gemini is synthetic / de-identified, or that I hold the client's "
        "authorisation to process it with an external AI service (ICAI Code of Ethics – confidentiality; "
        "CA Act 1949, Second Schedule Part I Clause (1)).", value=st.session_state.consent)
    if st.button("🔌 Test connection", type="primary"):
        with st.spinner("Contacting Gemini…"):
            r = client().test_connection()
        if r.ok:
            st.session_state.ai_status = f"🟢 OK ({r.model})"
            st.success(f"Connected. Model {r.model} replied: {r.text[:60]}")
        else:
            st.session_state.ai_status = f"🔴 {r.error_code}"
            st.error(r.message)
    st.caption("Alternatively set the environment variable GEMINI_API_KEY before launching. "
               "Do not record the key on screen when making the demonstration video.")


# ================================================================== ETHICS / ABOUT
else:
    hero("🛡️ Ethics, Limitations & About", "Responsible AI in Chartered Accountancy practice")
    st.markdown("""
#### Safeguards implemented
1. Synthetic data for the ICAI demonstration (fictional taxpayer, dummy GSTIN format).
2. No API key stored in code, files or the submission package (memory-only password field).
3. Clear disclosure before every AI request; explicit confirmation of authority to process externally.
4. Data minimisation – identifiers masked locally before sending to Gemini and restored locally.
5. Uploaded document text is wrapped as *untrusted data*; the AI is instructed never to follow instructions inside it.
6. Spreadsheet formula-injection protection on all exported text cells.
7. Deterministic Decimal engine for all figures; AI never calculates; drafts are checked for untraceable amounts.
8. Unsupported adjustments are never silently counted; unresolved differences are never presented as explained or as automatic liability.
9. No automatic admission of liability, no guaranteed outcomes, no automatic filing on the GST portal.
10. Mandatory professional review confirmation before final draft export; mandatory draft disclaimer.
11. No claim of ICAI approval or endorsement.

#### Professional framework considered
The Chartered Accountants Act, 1949 – Second Schedule, Part I, Clause (1) (disclosure of client information); ICAI Code of
Ethics – integrity, objectivity, professional competence and due care, confidentiality, professional behaviour; and applicable
data-protection requirements (including the Digital Personal Data Protection Act, 2023, to the extent in force).

#### Limitations of this version
- Text-based PDFs only; no built-in OCR for scanned notices (manual text entry available).
- Legal knowledge base is a curated set of research summaries – not verbatim statutory text, not exhaustive, no case law.
- Reconciliation uses a standard CSV/Excel format; no direct GST portal (GSTR-1/3B/2B JSON) import.
- No automatic limitation, interest or penalty computation.
- AI output quality depends on the Gemini model and may contain errors – professional verification is mandatory.
- Single-user local application; no multi-client database or authentication.
""")
    st.markdown("#### Prompt library")
    for p in P.PROMPTS:
        with st.expander(f"{p['id']} – {p['title']}  [{p['status']}]"):
            st.caption(p["used_in"])
            st.code(p["text"], language="text")
    st.markdown("#### ICAI Capstone submission (AICA Level 2 reference document Ver 7.0)")
    st.markdown("- Individual project, 30 marks (pass 15), submit within **10 days of batch completion**.\n"
                "- Upload the project folder to GitHub (fork → upload folder → pull request) and submit the video "
                "link through the ICAI Google Form. See `Documentation/ICAI_Submission_Guide.md`.")
    st.caption(f"{APP_NAME} v{APP_VERSION} · AICA Level 2 – Batch 113 · Developed by CA Sumit Notani · "
               "Educational prototype – not approved or endorsed by ICAI.")
