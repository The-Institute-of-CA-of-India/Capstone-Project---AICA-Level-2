"""Field catalogue shared by the database layer, the UI grids, import/export and reports.

Each payroll field has: key, label (client terminology), group, editable-by-client flag.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.payroll_engine import FIXED_COMPONENTS, ADDITIONAL_EARNINGS, DEDUCTIONS


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    group: str
    money: bool = True
    editable: bool = True
    tooltip: str = ""


ATTENDANCE_FIELDS = [
    Field("month_days", "Month Days", "attendance", money=False, editable=False,
          tooltip="Calendar days in the payroll month"),
    Field("paid_days", "Paid Days", "attendance", money=False,
          tooltip="Days for which salary is payable (proration basis)"),
    Field("lwp_days", "Leave Without Pay", "attendance", money=False,
          tooltip="Unpaid leave days (for information - proration uses Paid Days)"),
    Field("holiday_days", "Holiday Days", "attendance", money=False),
]

FIXED_FIELDS = [
    Field("fixed_basic", "Fixed Basic", "fixed", tooltip="Monthly fixed basic salary"),
    Field("fixed_hra", "Fixed HRA", "fixed"),
    Field("fixed_supplementary", "Fixed Supplementary", "fixed"),
    Field("fixed_conveyance", "Fixed Conveyance", "fixed"),
    Field("fixed_medical", "Fixed Medical", "fixed"),
    Field("fixed_other_allowance", "Fixed Other Allow.", "fixed"),
]

EARNED_FIELDS = [
    Field("earned_basic", "Basic", "earned", editable=False),
    Field("earned_hra", "HRA", "earned", editable=False),
    Field("earned_supplementary", "Supplementary allowance", "earned", editable=False),
    Field("earned_conveyance", "Conveyance", "earned", editable=False),
    Field("earned_medical", "Medical Allowance", "earned", editable=False),
    Field("earned_other_allowance", "Other Allowances", "earned", editable=False),
]

ADDITIONAL_FIELDS = [
    Field("holiday_payment", "Holiday Payment", "additional"),
    Field("subsistence_allowance", "Subsistence Allowance", "additional"),
    Field("incentives", "Incentives", "additional", tooltip="Taxable incentive - TDS is computed by the CA"),
    Field("commission", "Commission", "additional"),
    Field("bonus", "Bonus", "additional"),
    Field("arrears", "Salary Arrears", "additional"),
    Field("overtime", "Overtime", "additional"),
    Field("other_earnings", "Other Earnings", "additional"),
    Field("perquisites", "Taxable Perquisites", "additional",
          tooltip="Non-cash taxable perquisites (included in taxable salary, not in net pay)"),
    Field("employer_nps", "Employer NPS", "additional",
          tooltip="Employer NPS contribution (taxable; deductible u/s 80CCD(2) within limits)"),
]

DEDUCTION_FIELDS = [
    Field("pf", "PF", "deduction"),
    Field("vpf", "VPF", "deduction"),
    Field("esi", "ESI", "deduction"),
    Field("lwf", "LWF", "deduction"),
    Field("professional_tax", "Professional Tax", "deduction"),
    Field("advance_recovery", "Advance", "deduction"),
    Field("loan_recovery", "Loan Recovery", "deduction"),
    Field("other_deductions", "Other Deductions", "deduction"),
]

TDS_FIELDS = [
    Field("tds_normal", "TDS", "tds", editable=False),
    Field("tds_incentive", "TDS on Incentives", "tds", editable=False),
]

TOTAL_FIELDS = [
    Field("earned_gross", "Earned Gross Salary", "total", editable=False),
    Field("total_deductions", "Total Deduction", "total", editable=False),
    Field("net_pay", "Net in hand Salary", "total", editable=False),
]

ALL_MONTHLY_FIELDS = (ATTENDANCE_FIELDS + FIXED_FIELDS + EARNED_FIELDS + ADDITIONAL_FIELDS + DEDUCTION_FIELDS
                      + TDS_FIELDS + TOTAL_FIELDS)
MONTHLY_KEYS = [f.key for f in ALL_MONTHLY_FIELDS]
MONEY_KEYS = [f.key for f in ALL_MONTHLY_FIELDS if f.money]
FIELD_BY_KEY = {f.key: f for f in ALL_MONTHLY_FIELDS}

EMPLOYEE_FIELDS = ["emp_code", "name", "designation", "department", "employment_type", "status", "pan", "dob",
                   "doj", "dor", "residential_status", "bank_name", "bank_account", "ifsc",
                   "incentive_eligible", "regime_declared"]

STRUCTURE_KEYS = ["fixed_gross", "basic", "hra", "supplementary", "conveyance", "medical", "other_allowance",
                  "pf_monthly", "pt_monthly", "employer_nps"]

assert [f"fixed_{c}" for c in FIXED_COMPONENTS] == [f.key for f in FIXED_FIELDS]
assert set(ADDITIONAL_EARNINGS) <= {f.key for f in ADDITIONAL_FIELDS}
assert set(DEDUCTIONS) == {f.key for f in DEDUCTION_FIELDS}

RUN_STATUS_LABELS = {
    "draft": "Draft", "validated": "Validated", "submitted": "Submitted to CA", "imported": "Received by CA",
    "under_review": "Under CA review", "approved": "Approved & locked", "reopened": "Reopened",
    "superseded": "Superseded", "historical": "Historical (imported)", "approved_received": "Approved (from CA)",
}
APPROVED_STATUSES = ("approved", "historical")
