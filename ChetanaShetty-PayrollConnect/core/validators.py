"""Deterministic payroll validation (errors / warnings / information).

This is rule-based validation and is distinct from the statistical anomaly detection in
``core.anomaly_detection``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .fy import to_date, month_start, month_end
from .money import D, ZERO
from .security import valid_pan, valid_ifsc

ERROR, WARNING, INFO = "error", "warning", "info"
FIXED = ["basic", "hra", "supplementary", "conveyance", "medical", "other_allowance"]


@dataclass
class Issue:
    level: str
    emp_code: str
    field: str
    message: str

    def as_dict(self) -> dict:
        return {"level": self.level, "emp_code": self.emp_code, "field": self.field, "message": self.message}


@dataclass
class Thresholds:
    high_salary: Decimal = Decimal("2000000")    # monthly earned gross considered unusually high
    salary_change_pct: Decimal = Decimal("20")   # % change in fixed gross vs previous month
    incentive_multiple: Decimal = Decimal("3")   # incentive > 3 x fixed gross
    bonus_multiple: Decimal = Decimal("2")


def validate_rows(rows: list[dict], start_year: int, month_index: int, prev_rows: dict | None = None,
                  thresholds: Thresholds | None = None, existing_submission: bool = False) -> list[Issue]:
    """rows: dicts with employee fields (emp_code, name, pan/has_pan, doj, dor, bank fields)
    and monthly fields (month_days, paid_days, fixed_*, earnings, deductions, totals)."""
    th = thresholds or Thresholds()
    prev_rows = prev_rows or {}
    issues: list[Issue] = []
    add = lambda lvl, code, fld, msg: issues.append(Issue(lvl, code or "-", fld, msg))
    m_start, m_end = month_start(start_year, month_index), month_end(start_year, month_index)

    seen: dict[str, int] = {}
    for r in rows:
        code = (r.get("emp_code") or "").strip()
        seen[code.upper()] = seen.get(code.upper(), 0) + 1
    for code, n in seen.items():
        if not code:
            add(ERROR, "", "emp_code", "Employee code is missing for one or more rows.")
        elif n > 1:
            add(ERROR, code, "emp_code", f"Duplicate employee code appears {n} times.")

    if existing_submission:
        add(WARNING, "", "submission", "A payroll for this month has already been submitted - this will be "
                                       "treated as a revised submission.")

    names: dict[tuple, str] = {}
    for r in rows:
        code = (r.get("emp_code") or "").strip()
        if not (r.get("name") or "").strip():
            add(ERROR, code, "name", "Employee name is missing.")
        key = ((r.get("name") or "").strip().upper(), str(r.get("dob") or ""))
        if key[0] and key in names and names[key] != code:
            add(WARNING, code, "name", f"Possible duplicate employee: same name and DOB as {names[key]}.")
        names.setdefault(key, code)

        # PAN
        pan = r.get("pan_plain")
        has_pan = r.get("has_pan", bool(pan))
        if pan is not None and pan != "":
            if not valid_pan(pan):
                add(ERROR, code, "pan", "PAN format is invalid (expected AAAAA9999A).")
        elif not has_pan:
            add(WARNING, code, "pan", "PAN not available - higher TDS rate may apply; obtain PAN.")

        # dates
        doj = _safe_date(r.get("doj"))
        dor = _safe_date(r.get("dor"))
        if r.get("doj") and doj is None:
            add(ERROR, code, "doj", "Date of joining is not a valid date.")
        if doj and dor and dor < doj:
            add(ERROR, code, "dor", "Date of resignation is before date of joining.")
        if doj and doj > m_end:
            add(ERROR, code, "doj", "Employee joins after this payroll month.")

        days = int(r.get("month_days") or 0)
        paid = D(r.get("paid_days"))
        if days <= 0:
            add(ERROR, code, "month_days", "Month days must be greater than zero.")
        if paid < 0:
            add(ERROR, code, "paid_days", "Paid days cannot be negative.")
        if days and paid > days:
            add(ERROR, code, "paid_days", f"Paid days ({paid}) exceed days in month ({days}).")
        lwp = D(r.get("lwp_days"))
        if days and lwp and paid + lwp > days:
            add(WARNING, code, "lwp_days", "Paid days + leave without pay exceed month days.")
        if doj and m_start < doj <= m_end and days:
            max_days = (m_end - doj).days + 1
            if paid > max_days:
                add(WARNING, code, "paid_days", f"Joined on {doj:%d-%m-%Y}: paid days ({paid}) exceed days in "
                                                f"service ({max_days}).")

        gross = D(r.get("earned_gross"))
        if dor and dor < m_start and gross > 0:
            add(ERROR, code, "dor", f"Salary payment after resignation ({dor:%d-%m-%Y}).")
        elif dor and m_start <= dor <= m_end and days and paid > (dor - m_start).days + 1:
            add(WARNING, code, "paid_days", "Paid days exceed days up to date of resignation.")
        if (r.get("emp_status") or r.get("status")) in ("Inactive",) and gross > 0:
            add(ERROR, code, "status", "Salary entered for an inactive employee.")

        # amounts
        amount_keys = [k for k in r if k.startswith(("fixed_", "earned_")) or k in (
            "holiday_payment", "incentives", "commission", "bonus", "subsistence_allowance", "overtime", "arrears",
            "other_earnings", "pf", "vpf", "esi", "lwf", "professional_tax", "advance_recovery", "loan_recovery",
            "other_deductions")]
        for k in amount_keys:
            if D(r.get(k)) < 0:
                add(WARNING if k in ("incentives", "other_earnings", "arrears") else ERROR, code, k,
                    f"{k.replace('_', ' ').title()} is negative ({D(r.get(k))}).")
        if gross > th.high_salary:
            add(WARNING, code, "earned_gross", f"Unusually high earned gross ({gross}).")
        fixed_gross = sum((D(r.get(f"fixed_{c}")) for c in FIXED), ZERO)
        if "fixed_gross" in r and D(r["fixed_gross"]) and D(r["fixed_gross"]) != fixed_gross:
            add(WARNING, code, "fixed_gross", f"Fixed gross ({D(r['fixed_gross'])}) differs from the sum of components "
                                              f"({fixed_gross}).")
        if fixed_gross == 0 and gross == 0 and r.get("emp_status", "Active") == "Active":
            add(INFO, code, "earned_gross", "Zero salary for an active employee - confirm (unpaid leave / exit?).")
        inc = D(r.get("incentives")) + D(r.get("commission"))
        if fixed_gross > 0 and inc > fixed_gross * th.incentive_multiple:
            add(WARNING, code, "incentives", f"Incentive/commission ({inc}) exceeds {th.incentive_multiple}x fixed gross.")
        if fixed_gross > 0 and D(r.get("bonus")) > fixed_gross * th.bonus_multiple:
            add(WARNING, code, "bonus", "Bonus exceeds twice the fixed gross - confirm.")
        if inc > 0 and str(r.get("incentive_eligible", 1)) in ("0", "False"):
            add(INFO, code, "incentives", "Incentive paid to an employee not marked as eligible for incentives.")
        if D(r.get("holiday_days")) > 0 and D(r.get("holiday_payment")) == 0:
            add(INFO, code, "holiday_payment", "Holiday days recorded but no holiday payment.")
        if gross and gross <= Decimal("21000") and D(r.get("esi")) == 0:
            add(INFO, code, "esi", "Gross wages up to Rs.21,000 but no ESI deduction - check ESI coverage.")
        if D(r.get("net_pay")) < 0:
            add(ERROR, code, "net_pay", "Net salary is negative.")

        # bank
        if gross > 0:
            if not (r.get("bank_account_masked") or r.get("bank_account") or r.get("has_bank")):
                add(WARNING, code, "bank_account", "Bank account number missing - cannot be paid by bank transfer.")
            ifsc = r.get("ifsc")
            if ifsc and not valid_ifsc(ifsc):
                add(WARNING, code, "ifsc", "IFSC format looks invalid.")
            elif not ifsc:
                add(WARNING, code, "ifsc", "IFSC missing.")

        # change vs previous month
        prev = prev_rows.get(code.upper())
        if prev:
            prev_fixed = sum((D(prev.get(f"fixed_{c}")) for c in FIXED), ZERO)
            if prev_fixed and fixed_gross:
                change = (fixed_gross - prev_fixed) / prev_fixed * 100
                if abs(change) >= th.salary_change_pct:
                    add(WARNING, code, "fixed_gross", f"Fixed gross changed by {change:.1f}% vs previous month "
                                                      f"({prev_fixed} -> {fixed_gross}); confirm revision.")
        elif prev_rows and fixed_gross:
            add(INFO, code, "emp_code", "New employee this month (not in previous month's payroll).")

    if prev_rows:
        current_codes = {(r.get("emp_code") or "").upper() for r in rows}
        for code, prev in prev_rows.items():
            if code not in current_codes:
                add(INFO, prev.get("emp_code", code), "emp_code", "Employee was in last month's payroll but is not in "
                                                                  "this month's (resigned / missed?).")
    return issues


def _safe_date(v) -> date | None:
    try:
        return to_date(v)
    except ValueError:
        return None


def has_errors(issues: list[Issue]) -> bool:
    return any(i.level == ERROR for i in issues)


def summary(issues: list[Issue]) -> dict:
    return {lvl: sum(1 for i in issues if i.level == lvl) for lvl in (ERROR, WARNING, INFO)}
