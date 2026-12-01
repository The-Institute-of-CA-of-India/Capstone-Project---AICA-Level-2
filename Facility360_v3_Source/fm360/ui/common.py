"""Shared UI helpers: cached data, formatting, verdict cards, action text."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fm import kpi, store   # noqa: E402

RAGC = {"RED": "#d64545", "AMBER": "#f0a202", "GREEN": "#1f9d55", "NO DATA": "#9aa5b1"}
RAG_BG = {"RED": "#fdecec", "AMBER": "#fff4dc", "GREEN": "#e6f6ec", "NO DATA": "#eef1f4"}

CSS = """
<style>
.block-container{padding-top:3.6rem;max-width:1500px}
[data-testid="stSidebar"]{background:#0e2238}
[data-testid="stSidebar"] *{color:#d7e3f2}
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"]{background:#1c4373;border-radius:8px}
[data-testid="stSidebar"] [data-baseweb="select"] > div{background:#fff}
[data-testid="stSidebar"] [data-baseweb="select"] *,[data-testid="stSidebar"] [data-baseweb="select"] input{opacity:1 !important;color:#0e2238 !important;-webkit-text-fill-color:#0e2238 !important}
div[data-testid="stMetric"]{background:#fff;border:1px solid #e3e8ef;border-radius:12px;padding:12px 14px;box-shadow:0 1px 2px rgba(14,34,56,.06)}
div[data-testid="stMetricLabel"] p{font-size:.78rem;color:#5b6b7f}
div[data-testid="stMetricValue"]{font-size:1.45rem !important}
div[data-testid="stMetricValue"]>div{overflow:visible !important;text-overflow:clip !important}
.pgtitle{font-size:1.7rem !important;font-weight:700 !important;color:#0e2238 !important;margin:0 !important;line-height:1.3}
.sub{color:#5b6b7f;font-size:.9rem;margin:2px 0 12px}
.verdict{border-radius:12px;padding:14px 18px;margin:6px 0 14px;border-left:6px solid #1f6feb;background:#eef5ff;color:#0e2238;font-size:1.02rem;line-height:1.5}
.verdict.RED{border-color:#d64545;background:#fdecec}.verdict.AMBER{border-color:#f0a202;background:#fff4dc}.verdict.GREEN{border-color:#1f9d55;background:#e6f6ec}
.verdict b{font-weight:700}
.todo{background:#fff;border:1px solid #e3e8ef;border-radius:10px;padding:10px 14px;margin:6px 0;font-size:.92rem}
.todo .tag{display:inline-block;padding:1px 9px;border-radius:10px;font-size:.72rem;font-weight:700;color:#fff;margin-right:8px}
.pill{display:inline-block;padding:2px 10px;border-radius:12px;font-size:.75rem;font-weight:700;color:#fff}
.small{color:#5b6b7f;font-size:.82rem}
[data-testid="stSidebar"] [data-testid="stSelectbox"] *{color:#0e2238 !important;-webkit-text-fill-color:#0e2238 !important;opacity:1 !important}
[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"]>div{background:#fff !important}
</style>
"""


def inr(x, unit="auto") -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "n/a"
    s = "-" if x < 0 else ""
    a = abs(float(x))
    if unit == "auto":
        unit = "Cr" if a >= 1e7 else ("L" if a >= 1e5 else "")
    if unit == "Cr":
        return f"{s}₹{a / 1e7:.2f} Cr"
    if unit == "L":
        return f"{s}₹{a / 1e5:.2f} L"
    return f"{s}₹{a:,.0f}"


def pct(x, dp=1) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{dp}f}%"


def header(title: str, sub: str = ""):
    st.markdown(f'<p class="pgtitle">{title}</p><p class="sub">{sub}</p>', unsafe_allow_html=True)


def verdict(text: str, tone: str = "BLUE"):
    st.markdown(f'<div class="verdict {tone}">{text}</div>', unsafe_allow_html=True)


def pill(r: str) -> str:
    return f'<span class="pill" style="background:{RAGC.get(r, "#999")}">{r}</span>'


def todo(tag: str, text: str, color: str):
    st.markdown(f'<div class="todo"><span class="tag" style="background:{color}">{tag}</span>{text}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------- data
@st.cache_resource
def _conn(token: int):
    c = store.connect()
    store.init(c)
    return c


def conn():
    return _conn(st.session_state.get("db_token", 0))


def reset_demo():
    st.cache_resource.clear()
    st.cache_data.clear()
    store.reset()
    st.session_state["db_token"] = st.session_state.get("db_token", 0) + 1
    st.session_state.pop("month", None)


@st.cache_data(show_spinner=False)
def _bundle(stamp: int):
    T = store.load(conn())
    return T, kpi.panel(T)


def data():
    return _bundle(store.stamp(conn()))


def touch():
    st.cache_data.clear()


def months() -> list[str]:
    T, P = data()
    return sorted(P[P.deployed_hc.notna()].month.unique())


def month() -> str:
    ms = months()
    m = st.session_state.get("month")
    return m if m in ms else ms[-1]


def prev_month(m: str | None = None) -> str | None:
    ms = months()
    m = m or month()
    i = ms.index(m)
    return ms[i - 1] if i > 0 else None


def card() -> pd.DataFrame:
    T, P = data()
    d = kpi.scorecard(P, T, month())
    return d[d.deployed_hc.notna()].reset_index(drop=True)


def pending_sites() -> pd.DataFrame:
    """Sites in the master that have no operating data this month (e.g. newly added clients)."""
    T, P = data()
    s = T["sites"]
    return s[~s.site_id.isin(card().site_id)].reset_index(drop=True)


def pf(m=None) -> dict:
    T, P = data()
    return kpi.portfolio(P, m or month())


def fmt_month(m: str) -> str:
    return pd.Period(m, "M").strftime("%B %Y")


# ---------------------------------------------------------------- derived text
def exit_reasons(T, site_id=None, upto=None) -> pd.DataFrame:
    e = T["employees"]
    e = e[e.exit_date.astype(str) != ""]
    if site_id:
        e = e[e.site_id == site_id]
    if upto:
        e = e[e.exit_date.str[:7] <= upto]
    return e.groupby("exit_reason").size().rename("leavers").reset_index().sort_values("leavers", ascending=False)


def worst_item(T, site_id, m) -> tuple[str, float] | None:
    c = T["consumption"]
    c = c[(c.site_id == site_id) & (c.month == m)].copy()
    if c.empty:
        return None
    c["over"] = (c.qty_used - c.std_qty) * c.unit_cost
    r = c.sort_values("over", ascending=False).iloc[0]
    return r["item"], float(r.qty_used / r.std_qty * 100 - 100)


def actions_for(r, fc_row, T, m) -> list[tuple[str, str, str]]:
    """(tag, text, colour) recommendations for one site-month row."""
    out = []
    if r.flag_shortage:
        out.append(("MANPOWER", f"Recruit or redeploy <b>{np.ceil(r.shortage_hc):.0f} heads</b>; each missing head costs about <b>{inr(r.rate_per_head)}</b> a month in lost billing "
                                f"(≈ {inr(r.shortage_hc * r.rate_per_head)} now).", "#d64545"))
    if fc_row is not None and fc_row.risk in ("HIGH", "MEDIUM") and not r.flag_shortage:
        out.append(("FORECAST", f"Shortage expected next month (≈{fc_row.projected_shortage:.1f} heads). Start hiring now.", "#f0a202"))
    if r.flag_attrition:
        er = exit_reasons(T, r.site_id, m)
        top = er.iloc[0].exit_reason if len(er) else "pay and conditions"
        out.append(("ATTRITION", f"{r.leavers:.0f} left this month ({r.attrition_pct:.1f}%). Top exit reason on record: <b>{top}</b>. Run stay-interviews and review pay / transport.", "#d64545"))
    if r.flag_ot:
        out.append(("OVERTIME", f"Overtime is {r.ot_pct:.0f}% of regular hours - a shortage being covered by tired staff. Hire to cut overtime and absenteeism ({r.absent_pct:.1f}%).", "#f0a202"))
    if r.flag_cons:
        wi = worst_item(T, r.site_id, m)
        out.append(("CONSUMABLES", f"Usage is <b>{r.cons_var_pct:.0f}% above standard</b> ({inr(r.cons_over)} over)" + (f"; worst item <b>{wi[0]}</b> (+{wi[1]:.0f}%)." if wi else "."), "#f0a202"))
    if r.flag_sla:
        out.append(("SLA", f"SLA compliance <b>{r.sla_pct:.0f}%</b> vs {r.sla_target:.0f}% target; {r.open_critical:.0f} critical complaint(s) still open. Expect penalties on the next invoice.", "#d64545"))
    if r.flag_margin and not pd.isna(r.margin_pct):
        need = r.direct_cost / 0.90
        out.append(("MARGIN", f"Gross margin {r.margin_pct:.1f}%. To earn 10% the invoice must be about <b>{(need / r.revenue - 1) * 100:+.0f}%</b> higher "
                              f"({inr(need - r.revenue)} a month) - or cut cost by the same amount.", "#d64545"))
    return out
