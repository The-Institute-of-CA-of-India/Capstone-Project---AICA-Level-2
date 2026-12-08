import unittest
from datetime import date

from caoffice import domain


class MoneyAndDates(unittest.TestCase):
    def test_indian_grouping(self):
        for value, expected in ((0, "0"), (999, "999"), (1000, "1,000"), (100000, "1,00,000"),
                                (12345678, "1,23,45,678"), (2.5, "3")):
            self.assertEqual(domain.inr(value), "₹" + expected)

    def test_financial_year_turns_over_in_april(self):
        self.assertEqual(domain.fy_of("2026-03-31"), "2025-26")
        self.assertEqual(domain.fy_of("2026-04-01"), "2026-27")
        self.assertEqual(domain.fy_of("2099-12-01"), "2099-00")

    def test_amount_in_words(self):
        self.assertEqual(domain.words(0), "Zero")
        self.assertEqual(domain.words(106200), "One Lakh Six Thousand Two Hundred")
        self.assertEqual(domain.words(10000015.9), "One Crore Fifteen")

    def test_total_balance_status(self):
        today = date(2026, 12, 8)
        invoice = {"fee": 1000, "gst": "18", "ope": 50, "received": 0, "date": "2026-12-01"}
        self.assertEqual(domain.total(invoice), 1230)
        self.assertEqual(domain.invoice_status(invoice, today), "Unpaid")
        self.assertEqual(domain.invoice_status({**invoice, "date": "2026-11-08"}, today), "Unpaid")
        self.assertEqual(domain.invoice_status({**invoice, "date": "2026-11-07"}, today), "Overdue")
        self.assertEqual(domain.invoice_status({**invoice, "received": 100}, today), "Part paid")
        self.assertEqual(domain.invoice_status({**invoice, "received": 1229.5}, today), "Paid")
        self.assertEqual(domain.balance({**invoice, "received": 5000}), 0)


class Statutory(unittest.TestCase):
    def titles(self, year, month):
        return [s["title"] for s in domain.statutory(year, month)]

    def test_every_month_has_gst_and_tds(self):
        for month in range(1, 13):
            self.assertTrue({"GSTR-1", "GSTR-3B", "TDS/TCS payment"} <= set(self.titles(2026, month)))

    def test_april_tds_payment_is_on_the_30th(self):
        self.assertEqual(
            [s["due"] for s in domain.statutory(2026, 4) if s["title"] == "TDS/TCS payment"],
            ["2026-04-30"])

    def test_october_filings_and_periods(self):
        items = {s["title"]: s for s in domain.statutory(2026, 10)}
        self.assertEqual(items["TDS/TCS returns Q2"]["period"], "Q2 FY 2026-27")
        self.assertEqual(items["AOC-4 (financial statements)"]["period"], "FY 2025-26")

    def test_dates_are_real_and_sorted(self):
        for year in (2025, 2026, 2028):
            for month in range(1, 13):
                dues = [s["due"] for s in domain.statutory(year, month)]
                self.assertEqual(dues, sorted(dues))
                for due in dues:
                    date.fromisoformat(due)


class Planning(unittest.TestCase):
    clients = [
        {"id": "co", "type": "Private Ltd company", "services": ["ROC", "Income Tax"], "staff": "s1"},
        {"id": "me", "type": "Individual", "services": ["Income Tax"]},
        {"id": "llp", "type": "LLP", "services": ["ROC"]},
    ]

    def test_only_applicable_clients(self):
        planned = domain.plan_month("2026-10", self.clients, [])
        got = {(t["client"], t["title"]) for t in planned}
        self.assertIn(("co", "AOC-4 (financial statements)"), got)
        self.assertIn(("llp", "LLP Form 8 (accounts)"), got)
        self.assertNotIn(("llp", "AOC-4 (financial statements)"), got)
        self.assertNotIn(("me", "Income tax return (audit / company)"), got)
        self.assertEqual({t["staff"] for t in planned if t["client"] == "co"}, {"s1"})

    def test_existing_items_are_skipped(self):
        first = domain.plan_month("2026-10", self.clients, [])
        self.assertEqual(domain.plan_month("2026-10", self.clients, first), [])


class Documents(unittest.TestCase):
    invoice = {"no": "INV/2026-27/001", "date": "2026-12-08", "desc": "<script>x</script>",
               "fee": 10000, "gst": "18", "supply": "intra", "ope": 0, "received": 0, "client": "c"}

    def test_intra_state_splits_tax_and_escapes_text(self):
        html = domain.invoice_page(self.invoice, {"name": "A & B"}, {})
        self.assertIn("CGST @ 9%", html)
        self.assertIn("SGST @ 9%", html)
        self.assertIn("A &amp; B", html)
        self.assertNotIn("<script>x", html)

    def test_inter_state_and_no_gst(self):
        self.assertIn("IGST @ 18%", domain.invoice_body({**self.invoice, "supply": "inter"}, None, {}))
        body = domain.invoice_body({**self.invoice, "gst": "0"}, None, {})
        self.assertNotIn("GST @", body)
        self.assertIn("<h1>Invoice</h1>", body)

    def test_csv_resolves_names_and_blocks_formulas(self):
        state = {"clients": [{"id": "c", "name": '=HYPERLINK("x")'}], "staff": [], "tasks": [],
                 "invoices": [self.invoice]}
        text = domain.to_csv("invoices", state, date(2026, 12, 8))
        self.assertTrue(text.startswith("﻿no,date,client"))
        self.assertIn('"\'=HYPERLINK(""x"")"', text)
        self.assertIn("11800,11800,Unpaid", text)

    def test_sample_data_shape(self):
        data = domain.sample_data(date(2026, 12, 8))
        self.assertEqual({k: len(v) for k, v in data.items()},
                         {"staff": 3, "clients": 6, "tasks": 9, "invoices": 4})
        self.assertEqual(data["invoices"][0]["received"], 106200)


if __name__ == "__main__":
    unittest.main()
