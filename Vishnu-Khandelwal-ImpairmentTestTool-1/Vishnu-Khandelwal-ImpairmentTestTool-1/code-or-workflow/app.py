"""Ind AS 36 Impairment Test Workbook Generator.

Calculation functions come first (no Streamlit dependency, tested in
tests/test_calcs.py); the Streamlit UI is at the bottom and only runs
when the file is started with `streamlit run app.py`.

All amounts are INR crore. Rates are held as decimals inside the calculation
functions (0.25 = 25%) and shown as percent in the UI.
"""
from __future__ import annotations

import copy
import io
from datetime import date

N_YEARS = 5
ASSET_KEYS = ["goodwill", "intangibles", "ppe", "nwc", "other"]
ASSET_LABELS = {
    "goodwill": "Goodwill",
    "intangibles": "Intangible assets",
    "ppe": "Property, plant and equipment",
    "nwc": "Net working capital",
    "other": "Other net assets",
}
DISCLAIMER = (
    "Illustrative tool only. This is not a valuation report, an impairment "
    "conclusion or an audit opinion. Outputs depend entirely on the inputs "
    "and must be reviewed by a qualified professional."
)


class ImpairmentInputError(ValueError):
    """Raised for inputs that cannot be calculated (e.g. discount rate <= growth)."""


# ----------------------------------------------------------------------------
# Inputs
# ----------------------------------------------------------------------------
def default_inputs() -> dict:
    return {
        "company": "",
        "cgu": "",
        "test_date": date.today().isoformat(),
        "data_source": "",
        "assets": {k: 0.0 for k in ASSET_KEYS},
        # Optional asset-level recoverable amounts (floor for allocation). None = not set.
        "asset_floors": {k: None for k in ASSET_KEYS},
        "base_revenue": 0.0,
        "growth": [0.0] * N_YEARS,
        "ebitda_margin": 0.0,
        "capex_pct": 0.0,
        "wc_pct": 0.0,
        "discount_rate": 0.0,
        "terminal_growth": 0.0,
        "fvlcd": None,
    }


def indiamart_case() -> dict:
    inp = default_inputs()
    inp.update(
        company="IndiaMART InterMESH Ltd",
        cgu="Busy Infotech Pvt Ltd (acquired business)",
        data_source=(
            "Goodwill, pre-tax discount rate, terminal growth rate and average "
            "growth are taken from the public disclosure; all other values are "
            "illustrative assumptions."
        ),
        base_revenue=250.0,
        growth=[0.32, 0.28, 0.25, 0.23, 0.20],
        ebitda_margin=0.25,
        capex_pct=0.03,
        wc_pct=0.05,
        discount_rate=0.225,
        terminal_growth=0.04,
        fvlcd=None,
    )
    inp["assets"] = {"goodwill": 412.23, "intangibles": 0.0, "ppe": 0.0, "nwc": 0.0, "other": 150.0}
    return inp


# Which preloaded values are disclosed and which are assumed.
CASE_STATUS = [
    ("Goodwill", "412.23 cr", "Disclosed"),
    ("Pre-tax discount rate", "22.5%", "Disclosed"),
    ("Terminal growth rate", "4%", "Disclosed"),
    ("Average revenue growth", "25.6% (32/28/25/23/20)", "Disclosed (the year-by-year path is assumed)"),
    ("Net identifiable assets (held as Other net assets)", "150 cr", "Assumed"),
    ("Base-year revenue", "250 cr", "Assumed"),
    ("EBITDA margin", "25%", "Assumed"),
    ("Capex % of revenue", "3%", "Assumed"),
    ("Working capital % of incremental revenue", "5%", "Assumed"),
]


def validate_inputs(inp: dict) -> None:
    r, g = inp["discount_rate"], inp["terminal_growth"]
    if r <= g:
        raise ImpairmentInputError(
            f"Discount rate ({r:.2%}) must be greater than terminal growth rate "
            f"({g:.2%}); the terminal value is undefined otherwise."
        )
    if r <= 0:
        raise ImpairmentInputError("Discount rate must be positive.")
    if len(inp["growth"]) != N_YEARS:
        raise ImpairmentInputError(f"Exactly {N_YEARS} yearly growth rates are required.")
    if inp["base_revenue"] < 0:
        raise ImpairmentInputError("Base-year revenue cannot be negative.")
    for k, v in inp["assets"].items():
        if k == "nwc" or k == "other":
            continue  # may legitimately be negative
        if v < 0:
            raise ImpairmentInputError(f"{ASSET_LABELS[k]} cannot be negative.")


