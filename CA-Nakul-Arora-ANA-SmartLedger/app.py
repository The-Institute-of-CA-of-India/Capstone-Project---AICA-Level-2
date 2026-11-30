"""ANA SmartLedger - AI-Powered Ledger Scrutiny & Financial Exception Reporting.

Developed by Arora Nakul & Associates (aroranakul.com).
Run with:  streamlit run app.py
"""
from __future__ import annotations

import html
from datetime import date, datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

from modules.ai_engine import (PROVIDER_LABELS, PROVIDER_OFFLINE, PROVIDERS, AIServiceError, generate_ai_analysis,
                               generate_offline_observations, get_api_key,
                               get_model_name)
from modules.config import (APP_NAME, APP_TAGLINE, APP_VERSION, CANONICAL_COLUMNS, CATEGORIES,
                            DEFAULT_PERSONAL_KEYWORDS, FIRM_NAME, FIRM_URL, GOLD, INK_MUTED, NAVY,
                            REVIEW_STATUSES, RISK_COLOURS, ScrutinyConfig, current_fy_defaults)
from modules.data_loader import LedgerLoadError, apply_mapping, read_ledger_file, suggest_mapping
from modules.demo_data import DEMO_ENTITY, PERIOD as DEMO_PERIOD, generate_demo_ledger
from modules.exception_engine import run_scrutiny, summarise
from modules.privacy import build_ai_payload
from modules.report_excel import build_excel_report
from modules.report_pdf import build_pdf_report
from modules.report_common import DISCLAIMER
from modules.utils import format_inr, format_inr_short
from modules.validator import validate_ledger

load_dotenv()  # reads GEMINI_API_KEY from a local .env file if present (never committed)

st.set_page_config(page_title=f"{APP_NAME} | {FIRM_NAME}", page_icon="📒", layout="wide",
                   initial_sidebar_state="expanded")

