"""
FinSight - AI Close & Audit Assistant
ICAI AICA Level-2 Capstone Project

Run:  streamlit run app.py
"""
import os

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from engine import ai as ai_mod
from engine import anomalies, duplicates, loader, recurring, report, storage, trends, variance

st.set_page_config(page_title="FinSight - AI Close & Audit Assistant", page_icon="📊", layout="wide")

NAVY, RED, AMBER, GREEN, GREY = "#1f4e79", "#c0392b", "#e69b00", "#2e8b57", "#7f8c8d"
STATUS_COLOR = {"Red": RED, "Amber": AMBER, "Green": GREEN}
import plotly.io as pio
pio.templates["finsight"] = go.layout.Template(layout=dict(
    font=dict(family="Segoe UI, Arial", size=12, color="#2b2b2b"), title=dict(font=dict(size=15, color="#1e3c72")),
    colorway=["#2a5298", "#11998e", "#f7971e", "#e96443", "#7b2cbf", "#00b4d8", "#f9d423"],
    plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
    xaxis=dict(gridcolor="#eef1f5", linecolor="#d0d7e2"), yaxis=dict(gridcolor="#eef1f5", linecolor="#d0d7e2")))
pio.templates.default = "plotly_white+finsight"
COMPANY_DEFAULT = "Shakti Precision Components Pvt Ltd"
AI_CALLS_PER_SESSION = int(os.environ.get("AI_CALLS_PER_SESSION", 25))  # protects the free Gemini quota

st.markdown("""
<style>
.block-container {padding-top: 2.6rem;}
div[data-testid="stMetricValue"] {font-size: 1.45rem;}
.small {font-size: 0.82rem; color: #666;}
.pill {display:inline-block;padding:2px 10px;border-radius:12px;color:white;font-size:0.78rem;font-weight:600;}
.hero {background: linear-gradient(120deg,#0f2027 0%,#203a43 45%,#2c5364 100%); color:#fff; border-radius:16px;
       padding:18px 26px; margin-bottom:16px; box-shadow:0 6px 18px rgba(32,58,67,.25);}
.hero-title {font-size:1.75rem; font-weight:700; margin:2px 0;}
.hero-sub {opacity:.85; font-size:.92rem;}
.kpi {border-radius:14px; padding:14px 16px; color:#fff; box-shadow:0 4px 14px rgba(0,0,0,.12); min-height:118px;}
.kpi-top {display:flex; justify-content:space-between; font-size:.88rem; opacity:.95; font-weight:600;}
.kpi-icon {font-size:1.3rem;}
.kpi-val {font-size:1.65rem; font-weight:800; margin:6px 0 2px;}
.kpi-delta {display:inline-block; font-size:.8rem; font-weight:700; padding:1px 8px; border-radius:10px;
            background:rgba(255,255,255,.25);}
.kpi-vs {font-weight:400; opacity:.85;}
.tile {border-radius:10px; padding:10px 14px; margin:14px 0 8px; display:flex; flex-direction:column;}
.tile-n {font-size:1.45rem; font-weight:800;}
.tile-t {font-size:.84rem; color:#444;}
section[data-testid="stSidebar"] {background: linear-gradient(180deg,#f4f7fb 0%,#e9eff7 100%);}
h1 {color:#1e3c72;}
</style>""", unsafe_allow_html=True)


# ============================================================================ helpers
def secret(name):
    """Read a setting from Streamlit secrets (cloud), environment variable or local .env - never shown in the UI."""
    try:
        v = st.secrets.get(name, "")
        if v:
            return str(v)
    except Exception:
        pass
    v = os.environ.get(name, "")
    envf = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not v and os.path.exists(envf):
        for line in open(envf, encoding="utf-8"):
            if line.strip().startswith(name + "=") or line.strip().startswith(name + " "):
                v = line.split("=", 1)[1].strip().strip('"').strip("'")
    return v


def env_key():
    return secret("GEMINI_API_KEY")


STORE = storage.SupabaseStore(secret("SUPABASE_URL"), secret("SUPABASE_KEY"))


def apply_rows(rows):
    """Rebuild the review log and accepted commentary from saved rows (CSV or Supabase)."""
    df = pd.DataFrame(rows)
    for c in report.LOG_COLS:
        if c not in df.columns:
            df[c] = ""
    df = df[report.LOG_COLS].fillna("")
    cur = st.session_state.get("review_log", report.new_log())
    st.session_state["review_log"] = pd.concat([df, cur], ignore_index=True).drop_duplicates(
        subset=["timestamp", "module", "item", "decision"])
    comm = st.session_state.setdefault("commentaries", {})
    for r in df.itertuples():
        if r.module == "Variance commentary" and r.decision != "Rejected":
            comm[f"{r.period}|{r.item}"] = dict(period=r.period, account=r.item, text=r.final_text, decision=r.decision)
    return len(df)


def record_decision(module, item, ai_text, decision, final_text, source, period=None):
    """Add to the session review log and, if a cloud workspace is connected, save to Supabase."""
    reviewer = st.session_state.get("reviewer") or "Reviewer"
    per = period if period is not None else st.session_state.get("period_label", "")
    log = report.add_log(st.session_state.get("review_log"), reviewer, per, module, item, ai_text, decision,
                         final_text, source)
    st.session_state["review_log"] = log
    ws = st.session_state.get("ws_id")
    if ws and STORE.configured:
        row = log.iloc[-1].to_dict()
        row["company"] = st.session_state.get("company", "")
        return "cloud" if STORE.save(ws, row) else f"session only ({STORE.error})"
    return "session"


def cache(key, fn):
    """Per-dataset cache in session state (cleared when new data is loaded)."""
    c = st.session_state.setdefault("_cache", {})
    if key not in c:
        c[key] = fn()
    return c[key]


def reset_cache():
    st.session_state["_cache"] = {}


@st.cache_data
def sample_zip():
    import io, zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in ["chart_of_accounts.xlsx", "trial_balance_monthly.xlsx", "gl_transactions.xlsx", "budget.xlsx"]:
            p = os.path.join(loader.DATA_DIR, f)
            if os.path.exists(p):
                z.write(p, f)
    return buf.getvalue()


@st.cache_data
def blank_templates():
    import io
    ex = {
        "COA": pd.DataFrame([[4001, "Sales - Domestic", "PL", "Revenue from Operations", "Income"],
                             [5501, "Factory Rent", "PL", "Other Expenses", "Expense"],
                             [1102, "Trade Receivables", "BS", "Current Assets", "Asset"]], columns=loader.REQUIRED["coa"]),
        "TB": pd.DataFrame([["2025-04", 4001, "Sales - Domestic", 2500000], ["2025-04", 5501, "Factory Rent", 450000]],
                           columns=loader.REQUIRED["tb"]),
        "GL": pd.DataFrame([["JV1001", "2025-04-30 15:20", 5501, "Factory Rent", "Landlord LLP", "INV-101", 450000,
                             "Rent for Apr-2025", "user1"]], columns=loader.REQUIRED["gl"] + ["narration", "posted_by"]),
        "Budget": pd.DataFrame([["2025-04", 4001, 2600000]], columns=loader.REQUIRED["budget"]),
        "Instructions": pd.DataFrame({"Notes": [
            "Save each sheet as its own Excel/CSV file (COA, TB, GL, Budget) before uploading.",
            "month = YYYY-MM. P&L rows in TB = movement for the month; BS rows = closing balance.",
            "type = PL or BS. nature = Income / Expense / Asset / Liability.",
            "reporting_head = Schedule III head (leave blank to let AI suggest).",
            "Signs: positive or Dr/Cr convention both work - income is auto-normalised.",
            "GL and Budget are optional; GL enables drill-down and audit analytics.",
            "Use dummy or anonymised data only."]})}
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        for k, v in ex.items():
            v.to_excel(w, sheet_name=k, index=False)
    return buf.getvalue()


