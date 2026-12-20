"""AI-assisted payroll review summary and tax-planning alerts.

The default summary is a *deterministic template* built from computed figures (offline, no
external service). An optional natural-language rewrite through an external AI provider is
deliberately NOT enabled by default; if ever enabled it must receive only the aggregated,
anonymised ``facts`` dict below (no names, PAN or bank data) and requires explicit consent.
"""
from __future__ import annotations

from decimal import Decimal

from .money import D, ZERO, inr


def _sum(rows, key):
    return sum((D(r.get(key)) for r in rows), ZERO)


def _irregular(rows):
    return sum((D(r.get(k)) for r in rows for k in ("incentives", "commission", "bonus", "arrears")), ZERO)


def _tds(rows):
    return _sum(rows, "tds_normal") + _sum(rows, "tds_incentive")


def _chg(new: Decimal, old: Decimal) -> str:
    if old == 0:
        return "new" if new else "no change"
    pct = (new - old) / old * 100
    return f"{'+' if pct >= 0 else ''}{pct:.1f}%"


def build_facts(current: list[dict], previous: list[dict], anomalies: list[dict], tds_flags: dict,
                declarations_missing: int, issues_summary: dict) -> dict:
    cur_codes = {r["emp_code"] for r in current}
    prev_codes = {r["emp_code"] for r in previous}
    return {
        "employees": len(current), "employees_prev": len(previous),
        "joiners": len(cur_codes - prev_codes) if previous else 0,
        "leavers": len(prev_codes - cur_codes) if previous else 0,
        "gross": _sum(current, "earned_gross"), "gross_prev": _sum(previous, "earned_gross"),
        "irregular": _irregular(current), "irregular_prev": _irregular(previous),
        "tds": _tds(current), "tds_prev": _tds(previous),
        "net": _sum(current, "net_pay"), "net_prev": _sum(previous, "net_pay"),
        "anomalies_high": sum(1 for a in anomalies if a["severity"] == "high"),
        "anomalies_total": len(anomalies),
        "statistical": sum(1 for a in anomalies if a["method"] == "statistical"),
        "employees_flagged": len(tds_flags),
        "declarations_missing": declarations_missing,
        "errors": issues_summary.get("error", 0), "warnings": issues_summary.get("warning", 0),
    }


def template_summary(f: dict, month_label: str) -> str:
    lines = [f"Payroll review summary - {month_label}", ""]
    if f["employees_prev"]:
        lines.append(f"- Employee strength: {f['employees']} (previous month {f['employees_prev']}; "
                     f"{f['joiners']} joined, {f['leavers']} left).")
    else:
        lines.append(f"- Employee strength: {f['employees']} (no previous month available for comparison).")
    lines.append(f"- Earned gross salary: Rs.{inr(f['gross'])} ({_chg(f['gross'], f['gross_prev'])} vs previous month).")
    lines.append(f"- Incentives, commission, bonus and arrears: Rs.{inr(f['irregular'])} "
                 f"({_chg(f['irregular'], f['irregular_prev'])}).")
    lines.append(f"- Salary TDS for the month: Rs.{inr(f['tds'])} ({_chg(f['tds'], f['tds_prev'])}).")
    lines.append(f"- Net salary payable: Rs.{inr(f['net'])} ({_chg(f['net'], f['net_prev'])}).")
    if f["declarations_missing"]:
        lines.append(f"- {f['declarations_missing']} employee(s) have no tax-regime intimation / declaration on record "
                     f"(statutory default regime applied).")
    if f["anomalies_total"]:
        lines.append(f"- {f['anomalies_total']} unusual item(s) flagged ({f['anomalies_high']} high priority; "
                     f"{f['statistical']} from the statistical model) - see the Anomalies tab.")
    else:
        lines.append("- No unusual payroll transactions were flagged.")
    if f["employees_flagged"]:
        lines.append(f"- {f['employees_flagged']} employee(s) carry tax/TDS alerts requiring CA attention.")
    if f["errors"] or f["warnings"]:
        lines.append(f"- Validation: {f['errors']} error(s), {f['warnings']} warning(s).")
    lines.append("")
    lines.append("This summary is generated from the computed figures by a fixed template (offline). It is advisory "
                 "and does not change any calculation.")
    return "\n".join(lines)


def tax_planning_alerts(emp_code: str, res, cfg, declaration_status: str, joined_this_year: bool,
                        prev_annual_tax: Decimal | None = None) -> list[tuple[str, str]]:
    """Advisory alerts for one employee from a TdsResult. Returns (severity, text)."""
    out = []
    ti = res.tax.total_income
    reb = cfg.regime(res.regime).rebate
    if res.regime_source.startswith("statutory default"):
        out.append(("medium", "No tax-regime intimation - default regime applied; obtain the employee's choice."))
    if res.tax.surcharge > 0:
        out.append(("medium", f"Surcharge applicable (projected total income Rs.{inr(ti)})."))
    else:
        bands = cfg.regime(res.regime).surcharge
        if bands and ti > bands[0].above * Decimal("0.9"):
            out.append(("low", "Projected income is within 10% of the surcharge threshold."))
    if abs(ti - reb.income_limit) <= Decimal("50000"):
        out.append(("medium", f"Projected income Rs.{inr(ti)} is close to the rebate limit Rs.{inr(reb.income_limit)} - "
                              f"small changes alter tax materially."))
    if res.regime == "old" and declaration_status not in ("verified",):
        out.append(("medium", "Old-regime deductions are based on provisional declarations - collect proofs."))
    if res.excess_deducted > 0:
        out.append(("high", f"Excess TDS of Rs.{inr(res.excess_deducted)} - review (no automatic refund)."))
    if any("short of the time-proportionate" in f for f in res.flags):
        out.append(("high", "Significant short deduction of TDS so far - catch-up in remaining months."))
    if joined_this_year and res.prev_employer_tds == 0 and res.tax.gross_salary > 0:
        out.append(("low", "Joined during the year - previous-employer salary/TDS not provided."))
    if prev_annual_tax is not None and prev_annual_tax and abs(res.annual_tax - prev_annual_tax) > \
            max(Decimal("10000"), prev_annual_tax * Decimal("0.2")):
        out.append(("low", f"Projected annual tax changed from Rs.{inr(prev_annual_tax)} to Rs.{inr(res.annual_tax)}."))
    return out
