import unittest
from pathlib import Path
from io import BytesIO
import numpy as np
import pandas as pd
from energywatch.analysis import analyze, validate, excel_bytes, summarize
ROOT = Path(__file__).resolve().parents[1]

class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.raw = pd.read_csv(ROOT / "data/sample_90_days.csv")

    def test_sample_ground_truth(self):
        result = analyze(self.raw)
        truth = pd.read_csv(ROOT / "data/sample_ground_truth.csv")
        actual = set(result.daily.loc[result.daily.is_anomaly, "date"].dt.strftime("%Y-%m-%d"))
        expected = set(truth.loc[truth.expected_anomaly == 1, "date"])
        self.assertEqual(len(result.daily), 90)
        self.assertEqual(actual, expected)
        self.assertTrue(np.isfinite(result.daily.expected_kwh).all())

    def test_validation_excludes_all_duplicate_and_bad_rows(self):
        clean, issues = validate(pd.read_csv(ROOT / "data/invalid_rows_demo.csv"))
        self.assertEqual(len(clean), 5)
        self.assertEqual(issues.loc[issues.excluded, "source_row"].nunique(), 6)

    def test_tariff_and_sensitivity(self):
        a, b = analyze(self.raw, tariff=8), analyze(self.raw, tariff=16)
        self.assertAlmostEqual(b.summary["flagged_excess_cost"], 2 * a.summary["flagged_excess_cost"])
        tight, loose = analyze(self.raw, sensitivity=1), analyze(self.raw, sensitivity=6)
        self.assertLessEqual(loose.summary["anomaly_days"], tight.summary["anomaly_days"])
        np.testing.assert_allclose(tight.daily.expected_kwh, loose.daily.expected_kwh)

    def test_production_prevents_false_flag_on_high_output(self):
        ref = pd.DataFrame({"date": pd.date_range("2026-01-01", periods=20), "production_units": np.arange(100, 300, 10)})
        ref["energy_kwh"] = 100 + ref.production_units * 2
        result = analyze(ref)
        self.assertEqual(result.summary["anomaly_days"], 0)
        self.assertGreater(result.daily.energy_kwh.iloc[-1], result.daily.energy_kwh.iloc[0])

    def test_idle_without_history_has_no_invented_estimate(self):
        ref = self.raw[self.raw.production_units > 0]
        result = analyze(self.raw, baseline=ref)
        idle = result.daily[result.daily.production_units == 0]
        self.assertTrue(idle.expected_kwh.isna().all())
        self.assertTrue(idle.estimated_excess_cost.isna().all())
        self.assertFalse(idle.is_anomaly.any())

    def test_without_production_and_constant_production(self):
        r = analyze(self.raw.drop(columns=["production_units"]))
        self.assertIsNone(r.summary["weighted_kwh_per_unit"])
        fixed = self.raw[self.raw.production_units > 0].copy()
        fixed["production_units"] = 500
        self.assertIn("Median", analyze(fixed).model["method"])

    def test_reference_quality_is_not_silently_discarded(self):
        bad_reference = self.raw.copy()
        bad_reference.loc[0, "energy_kwh"] = -1
        with self.assertRaisesRegex(ValueError, "reference-file"):
            analyze(self.raw, baseline=bad_reference)

    def test_bad_inputs_rejected(self):
        for bad in [pd.DataFrame({"other": [1]}), self.raw.head(2)]:
            with self.assertRaises(ValueError):
                analyze(bad)
        for value in [-1, np.inf, np.nan]:
            with self.assertRaises(ValueError):
                analyze(self.raw, tariff=value)

    def test_excel_export_sheets_and_formula_escape(self):
        self.raw.loc[0, "notes"] = '=HYPERLINK("https://example.com")'
        result = analyze(self.raw)
        from openpyxl import load_workbook
        book = load_workbook(BytesIO(excel_bytes(result)))
        self.assertEqual(len(book.sheetnames), 5)
        ws = book["Daily analysis"]
        column = [c.value for c in ws[1]].index("notes") + 1
        self.assertEqual(ws.cell(2, column).data_type, "s")
        self.assertTrue(ws.cell(2, column).value.startswith("'="))

    def test_filter_summary_reconciles(self):
        result = analyze(self.raw)
        subset = result.daily.iloc[:30]
        self.assertEqual(summarize(subset)["valid_days"], 30)
        self.assertAlmostEqual(summarize(subset)["total_cost"], subset.energy_kwh.sum() * 8)

if __name__ == "__main__":
    unittest.main()