def pill(status):
    return f'<span class="pill" style="background:{STATUS_COLOR.get(status, GREY)}">{status}</span>'


def L(x):
    return x / 1e5


def period_label(p, freq):
    return p.strftime("%b-%Y") if freq == "M" else str(p)


def review_box(module, item, ai_text, source, key):
    """Human-in-the-loop: Accept / Edit / Reject an AI output and log the decision."""
    edited = st.text_area("AI draft (edit if needed)", ai_text, height=170, key=f"ta_{key}")
    c1, c2, c3, c4 = st.columns([1, 1, 1, 3])
    reviewer = st.session_state.get("reviewer") or "Reviewer"
    per = st.session_state.get("period_label", "")
    decision = None
    if c1.button("✅ Accept", key=f"acc_{key}"):
        decision = "Accepted" if edited.strip() == ai_text.strip() else "Edited & accepted"
    if c2.button("✏️ Save edit", key=f"ed_{key}"):
        decision = "Edited & accepted"
    if c3.button("❌ Reject", key=f"rej_{key}"):
        decision = "Rejected"
    c4.caption(f"Source: {source}")
    if decision:
        where = record_decision(module, item, ai_text, decision, edited if decision != "Rejected" else "", source)
        comm = st.session_state.setdefault("commentaries", {})
        if decision != "Rejected" and module == "Variance commentary":
            comm[f"{per}|{item}"] = dict(period=per, account=item, text=edited, decision=decision)
        if where == "cloud":
            st.success(f"{decision} - saved to your cloud workspace '{st.session_state.get('ws_name')}'.")
        elif where == "session":
            st.success(f"{decision} - logged in the review trail (this session).")
        else:
            st.warning(f"{decision} - logged, but cloud save failed: {where}. Download the CSV to keep it.")


# ============================================================================ sidebar
with st.sidebar:
    st.markdown("## 📊 FinSight")
    st.caption("AI Close & Audit Assistant")
    page = st.radio("Go to", ["🏠 Data & Mapping", "📈 Dashboard", "🔍 Variance Analysis", "📉 Trends & Forecast",
                              "🛡️ Audit Analytics", "💬 Ask Your Financials", "📝 Review & Report"],
                    label_visibility="collapsed")
    st.divider()
    freq_label = st.radio("View", ["Monthly", "Quarterly"], horizontal=True)
    freq = "M" if freq_label == "Monthly" else "Q"
    materiality = st.number_input("Materiality (Rs)", value=100_000, step=25_000, min_value=0)
    approval_limit = st.number_input("Approval limit (Rs)", value=50_000, step=5_000, min_value=1_000)
    st.divider()
    st.markdown("**Gemini (Generative AI)**")
    stored_key = env_key()
    typed = st.text_input("API key" + (" (optional - a stored key is in use)" if stored_key else ""), value="",
                          type="password", help="Free key from Google AI Studio. Used only in this session; never saved.")
    key_in = typed.strip() or stored_key
    if stored_key and not typed.strip():
        st.caption("🔒 Using the key stored in app settings (hidden).")
    if key_in != st.session_state.get("_key"):
        st.session_state["_key"] = key_in
        st.session_state.pop("_models", None)
    counter = st.session_state.setdefault("_ai_counter", {"used": 0, "limit": AI_CALLS_PER_SESSION})
    gem = ai_mod.Gemini(key_in, st.session_state.get("model", ai_mod.DEFAULT_MODEL), counter)
    if gem.online:
        models = st.session_state.get("_models")
        if models is None:
            models = gem.list_models()
            st.session_state["_models"] = models
        if models:
            order = ai_mod.pick_models(models, secret("GEMINI_MODEL"))
            text_models = order or [m for m in models if ai_mod.is_text_model(m)]
            cur = st.session_state.get("model")
            if counter.get("switched_to") in text_models:  # an earlier call fell back to a working model
                cur = counter.pop("switched_to")
                st.session_state.pop("model_box", None)
            if cur not in text_models:
                cur = order[0]
            st.session_state["model"] = st.selectbox("Model", text_models, index=text_models.index(cur), key="model_box",
                                                     help="Only models with a free allowance are listed. Commentary uses "
                                                          "the selected model; chat uses Flash-Lite. If a call fails, "
                                                          "the app retries with the next free model.")
            gem.model = st.session_state["model"]
            gem.fallbacks = order
            gem.chat_models = ai_mod.pick_chat_models(models)
            st.success(f"Gemini connected · {gem.calls_left} AI calls left this session", icon="🟢")
        else:
            st.warning(f"Key not accepted: {gem.error or 'no models returned'}", icon="🟠")
            gem.client = None
    else:
        st.info("Offline mode - AI text uses templates.", icon="⚪")
    st.session_state["reviewer"] = st.text_input("Reviewer name", value=st.session_state.get("reviewer", "CA Nilesh Ladha"))
    st.divider()
    st.markdown("**💾 Save my work (cloud)**")
    if not STORE.configured:
        st.caption("Cloud saving is not set up on this server - work is kept for this session; download the CSV "
                   "on Review & Report to keep it.")
    elif st.session_state.get("ws_id"):
        st.success(f"Saving to workspace **{st.session_state['ws_name']}**", icon="☁️")
        if st.button("Disconnect workspace"):
            for k_ in ["ws_id", "ws_name"]:
                st.session_state.pop(k_, None)
            st.rerun()
    else:
        ws_name = st.text_input("Workspace name", placeholder="e.g. nilesh-capstone")
        ws_pass = st.text_input("Passcode", type="password", help="Choose any passcode. Use the same name + passcode "
                                "next time to see your saved work. Others cannot see your workspace without it.")
        if st.button("Open workspace", disabled=not (ws_name.strip() and len(ws_pass) >= 4)):
            ws = storage.workspace_id(ws_name, ws_pass)
            rows = STORE.load(ws)
            if rows is None:
                st.error(STORE.error)
            else:
                st.session_state["ws_id"], st.session_state["ws_name"] = ws, ws_name.strip()
                n = apply_rows(rows) if rows else 0
                st.session_state["ws_msg"] = f"Workspace opened - {n} saved item(s) restored." if n else \
                    "New workspace created - your decisions will be saved here."
                st.rerun()
        st.caption("Passcode: at least 4 characters.")
    if st.session_state.get("ws_msg"):
        st.info(st.session_state.pop("ws_msg"))

# ============================================================================ data
if "data" not in st.session_state:
    try:
        st.session_state["data"] = loader.load(use_sample=True)
        st.session_state["company"] = COMPANY_DEFAULT
    except Exception as e:
        st.session_state["data"] = None
        st.session_state["load_error"] = str(e)

d = st.session_state.get("data")
company = st.session_state.get("company", COMPANY_DEFAULT)