NOT_MAPPED = "— Not mapped —"
STAGES = ["Upload", "Validate", "Analyse", "AI Review", "Export"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# --------------------------------------------------------------------------- styling
st.markdown(f"""
<style>
  .block-container {{ padding-top: 1.2rem; padding-bottom: 3rem; max-width: 1400px; }}
  .ana-header {{ background: linear-gradient(120deg, {NAVY} 0%, #1C3559 100%); border-radius: 14px;
     padding: 22px 30px; color: #fff; display:flex; justify-content:space-between; align-items:center;
     border-bottom: 3px solid {GOLD}; margin-bottom: 18px; }}
  .ana-header h1 {{ color:#fff; font-size: 1.9rem; margin:0; font-weight:700; letter-spacing:.3px; padding:0; }}
  .ana-header .tag {{ color:#D9DEE7; font-size:.95rem; margin-top:4px; }}
  .ana-header .firm {{ text-align:right; font-size:.85rem; color:#D9DEE7; }}
  .ana-header .firm b {{ color:{GOLD}; font-size:1rem; letter-spacing:.5px; }}
  .stepper {{ display:flex; gap:10px; margin: 4px 0 18px 0; }}
  .step {{ flex:1; background:#fff; border:1px solid #E5E7EB; border-radius:10px; padding:10px 14px;
     display:flex; align-items:center; gap:10px; font-size:.9rem; color:{INK_MUTED}; }}
  .step .dot {{ width:26px; height:26px; border-radius:50%; display:flex; align-items:center; justify-content:center;
     font-weight:700; font-size:.8rem; background:#EEF0F3; color:{INK_MUTED}; flex-shrink:0; }}
  .step.done {{ border-color:{GOLD}; color:{NAVY}; }}
  .step.done .dot {{ background:{NAVY}; color:#fff; }}
  .step.active {{ border-color:{NAVY}; color:{NAVY}; box-shadow:0 0 0 2px rgba(11,31,58,.08); }}
  .step.active .dot {{ background:{GOLD}; color:#fff; }}
  .step small {{ display:block; font-size:.72rem; color:{INK_MUTED}; }}
  .kpi {{ background:#fff; border:1px solid #E5E7EB; border-top:3px solid {NAVY}; border-radius:12px;
     padding:14px 16px; min-height:118px; }}
  .kpi.gold {{ border-top-color:{GOLD}; }}
  .kpi.risk {{ border-top-color:{RISK_COLOURS['High']}; }}
  .kpi .label {{ font-size:.75rem; text-transform:uppercase; letter-spacing:.6px; color:{INK_MUTED}; }}
  .kpi .value {{ font-size:1.6rem; font-weight:700; color:{NAVY}; margin-top:4px; line-height:1.2; }}
  .kpi .sub {{ font-size:.75rem; color:{INK_MUTED}; margin-top:2px; }}
  .badge {{ display:inline-block; padding:4px 12px; border-radius:999px; font-size:.8rem; font-weight:600; }}
  .badge.ai {{ background:#E6ECF5; color:{NAVY}; border:1px solid {NAVY}; }}
  .badge.offline {{ background:#FBF1DE; color:#7A5410; border:1px solid {GOLD}; }}
  .badge.det {{ background:#EEF0F3; color:#374151; border:1px solid #CBD2DB; }}
  .panel {{ background:#fff; border:1px solid #E5E7EB; border-radius:12px; padding:16px 20px; margin-bottom:12px; }}
  .panel h4 {{ color:{NAVY}; margin:0 0 6px 0; font-size:1rem; }}
  .section-title {{ color:{NAVY}; font-weight:700; font-size:1.1rem; margin: 14px 0 6px 0;
     border-left:4px solid {GOLD}; padding-left:10px; }}
  .disclaimer {{ font-size:.78rem; color:{INK_MUTED}; border-top:1px solid #E5E7EB; padding-top:10px; margin-top:28px; }}
  .stTabs [data-baseweb="tab-list"] {{ gap: 6px; }}
  .stTabs [data-baseweb="tab"] {{ background:#fff; border:1px solid #E5E7EB; border-radius:8px 8px 0 0;
     padding: 8px 18px; font-weight:600; }}
  .stTabs [aria-selected="true"] {{ background:{NAVY}; color:#fff !important; }}
  .stTabs [aria-selected="true"] p {{ color:#fff !important; }}
  section[data-testid="stSidebar"] {{ background:#fff; border-right:1px solid #E5E7EB; }}
  div.stButton > button[kind="primary"], div.stDownloadButton > button[kind="primary"] {{
     background:{NAVY}; border-color:{NAVY}; color:#fff; }}
  div.stButton > button[kind="primary"]:disabled {{ background:#E5E7EB; border-color:#D1D5DB; color:#6B7280; }}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------------------------------- state helpers
def ss():
    return st.session_state


def reset_downstream(from_stage: str = "validate"):
    keys = {"validate": ["validation", "findings_key", "findings", "reviews", "ai_result", "ai_masker",
                         "excel_bytes", "pdf_bytes", "exported"],
            "ai": ["ai_result", "ai_masker", "excel_bytes", "pdf_bytes"]}[from_stage]
    for k in keys:
        ss().pop(k, None)


def clear_session():
    for k in list(ss().keys()):
        del ss()[k]


def load_demo():
    ledger, _ = generate_demo_ledger()
    ss()["raw_df"] = ledger
    ss()["file_name"] = "Built-in synthetic demo ledger (demo_ledger.csv)"
    ss()["file_sig"] = "demo"
    ss()["entity"] = DEMO_ENTITY
    ss()["period_start"], ss()["period_end"] = DEMO_PERIOD
    reset_downstream()
    mapping = suggest_mapping(list(ledger.columns))
    ss()["mapping"] = mapping
    ss()["validation"] = validate_ledger(apply_mapping(ledger, mapping), mapping)


# --------------------------------------------------------------------------- sidebar
def sidebar() -> tuple[ScrutinyConfig, str | None]:
    with st.sidebar:
        st.markdown(f"### ⚙️ Engagement settings")
        fy_start, fy_end = current_fy_defaults()
        ss().setdefault("entity", "Client entity")
        ss().setdefault("period_start", fy_start)
        ss().setdefault("period_end", fy_end)
        st.text_input("Entity / client name (kept local)", key="entity")
        st.text_input("Reviewer name (printed on reports)", key="reviewer")
        c1, c2 = st.columns(2)
        c1.date_input("Period from", key="period_start", format="DD/MM/YYYY")
        c2.date_input("Period to", key="period_end", format="DD/MM/YYYY")

        st.markdown("#### Thresholds")
        materiality = st.number_input("Materiality (INR)", 0.0, value=100_000.0, step=10_000.0,
                                      help="Findings at/above this amount are escalated one risk level.")
        round_threshold = st.number_input("Round-number minimum (INR)", 0.0, value=50_000.0, step=5_000.0)
        round_base = st.selectbox("Round-number base (INR)", [1_000.0, 5_000.0, 10_000.0, 50_000.0, 100_000.0],
                                  index=2, format_func=lambda x: format_inr(x, 0))
        large_mult = st.slider("Large transaction: x ledger median", 2.0, 20.0, 5.0, 0.5)
        large_min = st.number_input("Large transaction: minimum amount (INR)", 0.0, value=10_000.0, step=5_000.0)
        weekend = st.multiselect("Weekend / non-working days", WEEKDAYS, default=["Saturday", "Sunday"])
        keywords = st.text_area("Personal-expense keywords (comma separated)",
                                ", ".join(DEFAULT_PERSONAL_KEYWORDS), height=110)
        checks = st.multiselect("Checks enabled", list(CATEGORIES), default=list(CATEGORIES),
                                format_func=lambda c: CATEGORIES[c]["label"])

        st.markdown("#### AI settings")
        provider = st.selectbox("AI provider", PROVIDERS, key="ai_provider",
                                help="Gemini or OpenAI interpret the masked exception register. Offline Mode sends "
                                     "nothing and produces template text labelled NOT AI-generated.")
        session_key = env_key = None
        if provider != PROVIDER_OFFLINE:
            var = "OPENAI_API_KEY" if provider == "OpenAI" else "GEMINI_API_KEY"
            env_key = get_api_key(provider)
            if env_key:
                st.success(f"{provider} API key loaded from environment.", icon="🔐")
            else:
                session_key = st.text_input(f"{provider} API key (session only, not stored)", type="password",
                                            key=f"session_key_{provider}",
                                            help=f"Preferably set {var} in a .env file.") or None
                if not session_key:
                    st.info(f"No {provider} API key - offline observations remain available.", icon="ℹ️")
            model_var = "OPENAI_MODEL" if provider == "OpenAI" else "GEMINI_MODEL"
            st.caption(f"Model: `{get_model_name(provider)}` (set {model_var} to change)")
        else:
            st.info("Offline Mode - no data is sent to any AI service.", icon="📴")

        st.markdown("#### Data privacy")
        st.caption("Uploaded data is held only in this browser session's memory and is never written to disk.")
        if st.button("🗑️ Clear all session data", use_container_width=True):
            clear_session()
            st.rerun()
        st.caption(f"{APP_NAME} v{APP_VERSION} · {FIRM_URL}")

    cfg = ScrutinyConfig(
        period_start=ss()["period_start"], period_end=ss()["period_end"], materiality=materiality,
        round_threshold=round_threshold, round_base=round_base, large_multiplier=large_mult,
        large_min_amount=large_min, weekend_days=tuple(WEEKDAYS.index(d) for d in weekend),
        personal_keywords=tuple(k.strip() for k in keywords.split(",") if k.strip()),
        enabled_checks=tuple(c for c in CATEGORIES if c in checks),
    )
    return cfg, (env_key or session_key)


# --------------------------------------------------------------------------- header & stepper
def header():
    st.markdown(f"""
    <div class="ana-header">
      <div><h1>{APP_NAME}</h1><div class="tag">AI-Powered Ledger Scrutiny &nbsp;·&nbsp; Financial Exception Reporting</div></div>
      <div class="firm"><b>{FIRM_URL}</b><br>{FIRM_NAME}</div>
    </div>""", unsafe_allow_html=True)


def stepper():
    v = ss().get("validation")
    done = [
        "raw_df" in ss(),
        bool(v and v.is_valid),
        ss().get("findings") is not None,
        ss().get("ai_result") is not None,
        bool(ss().get("exported")),
    ]
    subs = ["Ledger loaded", "Data validated", "Exceptions detected", "Interpretation reviewed", "Reports exported"]
    active = next((i for i, d in enumerate(done) if not d), None)
    html = '<div class="stepper">'
    for i, name in enumerate(STAGES):
        cls = "done" if done[i] else ("active" if i == active else "")
        mark = "✓" if done[i] else str(i + 1)
        status = subs[i] if done[i] else ("Next step" if i == active else "Pending")
        html += f'<div class="step {cls}"><div class="dot">{mark}</div><div>{name}<small>{status}</small></div></div>'
    st.markdown(html + "</div>", unsafe_allow_html=True)


def kpi(col, label, value, sub="", kind=""):
    col.markdown(f'<div class="kpi {kind}"><div class="label">{label}</div><div class="value">{value}</div>'
                  f'<div class="sub">{sub}</div></div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- stage 1: upload
def tab_upload():
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown('<div class="section-title">Upload ledger</div>', unsafe_allow_html=True)
        st.caption("Excel (.xlsx) or CSV with: date, voucher no., ledger, party, narration, debit, credit. "
                   "Column names can differ - map them below.")
        up = st.file_uploader("Ledger file", type=["xlsx", "xls", "csv"], label_visibility="collapsed")
        if up is not None:
            sig = f"{up.name}:{up.size}"
            if ss().get("file_sig") != sig:
                try:
                    ss()["raw_df"] = read_ledger_file(up.getvalue(), up.name)
                    ss()["file_name"], ss()["file_sig"] = up.name, sig
                    ss()["mapping"] = suggest_mapping(list(ss()["raw_df"].columns))
                    reset_downstream()
                except LedgerLoadError as exc:
                    st.error(str(exc))
                    return
    with right:
        st.markdown('<div class="section-title">Demonstration data</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="panel"><h4>{DEMO_ENTITY}</h4>~500 synthetic transactions for FY 2025-26 with '
                    'deliberately planted exceptions in every category. No real names, PAN, GSTIN or bank details.'
                    '</div>', unsafe_allow_html=True)
        st.button("📂 Load demonstration data", type="primary", use_container_width=True, on_click=load_demo)

    if "raw_df" not in ss():
        return
    raw = ss()["raw_df"]
    st.markdown(f'<div class="section-title">Preview - {ss()["file_name"]} ({len(raw):,} rows)</div>',
                unsafe_allow_html=True)
    st.dataframe(raw.head(8), use_container_width=True, hide_index=True)

    st.markdown('<div class="section-title">Column mapping</div>', unsafe_allow_html=True)
    options = [NOT_MAPPED] + list(raw.columns)
    mapping = dict(ss().get("mapping", {}))
    cols = st.columns(len(CANONICAL_COLUMNS))
    for col, (key, (label, required)) in zip(cols, CANONICAL_COLUMNS.items()):
        current = mapping.get(key)
        choice = col.selectbox(f"{label}{' *' if required else ''}", options,
                               index=options.index(current) if current in options else 0, key=f"map_{key}")
        mapping[key] = None if choice == NOT_MAPPED else choice
    st.caption("* required. Unmapped optional fields disable the related checks.")
    if st.button("✔ Confirm mapping & validate", type="primary"):
        ss()["mapping"] = mapping
        reset_downstream()
        ss()["validation"] = validate_ledger(apply_mapping(raw, mapping), mapping)
        st.success("Validation complete - open the **② Validate** tab.")


# --------------------------------------------------------------------------- stage 2: validate
def tab_validate():
    v = ss().get("validation")
    if v is None:
        st.info("Upload a ledger or load the demonstration data, then confirm the column mapping.")
        return
    if not v.is_valid:
        st.error("Validation failed - the ledger cannot be analysed.")
        for e in v.errors:
            st.markdown(f"- ❌ {e}")
        for w in v.warnings:
            st.markdown(f"- ⚠️ {w}")
        return
    st.success("Ledger validated successfully - proceed to **③ Analyse**.", icon="✅")
    i = v.info
    c = st.columns(6)
    kpi(c[0], "Rows received", f"{i['rows_received']:,}")
    kpi(c[1], "Rows analysed", f"{i['rows_valid']:,}", kind="gold")
    kpi(c[2], "Rows excluded", f"{i['rows_excluded']:,}")
    kpi(c[3], "Date range", f"{i['date_min']:%d %b %y}", f"to {i['date_max']:%d %b %Y}")
    kpi(c[4], "Ledgers", f"{i['ledgers']:,}")
    kpi(c[5], "Parties", f"{i['parties']:,}")
    st.write("")
    c1, c2 = st.columns(2)
    c1.metric("Total debit (INR)", format_inr(i["total_debit"]))
    c2.metric("Total credit (INR)", format_inr(i["total_credit"]))
    if v.warnings:
        st.markdown('<div class="section-title">Validation notes</div>', unsafe_allow_html=True)
        for w in v.warnings:
            st.warning(w, icon="⚠️")
    st.markdown('<div class="section-title">Cleaned data (first 15 rows)</div>', unsafe_allow_html=True)
    show = v.clean_df.drop(columns=["row_id"]).head(15).copy()
    show["date"] = show["date"].dt.strftime("%d-%m-%Y")
    st.dataframe(show, use_container_width=True, hide_index=True)


# --------------------------------------------------------------------------- stage 3: analyse
def compute_findings(cfg: ScrutinyConfig):
    v = ss().get("validation")
    if not (v and v.is_valid):
        ss()["findings"] = None
        return None, None
    key = repr(cfg)
    if ss().get("findings_key") != key:
        ss()["findings"] = run_scrutiny(v.clean_df, cfg, v.available_fields)
        ss()["findings_key"] = key
        ss().pop("excel_bytes", None)
        ss().pop("pdf_bytes", None)
    f = ss()["findings"]
    reviews = ss().setdefault("reviews", {})
    f = f.copy()
    f["review_status"] = [reviews.get(k, {}).get("status", "Pending") for k in f["review_key"]]
    f["reviewer_remarks"] = [reviews.get(k, {}).get("remarks", "") for k in f["review_key"]]
    return f, summarise(v.clean_df, f)


def charts(summary, findings):
    c1, c2 = st.columns([3, 2], gap="large")
    cat = pd.DataFrame(summary["by_category"]).sort_values("findings")
    fig = go.Figure(go.Bar(
        x=cat["findings"], y=cat["category_label"], orientation="h", marker=dict(color=NAVY, cornerradius=4),
        text=cat["findings"], textposition="outside", textfont=dict(color="#374151"),
        customdata=[format_inr(a) for a in cat["amount"]],
        hovertemplate="<b>%{y}</b><br>Findings: %{x}<br>Gross amount: INR %{customdata}<extra></extra>"))
    fig.update_layout(title=dict(text="Exceptions by category", font=dict(color=NAVY, size=15)), height=380,
                      margin=dict(l=10, r=30, t=50, b=10), plot_bgcolor="white", paper_bgcolor="white",
                      xaxis=dict(showgrid=True, gridcolor="#EEF0F3", zeroline=False, title=None),
                      yaxis=dict(title=None), bargap=0.35)
    c1.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    risk = summary["by_risk"]
    labels = [k for k in ["High", "Medium", "Low"] if risk.get(k)]
    fig2 = go.Figure(go.Pie(
        labels=labels, values=[risk[k] for k in labels], hole=0.62, sort=False,
        marker=dict(colors=[RISK_COLOURS[k] for k in labels], line=dict(color="white", width=2)),
        textinfo="label+value", textfont=dict(color="white", size=13),
        hovertemplate="<b>%{label} risk</b><br>%{value} findings (%{percent})<extra></extra>"))
    fig2.update_layout(title=dict(text="Risk distribution", font=dict(color=NAVY, size=15)), height=380,
                       margin=dict(l=10, r=10, t=50, b=10), paper_bgcolor="white", showlegend=True,
                       legend=dict(orientation="h", y=-0.05, x=0.5, xanchor="center"),
                       annotations=[dict(text=f"<b>{summary['total_exceptions']}</b><br>findings", x=0.5, y=0.5,
                                         showarrow=False, font=dict(size=16, color=NAVY))])
    c2.plotly_chart(fig2, use_container_width=True, config={"displayModeBar": False})


def register(findings: pd.DataFrame):
    st.markdown('<div class="section-title">Exception register &amp; human review</div>', unsafe_allow_html=True)
    st.caption("Every finding is an indicator requiring professional verification - not a confirmed error or fraud. "
               "Set the review status and add remarks directly in the table.")
    f1, f2, f3, f4 = st.columns([3, 3, 2, 3])
    search = f1.text_input("🔎 Search (ID, ledger, party, narration, voucher)", key="flt_search")
    cats = f2.multiselect("Category", sorted(findings["category_label"].unique()), key="flt_cat")
    risks = f3.multiselect("Risk", ["High", "Medium", "Low"], key="flt_risk")
    stats = f4.multiselect("Review status", REVIEW_STATUSES, key="flt_status")

    view = findings
    if search:
        hay = view[["finding_id", "ledger", "party", "narration", "voucher_no", "reason"]].astype(str).agg(" ".join, axis=1)
        view = view[hay.str.contains(search, case=False, regex=False)]
    if cats:
        view = view[view["category_label"].isin(cats)]
    if risks:
        view = view[view["risk"].isin(risks)]
    if stats:
        view = view[view["review_status"].isin(stats)]

    risk_icon = {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🔵 Low"}
    table = pd.DataFrame({
        "ID": view["finding_id"], "Date": view["date"].dt.strftime("%d-%m-%Y"), "Voucher": view["voucher_no"],
        "Ledger": view["ledger"], "Party": view["party"], "Category": view["category_label"],
        "Amount (INR)": view["amount"], "Risk": view["risk"].map(risk_icon), "Reason": view["reason"],
        "Verification procedure": view["procedure"], "Status": view["review_status"],
        "Reviewer remarks": view["reviewer_remarks"], "_key": view["review_key"],
    })
    editor_key = "editor_" + str(abs(hash((search, tuple(cats), tuple(risks), tuple(stats), ss().get("bulk_n", 0)))))
    edited = st.data_editor(
        table, key=editor_key, hide_index=True, use_container_width=True, height=430,
        column_order=[c for c in table.columns if c != "_key"],
        disabled=[c for c in table.columns if c not in ("Status", "Reviewer remarks")],
        column_config={
            "Amount (INR)": st.column_config.NumberColumn(format="%.2f"),
            "Status": st.column_config.SelectboxColumn(options=REVIEW_STATUSES, required=True, width="medium"),
            "Reviewer remarks": st.column_config.TextColumn(width="large"),
            "Reason": st.column_config.TextColumn(width="large"),
            "Verification procedure": st.column_config.TextColumn(width="large"),
        })
    reviews = ss()["reviews"]
    changed = False
    for k, s_, r_ in zip(edited["_key"], edited["Status"], edited["Reviewer remarks"]):
        new = {"status": s_ or "Pending", "remarks": r_ or ""}
        if reviews.get(k, {"status": "Pending", "remarks": ""}) != new:
            reviews[k] = new
            changed = True
    if changed:
        ss()["bulk_n"] = ss().get("bulk_n", 0) + 1  # reset editor state so row positions never go stale
        ss().pop("excel_bytes", None)
        ss().pop("pdf_bytes", None)
        st.rerun()

    b1, b2, b3 = st.columns([2, 2, 5])
    bulk = b1.selectbox("Bulk update shown findings to", REVIEW_STATUSES, index=1, label_visibility="collapsed")
    if b2.button(f"Apply to {len(view)} shown", use_container_width=True):
        for k in view["review_key"]:
            reviews.setdefault(k, {"status": "Pending", "remarks": ""})["status"] = bulk
        ss()["bulk_n"] = ss().get("bulk_n", 0) + 1
        ss().pop("excel_bytes", None)
        ss().pop("pdf_bytes", None)
        st.rerun()
    b3.caption(f"Showing {len(view)} of {len(findings)} findings.")


def review_indicators(findings):
    counts = findings["review_status"].value_counts().reindex(REVIEW_STATUSES, fill_value=0)
    reviewed = len(findings) - counts["Pending"]
    pct = reviewed / len(findings) if len(findings) else 0
    st.markdown('<div class="section-title">Review status</div>', unsafe_allow_html=True)
    st.progress(pct, text=f"{reviewed} of {len(findings)} findings reviewed ({pct:.0%})")
    cols = st.columns(4)
    icons = {"Pending": "⏳", "Accepted for further verification": "🔍", "Rejected": "✖️", "Resolved": "✅"}
    for col, (k, v) in zip(cols, counts.items()):
        kpi(col, f"{icons[k]} {k}", f"{v}")


def tab_analyse(findings, summary):
    if findings is None:
        st.info("Validate a ledger first. Analysis runs automatically using the thresholds in the sidebar.")
        return
    s = summary
    st.markdown(f'<span class="badge det">Deterministic findings · computed by Python rules</span>',
                unsafe_allow_html=True)
    st.write("")
    c = st.columns(6)
    kpi(c[0], "Total transactions", f"{s['total_transactions']:,}")
    kpi(c[1], "Total transaction value", f"₹ {format_inr_short(s['total_value'])}", "gross, INR")
    kpi(c[2], "Unique txns flagged", f"{s['flagged_transactions']:,}", f"{s['flagged_pct']:.1f}% of entries", "gold")
    kpi(c[3], "Total exceptions", f"{s['total_exceptions']:,}", f"{s['multi_exception_transactions']} txns multi-flagged")
    kpi(c[4], "High-risk exceptions", f"{s['high_risk_exceptions']:,}", "", "risk")
    kpi(c[5], "Unique financial exposure", f"₹ {format_inr_short(s['unique_exposure'])}",
        f"gross before de-dup ₹ {format_inr_short(s['gross_flagged_amount'])}", "gold")
    if findings.empty:
        st.success("No exceptions were identified with the current thresholds.")
        return
    st.write("")
    charts(s, findings)
    ai = ss().get("ai_result")
    if ai is not None:
        st.markdown('<div class="section-title">Executive summary</div>', unsafe_allow_html=True)
        badge = "ai" if ai.is_ai else "offline"
        st.markdown(f'<span class="badge {badge}">{ai.label}</span>', unsafe_allow_html=True)
        st.markdown(f'<div class="panel">{html.escape(display_content(ai)["executive_summary"])}</div>', unsafe_allow_html=True)
    else:
        st.info("Generate the executive summary in the **④ AI Review** tab.", icon="🤖")
    register(findings)
    review_indicators(findings)


# --------------------------------------------------------------------------- stage 4: AI review
def display_content(ai) -> dict:
    """AI content with masked party tokens optionally re-identified locally."""
    content = ai.content
    masker = ss().get("ai_masker")
    if not (ss().get("reidentify", True) and masker and ai.is_ai):
        return content

    def walk(obj):
        if isinstance(obj, str):
            return masker.unmask_text(obj)
        if isinstance(obj, list):
            return [walk(x) for x in obj]
        if isinstance(obj, dict):
            return {k: walk(v) for k, v in obj.items()}
        return obj

    return walk(content)


def tab_ai(findings, summary, cfg, api_key):
    if findings is None or findings.empty:
        st.info("Run the analysis first - AI review interprets the exception register.")
        return
    st.markdown('<div class="section-title">AI-assisted interpretation</div>', unsafe_allow_html=True)
    st.markdown(
        "Sequential workflow: **Python validation → deterministic rules → AI-assisted interpretation → human review "
        "→ report**. The language model only interprets the masked register; it does not calculate, decide or act "
        "autonomously.")

    with st.container(border=True):
        st.markdown("**🔒 Privacy controls - what will be transmitted**")
        p1, p2 = st.columns([2, 1])
        include_narr = p1.checkbox("Authorise inclusion of narrations (masked & scrubbed of identifiers)", value=False,
                                   help="Off by default. Raw narrations are never sent; when authorised, party names "
                                        "and PAN/GSTIN/phone/e-mail/account numbers are removed first.")
        max_n = p2.slider("Findings to include", 10, 100, 40, 5)
        payload, masker = build_ai_payload(findings, summary, (cfg.period_start, cfg.period_end), include_narr, max_n)
        st.markdown(
            f"- Sent: Python-computed metrics, category totals and the top **{len(payload['findings'])}** findings "
            "(ID, category, risk, amount, date, ledger, masked party token, rule reason).\n"
            f"- **Not sent:** entity name, real party names ({len(masker.forward)} masked), voucher numbers, "
            f"source file name, {'raw narrations' if not include_narr else 'unmasked narrations'}, any other rows.")
        with st.expander("View exact JSON payload to be transmitted", expanded=False):
            st.json(payload, expanded=1)
        provider = ss().get("ai_provider", PROVIDERS[0])
        consent = (provider != PROVIDER_OFFLINE) and st.checkbox(
            f"I have reviewed the data above and **authorise its transmission** to the {provider} API for "
            "interpretation.", key=f"consent_{provider}")

    b1, b2, _ = st.columns([2, 2, 3])
    send = b1.button("🤖 Generate AI interpretation", type="primary", use_container_width=True,
                     disabled=not (api_key and consent and provider != PROVIDER_OFFLINE))
    offline = b2.button("📝 Generate offline observations (no AI)", use_container_width=True)
    if provider == PROVIDER_OFFLINE:
        st.caption("Offline Mode selected in the sidebar - nothing will be transmitted. Offline observations are "
                   "deterministic template text, clearly labelled as NOT AI-generated.")
    elif not api_key:
        st.caption(f"No {provider} API key configured - the AI button is disabled. Offline mode produces deterministic "
                   "template text that is clearly labelled as NOT AI-generated.")
    elif not consent:
        st.caption("Tick the authorisation box to enable transmission.")

    if send:
        with st.spinner(f"Sending masked exception register to {provider} (automatic retry on temporary errors)..."):
            try:
                ss()["ai_result"] = generate_ai_analysis(payload, api_key=api_key, provider=provider)
                ss()["ai_masker"] = masker
                ss().pop("excel_bytes", None)
                ss().pop("pdf_bytes", None)
                st.rerun()
            except AIServiceError as exc:
                st.error(f"AI interpretation could not be generated. {exc}\n\nNo AI content has been produced. "
                         "You may retry, or use offline mode (which will be labelled as non-AI).", icon="⚠️")
    if offline:
        ss()["ai_result"] = generate_offline_observations(findings, summary)
        ss()["ai_masker"] = None
        ss().pop("excel_bytes", None)
        ss().pop("pdf_bytes", None)
        st.rerun()

    ai = ss().get("ai_result")
    if ai is None:
        return
    st.divider()
    badge = "ai" if ai.is_ai else "offline"
    h1, h2 = st.columns([3, 2])
    h1.markdown(f'<span class="badge {badge}">{ai.label}</span> &nbsp; <small>{ai.generated_at}</small>',
                unsafe_allow_html=True)
    if ai.is_ai:
        h2.toggle("Re-identify party tokens locally", value=True, key="reidentify",
                  help="Party-001 etc. are replaced with real names on this machine only.")
    for w in ai.guard_warnings:
        st.warning(f"Hallucination guard: {w}", icon="🛡️")
    if ai.is_ai and not ai.guard_warnings:
        st.caption("🛡️ Hallucination guard: no unknown finding IDs, unverified figures or statutory references detected.")

    c = display_content(ai)
    st.markdown("#### Executive summary")
    st.markdown(f'<div class="panel">{html.escape(c["executive_summary"])}</div>', unsafe_allow_html=True)
    col1, col2 = st.columns(2, gap="large")
    with col1:
        st.markdown("#### Professional observations")
        for x in c["observations"]:
            st.markdown(f"- {x}")
        st.markdown("#### Potential accounting implications")
        for x in c["accounting_implications"]:
            st.markdown(f"- {x}")
    with col2:
        st.markdown("#### Recommended verification procedures")
        for x in c["verification_procedures"]:
            st.markdown(f"- {x}")
        st.markdown("#### Suggested corrective actions *(subject to verification)*")
        for x in c["corrective_actions"]:
            st.markdown(f"- {x}")
    st.markdown("#### Draft client queries")
    st.dataframe(pd.DataFrame([{"Finding ID(s)": ", ".join(q.get("finding_ids", [])), "Draft query": q.get("query", "")}
                               for q in c["client_queries"]]), use_container_width=True, hide_index=True)

    with st.container(border=True):
        st.markdown("**👤 Human review of the interpretation**")
        st.caption(f"Reviewer: {ss().get('reviewer') or 'not set - enter in sidebar'}")
        st.checkbox("I have reviewed this content and accept it only as a draft for professional use, subject to "
                    "verification.", key="ai_reviewed")


# --------------------------------------------------------------------------- stage 5: export
def tab_export(findings, summary, cfg):
    if findings is None:
        st.info("Complete the analysis to export reports.")
        return
    ai = ss().get("ai_result")
    pending = int((findings["review_status"] == "Pending").sum())
    st.markdown('<div class="section-title">Report readiness</div>', unsafe_allow_html=True)
    c = st.columns(4)
    kpi(c[0], "Findings", f"{len(findings)}")
    kpi(c[1], "Pending review", f"{pending}", "update in ③ Analyse", "gold" if pending else "")
    kpi(c[2], "Interpretation", f"AI ({PROVIDER_LABELS[ai.source]})" if ai and ai.is_ai else ("Offline template" if ai else "None"))
    kpi(c[3], "AI content reviewed", "Yes" if ss().get("ai_reviewed") else "No")
    st.write("")
    st.caption(f"Reviewer printed on reports: **{ss().get('reviewer') or 'not set (enter in sidebar)'}**")
    if ai and ai.is_ai and not ss().get("ai_reviewed"):
        st.warning("The AI-assisted interpretation has not yet been marked as reviewed (see ④ AI Review).", icon="👤")

    meta = {
        "entity": ss().get("entity", "-"), "file_name": ss().get("file_name", "-"),
        "generated_at": datetime.now().strftime("%d-%b-%Y %H:%M"), "reviewer": ss().get("reviewer", ""),
        "ai_reviewed": ss().get("ai_reviewed", False), "validation": ss()["validation"].info,
    }
    content = display_content(ai) if ai else None
    if st.button("⚙️ Prepare reports", type="primary"):
        with st.spinner("Building Excel and PDF reports..."):
            ss()["excel_bytes"] = build_excel_report(findings, summary, cfg, meta, ai, content)
            ss()["pdf_bytes"] = build_pdf_report(findings, summary, cfg, meta, ai, content)
    if "excel_bytes" in ss():
        stamp = date.today().strftime("%Y%m%d")
        d1, d2 = st.columns(2)
        d1.download_button("⬇️ Download Excel workbook (5 sheets)", ss()["excel_bytes"],
                           f"ANA_SmartLedger_Report_{stamp}.xlsx", use_container_width=True, type="primary",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           on_click=lambda: ss().__setitem__("exported", True))
        d2.download_button("⬇️ Download PDF report", ss()["pdf_bytes"], f"ANA_SmartLedger_Report_{stamp}.pdf",
                           mime="application/pdf", use_container_width=True, type="primary",
                           on_click=lambda: ss().__setitem__("exported", True))
        st.caption("Reports are generated in memory; nothing is saved on the server. Workbook sheets: Executive "
                   "Summary · Exception Register · Client Queries · Review Status · Analysis Methodology.")


# --------------------------------------------------------------------------- main
def main():
    cfg, api_key = sidebar()
    header()
    findings, summary = compute_findings(cfg)
    stepper()
    t1, t2, t3, t4, t5 = st.tabs(["① Upload", "② Validate", "③ Analyse", "④ AI Review", "⑤ Export"])
    with t1:
        tab_upload()
    with t2:
        tab_validate()
    with t3:
        tab_analyse(findings, summary)
    with t4:
        tab_ai(findings, summary, cfg, api_key)
    with t5:
        tab_export(findings, summary, cfg)
    st.markdown(f'<div class="disclaimer"><b>Professional judgement disclaimer.</b> {DISCLAIMER}<br><br>'
                f'{APP_NAME} · {APP_TAGLINE} · Developed by {FIRM_NAME} · {FIRM_URL}</div>', unsafe_allow_html=True)


main()
