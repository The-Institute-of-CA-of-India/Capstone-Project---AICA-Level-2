"""Intelligent Excel column mapping.

Suggests the standard payroll field for each imported heading using
  1. exact match against a payroll terminology dictionary (incl. the client's own headings),
  2. normalised token overlap (Jaccard),
  3. character-sequence similarity (difflib ratio),
and returns a confidence score with the reason, so the CA can confirm or change it.
Confirmed mappings are remembered per client (see Repository.save_column_mapping).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

TARGETS: dict[str, list[str]] = {
    "emp_code": ["emp code", "emp. code", "employee code", "employee id", "emp id", "staff code", "code", "e code"],
    "name": ["name of employee", "employee name", "name", "emp name"],
    "designation": ["designation", "title", "position", "role"],
    "department": ["department", "dept", "division"],
    "employment_type": ["empl. status", "employment status", "employment type", "emp status"],
    "pan": ["pan", "pan no", "pan number", "income tax pan"],
    "dob": ["dob", "date of birth", "birth date", "d.o.b"],
    "doj": ["d. o. j", "doj", "date of joining", "joining date", "d.o.j"],
    "dor": ["date of resignation", "dol", "date of leaving", "leaving date", "d.o.l", "relieving date"],
    "bank_name": ["bank name", "bank"],
    "bank_account": ["bank account no.", "bank account no", "account no", "a/c no", "bank a/c", "account number"],
    "ifsc": ["ifsc", "ifsc code"],
    "month_days": ["month days", "days in month", "total days", "calendar days"],
    "paid_days": ["paid days", "working days", "payable days", "days paid", "days present"],
    "lwp_days": ["lwp", "lop", "lop days", "leave without pay", "lwp days"],
    "holiday_days": ["holiday days", "holidays"],
    "fixed_gross": ["fixed gross", "monthly ctc", "gross fixed", "monthly gross salary", "ctc per month"],
    "fixed_basic": ["fixed basic", "basic fixed"],
    "fixed_hra": ["fixed hra"],
    "fixed_supplementary": ["fixed supplementary allowance", "fixed special allowance"],
    "fixed_conveyance": ["fixed conveyance"],
    "fixed_medical": ["fixed medical allowance"],
    "earned_basic": ["basic", "earned basic", "basic salary", "basic pay"],
    "earned_hra": ["hra", "earned hra", "house rent allowance"],
    "earned_supplementary": ["supplementary allowance", "special allowance", "supplementary", "spl allowance"],
    "earned_conveyance": ["conveyance", "conveyance allowance", "transport allowance"],
    "earned_medical": ["medical allowance", "medical"],
    "earned_other_allowance": ["other allowance", "other allowances", "education allowance"],
    "holiday_payment": ["holiday payment", "holiday allowance", "holiday pay"],
    "incentives": ["incentives", "incentive", "vairable incentive", "variable incentive", "variable pay",
                   "performance incentive"],
    "commission": ["commission", "sales commission"],
    "bonus": ["bonus", "statutory bonus", "performance bonus"],
    "subsistence_allowance": ["subsitence allowance", "subsistence allowance", "subsistence"],
    "overtime": ["overtime", "ot", "ot amount"],
    "arrears": ["arrears", "salary arrears", "arrear"],
    "other_earnings": ["other earnings", "gratuity", "advance salary", "other income"],
    "perquisites": ["perquisites", "health insurance perk", "perk", "taxable perquisites"],
    "earned_gross": ["earned gross salary", "gross salary", "gross earnings", "total earnings", "earned gross",
                     "gross"],
    "tds_normal": ["tds", "tds adjustment", "income tax", "tds on salary", "tds on fixed salary"],
    "tds_incentive": ["tds on incentives", "tds on incentive"],
    "pf": ["pf", "statutory pf", "provident fund", "epf", "employee pf"],
    "vpf": ["vpf", "voluntary pf"],
    "esi": ["esi", "esic", "employee esi"],
    "lwf": ["lwf", "labour welfare fund"],
    "professional_tax": ["professional tax", "pt", "p tax", "prof tax"],
    "advance_recovery": ["advance", "recovery of advance", "advance recovery", "salary advance recovery"],
    "loan_recovery": ["loan recovery", "loan", "loan emi"],
    "other_deductions": ["other deductions", "health insurance deduction", "other deduction"],
    "total_deductions": ["total deduction", "total deductions"],
    "total_tds": ["total tds", "tds total"],
    "ignore": ["sr", "sr.", "sr no", "s no", "serial", "investment details", "remarks"],
    "net_pay": ["net in hand salary", "net salary", "payable salary", "net pay", "net payable", "take home"],
    "incentive_eligible": ["eligible for commission", "incentive eligible", "eligible for incentive"],
    "regime_declared": ["tax regime", "regime"],
}

TARGET_LABELS = {
    "emp_code": "Employee Code", "name": "Employee Name", "designation": "Designation", "department": "Department",
    "employment_type": "Employment Status", "pan": "PAN", "dob": "Date of Birth", "doj": "Date of Joining",
    "dor": "Date of Resignation", "bank_name": "Bank Name", "bank_account": "Bank Account No.", "ifsc": "IFSC",
    "month_days": "Month Days", "paid_days": "Paid Days", "lwp_days": "Leave Without Pay",
    "holiday_days": "Holiday Days", "fixed_gross": "Fixed Gross", "fixed_basic": "Fixed Basic",
    "fixed_hra": "Fixed HRA", "fixed_supplementary": "Fixed Supplementary", "fixed_conveyance": "Fixed Conveyance",
    "fixed_medical": "Fixed Medical", "earned_basic": "Earned Basic", "earned_hra": "Earned HRA",
    "earned_supplementary": "Earned Supplementary", "earned_conveyance": "Earned Conveyance",
    "earned_medical": "Earned Medical", "earned_other_allowance": "Earned Other Allowances",
    "holiday_payment": "Holiday Payment", "incentives": "Incentive Amount", "commission": "Commission",
    "bonus": "Bonus", "subsistence_allowance": "Subsistence Allowance", "overtime": "Overtime",
    "arrears": "Salary Arrears", "other_earnings": "Other Earnings", "perquisites": "Taxable Perquisites",
    "earned_gross": "Earned Gross Salary", "tds_normal": "TDS", "tds_incentive": "TDS on Incentives", "pf": "PF",
    "vpf": "VPF", "esi": "ESI", "lwf": "LWF", "professional_tax": "Professional Tax",
    "advance_recovery": "Advance Recovery", "loan_recovery": "Loan Recovery", "other_deductions": "Other Deductions",
    "total_deductions": "Total Deductions", "net_pay": "Net Salary", "incentive_eligible": "Eligible for Incentive",
    "regime_declared": "Tax Regime", "total_tds": "Total TDS (derived - not imported)",
    "ignore": "(ignore this column)",
}
DERIVED_OR_IGNORED = {"total_tds", "ignore"}
SUMMABLE = {"other_earnings", "other_deductions", "earned_other_allowance", "perquisites"}


def normalise(text: str) -> str:
    text = str(text or "").lower().replace("_", " ")
    text = re.sub(r"[^a-z0-9/ ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _tokens(text: str) -> set:
    return {t for t in normalise(text).replace("/", " ").split() if t}


@dataclass
class Suggestion:
    source: str
    target: str | None
    confidence: float
    reason: str


def memory_key(header: str, group: str | None = None) -> str:
    """Key under which a confirmed mapping is remembered. The group heading is part of the key so that the
    same heading under FIXED SALARY and under EARNED SALARY is remembered separately."""
    g = (group or "").strip()
    return f"{g} | {header}" if g else header


def suggest(header: str, remembered: dict | None = None, group: str | None = None,
            allow_plain_memory: bool = True) -> Suggestion:
    """group: optional group heading above the column (e.g. 'FIXED SALARY' / 'EARNED SALARY').
    allow_plain_memory: use a mapping remembered under the bare heading (older versions, or no group). It is
    switched off for a heading that occurs more than once in the sheet, where a bare entry is ambiguous."""
    if remembered:
        key = memory_key(header, group)
        if key in remembered:
            return Suggestion(header, remembered[key], 1.0, "Previously confirmed for this client")
        if allow_plain_memory and header in remembered:
            return Suggestion(header, remembered[header], 1.0, "Previously confirmed for this client")
    norm = normalise(header)
    if not norm:
        return Suggestion(header, None, 0.0, "Blank heading")
    grp = normalise(group or "")
    best: tuple[float, str | None, str] = (0.0, None, "")
    for target, synonyms in TARGETS.items():
        for syn in synonyms:
            nsyn = normalise(syn)
            if norm == nsyn:
                score, why = 1.0, f"Exact match with payroll term '{syn}'"
            else:
                a, b = _tokens(norm), _tokens(nsyn)
                jac = len(a & b) / len(a | b) if a | b else 0
                ratio = SequenceMatcher(None, norm, nsyn).ratio()
                score = max(jac * 0.95, ratio * 0.9)
                why = f"Similar to '{syn}' (text similarity {score:.0%})"
            if score > best[0]:
                best = (score, target, why)
    score, target, why = best
    # group heading disambiguation: client sheet uses 'Basic' under both FIXED and EARNED SALARY
    if target and target.startswith("earned_") and "fixed" in grp:
        fixed_target = "fixed_" + target[len("earned_"):]
        if fixed_target in TARGETS:
            target, why = fixed_target, why + "; under the 'FIXED SALARY' group"
    if target == "earned_gross" and "fixed" in grp:
        target = "fixed_gross"
    if score < 0.6:
        return Suggestion(header, None, round(score, 2), "No confident match - please map manually")
    return Suggestion(header, target, round(score, 2), why)


def suggest_all(headers: list[str], remembered: dict | None = None, groups: list[str] | None = None) -> list[Suggestion]:
    out = []
    used: set = set()
    groups = groups or [""] * len(headers)
    counts: dict = {}
    for h in headers:
        counts[h] = counts.get(h, 0) + 1
    for h, g in zip(headers, groups):
        s = suggest(h, remembered, g, allow_plain_memory=counts.get(h, 0) < 2)
        if (s.target in used and s.target not in SUMMABLE | DERIVED_OR_IGNORED
                and s.reason.startswith("Previously confirmed")):
            # a remembered target already taken by another column: fall back to the automatic suggestion
            s = suggest(h, None, g)
        if s.target in used and s.confidence < 1.0 and s.target not in SUMMABLE | DERIVED_OR_IGNORED:
            s = Suggestion(h, None, s.confidence, f"'{TARGET_LABELS.get(s.target, s.target)}' already mapped to "
                                                  f"another column")
        if s.target:
            used.add(s.target)
        out.append(s)
    return out
