"""KPI engine: monthly panel per site, RAG scorecard, verdicts, next-month shortage forecast.  All maths lives here (not in the UI)."""
from __future__ import annotations

import numpy as np
import pandas as pd

THRESH = {"shortage_pct": 5.0, "attrition_pct": 3.0, "ot_pct": 8.0, "cons_var_pct": 8.0, "margin_pct": 8.0}   # monthly thresholds
FLAGS = [("flag_shortage", "Manpower shortage"), ("flag_attrition", "High attrition"), ("flag_ot", "Overtime burden"),
         ("flag_cons", "Consumables overuse"), ("flag_sla", "SLA misses"), ("flag_margin", "Thin / negative margin")]
RECRUIT_COST = 8000


def _month_end(m: str) -> pd.Timestamp:
    return (pd.Period(m, "M").end_time).normalize() + pd.Timedelta(hours=23, minutes=59, seconds=59)


def panel(T: dict) -> pd.DataFrame:
    """One row per site-month with every KPI used by the app."""
    sites = T["sites"].set_index("site_id")
    att = T["attendance"].copy()
    emp = T["employees"].copy()
    months = sorted(set(att.work_date.astype(str).str[:7]) | set(T["financials"].month.astype(str)))
    idx = pd.MultiIndex.from_product([sites.index, months], names=["site_id", "month"])
    d = pd.DataFrame(index=idx).reset_index()

    # ---- workforce from attendance
    att["month"] = att.work_date.astype(str).str[:7]
    g = att.groupby(["site_id", "month"])
    w = g.agg(rows=("emp_id", "size"), days=("work_date", "nunique"), absent=("status", lambda s: (s == "A").sum()),
              present=("status", lambda s: (s == "P").sum()), ot_hours=("ot_hours", "sum")).reset_index()
    w["deployed_hc"] = w.rows / w.days
    w["absent_pct"] = w.absent / w.rows * 100
    w["ot_pct"] = w.ot_hours / (w.present * 8).replace(0, np.nan) * 100
    d = d.merge(w[["site_id", "month", "deployed_hc", "absent_pct", "ot_pct"]], on=["site_id", "month"], how="left")
    d["contracted_hc"] = d.site_id.map(sites.contracted_hc)
    d["shortage_hc"] = (d.contracted_hc - d.deployed_hc).clip(lower=0)
    d["shortage_pct"] = d.shortage_hc / d.contracted_hc * 100

    # ---- attrition from employees
    emp["jm"] = emp.join_date.astype(str).str[:7]
    emp["xm"] = emp.exit_date.fillna("").astype(str).str[:7]
    j = emp[emp.jm != ""].groupby(["site_id", "jm"]).size().rename("joiners").rename_axis(["site_id", "month"]).reset_index()
    x = emp[emp.xm != ""].groupby(["site_id", "xm"]).size().rename("leavers").rename_axis(["site_id", "month"]).reset_index()
    d = d.merge(j, on=["site_id", "month"], how="left").merge(x, on=["site_id", "month"], how="left")
    d[["joiners", "leavers"]] = d[["joiners", "leavers"]].fillna(0)
    d["attrition_pct"] = d.leavers / d.deployed_hc.replace(0, np.nan) * 100

    # ---- consumption
    c = T["consumption"].copy()
    c["std_cost"] = c.std_qty * c.unit_cost
    c["act_cost"] = c.qty_used * c.unit_cost
    cc = c.groupby(["site_id", "month"]).agg(std_cost=("std_cost", "sum"), cons_cost=("act_cost", "sum")).reset_index()
    cc["cons_var_pct"] = (cc.cons_cost / cc.std_cost - 1) * 100
    cc["cons_over"] = cc.cons_cost - cc.std_cost
    d = d.merge(cc, on=["site_id", "month"], how="left")

    # ---- complaints / SLA
    k = T["complaints"].copy()
    k["opened_at"] = pd.to_datetime(k.opened_at)
    k["closed_at"] = pd.to_datetime(k.closed_at.replace("", np.nan))
    k["month"] = k.opened_at.dt.strftime("%Y-%m")
    k["deadline"] = k.opened_at + pd.to_timedelta(k.sla_hours, unit="h")
    k["me"] = k.month.map(_month_end)
    k["closed_in_month"] = k.closed_at.notna() & (k.closed_at <= k.me)
    k["due"] = k.closed_in_month | (k.deadline <= k.me)
    k["within"] = k.closed_in_month & (k.closed_at <= k.deadline)
    k["open_crit"] = (~k.closed_in_month) & (k.severity == "Critical")
    kk = k.groupby(["site_id", "month"]).agg(complaints=("complaint_id", "size"), due=("due", "sum"), within=("within", "sum"), open_critical=("open_crit", "sum"),
                                              critical=("severity", lambda s: (s == "Critical").sum())).reset_index()
    kk["sla_pct"] = np.where(kk.due > 0, kk.within / kk.due * 100, 100.0)
    d = d.merge(kk, on=["site_id", "month"], how="left")
    d["sla_target"] = d.site_id.map(sites.sla_target)

    # ---- money
    f = T["financials"].copy()
    d = d.merge(f, on=["site_id", "month"], how="left")
    d["revenue"] = d.invoice_amount
    d["contract_value"] = d.site_id.map(sites.rate_per_head * sites.contracted_hc + sites.fixed_fee)
    d["revenue_lost"] = d.contract_value - d.revenue                      # shortage deductions + SLA penalties
    d["direct_cost"] = d.labour_cost + d.cons_cost + d.other_direct
    d["gross_margin"] = d.revenue - d.direct_cost
    d["margin_pct"] = d.gross_margin / d.revenue * 100
    d["revenue_per_head"] = d.revenue / d.deployed_hc
    d["cost_per_head"] = d.labour_cost / d.deployed_hc

    # ---- flags
    d["flag_shortage"] = d.shortage_pct > THRESH["shortage_pct"]
    d["flag_attrition"] = d.attrition_pct > THRESH["attrition_pct"]
    d["flag_ot"] = d.ot_pct > THRESH["ot_pct"]
    d["flag_cons"] = d.cons_var_pct > THRESH["cons_var_pct"]
    d["flag_sla"] = d.sla_pct < d.sla_target
    d["flag_margin"] = d.margin_pct < THRESH["margin_pct"]
    fl = [a for a, _ in FLAGS]
    d[fl] = d[fl].fillna(False).astype(bool)
    d["flag_count"] = d[fl].sum(axis=1)
    d["rating"] = d.flag_count.map(lambda n: "RED" if n >= 4 else ("AMBER" if n >= 2 else "GREEN"))
    # months with no operational data at all -> not rated
    d.loc[d.deployed_hc.isna(), ["rating"]] = "NO DATA"
    return d


