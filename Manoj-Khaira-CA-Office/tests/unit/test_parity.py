"""The Python rules must give the same answers as the original HTML tool."""

import json
import random
import shutil
import subprocess
import unittest
from datetime import date, timedelta
from pathlib import Path

from caoffice import domain
from caoffice.models import SERVICES, TYPES

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = ROOT / "ca-office.html"
TODAY = date(2026, 12, 8)


def build_cases() -> dict:
    rng = random.Random(7)
    clients = [{"id": f"c{n}", "name": f"Client {n} & Co", "type": kind, "staff": f"s{n % 3}",
                "services": services, "pan": "ABCDE1234F", "gstin": "" if n % 2 else "27ABCDE1234F1Z5",
                "address": "1 <Main> Road\n\"Mumbai\""}
               for n, (kind, services) in enumerate(
                   (kind, list(services)) for kind in TYPES
                   for services in (SERVICES, ("Income Tax",), ("Income Tax", "Audit"), ("ROC", "GST")))]
    invoices = []
    for n in range(60):
        fee = rng.choice((0, 999, 8000, 45000, 123456.78, 9999999))
        invoices.append({
            "id": f"i{n}", "no": f"INV/2026-27/{n:03d}", "client": f"c{n % len(clients)}",
            "date": (TODAY - timedelta(days=rng.randint(0, 90))).isoformat(),
            "desc": "Audit's fee <FY>\nsecond line", "sac": "9982", "fee": fee,
            "gst": rng.choice(("18", "0")), "supply": rng.choice(("intra", "inter")),
            "ope": rng.choice((0, 250.5)), "received": rng.choice((0, 100, fee, fee * 1.18))})
    firm = {"name": "Test & Associates", "frn": "012345W", "gstin": "27AAAAA0000A1Z5",
            "pan": "AAAAA0000A", "phone": "022 1234", "email": "a@example.com",
            "address": "Pune", "bank": "Bank\nA/c 000"}
    existing = [{"client": "c0", "title": "GSTR-1", "due": "2026-10-11"}]
    return {
        "today": TODAY.isoformat(),
        "months": [f"{y}-{m:02d}" for y in (2026, 2027, 2028) for m in range(1, 13)],
        "amounts": [0, 1, 19, 20, 101, 999, 1000, 100000, 1234567.5, 10000000, 1234567890]
                   + [rng.randint(0, 10**9) for _ in range(100)],
        "dates": [(date(2025, 1, 1) + timedelta(days=17 * n)).isoformat() for n in range(60)],
        "state": {"clients": clients, "invoices": invoices, "tasks": existing,
                  "staff": [], "firm": firm},
    }


@unittest.skipUnless(shutil.which("node") and ORIGINAL.exists(),
                     "needs Node.js and the original ca-office.html")
class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = build_cases()
        result = subprocess.run(
            ["node", str(Path(__file__).with_name("parity.js")), str(ORIGINAL)],
            input=json.dumps(cls.cases), capture_output=True, encoding="utf-8", check=True)
        cls.js = json.loads(result.stdout)

    def test_statutory_calendar(self):
        for month, expected in zip(self.cases["months"], self.js["statutory"]):
            year, number = map(int, month.split("-"))
            got = [[s["due"], s["title"], s["svc"], s["period"]]
                   for s in domain.statutory(year, number)]
            self.assertEqual(got, expected, month)

    def test_month_planner(self):
        state = self.cases["state"]
        for month, expected in zip(self.cases["months"], self.js["plan"]):
            got = [[t["client"], t["title"], t["due"], t["period"], t["staff"]]
                   for t in domain.plan_month(month, state["clients"], state["tasks"])]
            self.assertEqual(got, expected, month)

    def test_money_and_dates(self):
        for amount, expected in zip(self.cases["amounts"], self.js["money"]):
            self.assertEqual([domain.inr(amount), domain.words(amount)], expected, amount)
        for day, expected in zip(self.cases["dates"], self.js["dates"]):
            self.assertEqual([domain.fy_of(day), domain.fmt_date(day)], expected, day)

    def test_invoices(self):
        state = self.cases["state"]
        clients = {c["id"]: c for c in state["clients"]}
        for invoice, (total, balance, status, html) in zip(state["invoices"], self.js["invoices"]):
            self.assertAlmostEqual(domain.total(invoice), total, places=6)
            self.assertAlmostEqual(domain.balance(invoice), balance, places=6)
            self.assertEqual(domain.invoice_status(invoice, TODAY), status)
            ours = domain.invoice_body(invoice, clients[invoice["client"]], state["firm"])
            self.assertEqual("".join(ours.split()), "".join(html.split()), invoice["no"])


if __name__ == "__main__":
    unittest.main()
