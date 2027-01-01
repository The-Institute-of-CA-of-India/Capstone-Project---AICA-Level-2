"""Realistic sample capstone cases covering all five heads, both regimes, and interest scenarios."""

from __future__ import annotations

from datetime import date

from core.models import (
    BusinessInput,
    CapitalAssetItem,
    CapitalGainsInput,
    DeductionsInput,
    HousePropertyItem,
    OtherSourcesInput,
    SalaryInput,
    TaxCase,
    TaxCreditsInput,
    TaxPaymentItem,
    TaxpayerProfile,
)
from core.tax_rules import FY_2025_26, TAX_YEAR_2026_27


def get_sample_case_names() -> list[str]:
    return [
        "1. Blank / Start Fresh",
        "2. Comprehensive 5-Head Taxpayer (TY 2026-27 | IT Act 2025)",
        "3. Salaried Mid-Income – Old vs New Benefit (TY 2026-27)",
        "4. Presumptive Consultant u/s 44ADA / Sec. 58 (FY 2025-26)",
        "5. Senior Citizen – Exempt from Advance Tax (TY 2026-27)",
        "6. High-Net-Worth – Surcharge & Capital Gains (TY 2026-27)",
    ]


def load_sample_case(choice: str) -> TaxCase:
    if choice.startswith("2."):
        return TaxCase(
            profile=TaxpayerProfile(
                name="Rohan Mehta",
                category="Individual",
                pan="ABCPM4821D",
                dob=date(1988, 9, 12),
                residential_status="Resident",
                tax_period=TAX_YEAR_2026_27,
                has_business_income=True,
                is_govt_employee=False,
                is_audit_case=False,
                return_due_date=date(2027, 7, 31),
                expected_filing_date=date(2027, 9, 15),
            ),
            salary=SalaryInput(
                basic_salary=1_200_000,
                da_forming_part=120_000,
                hra_received=480_000,
                rent_paid=420_000,
                is_metro_city=True,
                special_allowance=450_000,
                bonus_commission=200_000,
                perquisites=50_000,
                professional_tax=2_400,
            ),
            properties=[
                HousePropertyItem(
                    label="Residential Flat – Mumbai (SOP)",
                    property_type="Self-Occupied",
                    housing_loan_interest=220_000,
                    ownership_pct=100.0,
                ),
                HousePropertyItem(
                    label="Rental Apartment – Pune (Let-Out)",
                    property_type="Let-Out",
                    annual_rental_income=300_000,
                    expected_rent=280_000,
                    municipal_taxes_paid=18_000,
                    housing_loan_interest=110_000,
                    ownership_pct=100.0,
                ),
            ],
            business=BusinessInput(
                mode="Detailed",
                net_profit_pl=420_000,
                depreciation_book=45_000,
                depreciation_it_act=60_000,
                disallowable_expenses=35_000,
                allowable_deductions=10_000,
                other_business_income=20_000,
            ),
            capital_gains=CapitalGainsInput(
                equity_stcg_111a_direct=85_000,
                equity_ltcg_112a_direct=240_000,
                assets=[
                    CapitalAssetItem(
                        label="Plot – Nagpur (Acquired 2018)",
                        asset_category="Land & Building",
                        purchase_date=date(2018, 6, 10),
                        sale_date=date(2026, 10, 15),
                        purchase_cost=1_400_000,
                        sale_consideration=2_600_000,
                        transfer_expenses=50_000,
                        cost_of_improvement=150_000,
                        improvement_date=date(2021, 8, 1),
                        exemption_claimed=0.0,
                    )
                ],
            ),
            other_sources=OtherSourcesInput(
                savings_bank_interest=18_500,
                fd_interest=64_000,
                dividend_income=28_000,
                family_pension=0.0,
                other_interest=12_000,
            ),
            deductions=DeductionsInput(
                sec_80c=150_000,
                sec_80d_self_family=25_000,
                sec_80d_parents=45_000,
                parents_senior=True,
                sec_80ccd_1b=50_000,
                sec_80ccd_2=96_000,
                sec_80e=40_000,
                sec_80g_amount=20_000,
                sec_80g_rate=50,
                sec_80tta_ttb_auto=True,
            ),
            credits=TaxCreditsInput(
                tds=340_000,
                tcs=10_000,
                payments=[
                    TaxPaymentItem(date(2026, 6, 14), 45_000, "Advance Tax", "BSR 001 / Q1"),
                    TaxPaymentItem(date(2026, 9, 15), 95_000, "Advance Tax", "BSR 001 / Q2"),
                    TaxPaymentItem(date(2026, 12, 18), 80_000, "Advance Tax", "Delayed Q3"),
                    TaxPaymentItem(date(2027, 3, 14), 90_000, "Advance Tax", "Q4"),
                ],
            ),
        )

    if choice.startswith("3."):
        return TaxCase(
            profile=TaxpayerProfile(
                name="Ananya Iyer",
                category="Individual",
                pan="BGFPI7319R",
                dob=date(1994, 3, 25),
                residential_status="Resident",
                tax_period=TAX_YEAR_2026_27,
                has_business_income=False,
                return_due_date=date(2027, 7, 31),
                expected_filing_date=date(2027, 7, 25),
            ),
            salary=SalaryInput(
                basic_salary=900_000,
                hra_received=360_000,
                rent_paid=360_000,
                is_metro_city=True,
                special_allowance=490_000,
                bonus_commission=100_000,
                professional_tax=2_500,
            ),
            properties=[
                HousePropertyItem(
                    label="Home – Bengaluru (SOP)",
                    property_type="Self-Occupied",
                    housing_loan_interest=190_000,
                )
            ],
            other_sources=OtherSourcesInput(savings_bank_interest=14_000, fd_interest=22_000),
            deductions=DeductionsInput(
                sec_80c=150_000,
                sec_80d_self_family=25_000,
                sec_80d_parents=50_000,
                parents_senior=True,
                sec_80ccd_1b=50_000,
                sec_80ccd_2=90_000,
                sec_80tta_ttb_auto=True,
            ),
            credits=TaxCreditsInput(tds=95_000, tcs=0.0, payments=[]),
        )

    if choice.startswith("4."):
        return TaxCase(
            profile=TaxpayerProfile(
                name="CA Vikram Deshmukh",
                category="Individual",
                pan="ACMPD5562B",
                dob=date(1985, 11, 5),
                residential_status="Resident",
                tax_period=FY_2025_26,
                has_business_income=True,
                return_due_date=date(2026, 7, 31),
                expected_filing_date=date(2026, 8, 20),
            ),
            business=BusinessInput(
                mode="Presumptive",
                is_presumptive=True,
                presumptive_type="44ADA - Profession",
                gross_receipts_digital=5_200_000,
                gross_receipts_cash=200_000,
                declared_profit_override=2_700_000,
            ),
            other_sources=OtherSourcesInput(fd_interest=95_000, savings_bank_interest=18_000),
            deductions=DeductionsInput(sec_80c=150_000, sec_80d_self_family=25_000, sec_80tta_ttb_auto=True),
            credits=TaxCreditsInput(
                tds=210_000,
                tcs=0.0,
                payments=[TaxPaymentItem(date(2026, 3, 15), 140_000, "Advance Tax", "Single 44ADA instalment")],
            ),
        )

    if choice.startswith("5."):
        return TaxCase(
            profile=TaxpayerProfile(
                name="Smt. Lakshmi Narayanan",
                category="Individual",
                pan="AAKPN8824H",
                dob=date(1960, 4, 1),  # Tests CBDT Circular 28/2016 age rule too!
                residential_status="Resident",
                tax_period=TAX_YEAR_2026_27,
                has_business_income=False,
                return_due_date=date(2027, 7, 31),
                expected_filing_date=date(2027, 7, 30),
            ),
            salary=SalaryInput(pension=620_000),
            other_sources=OtherSourcesInput(
                savings_bank_interest=24_000,
                fd_interest=280_000,
                family_pension=90_000,
                dividend_income=15_000,
            ),
            deductions=DeductionsInput(sec_80c=120_000, sec_80d_self_family=45_000, sec_80tta_ttb_auto=True),
            credits=TaxCreditsInput(tds=22_000, tcs=0.0, payments=[]),
        )

    if choice.startswith("6."):
        return TaxCase(
            profile=TaxpayerProfile(
                name="Siddharth Kapoor",
                category="Individual",
                pan="AHXPK9012M",
                dob=date(1979, 1, 20),
                residential_status="Resident",
                tax_period=TAX_YEAR_2026_27,
                has_business_income=False,
                return_due_date=date(2027, 7, 31),
                expected_filing_date=date(2027, 7, 31),
            ),
            salary=SalaryInput(basic_salary=4_200_000, special_allowance=2_800_000, bonus_commission=1_200_000),
            capital_gains=CapitalGainsInput(
                equity_stcg_111a_direct=600_000,
                equity_ltcg_112a_direct=1_400_000,
                assets=[
                    CapitalAssetItem(
                        label="Commercial Unit – Delhi (Acquired 2025)",
                        asset_category="Land & Building",
                        purchase_date=date(2025, 2, 10),
                        sale_date=date(2026, 8, 20),
                        purchase_cost=4_500_000,
                        sale_consideration=5_800_000,
                    )
                ],
            ),
            other_sources=OtherSourcesInput(fd_interest=450_000, dividend_income=800_000),
            deductions=DeductionsInput(sec_80c=150_000, sec_80d_self_family=25_000, sec_80ccd_2=420_000),
            credits=TaxCreditsInput(
                tds=1_950_000,
                tcs=25_000,
                payments=[
                    TaxPaymentItem(date(2026, 6, 15), 100_000, "Advance Tax", "Q1"),
                    TaxPaymentItem(date(2026, 9, 15), 250_000, "Advance Tax", "Q2"),
                    TaxPaymentItem(date(2026, 12, 15), 250_000, "Advance Tax", "Q3"),
                    TaxPaymentItem(date(2027, 3, 15), 250_000, "Advance Tax", "Q4"),
                ],
            ),
        )

    # Blank / Start Fresh must not inherit the demo taxpayer defaults.
    return TaxCase(
        profile=TaxpayerProfile(
            name="",
            category="Individual",
            pan="",
            dob=None,
            residential_status="Resident",
            tax_period=TAX_YEAR_2026_27,
        )
    )
