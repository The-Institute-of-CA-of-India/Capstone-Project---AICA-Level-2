"""Statutory tax rules, slab tables, CII index, and 1961 vs 2025 Act section mapping."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Tuple


# Supported tax periods
TAX_YEAR_2026_27 = "Tax Year 2026-27"
FY_2025_26 = "FY 2025-26"

SUPPORTED_TAX_PERIODS = [TAX_YEAR_2026_27, FY_2025_26]

# Cost Inflation Index (CBDT notified series, Base Year 2001-02 = 100)
# FY 2025-26 = 376 (Notification No. 70/2025)
# FY 2026-27 = 384 (Notification No. 85/2026 dated 15 July 2026, u/s 72(8)(a) IT Act, 2025)
CII_TABLE: Dict[str, int] = {
    "2001-02": 100,
    "2002-03": 105,
    "2003-04": 109,
    "2004-05": 113,
    "2005-06": 117,
    "2006-07": 122,
    "2007-08": 129,
    "2008-09": 137,
    "2009-10": 148,
    "2010-11": 167,
    "2011-12": 184,
    "2012-13": 200,
    "2013-14": 220,
    "2014-15": 240,
    "2015-16": 254,
    "2016-17": 264,
    "2017-18": 272,
    "2018-19": 280,
    "2019-20": 289,
    "2020-21": 301,
    "2021-22": 317,
    "2022-23": 331,
    "2023-24": 348,
    "2024-25": 363,
    "2025-26": 376,
    "2026-27": 384,
}

# Cut-off date from Finance (No. 2) Act, 2024 for real estate grandfathering & CG rationalization
CG_REFORM_DATE = date(2024, 7, 23)
DEBT_MF_50AA_DATE = date(2023, 4, 1)


@dataclass(frozen=True)
class SectionMapping:
    topic: str
    act_1961: str
    act_2025: str
    verified: bool = True
    notes: str = ""


# Verified section mappings between Income-tax Act, 1961 and Income-tax Act, 2025
SECTION_MAP: Dict[str, SectionMapping] = {
    "new_regime": SectionMapping(
        "New / Default Tax Regime",
        "Sec. 115BAC",
        "Sec. 202",
        True,
        "Default regime with 7 progressive slabs (0% to 30%).",
    ),
    "standard_deduction": SectionMapping(
        "Standard Deduction (Salary)",
        "Sec. 16(ia)",
        "Sec. 19",
        True,
        "₹75,000 under New Regime; ₹50,000 under Old Regime.",
    ),
    "professional_tax": SectionMapping(
        "Professional Tax Deduction",
        "Sec. 16(iii)",
        "Sec. 19",
        True,
        "Allowed only under Old Regime (capped at ₹2,500/year).",
    ),
    "hra": SectionMapping(
        "House Rent Allowance (HRA)",
        "Sec. 10(13A) r.w. Rule 2A",
        "Sec. 11 r.w. Schedule III (Sl. No. 11)",
        True,
        "Exempt only under Old Regime.",
    ),
    "hp_annual_value": SectionMapping(
        "Annual Value of House Property",
        "Sec. 23",
        "Sec. 21",
        True,
        "Up to 2 self-occupied properties may have Nil annual value.",
    ),
    "hp_deductions": SectionMapping(
        "House Property Deductions (30% & Interest)",
        "Sec. 24(a) & 24(b)",
        "Sec. 22(1)(a) & 22(1)(b)/22(2)",
        True,
        "30% standard deduction on NAV; SOP interest max ₹2,00,000 (Old Regime only).",
    ),
    "presumptive": SectionMapping(
        "Presumptive Taxation (Business / Profession)",
        "Sec. 44AD / 44ADA",
        "Sec. 58",
        True,
        "Unified presumptive framework; single 15 March advance tax instalment.",
    ),
    "stcg_equity": SectionMapping(
        "STCG on Listed Equity / Equity MF (STT paid)",
        "Sec. 111A",
        "Sec. 196",
        True,
        "Special rate: 20%. Not eligible for Sec. 87A / 156 rebate.",
    ),
    "ltcg_other": SectionMapping(
        "LTCG on Other Capital Assets (Property, Gold, etc.)",
        "Sec. 112",
        "Sec. 197",
        True,
        "12.5% without indexation (20% with indexation option for pre-23 Jul 2024 property by Res. Ind/HUF).",
    ),
    "ltcg_equity": SectionMapping(
        "LTCG on Listed Equity / Equity MF (STT paid)",
        "Sec. 112A",
        "Sec. 198",
        True,
        "12.5% on gains exceeding ₹1,25,000 per year. No rebate.",
    ),
    "debt_mf_50aa": SectionMapping(
        "Specified Mutual Funds (Debt MF)",
        "Sec. 50AA",
        "Sec. 76 (Verify exact sub-ref)",
        False,
        "Acquired on/after 1 Apr 2023 taxed as STCG at normal slab rates. Verify exact 2025 Act rule ref.",
    ),
    "cii": SectionMapping(
        "Cost Inflation Index (CII)",
        "Sec. 48 (Explanation v)",
        "Sec. 72(8)(a)",
        True,
        "CII FY 2025-26 = 376; Tax Year 2026-27 = 384.",
    ),
    "family_pension": SectionMapping(
        "Family Pension Deduction",
        "Sec. 57(iia)",
        "Sec. 93(1)(d)",
        True,
        "1/3rd or ₹15,000 (Old) / ₹25,000 (New).",
    ),
    "setoff_intra": SectionMapping(
        "Intra-Head Set-Off of Losses",
        "Sec. 70",
        "Sec. 108",
        True,
        "LTCL only against LTCG; STCL against STCG/LTCG.",
    ),
    "setoff_inter": SectionMapping(
        "Inter-Head Set-Off of Losses",
        "Sec. 71",
        "Sec. 109",
        True,
        "House property loss cap ₹2,00,000 (Old only; disallowed under New).",
    ),
    "cf_hp_loss": SectionMapping(
        "Carry Forward of House Property Loss",
        "Sec. 71B",
        "Sec. 110",
        True,
        "Up to 8 succeeding tax years against future house property income.",
    ),
    "cf_cap_loss": SectionMapping(
        "Carry Forward of Capital Loss",
        "Sec. 74",
        "Sec. 111",
        True,
        "Up to 8 succeeding tax years (timely return required).",
    ),
    "80C": SectionMapping(
        "80C Investments (PPF, ELSS, LIC, EPF, etc.)",
        "Sec. 80C",
        "Sec. 123",
        True,
        "Max ₹1,50,000. Old Regime only.",
    ),
    "80D": SectionMapping(
        "80D Health Insurance Premium",
        "Sec. 80D",
        "Sec. 126",
        True,
        "Self/family + parents caps depend on age. Old Regime only.",
    ),
    "80CCD1B": SectionMapping(
        "80CCD(1B) Additional NPS Contribution",
        "Sec. 80CCD(1B)",
        "Sec. 124(1B)",
        True,
        "Max ₹50,000. Old Regime only.",
    ),
    "80CCD2": SectionMapping(
        "80CCD(2) Employer NPS Contribution",
        "Sec. 80CCD(2)",
        "Sec. 124(2)",
        True,
        "Allowed in BOTH regimes: up to 14% of salary in New Regime; 10% (14% govt) in Old Regime.",
    ),
    "80E": SectionMapping(
        "80E Higher Education Loan Interest",
        "Sec. 80E",
        "Sec. 129",
        True,
        "No upper cap; allowed for 8 years. Old Regime only.",
    ),
    "80G": SectionMapping(
        "80G Charitable Donations",
        "Sec. 80G",
        "Sec. 133",
        True,
        "50% or 100% subject to qualifying limit where applicable. Old Regime only.",
    ),
    "80TTA": SectionMapping(
        "80TTA Savings Bank Interest (Non-Senior)",
        "Sec. 80TTA",
        "Sec. 153",
        True,
        "Max ₹10,000 for individuals below 60 / HUF. Old Regime only.",
    ),
    "80TTB": SectionMapping(
        "80TTB Deposit Interest (Senior Citizen)",
        "Sec. 80TTB",
        "Sec. 153",
        True,
        "Max ₹50,000 for resident senior citizens (60+). Old Regime only.",
    ),
    "80U_other": SectionMapping(
        "Other Chapter VI-A Deductions (80DD/80DDB/80U/etc.)",
        "Sec. 80DD / 80DDB / 80U",
        "Sec. 127 / 128 / 154",
        True,
        "Old Regime only; verify specific conditions.",
    ),
    "rebate": SectionMapping(
        "Tax Rebate for Resident Individuals",
        "Sec. 87A",
        "Sec. 156",
        True,
        "New Regime: ₹60,000 up to ₹12L (+ marginal relief). Old Regime: ₹12,500 up to ₹5L. Excluded on 111A/112A.",
    ),
    "rounding": SectionMapping(
        "Rounding of Income & Tax",
        "Sec. 288A / 288B",
        "Sec. 533 / Rounding rules",
        False,
        "Rounded to nearest multiple of ₹10. Verify exact 2025 Act section ref.",
    ),
    "234A": SectionMapping(
        "Interest for Delay in Filing Return",
        "Sec. 234A",
        "Sec. 423",
        True,
        "1% per month or part of a month on unpaid tax from day after due date.",
    ),
    "234B": SectionMapping(
        "Interest for Default in Advance Tax",
        "Sec. 234B",
        "Sec. 424",
        True,
        "1% per month or part of a month if advance tax paid < 90% of assessed tax.",
    ),
    "234C": SectionMapping(
        "Interest for Deferment of Advance Tax",
        "Sec. 234C",
        "Sec. 425",
        True,
        "1% per month (3 mo for Jun/Sep/Dec; 1 mo for Mar) on instalment shortfall.",
    ),
    "234F": SectionMapping(
        "Fee for Default in Furnishing Return (Late Filing Fee)",
        "Sec. 234F",
        "Sec. 428",
        True,
        "Rs. 1,000 if total income <= Rs. 5,00,000; Rs. 5,000 otherwise (Nil if below basic exemption limit, subject to mandatory filing rules).",
    ),
}


def get_period_metadata(tax_period: str) -> dict:
    """Return legislative metadata strictly mapped from selected tax period."""
    if tax_period == TAX_YEAR_2026_27:
        return {
            "tax_period": TAX_YEAR_2026_27,
            "fy_label": "2026-27",
            "ay_label": "N/A (Unified Tax Year concept)",
            "legislation": "Income-tax Act, 2025 (read with Finance Act, 2026)",
            "act_short": "2025 Act",
            "is_2025_act": True,
            "period_start": date(2026, 4, 1),
            "period_end": date(2027, 3, 31),
            "age_as_on": date(2027, 3, 31),
            "default_due_date_non_audit": date(2027, 7, 31),
            "default_due_date_audit": date(2027, 10, 31),
            "instalment_dates": [
                ("Q1 – 15 June", date(2026, 6, 15), 0.15, 0.12, 3),
                ("Q2 – 15 September", date(2026, 9, 15), 0.45, 0.36, 3),
                ("Q3 – 15 December", date(2026, 12, 15), 0.75, 0.75, 3),
                ("Q4 – 15 March", date(2027, 3, 15), 1.00, 1.00, 1),
            ],
            "presumptive_instalment": ("Full – 15 March", date(2027, 3, 15), 1.00, 1.00, 1),
            "interest_start_date": date(2027, 4, 1),
            "cii_transfer_year": "2026-27",
            "cii_transfer_value": CII_TABLE["2026-27"],
            "sec_234a_label": "Sec. 423 (2025 Act) / Sec. 234A (1961 Act)",
            "sec_234b_label": "Sec. 424 (2025 Act) / Sec. 234B (1961 Act)",
            "sec_234c_label": "Sec. 425 (2025 Act) / Sec. 234C (1961 Act)",
            "sec_234f_label": "Sec. 428 (2025 Act) / Sec. 234F (1961 Act)",
        }
    return {
        "tax_period": FY_2025_26,
        "fy_label": "2025-26",
        "ay_label": "AY 2026-27",
        "legislation": "Income-tax Act, 1961 (read with Finance Act, 2025)",
        "act_short": "1961 Act",
        "is_2025_act": False,
        "period_start": date(2025, 4, 1),
        "period_end": date(2026, 3, 31),
        "age_as_on": date(2026, 3, 31),
        "default_due_date_non_audit": date(2026, 7, 31),
        "default_due_date_audit": date(2026, 10, 31),
        "instalment_dates": [
            ("Q1 – 15 June", date(2025, 6, 15), 0.15, 0.12, 3),
            ("Q2 – 15 September", date(2025, 9, 15), 0.45, 0.36, 3),
            ("Q3 – 15 December", date(2025, 12, 15), 0.75, 0.75, 3),
            ("Q4 – 15 March", date(2026, 3, 15), 1.00, 1.00, 1),
        ],
        "presumptive_instalment": ("Full – 15 March", date(2026, 3, 15), 1.00, 1.00, 1),
        "interest_start_date": date(2026, 4, 1),
        "cii_transfer_year": "2025-26",
        "cii_transfer_value": CII_TABLE["2025-26"],
        "sec_234a_label": "Sec. 234A (1961 Act)",
        "sec_234b_label": "Sec. 234B (1961 Act)",
        "sec_234c_label": "Sec. 234C (1961 Act)",
        "sec_234f_label": "Sec. 234F (1961 Act)",
    }


def cite(key: str, tax_period: str) -> str:
    """Return formatted statutory citation for the selected tax period."""
    m = SECTION_MAP[key]
    if tax_period == TAX_YEAR_2026_27:
        flag = "" if m.verified else " [Verify Ref]"
        return f"{m.act_2025} (1961 Act: {m.act_1961}){flag}"
    return f"{m.act_1961} (2025 Act: {m.act_2025})"


# Tax Slabs: List of (upper_limit_inclusive_or_None, rate)
NEW_REGIME_SLABS: List[Tuple[float | None, float]] = [
    (400_000, 0.00),
    (800_000, 0.05),
    (1_200_000, 0.10),
    (1_600_000, 0.15),
    (2_000_000, 0.20),
    (2_400_000, 0.25),
    (None, 0.30),
]


def get_old_regime_slabs(age: int, category: str, residential_status: str) -> Tuple[List[Tuple[float | None, float]], float]:
    """Return Old Regime slabs and basic exemption limit based on age, category, and residency."""
    is_res_ind = category == "Individual" and residential_status == "Resident"
    if is_res_ind and age >= 80:
        return [(500_000, 0.00), (1_000_000, 0.20), (None, 0.30)], 500_000.0
    if is_res_ind and age >= 60:
        return [(300_000, 0.00), (500_000, 0.05), (1_000_000, 0.20), (None, 0.30)], 300_000.0
    return [(250_000, 0.00), (500_000, 0.05), (1_000_000, 0.20), (None, 0.30)], 250_000.0


# Statutory limits
STD_DEDUCTION_NEW = 75_000.0
STD_DEDUCTION_OLD = 50_000.0
MAX_PROF_TAX_OLD = 2_500.0
MAX_SOP_COUNT = 2
MAX_SOP_INTEREST_OLD = 200_000.0
MAX_HP_INTER_HEAD_LOSS_OLD = 200_000.0
FAMILY_PENSION_CAP_OLD = 15_000.0
FAMILY_PENSION_CAP_NEW = 25_000.0
LTCG_112A_EXEMPTION = 125_000.0
RATE_STCG_111A = 0.20
RATE_LTCG_112A = 0.125
RATE_LTCG_112_NO_INDEX = 0.125
RATE_LTCG_112_WITH_INDEX = 0.20
CESS_RATE = 0.04

# Rebate limits
REBATE_NEW_THRESHOLD = 1_200_000.0
REBATE_NEW_MAX = 60_000.0
REBATE_OLD_THRESHOLD = 500_000.0
REBATE_OLD_MAX = 12_500.0

# Surcharge tiers: (threshold, rate)
SURCHARGE_OLD_TIERS = [
    (5_000_000, 0.10),
    (10_000_000, 0.15),
    (20_000_000, 0.25),
    (50_000_000, 0.37),
]
SURCHARGE_NEW_TIERS = [
    (5_000_000, 0.10),
    (10_000_000, 0.15),
    (20_000_000, 0.25),
]
MAX_SURCHARGE_SPECIAL_RATE = 0.15  # 111A, 112A, 112, and Dividend income

ADVANCE_TAX_THRESHOLD = 10_000.0
INTEREST_RATE_MONTHLY = 0.01  # 1% per month or part of a month
