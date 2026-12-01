"""Plotly figures. No pie charts: bars, bullets, lines, heatmaps, waterfalls and the Goa map."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from . import geo

RAG = {"RED": "#d64545", "AMBER": "#f0a202", "GREEN": "#1f9d55", "NO DATA": "#9aa5b1"}
BLUE, ORANGE, AQUA, GREY, INK, MUTED, GRID = "#257de0", "#f47230", "#00b894", "#c5ccd6", "#0e2238", "#5b6b7f", "#e8ecf1"
MONTH_LBL = lambda m: pd.Period(m, "M").strftime("%b %y")   # noqa: E731


def base(fig, title=None, h=340, legend=True):
    fig.update_layout(title=dict(text=title, font=dict(size=14, color=INK), x=0) if title else None, height=h, margin=dict(l=10, r=20, t=46 if title else 12, b=36),
                      paper_bgcolor="#fff", plot_bgcolor="#fff", font=dict(family="Inter, Segoe UI, Arial", size=12, color=MUTED), showlegend=legend,
                      legend=dict(orientation="h", y=-0.2, x=0), hoverlabel=dict(bgcolor="#fff", font_color=INK), bargap=0.28)
    fig.update_xaxes(showgrid=False, linecolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def hbar(df, y, x, title, color_col="rating", fmt="{:.1f}", threshold=None, thr_label=None, h=None, unit=""):
    d = df.sort_values(x, ascending=True)
    cols = [RAG.get(v, BLUE) for v in d[color_col]] if color_col else BLUE
    fig = go.Figure(go.Bar(y=d[y], x=d[x], orientation="h", marker_color=cols, text=[fmt.format(v) + unit for v in d[x]], textposition="outside", cliponaxis=False))
    if threshold is not None:
        fig.add_vline(x=threshold, line_dash="dash", line_color=MUTED, annotation_text=thr_label, annotation_position="top")
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False, automargin=True)
    lo, hi = float(d[x].min()), float(d[x].max())
    span = max(hi - min(lo, 0), 1e-9)
    fig.update_xaxes(range=[(lo - 0.22 * span) if lo < 0 else min(0, lo), hi + 0.16 * span])
    return base(fig, title, h or max(300, 34 * len(d) + 90), legend=False)


def contract_vs_billed(d):
    d = d.sort_values("revenue")
    fig = go.Figure([go.Bar(y=d.site_name, x=d.contract_value, orientation="h", name="Contract value (full billing)", marker_color="#cfe0f5"),
                     go.Bar(y=d.site_name, x=d.revenue, orientation="h", name="Billed", marker_color=BLUE)])
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return base(fig, "Billed vs full contract value (₹)", max(340, 32 * len(d) + 100))


def line_multi(df, x, y, color, title, h=320, threshold=None, thr_label=None, palette=None, fmt=None, highlight=None):
    fig = go.Figure()
    for k, g in df.groupby(color):
        g = g.sort_values(x)
        dim = highlight is not None and k not in highlight
        fig.add_trace(go.Scatter(x=[MONTH_LBL(m) for m in g[x]], y=g[y], mode="lines+markers", name=str(k), line=dict(width=1.4 if dim else 2.6, color=(palette or {}).get(k)),
                                 opacity=0.35 if dim else 1, marker=dict(size=6)))
    if threshold is not None:
        fig.add_hline(y=threshold, line_dash="dash", line_color=MUTED, annotation_text=thr_label, annotation_position="top left")
    fig.update_xaxes(type="category")
    return base(fig, title, h)


def heatmap(pivot: pd.DataFrame, title, scale="RdYlGn_r", fmt="%{z:.1f}", zmid=None, h=None, cb_title=""):
    fig = go.Figure(go.Heatmap(z=pivot.values, x=[MONTH_LBL(m) for m in pivot.columns], y=list(pivot.index), colorscale=scale, zmid=zmid, texttemplate=fmt,
                               hovertemplate="%{y} · %{x}: %{z:.1f}<extra></extra>", colorbar=dict(title=cb_title, thickness=10)))
    fig.update_yaxes(autorange="reversed")
    return base(fig, title, h or max(300, 30 * len(pivot) + 90), legend=False)


def waterfall(labels, values, title, h=340, total_label=None):
    measure = ["absolute"] + ["relative"] * (len(values) - 2) + ["total"]
    fig = go.Figure(go.Waterfall(x=labels, y=values, measure=measure, increasing=dict(marker_color="#1f9d55"), decreasing=dict(marker_color="#d64545"), totals=dict(marker_color=BLUE),
                                 connector=dict(line=dict(color=GRID)), text=[f"{v / 1e5:,.1f} L" for v in values], textposition="outside", cliponaxis=False))
    return base(fig, title, h, legend=False)


def margin_quadrant(d):
    fig = go.Figure()
    for r in ("RED", "AMBER", "GREEN"):
        x = d[d.rating == r]
        if len(x):
            fig.add_trace(go.Scatter(x=x.revenue / 1e5, y=x.margin_pct, mode="markers+text", name=r, text=x.site_name.str.split().str[0], textposition="top center",
                                     marker=dict(size=x.deployed_hc.clip(lower=8) * 0.9 + 8, color=RAG[r], opacity=0.85, line=dict(color="#fff", width=1.5)),
                                     customdata=np.column_stack([x.site_name, x.verdict]),
                                     hovertemplate="<b>%{customdata[0]}</b><br>Revenue ₹%{x:.1f} L<br>Margin %{y:.1f}%<br>%{customdata[1]}<extra></extra>"))
    fig.add_hline(y=8, line_dash="dash", line_color=MUTED, annotation_text="8% threshold", annotation_position="top left")
    fig.add_hline(y=0, line_color=INK, line_width=1)
    fig.update_xaxes(title="Monthly revenue (₹ lakh)")
    fig.update_yaxes(title="Gross margin %")
    return base(fig, "Which clients are worth it? (bubble = headcount)", 420)


def cost_structure(d):
    d = d.sort_values("margin_pct", ascending=False)
    parts = [("labour_cost", "Labour", BLUE), ("cons_cost", "Consumables", ORANGE), ("other_direct", "Other direct", GREY)]
    fig = go.Figure()
    for col, nm, c in parts:
        fig.add_trace(go.Bar(x=d.site_name, y=d[col] / d.revenue * 100, name=nm, marker_color=c))
    fig.add_trace(go.Bar(x=d.site_name, y=d.margin_pct, name="Gross margin", marker_color=AQUA))
    fig.update_layout(barmode="relative")
    fig.update_yaxes(title="% of revenue")
    fig.update_xaxes(tickangle=-30)
    return base(fig, "Where each rupee of revenue goes (% of revenue)", 420)


def headcount_bullet(d):
    d = d.sort_values("shortage_pct")
    fig = go.Figure([go.Bar(y=d.site_name, x=d.contracted_hc, orientation="h", name="Contracted", marker_color="#cfe0f5"),
                     go.Bar(y=d.site_name, x=d.deployed_hc, orientation="h", name="Deployed", marker_color=[RAG["RED"] if s > 5 else BLUE for s in d.shortage_pct],
                            text=[f"-{s:.1f}" if s > 0.05 else "" for s in d.shortage_hc], textposition="outside", cliponaxis=False)])
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(showgrid=True, gridcolor=GRID, title="Heads")
    return base(fig, "Contracted vs deployed headcount (red = shortage above 5%)", max(340, 32 * len(d) + 100))


def joiners_leavers(tr):
    fig = go.Figure([go.Bar(x=[MONTH_LBL(m) for m in tr.month], y=tr.joiners, name="Joiners", marker_color=AQUA), go.Bar(x=[MONTH_LBL(m) for m in tr.month], y=tr.leavers, name="Leavers", marker_color="#d64545")])
    fig.update_layout(barmode="group")
    return base(fig, "Joiners vs leavers (all sites)", 320)


def stacked(df, x, y, color, title, colors, h=340, order=None):
    fig = go.Figure()
    for k in (order or sorted(df[color].unique())):
        g = df[df[color] == k]
        fig.add_trace(go.Bar(x=g[x], y=g[y], name=k, marker_color=colors.get(k)))
    fig.update_layout(barmode="stack")
    return base(fig, title, h)


# ---------------------------------------------------------------- Goa map
def goa_map(d, metric="Health (RAG)", style="offline", labels=True, glow=False, selected=None, height=700, pending=None):
    """d needs: site_name, locality, lat, lon, rating, revenue, gross_margin, margin_pct, deployed_hc, contracted_hc, shortage_pct, attrition_pct, sla_pct, verdict."""
    mapbox = style != "offline"
    T = go.Scattermap if mapbox else go.Scatter
    kw = (lambda lat, lon: dict(lat=lat, lon=lon)) if mapbox else (lambda lat, lon: dict(y=lat, x=lon))
    fig = go.Figure()
    if not mapbox:
        ol = geo.GOA_OUTLINE
        fig.add_trace(go.Scatter(x=[p[1] for p in ol], y=[p[0] for p in ol], mode="lines", fill="toself", fillcolor="#eef3f8", line=dict(color="#9fb3c8", width=1.6), hoverinfo="skip", showlegend=False))
    d = d.dropna(subset=["lat", "lon"]).copy()
    size = (14 + np.sqrt(d.revenue.fillna(0) / d.revenue.max()) * 26) if d.revenue.notna().any() else pd.Series(18, index=d.index)
    hover = ("<b>%{customdata[0]}</b> (%{customdata[1]})<br>Revenue %{customdata[2]}<br>Gross margin %{customdata[3]} (%{customdata[4]})<br>Manpower %{customdata[5]}"
             "<br>Attrition %{customdata[6]} · SLA %{customdata[7]}<br><i>%{customdata[8]}</i><extra></extra>")
    cd = np.column_stack([d.site_name, d.locality, ["₹%.1f L" % (v / 1e5) for v in d.revenue], ["₹%.1f L" % (v / 1e5) for v in d.gross_margin], ["%.1f%%" % v for v in d.margin_pct],
                          [f"{a:.0f}/{b:.0f}" for a, b in zip(d.deployed_hc, d.contracted_hc)], ["%.1f%%" % v for v in d.attrition_pct], ["%.0f%%" % v for v in d.sla_pct], d.verdict])
    if glow:
        fig.add_trace(T(mode="markers", name="Manpower concentration", hoverinfo="skip", marker=dict(size=d.deployed_hc * 1.5 + 20, color=d.deployed_hc, colorscale="YlOrRd", opacity=0.28 if not mapbox else 0.35,
                                                                                                   showscale=False), **kw(d.lat, d.lon)))
    txt = d.site_name if labels else None
    mode = "markers+text" if labels else "markers"
    tp = "top center" if not mapbox else "top right"
    if metric == "Health (RAG)":
        for r in ("RED", "AMBER", "GREEN"):
            x = d[d.rating == r]
            if len(x):
                i = x.index
                fig.add_trace(T(mode=mode, name=f"{r} ({len(x)})", text=x.site_name.str.split().str[0] if labels else None, textposition=tp, textfont=dict(size=10, color=INK),
                                marker=dict(size=size[i], color=RAG[r], opacity=0.92, **({} if mapbox else dict(line=dict(color="#fff", width=1.5)))),
                                customdata=cd[[d.index.get_loc(j) for j in i]], hovertemplate=hover, **kw(x.lat, x.lon)))
    else:
        col, scale, lbl = {"Gross margin (₹)": ("gross_margin", "RdYlGn", "₹"), "Revenue (₹)": ("revenue", "Blues", "₹"), "Manpower shortage %": ("shortage_pct", "YlOrRd", "%"),
                           "Attrition %": ("attrition_pct", "YlOrRd", "%"), "SLA %": ("sla_pct", "RdYlGn", "%")}[metric]
        vals = d[col]
        cmid = 0 if col == "gross_margin" else None
        fig.add_trace(T(mode=mode, name=metric, text=txt, textposition=tp, textfont=dict(size=10, color=INK), customdata=cd, hovertemplate=hover,
                        marker=dict(size=size, color=vals, colorscale=scale, cmid=cmid, opacity=0.92, showscale=True, colorbar=dict(title=lbl, thickness=12, len=0.5), **({} if mapbox else dict(line=dict(color="#fff", width=1.5)))),
                        **kw(d.lat, d.lon)))
    if pending is not None and len(pending):
        fig.add_trace(T(mode="markers", name=f"New site - awaiting data ({len(pending)})", text=pending.site_name, hovertemplate="<b>%{text}</b><extra>New client site</extra>",
                        marker=dict(size=16, color="#257de0", **({} if mapbox else dict(symbol="square", line=dict(color="#fff", width=1.5)))), **kw(pending.lat, pending.lon)))
    if selected is not None:
        s = d[d.site_name == selected]
        if len(s):
            fig.add_trace(T(mode="markers", name="Selected", hoverinfo="skip", showlegend=False, marker=dict(size=60, color="rgba(37,125,224,0.18)", **({} if mapbox else dict(line=dict(color=BLUE, width=2)))), **kw(s.lat, s.lon)))
    leg = dict(orientation="v", x=0.01, y=0.99, bgcolor="rgba(255,255,255,0.9)", bordercolor=GRID, borderwidth=1)
    if mapbox:
        fig.update_layout(map=dict(style=style, center=dict(lat=15.36, lon=74.0), zoom=8.3), margin=dict(l=0, r=0, t=0, b=0), height=height, legend=leg)
    else:
        fig.update_xaxes(range=[73.58, 74.42], visible=False)
        fig.update_yaxes(range=[14.82, 15.88], visible=False, scaleanchor="x", scaleratio=1.035)
        fig.add_annotation(x=74.40, y=14.85, text="Schematic outline of Goa", showarrow=False, font=dict(size=10, color=MUTED), xanchor="right")
        fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=height, paper_bgcolor="#fff", plot_bgcolor="#fff", legend=leg, font=dict(family="Inter, Segoe UI, Arial", size=12, color=MUTED))
    return fig