# ----------------------------------------------------------------------------
# Core calculations
# ----------------------------------------------------------------------------
def project_cash_flows(inp: dict) -> dict:
    """Pre-tax cash flows, end-of-year discounting."""
    validate_inputs(inp)
    r = inp["discount_rate"]
    g = inp["terminal_growth"]
    rows = []
    prev_rev = inp["base_revenue"]
    for t in range(1, N_YEARS + 1):
        rev = prev_rev * (1 + inp["growth"][t - 1])
        ebitda = rev * inp["ebitda_margin"]
        capex = rev * inp["capex_pct"]
        d_wc = (rev - prev_rev) * inp["wc_pct"]
        cf = ebitda - capex - d_wc
        df = 1 / (1 + r) ** t
        rows.append(
            {
                "Year": t,
                "Revenue": rev,
                "EBITDA": ebitda,
                "Capex": capex,
                "Change in WC": d_wc,
                "Cash flow": cf,
                "Discount factor": df,
                "PV of cash flow": cf * df,
            }
        )
        prev_rev = rev
    pv_cf = sum(x["PV of cash flow"] for x in rows)
    final_cf = rows[-1]["Cash flow"]
    tv = final_cf * (1 + g) / (r - g)
    pv_tv = tv * rows[-1]["Discount factor"]
    return {
        "rows": rows,
        "pv_cash_flows": pv_cf,
        "terminal_cash_flow": final_cf * (1 + g),
        "terminal_value": tv,
        "pv_terminal_value": pv_tv,
        "value_in_use": pv_cf + pv_tv,
    }


def carrying_amount(inp: dict) -> float:
    return sum(inp["assets"].values())


def allocate_loss(assets: dict, loss: float, floors: dict | None = None) -> dict:
    """Allocate an impairment loss (Ind AS 36.104): goodwill first, then pro rata
    to the other assets on their carrying amounts. An asset is never reduced
    below zero, nor below its own recoverable amount (floor) when given.
    Assets with zero or negative carrying amounts take no loss.
    Returns {"loss": {key: amount}, "unallocated": float}.
    """
    floors = floors or {}
    alloc = {k: 0.0 for k in assets}
    remaining = max(loss, 0.0)

    def room(k: str) -> float:
        carrying = assets[k]
        if carrying <= 0:
            return 0.0
        floor = floors.get(k)
        floor = 0.0 if floor is None else max(floor, 0.0)
        return max(carrying - floor, 0.0)

    # 1. Goodwill first
    if "goodwill" in assets:
        take = min(remaining, room("goodwill"))
        alloc["goodwill"] = take
        remaining -= take

    # 2. Pro rata over the rest, re-spreading whatever a capped asset cannot absorb
    others = [k for k in assets if k != "goodwill" and room(k) > 1e-12]
    while remaining > 1e-9 and others:
        total_weight = sum(assets[k] for k in others)
        capped = []
        spread = remaining
        for k in others:
            share = spread * assets[k] / total_weight
            avail = room(k) - alloc[k]
            if share >= avail - 1e-12:
                alloc[k] += avail
                remaining -= avail
                capped.append(k)
        if not capped:
            for k in others:
                alloc[k] += spread * assets[k] / total_weight
            remaining = 0.0
            break
        others = [k for k in others if k not in capped]
    return {"loss": alloc, "unallocated": max(remaining, 0.0)}


def run_test(inp: dict) -> dict:
    """Full impairment test. Returns a dict with every figure the UI needs."""
    cf = project_cash_flows(inp)
    viu = cf["value_in_use"]
    fv = inp.get("fvlcd")
    warnings = []
    if cf["rows"][-1]["Cash flow"] <= 0:
        warnings.append(
            "Final-year cash flow is zero or negative, so the terminal value is zero or "
            "negative. Review the margin, capex and working-capital assumptions."
        )
    if any(r["Cash flow"] <= 0 for r in cf["rows"]):
        warnings.append("At least one forecast year has a zero or negative cash flow.")
    if viu < 0:
        warnings.append("Value in use is negative; the recoverable amount is floored at zero.")

    candidates = [viu] + ([fv] if fv is not None else [])
    recoverable = max(max(candidates), 0.0)
    basis = "Value in use" if (fv is None or viu >= fv) else "Fair value less costs of disposal"
    carrying = carrying_amount(inp)
    headroom = recoverable - carrying
    loss = max(-headroom, 0.0)
    alloc = allocate_loss(inp["assets"], loss, inp.get("asset_floors"))
    after = {k: inp["assets"][k] - alloc["loss"][k] for k in inp["assets"]}
    if alloc["unallocated"] > 1e-6:
        warnings.append(
            f"{alloc['unallocated']:.2f} cr of the loss could not be allocated because of "
            "asset-level floors; it is left unallocated for your judgement."
        )
    return {
        **cf,
        "fvlcd": fv,
        "recoverable": recoverable,
        "basis": basis,
        "carrying": carrying,
        "headroom": headroom,
        "impairment": loss,
        "allocation": alloc["loss"],
        "unallocated": alloc["unallocated"],
        "after": after,
        "goodwill_after": after["goodwill"],
        "warnings": warnings,
    }


def headroom_for(inp: dict, **changes) -> float | None:
    """Headroom after changing top-level inputs. Returns None if r <= g."""
    x = copy.deepcopy(inp)
    shift = changes.pop("growth_shift", 0.0)
    x.update(changes)
    x["growth"] = [gr + shift for gr in x["growth"]]
    try:
        return run_test(x)["headroom"]
    except ImpairmentInputError:
        return None


