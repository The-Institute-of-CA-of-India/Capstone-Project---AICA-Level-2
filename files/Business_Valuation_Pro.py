#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Business Valuation Pro  v1.0
=============================
Enterprise / equity valuation using
    (1) Discounted Cash Flow  - FCFF, WACC build-up, Gordon-growth or exit-multiple terminal value
    (2) EV / EBITDA multiple  - on normalised (adjusted) EBITDA
from 1 to 3 years of historical Income Statement, Balance Sheet and Cash Flow data.

Run            :  python Business_Valuation_Pro.py
Engine test    :  python Business_Valuation_Pro.py --selftest
Requires       :  Python 3.9+ (tkinter is bundled with the python.org installer)
Optional       :  openpyxl  (pip install openpyxl)  -> Excel export
All amounts are entered in one consistent unit (e.g. OMR) and are never rescaled.
"""
from __future__ import annotations

import copy
import datetime as dt
import html as _html
import json
import math
import os
import re
import sys

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    HAS_TK = True
except Exception:                      # engine can still be used / tested without tkinter
    tk = ttk = filedialog = messagebox = None
    HAS_TK = False

try:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    HAS_XLSX = True
except Exception:
    HAS_XLSX = False

APP_NAME = "Business Valuation Pro"
APP_VER = "1.0"
NAN = float("nan")

# =====================================================================================
#  1.  FIELD DEFINITIONS
# =====================================================================================
IS_ROWS = [
    ("revenue", "Revenue"),
    ("cogs", "Cost of sales (excl. D&A)"),
    ("opex", "Operating expenses (excl. D&A)"),
    ("nonrec", "   o/w non-recurring / owner-related costs (add-back)"),
    ("da", "Depreciation & amortisation"),
    ("finance", "Finance costs (net)"),
    ("other", "Other income / (expense)"),
    ("tax", "Income tax expense"),
]
BS_ROWS = [
    ("cash", "Cash & bank balances"),
    ("recv", "Trade & other receivables"),
    ("inv", "Inventories"),
    ("oca", "Other current assets"),
    ("ppe", "Property, plant & equipment (incl. right-of-use assets)"),
    ("onca", "Intangibles & other non-current assets"),
    ("pay", "Trade & other payables"),
    ("ocl", "Other current liabilities (excl. borrowings)"),
    ("std", "Short-term borrowings (incl. current portion)"),
    ("ltd", "Long-term borrowings"),
    ("lease", "Lease liabilities (current + non-current)"),
    ("eosb", "End-of-service benefits & similar provisions"),
    ("oncl", "Other non-current liabilities"),
    ("equity", "Total shareholders' equity"),
]
CF_ROWS = [
    ("open", "Cash at beginning of year"),
    ("cfo", "Net cash from operating activities"),
    ("capex", "Capital expenditure (enter as a positive number)"),
    ("oinv", "Other investing inflow / (outflow)"),
    ("cff", "Net cash from financing activities (signed)"),
]
COMP_IS = [("gp", "Gross profit"), ("ebitda", "EBITDA - reported"), ("adj", "EBITDA - adjusted (normalised)"),
           ("ebit", "EBIT"), ("pbt", "Profit before tax"), ("np", "Net profit")]
COMP_BS = [("ta", "Total assets"), ("tl", "Total liabilities"), ("bschk", "Check: assets - liabilities - equity (must be 0)")]
COMP_CF = [("cfnet", "Net change in cash"), ("cfclose", "Cash at end of year (computed)"),
           ("cfchk", "Check: computed closing cash - balance-sheet cash (must be 0)")]

BASIS_CHOICES = ["Latest year", "Average of years", "Weighted average (latest highest)"]
TV_CHOICES = ["Gordon growth", "Exit multiple"]

# (group, [(key, label, kind)]) ; kind: pct | pcts | num | int | bool | choice
A_SPEC = [
    ("Operating forecast", [
        ("fyears", "Explicit forecast period (years, 3-10)", "int"),
        ("growth", "Revenue growth % p.a. (comma-separated; last value repeats)", "pcts"),
        ("margin", "Adjusted EBITDA margin % (comma-separated)", "pcts"),
        ("da_pct", "D&A as % of revenue", "pct"),
        ("capex_pct", "Capex as % of revenue", "pct"),
        ("nwc_pct", "Net working capital as % of revenue", "pct"),
        ("tax", "Corporate income tax rate %", "pct"),
    ]),
    ("Terminal value & discounting", [
        ("tv_method", "Terminal value method (headline DCF)", "choice:" + "|".join(TV_CHOICES)),
        ("tg", "Terminal growth rate % (Gordon)", "pct"),
        ("tcapex", "Terminal-year capex / D&A (x)", "num"),
        ("exit_mult", "Exit EV/EBITDA multiple (x)", "num"),
        ("mid_year", "Mid-year discounting convention", "bool"),
    ]),
    ("Discount rate - WACC build-up (CAPM)", [
        ("rf", "Risk-free rate %", "pct"),
        ("erp", "Equity risk premium %", "pct"),
        ("beta_u", "Unlevered (asset) beta", "num"),
        ("crp", "Country risk premium %", "pct"),
        ("size", "Size / illiquidity premium %", "pct"),
        ("spec", "Company-specific risk premium %", "pct"),
        ("kd", "Pre-tax cost of debt %", "pct"),
        ("w_debt", "Target debt / (debt + equity) %", "pct"),
        ("wacc_override", "WACC override % (leave 0 to use the build-up)", "pct"),
    ]),
    ("EBITDA multiple method", [
        ("basis", "Adjusted EBITDA basis", "choice:" + "|".join(BASIS_CHOICES)),
        ("m_low", "EV/EBITDA - low (x)", "num"),
        ("m_base", "EV/EBITDA - base (x)", "num"),
        ("m_high", "EV/EBITDA - high (x)", "num"),
    ]),
    ("Enterprise-to-equity bridge", [
        ("inc_lease", "Treat lease liabilities as debt (EBITDA is post-IFRS 16)", "bool"),
        ("inc_eosb", "Treat end-of-service benefits as debt-like", "bool"),
        ("nonop_cash", "Share of cash treated as surplus / non-operating %", "pct"),
        ("other_debt", "Other debt-like items (amount)", "num"),
        ("nonop_assets", "Non-operating assets / investments (amount)", "num"),
        ("minority", "Non-controlling interests (amount)", "num"),
        ("dlom", "Discount for lack of marketability %", "pct"),
        ("ctrl", "Control premium %", "pct"),
    ]),
    ("Weighting of methods", [
        ("w_dcf", "Weight - DCF %", "pct"),
        ("w_mult", "Weight - EBITDA multiple %", "pct"),
    ]),
]

DEFAULT_A = {
    "fyears": 5, "growth": [0.08, 0.07, 0.06, 0.05, 0.04], "margin": [0.09] * 5,
    "da_pct": 0.032, "capex_pct": 0.040, "nwc_pct": 0.075, "tax": 0.15,
    "tv_method": TV_CHOICES[0], "tg": 0.025, "tcapex": 1.10, "exit_mult": 6.0, "mid_year": True,
    "rf": 0.0425, "erp": 0.045, "beta_u": 0.80, "crp": 0.030, "size": 0.020, "spec": 0.0,
    "kd": 0.065, "w_debt": 0.25, "wacc_override": 0.0,
    "basis": BASIS_CHOICES[0], "m_low": 5.0, "m_base": 6.0, "m_high": 7.0,
    "inc_lease": True, "inc_eosb": True, "nonop_cash": 1.0, "other_debt": 0.0, "nonop_assets": 0.0,
    "minority": 0.0, "dlom": 0.0, "ctrl": 0.0, "w_dcf": 0.5, "w_mult": 0.5,
}

SAMPLE = {
    'company': 'Sample Gulf Facility Services SAOC',
    'currency': 'OMR',
    'n': 3,
    'years': ['FY2023', 'FY2024', 'FY2025'],
    'is': {
        'revenue': [8200000, 9150000, 10100000],
        'cogs': [6560000, 7275000, 7979000],
        'opex': [1000000, 1100000, 1190000],
        'nonrec': [0, 60000, 35000],
        'da': [280000, 300000, 325000],
        'finance': [110000, 105000, 95000],
        'other': [15000, 10000, 20000],
        'tax': [39750, 57000, 79650],
    },
    'bs': {
        'cash': [340250, 333250, 429600],
        'recv': [1640000, 1830000, 2000000],
        'inv': [260000, 285000, 310000],
        'oca': [150000, 170000, 185000],
        'ppe': [2030000, 2050000, 2145000],
        'onca': [120000, 120000, 130000],
        'pay': [1050000, 1160000, 1260000],
        'ocl': [380000, 420000, 470000],
        'std': [300000, 280000, 250000],
        'ltd': [800000, 650000, 500000],
        'lease': [250000, 230000, 270000],
        'eosb': [190000, 215000, 245000],
        'oncl': [40000, 40000, 40000],
        'equity': [1530250, 1793250, 2164600],
    },
    'cf': {
        'open': [400000, 340250, 333250],
        'cfo': [460250, 563000, 746350],
        'capex': [300000, 340000, 380000],
        'oinv': [0, 0, -10000],
        'cff': [-220000, -230000, -260000],
    },
}

DISCLAIMER = ("This valuation is an indicative, model-based estimate prepared from historical financial information "
              "supplied by management. It is not an audit, review or assurance engagement and does not constitute a "
              "formal valuation opinion. Discount-rate inputs, multiples and forecast assumptions are illustrative "
              "defaults and must be replaced with evidence-based inputs (market data, comparable companies / "
              "transactions) before use.")
METHOD_NOTES = [
    "Income approach (DCF) and market approach (EBITDA multiple) are applied consistent with IVS 105 "
    "'Valuation Approaches and Methods' (International Valuation Standards Council).",
    "Free cash flow to firm = EBIT x (1 - tax) + D&A - capex - increase in net working capital. "
    "Valuation date is assumed to be the latest balance-sheet date.",
    "Cost of equity (CAPM) = Rf + re-levered beta x ERP + country + size + specific premia; "
    "beta re-levered with Hamada: BL = BU x (1 + (1 - t) x D/E).",
    "Standard Oman corporate income tax rate of 15% (Income Tax Law, RD 28/2009, as amended by RD 9/2017); "
    "a 3% rate applies only to qualifying small taxpayers. Confirm the rate applicable to the target with the Oman Tax Authority.",
    "Lease liabilities are treated as debt when EBITDA is stated after IFRS 16 (lease cost excluded from EBITDA); "
    "end-of-service benefits (IAS 19) are treated as a debt-like item by default.",
]


# =====================================================================================
#  2.  GENERIC HELPERS
# =====================================================================================
def isnan(x):
    return isinstance(x, float) and (math.isnan(x) or math.isinf(x))


def parse_num(s, default=0.0):
    """'1,234.5' -> 1234.5 ; '(1,000)' -> -1000 ; '' -> default."""
    if s is None:
        return default
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s).strip().replace(",", "").replace(" ", "").replace("%", "")
    if t in ("", "-", "\u2014"):
        return default
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    v = float(t)                                    # raises ValueError on junk
    return -v if neg else v


def fit(lst, n):
    lst = list(lst) if lst else [0.0]
    return [lst[i] if i < len(lst) else lst[-1] for i in range(n)]


def pc(x, nd=3):
    s = f"{x * 100:.{nd}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def fmt_val(v, kind="num"):
    k = kind.rstrip("!")
    if isinstance(v, str):
        return v
    if v is None or isnan(v):
        return "n/m"
    if k == "num":
        r = round(v)
        return f"({abs(r):,})" if r < 0 else f"{r:,}"
    if k == "pct":
        return f"{v * 100:.1f}%"
    if k == "mult":
        return f"{v:.2f}x"
    if k == "days":
        return f"{v:.0f}"
    if k == "dec":
        return f"{v:.3f}"
    return str(v)


def sdiv(a, b):
    return a / b if b else NAN


# =====================================================================================
#  3.  DATA MODEL & HISTORICAL ANALYTICS
# =====================================================================================
def blank_data():
    return {
        "company": "", "currency": "OMR", "n": 3, "years": ["Year 1", "Year 2", "Year 3"],
        "is": {k: [0.0] * 3 for k, _ in IS_ROWS},
        "bs": {k: [0.0] * 3 for k, _ in BS_ROWS},
        "cf": {k: [0.0] * 3 for k, _ in CF_ROWS},
    }


def compute_hist(d):
    n = d["n"]
    I, B, C = d["is"], d["bs"], d["cf"]
    o = {}

    def col(f):
        return [f(i) for i in range(n)]

    o["gp"] = col(lambda i: I["revenue"][i] - I["cogs"][i])
    o["ebitda"] = col(lambda i: o["gp"][i] - I["opex"][i])
    o["adj"] = col(lambda i: o["ebitda"][i] + I["nonrec"][i])
    o["ebit"] = col(lambda i: o["ebitda"][i] - I["da"][i])
    o["pbt"] = col(lambda i: o["ebit"][i] - I["finance"][i] + I["other"][i])
    o["np"] = col(lambda i: o["pbt"][i] - I["tax"][i])
    o["ta"] = col(lambda i: sum(B[k][i] for k in ("cash", "recv", "inv", "oca", "ppe", "onca")))
    o["tl"] = col(lambda i: sum(B[k][i] for k in ("pay", "ocl", "std", "ltd", "lease", "eosb", "oncl")))
    o["bschk"] = col(lambda i: o["ta"][i] - o["tl"][i] - B["equity"][i])
    o["nwc"] = col(lambda i: B["recv"][i] + B["inv"][i] + B["oca"][i] - B["pay"][i] - B["ocl"][i])
    o["debt"] = col(lambda i: B["std"][i] + B["ltd"][i] + B["lease"][i])
    o["netdebt"] = col(lambda i: o["debt"][i] - B["cash"][i])
    o["cfnet"] = col(lambda i: C["cfo"][i] - C["capex"][i] + C["oinv"][i] + C["cff"][i])
    o["cfclose"] = col(lambda i: C["open"][i] + o["cfnet"][i])
    o["cfchk"] = col(lambda i: o["cfclose"][i] - B["cash"][i])
    return o


def auto_assumptions(d, a=None):
    """Derive forecast drivers from the historical data (user may overwrite)."""
    a = copy.deepcopy(a or DEFAULT_A)
    h, n = compute_hist(d), d["n"]
    R = d["is"]["revenue"][:n]
    N = int(a["fyears"])
    tg = a["tg"]
    cagr = (R[-1] / R[0]) ** (1 / (n - 1)) - 1 if n > 1 and R[0] > 0 and R[-1] > 0 else 0.05
    g0 = min(max(cagr, 0.03), 0.15)
    a["growth"] = [round(g0 + (tg - g0) * t / max(N - 1, 1), 3) for t in range(N)]
    m = h["adj"][-1] / R[-1] if R[-1] else 0.0
    a["margin"] = [round(m, 4)] * N
    sr = sum(R)
    a["da_pct"] = round(sum(d["is"]["da"][:n]) / sr, 4) if sr else 0.03
    cx = sum(d["cf"]["capex"][:n])
    a["capex_pct"] = round(cx / sr, 4) if sr and cx > 0 else round(a["da_pct"] * 1.1, 4)
    a["nwc_pct"] = round(h["nwc"][-1] / R[-1], 4) if R[-1] else 0.0
    return a


# =====================================================================================
#  4.  VALUATION ENGINE
# =====================================================================================
def calc_wacc(a):
    t, wd = a["tax"], a["w_debt"]
    we = 1 - wd
    de = wd / we if we > 0 else 0.0
    beta_l = a["beta_u"] * (1 + (1 - t) * de)
    ke = a["rf"] + beta_l * a["erp"] + a["crp"] + a["size"] + a["spec"]
    kd_at = a["kd"] * (1 - t)
    calc = we * ke + wd * kd_at
    used = a["wacc_override"] if a.get("wacc_override") else calc
    return dict(we=we, wd=wd, de=de, beta_l=beta_l, ke=ke, kd_at=kd_at, calc=calc, wacc=used)


def run_dcf(d, a, wacc=None, g=None, exit_mult=None):
    h, n, N = compute_hist(d), d["n"], int(a["fyears"])
    w = calc_wacc(a)["wacc"] if wacc is None else wacc
    g = a["tg"] if g is None else g
    em = a["exit_mult"] if exit_mult is None else exit_mult
    gr, mg = fit(a["growth"], N), fit(a["margin"], N)
    mid = bool(a["mid_year"])
    rev_prev, nwc_prev = d["is"]["revenue"][n - 1], h["nwc"][n - 1]
    rows, pv_sum = [], 0.0
    for t in range(1, N + 1):
        rev = rev_prev * (1 + gr[t - 1])
        ebitda = rev * mg[t - 1]
        da = rev * a["da_pct"]
        ebit = ebitda - da
        tax = max(ebit, 0.0) * a["tax"]
        nopat = ebit - tax
        capex = rev * a["capex_pct"]
        nwc = rev * a["nwc_pct"]
        dnwc = nwc - nwc_prev
        fcff = nopat + da - capex - dnwc
        per = t - 0.5 if mid else float(t)
        df = 1 / (1 + w) ** per
        pv = fcff * df
        pv_sum += pv
        rows.append(dict(t=t, growth=gr[t - 1], rev=rev, ebitda=ebitda, margin=mg[t - 1], da=da, ebit=ebit,
                         tax=tax, nopat=nopat, capex=capex, dnwc=dnwc, fcff=fcff, per=per, df=df, pv=pv))
        rev_prev, nwc_prev = rev, nwc
    last = rows[-1]
    # terminal year (N+1) - normalised
    rev_tv = last["rev"] * (1 + g)
    ebitda_tv = rev_tv * mg[-1]
    da_tv = rev_tv * a["da_pct"]
    ebit_tv = ebitda_tv - da_tv
    nopat_tv = ebit_tv * (1 - a["tax"]) if ebit_tv > 0 else ebit_tv
    fcff_tv = nopat_tv + da_tv - da_tv * a["tcapex"] - a["nwc_pct"] * (rev_tv - last["rev"])
    mid_adj = (1 + w) ** 0.5 if mid else 1.0
    ok_g = w > g
    tv_g = fcff_tv / (w - g) if ok_g else NAN
    pv_tv_g = tv_g / (1 + w) ** (N - (0.5 if mid else 0.0)) if ok_g else NAN
    tv_e = last["ebitda"] * em
    pv_tv_e = tv_e / (1 + w) ** N
    ev_g = pv_sum + pv_tv_g if ok_g else NAN
    ev_e = pv_sum + pv_tv_e
    use_g = a["tv_method"] == TV_CHOICES[0]
    ev = ev_g if use_g else ev_e
    tv_eq_g = tv_g * mid_adj if ok_g else NAN                       # Gordon TV restated to end-year-N basis
    imp_mult = tv_eq_g / last["ebitda"] if ok_g and last["ebitda"] else NAN
    tv_e_adj = tv_e / mid_adj
    denom = tv_e_adj + last["fcff"]
    imp_g = (tv_e_adj * w - last["fcff"]) / denom if denom else NAN
    pv_tv = pv_tv_g if use_g else pv_tv_e
    return dict(ok=(ok_g if use_g else True), wacc=w, g=g, exit_mult=em, rows=rows, pv_fcff=pv_sum,
                fcff_tv=fcff_tv, tv_g=tv_g, pv_tv_g=pv_tv_g, ev_g=ev_g, tv_e=tv_e, pv_tv_e=pv_tv_e, ev_e=ev_e,
                ev=ev, use_g=use_g, tv_share=sdiv(pv_tv, ev) if ev == ev else NAN, imp_mult=imp_mult, imp_g=imp_g)


def bridge(d, a, ev):
    n = d["n"]
    i = n - 1
    B = d["bs"]
    items = [("Short-term borrowings", -B["std"][i]), ("Long-term borrowings", -B["ltd"][i])]
    if a["inc_lease"]:
        items.append(("Lease liabilities", -B["lease"][i]))
    if a["inc_eosb"]:
        items.append(("End-of-service benefits & similar provisions", -B["eosb"][i]))
    if a["other_debt"]:
        items.append(("Other debt-like items", -a["other_debt"]))
    if a["minority"]:
        items.append(("Non-controlling interests", -a["minority"]))
    items.append(("Cash & bank balances (surplus portion)", B["cash"][i] * a["nonop_cash"]))
    if a["nonop_assets"]:
        items.append(("Non-operating assets / investments", a["nonop_assets"]))
    net = sum(v for _, v in items)
    eq_pre = ev + net if ev == ev else NAN
    eq = eq_pre * (1 + a["ctrl"]) * (1 - a["dlom"]) if eq_pre == eq_pre else NAN
    return dict(items=items, net=net, eq_pre=eq_pre, eq=eq)


def ebitda_basis(d, a, mode=None):
    e = compute_hist(d)["adj"]
    n = len(e)
    mode = mode or a["basis"]
    if mode == BASIS_CHOICES[0]:
        return e[-1]
    if mode == BASIS_CHOICES[1]:
        return sum(e) / n
    w = list(range(1, n + 1))
    return sum(x * y for x, y in zip(e, w)) / sum(w)


def valuate(d, a):
    w0 = calc_wacc(a)["wacc"]
    dcf = {"base": run_dcf(d, a)}
    if a["tv_method"] == TV_CHOICES[0]:
        dcf["low"] = run_dcf(d, a, wacc=w0 + 0.01, g=a["tg"] - 0.005)
        dcf["high"] = run_dcf(d, a, wacc=w0 - 0.01, g=a["tg"] + 0.005)
    else:
        dcf["low"] = run_dcf(d, a, wacc=w0 + 0.01, exit_mult=a["exit_mult"] - 1)
        dcf["high"] = run_dcf(d, a, wacc=w0 - 0.01, exit_mult=a["exit_mult"] + 1)
    eb = ebitda_basis(d, a)
    mult = {"low": eb * a["m_low"], "base": eb * a["m_base"], "high": eb * a["m_high"]}
    wsum = (a["w_dcf"] + a["w_mult"]) or 1.0
    wd, wm = a["w_dcf"] / wsum, a["w_mult"] / wsum
    ev_d = {k: dcf[k]["ev"] for k in dcf}
    blend = {k: wd * ev_d[k] + wm * mult[k] for k in ev_d}
    eq = lambda dct: {k: bridge(d, a, v)["eq"] for k, v in dct.items()}
    return dict(dcf=dcf, ev_dcf=ev_d, ev_mult=mult, ev_blend=blend, eq_dcf=eq(ev_d), eq_mult=eq(mult),
                eq_blend=eq(blend), ebitda_used=eb, wd=wd, wm=wm, bridge=bridge(d, a, blend["base"]), wacc=calc_wacc(a))


def sens_dcf(d, a):
    w0 = calc_wacc(a)["wacc"]
    dws = [-0.02, -0.01, 0.0, 0.01, 0.02]
    use_g = a["tv_method"] == TV_CHOICES[0]
    cols = [-0.01, -0.005, 0.0, 0.005, 0.01] if use_g else [-1.0, -0.5, 0.0, 0.5, 1.0]
    heads = [f"g {(a['tg'] + c) * 100:.1f}%" for c in cols] if use_g else [f"{a['exit_mult'] + c:.1f}x" for c in cols]
    rows = []
    for dw in dws:
        vals = []
        for c in cols:
            r = run_dcf(d, a, wacc=w0 + dw, g=(a["tg"] + c) if use_g else None,
                        exit_mult=None if use_g else a["exit_mult"] + c)
            vals.append(bridge(d, a, r["ev"])["eq"] if r["ok"] else NAN)
        rows.append((f"WACC {(w0 + dw) * 100:.2f}%", vals, "num!" if dw == 0 else "num"))
    return heads, rows


def sens_mult(d, a):
    heads = ["Latest year", "Average of years", "Weighted average"]
    ebs = [ebitda_basis(d, a, m) for m in BASIS_CHOICES]
    rows = []
    for dm in (-1.0, -0.5, 0.0, 0.5, 1.0):
        m = a["m_base"] + dm
        rows.append((f"EV/EBITDA {m:.1f}x", [bridge(d, a, e * m)["eq"] for e in ebs], "num!" if dm == 0 else "num"))
    return heads, rows, ebs


def check_inputs(d, a):
    """Returns (errors, warnings)."""
    err, warn = [], []
    n = d["n"]
    h = compute_hist(d)
    for i in range(n):
        if d["is"]["revenue"][i] <= 0:
            err.append(f"Revenue for {d['years'][i]} must be greater than zero.")
    if not 3 <= int(a["fyears"]) <= 10:
        err.append("Explicit forecast period must be between 3 and 10 years.")
    if a["w_dcf"] + a["w_mult"] <= 0:
        err.append("Method weights must sum to more than zero.")
    if not 0 <= a["w_debt"] < 1:
        err.append("Target debt weight must be between 0% and <100%.")
    w = calc_wacc(a)["wacc"]
    if a["tv_method"] == TV_CHOICES[0] and w <= a["tg"]:
        err.append(f"WACC ({w * 100:.2f}%) must exceed terminal growth ({a['tg'] * 100:.2f}%).")
    for i in range(n):
        if abs(h["bschk"][i]) > 1:
            warn.append(f"Balance sheet {d['years'][i]} does not balance (difference {fmt_val(h['bschk'][i])}).")
        if abs(h["cfchk"][i]) > 1:
            warn.append(f"Cash flow {d['years'][i]}: computed closing cash differs from balance-sheet cash by {fmt_val(h['cfchk'][i])}.")
    if not err and h["adj"][-1] <= 0:
        warn.append("Latest adjusted EBITDA is not positive - multiple-based and DCF results are not meaningful.")
    if n < 3:
        warn.append(f"Only {n} year(s) of history supplied - trend-based defaults (growth, margins) are less reliable.")
    return err, warn


# =====================================================================================
#  5.  REPORT MODEL  (shared by GUI, Excel and HTML)
# =====================================================================================
def T(title, headers, rows, note=""):
    return {"title": title, "headers": headers, "rows": rows, "note": note}


def build_report(d, a):
    n = d["n"]
    yrs, cur = d["years"][:n], d["currency"]
    h = compute_hist(d)
    I, B, C = d["is"], d["bs"], d["cf"]
    V = valuate(d, a)
    Wc = V["wacc"]
    base = V["dcf"]["base"]
    L = lambda src, k: src[k][:n]
    S = []                                                       # sections: (name, [tables])

    # ---------------- summary
    cases = ["Low", "Base", "High"]
    ks = ["low", "base", "high"]
    net_adj = V["bridge"]["net"]
    ev_b = V["ev_blend"]
    eq_b = V["eq_blend"]
    np_last = h["np"][-1]
    sm = [
        ("DCF - enterprise value", [V["ev_dcf"][k] for k in ks], "num"),
        ("EBITDA multiple - enterprise value", [V["ev_mult"][k] for k in ks], "num"),
        (f"Concluded enterprise value (weights {V['wd'] * 100:.0f}% / {V['wm'] * 100:.0f}%)", [ev_b[k] for k in ks], "num!"),
        ("Net debt, debt-like items & surplus assets", [net_adj] * 3, "num"),
        ("Equity value - DCF", [V["eq_dcf"][k] for k in ks], "num"),
        ("Equity value - EBITDA multiple", [V["eq_mult"][k] for k in ks], "num"),
        ("Concluded equity value (100% basis)", [eq_b[k] for k in ks], "num!"),
        ("Implied EV / adjusted EBITDA (latest year)", [sdiv(ev_b[k], h["adj"][-1]) for k in ks], "mult"),
        ("Implied equity value / net profit (latest year)", [sdiv(eq_b[k], np_last) if np_last > 0 else NAN for k in ks], "mult"),
    ]
    br = [(lbl, [v], "num") for lbl, v in V["bridge"]["items"]]
    br.append(("Net adjustments (EV to equity)", [V["bridge"]["net"]], "num!"))
    br.append(("Equity value before DLOM / control premium", [V["bridge"]["eq_pre"]], "num"))
    br.append(("Concluded equity value (base)", [V["bridge"]["eq"]], "num!"))

    obs = []
    err, warn = check_inputs(d, a)
    obs += [("WARNING: " + w, [], "text") for w in warn]
    if base["ok"] and base["tv_share"] == base["tv_share"] and base["tv_share"] > 0.75:
        obs.append((f"Terminal value is {base['tv_share'] * 100:.0f}% of DCF enterprise value - result is highly sensitive to WACC / terminal assumptions.", [], "text"))
    if base["use_g"] and base["ok"] and Wc["wacc"] - a["tg"] < 0.04:
        obs.append((f"WACC less terminal growth spread is only {(Wc['wacc'] - a['tg']) * 100:.1f} pp - consider a lower terminal growth rate.", [], "text"))
    if base["use_g"] and base["imp_mult"] == base["imp_mult"] and abs(base["imp_mult"] / a["m_base"] - 1) > 0.25:
        obs.append((f"Gordon-growth TV implies {base['imp_mult']:.1f}x EBITDA versus a base market multiple of {a['m_base']:.1f}x - reconcile the two methods.", [], "text"))
    ed, em_ = V["ev_dcf"]["base"], V["ev_mult"]["base"]
    if ed == ed and em_ and abs(ed / em_ - 1) > 0.25:
        obs.append((f"DCF enterprise value differs from the multiple-based value by {abs(ed / em_ - 1) * 100:.0f}% - review forecast, WACC and multiple selection.", [], "text"))
    fm = fit(a["margin"], int(a["fyears"]))
    last_m = sdiv(h["adj"][-1], I["revenue"][n - 1])
    if last_m == last_m and max(fm) - last_m > 0.02:
        obs.append((f"Forecast EBITDA margin peaks {((max(fm) - last_m) * 100):.1f} pp above the latest historical adjusted margin.", [], "text"))
    if not a["inc_lease"] and B["lease"][n - 1] > 0:
        obs.append(("Lease liabilities are excluded from debt: ensure EBITDA and multiples are stated on a pre-IFRS 16 basis.", [], "text"))
    if not obs:
        obs.append(("No exceptions noted by the automated review.", [], "text"))

    dh, drows = sens_dcf(d, a)
    mh, mrows, ebs = sens_mult(d, a)
    S.append(("Summary", [
        T(f"Valuation summary ({cur})", cases, sm,
          f"Valuation date assumed: latest balance-sheet date ({yrs[-1]}). DCF range: WACC +/-1.0 pp and "
          f"{'terminal growth +/-0.5 pp' if base['use_g'] else 'exit multiple +/-1.0x'}; multiple range: "
          f"{a['m_low']:.1f}x / {a['m_base']:.1f}x / {a['m_high']:.1f}x."),
        T("Enterprise value to equity value bridge (base case)", ["Amount"], br),
        T(f"DCF sensitivity - equity value ({cur}): WACC vs {'terminal growth' if base['use_g'] else 'exit multiple'}", dh, drows),
        T(f"EBITDA multiple sensitivity - equity value ({cur})", mh, mrows,
          "Adjusted EBITDA bases: " + " | ".join(f"{k} {fmt_val(v)}" for k, v in zip(mh, ebs))),
        T("Reviewer notes & data integrity", [], obs),
    ]))

    # ---------------- DCF
    wt = [("Risk-free rate", [a["rf"]], "pct"), ("Equity risk premium", [a["erp"]], "pct"),
          ("Unlevered beta", [a["beta_u"]], "dec"), ("Target debt / equity", [Wc["de"]], "pct"),
          ("Re-levered beta", [Wc["beta_l"]], "dec"), ("Country risk premium", [a["crp"]], "pct"),
          ("Size / illiquidity premium", [a["size"]], "pct"), ("Company-specific premium", [a["spec"]], "pct"),
          ("Cost of equity (CAPM build-up)", [Wc["ke"]], "pct!"), ("Pre-tax cost of debt", [a["kd"]], "pct"),
          ("After-tax cost of debt", [Wc["kd_at"]], "pct"), ("Weight of debt", [Wc["wd"]], "pct"),
          ("Weight of equity", [Wc["we"]], "pct"), ("WACC - calculated", [Wc["calc"]], "pct!"),
          ("WACC - applied" + (" (override)" if a.get("wacc_override") else ""), [Wc["wacc"]], "pct!")]
    fr = base["rows"]
    fcols = [f"Year {r['t']}" for r in fr]
    ft = [("Revenue growth", [r["growth"] for r in fr], "pct"), ("Revenue", [r["rev"] for r in fr], "num!"),
          ("Adjusted EBITDA", [r["ebitda"] for r in fr], "num!"), ("EBITDA margin", [r["margin"] for r in fr], "pct"),
          ("Less: D&A", [-r["da"] for r in fr], "num"), ("EBIT", [r["ebit"] for r in fr], "num"),
          ("Less: tax on EBIT", [-r["tax"] for r in fr], "num"), ("NOPAT", [r["nopat"] for r in fr], "num!"),
          ("Add: D&A", [r["da"] for r in fr], "num"), ("Less: capex", [-r["capex"] for r in fr], "num"),
          ("Less: increase in net working capital", [-r["dnwc"] for r in fr], "num"),
          ("Free cash flow to firm (FCFF)", [r["fcff"] for r in fr], "num!"),
          ("Discount period (years)", [r["per"] for r in fr], "dec"), ("Discount factor", [r["df"] for r in fr], "dec"),
          ("PV of FCFF", [r["pv"] for r in fr], "num!")]
    tv = [("Sum of PV of FCFF", [base["pv_fcff"]], "num"),
          ("Terminal-year (N+1) normalised FCFF", [base["fcff_tv"]], "num"),
          ("Terminal value - Gordon growth", [base["tv_g"]], "num"), ("PV of terminal value - Gordon", [base["pv_tv_g"]], "num"),
          ("Enterprise value - Gordon growth", [base["ev_g"]], "num!"),
          ("Terminal value - exit multiple", [base["tv_e"]], "num"), ("PV of terminal value - exit multiple", [base["pv_tv_e"]], "num"),
          ("Enterprise value - exit multiple", [base["ev_e"]], "num!"),
          ("Headline DCF enterprise value (" + a["tv_method"] + ")", [base["ev"]], "num!"),
          ("Terminal value as % of enterprise value", [base["tv_share"]], "pct"),
          ("Implied exit EV/EBITDA from Gordon growth TV", [base["imp_mult"]], "mult"),
          ("Implied perpetual growth from exit multiple TV (approx.)", [base["imp_g"]], "pct")]
    S.append(("DCF", [T("WACC build-up", ["Value"], wt), T(f"Free cash flow forecast ({cur})", fcols, ft),
                       T(f"Terminal value & enterprise value ({cur})", ["Value"], tv)]))

    # ---------------- Multiple
    e_rows = [("Adjusted EBITDA - " + y, [h["adj"][i]], "num") for i, y in enumerate(yrs)]
    e_rows.append((f"EBITDA basis applied: {a['basis']}", [V["ebitda_used"]], "num!"))
    mt = [("EV/EBITDA multiple", [a["m_low"], a["m_base"], a["m_high"]], "mult"),
          ("Adjusted EBITDA", [V["ebitda_used"]] * 3, "num"),
          ("Enterprise value", [V["ev_mult"][k] for k in ks], "num!"),
          ("Net debt, debt-like items & surplus assets", [net_adj] * 3, "num"),
          ("Equity value", [V["eq_mult"][k] for k in ks], "num!")]
    S.append(("EBITDA Multiple", [T("EBITDA basis", ["Amount"], e_rows), T(f"Multiple-based valuation ({cur})", cases, mt,
                                  "Multiples are illustrative: replace with listed-peer trading multiples or precedent M&A transactions, adjusted for size and liquidity.")]))

    # ---------------- Historical
    isr = [("Revenue", L(I, "revenue"), "num!"), ("Cost of sales (excl. D&A)", L(I, "cogs"), "num"), ("Gross profit", h["gp"], "num!"),
           ("Operating expenses (excl. D&A)", L(I, "opex"), "num"), ("EBITDA - reported", h["ebitda"], "num!"),
           ("Add-back: non-recurring / owner-related", L(I, "nonrec"), "num"), ("EBITDA - adjusted (normalised)", h["adj"], "num!"),
           ("Depreciation & amortisation", L(I, "da"), "num"), ("EBIT", h["ebit"], "num!"),
           ("Finance costs (net)", L(I, "finance"), "num"), ("Other income / (expense)", L(I, "other"), "num"),
           ("Profit before tax", h["pbt"], "num!"), ("Income tax expense", L(I, "tax"), "num"), ("Net profit", h["np"], "num!")]
    bsr = [(lbl.strip(), L(B, k), "num") for k, lbl in BS_ROWS[:6]] + [("Total assets", h["ta"], "num!")]
    bsr += [(lbl.strip(), L(B, k), "num") for k, lbl in BS_ROWS[6:13]] + [("Total liabilities", h["tl"], "num!"),
                                                                           ("Total shareholders' equity", L(B, "equity"), "num!"),
                                                                           ("Balance check (should be zero)", h["bschk"], "num")]
    cfr = [("Cash at beginning of year", L(C, "open"), "num"), ("Net cash from operating activities", L(C, "cfo"), "num"),
           ("Capital expenditure", [-x for x in L(C, "capex")], "num"), ("Other investing inflow / (outflow)", L(C, "oinv"), "num"),
           ("Net cash from financing activities", L(C, "cff"), "num"), ("Net change in cash", h["cfnet"], "num!"),
           ("Cash at end of year (computed)", h["cfclose"], "num!"), ("Cash per balance sheet", L(B, "cash"), "num"),
           ("Reconciliation difference (should be zero)", h["cfchk"], "num")]
    R = L(I, "revenue")
    an = [("Revenue growth", [NAN] + [sdiv(R[i], R[i - 1]) - 1 for i in range(1, n)], "pct"),
          ("Gross margin", [sdiv(h["gp"][i], R[i]) for i in range(n)], "pct"),
          ("Adjusted EBITDA margin", [sdiv(h["adj"][i], R[i]) for i in range(n)], "pct"),
          ("EBIT margin", [sdiv(h["ebit"][i], R[i]) for i in range(n)], "pct"),
          ("Net profit margin", [sdiv(h["np"][i], R[i]) for i in range(n)], "pct"),
          ("D&A % of revenue", [sdiv(I["da"][i], R[i]) for i in range(n)], "pct"),
          ("Capex % of revenue", [sdiv(C["capex"][i], R[i]) for i in range(n)], "pct"),
          ("Net working capital", h["nwc"], "num"), ("Net working capital % of revenue", [sdiv(h["nwc"][i], R[i]) for i in range(n)], "pct"),
          ("Receivable days (DSO)", [sdiv(B["recv"][i], R[i]) * 365 for i in range(n)], "days"),
          ("Inventory days (DIO)", [sdiv(B["inv"][i], I["cogs"][i]) * 365 for i in range(n)], "days"),
          ("Payable days (DPO)", [sdiv(B["pay"][i], I["cogs"][i]) * 365 for i in range(n)], "days"),
          ("Cash conversion (CFO / adjusted EBITDA)", [sdiv(C["cfo"][i], h["adj"][i]) for i in range(n)], "pct"),
          ("Net debt incl. leases", h["netdebt"], "num"),
          ("Net debt / adjusted EBITDA", [sdiv(h["netdebt"][i], h["adj"][i]) for i in range(n)], "mult"),
          ("Interest cover (EBIT / finance costs)", [sdiv(h["ebit"][i], I["finance"][i]) for i in range(n)], "mult"),
          ("Return on invested capital (NOPAT / (equity + debt - cash))",
           [sdiv(h["ebit"][i] * (1 - a["tax"]), B["equity"][i] + h["debt"][i] - B["cash"][i]) for i in range(n)], "pct")]
    S.append(("Historical", [T(f"Income statement ({cur})", yrs, isr), T(f"Balance sheet ({cur})", yrs, bsr),
                             T(f"Cash flow statement ({cur})", yrs, cfr), T("Historical analysis & KPIs", yrs, an)]))

    # ---------------- Assumptions
    N = int(a["fyears"])
    ser = lambda lst: " / ".join(f"{x * 100:.1f}%" for x in fit(lst, N))
    at = [("Forecast period (years)", [N], "dec"), ("Revenue growth p.a.", [ser(a["growth"])], "text"),
          ("Adjusted EBITDA margin", [ser(a["margin"])], "text"), ("D&A % revenue", [a["da_pct"]], "pct"),
          ("Capex % revenue", [a["capex_pct"]], "pct"), ("NWC % revenue", [a["nwc_pct"]], "pct"),
          ("Tax rate", [a["tax"]], "pct"), ("Terminal method", [a["tv_method"]], "text"), ("Terminal growth", [a["tg"]], "pct"),
          ("Terminal capex / D&A", [a["tcapex"]], "mult"), ("Exit multiple", [a["exit_mult"]], "mult"),
          ("Mid-year convention", ["Yes" if a["mid_year"] else "No"], "text"), ("WACC applied", [Wc["wacc"]], "pct"),
          ("DLOM", [a["dlom"]], "pct"), ("Control premium", [a["ctrl"]], "pct")]
    S.append(("Assumptions", [T("Key assumptions", ["Input"], at),
                              T("Basis of preparation & disclaimer", [], [(x, [], "text") for x in METHOD_NOTES + [DISCLAIMER]])]))

    ff = [("DCF", V["eq_dcf"]["low"], V["eq_dcf"]["base"], V["eq_dcf"]["high"]),
          ("EBITDA multiple", V["eq_mult"]["low"], V["eq_mult"]["base"], V["eq_mult"]["high"]),
          ("Concluded (weighted)", eq_b["low"], eq_b["base"], eq_b["high"])]
    return dict(sections=S, V=V, football=ff, errors=err, warnings=warn)


# =====================================================================================
#  6.  EXPORTS
# =====================================================================================
XL_FMT = {"num": '#,##0;(#,##0);"-"', "pct": "0.0%", "mult": '0.00"x"', "days": "0", "dec": "0.000"}


def export_xlsx(path, d, a, rep):
    if not HAS_XLSX:
        raise RuntimeError("openpyxl is not installed.  Run:  pip install openpyxl")
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    navy = PatternFill("solid", fgColor="1F3864")
    for sec, tables in rep["sections"]:
        ws = wb.create_sheet(sec)
        ws.sheet_view.showGridLines = False
        ws.cell(1, 1, f"{d['company'] or 'Company'} - {sec}").font = Font(bold=True, size=14, color="1F3864")
        ws.cell(2, 1, f"Currency: {d['currency']}   |   Generated: {dt.date.today():%d-%b-%Y}   |   {APP_NAME} v{APP_VER}").font = Font(italic=True, color="595959")
        r = 4
        for t in tables:
            ws.cell(r, 1, t["title"]).font = Font(bold=True, size=11, color="1F3864")
            r += 1
            for j, hd in enumerate([""] + t["headers"]):
                c = ws.cell(r, 1 + j, hd)
                c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), navy, Alignment(horizontal="center")
            r += 1
            for label, vals, kind in t["rows"]:
                bold = kind.endswith("!")
                k = kind.rstrip("!")
                ws.cell(r, 1, label).font = Font(bold=bold)
                for j, v in enumerate(vals):
                    if v is None or isnan(v):
                        v = "n/m"
                    c = ws.cell(r, 2 + j, v)
                    c.number_format = XL_FMT.get(k, "General")
                    c.font, c.alignment = Font(bold=bold), Alignment(horizontal="right")
                r += 1
            if t["note"]:
                ws.cell(r, 1, t["note"]).font = Font(italic=True, color="595959")
                r += 1
            r += 1
        ws.column_dimensions["A"].width = 62
        for j in range(2, 13):
            ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = 17
    wb.save(path)


def export_html(path, d, a, rep):
    css = ("body{font-family:Segoe UI,Arial,sans-serif;margin:32px;color:#222}h1{color:#1F3864;margin-bottom:0}"
           "h2{color:#1F3864;border-bottom:2px solid #1F3864;padding-bottom:4px;margin-top:34px}"
           "h3{margin:18px 0 6px;color:#1F3864}table{border-collapse:collapse;width:100%;font-size:13px}"
           "th{background:#1F3864;color:#fff;padding:6px 10px;text-align:right}th:first-child{text-align:left}"
           "td{padding:4px 10px;border-bottom:1px solid #ddd;text-align:right}td:first-child{text-align:left}"
           "tr.b td{font-weight:bold;background:#EEF2F9}.n{font-size:12px;color:#555;font-style:italic;margin:4px 0}"
           ".sub{color:#555;margin-top:2px}@media print{h2{page-break-before:always}}")
    out = [f"<html><head><meta charset='utf-8'><title>Valuation report</title><style>{css}</style></head><body>",
           f"<h1>{_html.escape(d['company'] or 'Company')} - Business valuation report</h1>",
           f"<div class='sub'>Currency: {_html.escape(d['currency'])} | Generated {dt.date.today():%d %B %Y} | {APP_NAME} v{APP_VER}</div>"]
    for sec, tables in rep["sections"]:
        out.append(f"<h2>{_html.escape(sec)}</h2>")
        for t in tables:
            out.append(f"<h3>{_html.escape(t['title'])}</h3><table>")
            if t["headers"]:
                out.append("<tr><th></th>" + "".join(f"<th>{_html.escape(str(x))}</th>" for x in t["headers"]) + "</tr>")
            for label, vals, kind in t["rows"]:
                cls = " class='b'" if kind.endswith("!") else ""
                out.append(f"<tr{cls}><td>{_html.escape(label)}</td>" + "".join(f"<td>{_html.escape(fmt_val(v, kind))}</td>" for v in vals) + "</tr>")
            out.append("</table>")
            if t["note"]:
                out.append(f"<div class='n'>{_html.escape(t['note'])}</div>")
    out.append("</body></html>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def selftest():
    d = copy.deepcopy(SAMPLE)
    a = auto_assumptions(d)
    rep = build_report(d, a)
    V = rep["V"]
    print("Sample company :", d["company"])
    print("WACC           : %.2f%%" % (V["wacc"]["wacc"] * 100))
    print("DCF EV (L/B/H) :", [fmt_val(V["ev_dcf"][k]) for k in ("low", "base", "high")])
    print("Multiple EV    :", [fmt_val(V["ev_mult"][k]) for k in ("low", "base", "high")])
    print("Equity blended :", [fmt_val(V["eq_blend"][k]) for k in ("low", "base", "high")])
    print("Errors/Warnings:", rep["errors"], rep["warnings"])


# =====================================================================================
#  7.  GUI  (tkinter)
# =====================================================================================
if HAS_TK:

    class ScrollFrame(ttk.Frame):
        def __init__(self, parent):
            super().__init__(parent)
            self.canvas = tk.Canvas(self, highlightthickness=0, background="#FFFFFF")
            vs = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
            self.inner = ttk.Frame(self.canvas, padding=10)
            self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
            self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
            self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
            self.canvas.configure(yscrollcommand=vs.set)
            self.canvas.pack(side="left", fill="both", expand=True)
            vs.pack(side="right", fill="y")

        def clear(self):
            for w in self.inner.winfo_children():
                w.destroy()

    class App(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title(f"{APP_NAME} v{APP_VER}")
            self.geometry("1340x840")
            self.minsize(1100, 700)
            self.rep = None
            self.sv, self.entries, self.comp, self.av, self.akinds = {}, {}, {}, {}, {}
            self._pending = None
            self.company, self.currency, self.nyears = tk.StringVar(), tk.StringVar(value="OMR"), tk.StringVar(value="3")
            self.yv = [tk.StringVar(value=f"Year {i + 1}") for i in range(3)]
            self.status = tk.StringVar(value="Ready - load the sample data or key in your own figures, then press Calculate.")
            self._style()
            self._header()
            tk.Label(self, textvariable=self.status, anchor="w", bg="#1F3864", fg="white", padx=10, pady=4).pack(fill="x", side="bottom")
            self.nb = ttk.Notebook(self)
            self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 4))
            self.bind_all("<MouseWheel>", self._wheel_all)
            self.bind_all("<Button-4>", self._wheel_all)
            self.bind_all("<Button-5>", self._wheel_all)
            self._stmt_tab("is", "1  Income Statement", IS_ROWS, COMP_IS,
                           "Enter amounts for each year, oldest on the left (with fewer than 3 years use the left-most columns). Costs as positive numbers; excl. depreciation.")
            self._stmt_tab("bs", "2  Balance Sheet", BS_ROWS, COMP_BS,
                           "Year-end balances. Total equity must equal total assets less total liabilities.")
            self._stmt_tab("cf", "3  Cash Flow", CF_ROWS, COMP_CF,
                           "Operating, investing and financing totals; capex entered as a positive outflow.")
            self._assump_tab()
            self.t_hist, self.t_dcf, self.t_mult = (self._result_tab(x) for x in ("5  Historical Analysis", "6  DCF", "7  EBITDA Multiple"))
            self._summary_tab()
            self._menu()
            self.load_data(SAMPLE)
            self.write_assumptions(auto_assumptions(SAMPLE))
            self.calculate(silent=True)

        # ---------------------------------------------------------------- layout
        def _wheel_all(self, e):
            try:
                w = self.nametowidget(self.nb.select())
            except Exception:
                return
            if isinstance(w, ScrollFrame):
                up = (getattr(e, "num", 0) == 4) or (getattr(e, "delta", 0) > 0)
                w.canvas.yview_scroll(-3 if up else 3, "units")

        def _style(self):
            s = ttk.Style(self)
            try:
                s.theme_use("clam")
            except Exception:
                pass
            s.configure("TNotebook.Tab", padding=(14, 6), font=("Segoe UI", 10, "bold"))
            s.configure("H.TLabel", font=("Segoe UI", 10, "bold"), foreground="#1F3864")
            s.configure("Note.TLabel", foreground="#555555", font=("Segoe UI", 9, "italic"))
            s.configure("Treeview", rowheight=22, font=("Segoe UI", 9))
            s.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#1F3864", foreground="white")
            s.configure("Go.TButton", font=("Segoe UI", 10, "bold"))

        def _header(self):
            f = ttk.Frame(self, padding=(10, 8))
            f.pack(fill="x")
            ttk.Label(f, text="Company").grid(row=0, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.company, width=30).grid(row=0, column=1, padx=6)
            ttk.Label(f, text="Currency").grid(row=0, column=2, sticky="w")
            ttk.Entry(f, textvariable=self.currency, width=7).grid(row=0, column=3, padx=6)
            ttk.Label(f, text="Years of history").grid(row=0, column=4, sticky="w")
            cb = ttk.Combobox(f, textvariable=self.nyears, values=["1", "2", "3"], width=3, state="readonly")
            cb.grid(row=0, column=5, padx=6)
            cb.bind("<<ComboboxSelected>>", lambda e: self._apply_n())
            for j, (txt, cmd, sty) in enumerate([("Load sample", lambda: self.load_sample(), "TButton"),
                                                 ("Clear all", self.clear_all, "TButton"),
                                                 ("Open project", self.open_project, "TButton"),
                                                 ("Save project", self.save_project, "TButton"),
                                                 ("Export Excel", self.do_xlsx, "TButton"),
                                                 ("Export HTML", self.do_html, "TButton"),
                                                 ("Calculate valuation", self.calculate, "Go.TButton")]):
                ttk.Button(f, text=txt, command=cmd, style=sty).grid(row=0, column=6 + j, padx=3)

        def _menu(self):
            m = tk.Menu(self)
            hm = tk.Menu(m, tearoff=0)
            hm.add_command(label="Methodology & disclaimer", command=lambda: messagebox.showinfo(
                "Methodology", "\n\n".join(METHOD_NOTES) + "\n\n" + DISCLAIMER))
            hm.add_command(label="About", command=lambda: messagebox.showinfo("About", f"{APP_NAME} v{APP_VER}\nDCF and EBITDA-multiple valuation."))
            m.add_cascade(label="Help", menu=hm)
            self.config(menu=m)

        def _stmt_tab(self, sec, title, rows, comps, note):
            f = ttk.Frame(self.nb, padding=14)
            self.nb.add(f, text=title)
            ttk.Label(f, text=note, style="Note.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
            ttk.Label(f, text="Line item", style="H.TLabel").grid(row=1, column=0, sticky="w")
            for i in range(3):
                ttk.Entry(f, textvariable=self.yv[i], width=17, justify="center").grid(row=1, column=i + 1, padx=4, pady=2)
            r = 2
            for k, label in rows:
                ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", padx=(0, 14))
                for i in range(3):
                    v = tk.StringVar(value="0")
                    self.sv[(sec, k, i)] = v
                    e = ttk.Entry(f, textvariable=v, width=17, justify="right")
                    e.grid(row=r, column=i + 1, padx=4, pady=1)
                    e.bind("<FocusOut>", lambda ev, v=v: self._fmt_entry(v))
                    v.trace_add("write", lambda *x: self._sched())
                    self.entries[(sec, k, i)] = e
                r += 1
            ttk.Separator(f).grid(row=r, column=0, columnspan=4, sticky="ew", pady=8)
            r += 1
            for k, label in comps:
                ttk.Label(f, text=label, style="H.TLabel").grid(row=r, column=0, sticky="w")
                for i in range(3):
                    v = tk.StringVar()
                    lb = ttk.Label(f, textvariable=v, anchor="e", width=18, font=("Segoe UI", 10, "bold"))
                    lb.grid(row=r, column=i + 1, padx=4, sticky="e")
                    self.comp[(k, i)] = (v, lb)
                r += 1

        def _assump_tab(self):
            sf = ScrollFrame(self.nb)
            self.nb.add(sf, text="4  Assumptions")
            body = sf.inner
            bar = ttk.Frame(body)
            bar.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
            ttk.Button(bar, text="Auto-fill drivers from historical data", command=self.autofill).pack(side="left", padx=4)
            ttk.Button(bar, text="Reset to defaults", command=lambda: self.write_assumptions(DEFAULT_A)).pack(side="left", padx=4)
            self.wacc_var = tk.StringVar()
            ttk.Label(bar, textvariable=self.wacc_var, style="H.TLabel").pack(side="left", padx=18)
            for gi, (group, items) in enumerate(A_SPEC):
                lf = ttk.LabelFrame(body, text=group, padding=10)
                lf.grid(row=1 + gi // 2, column=gi % 2, sticky="nsew", padx=6, pady=6)
                for r, (key, label, kind) in enumerate(items):
                    ttk.Label(lf, text=label).grid(row=r, column=0, sticky="w", pady=2, padx=(0, 10))
                    self.akinds[key] = kind
                    if kind == "bool":
                        v = tk.BooleanVar()
                        ttk.Checkbutton(lf, variable=v).grid(row=r, column=1, sticky="w")
                    elif kind.startswith("choice"):
                        v = tk.StringVar()
                        ttk.Combobox(lf, textvariable=v, values=kind.split(":")[1].split("|"), state="readonly", width=32).grid(row=r, column=1, sticky="w")
                    else:
                        v = tk.StringVar()
                        ttk.Entry(lf, textvariable=v, width=34 if kind == "pcts" else 14, justify="right").grid(row=r, column=1, sticky="w")
                    v.trace_add("write", lambda *x: self._sched())
                    self.av[key] = v
            for c in (0, 1):
                body.columnconfigure(c, weight=1)

        def _result_tab(self, title):
            sf = ScrollFrame(self.nb)
            self.nb.add(sf, text=title)
            return sf

        def _summary_tab(self):
            self.t_sum = ScrollFrame(self.nb)
            self.nb.add(self.t_sum, text="8  Valuation Summary")
            self.ff = None

        # ---------------------------------------------------------------- data <-> widgets
        def _fmt_entry(self, v):
            try:
                x = parse_num(v.get())
            except ValueError:
                return
            s = f"{x:,.2f}"
            v.set(s.rstrip("0").rstrip(".") if "." in s else s)

        def _sched(self):
            if self._pending:
                self.after_cancel(self._pending)
            self._pending = self.after(150, self.refresh_computed)

        def _apply_n(self):
            n = int(self.nyears.get())
            for (sec, k, i), e in self.entries.items():
                e.configure(state="normal" if i < n else "disabled")
            self.refresh_computed()

        def collect_data(self, strict=True):
            d = blank_data()
            d["company"], d["currency"] = self.company.get().strip(), self.currency.get().strip() or "OMR"
            d["n"] = int(self.nyears.get())
            d["years"] = [v.get().strip() or f"Year {i + 1}" for i, v in enumerate(self.yv)]
            for (sec, k, i), v in self.sv.items():
                try:
                    d[sec][k][i] = parse_num(v.get())
                except ValueError:
                    if strict:
                        raise ValueError(f"Invalid number '{v.get()}' in {sec.upper()} - {k} - {d['years'][i]}")
            return d

        def load_data(self, d):
            self.company.set(d.get("company", ""))
            self.currency.set(d.get("currency", "OMR"))
            self.nyears.set(str(d.get("n", 3)))
            for i in range(3):
                self.yv[i].set(d["years"][i] if i < len(d["years"]) else f"Year {i + 1}")
            for (sec, k, i), v in self.sv.items():
                vals = d[sec][k]
                x = vals[i] if i < len(vals) else 0
                s = f"{x:,.2f}"
                v.set(s.rstrip("0").rstrip(".") if "." in s else s)
            self._apply_n()

        def read_assumptions(self, strict=True):
            a = copy.deepcopy(DEFAULT_A)
            for key, kind in self.akinds.items():
                raw = self.av[key].get()
                try:
                    if kind == "pct":
                        a[key] = parse_num(raw) / 100
                    elif kind == "pcts":
                        vals = [parse_num(x) / 100 for x in re.split(r"[;,\s]+", str(raw).strip()) if x]
                        if not vals:
                            raise ValueError("empty")
                        a[key] = vals
                    elif kind == "num":
                        a[key] = parse_num(raw)
                    elif kind == "int":
                        a[key] = int(parse_num(raw))
                    elif kind == "bool":
                        a[key] = bool(raw)
                    else:
                        a[key] = raw
                except ValueError:
                    if strict:
                        raise ValueError(f"Invalid value '{raw}' for assumption: {key}")
            return a

        def write_assumptions(self, a):
            for key, kind in self.akinds.items():
                x = a[key]
                if kind == "pct":
                    self.av[key].set(pc(x))
                elif kind == "pcts":
                    self.av[key].set(", ".join(pc(v, 2) for v in x))
                elif kind in ("num",):
                    self.av[key].set(f"{x:g}")
                elif kind == "int":
                    self.av[key].set(str(int(x)))
                else:
                    self.av[key].set(x)

        def refresh_computed(self):
            self._pending = None
            try:
                d = self.collect_data(strict=False)
                h = compute_hist(d)
                n = d["n"]
                for (k, i), (var, lb) in self.comp.items():
                    if i < n:
                        x = h[k][i]
                        var.set(fmt_val(x, "num"))
                        if k.endswith("chk"):
                            lb.configure(foreground="#C00000" if abs(x) > 1 else "#2E7D32")
                    else:
                        var.set("")
                a = self.read_assumptions(strict=False)
                self.wacc_var.set(f"Applied WACC: {calc_wacc(a)['wacc'] * 100:.2f}%")
            except Exception:
                pass

        # ---------------------------------------------------------------- commands
        def load_sample(self):
            self.load_data(SAMPLE)
            self.write_assumptions(auto_assumptions(SAMPLE))
            self.status.set("Sample data loaded (fictional facility-management & catering company).")

        def clear_all(self):
            if not messagebox.askyesno("Clear", "Clear all financial data and reset assumptions?"):
                return
            self.load_data(blank_data())
            self.write_assumptions(DEFAULT_A)
            self.company.set("")

        def autofill(self):
            try:
                d = self.collect_data()
                self.write_assumptions(auto_assumptions(d, self.read_assumptions(strict=False)))
                self.status.set("Forecast drivers derived from historical data - review and adjust.")
            except ValueError as ex:
                messagebox.showerror("Input error", str(ex))

        def save_project(self):
            try:
                d, a = self.collect_data(), self.read_assumptions()
            except ValueError as ex:
                messagebox.showerror("Input error", str(ex))
                return
            p = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Valuation project", "*.json")])
            if p:
                with open(p, "w", encoding="utf-8") as f:
                    json.dump({"data": d, "assumptions": a}, f, indent=1)
                self.status.set(f"Saved {p}")

        def open_project(self):
            p = filedialog.askopenfilename(filetypes=[("Valuation project", "*.json")])
            if not p:
                return
            try:
                with open(p, encoding="utf-8") as f:
                    j = json.load(f)
                self.load_data(j["data"])
                self.write_assumptions({**DEFAULT_A, **j["assumptions"]})
                self.status.set(f"Opened {p}")
            except Exception as ex:
                messagebox.showerror("Open failed", str(ex))

        def calculate(self, silent=False):
            try:
                d, a = self.collect_data(), self.read_assumptions()
            except ValueError as ex:
                messagebox.showerror("Input error", str(ex))
                return
            err, _ = check_inputs(d, a)
            if err:
                messagebox.showerror("Cannot calculate", "\n".join(err))
                return
            self.rep = build_report(d, a)
            self.d, self.a = d, a
            sec = dict(self.rep["sections"])
            self.render(self.t_hist, sec["Historical"])
            self.render(self.t_dcf, sec["DCF"])
            self.render(self.t_mult, sec["EBITDA Multiple"])
            self.render_summary(sec["Summary"], sec["Assumptions"])
            V = self.rep["V"]
            self.status.set(f"Concluded equity value (base): {d['currency']} {fmt_val(V['eq_blend']['base'])}   |   "
                            f"DCF EV {fmt_val(V['ev_dcf']['base'])}   |   Multiple EV {fmt_val(V['ev_mult']['base'])}")
            if not silent:
                self.nb.select(self.t_sum)

        def render(self, sf, tables, clear=True):
            if clear:
                sf.clear()
            for t in tables:
                ttk.Label(sf.inner, text=t["title"], style="H.TLabel").pack(anchor="w", pady=(12, 3))
                cols = ["_l"] + [f"c{j}" for j in range(len(t["headers"]))]
                tv = ttk.Treeview(sf.inner, columns=cols, show="headings", height=len(t["rows"]), selectmode="none")
                lw = min(max(max((len(r[0]) for r in t["rows"]), default=20) * 7, 300), 760)
                tv.heading("_l", text="", anchor="w")
                tv.column("_l", width=lw, anchor="w", stretch=not t["headers"])
                for j, hd in enumerate(t["headers"]):
                    tv.heading(f"c{j}", text=str(hd), anchor="e")
                    tv.column(f"c{j}", width=118, anchor="e", stretch=False)
                tv.tag_configure("b", font=("Segoe UI", 9, "bold"), background="#EEF2F9")
                for label, vals, kind in t["rows"]:
                    tv.insert("", "end", values=[label] + [fmt_val(v, kind) for v in vals], tags=("b",) if kind.endswith("!") else ())
                tv.pack(anchor="w")
                if t["note"]:
                    ttk.Label(sf.inner, text=t["note"], style="Note.TLabel", wraplength=1100).pack(anchor="w", pady=2)

        def render_summary(self, summary, assumptions):
            sf = self.t_sum
            sf.clear()
            ttk.Label(sf.inner, text="Equity value range - football field", style="H.TLabel").pack(anchor="w")
            self.ff = tk.Canvas(sf.inner, width=1000, height=210, background="#FFFFFF", highlightthickness=1, highlightbackground="#CCCCCC")
            self.ff.pack(anchor="w", pady=6)
            self.draw_ff(self.rep["football"], self.d["currency"])
            self.render(sf, summary + assumptions[1:], clear=False)

        def draw_ff(self, rows, cur):
            c = self.ff
            c.delete("all")
            vals = [v for _, lo, b, hi in rows for v in (lo, b, hi) if v == v]
            if not vals:
                return
            lo_v, hi_v = min(vals), max(vals)
            pad = (hi_v - lo_v) * 0.15 or abs(hi_v) * 0.1 or 1
            lo_v, hi_v = lo_v - pad, hi_v + pad
            x0, x1 = 230, 960
            X = lambda v: x0 + (v - lo_v) / (hi_v - lo_v) * (x1 - x0)
            cols = ["#2F5597", "#548235", "#C55A11"]
            for k in range(6):
                v = lo_v + (hi_v - lo_v) * k / 5
                c.create_line(X(v), 22, X(v), 180, fill="#E3E3E3")
                c.create_text(X(v), 192, text=fmt_val(v), font=("Segoe UI", 8), fill="#555555")
            for i, (name, lo, b, hi) in enumerate(rows):
                y = 40 + i * 50
                c.create_text(10, y + 10, text=name, anchor="w", font=("Segoe UI", 10, "bold"))
                if lo == lo and hi == hi:
                    c.create_rectangle(X(lo), y, X(hi), y + 22, fill=cols[i % 3], outline="")
                    c.create_line(X(b), y - 4, X(b), y + 26, width=3, fill="#FFFFFF")
                    c.create_text(X(lo) - 4, y + 11, text=fmt_val(lo), anchor="e", font=("Segoe UI", 8))
                    c.create_text(X(hi) + 4, y + 11, text=fmt_val(hi), anchor="w", font=("Segoe UI", 8))
                    c.create_text(X(b), y - 9, text=fmt_val(b), font=("Segoe UI", 8, "bold"))
            c.create_text(10, 8, text=f"{cur} - white tick = base case", anchor="w", font=("Segoe UI", 8, "italic"), fill="#555555")

        def _need(self):
            if not self.rep:
                self.calculate(silent=True)
            return bool(self.rep)

        def do_xlsx(self):
            if not self._need():
                return
            p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel workbook", "*.xlsx")],
                                             initialfile="Valuation_Report.xlsx")
            if p:
                try:
                    export_xlsx(p, self.d, self.a, self.rep)
                    self.status.set(f"Excel report saved: {p}")
                except Exception as ex:
                    messagebox.showerror("Export failed", str(ex))

        def do_html(self):
            if not self._need():
                return
            p = filedialog.asksaveasfilename(defaultextension=".html", filetypes=[("HTML report", "*.html")],
                                             initialfile="Valuation_Report.html")
            if p:
                export_html(p, self.d, self.a, self.rep)
                self.status.set(f"HTML report saved: {p}")
                try:
                    os.startfile(p)                      # Windows convenience
                except Exception:
                    pass


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    if not HAS_TK:
        print("tkinter is not available in this Python installation.\nInstall Python from python.org (tcl/tk is included) "
              "or run with --selftest to test the engine only.")
        sys.exit(1)
    App().mainloop()


if __name__ == "__main__":
    main()
