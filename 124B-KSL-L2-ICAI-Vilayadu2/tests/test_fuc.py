import copy
import os
import sys
import tempfile
import unittest
from decimal import Decimal

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from fuc_app import store
from fuc_app.calc import compute
from fuc_app.content import build_mrl, build_uc
from fuc_app.outputs import generate
from fuc_app.sample import build_vilayadu

HAVE_SAMPLE = os.path.exists(os.path.join(ROOT, "Vilayadu Foundation.xlsx"))


def complete(p):
    """Fill every client/firm field the sample lacks, with obvious test values (not real data)."""
    p["entity"].update(constitution="Section 8 company", pan="AAAAA0000A", reg_no="TEST-1", reg_date="2020-01-01",
                       csr1_no="CSR00000001", csr1_date="2021-01-01", governing_body="A, Chair", signatory_name="S One",
                       signatory_designation="Director")
    p["donor"].update(company_cin="U00000XX0000PLC000000", company_addr="Test", foundation_cin="U00000XX0000NPL000001", mou_date="2025-03-20", mou_term="2 years",
                      end_use="As per MoU", donor_fy="2025-26", action_plan="AAP-1")
    p["project"].update(location="Test", sch7_item="(ii)", sch7_desc="Promoting education")
    p["funds"].update(bank_name="Test Bank", bank_last4="1234", bank_ifsc="TEST0000001", bank_credits_total="653702")
    p["mgmt"].update(next_fy_status="Renewal under discussion", confirmed_closing="-51678")
    p["engagement"].update(mrl_date="2026-06-10", report_date="2026-06-15", place="Bengaluru",
                           udin="26218614ABCDEF1234", ind_independence=True, ind_acceptance=True, ind_ethics=True,
                           ind_sqc=True, prepared_by="Article", reviewed_by="Manager")
    return p


@unittest.skipUnless(HAVE_SAMPLE, "reference workbook not present")
class SampleCase(unittest.TestCase):
    def setUp(self):
        self.p = build_vilayadu(ROOT)

    def test_figures_match_existing_workbook(self):
        r = compute(self.p)
        self.assertEqual(r["fee"], 50382)
        self.assertEqual(r["heads"]["Material - Program Design"], 306750)
        self.assertEqual(r["heads"]["Travel and conveyance"], 28576)
        self.assertEqual(r["heads"]["Resource cost"], 258056)
        self.assertEqual(r["heads"]["Monitoring cost"], 58416)
        self.assertEqual(r["total_spent"], 654998)
        self.assertEqual(r["A"]["actual"], 705380)
        self.assertEqual(r["closing"], -51678)
        self.assertTrue(all(abs(s["diff"]) < 1 for s in r["summary"]))

    def test_not_ready_until_data_complete(self):
        self.assertFalse(compute(self.p)["ready"])

    def test_ready_when_complete(self):
        p = complete(self.p)
        r = compute(p)
        self.assertEqual([c["title"] for c in r["fails"]], [])

    def test_duplicate_detected_and_cleared(self):
        p = complete(self.p)
        row = next(x for x in p["vouching"] if x["inv_no"])
        p["vouching"].append(copy.deepcopy(row))
        self.assertTrue(any("duplicate invoice" in c["title"] for c in compute(p)["fails"]))
        p["vouching"][-1]["excluded"] = True
        self.assertFalse(any("duplicate invoice" in c["title"] for c in compute(p)["fails"]))

    def test_exclusion_changes_spend(self):
        p = complete(self.p)
        before = compute(p)["total_spent"]
        p["vouching"][0]["excluded"] = True
        after = compute(p)["total_spent"]
        self.assertEqual(before - after, Decimal(3500))
        self.assertTrue(any("Vouching vs Budget" in c["title"] for c in compute(p)["fails"]))

    def test_paid_basis_treats_pending_as_commitments(self):
        p = complete(self.p)
        p["funds"]["spend_basis"] = "Paid only (pending lines are commitments)"
        self.assertEqual(compute(p)["total_spent"], 0)

    def test_audited_switch_changes_wording(self):
        p = complete(self.p)
        txt = " ".join(t for k, t in build_uc(p, compute(p)) if isinstance(t, str))
        self.assertIn("limited assurance", txt)
        self.assertIn("Conclusion", txt)
        p["entity"].update(audited=True, auditor="XYZ & Co", audit_report_date="2026-05-30", audit_opinion="Unmodified")
        txt = " ".join(t for k, t in build_uc(p, compute(p)) if isinstance(t, str))
        self.assertIn("reasonable assurance", txt)
        self.assertIn("In our opinion", txt)

    def test_mrl_balance_paragraph_and_annexure_ref(self):
        p = complete(self.p)
        txt = " ".join(t for k, t in build_mrl(p, compute(p)) if isinstance(t, str))
        self.assertIn("Rs.51,678/-", txt)
        self.assertIn("FY 2026-27", txt)
        self.assertIn("Annexure A", txt)
        self.assertNotIn("Annexure 1", txt)

    def test_save_load_audit_and_issue(self):
        p = complete(self.p)
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "x.fuc.json")
            store.save(p, f)
            q = store.load(f)
            q["entity"]["name"] = "Changed"
            self.assertGreater(store.save(q, f), 0)
            self.assertTrue(any(c["path"] == "entity.name" for c in q["audit"][-1]["changes"]))
            q["entity"]["name"] = "Vilayadu Foundation"
            folder, man = store.issue(q, os.path.join(d, "outputs"))
            self.assertEqual(man["version"], 1)
            self.assertEqual(len(man["files"]), 6)
            self.assertTrue(all(os.path.getsize(os.path.join(folder, x["file"])) > 1000 for x in man["files"]))
            with self.assertRaises(ValueError):
                store.issue(build_vilayadu(ROOT), os.path.join(d, "o2"))  # incomplete project cannot be issued

    def test_generate_files(self):
        p = complete(self.p)
        with tempfile.TemporaryDirectory() as d:
            files = generate(p, compute(p), d)
            self.assertEqual(len(files), 6)


class Utils(unittest.TestCase):
    def test_inr(self):
        from fuc_app.util import inr, D
        self.assertEqual(inr(1307404), "13,07,404")
        self.assertEqual(inr(-51678), "(51,678)")
        self.assertEqual(D("=414+94"), 508)
        self.assertEqual(D("(1,000)"), -1000)


if __name__ == "__main__":
    unittest.main()
