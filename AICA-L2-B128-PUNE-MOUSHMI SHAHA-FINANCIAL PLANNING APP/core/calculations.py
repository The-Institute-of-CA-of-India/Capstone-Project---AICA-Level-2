"""
Financial calculations used by the Calculators screen, Goals and Reports.

Conventions (as agreed):
  * Rates are entered as annual percentages, e.g. 12 means 12% p.a.
  * Lumpsum grows with ANNUAL compounding:      FV = P x (1 + r)^n
  * SIP: monthly rate i = annual rate / 12, instalment at the BEGINNING of each month:
                                                FV = P x [((1 + i)^m - 1) / i] x (1 + i)
  * EMI: standard reducing balance, paid at the end of each month.

Every calculator returns a CalcResult: summary figures, a year-wise table and chart data,
so the same output can be shown on screen and printed in reports.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

from core.formatting import inr

# ======================================================================
# Result container
# ======================================================================


@dataclass
class Column:
    title: str
    fmt: str = "inr"  # inr, inr2, pct, int, num, years, date, text


@dataclass
class CalcResult:
    summary: list[tuple[str, Any, str]]            # (label, value, fmt)
    columns: list[Column]
    rows: list[list[Any]]
    chart_x: list[float] = field(default_factory=list)
    chart_series: dict[str, list[float]] = field(default_factory=dict)
    chart_xlabel: str = "Year"
    chart_title: str = ""
    key_series: str = ""      # the series compared when "Compare 3 rates" is on
    key_summary: list[str] = field(default_factory=list)  # summary labels compared
    warning: str = ""
    notes: list[str] = field(default_factory=list)  # formula / assumption notes


class CalcError(ValueError):
    """Friendly message for invalid inputs."""


# ======================================================================
# Basic building blocks
# ======================================================================

def monthly_rate(annual_pct: float) -> float:
    return annual_pct / 100.0 / 12.0


def fv_lumpsum(principal: float, rate_pct: float, years: float) -> float:
    """Lumpsum FV with annual compounding: P x (1 + r)^n."""
    return principal * (1 + rate_pct / 100.0) ** years


def pv_lumpsum(future: float, rate_pct: float, years: float) -> float:
    """Amount needed today to reach *future* in *years* (annual compounding)."""
    return future / (1 + rate_pct / 100.0) ** years


def sip_factor(rate_pct: float, months: int) -> float:
    """FV of Rs 1 per month for *months*, paid at the start of each month."""
    i = monthly_rate(rate_pct)
    if months <= 0:
        return 0.0
    if i == 0:
        return float(months)
    return ((1 + i) ** months - 1) / i * (1 + i)


def fv_sip(instalment: float, rate_pct: float, months: int) -> float:
    """SIP FV = P x [((1 + i)^m - 1) / i] x (1 + i)."""
    return instalment * sip_factor(rate_pct, months)


def sip_for_target(target: float, rate_pct: float, months: int) -> float:
    """Monthly SIP needed to accumulate *target* in *months*."""
    if target <= 0:
        return 0.0
    if months <= 0:
        raise CalcError("Period must be at least 1 month.")
    return target / sip_factor(rate_pct, months)


def fv_stepup_sip(instalment: float, stepup_pct: float, rate_pct: float,
                  years: int) -> float:
    """FV of a SIP that increases by *stepup_pct* every year (start-of-month instalments)."""
    i = monthly_rate(rate_pct)
    value = 0.0
    p = instalment
    for _year in range(int(years)):
        for _m in range(12):
            value = (value + p) * (1 + i)
        p *= 1 + stepup_pct / 100.0
    return value


def stepup_sip_for_target(target: float, stepup_pct: float, rate_pct: float,
                          years: int) -> float:
    """Starting monthly SIP (stepped up yearly) needed to reach *target*."""
    if target <= 0:
        return 0.0
    if years <= 0:
        raise CalcError("Period must be at least 1 year.")
    return target / fv_stepup_sip(1.0, stepup_pct, rate_pct, years)


def inflate(amount: float, inflation_pct: float, years: float) -> float:
    """Future cost of something costing *amount* today."""
    return amount * (1 + inflation_pct / 100.0) ** years


def emi(principal: float, rate_pct: float, months: int) -> float:
    """EMI = P x i x (1 + i)^n / ((1 + i)^n - 1)."""
    if months <= 0:
        raise CalcError("Loan tenure must be at least 1 month.")
    i = monthly_rate(rate_pct)
    if i == 0:
        return principal / months
    f = (1 + i) ** months
    return principal * i * f / (f - 1)


def cagr(initial: float, final: float, years: float) -> float:
    """CAGR in % = ((final / initial)^(1/years) - 1) x 100."""
    if initial <= 0 or final <= 0:
        raise CalcError("Initial and final values must be more than zero.")
    if years <= 0:
        raise CalcError("Period must be more than zero.")
    return ((final / initial) ** (1 / years) - 1) * 100.0


def annuity_due_pv(first_payment: float, growth_pct: float, rate_pct: float,
                   years: int) -> float:
    """Corpus needed to pay a yearly amount (growing with inflation) for *years*,
    each payment at the start of the year, balance earning *rate_pct*."""
    g = growth_pct / 100.0
    r = rate_pct / 100.0
    if years <= 0:
        return 0.0
    if abs(r - g) < 1e-12:
        return first_payment * years
    return first_payment * (1 - ((1 + g) / (1 + r)) ** years) / (r - g) * (1 + r)


def xirr(cashflows: list[tuple[date, float]]) -> float:
    """Annualised return (%) for irregular cash flows.

    Investments are negative, redemptions / current value are positive.
    Uses Newton's method with a bisection fallback (robust for all realistic cases).
    """
    flows = sorted(cashflows, key=lambda c: c[0])
    if len(flows) < 2:
        raise CalcError("Enter at least two cash flows (investment and current value).")
    if not any(a < 0 for _, a in flows) or not any(a > 0 for _, a in flows):
        raise CalcError("Need at least one investment and one current value / redemption.")
    d0 = flows[0][0]
    times = [(d - d0).days / 365.0 for d, _ in flows]
    amounts = [a for _, a in flows]
    if max(times) <= 0:
        raise CalcError("Cash flows must be on different dates.")

    def npv(rate: float) -> float:
        return sum(a / (1 + rate) ** t for a, t in zip(amounts, times))

    def d_npv(rate: float) -> float:
        return sum(-t * a / (1 + rate) ** (t + 1) for a, t in zip(amounts, times))

    # Newton
    rate = 0.1
    for _ in range(100):
        try:
            f, df = npv(rate), d_npv(rate)
        except (OverflowError, ZeroDivisionError):
            break
        if df == 0:
            break
        new = rate - f / df
        if new <= -0.999999:
            break
        if abs(new - rate) < 1e-10:
            return new * 100.0
        rate = new
    # Bisection fallback
    lo, hi = -0.9999, 10.0
    f_lo = npv(lo)
    while npv(hi) * f_lo > 0 and hi < 1e6:
        hi *= 2
    if npv(hi) * f_lo > 0:
        raise CalcError("XIRR could not be calculated for these cash flows.")
    for _ in range(300):
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        if abs(f_mid) < 1e-7:
            break
        if f_mid * f_lo < 0:
            hi = mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2 * 100.0


def _check(cond: bool, message: str) -> None:
    if not cond:
        raise CalcError(message)


# ======================================================================
# Calculators (each takes a dict of inputs, returns a CalcResult)
# ======================================================================

def calc_lumpsum(v: dict[str, Any]) -> CalcResult:
    p, r, n = float(v["amount"]), float(v["rate"]), int(v["years"])
    _check(p > 0, "Investment amount must be more than zero.")
    _check(n >= 1, "Period must be at least 1 year.")
    rows, xs, vals, inv = [], [0], [p], [p]
    bal = p
    for y in range(1, n + 1):
        growth = bal * r / 100.0
        rows.append([y, bal, growth, bal + growth])
        bal += growth
        xs.append(y); vals.append(bal); inv.append(p)
    fv = fv_lumpsum(p, r, n)
    return CalcResult(
        summary=[("Amount invested", p, "inr"), ("Future value", fv, "inr"),
                 ("Total gain", fv - p, "inr"), ("Value multiple", fv / p, "num")],
        columns=[Column("Year", "int"), Column("Opening value"), Column("Growth"),
                 Column("Closing value")],
        rows=rows, chart_x=xs,
        chart_series={"Amount invested": inv, "Value": vals},
        chart_title="Lumpsum growth", key_series="Value",
        key_summary=["Future value", "Total gain"],
        notes=["Lumpsum FV = P × (1 + r)^n  (yearly compounding)"])


def calc_sip(v: dict[str, Any]) -> CalcResult:
    p, r, n = float(v["amount"]), float(v["rate"]), int(v["years"])
    _check(p > 0, "Monthly SIP must be more than zero.")
    _check(n >= 1, "Period must be at least 1 year.")
    i = monthly_rate(r)
    rows, xs, vals, invs = [], [0], [0.0], [0.0]
    bal = invested = 0.0
    for y in range(1, n + 1):
        opening = bal
        for _ in range(12):
            bal = (bal + p) * (1 + i)
            invested += p
        rows.append([y, opening, p * 12, bal - opening - p * 12, bal, invested])
        xs.append(y); vals.append(bal); invs.append(invested)
    fv = fv_sip(p, r, n * 12)
    return CalcResult(
        summary=[("Total invested", invested, "inr"), ("Future value", fv, "inr"),
                 ("Total gain", fv - invested, "inr")],
        columns=[Column("Year", "int"), Column("Opening value"),
                 Column("Invested in year"), Column("Growth"), Column("Closing value"),
                 Column("Total invested")],
        rows=rows, chart_x=xs,
        chart_series={"Total invested": invs, "Value": vals},
        chart_title="SIP growth", key_series="Value",
        key_summary=["Future value", "Total gain"],
        notes=["SIP FV = P × [((1 + i)^m − 1) / i] × (1 + i);  i = annual rate ÷ 12, "
               "instalment at the start of each month"])


def calc_stepup(v: dict[str, Any]) -> CalcResult:
    p, s, r, n = (float(v["amount"]), float(v["stepup"]), float(v["rate"]),
                  int(v["years"]))
    _check(p > 0, "Starting monthly SIP must be more than zero.")
    _check(n >= 1, "Period must be at least 1 year.")
    i = monthly_rate(r)
    rows, xs, vals, invs, flat = [], [0], [0.0], [0.0], [0.0]
    bal = invested = 0.0
    sip = p
    for y in range(1, n + 1):
        opening = bal
        for _ in range(12):
            bal = (bal + sip) * (1 + i)
            invested += sip
        rows.append([y, sip, sip * 12, bal - opening - sip * 12, bal, invested])
        xs.append(y); vals.append(bal); invs.append(invested)
        flat.append(fv_sip(p, r, y * 12))
        sip *= 1 + s / 100.0
    plain = fv_sip(p, r, n * 12)
    return CalcResult(
        summary=[("Total invested", invested, "inr"), ("Future value", bal, "inr"),
                 ("Total gain", bal - invested, "inr"),
                 ("Without step-up (same SIP)", plain, "inr"),
                 ("Extra from step-up", bal - plain, "inr")],
        columns=[Column("Year", "int"), Column("Monthly SIP"), Column("Invested in year"),
                 Column("Growth"), Column("Closing value"), Column("Total invested")],
        rows=rows, chart_x=xs,
        chart_series={"Total invested": invs, "Value (step-up)": vals,
                      "Value (no step-up)": flat},
        chart_title="Step-up SIP growth", key_series="Value (step-up)",
        key_summary=["Future value", "Total gain"],
        notes=[f"Monthly SIP increases by {s:g}% every year; "
               "instalments at the start of each month"])


def calc_goal_sip(v: dict[str, Any]) -> CalcResult:
    cost, n, inf, r = (float(v["cost"]), int(v["years"]), float(v["inflation"]),
                       float(v["rate"]))
    existing = float(v.get("existing", 0) or 0)
    stepup = float(v.get("stepup", 0) or 0)
    _check(cost > 0, "Today's cost of the goal must be more than zero.")
    _check(n >= 1, "Years to goal must be at least 1.")
    future_cost = inflate(cost, inf, n)
    existing_fv = fv_lumpsum(existing, r, n)
    shortfall = max(0.0, future_cost - existing_fv)
    sip = sip_for_target(shortfall, r, n * 12)
    stepup_sip = stepup_sip_for_target(shortfall, stepup, r, n) if stepup > 0 else sip
    lumpsum = pv_lumpsum(shortfall, r, n)
    rows, xs, total, target = [], [0], [existing], [future_cost]
    for y in range(1, n + 1):
        sip_val = fv_sip(sip, r, y * 12)
        ex_val = fv_lumpsum(existing, r, y)
        rows.append([y, sip * 12 * y, sip_val, ex_val, sip_val + ex_val])
        xs.append(y); total.append(sip_val + ex_val); target.append(future_cost)
    summary = [("Cost today", cost, "inr"), (f"Future cost after {n} yrs", future_cost, "inr"),
               ("Earmarked amount will grow to", existing_fv, "inr"),
               ("Shortfall", shortfall, "inr"),
               ("Monthly SIP required", sip, "inr"),
               ("OR lumpsum required today", lumpsum, "inr")]
    if stepup > 0:
        summary.insert(5, (f"OR starting SIP with {stepup:g}% yearly step-up", stepup_sip,
                           "inr"))
    return CalcResult(
        summary=summary,
        columns=[Column("Year", "int"), Column("SIP invested (total)"),
                 Column("Value of SIP"), Column("Value of earmarked"),
                 Column("Total value")],
        rows=rows, chart_x=xs,
        chart_series={"Goal amount": target, "Projected value": total},
        chart_title="Progress towards goal", key_series="Projected value",
        key_summary=["Monthly SIP required", "OR lumpsum required today"],
        warning="" if shortfall > 0 else "The earmarked amount already covers this goal.",
        notes=["Future cost = cost today × (1 + inflation)^n",
               "Required SIP = shortfall ÷ SIP factor at the expected return"])


def calc_swp(v: dict[str, Any]) -> CalcResult:
    corpus, w0, r = float(v["corpus"]), float(v["withdrawal"]), float(v["rate"])
    inc, max_years = float(v.get("increase", 0) or 0), int(v["years"])
    _check(corpus > 0, "Corpus must be more than zero.")
    _check(w0 > 0, "Monthly withdrawal must be more than zero.")
    i = monthly_rate(r)
    bal, w = corpus, w0
    rows, xs, vals = [], [0], [corpus]
    months_lasted = 0
    total_withdrawn = 0.0
    exhausted = False
    for y in range(1, max_years + 1):
        opening, withdrawn, growth = bal, 0.0, 0.0
        for _ in range(12):
            take = min(w, bal)
            bal -= take
            withdrawn += take
            if take > 0:
                months_lasted += 1
            g = bal * i
            bal += g
            growth += g
            if bal <= 0.005:
                bal = 0.0
                exhausted = True
                break
        total_withdrawn += withdrawn
        rows.append([y, opening, w, withdrawn, growth, bal])
        xs.append(y); vals.append(bal)
        if exhausted:
            break
        w *= 1 + inc / 100.0
    if exhausted:
        y_, m_ = divmod(months_lasted, 12)
        lasts = f"{y_} year{'s' if y_ != 1 else ''} {m_} month{'s' if m_ != 1 else ''}"
        warning = f"The corpus runs out after {lasts}."
    else:
        lasts = f"More than {max_years} years"
        warning = ""
    return CalcResult(
        summary=[("Starting corpus", corpus, "inr"), ("Total withdrawn", total_withdrawn, "inr"),
                 ("Corpus lasts", lasts, "text"),
                 (f"Balance after {len(rows)} years", bal, "inr")],
        columns=[Column("Year", "int"), Column("Opening balance"),
                 Column("Monthly withdrawal"), Column("Withdrawn in year"),
                 Column("Growth"), Column("Closing balance")],
        rows=rows, chart_x=xs, chart_series={"Balance": vals},
        chart_title="Corpus balance during withdrawals", key_series="Balance",
        key_summary=["Total withdrawn", "Corpus lasts"],
        warning=warning,
        notes=["Withdrawal at the start of each month; balance grows at the expected "
               f"return. Withdrawal increases {inc:g}% each year."])


def calc_stp(v: dict[str, Any]) -> CalcResult:
    src, t = float(v["amount"]), float(v["transfer"])
    r_src, r_tgt, n = float(v["source_rate"]), float(v["rate"]), int(v["years"])
    _check(src > 0, "Amount invested must be more than zero.")
    _check(t > 0, "Monthly transfer must be more than zero.")
    _check(n >= 1, "Period must be at least 1 year.")
    i_s, i_t = monthly_rate(r_src), monthly_rate(r_tgt)
    tgt = transferred = 0.0
    start = src
    rows, xs, s_vals, t_vals, tot = [], [0], [src], [0.0], [src]
    for y in range(1, n + 1):
        moved = 0.0
        for _ in range(12):
            take = min(t, src)
            src -= take
            tgt += take
            moved += take
            src *= 1 + i_s
            tgt *= 1 + i_t
        transferred += moved
        rows.append([y, moved, src, tgt, src + tgt])
        xs.append(y); s_vals.append(src); t_vals.append(tgt); tot.append(src + tgt)
    final = src + tgt
    months_needed = start / t
    return CalcResult(
        summary=[("Amount invested", start, "inr"), ("Total transferred", transferred, "inr"),
                 ("Balance in source (debt) fund", src, "inr"),
                 ("Value in target (equity) fund", tgt, "inr"),
                 ("Total value", final, "inr"), ("Total gain", final - start, "inr")],
        columns=[Column("Year", "int"), Column("Transferred in year"),
                 Column("Source fund balance"), Column("Target fund value"),
                 Column("Total value")],
        rows=rows, chart_x=xs,
        chart_series={"Source (debt) fund": s_vals, "Target (equity) fund": t_vals,
                      "Total": tot},
        chart_title="Systematic Transfer Plan", key_series="Total",
        key_summary=["Total value", "Total gain"],
        notes=[f"Transfer at the start of each month; source fund earns {r_src:g}%, "
               f"target fund earns the expected return. Transfers take about "
               f"{months_needed:.0f} months to complete."])


def calc_inflation(v: dict[str, Any]) -> CalcResult:
    amt, inf, n = float(v["amount"]), float(v["rate"]), int(v["years"])
    _check(amt > 0, "Amount must be more than zero.")
    _check(n >= 1, "Period must be at least 1 year.")
    rows, xs, fut, real = [], [0], [amt], [amt]
    for y in range(1, n + 1):
        f = inflate(amt, inf, y)
        p = amt / (1 + inf / 100.0) ** y
        rows.append([y, f, p])
        xs.append(y); fut.append(f); real.append(p)
    return CalcResult(
        summary=[("Amount today", amt, "inr"),
                 (f"Cost of the same thing after {n} yrs", fut[-1], "inr"),
                 (f"Value of {inr(amt)} in today's money after {n} yrs", real[-1], "inr"),
                 ("Loss of purchasing power", (1 - real[-1] / amt) * 100, "pct")],
        columns=[Column("Year", "int"), Column("Future cost"),
                 Column("Value in today's money")],
        rows=rows, chart_x=xs,
        chart_series={"Future cost": fut, "Value in today's money": real},
        chart_title="Effect of inflation", key_series="Future cost",
        key_summary=[f"Cost of the same thing after {n} yrs"],
        notes=["Future cost = amount × (1 + inflation)^n"])


def calc_cagr(v: dict[str, Any]) -> CalcResult:
    a, b, n = float(v["initial"]), float(v["final"]), float(v["years"])
    c = cagr(a, b, n)
    rows, xs, vals = [], [0.0], [a]
    whole = int(n)
    for y in range(1, whole + 1):
        val = a * (1 + c / 100) ** y
        rows.append([y, val])
        xs.append(y); vals.append(val)
    if n > whole:
        rows.append([round(n, 2), b])
        xs.append(n); vals.append(b)
    return CalcResult(
        summary=[("Initial value", a, "inr"), ("Final value", b, "inr"),
                 ("Absolute return", (b / a - 1) * 100, "pct"), ("CAGR", c, "pct")],
        columns=[Column("Year", "num"), Column("Value at CAGR")],
        rows=rows, chart_x=xs, chart_series={"Value": vals},
        chart_title="Growth at CAGR", key_series="Value",
        notes=["CAGR = (final ÷ initial)^(1 ÷ years) − 1"])


def calc_xirr(v: dict[str, Any]) -> CalcResult:
    flows: list[tuple[date, float]] = v["cashflows"]
    rate = xirr(flows)
    flows = sorted(flows, key=lambda f: f[0])
    invested = -sum(a for _, a in flows if a < 0)
    received = sum(a for _, a in flows if a > 0)
    rows, xs, cum_inv = [], [], []
    running = 0.0
    for d, a in flows:
        running += -a if a < 0 else 0
        rows.append([d, "Investment" if a < 0 else "Redemption / Current value", abs(a),
                     running])
    by_year: dict[int, float] = {}
    for d, a in flows:
        if a < 0:
            by_year[d.year] = by_year.get(d.year, 0.0) - a
    total = 0.0
    for yr in sorted(by_year):
        total += by_year[yr]
        xs.append(yr); cum_inv.append(total)
    return CalcResult(
        summary=[("Total invested", invested, "inr"),
                 ("Redemptions + current value", received, "inr"),
                 ("Gain", received - invested, "inr"), ("XIRR (annualised)", rate, "pct")],
        columns=[Column("Date", "date"), Column("Type", "text"), Column("Amount"),
                 Column("Cumulative invested")],
        rows=rows, chart_x=xs, chart_series={"Cumulative invested": cum_inv},
        chart_xlabel="Calendar year", chart_title="Money invested over time",
        key_series="Cumulative invested",
        notes=["XIRR: the annual rate at which the present value of all cash flows is "
               "zero (actual dates, 365-day year)"])


def calc_emi(v: dict[str, Any]) -> CalcResult:
    p, r, n = float(v["principal"]), float(v["rate"]), int(v["years"])
    monthly_table = v.get("schedule", "Year-wise") == "Month-wise"
    _check(p > 0, "Loan amount must be more than zero.")
    _check(n >= 1, "Tenure must be at least 1 year.")
    months = n * 12
    e = emi(p, r, months)
    i = monthly_rate(r)
    bal = p
    rows: list[list[Any]] = []
    xs, bals, cum_int, cum_prin = [0], [p], [0.0], [0.0]
    tot_int = tot_prin = 0.0
    y_open, y_int, y_prin = bal, 0.0, 0.0
    for m in range(1, months + 1):
        interest = bal * i
        principal = e - interest
        if m == months:          # clear rounding on the last instalment
            principal = bal
        opening = bal
        bal -= principal
        tot_int += interest
        tot_prin += principal
        y_int += interest
        y_prin += principal
        if monthly_table:
            rows.append([m, opening, interest + principal, interest, principal, max(bal, 0.0)])
        if m % 12 == 0:
            y = m // 12
            if not monthly_table:
                rows.append([y, y_open, y_int + y_prin, y_int, y_prin, max(bal, 0.0)])
            xs.append(y); bals.append(max(bal, 0.0))
            cum_int.append(tot_int); cum_prin.append(tot_prin)
            y_open, y_int, y_prin = bal, 0.0, 0.0
    first = "Month" if monthly_table else "Year"
    return CalcResult(
        summary=[("Monthly EMI", e, "inr"), ("Total interest", tot_int, "inr"),
                 ("Total amount paid", e * months, "inr"), ("Loan amount", p, "inr")],
        columns=[Column(first, "int"), Column("Opening balance"), Column("Paid (EMI)"),
                 Column("Interest"), Column("Principal"), Column("Closing balance")],
        rows=rows, chart_x=xs,
        chart_series={"Outstanding balance": bals, "Interest paid (cumulative)": cum_int,
                      "Principal repaid (cumulative)": cum_prin},
        chart_title="Loan repayment", key_series="Outstanding balance",
        key_summary=["Monthly EMI", "Total interest"],
        notes=["EMI = P × i × (1 + i)^n ÷ ((1 + i)^n − 1);  i = annual rate ÷ 12"])


def retirement_plan(cur_age: int, ret_age: int, life_exp: int, monthly_expense: float,
                    pre_inflation: float, post_inflation: float, pre_return: float,
                    post_return: float, existing: float = 0.0,
                    stepup_pct: float = 0.0) -> dict[str, float]:
    """Core retirement numbers (also used by Goals in Phase 5)."""
    _check(ret_age > cur_age, "Retirement age must be more than current age.")
    _check(life_exp > ret_age, "Life expectancy must be more than retirement age.")
    _check(monthly_expense > 0, "Monthly expense must be more than zero.")
    yrs = ret_age - cur_age
    n_ret = life_exp - ret_age
    exp_at_ret = inflate(monthly_expense, pre_inflation, yrs)
    corpus = annuity_due_pv(exp_at_ret * 12, post_inflation, post_return, n_ret)
    existing_fv = fv_lumpsum(existing, pre_return, yrs)
    shortfall = max(0.0, corpus - existing_fv)
    sip = sip_for_target(shortfall, pre_return, yrs * 12)
    return {
        "years_to_retire": yrs, "years_in_retirement": n_ret,
        "expense_at_retirement": exp_at_ret, "corpus": corpus,
        "existing_fv": existing_fv, "shortfall": shortfall, "sip": sip,
        "stepup_sip": (stepup_sip_for_target(shortfall, stepup_pct, pre_return, yrs)
                       if stepup_pct > 0 else sip),
        "lumpsum": pv_lumpsum(shortfall, pre_return, yrs),
    }


def calc_retirement(v: dict[str, Any]) -> CalcResult:
    cur, ret, life = int(v["cur_age"]), int(v["ret_age"]), int(v["life_exp"])
    exp = float(v["expense"])
    pre_inf, post_inf = float(v["pre_inflation"]), float(v["post_inflation"])
    pre_r, post_r = float(v["rate"]), float(v["post_return"])
    existing = float(v.get("existing", 0) or 0)
    stepup = float(v.get("stepup", 0) or 0)
    plan = retirement_plan(cur, ret, life, exp, pre_inf, post_inf, pre_r, post_r,
                           existing, stepup)
    yrs, sip = int(plan["years_to_retire"]), plan["sip"]
    rows: list[list[Any]] = []
    xs, vals = [cur], [existing]
    # Accumulation phase
    prev = existing
    for y in range(1, yrs + 1):
        val = fv_lumpsum(existing, pre_r, y) + fv_sip(sip, pre_r, y * 12)
        rows.append([cur + y, "Saving", prev, sip * 12, val - prev - sip * 12, val])
        xs.append(cur + y); vals.append(val)
        prev = val
    # Withdrawal phase (yearly expense at start of year)
    bal = prev   # equals the corpus when a SIP is needed, more if savings exceed it
    expense = plan["expense_at_retirement"] * 12
    for y in range(int(plan["years_in_retirement"])):
        opening = bal
        bal -= expense
        growth = bal * post_r / 100.0 if bal > 0 else 0.0
        bal += growth
        rows.append([ret + y + 1, "Retired", opening, -expense, growth, max(bal, 0.0)])
        xs.append(ret + y + 1); vals.append(max(bal, 0.0))
        expense *= 1 + post_inf / 100.0
    summary = [
        ("Years to retirement", yrs, "int"),
        ("Monthly expense at retirement", plan["expense_at_retirement"], "inr"),
        ("Retirement corpus required", plan["corpus"], "inr"),
        ("Existing savings will grow to", plan["existing_fv"], "inr"),
        ("Shortfall", plan["shortfall"], "inr"),
        ("Monthly SIP required", sip, "inr"),
    ]
    if stepup > 0:
        summary.append((f"OR starting SIP with {stepup:g}% yearly step-up",
                        plan["stepup_sip"], "inr"))
    summary.append(("OR lumpsum required today", plan["lumpsum"], "inr"))
    return CalcResult(
        summary=summary,
        columns=[Column("Age", "int"), Column("Phase", "text"), Column("Opening"),
                 Column("Added / Spent"), Column("Growth"), Column("Closing")],
        rows=rows, chart_x=xs, chart_series={"Retirement fund": vals},
        chart_xlabel="Age", chart_title="Retirement fund: build-up and use",
        key_series="Retirement fund",
        key_summary=["Monthly SIP required", "OR lumpsum required today"],
        warning="" if plan["shortfall"] > 0 else "Existing savings already cover the corpus.",
        notes=["Corpus = present value (at retirement) of yearly expenses, growing with "
               "post-retirement inflation, paid at the start of each year until life "
               "expectancy"])


# Registry used by the UI: key -> function
CALCULATORS: dict[str, Callable[[dict[str, Any]], CalcResult]] = {
    "lumpsum": calc_lumpsum, "sip": calc_sip, "stepup": calc_stepup,
    "goal": calc_goal_sip, "swp": calc_swp, "stp": calc_stp,
    "inflation": calc_inflation, "cagr": calc_cagr, "xirr": calc_xirr,
    "emi": calc_emi, "retirement": calc_retirement,
}