def scorecard(P: pd.DataFrame, T: dict, month: str) -> pd.DataFrame:
    """Site rows for a month with names/locations, verdicts and issue text."""
    s = T["sites"]
    d = P[P.month == month].merge(s[["site_id", "site_name", "industry", "locality", "taluka", "lat", "lon", "rate_per_head"]], on="site_id")
    d["verdict"] = d.apply(verdict, axis=1)
    d["issues"] = d.apply(issues, axis=1)
    return d.sort_values(["flag_count", "margin_pct"], ascending=[False, True]).reset_index(drop=True)


def verdict(r) -> str:
    if r.rating == "NO DATA" or pd.isna(r.margin_pct):
        return "Awaiting data"
    if r.margin_pct < 0:
        return "Loss-making - fix or exit"
    if r.margin_pct < 5:
        return "Barely profitable - reprice or fix costs"
    if r.margin_pct < 8:
        return "Thin margin - reprice at renewal"
    if r.rating == "GREEN" and r.margin_pct >= 11:
        return "Core client - protect and grow"
    return "Healthy - keep monitoring"


def issues(r) -> str:
    out = []
    if r.flag_shortage:
        out.append(f"{r.shortage_hc:.1f} heads short ({r.shortage_pct:.0f}%)")
    if r.flag_attrition:
        out.append(f"attrition {r.attrition_pct:.1f}%/month")
    if r.flag_ot:
        out.append(f"overtime {r.ot_pct:.0f}%")
    if r.flag_cons:
        out.append(f"consumables +{r.cons_var_pct:.0f}% over standard")
    if r.flag_sla:
        out.append(f"SLA {r.sla_pct:.0f}% vs {r.sla_target:.0f}% target")
    if r.flag_margin and not pd.isna(r.margin_pct):
        out.append(f"margin {r.margin_pct:.1f}%")
    return "; ".join(out) if out else "No issues"


def forecast(P: pd.DataFrame, T: dict, month: str) -> pd.DataFrame:
    """Expected headcount next month per site from the last 3 months' joiner and leaver run-rate."""
    s = T["sites"].set_index("site_id")
    rows = []
    for sid, g in P[(P.month <= month)].groupby("site_id"):
        g = g.dropna(subset=["deployed_hc"]).sort_values("month").tail(3)
        if g.empty:
            continue
        cur = g.iloc[-1]
        exp_leave = float((g.attrition_pct / 100 * g.deployed_hc).mean())
        exp_join = float(g.joiners.mean())
        proj = cur.deployed_hc - exp_leave + exp_join
        hc = s.loc[sid, "contracted_hc"]
        short = max(hc - proj, 0)
        rows.append(dict(site_id=sid, current_hc=cur.deployed_hc, exp_leavers=exp_leave, exp_joiners=exp_join, projected_hc=proj, projected_shortage=short,
                         projected_shortage_pct=short / hc * 100, billing_at_risk=short * s.loc[sid, "rate_per_head"],
                         risk="HIGH" if short / hc * 100 > 8 else ("MEDIUM" if short / hc * 100 > 4 else "LOW")))
    return pd.DataFrame(rows)


def portfolio(P: pd.DataFrame, month: str) -> dict:
    d = P[(P.month == month) & P.deployed_hc.notna()]
    rev = d.revenue.sum()
    return dict(revenue=rev, gross_margin=d.gross_margin.sum(), margin_pct=d.gross_margin.sum() / rev * 100 if rev else np.nan, contracted=d.contracted_hc.sum(),
                deployed=d.deployed_hc.sum(), shortage_hc=d.shortage_hc.sum(), shortage_pct=d.shortage_hc.sum() / d.contracted_hc.sum() * 100,
                attrition_pct=d.leavers.sum() / d.deployed_hc.sum() * 100, leavers=d.leavers.sum(), joiners=d.joiners.sum(),
                sla_pct=d.within.sum() / d.due.sum() * 100 if d.due.sum() else np.nan, complaints=d.complaints.sum(), cons_over=d.cons_over.sum(),
                revenue_lost=d.revenue_lost.sum(), open_critical=d.open_critical.sum(), red=int((d.rating == "RED").sum()), amber=int((d.rating == "AMBER").sum()),
                green=int((d.rating == "GREEN").sum()), sites=len(d))


def month_trend(P: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([dict(month=m, **portfolio(P, m)) for m in sorted(P.month.unique()) if portfolio(P, m)["sites"]])