# ----------------------------------------------------------------------------
# Sensitivities and break-even
# ----------------------------------------------------------------------------
def sensitivity_rate_vs_growth(inp, rate_steps=(-0.02, -0.01, 0, 0.01, 0.02),
                               g_steps=(-0.01, -0.005, 0, 0.005, 0.01)):
    rates = [inp["discount_rate"] + s for s in rate_steps]
    gs = [inp["terminal_growth"] + s for s in g_steps]
    grid = [[headroom_for(inp, discount_rate=r, terminal_growth=g) for g in gs] for r in rates]
    return {"rows": rates, "cols": gs, "grid": grid}


def sensitivity_margin_vs_growth(inp, margin_steps=(-0.04, -0.02, 0, 0.02, 0.04),
                                 growth_steps=(-0.04, -0.02, 0, 0.02, 0.04)):
    margins = [inp["ebitda_margin"] + s for s in margin_steps]
    shifts = list(growth_steps)
    grid = [[headroom_for(inp, ebitda_margin=m, growth_shift=s) for s in shifts] for m in margins]
    return {"rows": margins, "cols": shifts, "grid": grid}


def _bisect(f, lo, hi, iters=200):
    flo, fhi = f(lo), f(hi)
    if flo is None or fhi is None or flo * fhi > 0:
        return None
    for _ in range(iters):
        mid = (lo + hi) / 2
        fm = f(mid)
        if fm is None:
            return None
        if flo * fm <= 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2


def breakeven_discount_rate(inp):
    """Discount rate at which headroom = 0 (None if not found in range)."""
    lo = inp["terminal_growth"] + 1e-4
    return _bisect(lambda r: headroom_for(inp, discount_rate=r), lo, 1.0)


def breakeven_margin(inp):
    """EBITDA margin at which headroom = 0 (None if not found in range)."""
    return _bisect(lambda m: headroom_for(inp, ebitda_margin=m), -0.5, 1.0)


# ----------------------------------------------------------------------------
# CSV inputs
# ----------------------------------------------------------------------------
CSV_KEYS = (
    ["company", "cgu", "test_date", "data_source"]
    + [f"{k}" for k in ASSET_KEYS]
    + ["base_revenue"]
    + [f"growth_{i}" for i in range(1, N_YEARS + 1)]
    + ["ebitda_margin", "capex_pct", "wc_pct", "discount_rate", "terminal_growth", "fvlcd"]
)
PCT_KEYS = {f"growth_{i}" for i in range(1, N_YEARS + 1)} | {
    "ebitda_margin", "capex_pct", "wc_pct", "discount_rate", "terminal_growth"}


def inputs_to_csv(inp: dict) -> str:
    out = ["key,value"]
    for k in CSV_KEYS:
        if k in inp["assets"]:
            v = inp["assets"][k]
        elif k.startswith("growth_"):
            v = inp["growth"][int(k.split("_")[1]) - 1] * 100
        elif k in PCT_KEYS:
            v = inp[k] * 100
        else:
            v = inp.get(k)
        v = "" if v is None else v
        out.append(f'{k},"{v}"' if isinstance(v, str) else f"{k},{v}")
    return "\n".join(out) + "\n"


_ALIASES = {
    "company": "company", "cgu": "cgu", "cguname": "cgu", "testdate": "test_date",
    "datasource": "data_source", "datasourcenote": "data_source",
    "goodwill": "goodwill", "intangibles": "intangibles", "intangibleassets": "intangibles",
    "ppe": "ppe", "propertyplantandequipment": "ppe",
    "nwc": "nwc", "networkingcapital": "nwc", "otherassets": "other",
    "other": "other", "othernetassets": "other",
    "baserevenue": "base_revenue", "baseyearrevenue": "base_revenue", "revenue": "base_revenue",
    "ebitdamargin": "ebitda_margin",
    "capex": "capex_pct", "capexpct": "capex_pct", "capexpctrevenue": "capex_pct",
    "capexpctofrevenue": "capex_pct", "capexpercentrevenue": "capex_pct",
    "wc": "wc_pct", "wcpct": "wc_pct", "wcpctincrementalrevenue": "wc_pct",
    "workingcapitalpctincrementalrevenue": "wc_pct", "workingcapitalpct": "wc_pct",
    "discountrate": "discount_rate", "pretaxdiscountrate": "discount_rate",
    "terminalgrowth": "terminal_growth", "terminalgrowthrate": "terminal_growth",
    "fvlcd": "fvlcd", "fairvaluelesscostsofdisposal": "fvlcd",
}
for _i in range(1, N_YEARS + 1):
    for _p in (f"growth{_i}", f"growthyear{_i}", f"revenuegrowthyear{_i}", f"revenuegrowth{_i}"):
        _ALIASES[_p] = f"growth_{_i}"
for _k in CSV_KEYS:
    _ALIASES.setdefault(_k.replace("_", ""), _k)
