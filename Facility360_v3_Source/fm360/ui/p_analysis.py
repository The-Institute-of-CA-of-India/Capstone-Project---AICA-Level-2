"""The six analysis tabs. Every tab: verdict sentence -> KPI cards -> evidence -> table."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fm import charts, kpi
from ui import common as C
from ui.common import inr, pct

SPARK = st.column_config.LineChartColumn


def _ctx():
    T, P = C.data()
    d = C.card()
    return T, P, d, C.month(), C.prev_month()


def _spark(P, col, site_ids, upto):
    out = {}
    for s in site_ids:
        g = P[(P.site_id == s) & (P.month <= upto)].sort_values("month")
        out[s] = [None if pd.isna(v) else float(v) for v in g[col]]
    return out


def _delta(cur, prev, f=inr):
    return None if prev is None or pd.isna(prev) else f(cur - prev)


# ======================================================================= REVENUE
def revenue():
    T, P, d, m, pm = _ctx()
    t = C.pf()
    tp = C.pf(pm) if pm else None
    C.header("Revenue", f"What we billed, what we should have billed, and why the difference - {C.fmt_month(m)}")
    cv = d.contract_value.sum()
    short_loss = float((d.shortage_hc * d.rate_per_head).sum())
    pen = max(t["revenue_lost"] - short_loss, 0.0)
    lost_pct = t["revenue_lost"] / cv * 100
    top3 = d.sort_values("revenue", ascending=False).head(3)
    tone = "RED" if lost_pct > 5 else ("AMBER" if lost_pct > 2 else "GREEN")
    C.verdict(f"We billed <b>{inr(t['revenue'])}</b> in {C.fmt_month(m)}"
              + (f" ({'up' if t['revenue'] >= tp['revenue'] else 'down'} {inr(abs(t['revenue'] - tp['revenue']))} on last month)" if tp else "")
              + f", against a full contract value of <b>{inr(cv)}</b>. <b>{inr(t['revenue_lost'])}</b> ({lost_pct:.1f}%) leaked: about {inr(short_loss)} to manpower shortages "
                f"(clients bill only for heads deployed) and {inr(pen)} to SLA penalties. Our top 3 clients ({', '.join(top3.site_name.str.split().str[0])}) bring "
                f"<b>{top3.revenue.sum() / t['revenue'] * 100:.0f}%</b> of revenue.", tone)
    c = st.columns(5)
    c[0].metric("Revenue billed", inr(t["revenue"]), _delta(t["revenue"], tp and tp["revenue"]))
    c[1].metric("Full contract value", inr(cv))
    c[2].metric("Revenue leaked", inr(t["revenue_lost"]), f"{lost_pct:.1f}% of contract", delta_color="off")
    c[3].metric("Revenue per head", inr(t["revenue"] / t["deployed"]), help="Billed revenue / average deployed heads")
    c[4].metric("Clients billed", int(t["sites"]))
    a, b = st.columns([1.35, 1])
    a.plotly_chart(charts.contract_vs_billed(d), width="stretch")
    b.plotly_chart(charts.waterfall(["Contract value", "Shortage deductions", "SLA penalties", "Billed"], [cv, -short_loss, -pen, cv - short_loss - pen],
                                    "Where the contract value went (₹)", 420), width="stretch")
    tr = kpi.month_trend(P)
    fig = go.Figure([go.Bar(x=[charts.MONTH_LBL(x) for x in tr.month], y=tr.revenue / 1e5, name="Billed", marker_color=charts.BLUE),
                     go.Bar(x=[charts.MONTH_LBL(x) for x in tr.month], y=tr.revenue_lost / 1e5, name="Leaked", marker_color="#d64545")])
    fig.update_layout(barmode="stack")
    fig.update_yaxes(title="₹ lakh")
    st.plotly_chart(charts.base(fig, "Billed revenue and leakage by month (₹ lakh)", 300), width="stretch")
    st.subheader("Client revenue table")
    sp = _spark(P, "revenue", d.site_id, m)
    t_ = d.assign(share=d.revenue / d.revenue.sum() * 100, leak_pct=d.revenue_lost / d.contract_value * 100, trend=d.site_id.map(sp))
    st.dataframe(t_[["site_name", "rating", "industry", "contract_value", "revenue", "revenue_lost", "leak_pct", "share", "revenue_per_head", "trend"]].sort_values("revenue", ascending=False),
                 hide_index=True, width="stretch", column_config={
                     "site_name": "Client", "rating": "Health", "industry": "Industry", "contract_value": st.column_config.NumberColumn("Contract value", format="₹%d"),
                     "revenue": st.column_config.NumberColumn("Billed", format="₹%d"), "revenue_lost": st.column_config.NumberColumn("Leaked", format="₹%d"),
                     "leak_pct": st.column_config.ProgressColumn("Leak % of contract", min_value=0, max_value=25, format="%.1f%%"),
                     "share": st.column_config.NumberColumn("Share of revenue", format="%.1f%%"), "revenue_per_head": st.column_config.NumberColumn("Revenue / head", format="₹%d"),
                     "trend": SPARK("Billed (Jun→)")})
    st.caption("Leakage = full contract value − billed. Shortage deductions ≈ missing heads × rate per head; the rest is treated as SLA penalty. All amounts ex-GST.")


# ======================================================================= MARGIN
def margin():
    T, P, d, m, pm = _ctx()
    t = C.pf()
    C.header("Gross Margin & Profitability", f"Is each client actually worth keeping? - {C.fmt_month(m)}")
    loss = d[d.margin_pct < 0]
    thin = d[(d.margin_pct >= 0) & (d.margin_pct < 8)]
    core = d[d.margin_pct >= 8]
    tone = "RED" if len(loss) else ("AMBER" if len(thin) else "GREEN")
    C.verdict(f"Portfolio gross margin is <b>{pct(t['margin_pct'])}</b> ({inr(t['gross_margin'])} on {inr(t['revenue'])}). "
              f"<b>{len(core)}</b> clients earn 8% or more and make {inr(core.gross_margin.sum())}; <b>{len(thin)}</b> are thin (under 8%); "
              f"<b>{len(loss)}</b> lose money ({', '.join(loss.site_name.str.split().str[:2].str.join(' '))}) - together <b>{inr(loss.gross_margin.sum())}</b> a month. "
              f"Fixing or repricing those {len(loss)} clients is worth more than any new sale.", tone)
    tp = C.pf(pm) if pm else None
    c = st.columns(5)
    c[0].metric("Gross margin", inr(t["gross_margin"]), _delta(t["gross_margin"], tp and tp["gross_margin"]))
    c[1].metric("Margin %", pct(t["margin_pct"]), None if not tp else f"{t['margin_pct'] - tp['margin_pct']:+.1f} pts", delta_color="normal")
    c[2].metric("Best client", d.sort_values("margin_pct").iloc[-1].site_name.split()[0], pct(d.margin_pct.max()), delta_color="off")
    c[3].metric("Worst client", d.sort_values("margin_pct").iloc[0].site_name.split()[0], pct(d.margin_pct.min()), delta_color="off")
    c[4].metric("Loss-making clients", len(loss), inr(loss.gross_margin.sum()) if len(loss) else None, delta_color="inverse")
    a, b = st.columns(2)
    a.plotly_chart(charts.hbar(d, "site_name", "margin_pct", "Gross margin % by client", threshold=8, thr_label="8% threshold", unit="%"), width="stretch")
    b.plotly_chart(charts.margin_quadrant(d), width="stretch")
    a, b = st.columns([1.5, 1])
    a.plotly_chart(charts.cost_structure(d), width="stretch")
    if pm:
        both = P[P.month.isin([pm, m]) & P.deployed_hc.notna()]
        ok = both.groupby("site_id").month.nunique()
        both = both[both.site_id.isin(ok[ok == 2].index)]
        g = both.groupby("month")[["revenue", "labour_cost", "cons_cost", "other_direct", "gross_margin"]].sum()
        vals = [g.loc[pm, "gross_margin"], g.loc[m, "revenue"] - g.loc[pm, "revenue"], -(g.loc[m, "labour_cost"] - g.loc[pm, "labour_cost"]),
                -(g.loc[m, "cons_cost"] - g.loc[pm, "cons_cost"]), -(g.loc[m, "other_direct"] - g.loc[pm, "other_direct"]), g.loc[m, "gross_margin"]]
        b.plotly_chart(charts.waterfall([f"Margin {charts.MONTH_LBL(pm)}", "Revenue", "Labour", "Consumables", "Other direct", f"Margin {charts.MONTH_LBL(m)}"], vals, "What moved gross margin (₹)", 420), width="stretch")
    piv = P[P.deployed_hc.notna()].merge(T["sites"][["site_id", "site_name"]], on="site_id").pivot(index="site_name", columns="month", values="margin_pct")
    piv = piv.loc[d.sort_values("margin_pct", ascending=False).site_name]
    st.plotly_chart(charts.heatmap(piv, "Gross margin % by client and month", scale="RdYlGn", zmid=8, fmt="%{z:.0f}", cb_title="%"), width="stretch")
    st.subheader("Client verdicts")
    sp = _spark(P, "margin_pct", d.site_id, m)
    need = ((d.direct_cost / 0.90) / d.revenue - 1) * 100
    t_ = d.assign(trend=d.site_id.map(sp), reprice=need.clip(lower=0))
    st.dataframe(t_[["site_name", "rating", "revenue", "gross_margin", "margin_pct", "reprice", "trend", "verdict"]].sort_values("margin_pct"), hide_index=True, width="stretch", column_config={
        "site_name": "Client", "rating": "Health", "revenue": st.column_config.NumberColumn("Revenue", format="₹%d"), "gross_margin": st.column_config.NumberColumn("Gross margin", format="₹%d"),
        "margin_pct": st.column_config.NumberColumn("Margin %", format="%.1f%%"), "reprice": st.column_config.NumberColumn("Price rise for 10%", format="%.0f%%", help="Invoice increase needed to reach 10% gross margin at current cost"),
        "trend": SPARK("Margin % (Jun→)"), "verdict": "Verdict"})
    st.caption("Gross margin = invoiced revenue − labour − consumables (actual cost) − other direct cost (incl. recruitment & training). It is a management measure, before head-office overheads and not audited profit.")


# ======================================================================= MANPOWER SHORTAGE
def shortage():
    T, P, d, m, pm = _ctx()
    t = C.pf()
    fc = kpi.forecast(P, T, m).merge(T["sites"][["site_id", "site_name"]], on="site_id")
    C.header("Manpower Shortages", f"Who is short today - and who will be short next month - {C.fmt_month(m)}")
    short = d[d.flag_shortage]
    hi = fc[fc.risk == "HIGH"]
    at_risk = fc.billing_at_risk.sum()
    lost_now = float((d.shortage_hc * d.rate_per_head).sum())
    tone = "RED" if len(short) else ("AMBER" if len(hi) else "GREEN")
    nm = lambda x: ", ".join(x.site_name.str.split().str[:2].str.join(" "))  # noqa: E731
    C.verdict(f"<b>{len(short)}</b> of {len(d)} clients are short of manpower right now ({nm(short) or 'none'}): <b>{t['shortage_hc']:.0f} heads</b> missing in total, costing about <b>{inr(lost_now)}</b> a month in billing. "
              f"Based on the last 3 months' leaver and joiner run-rate, <b>{len(hi)}</b> clients ({nm(hi) or 'none'}) will be short by 8%+ next month, putting <b>{inr(at_risk)}</b> of monthly billing at risk.", tone)
    c = st.columns(5)
    c[0].metric("Contracted heads", f"{t['contracted']:.0f}")
    c[1].metric("Deployed (avg)", f"{t['deployed']:.1f}", f"{t['deployed'] - t['contracted']:.1f}", delta_color="inverse")
    c[2].metric("Shortage", pct(t["shortage_pct"]), f"{t['shortage_hc']:.0f} heads", delta_color="off")
    c[3].metric("Billing lost to shortage", inr(lost_now))
    c[4].metric("At risk next month", inr(at_risk), f"{len(hi)} clients HIGH", delta_color="off")
    a, b = st.columns(2)
    a.plotly_chart(charts.headcount_bullet(d), width="stretch")
    fcs = fc.assign(rating=fc.risk.map({"HIGH": "RED", "MEDIUM": "AMBER", "LOW": "GREEN"}))
    b.plotly_chart(charts.hbar(fcs, "site_name", "projected_shortage_pct", "Forecast shortage next month (% of contract)", fmt="{:.1f}", threshold=5, thr_label="5% threshold", unit="%"), width="stretch")
    piv = P[P.deployed_hc.notna()].merge(T["sites"][["site_id", "site_name"]], on="site_id").pivot(index="site_name", columns="month", values="shortage_pct")
    piv = piv.loc[d.sort_values("shortage_pct", ascending=False).site_name]
    st.plotly_chart(charts.heatmap(piv, "Shortage % by client and month (is it getting better or worse?)", scale="YlOrRd", fmt="%{z:.0f}", cb_title="%"), width="stretch")
    st.subheader("Why they run short: leavers vs hiring")
    t_ = d.merge(fc[["site_id", "exp_leavers", "exp_joiners", "projected_hc", "projected_shortage", "billing_at_risk", "risk"]], on="site_id", how="left")
    t_["trend"] = t_.site_id.map(_spark(P, "shortage_pct", t_.site_id, m))
    st.dataframe(t_[["site_name", "rating", "contracted_hc", "deployed_hc", "shortage_hc", "shortage_pct", "exp_leavers", "exp_joiners", "projected_shortage", "billing_at_risk", "risk", "trend"]].sort_values("shortage_pct", ascending=False),
                 hide_index=True, width="stretch", column_config={
                     "site_name": "Client", "rating": "Health", "contracted_hc": st.column_config.NumberColumn("Contracted", format="%.0f"), "deployed_hc": st.column_config.NumberColumn("Deployed", format="%.1f"),
                     "shortage_hc": st.column_config.NumberColumn("Short (heads)", format="%.1f"), "shortage_pct": st.column_config.ProgressColumn("Short %", min_value=0, max_value=35, format="%.1f%%"),
                     "exp_leavers": st.column_config.NumberColumn("Expected leavers / mo", format="%.1f"), "exp_joiners": st.column_config.NumberColumn("Expected joiners / mo", format="%.1f"),
                     "projected_shortage": st.column_config.NumberColumn("Next-month short", format="%.1f"), "billing_at_risk": st.column_config.NumberColumn("Billing at risk", format="₹%d"),
                     "risk": "Risk", "trend": SPARK("Short % (Jun→)")})
    st.caption("Forecast = current deployed − expected leavers + expected joiners, using each client's 3-month average. It is a run-rate estimate, not a guarantee.")


# ======================================================================= ATTRITION
def attrition():
    T, P, d, m, pm = _ctx()
    t = C.pf()
    tr = kpi.month_trend(P)
    C.header("Attrition", f"Who is leaving, from where, and why - {C.fmt_month(m)}")
    ann = t["attrition_pct"] * 12
    hi = d[d.flag_attrition]
    cost = t["joiners"] * kpi.RECRUIT_COST
    er = C.exit_reasons(T, None, m)
    top = er.iloc[0] if len(er) else None
    tone = "RED" if t["attrition_pct"] > 4 else ("AMBER" if t["attrition_pct"] > 3 else "GREEN")
    C.verdict(f"<b>{t['leavers']:.0f}</b> staff left in {C.fmt_month(m)} - monthly attrition <b>{pct(t['attrition_pct'])}</b> (about <b>{ann:.0f}% a year</b>). "
              f"<b>{len(hi)}</b> clients are above the 3% monthly threshold ({', '.join(hi.site_name.str.split().str[:2].str.join(' ')) or 'none'}). "
              + (f"The most common recorded reason is <b>{top.exit_reason}</b> ({top.leavers / er.leavers.sum() * 100:.0f}% of all exits to date). " if top is not None else "")
              + f"Replacing leavers cost roughly <b>{inr(cost)}</b> this month in recruitment and training (₹{kpi.RECRUIT_COST:,} per joiner, an assumption) - before counting lost billing.", tone)
    c = st.columns(5)
    c[0].metric("Leavers", f"{t['leavers']:.0f}")
    c[1].metric("Joiners", f"{t['joiners']:.0f}")
    c[2].metric("Attrition (month)", pct(t["attrition_pct"]), f"{ann:.0f}% annualised", delta_color="off")
    c[3].metric("Replacement cost", inr(cost))
    c[4].metric("Clients above 3%", len(hi), delta_color="off")
    a, b = st.columns(2)
    a.plotly_chart(charts.hbar(d, "site_name", "attrition_pct", "Attrition % this month by client", threshold=3, thr_label="3% threshold", unit="%"), width="stretch")
    b.plotly_chart(charts.joiners_leavers(tr), width="stretch")
    piv = P[P.deployed_hc.notna()].merge(T["sites"][["site_id", "site_name"]], on="site_id").pivot(index="site_name", columns="month", values="attrition_pct")
    piv = piv.loc[d.sort_values("attrition_pct", ascending=False).site_name]
    a, b = st.columns([1.5, 1])
    a.plotly_chart(charts.heatmap(piv, "Attrition % by client and month", scale="YlOrRd", fmt="%{z:.0f}", cb_title="%"), width="stretch")
    sel = b.selectbox("Exit reasons for", ["All clients"] + sorted(T["sites"].site_name), key="attr_site")
    sid = None if sel == "All clients" else T["sites"].set_index("site_name").loc[sel, "site_id"]
    er2 = C.exit_reasons(T, sid, m)
    if len(er2):
        fig = go.Figure(go.Bar(y=er2.exit_reason[::-1], x=er2.leavers[::-1], orientation="h", marker_color=charts.ORANGE, text=er2.leavers[::-1], textposition="outside", cliponaxis=False))
        b.plotly_chart(charts.base(fig, "Why people leave (Jun to date)", 360, legend=False), width="stretch")
    e = T["employees"]
    e = e[e.exit_date.astype(str) != ""].copy()
    e["tenure_m"] = (pd.to_datetime(e.exit_date) - pd.to_datetime(e.join_date)).dt.days / 30.4
    early = (e.tenure_m < 6).mean() * 100 if len(e) else np.nan
    st.info(f"**Early attrition:** {early:.0f}% of leavers since June had under 6 months' service - a sign of weak induction or pay-offer mismatch at the sites where it clusters.")
    st.subheader("Recent leavers")
    r = e[e.exit_date.str[:7] == m].merge(T["sites"][["site_id", "site_name"]], on="site_id").sort_values("exit_date", ascending=False)
    st.dataframe(r[["site_name", "emp_name", "designation", "join_date", "exit_date", "tenure_m", "exit_reason"]], hide_index=True, width="stretch", column_config={
        "site_name": "Client", "emp_name": "Employee", "designation": "Role", "join_date": "Joined", "exit_date": "Left", "tenure_m": st.column_config.NumberColumn("Months of service", format="%.1f"), "exit_reason": "Reason"})
    st.caption("Attrition % = leavers in the month ÷ average deployed heads. Employee names are fictional.")


# ======================================================================= CONSUMPTION
def consumption():
    T, P, d, m, pm = _ctx()
    t = C.pf()
    C.header("Consumables", f"Are sites using more cleaning material than the standard? - {C.fmt_month(m)}")
    cons = T["consumption"]
    cm = cons[cons.month == m].copy()
    cm["over"] = (cm.qty_used - cm.std_qty) * cm.unit_cost
    cm["var_pct"] = (cm.qty_used / cm.std_qty - 1) * 100
    items = cm.groupby("item").agg(over=("over", "sum"), std=("std_qty", "sum"), used=("qty_used", "sum")).assign(var_pct=lambda x: (x.used / x["std"] - 1) * 100).sort_values("over", ascending=False)
    hi = d[d.flag_cons]
    tone = "RED" if len(hi) >= 3 else ("AMBER" if len(hi) else "GREEN")
    std_tot = d.std_cost.sum()
    C.verdict(f"Consumables cost <b>{inr(d.cons_cost.sum())}</b> against a standard of {inr(std_tot)} - <b>{inr(t['cons_over'])}</b> ({t['cons_over'] / std_tot * 100:+.1f}%) over. "
              f"<b>{len(hi)}</b> clients run more than 8% over standard ({', '.join(hi.site_name.str.split().str[:2].str.join(' ')) or 'none'}). "
              f"The biggest overspend item is <b>{items.index[0]}</b> ({inr(items.over.iloc[0])} over, {items.var_pct.iloc[0]:+.0f}%).", tone)
    c = st.columns(4)
    c[0].metric("Consumables cost", inr(d.cons_cost.sum()))
    c[1].metric("Standard cost", inr(std_tot))
    c[2].metric("Over standard", inr(t["cons_over"]), f"{t['cons_over'] / std_tot * 100:+.1f}%", delta_color="inverse")
    c[3].metric("Clients over 8%", len(hi), delta_color="off")
    a, b = st.columns(2)
    a.plotly_chart(charts.hbar(d, "site_name", "cons_var_pct", "Usage vs standard (%) by client", threshold=8, thr_label="8% threshold", unit="%", fmt="{:+.1f}"), width="stretch")
    piv = cm.merge(T["sites"][["site_id", "site_name"]], on="site_id").pivot(index="site_name", columns="item", values="var_pct").loc[d.sort_values("cons_var_pct", ascending=False).site_name]
    fig = go.Figure(go.Heatmap(z=piv.values, x=list(piv.columns), y=list(piv.index), colorscale="RdYlGn_r", zmid=0, texttemplate="%{z:.0f}", hovertemplate="%{y} · %{x}: %{z:.1f}%<extra></extra>", colorbar=dict(title="%", thickness=10)))
    fig.update_yaxes(autorange="reversed")
    b.plotly_chart(charts.base(fig, "Which item, at which client? (% over standard)", max(340, 32 * len(piv) + 100), legend=False), width="stretch")
    tr = kpi.month_trend(P)
    allp = P[P.deployed_hc.notna()].groupby("month")[["std_cost", "cons_cost"]].sum().reset_index()
    fig = go.Figure([go.Scatter(x=[charts.MONTH_LBL(x) for x in allp.month], y=allp.std_cost / 1e5, name="Standard", mode="lines+markers", line=dict(color=charts.GREY, width=2.5)),
                     go.Scatter(x=[charts.MONTH_LBL(x) for x in allp.month], y=allp.cons_cost / 1e5, name="Actual", mode="lines+markers", line=dict(color=charts.ORANGE, width=2.5))])
    fig.update_yaxes(title="₹ lakh")
    st.plotly_chart(charts.base(fig, "Consumables: actual vs standard (₹ lakh)", 300), width="stretch")
    st.subheader("Overspend by client")
    wi = {s: C.worst_item(T, s, m) for s in d.site_id}
    t_ = d.assign(worst=[f"{wi[s][0]} (+{wi[s][1]:.0f}%)" if wi[s] else "" for s in d.site_id], trend=d.site_id.map(_spark(P, "cons_var_pct", d.site_id, m)))
    st.dataframe(t_[["site_name", "rating", "std_cost", "cons_cost", "cons_over", "cons_var_pct", "worst", "trend"]].sort_values("cons_over", ascending=False), hide_index=True, width="stretch", column_config={
        "site_name": "Client", "rating": "Health", "std_cost": st.column_config.NumberColumn("Standard", format="₹%d"), "cons_cost": st.column_config.NumberColumn("Actual", format="₹%d"),
        "cons_over": st.column_config.NumberColumn("Over standard", format="₹%d"), "cons_var_pct": st.column_config.NumberColumn("Var %", format="%+.1f%%"), "worst": "Worst item", "trend": SPARK("Var % (Jun→)")})
    st.caption("Standard = contracted headcount × agreed monthly usage per head; actual valued at the same unit cost. A variance is an exception to investigate (usage, theft, wastage, occupancy), not proof of loss.")


# ======================================================================= COMPLAINTS
def complaints():
    T, P, d, m, pm = _ctx()
    t = C.pf()
    C.header("Complaints & SLA", f"Service quality against the contract target - {C.fmt_month(m)}")
    k = T["complaints"].copy()
    k["month"] = k.opened_at.str[:7]
    km = k[k.month == m].merge(T["sites"][["site_id", "site_name"]], on="site_id")
    miss = d[d.flag_sla]
    short_loss = (d.shortage_hc * d.rate_per_head)
    pen = (d.revenue_lost - short_loss).clip(lower=0)
    tone = "RED" if len(miss) >= 3 else ("AMBER" if len(miss) else "GREEN")
    C.verdict(f"<b>{t['complaints']:.0f}</b> complaints logged in {C.fmt_month(m)}; SLA compliance is <b>{pct(t['sla_pct'])}</b> against a 90% contract target. "
              f"<b>{len(miss)}</b> clients are below target ({', '.join(miss.site_name.str.split().str[:2].str.join(' ')) or 'none'}) and <b>{t['open_critical']:.0f}</b> critical complaints are still open. "
              f"SLA penalties are costing about <b>{inr(pen.sum())}</b> a month.", tone)
    c = st.columns(5)
    c[0].metric("Complaints", f"{t['complaints']:.0f}")
    c[1].metric("SLA compliance", pct(t["sla_pct"]), f"{t['sla_pct'] - 90:+.1f} pts vs 90%", delta_color="normal")
    c[2].metric("Critical complaints", int((km.severity == "Critical").sum()))
    c[3].metric("Open critical", f"{t['open_critical']:.0f}", delta_color="off")
    c[4].metric("Est. SLA penalty", inr(pen.sum()))
    a, b = st.columns(2)
    a.plotly_chart(charts.hbar(d, "site_name", "sla_pct", "SLA compliance % by client", threshold=90, thr_label="90% target", unit="%", fmt="{:.0f}"), width="stretch")
    sev = km.groupby(["site_name", "severity"]).size().reset_index(name="n")
    order = d.sort_values("complaints", ascending=True).site_name.tolist()
    fig = go.Figure()
    for s, col in [("Critical", "#d64545"), ("High", "#f2994a"), ("Medium", "#f2c94c"), ("Low", "#9ec9f3")]:
        x = sev[sev.severity == s].set_index("site_name").reindex(order).n.fillna(0)
        fig.add_trace(go.Bar(y=order, x=x, name=s, orientation="h", marker_color=col))
    fig.update_layout(barmode="stack")
    b.plotly_chart(charts.base(fig, "Complaints by client and severity", max(340, 32 * len(order) + 100)), width="stretch")
    a, b = st.columns(2)
    cat = km.groupby("category").size().sort_values()
    fig = go.Figure(go.Bar(y=cat.index, x=cat.values, orientation="h", marker_color=charts.BLUE, text=cat.values, textposition="outside", cliponaxis=False))
    a.plotly_chart(charts.base(fig, "What customers complain about", 300, legend=False), width="stretch")
    tr = kpi.month_trend(P)
    fig = go.Figure(go.Scatter(x=[charts.MONTH_LBL(x) for x in tr.month], y=tr.sla_pct, mode="lines+markers", line=dict(color=charts.BLUE, width=3)))
    fig.add_hline(y=90, line_dash="dash", line_color=charts.MUTED, annotation_text="90% target", annotation_position="top left")
    fig.update_yaxes(range=[60, 100], title="SLA %")
    b.plotly_chart(charts.base(fig, "SLA compliance trend (all clients)", 300, legend=False), width="stretch")
    st.subheader("Critical complaints still open at month end")
    k["opened_at_dt"] = pd.to_datetime(k.opened_at)
    me = pd.Period(m, "M").end_time
    op = k[(k.month == m) & (k.severity == "Critical") & ((k.closed_at == "") | (pd.to_datetime(k.closed_at.replace("", pd.NA)) > me))].merge(T["sites"][["site_id", "site_name"]], on="site_id")
    if op.empty:
        st.success("No critical complaints are open.")
    else:
        st.dataframe(op[["complaint_id", "site_name", "category", "opened_at", "sla_hours"]], hide_index=True, width="stretch")
    st.subheader("Client table")
    t_ = d.assign(penalty=pen.values, trend=d.site_id.map(_spark(P, "sla_pct", d.site_id, m)))
    st.dataframe(t_[["site_name", "rating", "complaints", "critical", "open_critical", "sla_pct", "sla_target", "penalty", "trend"]].sort_values("sla_pct"), hide_index=True, width="stretch", column_config={
        "site_name": "Client", "rating": "Health", "complaints": st.column_config.NumberColumn("Complaints", format="%d"), "critical": st.column_config.NumberColumn("Critical", format="%d"),
        "open_critical": st.column_config.NumberColumn("Open critical", format="%d"), "sla_pct": st.column_config.ProgressColumn("SLA %", min_value=0, max_value=100, format="%.0f%%"),
        "sla_target": st.column_config.NumberColumn("Target %", format="%.0f"), "penalty": st.column_config.NumberColumn("Est. penalty", format="₹%d"), "trend": SPARK("SLA % (Jun→)")})
    st.caption("SLA % = complaints resolved within the agreed time ÷ complaints due. Estimated penalty = revenue leakage not explained by manpower shortage.")
