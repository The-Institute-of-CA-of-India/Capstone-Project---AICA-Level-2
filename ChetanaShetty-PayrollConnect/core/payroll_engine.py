"""Monthly salary computation: attendance-based proration, earned gross, deductions, net pay.

Default proration (matches the client's workbook):
    Earned component = ROUND(Fixed component / Month days x Paid days, 0)
Each component can be switched off from proration (e.g. a fixed medical allowance), and
the rounding mode is configurable per company.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from decimal import Decimal

from .money import D, ZERO, round_rupee

FIXED_COMPONENTS = ["basic", "hra", "supplementary", "conveyance", "medical", "other_allowance"]
COMPONENT_LABELS = {
    "basic": "Basic", "hra": "HRA", "supplementary": "Supplementary allowance",
    "conveyance": "Conveyance", "medical": "Medical Allowance", "other_allowance": "Other allowances",
}
# additional earnings that are irregular (used for "TDS on incentives")
IRREGULAR_EARNINGS = ["incentives", "commission", "bonus", "arrears"]
REGULAR_ADDITIONAL = ["holiday_payment", "subsistence_allowance", "overtime", "other_earnings"]
ADDITIONAL_EARNINGS = REGULAR_ADDITIONAL[:2] + IRREGULAR_EARNINGS + REGULAR_ADDITIONAL[2:]
EARNING_LABELS = {
    "holiday_payment": "Holiday Payment", "incentives": "Incentives", "commission": "Commission",
    "bonus": "Bonus", "subsistence_allowance": "Subsistence Allowance", "overtime": "Overtime",
    "arrears": "Salary Arrears", "other_earnings": "Other Earnings",
}
DEDUCTIONS = ["pf", "vpf", "esi", "lwf", "professional_tax", "advance_recovery", "loan_recovery",
              "other_deductions"]
DEDUCTION_LABELS = {
    "pf": "PF", "vpf": "VPF", "esi": "ESI", "lwf": "LWF", "professional_tax": "Professional Tax",
    "advance_recovery": "Advance", "loan_recovery": "Loan Recovery", "other_deductions": "Other Deductions",
}


@dataclass
class ProrationPolicy:
    method: str = "per_component"          # per_component | prorate_gross
    rounding: str = "nearest"              # nearest | up | down | none
    prorate: dict = field(default_factory=lambda: {c: True for c in FIXED_COMPONENTS})

    @classmethod
    def from_dict(cls, data: dict | None) -> "ProrationPolicy":
        if not data:
            return cls()
        p = cls()
        p.method = data.get("method", p.method)
        p.rounding = data.get("rounding", p.rounding)
        p.prorate.update(data.get("prorate", {}))
        return p

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class MonthlyInput:
    month_days: int
    paid_days: Decimal
    fixed: dict                    # component -> monthly fixed amount
    earnings: dict = field(default_factory=dict)     # additional earnings
    deductions: dict = field(default_factory=dict)   # non-TDS deductions
    lwp_days: Decimal = ZERO
    holiday_days: Decimal = ZERO
    perquisites: Decimal = ZERO    # taxable perquisites (not paid in cash)
    employer_nps: Decimal = ZERO   # employer NPS contribution (taxable, deductible u/s 80CCD(2))


@dataclass
class MonthlyResult:
    fixed_gross: Decimal
    earned: dict
    earned_salary: Decimal
    additional: dict
    additional_total: Decimal
    irregular_total: Decimal
    earned_gross: Decimal
    deductions: dict
    deductions_ex_tds: Decimal
    preliminary_net: Decimal
    tds_normal: Decimal = ZERO
    tds_incentive: Decimal = ZERO
    total_deductions: Decimal = ZERO
    net_pay: Decimal = ZERO
    taxable_salary: Decimal = ZERO   # earned gross + perquisites + employer NPS
    warnings: list = field(default_factory=list)

    def apply_tds(self, tds_normal, tds_incentive) -> None:
        self.tds_normal = D(tds_normal)
        self.tds_incentive = D(tds_incentive)
        self.total_deductions = self.deductions_ex_tds + self.tds_normal + self.tds_incentive
        self.net_pay = self.earned_gross - self.total_deductions
        if self.net_pay < 0:
            self.warnings.append("Net salary is negative after deductions.")


def compute_month(inp: MonthlyInput, policy: ProrationPolicy | None = None) -> MonthlyResult:
    policy = policy or ProrationPolicy()
    warnings: list[str] = []
    days = int(inp.month_days or 0)
    paid = D(inp.paid_days)
    if days <= 0:
        raise ValueError("Month days must be greater than zero")
    if paid < 0:
        raise ValueError("Paid days cannot be negative")
    if paid > days:
        raise ValueError(f"Paid days ({paid}) exceed days in month ({days})")
    fixed = {c: D(inp.fixed.get(c)) for c in FIXED_COMPONENTS}
    fixed_gross = sum(fixed.values(), ZERO)
    ratio = paid / Decimal(days)

    earned: dict[str, Decimal] = {}
    if policy.method == "prorate_gross":
        prorated_total = sum((fixed[c] for c in FIXED_COMPONENTS if policy.prorate.get(c, True)), ZERO)
        target = round_rupee(prorated_total * ratio, policy.rounding)
        running = ZERO
        prorated_keys = [c for c in FIXED_COMPONENTS if policy.prorate.get(c, True) and fixed[c]]
        for c in FIXED_COMPONENTS:
            if not policy.prorate.get(c, True):
                earned[c] = fixed[c]
            elif c == (prorated_keys[-1] if prorated_keys else None):
                earned[c] = target - running          # absorb rounding difference in last component
            else:
                earned[c] = round_rupee(fixed[c] * ratio, policy.rounding) if fixed[c] else ZERO
                running += earned[c]
    else:
        for c in FIXED_COMPONENTS:
            earned[c] = round_rupee(fixed[c] * ratio, policy.rounding) if policy.prorate.get(c, True) else fixed[c]
    earned_salary = sum(earned.values(), ZERO)

    additional = {k: D(inp.earnings.get(k)) for k in ADDITIONAL_EARNINGS}
    for k, v in additional.items():
        if v < 0:
            warnings.append(f"{EARNING_LABELS[k]} is negative ({v}); recoveries should be shown as deductions.")
    additional_total = sum(additional.values(), ZERO)
    irregular_total = sum((additional[k] for k in IRREGULAR_EARNINGS), ZERO)
    earned_gross = earned_salary + additional_total

    deductions = {k: D(inp.deductions.get(k)) for k in DEDUCTIONS}
    for k, v in deductions.items():
        if v < 0:
            warnings.append(f"{DEDUCTION_LABELS[k]} deduction is negative ({v}).")
    ded_total = sum(deductions.values(), ZERO)

    res = MonthlyResult(
        fixed_gross=fixed_gross, earned=earned, earned_salary=earned_salary,
        additional=additional, additional_total=additional_total, irregular_total=irregular_total,
        earned_gross=earned_gross, deductions=deductions, deductions_ex_tds=ded_total,
        preliminary_net=earned_gross - ded_total, warnings=warnings,
        taxable_salary=earned_gross + D(inp.perquisites) + D(inp.employer_nps),
    )
    res.apply_tds(ZERO, ZERO)
    return res