NWC_ALIASES = {"networkingcapital": "nwc"}
_ALIASES.update({"netoworkingcapital": "nwc"})


def _parse_date(text: str) -> str:
    from datetime import datetime

    for f in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y"):
        try:
            return datetime.strptime(text.strip(), f).date().isoformat()
        except ValueError:
            pass
    return date.today().isoformat()


def inputs_from_csv(text: str) -> dict:
    """Parse a two-column CSV (Parameter,Value). Header names are matched loosely
    (e.g. Pre_Tax_Discount_Rate, discount_rate). Rates may be written as 25, 25%
    or 0.25: if every rate in the file is 1 or below, the file is read as decimals.
    """
    import csv
    import re

    inp = default_inputs()
    seen = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 2:
            continue
        name = re.sub(r"[^a-z0-9]", "", row[0].lower())
        key = _ALIASES.get(name)
        if key is None and name in ("key", "parameter", "field", "item", ""):
            continue
        if key is None and ("workingcapital" in name and "pct" not in name and "percent" not in name and "%" not in row[0]):
            key = "nwc"
        if key:
            seen[key] = row[1].strip()
    if "nwc" not in seen:
        for row in csv.reader(io.StringIO(text)):
            if row and re.sub(r"[^a-z0-9]", "", row[0].lower()) == "networkingcapital" and len(row) > 1:
                seen["nwc"] = row[1].strip()
    missing = [k for k in ("base_revenue", "discount_rate", "terminal_growth") if k not in seen]
    if missing:
        raise ImpairmentInputError("CSV is missing required rows: " + ", ".join(missing))

    def num(k):
        v = seen.get(k, "")
        if v == "":
            return None
        try:
            return float(v.replace(",", "").replace("%", ""))
        except ValueError:
            raise ImpairmentInputError(f"CSV value for '{k}' is not a number: {v!r}")

    rate_keys = [k for k in PCT_KEYS if k in seen]
    vals = [abs(num(k)) for k in rate_keys if num(k) is not None]
    scale = 1.0 if (vals and max(vals) <= 1.0 and not any("%" in seen[k] for k in rate_keys)) else 0.01

    for k in ("company", "cgu", "data_source"):
        if k in seen:
            inp[k] = seen[k]
    if "test_date" in seen:
        inp["test_date"] = _parse_date(seen["test_date"])
    for k in ASSET_KEYS:
        inp["assets"][k] = num(k) or 0.0
    inp["base_revenue"] = num("base_revenue") or 0.0
    inp["growth"] = [(num(f"growth_{i}") or 0.0) * scale for i in range(1, N_YEARS + 1)]
    for k in ("ebitda_margin", "capex_pct", "wc_pct", "discount_rate", "terminal_growth"):
        v = num(k)
        if v is not None:
            inp[k] = v * scale
    inp["fvlcd"] = num("fvlcd")
    return inp

# ----------------------------------------------------------------------------
# Draft Ind AS 36 note
# ----------------------------------------------------------------------------
def draft_note(inp: dict, res: dict, sens_reasonable: dict | None = None) -> str:
    r, g = inp["discount_rate"], inp["terminal_growth"]
    gw = inp["assets"]["goodwill"]
    growth_txt = ", ".join(f"{x:.1%}" for x in inp["growth"])
    avg = sum(inp["growth"]) / N_YEARS
    cgu = inp["cgu"] or "[CGU name]"
    co = inp["company"] or "[Company]"
    lines = [
        f"Impairment testing of goodwill - {co}",
        "",
        f"Goodwill of INR {gw:,.2f} crore is allocated to the cash-generating unit (CGU) "
        f"'{cgu}'. The carrying amount of the CGU, including goodwill, was INR "
        f"{res['carrying']:,.2f} crore as at {inp['test_date']}.",
        "",
        f"The recoverable amount of the CGU has been determined on the basis of "
        f"{'value in use' if res['basis'] == 'Value in use' else 'fair value less costs of disposal, being higher than value in use'}"
        f". Value in use is calculated from pre-tax cash flow projections over a "
        f"{N_YEARS}-year forecast period, discounted at a pre-tax discount rate of {r:.2%}, with a "
        f"terminal value based on a long-term growth rate of {g:.2%}.",
        "",
        "Key assumptions:",
        f"  - Revenue growth over the forecast period: {growth_txt} (average {avg:.1%}) on base-year revenue of INR {inp['base_revenue']:,.2f} crore.",
        f"  - EBITDA margin: {inp['ebitda_margin']:.1%} of revenue.",
        f"  - Capital expenditure: {inp['capex_pct']:.1%} of revenue.",
        f"  - Investment in working capital: {inp['wc_pct']:.1%} of incremental revenue.",
        f"  - Pre-tax discount rate: {r:.2%}; terminal growth rate: {g:.2%}.",
        "",
    ]
    if res["impairment"] > 1e-9:
        lines += [
            f"Result: the recoverable amount of INR {res['recoverable']:,.2f} crore is lower than the carrying "
            f"amount of INR {res['carrying']:,.2f} crore. An impairment loss of INR {res['impairment']:,.2f} crore "
            f"has been recognised in profit or loss. It has been allocated first to goodwill (reducing goodwill to "
            f"INR {res['goodwill_after']:,.2f} crore) and then pro rata to the other assets of the CGU.",
        ]
    else:
        lines += [
            f"Result: the recoverable amount of INR {res['recoverable']:,.2f} crore exceeds the carrying amount of "
            f"INR {res['carrying']:,.2f} crore by INR {res['headroom']:,.2f} crore "
            f"({(res['headroom'] / res['carrying'] if res['carrying'] else 0):.1%} of carrying amount). No impairment has been recognised.",
        ]
    lines.append("")
    be_r, be_m = (sens_reasonable or {}).get("be_rate"), (sens_reasonable or {}).get("be_margin")
    parts = []
    if be_r is not None:
        parts.append(f"the pre-tax discount rate rising to {be_r:.2%} (an increase of {(be_r - r) * 100:.2f} percentage points)")
    if be_m is not None:
        parts.append(f"the EBITDA margin falling to {be_m:.2%} (a change of {(be_m - inp['ebitda_margin']) * 100:.2f} percentage points)")
    s = "Sensitivity: "
    flags = (sens_reasonable or {}).get("reasonable", [])
    if flags:
        s += "management has considered reasonable possible changes in key assumptions. " + " ".join(flags) + " "
    if parts:
        s += "The recoverable amount would equal the carrying amount if " + " or, separately, ".join(parts) + ", all other assumptions held constant."
    else:
        s += "A break-even point could not be determined within a reasonable range of the key assumptions."
    lines.append(s)
    lines += ["", "[Draft for discussion. " + DISCLAIMER + "]"]
    return "\n".join(lines)


