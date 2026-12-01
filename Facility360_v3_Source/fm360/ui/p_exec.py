"""Management pages: Overview, Goa site map, Client 360."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fm import charts, kpi
from ui import common as C
from ui.common import inr, pct


def _ctx():
    T, P = C.data()
    return T, P, C.card(), C.month(), C.prev_month()


def overview():
    T, P, d, m, pm = _ctx()
    t = C.pf()
    tp = C.pf(pm) if pm else None
    C.header("Management Overview", f"Facility management portfolio - {len(d)} client sites across Goa - {C.fmt_month(m)}")
    g, a, r = d[d.rating == "GREEN"], d[d.rating == "AMBER"], d[d.rating == "RED"]
    loss = r[r.gross_margin < 0].gross_margin.sum() + a[a.gross_margin < 0].gross_margin.sum()
    margin_if = (t["gross_margin"] - loss) / t["revenue"] * 100
    C.verdict(f"{C.fmt_month(m)}: we billed <b>{inr(t['revenue'])}</b> and made a gross margin of <b>{inr(t['gross_margin'])} ({pct(t['margin_pct'])})</b>. "
              f"<b>{len(g)} GREEN</b> clients earn {inr(g.gross_margin.sum())} ({pct(g.gross_margin.sum() / g.revenue.sum() * 100)}); <b>{len(a)} AMBER</b> earn {inr(a.gross_margin.sum())}; "
              f"<b>{len(r)} RED</b> clients {'lose' if r.gross_margin.sum() < 0 else 'earn'} {inr(abs(r.gross_margin.sum()))}. "
              f"If loss-making sites merely broke even, portfolio margin would be <b>{pct(margin_if)}</b>. We are <b>{t['shortage_hc']:.0f} heads</b> short of contract and attrition runs at <b>{pct(t['attrition_pct'])}</b> a month.",
              "RED" if len(r) else "AMBER" if len(a) else "GREEN")
    c = st.columns(6)
    c[0].metric("Revenue", inr(t["revenue"]), C_delta(t, tp, "revenue"))
    c[1].metric("Gross margin", inr(t["gross_margin"]), None if not tp else f"{t['margin_pct'] - tp['margin_pct']:+.1f} pts ({pct(t['margin_pct'])})", delta_color="normal")
    c[2].metric("Manpower filled", pct(t["deployed"] / t["contracted"] * 100), f"{t['shortage_hc']:.0f} heads short", delta_color="inverse")
    c[3].metric("Attrition / month", pct(t["attrition_pct"]), f"{t['leavers']:.0f} left, {t['joiners']:.0f} joined", delta_color="off")
    c[4].metric("SLA compliance", pct(t["sla_pct"]), f"{t['open_critical']:.0f} critical open", delta_color="off")
    c[5].metric("Consumables over std", inr(t["cons_over"]), delta_color="off")
    a_, b_ = st.columns([1.1, 1])
    a_.plotly_chart(charts.hbar(d, "site_name", "gross_margin", "Profit pool: gross margin by client (₹ this month)", fmt="{:,.0f}", h=440), width="stretch")
    b_.markdown("**Where our clients are** (colour = health)")
    off = d.assign()
    b_.plotly_chart(charts.goa_map(d, labels=False, height=420, pending=C.pending_sites()), width="stretch")
    st.subheader("What needs management attention")
    T_ = T
    fc = kpi.forecast(P, T, m).set_index("site_id")
    for row in d[d.rating.isin(["RED", "AMBER"])].itertuples():
        col = C.RAGC[row.rating]
        C.todo(row.rating, f"<b>{row.site_name}</b> ({row.locality}) · margin {pct(row.margin_pct)} · {row.issues}.<br><span class='small'>Verdict: <b>{row.verdict}</b></span>", col)
    st.subheader("Client league table")
    t_ = d.assign(trend=d.site_id.map({s: [None if pd.isna(v) else float(v) for v in P[(P.site_id == s) & (P.month <= m)].sort_values("month").margin_pct] for s in d.site_id}),
                  fill=d.deployed_hc / d.contracted_hc * 100)
    st.dataframe(t_[["site_name", "rating", "industry", "locality", "revenue", "gross_margin", "margin_pct", "fill", "attrition_pct", "sla_pct", "cons_var_pct", "trend", "verdict"]], hide_index=True,
                 width="stretch", column_config={
                     "site_name": "Client", "rating": "Health", "industry": "Industry", "locality": "Location", "revenue": st.column_config.NumberColumn("Revenue", format="₹%d"),
                     "gross_margin": st.column_config.NumberColumn("Gross margin", format="₹%d"), "margin_pct": st.column_config.NumberColumn("Margin %", format="%.1f%%"),
                     "fill": st.column_config.ProgressColumn("Manpower filled", min_value=60, max_value=100, format="%.0f%%"), "attrition_pct": st.column_config.NumberColumn("Attrition %", format="%.1f%%"),
                     "sla_pct": st.column_config.ProgressColumn("SLA %", min_value=40, max_value=100, format="%.0f%%"), "cons_var_pct": st.column_config.NumberColumn("Consumables vs std", format="%+.1f%%"),
                     "trend": st.column_config.LineChartColumn("Margin % (Jun→)"), "verdict": "Verdict"})
    st.caption("Health: GREEN 0-1 problem flags, AMBER 2-3, RED 4+ (flags: shortage >5%, attrition >3%/month, overtime >8%, consumables >8% over standard, SLA below target, margin <8%). Fictional data, INR ex-GST.")


def C_delta(t, tp, k):
    return None if not tp else inr(t[k] - tp[k])


def goa_map():
    T, P, d, m, pm = _ctx()
    C.header("Goa Site Map", "Where the money is made, where the pain is - and where our people are")
    top, pain = d.sort_values("gross_margin", ascending=False).head(3), d.sort_values("gross_margin").head(3)
    C.verdict(f"Top contributors: <b>{', '.join(top.site_name.str.split().str[:2].str.join(' '))}</b> earn {inr(top.gross_margin.sum())} between them. "
              f"Pain sites: <b>{', '.join(pain.site_name.str.split().str[:2].str.join(' '))}</b> lose {inr(abs(pain[pain.gross_margin < 0].gross_margin.sum()))} a month, "
              f"mostly {pain.iloc[0].locality}, {pain.iloc[1].locality} and {pain.iloc[2].locality}.", "BLUE")
    c1, c2, c3, c4 = st.columns([1.4, 1.2, 1.4, 1])
    metric = c1.selectbox("Colour sites by", ["Health (RAG)", "Gross margin (₹)", "Revenue (₹)", "Manpower shortage %", "Attrition %", "SLA %"])
    style_lbl = c2.selectbox("Base map", ["Offline Goa outline", "Street map (needs internet)", "Light (needs internet)"])
    style = {"Offline Goa outline": "offline", "Street map (needs internet)": "open-street-map", "Light (needs internet)": "carto-positron"}[style_lbl]
    pick = c3.selectbox("Highlight a client", ["-"] + d.site_name.tolist())
    labels = c4.toggle("Labels", True)
    glow = c4.toggle("Manpower glow", False, help="Halo sized by deployed headcount: shows where our people are concentrated")
    left, right = st.columns([2.3, 1])
    left.plotly_chart(charts.goa_map(d, metric, style, labels, glow, None if pick == "-" else pick, 690, C.pending_sites()), width="stretch")
    with right:
        st.markdown("**Top contributors**")
        for r in top.itertuples():
            C.todo(f"+{r.gross_margin / 1e5:.1f} L", f"<b>{r.site_name}</b><br><span class='small'>{r.locality} · margin {pct(r.margin_pct)}</span>", "#1f9d55")
        st.markdown("**Pain sites**")
        for r in pain.itertuples():
            C.todo(f"{r.gross_margin / 1e5:.1f} L", f"<b>{r.site_name}</b><br><span class='small'>{r.locality} · {r.issues}</span>", "#d64545")
        if pick != "-":
            r = d[d.site_name == pick].iloc[0]
            st.markdown(f"**{pick}** {C.pill(r.rating)}", unsafe_allow_html=True)
            st.caption(r.verdict)
            a, b = st.columns(2)
            a.metric("Margin", pct(r.margin_pct)); b.metric("Manpower", f"{r.deployed_hc:.0f}/{r.contracted_hc:.0f}")
            a.metric("Attrition", pct(r.attrition_pct)); b.metric("SLA", pct(r.sla_pct))
    st.subheader("By taluka")
    tl = d.groupby("taluka").agg(clients=("site_id", "count"), revenue=("revenue", "sum"), gross_margin=("gross_margin", "sum"), contracted=("contracted_hc", "sum"), deployed=("deployed_hc", "sum"),
                                 red=("rating", lambda x: int((x == "RED").sum()))).reset_index()
    tl["margin_pct"] = tl.gross_margin / tl.revenue * 100
    st.dataframe(tl.sort_values("gross_margin", ascending=False), hide_index=True, width="stretch", column_config={
        "taluka": "Taluka", "revenue": st.column_config.NumberColumn("Revenue", format="₹%d"), "gross_margin": st.column_config.NumberColumn("Gross margin", format="₹%d"),
        "margin_pct": st.column_config.NumberColumn("Margin %", format="%.1f%%"), "deployed": st.column_config.NumberColumn("Deployed", format="%.0f"), "contracted": st.column_config.NumberColumn("Contracted", format="%.0f"),
        "red": st.column_config.NumberColumn("RED sites", format="%d")})
    st.caption("Pins are at approximate locality centres; marker size = revenue. The offline outline of Goa is schematic. Online map styles need internet access.")


def _mini(g, col, title, h=230, thr=None, color=None, fmt=None, ytitle=None):
    fig = go.Figure(go.Scatter(x=[charts.MONTH_LBL(x) for x in g.month], y=g[col], mode="lines+markers", line=dict(width=3, color=color or charts.BLUE), marker=dict(size=7)))
    if thr is not None:
        fig.add_hline(y=thr, line_dash="dash", line_color=charts.MUTED)
    fig.update_xaxes(type="category")
    return charts.base(fig, title, h, legend=False)


def client360():
    T, P, d, m, pm = _ctx()
    C.header("Client 360", "Everything about one client on one page: is it worth keeping, and what should we do?")
    name = st.selectbox("Client", d.sort_values("site_name").site_name.tolist(), key="c360", index=0)
    r = d[d.site_name == name].iloc[0]
    sid = r.site_id
    site = T["sites"].set_index("site_id").loc[sid]
    prev = P[(P.site_id == sid) & (P.month == pm)].iloc[0] if pm and len(P[(P.site_id == sid) & (P.month == pm)]) else None
    g = P[(P.site_id == sid) & (P.month <= m) & P.deployed_hc.notna()].sort_values("month")
    fc = kpi.forecast(P, T, m)
    f = fc[fc.site_id == sid]
    f = f.iloc[0] if len(f) else None
    st.markdown(f"### {name} &nbsp; {C.pill(r.rating)}", unsafe_allow_html=True)
    st.caption(f"{site.industry} · {site.locality}, {site.taluka} · {site.contracted_hc:.0f} contracted heads at ₹{site.rate_per_head:,.0f}/head + ₹{site.fixed_fee:,.0f} fixed · SLA target {site.sla_target:.0f}%")
    tone = r.rating
    fct = f" Next month we expect to be about <b>{f.projected_shortage:.1f} heads</b> short ({f.risk} risk)." if f is not None else ""
    C.verdict(f"<b>{r.verdict}.</b> In {C.fmt_month(m)} {name} billed <b>{inr(r.revenue)}</b> and delivered a gross margin of <b>{inr(r.gross_margin)} ({pct(r.margin_pct)})</b>. " + ("No problem flags." if str(r.issues).lower().startswith("no issue") else f"Problems: {r.issues}.") + f"{fct}", tone)

    def dl(cur, pv, fmt, inv=False):
        return None if pv is None or pd.isna(pv) else fmt(cur - pv)
    c = st.columns(6)
    c[0].metric("Revenue", inr(r.revenue), dl(r.revenue, prev.revenue if prev is not None else None, inr))
    c[1].metric("Gross margin", pct(r.margin_pct), dl(r.margin_pct, prev.margin_pct if prev is not None else None, lambda v: f"{v:+.1f} pts"))
    c[2].metric("Manpower", f"{r.deployed_hc:.1f}/{r.contracted_hc:.0f}", f"{r.shortage_pct:.1f}% short" if r.shortage_pct > 0.05 else "fully staffed", delta_color="inverse" if r.shortage_pct > 0.05 else "off")
    c[3].metric("Attrition", pct(r.attrition_pct), dl(r.attrition_pct, prev.attrition_pct if prev is not None else None, lambda v: f"{v:+.1f} pts"), delta_color="inverse")
    c[4].metric("SLA", pct(r.sla_pct), dl(r.sla_pct, prev.sla_pct if prev is not None else None, lambda v: f"{v:+.0f} pts"))
    c[5].metric("Consumables vs std", f"{r.cons_var_pct:+.1f}%", dl(r.cons_var_pct, prev.cons_var_pct if prev is not None else None, lambda v: f"{v:+.1f} pts"), delta_color="inverse")
    x = st.columns(3)
    x[0].plotly_chart(_mini(g.assign(revenue=g.revenue / 1e5), "revenue", "Revenue (₹ lakh)"), width="stretch")
    x[1].plotly_chart(_mini(g, "margin_pct", "Gross margin %", thr=8, color=charts.AQUA), width="stretch")
    fig = go.Figure([go.Scatter(x=[charts.MONTH_LBL(v) for v in g.month], y=g.contracted_hc, name="Contracted", line=dict(color=charts.GREY, width=3, dash="dot")),
                     go.Scatter(x=[charts.MONTH_LBL(v) for v in g.month], y=g.deployed_hc, name="Deployed", mode="lines+markers", line=dict(color=charts.BLUE, width=3))])
    fig.update_xaxes(type="category")
    x[2].plotly_chart(charts.base(fig, "Headcount: contracted vs deployed", 230), width="stretch")
    y = st.columns(3)
    y[0].plotly_chart(_mini(g, "attrition_pct", "Attrition % per month", thr=3, color=charts.ORANGE), width="stretch")
    y[1].plotly_chart(_mini(g, "sla_pct", "SLA compliance %", thr=90), width="stretch")
    y[2].plotly_chart(_mini(g, "cons_var_pct", "Consumables vs standard %", thr=8, color=charts.ORANGE), width="stretch")
    st.subheader("Recommended actions")
    acts = C.actions_for(r, f, T, m)
    if not acts:
        C.todo("GOOD", "No problem flags. Protect the relationship: schedule a quarterly business review and look at scope expansion.", "#1f9d55")
    for tag, text, col in acts:
        C.todo(tag, text, col)
    if r.margin_pct < 10:
        need = r.direct_cost / 0.90
        st.info(f"**Keep or exit?** At current costs {name} needs revenue of about **{inr(need)}** a month for a 10% margin - that is **{(need / r.revenue - 1) * 100:+.0f}%** on today's invoice. "
                f"If the client will not accept a revision and the cost drivers above cannot be fixed within 2-3 months, plan an exit at renewal.")
    er = C.exit_reasons(T, sid, m)
    if len(er):
        st.subheader("Why people leave this site")
        st.dataframe(er.rename(columns={"exit_reason": "Reason", "leavers": "Leavers (Jun to date)"}), hide_index=True, width="content")
