"""Deterministic, auditable annual income-tax computation for salaried individuals.

Every step is recorded as a ``Step`` (label, amount, note) so the full working can be
displayed, exported and reviewed. No AI/LLM is involved anywhere in this module.

Scope (Phase 1): resident / non-resident individuals with salary income, optional
self-occupied house-property interest (old regime), declared other income at normal
rates. Special-rate incomes (capital gains, lottery, etc.) are *flagged* for CA review
and are not computed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .money import D, ZERO, pct, round_rupee, round_to_multiple, clamp_min
from .tax_config import TaxConfig, RegimeConfig, ConfigError


@dataclass
class TaxInput:
    regime: str                              # 'new' | 'old'
    gross_salary: Decimal                    # all salary incl. perquisites, employer NPS, prev employer
    age: int | None = None                   # age at end of the year
    resident: bool = True
    # salary-head details (old regime)
    basic_da: Decimal = ZERO                 # annual basic + DA forming part of retirement benefits
    hra_received: Decimal = ZERO
    rent_paid: Decimal = ZERO
    metro: bool = False
    other_exemptions: Decimal = ZERO         # e.g. LTA exemption approved by CA (old regime)
    professional_tax: Decimal = ZERO
    # other heads
    hp_interest_self_occupied: Decimal = ZERO
    other_income: Decimal = ZERO
    special_rate_income: Decimal = ZERO      # flagged only
    # Chapter VI-A
    ded_80c: Decimal = ZERO                  # incl. employee PF/VPF where applicable
    ded_80ccd1b: Decimal = ZERO
    ded_80d_self: Decimal = ZERO
    ded_80d_self_senior: bool = False
    ded_80d_parents: Decimal = ZERO
    ded_80d_parents_senior: bool = False
    employer_nps: Decimal = ZERO             # employer contribution u/s 80CCD(2)
    other_via: Decimal = ZERO                # other Chapter VI-A approved by CA (old regime)
    relief_89: Decimal = ZERO                # relief approved by CA
    pan_available: bool = True

    def __post_init__(self):
        for name, val in list(self.__dict__.items()):
            if name not in ("regime", "age", "resident", "metro", "ded_80d_self_senior",
                            "ded_80d_parents_senior", "pan_available"):
                setattr(self, name, D(val))


@dataclass
class Step:
    code: str
    label: str
    amount: Decimal
    note: str = ""


@dataclass
class SlabLine:
    lower: Decimal
    upper: Decimal | None
    rate: Decimal
    taxable: Decimal
    tax: Decimal


@dataclass
class TaxResult:
    regime: str
    year_code: str
    calc_version: str
    steps: list[Step] = field(default_factory=list)
    slab_lines: list[SlabLine] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    gross_salary: Decimal = ZERO
    exempt_allowances: Decimal = ZERO
    standard_deduction: Decimal = ZERO
    income_from_salary: Decimal = ZERO
    gross_total_income: Decimal = ZERO
    chapter_via: Decimal = ZERO
    total_income: Decimal = ZERO
    tax_on_income: Decimal = ZERO
    rebate: Decimal = ZERO
    surcharge: Decimal = ZERO
    marginal_relief: Decimal = ZERO
    cess: Decimal = ZERO
    relief: Decimal = ZERO
    total_tax: Decimal = ZERO
    pan_206aa_applied: bool = False

    def add(self, code: str, label: str, amount, note: str = "") -> Decimal:
        amount = D(amount)
        self.steps.append(Step(code, label, amount, note))
        return amount

    def step(self, code: str) -> Decimal:
        for s in self.steps:
            if s.code == code:
                return s.amount
        return ZERO

    def as_dict(self) -> dict:
        return {
            "regime": self.regime, "year_code": self.year_code, "calc_version": self.calc_version,
            "steps": [{"code": s.code, "label": s.label, "amount": str(s.amount), "note": s.note}
                      for s in self.steps],
            "slabs": [{"lower": str(l.lower), "upper": None if l.upper is None else str(l.upper),
                       "rate": str(l.rate), "taxable": str(l.taxable), "tax": str(l.tax)}
                      for l in self.slab_lines],
            "flags": self.flags, "total_tax": str(self.total_tax),
            "total_income": str(self.total_income),
        }


def age_category(cfg: TaxConfig, age: int | None) -> str:
    if age is None:
        return "normal"
    if age >= cfg.super_senior_age:
        return "super_senior"
    if age >= cfg.senior_age:
        return "senior"
    return "normal"


def slab_tax(income: Decimal, slabs) -> tuple[Decimal, list[SlabLine]]:
    income = D(income)
    tax = ZERO
    lines: list[SlabLine] = []
    lower = ZERO
    for s in slabs:
        upper = s.upto
        if income <= lower:
            break
        top = income if upper is None else min(income, upper)
        taxable = top - lower
        t = pct(taxable, s.rate)
        lines.append(SlabLine(lower, upper, s.rate, taxable, t))
        tax += t
        if upper is None:
            break
        lower = upper
    return tax, lines


def _surcharge(cfg: TaxConfig, rc: RegimeConfig, total_income: Decimal, tax: Decimal,
               slabs) -> tuple[Decimal, Decimal, Decimal]:
    """Return (surcharge_rate, surcharge, marginal_relief)."""
    bands = sorted(rc.surcharge, key=lambda b: b.above)
    applicable = None
    prev_rate = ZERO
    for band in bands:
        if total_income > band.above:
            prev_rate = applicable.rate if applicable else ZERO
            applicable = band
    if applicable is None:
        return ZERO, ZERO, ZERO
    surcharge = pct(tax, applicable.rate)
    # Marginal relief: tax + surcharge may not exceed (tax + surcharge at the threshold) + income over threshold
    threshold = applicable.above
    tax_at_threshold, _ = slab_tax(threshold, slabs)
    limit = tax_at_threshold + pct(tax_at_threshold, prev_rate) + (total_income - threshold)
    relief = clamp_min(tax + surcharge - limit)
    relief = min(relief, surcharge)
    return applicable.rate, surcharge, relief


def compute_tax(cfg: TaxConfig, inp: TaxInput) -> TaxResult:
    if inp.regime not in ("new", "old"):
        raise ConfigError(f"Unknown regime {inp.regime!r}")
    rc = cfg.regime(inp.regime)
    r = TaxResult(regime=inp.regime, year_code=cfg.year_code, calc_version=cfg.calc_version)
    is_old = inp.regime == "old"

    # 1. Gross salary
    r.gross_salary = r.add("GROSS", "Gross salary (incl. perquisites & previous employer)", inp.gross_salary)

    # 2. Exempt allowances (HRA etc.) - only where the regime allows them
    hra_exempt = ZERO
    if rc.allow_hra_exemption and inp.rent_paid > 0 and inp.hra_received > 0:
        rent_excess = clamp_min(inp.rent_paid - pct(inp.basic_da, 10))
        basic_share = pct(inp.basic_da, 50 if inp.metro else 40)
        hra_exempt = min(inp.hra_received, rent_excess, basic_share)
        hra_exempt = round_rupee(hra_exempt)
    elif inp.rent_paid > 0 and not rc.allow_hra_exemption:
        r.flags.append("Rent declared but HRA exemption is not available under the selected regime.")
    other_ex = inp.other_exemptions if is_old else ZERO
    if inp.other_exemptions > 0 and not is_old:
        r.flags.append("Other exemptions declared but not allowed under the new regime - ignored.")
    r.exempt_allowances = r.add("EXEMPT", "Less: Exempt allowances (HRA / other approved exemptions)",
                                hra_exempt + other_ex,
                                f"HRA exemption {hra_exempt}; other {other_ex}")
    taxable_salary = r.add("SAL_BEFORE_DED", "Taxable salary before deductions",
                           clamp_min(r.gross_salary - r.exempt_allowances))

    # 3. Standard deduction (cannot exceed the salary itself)
    r.standard_deduction = r.add("STD_DED", "Less: Standard deduction",
                                 min(rc.standard_deduction, taxable_salary))

    # 4. Other salary deductions (professional tax / tax on employment)
    pt = ZERO
    if rc.allow_professional_tax and inp.professional_tax > 0:
        pt = min(inp.professional_tax, rc.deduction_limits.get("professional_tax", inp.professional_tax))
    r.add("PT", "Less: Professional tax / tax on employment", pt)

    r.income_from_salary = r.add("INC_SALARY", "Income chargeable under the head Salaries",
                                 clamp_min(taxable_salary - r.standard_deduction - pt))

    # 5. House property (self-occupied interest) - loss set-off restricted
    hp = ZERO
    if inp.hp_interest_self_occupied > 0:
        if rc.allow_house_property_loss:
            hp_cap = rc.deduction_limits.get("house_property_loss_setoff", Decimal("200000"))
            hp = -min(inp.hp_interest_self_occupied, hp_cap)
        else:
            r.flags.append("Housing-loan interest (self-occupied) is not allowed under the new regime - ignored.")
    r.add("HP", "Income / (loss) from house property", hp)
    r.add("OTHER_INC", "Income from other sources (declared)", inp.other_income)
    if inp.special_rate_income > 0:
        r.flags.append("Special-rate income declared - not computed by payroll engine; CA review required.")

    r.gross_total_income = r.add("GTI", "Gross total income",
                                 clamp_min(r.income_from_salary + hp + inp.other_income))

    # 6. Chapter VI-A deductions
    allowed = set(rc.allow_chapter_via)
    via_total = ZERO
    via_notes = []
    if "80C" in allowed and inp.ded_80c > 0:
        v = min(inp.ded_80c, rc.limit("80C"))
        via_total += v
        via_notes.append(f"80C {v}")
    if "80CCD1B" in allowed and inp.ded_80ccd1b > 0:
        v = min(inp.ded_80ccd1b, rc.limit("80CCD1B"))
        via_total += v
        via_notes.append(f"80CCD(1B) {v}")
    if "80D" in allowed:
        if inp.ded_80d_self > 0:
            cap = rc.limit("80D_self_senior" if inp.ded_80d_self_senior else "80D_self")
            v = min(inp.ded_80d_self, cap)
            via_total += v
            via_notes.append(f"80D self {v}")
        if inp.ded_80d_parents > 0:
            cap = rc.limit("80D_parents_senior" if inp.ded_80d_parents_senior else "80D_parents")
            v = min(inp.ded_80d_parents, cap)
            via_total += v
            via_notes.append(f"80D parents {v}")
    if "80CCD2" in allowed and inp.employer_nps > 0:
        cap = pct(inp.basic_da, rc.employer_nps_limit_pct)
        v = round_rupee(min(inp.employer_nps, cap))
        via_total += v
        via_notes.append(f"80CCD(2) {v} (limit {rc.employer_nps_limit_pct}% of basic+DA)")
    if "OTHER_VIA" in allowed and inp.other_via > 0:
        via_total += inp.other_via
        via_notes.append(f"Other VI-A {inp.other_via}")
    if not is_old and (inp.ded_80c > 0 or inp.ded_80ccd1b > 0 or inp.ded_80d_self > 0
                       or inp.ded_80d_parents > 0 or inp.other_via > 0):
        r.flags.append("Investment declarations (80C/80D/etc.) are not deductible under the new regime - ignored.")
    via_total = min(via_total, r.gross_total_income)
    r.chapter_via = r.add("VIA", "Less: Deductions under Chapter VI-A", via_total, "; ".join(via_notes))

    # 7. Total income (rounded per s.288A style)
    ti = clamp_min(r.gross_total_income - via_total)
    r.total_income = r.add("TI", "Total taxable income (rounded)",
                           round_to_multiple(ti, cfg.rounding.total_income_nearest))

    # 8. Tax on total income
    cat = age_category(cfg, inp.age) if is_old else "all"
    slabs = rc.slab_table(cat)
    tax, lines = slab_tax(r.total_income, slabs)
    r.slab_lines = lines
    r.tax_on_income = r.add("TAX", "Income-tax on total income", tax,
                            f"slab table: {cat}")

    # 9. Rebate (with marginal relief where provided by law)
    rebate = ZERO
    reb = rc.rebate
    if (inp.resident or not reb.residents_only):
        if r.total_income <= reb.income_limit:
            rebate = min(tax, reb.max_rebate)
        elif reb.marginal_relief:
            excess = r.total_income - reb.income_limit
            if tax > excess:
                rebate = tax - excess
                r.flags.append(f"Marginal relief on rebate applied: tax restricted to income in excess of "
                               f"{reb.income_limit}.")
    elif r.total_income <= reb.income_limit:
        r.flags.append("Rebate not allowed - employee is not resident.")
    r.rebate = r.add("REBATE", "Less: Rebate", rebate)
    tax_after_rebate = clamp_min(tax - rebate)
    r.add("TAX_AFTER_REBATE", "Tax after rebate", tax_after_rebate)

    # 10. Surcharge and marginal relief
    sc_rate, sc, mr = _surcharge(cfg, rc, r.total_income, tax_after_rebate, slabs)
    r.surcharge = r.add("SURCHARGE", f"Add: Surcharge @ {sc_rate}%", sc)
    r.marginal_relief = r.add("MARGINAL_RELIEF", "Less: Marginal relief on surcharge", mr)
    if sc > 0:
        r.flags.append(f"Surcharge applicable at {sc_rate}%.")
    tax_plus_sc = tax_after_rebate + sc - mr

    # 11. Health & Education cess
    r.cess = r.add("CESS", f"Add: Health & Education Cess @ {cfg.cess_rate}%", pct(tax_plus_sc, cfg.cess_rate))
    gross_tax = tax_plus_sc + r.cess

    # 12. Relief (e.g. s.89) approved by CA
    r.relief = r.add("RELIEF", "Less: Relief (approved)", min(inp.relief_89, gross_tax))
    final = clamp_min(gross_tax - r.relief)

    # 13. PAN not furnished: higher of average rate or minimum rate (no cess) on total income
    if not inp.pan_available and cfg.pan_missing.apply and final > 0:
        alt = pct(r.total_income, cfg.pan_missing.minimum_rate)
        if alt > final:
            r.pan_206aa_applied = True
            r.flags.append(f"PAN not available: TDS liability raised to {cfg.pan_missing.minimum_rate}% "
                           f"of total income (higher-rate provision). CA review required.")
            final = alt
    if inp.employer_nps > cfg.excess_employer_contribution_limit:
        r.flags.append("Employer contributions to NPS/PF/superannuation may exceed the annual limit - "
                       "taxable perquisite on excess must be reviewed by CA.")

    r.total_tax = r.add("TOTAL_TAX", "Annual tax liability (rounded)",
                        round_to_multiple(final, cfg.rounding.tax_nearest))
    return r


def compare_regimes(cfg: TaxConfig, inp: TaxInput) -> dict[str, TaxResult]:
    out = {}
    for regime in ("new", "old"):
        data = dict(inp.__dict__)
        data["regime"] = regime
        out[regime] = compute_tax(cfg, TaxInput(**data))
    return out