def reasonable_change_checks(inp: dict) -> list[str]:
    """Plain-English results of standard reasonable-change tests."""
    tests = [
        ("a 1 percentage point increase in the discount rate", dict(discount_rate=inp["discount_rate"] + 0.01)),
        ("a 1 percentage point decrease in the terminal growth rate", dict(terminal_growth=inp["terminal_growth"] - 0.01)),
        ("a 2 percentage point decrease in the EBITDA margin", dict(ebitda_margin=inp["ebitda_margin"] - 0.02)),
    ]
    out = []
    for text, ch in tests:
        h = headroom_for(inp, **ch)
        if h is None:
            continue
        out.append(
            f"With {text}, headroom would be INR {h:,.2f} crore" + (" (an impairment would arise)." if h < 0 else ".")
        )
    return out


def build_note(inp: dict, res: dict) -> tuple[str, dict]:
    extra = {
        "be_rate": breakeven_discount_rate(inp),
        "be_margin": breakeven_margin(inp),
        "reasonable": reasonable_change_checks(inp),
    }
    return draft_note(inp, res, extra), extra


# ----------------------------------------------------------------------------
# Outputs: chart and Excel
# ----------------------------------------------------------------------------
def make_chart(inp: dict, res: dict):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [3, 2]})
    years = [r["Year"] for r in res["rows"]]
    w = 0.38
    a1.bar([y - w / 2 for y in years], [r["Cash flow"] for r in res["rows"]], w, label="Cash flow", color="#4C78A8")
    a1.bar([y + w / 2 for y in years], [r["PV of cash flow"] for r in res["rows"]], w, label="PV of cash flow", color="#9ECAE9")
    a1.set_xticks(years)
    a1.set_xticklabels([f"Y{y}" for y in years])
    a1.set_ylabel("INR crore")
    a1.set_title("Forecast cash flows (pre-tax)")
    a1.axhline(0, color="grey", lw=0.6)
    a1.legend(frameon=False)
    a2.bar(["Carrying\namount"], [res["carrying"]], color="#E45756")
    a2.bar(["Value in\nuse"], [res["pv_cash_flows"]], color="#4C78A8", label="PV of cash flows")
    a2.bar(["Value in\nuse"], [res["pv_terminal_value"]], bottom=[max(res["pv_cash_flows"], 0)], color="#9ECAE9", label="PV of terminal value")
    a2.set_title(f"Recoverable vs carrying (headroom {res['headroom']:,.1f})")
    a2.legend(frameon=False, fontsize=8)
    for ax in (a1, a2):
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def chart_png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
    return buf.getvalue()


