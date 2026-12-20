"""Annual salary projection and monthly salary-TDS computation (s.192 / s.392).

Method (documented in documentation/06_Payroll_Computation_Methodology.md):

1. Annual salary = actual salary of completed months (from approved payroll history)
                 + current month's computed salary
                 + projected salary of the remaining months of employment
                   (from the salary structure applicable to each future month, including
                   approved future revisions; irregular pay projected per the chosen method)
                 + previous-employer salary declared for the year.
2. Annual tax under the applicable regime is computed by ``tax_engine.compute_tax``.
3. Remaining liability = annual tax - TDS already deducted this year - previous-employer TDS.
4. Monthly TDS = remaining liability / remaining payment periods (current month included).
   Negative results are never produced: excess deduction is flagged for CA review.
5. "TDS on incentives" = incremental tax caused by this month's irregular earnings
   (incentive, commission, bonus, arrears), allocated either:
     - 'spread'      : spread over the remaining periods together with the normal tax, or
     - 'incremental' : deducted fully in the month of payment (the CA's existing practice).
   In both methods normal TDS + incentive TDS = total TDS for the month.
6. Earlier months of the year that were never received (e.g. a client taken on mid-year) are handled per
   ``missing_months``:
     - 'assume_monthly_share' (default): salary assumed equal to the full-month regular salary of the first
       month received after them; TDS for those months taken as already deducted at
       (annual tax excluding this month's irregular pay) / months of employment in the year, so that the
       current month's TDS is the 1/12 share (for a full-year employee);
     - 'assume_catch_up': same salary assumption, but no TDS assumed - the whole year's tax is recovered
       over the remaining months;
     - 'nil': treated as nil salary and nil TDS (strict; only actual history counts).
   Every assumption is flagged so the CA can replace it with actual history.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal

from .fy import fy_month_index, fy_end, age_on, month_label, month_start, month_end
from .money import D, ZERO, round_rupee, clamp_min
from .tax_config import TaxConfig, ConfigError
from .tax_engine import TaxInput, TaxResult, compute_tax


@dataclass
class MonthFigures:
    salary_regular: Decimal = ZERO     # earned fixed components + regular additional earnings
    irregular: Decimal = ZERO          # incentives + commission + bonus + arrears
    perquisites: Decimal = ZERO
    employer_nps: Decimal = ZERO
    basic: Decimal = ZERO
    hra: Decimal = ZERO
    pf_vpf: Decimal = ZERO
    professional_tax: Decimal = ZERO
    tds: Decimal = ZERO
    kind: str = "actual"               # actual | current | projected | not employed | missing | assumed

    @property
    def total_salary(self) -> Decimal:
        return self.salary_regular + self.irregular + self.perquisites + self.employer_nps


@dataclass
class SalaryStructure:
    from_index: int                    # FY month index from which this structure applies
    basic: Decimal = ZERO
    hra: Decimal = ZERO
    other_regular: Decimal = ZERO      # supplementary + conveyance + medical + other allowances
    pf_vpf: Decimal = ZERO
    professional_tax: Decimal = ZERO
    employer_nps: Decimal = ZERO
    perquisites: Decimal = ZERO

    @property
    def gross(self) -> Decimal:
        return self.basic + self.hra + self.other_regular


@dataclass
class Declaration:
    regime: str | None = None          # None = no intimation from employee
    prev_employer_salary: Decimal = ZERO
    prev_employer_tds: Decimal = ZERO
    prev_employer_pf: Decimal = ZERO
    prev_employer_pt: Decimal = ZERO
    other_income: Decimal = ZERO
    special_rate_income: Decimal = ZERO
    rent_paid: Decimal = ZERO          # annual rent for the period of employment
    metro: bool = False
    other_exemptions: Decimal = ZERO
    hp_interest: Decimal = ZERO
    ded_80c: Decimal = ZERO            # excluding employee PF (added automatically, old regime)
    ded_80ccd1b: Decimal = ZERO
    ded_80d_self: Decimal = ZERO
    ded_80d_self_senior: bool = False
    ded_80d_parents: Decimal = ZERO
    ded_80d_parents_senior: bool = False
    other_via: Decimal = ZERO
    relief: Decimal = ZERO
    expected_future_irregular: Decimal = ZERO
    include_pf_in_80c: bool = True
    status: str = "provisional"        # provisional | verified


@dataclass
class TdsContext:
    cfg: TaxConfig
    start_year: int
    month_index: int                   # 1..12 (April = 1)
    current: MonthFigures
    history: dict = field(default_factory=dict)        # fy index -> MonthFigures (approved months)
    structures: list = field(default_factory=list)     # list[SalaryStructure]
    declaration: Declaration = field(default_factory=Declaration)
    dob: date | None = None
    doj: date | None = None
    dor: date | None = None
    resident: bool = True
    pan_available: bool = True
    projection_method: str = "actual_only"   # actual_only | ytd_average | declared
    allocation: str = "spread"               # spread | incremental
    tds_rounding: str = "nearest"
    missing_months: str = "assume_monthly_share"   # assume_monthly_share | assume_catch_up | nil
    # full-month regular salary of each month received (history months and the current month), used as the basis
    # for assumed months; when absent the month's own figures without irregular pay are used
    full_month: dict = field(default_factory=dict)


@dataclass
class ProjectionRow:
    index: int
    label: str
    kind: str
    figures: MonthFigures


@dataclass
class TdsResult:
    regime: str
    regime_source: str
    rows: list
    tax: TaxResult
    tax_without_current_irregular: TaxResult
    annual_tax: Decimal
    incremental_tax_on_irregular: Decimal
    tds_prior: Decimal
    prev_employer_tds: Decimal
    remaining_liability: Decimal
    remaining_periods: int
    tds_normal: Decimal
    tds_incentive: Decimal
    excess_deducted: Decimal = ZERO
    flags: list = field(default_factory=list)
    actual_salary: Decimal = ZERO
    current_salary: Decimal = ZERO
    projected_salary: Decimal = ZERO
    assumed_salary: Decimal = ZERO
    assumed_tds: Decimal = ZERO

    @property
    def tds_total(self) -> Decimal:
        return self.tds_normal + self.tds_incentive


def employment_window(start_year: int, doj: date | None, dor: date | None) -> tuple[int, int]:
    fy_start = month_start(start_year, 1)
    fy_last = fy_end(start_year)
    first, last = 1, 12
    if doj and doj > fy_last:
        raise ConfigError("Employee joins after the end of the selected year.")
    if doj and doj >= fy_start:
        first = fy_month_index(doj.month)
    if dor and dor < fy_start:
        return first, 0
    if dor and dor <= fy_last:
        last = fy_month_index(dor.month)
    return first, last


def structure_for(structures: list, index: int) -> SalaryStructure | None:
    best = None
    for s in sorted(structures, key=lambda s: s.from_index):
        if s.from_index <= index:
            best = s
    if best is None and structures:
        best = sorted(structures, key=lambda s: s.from_index)[0]
    return best


def resolve_regime(cfg: TaxConfig, decl: Declaration) -> tuple[str, str]:
    if decl.regime in ("new", "old"):
        return decl.regime, "employee declaration"
    return cfg.default_regime, "statutory default (no intimation)"


def build_projection(ctx: TdsContext) -> tuple[list, list]:
    flags: list[str] = []
    first, last = employment_window(ctx.start_year, ctx.doj, ctx.dor)
    m = ctx.month_index
    if not 1 <= m <= 12:
        raise ValueError("month_index must be 1..12")
    if last and m > last:
        flags.append("Payroll month is after the date of resignation - salary after resignation.")
    rows: list[ProjectionRow] = []
    past_irregular = ZERO
    past_count = 0
    assumed_from: dict[int, int] = {}
    for i in range(1, 13):
        label = month_label(ctx.start_year, i)
        if i < m:
            if i < first or (last and i > last):
                fig = ctx.history.get(i) or MonthFigures(kind="not employed")
                if i in ctx.history:
                    fig = replace(fig, kind="actual")
            elif i in ctx.history:
                fig = replace(ctx.history[i], kind="actual")
            elif ctx.missing_months in ("assume_monthly_share", "assume_catch_up"):
                # salary of the first month received after this one (the client's first data), full month,
                # without incentives / arrears; no TDS yet (set in compute_tds)
                j = min([k for k in ctx.history if k > i] + [m])
                basis = ctx.full_month.get(j)
                if basis is None:
                    basis = ctx.history[j] if j in ctx.history else ctx.current
                fig = replace(basis, irregular=ZERO, tds=ZERO, kind="assumed")
                if i == first and ctx.doj and ctx.doj > month_start(ctx.start_year, i):
                    # joining month: only the days from the date of joining
                    me = month_end(ctx.start_year, i)
                    f = Decimal((me - ctx.doj).days + 1) / Decimal(me.day)
                    fig = replace(fig, **{k: round_rupee(getattr(fig, k) * f) for k in
                                          ("salary_regular", "perquisites", "employer_nps", "basic", "hra",
                                           "pf_vpf", "professional_tax")})
                assumed_from[i] = j
            else:
                fig = MonthFigures(kind="missing")
                flags.append(f"No approved payroll found for {label}; treated as nil.")
            if fig.kind == "actual":
                past_irregular += fig.irregular
                past_count += 1
        elif i == m:
            fig = replace(ctx.current, kind="current", tds=ZERO)
            past_irregular += fig.irregular
            past_count += 1
        else:
            if i < first or i > last:
                fig = MonthFigures(kind="not employed")
            else:
                s = structure_for(ctx.structures, i)
                if s is None:
                    fig = MonthFigures(kind="projected")
                    flags.append("No salary structure available for projection - future months treated as nil.")
                else:
                    fig = MonthFigures(salary_regular=s.gross, basic=s.basic, hra=s.hra,
                                       pf_vpf=s.pf_vpf, professional_tax=s.professional_tax,
                                       employer_nps=s.employer_nps, perquisites=s.perquisites,
                                       kind="projected")
        rows.append(ProjectionRow(i, label, fig.kind, fig))

    future = [r for r in rows if r.kind == "projected"]
    if future:
        if ctx.projection_method == "ytd_average" and past_count:
            avg = round_rupee(past_irregular / past_count)
            for r in future:
                r.figures.irregular = avg
        elif ctx.projection_method == "declared" and ctx.declaration.expected_future_irregular > 0:
            per = round_rupee(D(ctx.declaration.expected_future_irregular) / len(future))
            for r in future:
                r.figures.irregular = per
    if assumed_from:
        labels = [month_label(ctx.start_year, i) for i in sorted(assumed_from)]
        src = sorted(set(assumed_from.values()))
        months = labels[0] if len(labels) == 1 else f"{labels[0]} to {labels[-1]}"
        flags.append(f"{months} not received: salary assumed equal to the full-month salary of "
                     f"{', '.join(month_label(ctx.start_year, j) for j in src)} ({len(labels)} month(s)). "
                     f"Import actual history to replace the assumption.")
    return rows, flags


def build_tax_input(ctx: TdsContext, rows: list, regime: str, exclude_current_irregular: bool = False) -> TaxInput:
    d = ctx.declaration
    tot = lambda attr: sum((getattr(r.figures, attr) for r in rows), ZERO)
    salary = tot("total_salary")
    if exclude_current_irregular:
        salary -= sum((r.figures.irregular for r in rows if r.kind == "current"), ZERO)
    salary += D(d.prev_employer_salary)
    age = age_on(ctx.dob, fy_end(ctx.start_year)) if ctx.dob else None
    pf_80c = (tot("pf_vpf") + D(d.prev_employer_pf)) if d.include_pf_in_80c else ZERO
    return TaxInput(
        regime=regime, gross_salary=salary, age=age, resident=ctx.resident,
        basic_da=tot("basic"), hra_received=tot("hra"), rent_paid=d.rent_paid, metro=d.metro,
        other_exemptions=d.other_exemptions,
        professional_tax=tot("professional_tax") + D(d.prev_employer_pt),
        hp_interest_self_occupied=d.hp_interest, other_income=d.other_income,
        special_rate_income=d.special_rate_income,
        ded_80c=D(d.ded_80c) + pf_80c, ded_80ccd1b=d.ded_80ccd1b,
        ded_80d_self=d.ded_80d_self, ded_80d_self_senior=d.ded_80d_self_senior,
        ded_80d_parents=d.ded_80d_parents, ded_80d_parents_senior=d.ded_80d_parents_senior,
        employer_nps=tot("employer_nps"), other_via=d.other_via, relief_89=d.relief,
        pan_available=ctx.pan_available,
    )


def compute_tds(ctx: TdsContext, regime_override: str | None = None) -> TdsResult:
    rows, flags = build_projection(ctx)
    if regime_override:
        regime, source = regime_override, "comparison"
    else:
        regime, source = resolve_regime(ctx.cfg, ctx.declaration)
    if source.startswith("statutory default"):
        flags.append(f"No tax-regime intimation from employee: statutory default ('{regime}') applied.")
    first, last = employment_window(ctx.start_year, ctx.doj, ctx.dor)

    tax = compute_tax(ctx.cfg, build_tax_input(ctx, rows, regime))
    tax_wo = compute_tax(ctx.cfg, build_tax_input(ctx, rows, regime, exclude_current_irregular=True))
    annual = tax.total_tax
    incremental = clamp_min(annual - tax_wo.total_tax)

    end = last if last else ctx.month_index
    assumed = [r for r in rows if r.kind == "assumed"]
    assumed_tds = ZERO
    if assumed:
        if ctx.missing_months == "assume_monthly_share":
            span_months = max(1, end - first + 1)
            share = round_rupee(tax_wo.total_tax / span_months, ctx.tds_rounding)
            for r in assumed:
                r.figures.tds = share
            assumed_tds = share * len(assumed)
            flags.append(f"TDS for the {len(assumed)} assumed month(s) taken as already deducted at "
                         f"{share} per month (annual tax / {span_months} months), so this month's TDS is the "
                         f"monthly share. If no TDS was actually deducted for those months, choose 'recover over "
                         f"remaining months' in Settings or import the actual history.")
        else:
            flags.append(f"No TDS assumed for the {len(assumed)} assumed month(s): the whole year's tax is "
                         f"recovered over the remaining months.")

    tds_prior = sum((r.figures.tds for r in rows if r.index < ctx.month_index), ZERO)
    prev_tds = D(ctx.declaration.prev_employer_tds)
    remaining_with = annual - tds_prior - prev_tds
    remaining_without = tax_wo.total_tax - tds_prior - prev_tds
    periods = max(1, end - ctx.month_index + 1)

    pos_with = clamp_min(remaining_with)
    pos_without = clamp_min(remaining_without)
    rnd = ctx.tds_rounding
    if ctx.allocation == "incremental":
        normal = round_rupee(pos_without / periods, rnd)
        incentive = round_rupee(pos_with - pos_without, rnd)
        if periods == 1:
            normal = pos_without
    else:
        total = round_rupee(pos_with / periods, rnd)
        incentive = round_rupee((pos_with - pos_without) / periods, rnd)
        if periods == 1:
            total = pos_with
            incentive = pos_with - pos_without
        normal = total - incentive
    normal = clamp_min(normal)
    incentive = clamp_min(incentive)

    excess = ZERO
    if remaining_with < 0:
        excess = -remaining_with
        flags.append(f"Excess TDS of {excess} already deducted against projected liability - "
                     f"no TDS this month; CA to review (no automatic refund).")
    if periods == 1 and remaining_with >= 0:
        flags.append("Final payment period of the year: TDS set to reconcile annual liability exactly.")

    # short-deduction alert: compare TDS so far with the time-proportionate share
    elapsed = max(0, ctx.month_index - first)
    span = max(1, end - first + 1)
    if elapsed > 0 and annual > 0:
        expected_so_far = annual * Decimal(elapsed) / Decimal(span)
        shortfall = expected_so_far - tds_prior - prev_tds
        if shortfall > max(Decimal("5000"), annual * Decimal("0.10")):
            flags.append(f"TDS deducted so far is short of the time-proportionate share by about "
                         f"{round_rupee(shortfall)}; the shortfall is being caught up over the remaining months.")
    if not ctx.pan_available:
        flags.append("PAN not available for employee.")
    flags.extend(tax.flags)

    actual = sum((r.figures.total_salary for r in rows if r.kind == "actual"), ZERO)
    current = sum((r.figures.total_salary for r in rows if r.kind == "current"), ZERO)
    projected = sum((r.figures.total_salary for r in rows if r.kind == "projected"), ZERO)
    assumed_salary = sum((r.figures.total_salary for r in assumed), ZERO)
    return TdsResult(
        regime=regime, regime_source=source, rows=rows, tax=tax, tax_without_current_irregular=tax_wo,
        annual_tax=annual, incremental_tax_on_irregular=incremental, tds_prior=tds_prior,
        prev_employer_tds=prev_tds, remaining_liability=remaining_with, remaining_periods=periods,
        tds_normal=normal, tds_incentive=incentive, excess_deducted=excess, flags=_dedupe(flags),
        actual_salary=actual, current_salary=current, projected_salary=projected,
        assumed_salary=assumed_salary, assumed_tds=assumed_tds,
    )


def compare_regimes(ctx: TdsContext) -> dict[str, TdsResult]:
    return {r: compute_tds(ctx, regime_override=r) for r in ("new", "old")}


def _dedupe(items: list) -> list:
    seen, out = set(), []
    for i in items:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out
