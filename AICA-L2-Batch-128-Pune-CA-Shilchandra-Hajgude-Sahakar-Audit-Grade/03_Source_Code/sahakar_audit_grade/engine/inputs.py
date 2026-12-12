"""
Financial and structural input schema for the Tier-1 (computed) parameters.

All amounts are in Rupees (full value, not lakhs). Percentages are entered as
percent numbers (13.02 for 13.02%). "CY" = current year (year under audit),
"PY" = previous year (needed for averages and growth).

DATA SEMANTICS (audit rule): a blank / None value means "not provided" and the
dependent parameter stays PENDING. Enter 0 only when the figure is verified nil.
Missing information is never treated as compliance.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional

@dataclass(frozen=True)
class Field:
    key: str
    label: str
    group: str
    unit: str = "INR"          # INR | pct | count | x | date | months
    years: str = "CY"          # "CY" | "CY,PY"
    help: str = ""
    required: bool = True

FIELDS: List[Field] = [
    # ---------------- Regulatory position
    Field("ucb_tier", "RBI tier of the bank (1, 2, 3 or 4)", "Regulatory position", "tier", "CY",
          "Tier 1: unit / salary earners' UCBs and deposits up to Rs 100 cr; Tier 2: Rs 100-1,000 cr; Tier 3: Rs 1,000-10,000 cr; Tier 4: above Rs 10,000 cr (deposits at previous FY end)."),
    Field("deposits_prev_fy", "Total deposits at the end of the previous financial year (for tier determination)", "Regulatory position", "INR", "CY"),
    Field("unit_or_salary_ucb", "Unit UCB or salary earners' UCB? (1 = yes, 0 = no)", "Regulatory position", "flag", "CY",
          "Such banks are Tier 1 irrespective of deposit size.", False),
    Field("under_aid", "Bank under RBI All Inclusive Directions? (1 = yes, 0 = no)", "Regulatory position", "flag", "CY",
          "Banks under AID are excepted from the PCA framework.", False),
    Field("mrl_override_pct", "CAMELSC scoring benchmark override: minimum CRAR % used ONLY for the C1 band (blank = statutory RBI minimum)", "Regulatory position", "pct", "CY",
          "The statutory minimum is always used for the RBI indicators. An override needs a reason AND a regulatory reference below, and is reported on the marksheet.", False),
    Field("mrl_override_reason", "Reason for the override", "Regulatory position", "text", "CY", "Mandatory when an override is entered.", False),
    Field("mrl_override_reference", "Regulatory reference for the override (circular / RBI letter no. and date)", "Regulatory position", "text", "CY", "Mandatory when an override is entered.", False),
    # ---------------- Capital
    Field("crar_pct", "CRAR (%) as per CRAR statement", "Capital", "pct", "CY", "From the bank's capital-adequacy (CRAR) return as on 31 March."),
    Field("tier1_capital", "Tier I capital", "Capital", "INR", "CY,PY"),
    Field("tier2_capital", "Tier II capital", "Capital", "INR", "CY,PY"),
    Field("risk_weighted_assets", "Risk weighted assets", "Capital", "INR", "CY,PY"),
    Field("general_provision_standard_assets", "General provision on standard assets (contingent provision)", "Capital", "INR", "CY"),
    Field("owned_funds", "Owned funds (paid-up share capital + reserves)", "Capital", "INR", "CY,PY"),
    Field("now_erosion", "Erosion in net owned funds (accumulated losses, unprovided deficits, intangible assets)", "Capital", "INR", "CY",
          "Enter 0 only after verifying there is no impairment; blank = not verified."),
    # ---------------- Profit appropriation
    Field("net_profit", "Net profit after tax (negative for loss)", "Profit & appropriation", "INR", "CY,PY"),
    Field("statutory_reserve_transfer", "Transfer to statutory reserve fund (Sec. 66)", "Profit & appropriation", "INR", "CY"),
    Field("other_reserve_transfers", "Transfers to other reserves / funds (building, IFR, dividend equalisation, etc.)", "Profit & appropriation", "INR", "CY"),
    Field("dividend_proposed", "Dividend proposed / paid out of current year profit", "Profit & appropriation", "INR", "CY"),
    # ---------------- Balance sheet
    Field("total_assets", "Total assets (working capital, excluding contra)", "Balance sheet", "INR", "CY,PY"),
    Field("gross_advances", "Gross advances", "Balance sheet", "INR", "CY,PY"),
    Field("investments_total", "Total investments (SLR + non-SLR)", "Balance sheet", "INR", "CY,PY"),
    Field("balances_with_banks", "Cash + balances with banks (current and deposit accounts)", "Balance sheet", "INR", "CY,PY",
          "Earning-asset proxy; include CRR balances and bank FDs."),
    Field("cash_in_hand", "Cash in hand (incl. ATM cash)", "Liquidity", "INR", "CY"),
    Field("bank_current_balances", "Balances with banks in current accounts (incl. CRR)", "Liquidity", "INR", "CY"),
    Field("money_at_call", "Money at call and short notice", "Liquidity", "INR", "CY"),
    Field("interbank_placements_30d", "Inter-bank deposits / placements maturing within 30 days", "Liquidity", "INR", "CY"),
    Field("liquid_securities", "Securities under HFT / AFS with ready market (incl. T-bills)", "Liquidity", "INR", "CY"),
    Field("investments_maturing_30d", "Other investments maturing within 30 days", "Liquidity", "INR", "CY"),
    # ---------------- Deposits & borrowings
    Field("total_deposits", "Total deposits", "Deposits & borrowings", "INR", "CY"),
    Field("non_primary_deposits", "Deposits from co-operative societies, firms, trusts and business entities (non-primary)", "Deposits & borrowings", "INR", "CY",
          "Primary (customer) deposits = total deposits less this figure."),
    Field("current_deposits", "Current deposits", "Deposits & borrowings", "INR", "CY"),
    Field("savings_deposits", "Savings deposits", "Deposits & borrowings", "INR", "CY"),
    Field("time_deposits", "Time / term deposits (fixed, reinvestment, recurring, pigmy, MIS)", "Deposits & borrowings", "INR", "CY"),
    Field("deposits_maturing_30d", "Term deposits maturing within 30 days", "Deposits & borrowings", "INR", "CY"),
    Field("borrowings", "Borrowings (volatile liabilities)", "Deposits & borrowings", "INR", "CY"),
    Field("borrowings_maturing_30d", "Borrowings and dues to banks maturing within 30 days", "Deposits & borrowings", "INR", "CY"),
    Field("money_market_liabilities", "Money-market deposit liabilities (CDs, inter-bank deposits taken, call borrowings)", "Deposits & borrowings", "INR", "CY"),
    # ---------------- NPA
    Field("gross_npa", "Gross NPA", "NPA & provisions", "INR", "CY,PY", "PY figure = NPA at the beginning of the year."),
    Field("npa_provision_held", "Total provisions held against NPAs (BDDR + specific provisions)", "NPA & provisions", "INR", "CY"),
    Field("interest_suspense_oir", "Balance in interest suspense / overdue interest reserve (OIR) on NPAs", "NPA & provisions", "INR", "CY", "RBI net-NPA deduction item; 0 if nil."),
    Field("dicgc_claims_pending", "DICGC / ECGC claims received and held pending adjustment", "NPA & provisions", "INR", "CY", "RBI net-NPA deduction item; 0 if nil."),
    Field("part_payments_suspense", "Part payments received on NPAs and kept in suspense", "NPA & provisions", "INR", "CY", "RBI net-NPA deduction item; 0 if nil."),
    Field("npa_provision_required", "Provision required as per IRAC norms (from the bank's NPA statement / auditor's IRAC working)", "NPA & provisions", "INR", "CY"),
    Field("npa_recovered_during_year", "Recovery + up-gradation of NPAs during the year (incl. interest recovered on NPAs)", "NPA & provisions", "INR", "CY"),
    Field("non_slr_investments", "Non-SLR investments", "NPA & provisions", "INR", "CY"),
    Field("non_performing_investments", "Non-performing investments", "NPA & provisions", "INR", "CY"),
    # ---------------- P&L
    Field("interest_income", "Interest income (loans + investments + bank deposits)", "Profit & loss", "INR", "CY"),
    Field("interest_expense", "Interest expended (deposits + borrowings)", "Profit & loss", "INR", "CY"),
    Field("non_interest_income", "Non-interest income (commission, exchange, locker rent, profit on sale of investments, misc.)", "Profit & loss", "INR", "CY",
          "Exclude all interest income and provision write-backs."),
    Field("operating_expenses", "Operating expenses (salaries, rent, printing, insurance, DICGC, audit fees, other admin) excluding interest, depreciation, provisions and tax", "Profit & loss", "INR", "CY"),
    Field("depreciation", "Depreciation and amortisation", "Profit & loss", "INR", "CY"),
    Field("provisions_and_contingencies", "Provisions and contingencies (BDDR, standard assets, IDR, others)", "Profit & loss", "INR", "CY"),
    Field("tax_expense", "Income tax (current + deferred)", "Profit & loss", "INR", "CY"),
    # ---------------- Governance counts (co-operation)
    Field("directors_total", "Total number of directors on the Board", "Governance", "count", "CY"),
    Field("directors_trained", "Directors who attended recognised training during the year", "Governance", "count", "CY"),
    Field("expert_directors", "Expert / professional directors on the Board", "Governance", "count", "CY"),
    Field("board_meetings_by_month", "Board meetings held per month (Apr..Mar), 12 comma-separated counts", "Governance", "months", "CY",
          "e.g. 1,1,2,1,1,1,0,1,1,1,1,1"),
    Field("board_attendance_pct", "Average attendance at Board meetings (%)", "Governance", "pct", "CY"),
    Field("branches_total", "Number of branches (excluding HO)", "Governance", "count", "CY"),
    Field("branches_computerised", "Branches on core banking / computerised", "Governance", "count", "CY"),
    Field("staff_total", "Total employees and officers", "Governance", "count", "CY"),
    Field("staff_trained", "Employees and officers trained during the year", "Governance", "count", "CY"),
]

FIELD_INDEX: Dict[str, Field] = {f.key: f for f in FIELDS}
GROUPS: List[str] = []
for _f in FIELDS:
    if _f.group not in GROUPS:
        GROUPS.append(_f.group)

def empty_inputs() -> Dict[str, dict]:
    """Return {key: {"CY": None, "PY": None}} skeleton."""
    out = {}
    for f in FIELDS:
        out[f.key] = {"CY": None}
        if "PY" in f.years:
            out[f.key]["PY"] = None
    return out

def validate(inputs: Dict[str, dict]) -> List[str]:
    """Return list of human-readable problems (missing required fields, type / range errors, override without reason)."""
    problems = []
    from .validation import normalise_inputs
    _, type_errors = normalise_inputs(inputs)
    problems.extend(e["message"] for e in type_errors)
    for f in FIELDS:
        if not f.required:
            continue
        for y in f.years.split(","):
            v = (inputs.get(f.key) or {}).get(y)
            if v is None or v == "":
                problems.append(f"Missing: {f.label} [{y}]")
    ov = (inputs.get("mrl_override_pct") or {}).get("CY")
    if ov not in (None, ""):
        if not str((inputs.get("mrl_override_reason") or {}).get("CY") or "").strip():
            problems.append("MRL override entered without a reason")
        if not str((inputs.get("mrl_override_reference") or {}).get("CY") or "").strip():
            problems.append("MRL override entered without a regulatory reference")
    return list(dict.fromkeys(problems))

ZERO_CONFIRM_FIELDS = ("now_erosion", "tier2_capital", "non_performing_investments", "interest_suspense_oir", "dicgc_claims_pending",
                       "part_payments_suspense", "borrowings", "non_primary_deposits", "money_market_liabilities", "money_at_call",
                       "investments_maturing_30d", "borrowings_maturing_30d", "general_provision_standard_assets", "other_reserve_transfers", "dividend_proposed")

def zero_confirmations(inputs: Dict[str, dict]) -> List[str]:
    """Fields entered as exactly 0 - listed so the auditor confirms each is a verified nil, not a placeholder."""
    out = []
    for k in ZERO_CONFIRM_FIELDS:
        v = (inputs.get(k) or {}).get("CY")
        if isinstance(v, (int, float)) and v == 0:
            out.append(FIELD_INDEX[k].label)
    return out

def get(inputs: Dict[str, dict], key: str, year: str = "CY", default: Optional[float] = None) -> Optional[float]:
    v = (inputs.get(key) or {}).get(year, default)
    if v in ("", None):
        return default
    return v
