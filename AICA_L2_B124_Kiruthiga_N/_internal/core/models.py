"""Typed data models for CA TaxMate inputs and outputs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional

from core.tax_rules import TAX_YEAR_2026_27


@dataclass
class TaxpayerProfile:
    name: str = "Aarav Sharma"
    category: str = "Individual"  # "Individual" or "HUF"
    pan: str = "ABCPS1234K"
    dob: Optional[date] = field(default_factory=lambda: date(1990, 6, 15))
    residential_status: str = "Resident"  # "Resident", "RNOR", "Non-Resident"
    tax_period: str = TAX_YEAR_2026_27
    has_business_income: bool = False
    is_govt_employee: bool = False
    is_audit_case: bool = False
    return_due_date: Optional[date] = None
    expected_filing_date: Optional[date] = None


@dataclass
class SalaryInput:
    basic_salary: float = 0.0
    da_forming_part: float = 0.0
    da_not_forming_part: float = 0.0
    hra_received: float = 0.0
    rent_paid: float = 0.0
    is_metro_city: bool = True
    special_allowance: float = 0.0
    bonus_commission: float = 0.0
    other_taxable_allowances: float = 0.0
    perquisites: float = 0.0
    gratuity_received: float = 0.0
    gratuity_exempt: float = 0.0
    leave_encashment_received: float = 0.0
    leave_encashment_exempt: float = 0.0
    pension: float = 0.0
    other_salary_income: float = 0.0
    other_old_regime_exemptions: float = 0.0
    professional_tax: float = 0.0


@dataclass
class HousePropertyItem:
    label: str = "Property 1"
    property_type: str = "Self-Occupied"  # "Self-Occupied", "Let-Out", "Deemed Let-Out"
    annual_rental_income: float = 0.0
    expected_rent: float = 0.0
    municipal_taxes_paid: float = 0.0
    housing_loan_interest: float = 0.0
    ownership_pct: float = 100.0
    sop_interest_cap_30k: bool = False  # True if loan for repair/pre-01.04.1999


@dataclass
class BusinessInput:
    mode: str = "Detailed"  # "Detailed", "Direct", "Presumptive"
    net_profit_pl: float = 0.0
    depreciation_book: float = 0.0
    depreciation_it_act: float = 0.0
    disallowable_expenses: float = 0.0
    allowable_deductions: float = 0.0
    other_business_income: float = 0.0
    direct_final_income: float = 0.0
    # Presumptive (Sec 44AD / 44ADA of 1961 Act; Sec 58 of 2025 Act)
    is_presumptive: bool = False
    presumptive_type: str = "44AD - Business"  # "44AD - Business" or "44ADA - Profession"
    gross_receipts_digital: float = 0.0
    gross_receipts_cash: float = 0.0
    declared_profit_override: float = 0.0  # Optional higher than minimum %


@dataclass
class CapitalAssetItem:
    label: str = "Asset 1"
    asset_category: str = "Land & Building"
    # Options: "Listed Equity / Equity MF", "Land & Building", "Gold & Jewellery", "Debt Mutual Fund", "Other Capital Asset"
    purchase_date: date = field(default_factory=lambda: date(2021, 5, 10))
    sale_date: date = field(default_factory=lambda: date(2026, 9, 20))
    purchase_cost: float = 0.0
    sale_consideration: float = 0.0
    transfer_expenses: float = 0.0
    cost_of_improvement: float = 0.0
    improvement_date: Optional[date] = None
    exemption_claimed: float = 0.0  # e.g., Sec 54 / 54EC / 54F


@dataclass
class CapitalGainsInput:
    # Direct summary equity inputs (easy entry)
    equity_stcg_111a_direct: float = 0.0
    equity_ltcg_112a_direct: float = 0.0
    # Detailed asset-by-asset entries
    assets: List[CapitalAssetItem] = field(default_factory=list)
    # Brought-forward capital losses (optional)
    bf_stcl: float = 0.0
    bf_ltcl: float = 0.0


@dataclass
class OtherSourcesInput:
    savings_bank_interest: float = 0.0
    fd_interest: float = 0.0
    dividend_income: float = 0.0
    family_pension: float = 0.0
    other_interest: float = 0.0
    other_taxable_income: float = 0.0


@dataclass
class DeductionsInput:
    sec_80c: float = 0.0
    sec_80d_self_family: float = 0.0
    sec_80d_parents: float = 0.0
    parents_senior: bool = False
    sec_80ccd_1b: float = 0.0
    sec_80ccd_2: float = 0.0  # Employer NPS contribution
    sec_80e: float = 0.0
    sec_80g_amount: float = 0.0
    sec_80g_rate: int = 50  # 50 or 100
    sec_80g_qualifying_capped: bool = True  # Apply 10% of adjusted GTI cap
    sec_80tta_ttb_auto: bool = True  # Auto-compute from savings/FD interest
    sec_80tta_manual: float = 0.0
    sec_80ttb_manual: float = 0.0
    other_deductions: float = 0.0
    other_deductions_label: str = "80DD / 80DDB / 80U"


@dataclass
class TaxPaymentItem:
    payment_date: date = field(default_factory=lambda: date(2026, 6, 15))
    amount: float = 0.0
    payment_type: str = "Advance Tax"  # "Advance Tax" or "Self-Assessment Tax"
    challan_note: str = ""


@dataclass
class TaxCreditsInput:
    tds: float = 0.0
    tcs: float = 0.0
    payments: List[TaxPaymentItem] = field(default_factory=list)


@dataclass
class TaxCase:
    profile: TaxpayerProfile = field(default_factory=TaxpayerProfile)
    salary: SalaryInput = field(default_factory=SalaryInput)
    properties: List[HousePropertyItem] = field(default_factory=list)
    business: BusinessInput = field(default_factory=BusinessInput)
    capital_gains: CapitalGainsInput = field(default_factory=CapitalGainsInput)
    other_sources: OtherSourcesInput = field(default_factory=OtherSourcesInput)
    deductions: DeductionsInput = field(default_factory=DeductionsInput)
    credits: TaxCreditsInput = field(default_factory=TaxCreditsInput)