def build_excel(inp: dict, res: dict, sens1: dict, sens2: dict, note: str, be: dict) -> bytes:
    """Values-only workbook (no formulas)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    bold = Font(bold=True)
    red = PatternFill("solid", fgColor="F8CBAD")
    wb = Workbook()

    ws = wb.active
    ws.title = "Inputs"
    ws.append(["Ind AS 36 impairment test - inputs (INR crore)"])
    ws["A1"].font = bold
    for k, v in [("Company", inp["company"]), ("CGU", inp["cgu"]), ("Test date", inp["test_date"]),
                 ("Data source", inp["data_source"])]:
        ws.append([k, v])
    ws.append([])
    ws.append(["Carrying amounts"]); ws.cell(ws.max_row, 1).font = bold
    for k in ASSET_KEYS:
        ws.append([ASSET_LABELS[k], inp["assets"][k]])
    ws.append(["Total carrying amount", res["carrying"]])
    ws.append([])
    ws.append(["Forecast assumptions"]); ws.cell(ws.max_row, 1).font = bold
    ws.append(["Base-year revenue", inp["base_revenue"]])
    for i, gr in enumerate(inp["growth"], 1):
        ws.append([f"Revenue growth year {i}", gr])
    for label, k in [("EBITDA margin", "ebitda_margin"), ("Capex % of revenue", "capex_pct"),
                     ("WC % of incremental revenue", "wc_pct"), ("Pre-tax discount rate", "discount_rate"),
                     ("Terminal growth rate", "terminal_growth")]:
        ws.append([label, inp[k]])
    ws.append(["FVLCD (optional)", inp["fvlcd"] if inp["fvlcd"] is not None else "n/a"])
    ws.append([])
    ws.append(["Illustrative tool; " + DISCLAIMER])
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 30

    ws = wb.create_sheet("Cash Flows")
    cols = ["Year", "Revenue", "EBITDA", "Capex", "Change in WC", "Cash flow", "Discount factor", "PV of cash flow"]
    ws.append(cols)
    for c in ws[1]:
        c.font = bold
    for r in res["rows"]:
        ws.append([r[c] for c in cols])
    ws.append([])
    ws.append(["Terminal cash flow (final year x (1+g))", res["terminal_cash_flow"]])
    ws.append(["Terminal value", res["terminal_value"]])
    ws.append(["PV of terminal value", res["pv_terminal_value"]])
    ws.append(["PV of forecast cash flows", res["pv_cash_flows"]])
    ws.append(["Value in use", res["value_in_use"]])
    ws.column_dimensions["A"].width = 38
    for col in "BCDEFGH":
        ws.column_dimensions[col].width = 16

    ws = wb.create_sheet("Result")
    for row in [
        ("Value in use", res["value_in_use"]),
        ("FVLCD", res["fvlcd"] if res["fvlcd"] is not None else "n/a"),
        ("Recoverable amount", res["recoverable"]),
        ("Basis", res["basis"]),
        ("Carrying amount", res["carrying"]),
        ("Headroom / (shortfall)", res["headroom"]),
        ("Impairment loss", res["impairment"]),
        ("Break-even discount rate", be["be_rate"] if be["be_rate"] is not None else "n/a"),
        ("Break-even EBITDA margin", be["be_margin"] if be["be_margin"] is not None else "n/a"),
    ]:
        ws.append(list(row))
    for w_ in res["warnings"]:
        ws.append(["Warning", w_])
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 24

    ws = wb.create_sheet("Allocation")
    ws.append(["Asset", "Carrying amount", "Impairment loss", "Carrying after impairment"])
    for c in ws[1]:
        c.font = bold
    for k in ASSET_KEYS:
        ws.append([ASSET_LABELS[k], inp["assets"][k], res["allocation"][k], res["after"][k]])
    ws.append(["Total", res["carrying"], res["impairment"] - res["unallocated"], sum(res["after"].values())])
    if res["unallocated"] > 1e-6:
        ws.append(["Unallocated loss (asset floors)", "", res["unallocated"], ""])
    for col in "ABCD":
        ws.column_dimensions[col].width = 28

    ws = wb.create_sheet("Sensitivity")

    def put(title, s, row_label, col_label, rowfmt, colfmt):
        ws.append([title]); ws.cell(ws.max_row, 1).font = bold
        ws.append([f"Rows: {row_label}; columns: {col_label}. Cells show headroom (INR crore); negative = impairment."])
        ws.append([""] + [colfmt(c) for c in s["cols"]])
        for r_, line in zip(s["rows"], s["grid"]):
            ws.append([rowfmt(r_)] + [("n/a" if v is None else v) for v in line])
            for j, v in enumerate(line, 2):
                if v is not None and v < 0:
                    ws.cell(ws.max_row, j).fill = red
        ws.append([])

    pct = lambda x: f"{x:.2%}"
    put("1. Discount rate vs terminal growth", sens1, "pre-tax discount rate", "terminal growth", pct, pct)
    put("2. EBITDA margin vs revenue growth", sens2, "EBITDA margin", "change in each year's growth (pp)",
        pct, lambda x: f"{x * 100:+.1f} pp")
    ws.column_dimensions["A"].width = 24

    ws = wb.create_sheet("Draft Note")
    for line in note.split("\n"):
        ws.append([line])
    ws.column_dimensions["A"].width = 140

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ----------------------------------------------------------------------------
# Streamlit UI
# ----------------------------------------------------------------------------
def _state_from_inputs(inp: dict, st) -> None:
    """Push an inputs dict into widget state (percent shown as percent)."""
    s = st.session_state
    s["company"], s["cgu"], s["data_source"] = inp["company"], inp["cgu"], inp["data_source"]
    try:
        s["test_date"] = date.fromisoformat(inp["test_date"])
    except ValueError:
        s["test_date"] = date.today()
    for k in ASSET_KEYS:
        s[f"a_{k}"] = float(inp["assets"][k])
        fl = inp["asset_floors"].get(k)
        s[f"f_{k}"] = float(fl) if fl is not None else 0.0
    s["base_revenue"] = float(inp["base_revenue"])
    for i, gr in enumerate(inp["growth"]):
        s[f"g_{i}"] = gr * 100
    for k in ("ebitda_margin", "capex_pct", "wc_pct", "discount_rate", "terminal_growth"):
        s[k] = inp[k] * 100
    s["use_fvlcd"] = inp["fvlcd"] is not None
    s["fvlcd"] = float(inp["fvlcd"] or 0.0)


def _inputs_from_state(st) -> dict:
    s = st.session_state
    inp = default_inputs()
    inp["company"], inp["cgu"], inp["data_source"] = s["company"], s["cgu"], s["data_source"]
    inp["test_date"] = s["test_date"].isoformat()
    inp["assets"] = {k: s[f"a_{k}"] for k in ASSET_KEYS}
    inp["asset_floors"] = {k: (s[f"f_{k}"] if s[f"f_{k}"] > 0 else None) for k in ASSET_KEYS}
    inp["base_revenue"] = s["base_revenue"]
    inp["growth"] = [s[f"g_{i}"] / 100 for i in range(N_YEARS)]
    for k in ("ebitda_margin", "capex_pct", "wc_pct", "discount_rate", "terminal_growth"):
        inp[k] = s[k] / 100
    inp["fvlcd"] = s["fvlcd"] if s["use_fvlcd"] else None
    return inp


def _style_grid(s, rowfmt, colfmt):
    import pandas as pd

    df = pd.DataFrame(
        [[(None if v is None else v) for v in line] for line in s["grid"]],
        index=[rowfmt(r) for r in s["rows"]],
        columns=[colfmt(c) for c in s["cols"]],
    )
    return df.style.format("{:,.1f}", na_rep="n/a").map(
        lambda v: "background-color:#f8b4b4;color:#7a0000" if isinstance(v, float) and v < 0 else ""
    )


def main():
    import pandas as pd
    import streamlit as st

    import os

    logo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "kbco-mark.png")
    st.set_page_config(page_title="Ind AS 36 Impairment Workbook", page_icon=logo, layout="wide")
    st.logo(logo, size="large")
    head_logo, head_title = st.columns([1, 12], vertical_alignment="center")
    head_logo.image(logo, width=72)
    head_title.title("Ind AS 36 Impairment Test Workbook Generator")
    st.warning(DISCLAIMER)

    if "company" not in st.session_state:
        _state_from_inputs(default_inputs(), st)
        st.session_state["case_loaded"] = False

    def load_case():
        _state_from_inputs(indiamart_case(), st)
        st.session_state["case_loaded"] = True

    with st.sidebar:
        st.header("Inputs (INR crore)")
        st.button("Load IndiaMART Busy Infotech case", on_click=load_case, width="stretch")
        up = st.file_uploader("Upload inputs CSV", type=["csv"])
        if up is not None and st.session_state.get("_last_upload") != (up.name, up.size):
            try:
                _state_from_inputs(inputs_from_csv(up.getvalue().decode("utf-8-sig")), st)
                st.session_state["case_loaded"] = False
                st.session_state["_last_upload"] = (up.name, up.size)
                st.rerun()
            except (ImpairmentInputError, UnicodeDecodeError) as e:
                st.error(f"Could not read CSV: {e}")
        st.download_button("Download CSV template", inputs_to_csv(default_inputs()), "inputs_template.csv", "text/csv")

        st.subheader("Engagement")
        st.text_input("Company", key="company")
        st.text_input("CGU name", key="cgu")
        st.date_input("Test date", key="test_date", format="DD/MM/YYYY")
        st.text_area("Data source note", key="data_source", height=80)

        st.subheader("Carrying amounts of the CGU")
        for k in ASSET_KEYS:
            st.number_input(ASSET_LABELS[k], key=f"a_{k}", step=1.0, format="%.2f")
        with st.expander("Optional: asset's own recoverable amount (0 = not set)"):
            st.caption("Used as a floor when allocating an impairment loss.")
            for k in ASSET_KEYS:
                st.number_input(ASSET_LABELS[k], key=f"f_{k}", min_value=0.0, step=1.0, format="%.2f")

        st.subheader("Forecast")
        st.number_input("Base-year revenue", key="base_revenue", min_value=0.0, step=10.0, format="%.2f")
        for i in range(N_YEARS):
            st.number_input(f"Revenue growth year {i + 1} (%)", key=f"g_{i}", step=0.5, format="%.2f")
        st.number_input("EBITDA margin (%)", key="ebitda_margin", step=0.5, format="%.2f")
        st.number_input("Capex (% of revenue)", key="capex_pct", step=0.5, format="%.2f")
        st.number_input("Working capital (% of incremental revenue)", key="wc_pct", step=0.5, format="%.2f")

        st.subheader("Discounting")
        st.number_input("Pre-tax discount rate (%)", key="discount_rate", step=0.25, format="%.2f")
        st.number_input("Terminal growth rate (%)", key="terminal_growth", step=0.25, format="%.2f")
        st.checkbox("Enter fair value less costs of disposal", key="use_fvlcd")
        if st.session_state["use_fvlcd"]:
            st.number_input("FVLCD", key="fvlcd", step=10.0, format="%.2f")

    if st.session_state.get("case_loaded"):
        with st.expander("IndiaMART Busy Infotech case: disclosed vs assumed values", expanded=True):
            st.dataframe(pd.DataFrame(CASE_STATUS, columns=["Item", "Value", "Status"]),
                         hide_index=True, width="stretch")

    inp = _inputs_from_state(st)
    if carrying_amount(inp) == 0 and inp["base_revenue"] == 0:
        st.info("Enter a company's carrying amounts and forecast in the sidebar, upload an "
                "inputs CSV, or load the sample case. Results appear here once data is entered.")
        st.stop()
    try:
        res = run_test(inp)
    except ImpairmentInputError as e:
        st.error(str(e))
        st.stop()

    for w in res["warnings"]:
        st.warning(w)

    be = {"be_rate": breakeven_discount_rate(inp), "be_margin": breakeven_margin(inp)}
    s1 = sensitivity_rate_vs_growth(inp)
    s2 = sensitivity_margin_vs_growth(inp)
    note, extra = build_note(inp, res)

    c = st.columns(5)
    c[0].metric("Value in use", f"{res['value_in_use']:,.2f}")
    c[1].metric("Recoverable amount", f"{res['recoverable']:,.2f}", help=res["basis"])
    c[2].metric("Carrying amount", f"{res['carrying']:,.2f}")
    c[3].metric("Headroom", f"{res['headroom']:,.2f}")
    c[4].metric("Impairment loss", f"{res['impairment']:,.2f}")
    if res["impairment"] > 1e-9:
        st.error(f"Impairment of {res['impairment']:,.2f} crore. Goodwill after impairment: {res['goodwill_after']:,.2f} crore.")
    else:
        st.success(f"No impairment. Headroom {res['headroom']:,.2f} crore.")

    t1, t2, t3, t4, t5 = st.tabs(["Cash flows", "Allocation", "Sensitivity", "Chart", "Draft note"])
    with t1:
        df = pd.DataFrame(res["rows"]).set_index("Year")
        st.dataframe(df.style.format("{:,.2f}").format("{:.4f}", subset=["Discount factor"]), width="stretch")
        st.table(pd.DataFrame(
            {"INR crore": [res["pv_cash_flows"], res["terminal_cash_flow"], res["terminal_value"],
                           res["pv_terminal_value"], res["value_in_use"]]},
            index=["PV of forecast cash flows", "Terminal-year cash flow (x (1+g))", "Terminal value",
                   "PV of terminal value", "Value in use"]).style.format("{:,.2f}"))
    with t2:
        adf = pd.DataFrame({
            "Carrying amount": [inp["assets"][k] for k in ASSET_KEYS],
            "Impairment loss": [res["allocation"][k] for k in ASSET_KEYS],
            "After impairment": [res["after"][k] for k in ASSET_KEYS],
        }, index=[ASSET_LABELS[k] for k in ASSET_KEYS])
        adf.loc["Total"] = adf.sum()
        st.dataframe(adf.style.format("{:,.2f}"), width="stretch")
    with t3:
        st.caption("Headroom (INR crore) in each cell. Red = impairment.")
        st.subheader("1. Discount rate (rows) vs terminal growth (columns)")
        st.dataframe(_style_grid(s1, lambda x: f"{x:.2%}", lambda x: f"{x:.2%}"), width="stretch")
        st.subheader("2. EBITDA margin (rows) vs revenue growth shift in every year (columns)")
        st.dataframe(_style_grid(s2, lambda x: f"{x:.1%}", lambda x: f"{x * 100:+.0f} pp"), width="stretch")
        b1, b2 = st.columns(2)
        b1.metric("Break-even discount rate", "n/a" if be["be_rate"] is None else f"{be['be_rate']:.2%}")
        b2.metric("Break-even EBITDA margin", "n/a" if be["be_margin"] is None else f"{be['be_margin']:.2%}")
    with t4:
        fig = make_chart(inp, res)
        st.pyplot(fig)
        st.download_button("Download chart (PNG)", chart_png(fig), "impairment_chart.png", "image/png")
    with t5:
        st.text_area("Draft note", note, height=420)

    xlsx = build_excel(inp, res, s1, s2, note, be)
    st.download_button(
        "Download Excel workbook", xlsx, "ind_as_36_impairment.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    st.caption(DISCLAIMER)


if __name__ == "__main__":
    main()