if d is not None:
    pl_acc = cache(f"plm_{freq}", lambda: loader.pl_matrix(d, "account", freq))
    periods = list(pl_acc.columns)
    with st.sidebar:
        sel = st.selectbox("Period", periods[::-1], format_func=lambda p: period_label(p, freq))
    st.session_state["period_label"] = period_label(sel, freq)
    j = periods.index(sel)


def need_data():
    if d is None:
        st.warning("Load data first on the **Data & Mapping** page.")
        st.stop()


def need_gl():
    if d.get("gl") is None:
        st.warning("This feature needs the GL transactions file.")
        st.stop()


def get_variance():
    return cache(f"var_{freq}_{sel}_{materiality}", lambda: variance.analyse(d, sel, freq, materiality))


def get_scored():
    return cache("anom", lambda: anomalies.score(d["gl"]))


def get_dups():
    return cache("dups", lambda: duplicates.summary(d["gl"]))


def get_recurring():
    return cache("recur", lambda: recurring.exceptions(d["gl"]))


def get_split():
    return cache(f"split_{approval_limit}", lambda: anomalies.threshold_splitting(d["gl"], limit=approval_limit))


# ============================================================================ pages
if page == "🏠 Data & Mapping":
    st.title("FinSight - AI Close & Audit Assistant")
    st.markdown("Upload monthly trial balances and GL detail exported from any ERP / Tally. FinSight learns what "
                "is *normal* for every account, flags what is not, explains why, and drafts the MIS and audit "
                "observations - with a Chartered Accountant reviewing every AI output.")
    with st.expander("👋 New here? 3-minute guided tour (for evaluators)", expanded=True):
        st.markdown(
            "The app opens with **24 months of dummy data** for a fictional manufacturer, so you can explore straight away:\n"
            "1. **Dashboard** - KPIs, trends and a heatmap showing which accounts behaved abnormally and when.\n"
            "2. **Variance Analysis** - pick *Oct-2025* in the sidebar: a fixed Excel rule (>10%) raises a dozen alarms for "
            "festive-season moves; FinSight raises none because it has learned the seasonality. Then pick *Mar-2026* to "
            "see genuine exceptions, drill down to the entries and click **Generate commentary**.\n"
            "3. **Trends & Forecast** - seasonal profile and a 3-month forecast with confidence bands and back-test accuracy.\n"
            "4. **Audit Analytics** - ML-scored high-risk journals, duplicate payments (incl. differently-spelt vendors), "
            "missing monthly accruals, bills split below the approval limit and Benford's Law.\n"
            "5. **Ask Your Financials** - plain-English questions answered from the data.\n"
            "6. **Review & Report** - every AI draft is accepted / edited / rejected and logged; download the Word MIS pack.\n\n"
            "To try **your own data**, download the templates below, fill them in and choose *Upload my files*. "
            "Please use dummy or anonymised data only.")
        dl1, dl2 = st.columns(2)
        dl1.download_button("⬇️ Sample data files (zip)", sample_zip(), "finsight_sample_data.zip", "application/zip")
        dl2.download_button("⬇️ Blank upload templates (Excel)", blank_templates(), "finsight_templates.xlsx",
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c1, c2 = st.columns([1.1, 1])
    with c1:
        st.subheader("1. Load data")
        src = st.radio("Source", ["Sample company (24 months)", "Upload my files"], horizontal=True)
        if src == "Upload my files":
            comp = st.text_input("Company name", value=company)
            f_coa = st.file_uploader("Chart of accounts *", type=["xlsx", "csv"])
            f_tb = st.file_uploader("Monthly trial balance *", type=["xlsx", "csv"])
            f_gl = st.file_uploader("GL transactions (for drill-down & audit analytics)", type=["xlsx", "csv"])
            f_bud = st.file_uploader("Budget (optional)", type=["xlsx", "csv"])
            if st.button("Load files", type="primary", disabled=not (f_coa and f_tb)):
                try:
                    st.session_state["data"] = loader.load(f_coa, f_tb, f_gl, f_bud)
                    st.session_state["company"] = comp
                    reset_cache()
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
            with st.expander("Required columns"):
                for k, v in loader.REQUIRED.items():
                    st.markdown(f"**{k.upper()}**: `{', '.join(v)}`")
        else:
            if st.button("Reload sample data"):
                st.session_state["data"] = loader.load(use_sample=True)
                st.session_state["company"] = COMPANY_DEFAULT
                reset_cache()
                st.rerun()
    need_data()
    with c2:
        st.subheader("Loaded")
        tb = d["tb"]
        st.markdown(f"**{company}**")
        m1, m2, m3 = st.columns(3)
        m1.metric("Months", tb["month"].nunique())
        m2.metric("GL accounts", d["coa"]["account_code"].nunique())
        m3.metric("GL lines", f"{len(d['gl']):,}" if d.get("gl") is not None else "-")
        st.caption(f"Period: {tb['month'].min().strftime('%b-%Y')} to {tb['month'].max().strftime('%b-%Y')} · "
                   f"Budget: {'Yes' if d.get('budget') is not None else 'No'}")

    st.divider()
    st.subheader("2. Account mapping (AI-assisted)")
    um = loader.unmapped(d["coa"])
    if um.empty:
        st.success("All accounts are mapped to a reporting head.")
    else:
        st.warning(f"{len(um)} new / unmapped account(s) found. AI suggests a Schedule III head - you confirm.")
        if st.button("🤖 Suggest mapping"):
            st.session_state["map_sugg"] = ai_mod.suggest_mapping(gem, um, d["coa"])
        sugg = st.session_state.get("map_sugg")
        if sugg is not None:
            ed = st.data_editor(sugg, hide_index=True, width="stretch", disabled=["account_code", "account_name", "confidence", "reason", "source"],
                                column_config={"suggested_head": st.column_config.SelectboxColumn("Head (confirm)", options=loader.HEAD_ORDER)})
            if st.button("Confirm mapping", type="primary"):
                d["coa"] = loader.apply_mapping(d["coa"], dict(zip(ed.account_code, ed.suggested_head)))
                for r in ed.itertuples():
                    record_decision("Account mapping", f"{r.account_code} {r.account_name}", r.suggested_head,
                                    "Accepted", r.suggested_head, r.source, period="-")
                st.session_state.pop("map_sugg")
                reset_cache()
                st.rerun()
    with st.expander("View chart of accounts"):
        st.dataframe(d["coa"], hide_index=True, width="stretch")

elif page == "📈 Dashboard":
    need_data()
    sm = cache(f"sum_{freq}", lambda: loader.pl_summary(d, freq))
    prev = periods[j - 1] if j > 0 else None
    vt = get_variance()
    nr, na = int((vt.status == "Red").sum()), int((vt.status == "Amber").sum())
    st.markdown(f"""
<div class="hero">
  <div class="hero-sub">{company}</div>
  <div class="hero-title">Performance dashboard · {period_label(sel, freq)}</div>
  <div class="hero-sub">{'Monthly' if freq == 'M' else 'Quarterly'} view · {len(periods)} periods analysed ·
     <b>{nr}</b> red &amp; <b>{na}</b> amber variances</div>
</div>""", unsafe_allow_html=True)

    def kpi_card(col, label, row, icon, grad, pct=False, inverse=False):
        v = sm.loc[row, sel]
        pv = sm.loc[row, prev] if prev is not None else np.nan
        if pct:
            val, dlt = f"{v:.1f}%", (v - pv if np.isfinite(pv) else np.nan)
            dtxt = f"{dlt:+.1f} pts" if np.isfinite(dlt) else ""
        else:
            val = f"₹{L(v):,.1f} L"
            dlt = (v - pv) / abs(pv) * 100 if (np.isfinite(pv) and pv) else np.nan
            dtxt = f"{dlt:+.1f}%" if np.isfinite(dlt) else ""
        good = (dlt >= 0) != inverse if np.isfinite(dlt) else True
        arrow = ("▲" if dlt >= 0 else "▼") if np.isfinite(dlt) else ""
        col.markdown(f"""
<div class="kpi" style="background:{grad}">
  <div class="kpi-top"><span>{label}</span><span class="kpi-icon">{icon}</span></div>
  <div class="kpi-val">{val}</div>
  <div class="kpi-delta {'up' if good else 'down'}">{arrow} {dtxt} <span class="kpi-vs">vs previous</span></div>
</div>""", unsafe_allow_html=True)

    k = st.columns(5)
    kpi_card(k[0], "Revenue", "Revenue from Operations", "💰", "linear-gradient(135deg,#1e3c72,#2a5298)")
    kpi_card(k[1], "Total expenses", "Total Expenses", "🧾", "linear-gradient(135deg,#c0392b,#e96443)", inverse=True)
    kpi_card(k[2], "EBITDA", "EBITDA", "📈", "linear-gradient(135deg,#11998e,#38ef7d)")
    kpi_card(k[3], "EBITDA margin", "EBITDA Margin %", "🎯", "linear-gradient(135deg,#7b2cbf,#c77dff)", pct=True)
    kpi_card(k[4], "Profit before tax", "Profit Before Tax", "🏦", "linear-gradient(135deg,#f7971e,#ffd200)")

    tiles = [("🔴", nr, "accounts need attention", "#fdecea", RED), ("🟠", na, "accounts to watch", "#fff4e0", AMBER)]
    if d.get("gl") is not None:
        ds = get_dups()
        _, rx = get_recurring()
        miss = 0 if rx.empty else int(((rx.issue.str.startswith("MISSING")) &
                                       (rx.month.isin(variance._period_months(sel, freq)))).sum())
        tiles += [("🔁", ds["exact_groups"] + ds["fuzzy_pairs"], f"possible duplicate payments · ₹{loader.fmt_inr(ds['amount_at_risk'])}",
                   "#e8f1fd", "#2a5298"),
                  ("🕳️", miss, "missing recurring entries this period", "#f3e8fd", "#7b2cbf")]
    tc = st.columns(len(tiles))
    for c_, (ic, n, txt, bg, fg) in zip(tc, tiles):
        c_.markdown(f'<div class="tile" style="background:{bg};border-left:6px solid {fg}"><span class="tile-n" '
                    f'style="color:{fg}">{ic} {n}</span><span class="tile-t">{txt}</span></div>', unsafe_allow_html=True)

    x = [period_label(p, freq) for p in periods]
    c1, c2 = st.columns([1.6, 1])
    with c1:
        eb = L(sm.loc["EBITDA"])
        fig = go.Figure()
        fig.add_scatter(x=x, y=L(sm.loc["Revenue from Operations"]), name="Revenue", mode="lines",
                        line=dict(color="#2a5298", width=3, shape="spline"), fill="tozeroy", fillcolor="rgba(42,82,152,0.12)")
        fig.add_scatter(x=x, y=L(sm.loc["Total Expenses"]), name="Total expenses", mode="lines",
                        line=dict(color="#e96443", width=2.5, shape="spline", dash="dot"))
        fig.add_bar(x=x, y=eb, name="EBITDA", marker=dict(color=eb, colorscale=[[0, "#f9d423"], [1, "#11998e"]]),
                    opacity=0.9)
        sel_x = period_label(sel, freq)
        fig.add_vline(x=sel_x, line_color="#7b2cbf", line_dash="dash", opacity=0.6)
        fig.update_layout(title="Revenue, expenses & EBITDA (₹ lakh)", height=380, margin=dict(t=60, b=10),
                          legend=dict(orientation="h", y=1.1, x=1, xanchor="right"), bargap=0.35)
        st.plotly_chart(fig, width="stretch")
    with c2:
        heads = ["Cost of Materials Consumed", "Employee Benefits Expense", "Power & Fuel", "Other Expenses",
                 "Finance Costs", "Depreciation & Amortisation", "Unmapped"]
        cols_ = ["#2a5298", "#11998e", "#f7971e", "#e96443", "#7b2cbf", "#00b4d8", "#adb5bd"]
        hv = [(h, sm.loc[h, sel], c) for h, c in zip(heads, cols_) if sm.loc[h, sel] > 0]
        fig = go.Figure(go.Pie(labels=[h for h, _, _ in hv], values=[v for _, v, _ in hv], hole=0.6,
                               marker=dict(colors=[c for _, _, c in hv], line=dict(color="white", width=2)),
                               textinfo="percent", textfont=dict(size=11, color="white"), sort=False))
        fig.add_annotation(text=f"<b>₹{L(sm.loc['Total Expenses', sel]):,.0f} L</b><br>total cost", showarrow=False,
                           font=dict(size=13))
        fig.update_layout(title=f"Cost structure · {period_label(sel, freq)}", height=380, margin=dict(t=60, b=10),
                          legend=dict(font=dict(size=10), orientation="h", y=-0.05))
        st.plotly_chart(fig, width="stretch")

    c1, c2 = st.columns(2)
    with c1:
        fig = go.Figure()
        for r, col in [("EBITDA Margin %", "#11998e"), ("Material Cost % of Revenue", "#f7971e"),
                       ("Employee Cost % of Revenue", "#7b2cbf")]:
            fig.add_scatter(x=x, y=sm.loc[r], name=r.replace(" of Revenue", ""), mode="lines+markers",
                            line=dict(color=col, width=2.5, shape="spline"), marker=dict(size=5))
        fig.update_layout(title="Key ratios (% of revenue)", height=330, margin=dict(t=60, b=10),
                          legend=dict(orientation="h", y=-0.3))
        st.plotly_chart(fig, width="stretch")
    with c2:
        bs = loader.bs_snapshot(d) if freq == "M" else None
        has_rec = bs is not None and len(bs) and "Trade Receivables" in bs.index.get_level_values(1)
        if freq == "M" and has_rec:
            rec = bs.xs("Trade Receivables", level=1).iloc[0].reindex(periods)
            rev = sm.loc["Revenue from Operations"]
            dso = (rec.values / rev.rolling(3, min_periods=1).mean().values) * 30
            fig = go.Figure(go.Scatter(x=x, y=dso, mode="lines", line=dict(color="#00b4d8", width=3, shape="spline"),
                                       fill="tozeroy", fillcolor="rgba(0,180,216,0.18)", name="DSO"))
            fig.add_hline(y=45, line_dash="dot", line_color=RED, annotation_text="45-day credit policy",
                          annotation_font_color=RED)
            fig.update_layout(title="Receivable days (DSO)", height=330, margin=dict(t=60, b=10), showlegend=False)
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("Receivable-days chart needs the Monthly view and a 'Trade Receivables' balance-sheet account.")

    st.markdown("#### 🌡️ Variance heatmap – how abnormal is each account? (history-based z-score)")
    z = cache(f"z_{freq}", lambda: variance.zscore_matrix(pl_acc, freq))
    zz = z.copy()
    zz.index = [f"{i[1]}" for i in z.index]
    zz.columns = x
    zz = zz.loc[:, zz.notna().any()]
    if zz.empty or zz.notna().sum().sum() == 0:
        st.info("The heatmap needs at least 15 months of history (or 5 quarters).")
        st.stop()
    show = zz.loc[zz.abs().max(axis=1).sort_values(ascending=False).index[:18]]
    fig = px.imshow(show.clip(-6, 6), color_continuous_scale=[[0, "#1e3c72"], [0.3, "#7fb3e6"], [0.5, "#fdfdfd"],
                                                              [0.7, "#f9a66c"], [1, "#c0392b"]],
                    zmin=-6, zmax=6, aspect="auto", labels=dict(color="z"))
    fig.update_xaxes(side="top")
    fig.update_layout(height=540, margin=dict(t=30, b=10))
    st.plotly_chart(fig, width="stretch")
    st.caption("Red = much higher than this account normally is for the period; blue = much lower. "
               "Seasonal moves (summer power cost, Diwali bonus) stay white because the model expects them.")

elif page == "🔍 Variance Analysis":
    need_data()
    st.title(f"Variance Analysis · {period_label(sel, freq)}")
    vt = get_variance()
    cs = variance.comparison_stats(vt)
    c1, c2, c3 = st.columns(3)
    c1.metric("Flagged by FinSight (history-based)", cs["smart_flags"])
    c2.metric("Flagged by fixed Excel rule (>10% MoM)", cs["excel_flags"])
    c3.metric("Excel-only flags (likely false alarms)", len(cs["excel_only"]))
    with st.expander("Why is this smarter than an Excel formula?"):
        st.markdown(
            "- A fixed rule flags every account that moved more than 10%. Seasonal accounts (power in summer, bonus in "
            "October, March sales) raise false alarms every year, and stable accounts (salaries, rent) can drift "
            "5-8% without being caught.\n"
            "- FinSight builds an **expected value** for each account from *its own history* (same period last year x "
            "recent growth) and a **normal range** from how much it usually deviates. Only moves outside that range "
            "are flagged.\n\n"
            f"**Excel-only (probably noise):** {', '.join(cs['excel_only']) or '-'}  \n"
            f"**Caught only by FinSight:** {', '.join(cs['smart_only']) or '-'}")

    show = vt.copy()
    for c in ["actual", "previous", "same_period_ly", "budget", "expected", "vs_expected"]:
        show[c] = L(show[c])
    only = st.toggle("Show only flagged accounts", value=True)
    if only:
        show = show[show.status != "Green"]
    st.dataframe(
        show[["status", "account_name", "reporting_head", "actual", "expected", "vs_expected_pct", "normal_band_pct",
              "z_score", "previous", "mom_pct", "same_period_ly", "yoy_pct", "budget", "budget_var_pct", "direction", "confidence", "note"]],
        hide_index=True, width="stretch", height=min(600, 60 + 35 * len(show)),
        column_config={
            "status": "Status", "account_name": "Account", "reporting_head": "Head",
            "actual": st.column_config.NumberColumn("Actual (L)", format="%.2f"),
            "expected": st.column_config.NumberColumn("Expected (L)", format="%.2f"),
            "vs_expected_pct": st.column_config.NumberColumn("vs Exp %", format="%.1f"),
            "normal_band_pct": st.column_config.NumberColumn("Normal ±%", format="%.1f"),
            "z_score": st.column_config.NumberColumn("z", format="%.1f"),
            "previous": st.column_config.NumberColumn("Prev (L)", format="%.2f"),
            "mom_pct": st.column_config.NumberColumn("MoM %" if freq == "M" else "QoQ %", format="%.1f"),
            "same_period_ly": st.column_config.NumberColumn("LY (L)", format="%.2f"),
            "yoy_pct": st.column_config.NumberColumn("YoY %", format="%.1f"),
            "budget": st.column_config.NumberColumn("Budget (L)", format="%.2f"),
            "budget_var_pct": st.column_config.NumberColumn("vs Bud %", format="%.1f"),
            "direction": "Direction", "confidence": "Confidence", "note": "Note"})

    st.divider()
    st.subheader("Drill-down & AI commentary")
    flagged = vt[vt.status != "Green"]
    options = (flagged if len(flagged) else vt).account_name.tolist()
    acc = st.selectbox("Account", options + [a for a in vt.account_name if a not in options])
    row = vt[vt.account_name == acc].iloc[0]
    code = row.account_code
    series = pl_acc.xs(code, level=0).iloc[0]
    exp = variance.expected_series(series, freq)
    fig = go.Figure()
    fig.add_scatter(x=[period_label(p, freq) for p in periods], y=L(exp * (1 + row.normal_band_pct / 100 * 2)),
                    line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=[period_label(p, freq) for p in periods], y=L(exp * (1 - row.normal_band_pct / 100 * 2)),
                    fill="tonexty", fillcolor="rgba(46,139,87,0.15)", line=dict(width=0), name="Normal range (±2σ)")
    fig.add_scatter(x=[period_label(p, freq) for p in periods], y=L(exp), name="Expected", line=dict(dash="dot", color=GREY))
    fig.add_scatter(x=[period_label(p, freq) for p in periods], y=L(series), name="Actual", line=dict(color=NAVY, width=3))
    fig.add_scatter(x=[period_label(sel, freq)], y=[L(row.actual)], mode="markers", marker=dict(size=14, color=STATUS_COLOR[row.status]),
                    name=row.status)
    fig.update_layout(title=f"{acc} (₹ lakh)", height=360, margin=dict(t=80, b=10), legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right"))
    st.plotly_chart(fig, width="stretch")

    drv = variance.drivers(d, code, sel, freq) if d.get("gl") is not None else None
    if drv:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Party-wise change vs previous period**")
            pc = drv["party_change"].copy()
            for c in ["current", "previous", "change"]:
                pc[c] = pc[c].map(loader.fmt_inr)
            st.dataframe(pc, hide_index=True, width="stretch")
            if drv["new_parties"]:
                st.caption("New parties: " + ", ".join(drv["new_parties"]))
        with c2:
            st.markdown("**Largest entries this period**")
            lg = drv["largest"].copy()
            lg["amount"] = lg["amount"].map(loader.fmt_inr)
            st.dataframe(lg, hide_index=True, width="stretch")
    ckey = f"comm_{freq}_{sel}_{code}"
    saved = st.session_state.get("commentaries", {}).get(f"{period_label(sel, freq)}|{acc}")
    if saved:
        st.success(f"**Saved commentary ({saved['decision']}):** {saved['text']}")
    if st.button("🤖 Generate commentary" if not saved else "🤖 Regenerate commentary", type="primary"):
        with st.spinner("Writing commentary..."):
            st.session_state[ckey] = ai_mod.variance_commentary(gem, row, drv, period_label(sel, freq))
    if ckey in st.session_state:
        txt, srcx = st.session_state[ckey]
        review_box("Variance commentary", acc, txt, srcx, ckey)

elif page == "📉 Trends & Forecast":
    need_data()
    st.title("Trends, Seasonality & Forecast")
    m_month = cache("plm_M", lambda: loader.pl_matrix(d, "account", "M"))
    ts = cache("trend_tbl", lambda: trends.summary_table(m_month))
    names = m_month.index.get_level_values(1).tolist()
    acc = st.selectbox("Account", names, index=names.index("Sales - Domestic") if "Sales - Domestic" in names else 0)
    s = m_month[m_month.index.get_level_values(1) == acc].iloc[0]
    if len(s) < 24:
        st.info(f"Only {len(s)} months loaded - forecasts use a simpler method until 24 months are available.")
    horizon = st.slider("Forecast horizon (months)", 1, 6, 3)
    fc = trends.forecast(s, horizon)
    x = [p.strftime("%b-%y") for p in s.index]
    xf = [p.strftime("%b-%y") for p in fc.index]
    fig = go.Figure()
    fig.add_scatter(x=xf + xf[::-1], y=list(L(fc.hi95)) + list(L(fc.lo95))[::-1], fill="toself",
                    fillcolor="rgba(31,78,121,0.10)", line=dict(width=0), name="95% band")
    fig.add_scatter(x=xf + xf[::-1], y=list(L(fc.hi80)) + list(L(fc.lo80))[::-1], fill="toself",
                    fillcolor="rgba(31,78,121,0.20)", line=dict(width=0), name="80% band")
    fig.add_scatter(x=x, y=L(s), name="Actual", line=dict(color=NAVY, width=3))
    if fc.attrs.get("fitted") is not None:
        fig.add_scatter(x=x, y=L(pd.Series(fc.attrs["fitted"])), name="Model fit", line=dict(color=GREY, dash="dot"))
    fig.add_scatter(x=[x[-1]] + xf, y=[L(s.iloc[-1])] + list(L(fc.forecast)), name="Forecast",
                    line=dict(color=AMBER, width=3, dash="dash"))
    fig.update_layout(title=f"{acc} - actual & forecast (₹ lakh)", height=420, margin=dict(t=90, b=10),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right"))
    fig.update_xaxes(categoryorder="array", categoryarray=x + xf)  # keep months in time order (forecast after actuals)
    st.plotly_chart(fig, width="stretch")
    bt = trends.backtest(s, 3)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Method", "Holt-Winters" if "Holt" in fc.attrs["method"] else "Seasonal naive")
    c2.metric("Back-test accuracy (last 3 m)", f"{100 - bt['mape']:.1f}%" if np.isfinite(bt["mape"]) else "n/a", help="100% - MAPE when the last 3 months are hidden from the model")
    g = trends.trend_growth(s)
    c3.metric("Underlying growth (annualised)", f"{g * 100:+.1f}%" if np.isfinite(g) else "-")
    c4.metric("Seasonality strength", f"{trends.seasonality_strength(s):.2f}", help="0 = none, 1 = strong")

    c1, c2 = st.columns([1, 1.3])
    with c1:
        prof = trends.seasonal_profile(s)
        fig = px.bar(x=prof.index, y=prof.values, title="Seasonal profile (1.00 = average month)",
                     color=prof.values, color_continuous_scale=["#2e86c1", "#f7f7f7", RED], range_color=[0.7, 1.3])
        fig.add_hline(y=1, line_dash="dot")
        fig.update_layout(height=330, margin=dict(t=50, b=10), coloraxis_showscale=False, xaxis_title="", yaxis_title="")
        st.plotly_chart(fig, width="stretch")
    with c2:
        st.markdown("**Forecast table (₹ lakh)**")
        ft = (fc[["forecast", "lo80", "hi80"]] / 1e5).round(2)
        ft.index = xf
        st.dataframe(ft, width="stretch")
        st.caption(f"Model: {fc.attrs['method']}")
    st.subheader("Seasonality & growth across all accounts")
    st.dataframe(ts, hide_index=True, width="stretch",
                 column_config={"annual_growth_pct": st.column_config.NumberColumn("Growth %/yr", format="%.1f"),
                                "seasonality_strength": st.column_config.ProgressColumn("Seasonality", min_value=0, max_value=1, format="%.2f"),
                                "peak_index": st.column_config.NumberColumn("Peak idx", format="%.2f"),
                                "low_index": st.column_config.NumberColumn("Low idx", format="%.2f")})

elif page == "🛡️ Audit Analytics":
    need_data()
    need_gl()
    st.title("Audit Analytics")
    gl = d["gl"]
    sc = get_scored()
    ds = get_dups()
    pats, rx = get_recurring()
    split_sum, split_rows = get_split()
    b = cache("benford", lambda: anomalies.benford(gl))
    c = st.columns(5)
    c[0].metric("High-risk entries", int(sc.is_anomaly.sum()))
    c[1].metric("Duplicate payments", ds["exact_groups"] + ds["fuzzy_pairs"], f"₹{loader.fmt_inr(ds['amount_at_risk'])} at risk", delta_color="off")
    c[2].metric("Missing recurring", 0 if rx.empty else int(rx.issue.str.startswith("MISSING").sum()))
    c[3].metric("Approval-limit clusters", 0 if split_sum.empty else int(split_sum.clustered.sum()))
    c[4].metric("Benford", b["verdict"].split(" ")[0], f"MAD {b['mad']:.4f}", delta_color="off")

    tabs = st.tabs(["⚠️ High-risk transactions", "🔁 Duplicate payments", "🕳️ Missing recurring entries",
                    "✂️ Approval-limit splitting", "🔢 Benford's Law"])
    with tabs[0]:
        st.caption("Each entry is scored by an **Isolation Forest** (unsupervised machine learning that isolates "
                   "unusual combinations of amount, timing, user, party and narration) blended 50/50 with audit "
                   "red-flag rules. Reasons are shown in plain English.")
        f1, f2 = st.columns([1, 2])
        top_n = f1.slider("Show top", 10, 100, 25)
        months = sorted(gl.month.unique())
        rng = f2.select_slider("Posting period", options=months, value=(months[0], months[-1]),
                               format_func=lambda p: p.strftime("%b-%y"))
        view = sc[(sc.month >= rng[0]) & (sc.month <= rng[1])].nlargest(top_n, "anomaly_score")
        st.dataframe(view[["anomaly_score", "ml_score", "rule_score", "date", "account_name", "party", "invoice_no",
                           "amount", "posted_by", "narration", "reasons"]], hide_index=True, width="stretch",
                     column_config={"date": "Date", "account_name": "Account", "party": "Party", "invoice_no": "Invoice",
                                    "posted_by": "User", "narration": "Narration", "reasons": "Why flagged",
                                    "anomaly_score": st.column_config.ProgressColumn("Risk", min_value=0, max_value=100, format="%.0f"),
                                    "ml_score": st.column_config.NumberColumn("ML", format="%.0f"),
                                    "rule_score": st.column_config.NumberColumn("Rules", format="%.0f"),
                                    "amount": st.column_config.NumberColumn("Amount", format="%.2f")})
        fig = px.scatter(sc.sample(min(3000, len(sc)), random_state=1), x="posting_datetime", y="amount",
                         color="anomaly_score", color_continuous_scale=["#d5e8d4", AMBER, RED], log_y=True,
                         hover_data=["account_name", "party", "posted_by"], title="All transactions by risk score")
        top = sc.nlargest(10, "anomaly_score")
        fig.add_scatter(x=top.posting_datetime, y=top.amount, mode="markers", marker=dict(size=13, color="rgba(0,0,0,0)",
                        line=dict(color=RED, width=2)), name="Top 10")
        fig.update_layout(height=380, margin=dict(t=50, b=10))
        st.plotly_chart(fig, width="stretch")
        pick = st.selectbox("Draft an audit observation for", view.apply(
            lambda r: f"{r.txn_id} | {r.date} | {r.account_name} | {r.party} | ₹{loader.fmt_inr(r.amount)}", axis=1).tolist())
        if st.button("🤖 Draft observation", key="obs_anom"):
            r = view[view.txn_id == pick.split(" | ")[0]].iloc[0]
            det = (f"Txn {r.txn_id} dated {r.date}, {r.account_name}, party {r.party}, invoice {r.invoice_no}, amount Rs "
                   f"{loader.fmt_inr(r.amount)}, posted by {r.posted_by} at {r.posting_datetime:%H:%M}, narration "
                   f"'{r.narration}'. Flags: {r.reasons}. Risk score {r.anomaly_score:.0f}/100.")
            st.session_state["res_obs_anom"] = (ai_mod.audit_observation(gem, "High-risk journal entry", det), pick)
        if "res_obs_anom" in st.session_state:
            (txt, srcx), item = st.session_state["res_obs_anom"]
            review_box("Audit observation", item, txt, srcx, "obs_anom_rb")

    with tabs[1]:
        st.markdown("**Exact duplicates** - same party, invoice number and amount")
        if len(ds["exact"]):
            st.dataframe(ds["exact"][["group", "txn_id", "date", "account_name", "party", "invoice_no", "amount", "posted_by"]],
                         hide_index=True, width="stretch")
        else:
            st.success("None")
        st.markdown("**Fuzzy duplicates** - party name / invoice written differently, same amount (rapidfuzz text similarity)")
        if len(ds["fuzzy"]):
            st.dataframe(ds["fuzzy"], hide_index=True, width="stretch")
        else:
            st.success("None")
        if len(ds["exact"]) or len(ds["fuzzy"]):
            if st.button("🤖 Draft observation", key="obs_dup"):
                det = []
                if len(ds["exact"]):
                    e = ds["exact"].iloc[0]
                    det.append(f"Exact duplicate: {e.party} invoice {e.invoice_no} Rs {loader.fmt_inr(e.amount)} booked twice")
                for f in ds["fuzzy"].head(3).itertuples():
                    det.append(f"Possible duplicate: '{f.party_a}' {f.invoice_a} ({f.date_a}) and '{f.party_b}' {f.invoice_b} "
                               f"({f.date_b}), Rs {loader.fmt_inr(f.amount)} each, {f.account}")
                st.session_state["res_obs_dup"] = ai_mod.audit_observation(gem, "Duplicate vendor payments", "; ".join(det))
            if "res_obs_dup" in st.session_state:
                txt, srcx = st.session_state["res_obs_dup"]
                review_box("Audit observation", "Duplicate payments", txt, srcx, "obs_dup_rb")

    with tabs[2]:
        st.caption(f"FinSight learned **{len(pats)} recurring monthly entries** (appear in ≥80% of months with stable "
                   "amounts) and checks every month for missing or unusual bookings - a cut-off / accrual control.")
        with st.expander("Learned recurring patterns"):
            st.dataframe(pats, hide_index=True, width="stretch")
        if rx.empty:
            st.success("No exceptions")
        else:
            show = rx.copy()
            show["month"] = show["month"].astype(str)
            st.dataframe(show, hide_index=True, width="stretch",
                         column_config={"expected": st.column_config.NumberColumn(format="%.0f"),
                                        "actual": st.column_config.NumberColumn(format="%.0f"),
                                        "deviation_pct": st.column_config.NumberColumn("Dev %", format="%.0f")})
            if st.button("🤖 Draft observation", key="obs_rec"):
                r = rx.iloc[0]
                det = (f"{r.account_name} payable to {r.party} (usually Rs {loader.fmt_inr(r.expected)} every month) "
                       f"- {r.issue} for {r.month.strftime('%b-%Y')}.")
                st.session_state["res_obs_rec"] = ai_mod.audit_observation(gem, "Missing provision / accrual", det)
            if "res_obs_rec" in st.session_state:
                txt, srcx = st.session_state["res_obs_rec"]
                review_box("Audit observation", "Missing recurring entry", txt, srcx, "obs_rec_rb")

    with tabs[3]:
        st.caption(f"Bills between 99% and 100% of the approval limit (₹{loader.fmt_inr(approval_limit)}), grouped by "
                   "party. A cluster (≥3 in 45 days) may indicate splitting of invoices to avoid approval.")
        if split_sum.empty:
            st.success("None")
        else:
            st.dataframe(split_sum, hide_index=True, width="stretch")
            p = st.selectbox("Bills for party", split_sum.party.tolist())
            st.dataframe(split_rows[split_rows.party == p][["date", "account_name", "invoice_no", "amount", "posted_by"]],
                         hide_index=True, width="stretch")
            fig = px.histogram(gl[(gl.amount > approval_limit * 0.8) & (gl.amount < approval_limit * 1.2)], x="amount", nbins=40,
                               title="Distribution of bill amounts around the approval limit")
            fig.add_vline(x=approval_limit, line_color=RED, line_dash="dash", annotation_text="Limit")
            fig.update_layout(height=300, margin=dict(t=50, b=10))
            st.plotly_chart(fig, width="stretch")

    with tabs[4]:
        st.caption("Naturally occurring amounts start with 1 about 30% of the time and with 9 under 5% (Benford's Law). "
                   "Large deviations can indicate fabricated or manipulated figures. Conformity per Nigrini MAD thresholds.")
        t = b["table"]
        fig = go.Figure()
        fig.add_bar(x=t.digit, y=t.observed_pct, name="Observed %", marker_color=[RED if s else NAVY for s in t.significant])
        fig.add_scatter(x=t.digit, y=t.expected_pct, name="Benford expected %", line=dict(color=AMBER, width=3))
        fig.update_layout(height=340, margin=dict(t=30, b=10), xaxis=dict(dtick=1), legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig, width="stretch")
        st.markdown(f"**{b['n']:,}** amounts · MAD **{b['mad']:.4f}** → **{b['verdict']}** · χ² = {b['chi2']:.1f}")
        st.markdown("**By account (≥100 entries)**")
        st.dataframe(cache("benford_by", lambda: anomalies.benford_by(gl)), hide_index=True, width="stretch")

elif page == "💬 Ask Your Financials":
    need_data()
    st.title("Ask Your Financials")
    st.caption("Ask in plain English. Gemini answers only from your loaded figures (P&L by account and month, "
               "top parties, audit findings). Numbers are not invented - if data is missing it will say so."
               + (f" Chat uses {gem.chat_models[0]} (separate free allowance from commentary)." if gem.online and getattr(gem, 'chat_models', None) else ""))
    if not gem.online:
        st.warning("Add your Gemini API key in the sidebar to use chat.")
    ex = ["Why did repairs go up in March 2026?", "Top 5 vendors by spend in FY 2025-26",
          "Compare Q4 FY26 with Q4 FY25 for revenue and EBITDA", "Which expenses grew faster than revenue this year?"]
    cols = st.columns(len(ex))
    clicked = None
    for c_, q in zip(cols, ex):
        if c_.button(q, width="stretch"):
            clicked = q
    hist = st.session_state.setdefault("chat", [])
    for h in hist:
        with st.chat_message(h["role"]):
            st.markdown(h["content"])
    q = st.chat_input("Ask a question about the financials...") or clicked
    if q:
        with st.chat_message("user"):
            st.markdown(q)
        ctx = ai_mod.build_context(d, q)
        findings = ""
        if d.get("gl") is not None:
            ds = get_dups()
            _, rx = get_recurring()
            sc = get_scored()
            findings = (f"Exact duplicates: {ds['exact'][['party','invoice_no','amount']].drop_duplicates().to_dict('records') if len(ds['exact']) else 'none'}\n"
                        f"Fuzzy duplicates: {ds['fuzzy'][['party_a','party_b','amount','date_a','date_b']].to_dict('records') if len(ds['fuzzy']) else 'none'}\n"
                        f"Missing recurring: {rx[rx.issue.str.startswith('MISSING')][['month','account_name','party','expected']].astype(str).to_dict('records') if len(rx) else 'none'}\n"
                        f"Top risk entries: {sc.nlargest(5,'anomaly_score')[['date','account_name','party','amount','reasons']].astype(str).to_dict('records')}")
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                ans, _ = ai_mod.chat(gem, q, ctx, hist, findings)
            st.markdown(ans)
        hist += [{"role": "user", "content": q}, {"role": "assistant", "content": ans}]
    if hist and st.button("Clear chat"):
        st.session_state["chat"] = []
        st.rerun()

elif page == "📝 Review & Report":
    need_data()
    st.title(f"Review & Report · {period_label(sel, freq)}")
    vt = get_variance()
    sm = cache(f"sum_{freq}", lambda: loader.pl_summary(d, freq))
    flagged = vt[vt.status != "Green"]
    kpis = {"Revenue (L)": round(L(sm.loc["Revenue from Operations", sel]), 2),
            "EBITDA (L)": round(L(sm.loc["EBITDA", sel]), 2),
            "EBITDA Margin %": round(sm.loc["EBITDA Margin %", sel], 1),
            "PBT (L)": round(L(sm.loc["Profit Before Tax", sel]), 2)}
    audit_counts, audit = {}, {}
    if d.get("gl") is not None:
        sc = get_scored()
        ds = get_dups()
        _, rx = get_recurring()
        split_sum, _ = get_split()
        pm = variance._period_months(sel, freq)
        rx_p = rx[rx.month.isin(pm)] if len(rx) else rx
        an = sc[sc.month.isin(pm) & sc.is_anomaly].sort_values("anomaly_score", ascending=False)
        audit_counts = dict(anomalies=len(an), duplicates=ds["exact_groups"] + ds["fuzzy_pairs"],
                            missing_recurring=0 if rx_p.empty else int(rx_p.issue.str.startswith("MISSING").sum()))
        audit = dict(anomalies=an, exact_dups=ds["exact"], fuzzy_dups=ds["fuzzy"],
                     missing=rx_p.assign(month=rx_p.month.astype(str)) if len(rx_p) else rx_p,
                     splitting=split_sum, benford=cache("benford", lambda: anomalies.benford(d["gl"])))

    st.subheader("1. Executive summary")
    ek = f"exec_{freq}_{sel}"
    if st.button("🤖 Draft executive summary", type="primary"):
        with st.spinner("Drafting..."):
            st.session_state[ek] = ai_mod.executive_summary(gem, company, period_label(sel, freq), kpis, flagged, audit_counts)
    if ek in st.session_state:
        txt, srcx = st.session_state[ek]
        review_box("Executive summary", period_label(sel, freq), txt, srcx, ek)

    st.subheader("2. Review trail (AI governance)")
    with st.expander("💾 Where is my work saved? / Resume an earlier review"):
        if st.session_state.get("ws_id"):
            st.markdown(f"Every decision is saved automatically to your **cloud workspace "
                        f"'{st.session_state['ws_name']}'** (Supabase database). Open the same workspace name and "
                        "passcode from the sidebar next time - on any device - to continue where you left off.")
        else:
            st.markdown(
                "Your work is currently kept **in this browser session only**. To keep it:\n"
                + ("- **Open a cloud workspace** in the sidebar (name + passcode) - decisions are then saved to the "
                   "database automatically and restored next time; or\n" if STORE.configured else "")
                + "- **Download the review log (CSV)** below and upload it here next time; and/or\n"
                "- **Build the MIS pack (Word)** - accepted commentary goes into the report.")
        up = st.file_uploader("Upload a review_log.csv saved earlier", type=["csv"], key="restore_log")
        if up is not None and st.button("Restore"):
            old_log = pd.read_csv(up).fillna("")
            missing = [c for c in report.LOG_COLS if c not in old_log.columns]
            if missing:
                st.error("This is not a FinSight review log (missing: " + ", ".join(missing) + ")")
            else:
                n = apply_rows(old_log.to_dict("records"))
                if st.session_state.get("ws_id") and STORE.configured:
                    ok = sum(STORE.save(st.session_state["ws_id"], dict(r, company=company))
                             for r in old_log[report.LOG_COLS].to_dict("records"))
                    st.session_state["ws_msg"] = f"Restored {n} entries; {ok} copied to your cloud workspace."
                st.success(f"Restored {n} log entries.")
                st.rerun()
    log = st.session_state.get("review_log", report.new_log())
    if log.empty:
        st.info("No AI outputs reviewed yet. Accept / edit / reject drafts on any page and they appear here. "
                "The trail is private to your session - download it before closing the browser.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("AI outputs reviewed", len(log))
        c2.metric("Accepted as-is", int((log.decision == "Accepted").sum()))
        c3.metric("Edited / rejected", int((log.decision != "Accepted").sum()))
        st.dataframe(log.iloc[::-1], hide_index=True, width="stretch")
        st.download_button("Download review log (CSV)", log.to_csv(index=False).encode(), "review_log.csv", "text/csv")

    st.subheader("3. MIS & audit pack")
    log_now = st.session_state.get("review_log", report.new_log())
    exec_txt = None
    if not log_now.empty:
        es = log_now[(log_now.module == "Executive summary") & (log_now.period == period_label(sel, freq)) &
                     (log_now.decision != "Rejected")]
        if len(es):
            exec_txt = es.iloc[-1].final_text
    if exec_txt is None:
        exec_txt = st.session_state.get(ek, ai_mod.executive_summary(None, company, period_label(sel, freq), kpis, flagged, audit_counts))[0]
        st.caption("Executive summary not yet accepted - the pack will include the current draft marked as such.")
        exec_txt = "[DRAFT - pending review]\n" + exec_txt
    comms = [c for c in st.session_state.get("commentaries", {}).values() if c.get("period") == period_label(sel, freq)]
    if st.button("📄 Build MIS pack (Word)"):
        with st.spinner("Building..."):
            buf = report.build_pack(company, period_label(sel, freq), freq, sm, vt, exec_txt, comms, audit,
                                    log_now, st.session_state.get("reviewer"))
        st.download_button("⬇️ Download MIS pack", buf, f"MIS_Pack_{period_label(sel, freq).replace(' ', '_')}.docx",
                           "application/vnd.openxmlformats-officedocument.wordprocessingml.document", type="primary")

st.sidebar.divider()
st.sidebar.caption("ICAI AICA Level-2 Capstone · Dummy data only · AI outputs reviewed by a CA before use")
