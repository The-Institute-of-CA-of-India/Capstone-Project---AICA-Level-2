"""Unit tests for the server-side Indian Income Tax Calculation Engine."""

import unittest

from backend.seed import SAMPLE_FAMILY
from backend.tax_engine import calculate_assessee_tax, calculate_family_summary


class TestTaxEngine(unittest.TestCase):
    def test_sample_family_ay_2027_28(self) -> None:
        summary = calculate_family_summary(SAMPLE_FAMILY, "2026-27")
        self.assertEqual(summary["memberCount"], 4)
        self.assertGreater(summary["totalFamilyGrossIncome"], 0)
        self.assertGreaterEqual(summary["potentialSavings"], 0)
        self.assertLessEqual(summary["totalFamilyTaxOptimal"], summary["totalFamilyTaxAllNew"])
        self.assertLessEqual(summary["totalFamilyTaxOptimal"], summary["totalFamilyTaxAllOld"])

        # Verify 44AD Father (40L @ 8% = 3.2L profit + 2.38L HP + 1.7L Other = 7.28L GTI -> 23,712 tax)
        father = summary["memberResults"][0]
        self.assertEqual(father["breakdown"]["business"]["profit"], 320000.0)
        self.assertEqual(father["newRegime"]["taxableIncome"], 728000.0)
        self.assertEqual(father["newRegime"]["totalTax"], 23712)

        # Verify 44ADA Son (22L @ 50% = 11L profit)
        son = summary["memberResults"][2]
        self.assertEqual(son["breakdown"]["business"]["profit"], 1100000.0)

    def test_new_regime_87a_rebate_and_marginal_relief(self) -> None:
        # Salaried employee with Gross 7,75,000 - 75,000 std ded = 7,00,000 taxable -> 0 tax
        zero_tax_member = {
            "id": "t1",
            "name": "Rebate Exact",
            "type": "individual",
            "age": 32,
            "selectedRegime": "new",
            "salary": {"gross": 775000, "hraExempt": 0, "ltaExempt": 0, "profTax": 0},
        }
        res_zero = calculate_assessee_tax(zero_tax_member, "2026-27")
        self.assertEqual(res_zero["newRegime"]["taxableIncome"], 700000.0)
        self.assertEqual(res_zero["newRegime"]["rebate87A"], 20000.0)
        self.assertEqual(res_zero["newRegime"]["totalTax"], 0)

        # Gross 7,85,000 -> 7,10,000 taxable -> excess 10,000 -> marginal relief caps base tax at 10,000 + 4% cess = 10,400
        relief_member = {**zero_tax_member, "salary": {"gross": 785000}}
        res_relief = calculate_assessee_tax(relief_member, "2026-27")
        self.assertEqual(res_relief["newRegime"]["taxableIncome"], 710000.0)
        self.assertGreater(res_relief["newRegime"]["marginalRelief87A"], 0)
        self.assertEqual(res_relief["newRegime"]["totalTax"], 10400)

    def test_age_categories_and_huf(self) -> None:
        base = {
            "id": "age1",
            "name": "Elder",
            "type": "individual",
            "age": 81,
            "selectedRegime": "old",
            "otherSources": {"savingsInterest": 20000, "depositInterest": 450000},
        }
        super_senior = calculate_assessee_tax(base, "2026-27")
        # 4.7L - 50k (80TTB) = 4.2L <= 5L exemption for super senior -> 0 tax
        self.assertEqual(super_senior["ageCategory"], "super_senior")
        self.assertEqual(super_senior["deductionsDetail"]["sec80TTA_TTB"], 50000.0)
        self.assertEqual(super_senior["oldRegime"]["totalTax"], 0)

        huf = calculate_assessee_tax({**base, "type": "huf"}, "2026-27")
        self.assertEqual(huf["ageCategory"], "normal")
        self.assertEqual(huf["deductionsDetail"]["sec80TTA_TTB"], 10000.0)

    def test_surcharge_above_50_lakhs(self) -> None:
        high_earner = {
            "id": "hi1",
            "name": "High Earner",
            "type": "individual",
            "age": 42,
            "selectedRegime": "new",
            "salary": {"gross": 6075000},
        }
        res = calculate_assessee_tax(high_earner, "2026-27")
        self.assertEqual(res["newRegime"]["taxableIncome"], 6000000.0)
        self.assertEqual(res["newRegime"]["surchargeRate"], 0.10)
        self.assertGreater(res["newRegime"]["surcharge"], 0)


if __name__ == "__main__":
    unittest.main()
