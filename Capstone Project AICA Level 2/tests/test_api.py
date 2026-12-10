"""Full-stack integration tests for Auth, Plans, Snapshots, Tax API, and Exports."""

import os
from pathlib import Path
import tempfile
import unittest

from starlette.testclient import TestClient

from backend.main import create_app


class TestFullStackAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_taxplanner.db"
        os.environ["TAXPLANNER_DB_PATH"] = str(self.db_path)
        self.app = create_app()
        self.client_ctx = TestClient(self.app)
        self.client = self.client_ctx.__enter__()

    def tearDown(self) -> None:
        self.client_ctx.__exit__(None, None, None)
        os.environ.pop("TAXPLANNER_DB_PATH", None)
        self.tmpdir.cleanup()

    def test_health_and_frontend_index(self) -> None:
        r_health = self.client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["status"], "ok")

        r_index = self.client.get("/")
        self.assertEqual(r_index.status_code, 200)
        self.assertIn("Bharat TaxPlanner", r_index.text)

    def test_stateless_tax_compute_and_csv(self) -> None:
        years = self.client.get("/api/tax/years")
        self.assertEqual(years.status_code, 200)
        sample = years.json()["sampleFamily"]

        calc = self.client.post("/api/tax/calculate", json={"fy": "2026-27", "assessees": sample})
        self.assertEqual(calc.status_code, 200)
        self.assertEqual(calc.json()["summary"]["memberCount"], 4)

        csv_res = self.client.post(
            "/api/tax/export/csv",
            json={"title": "Test Guest Plan", "fy": "2026-27", "assessees": sample},
        )
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res.headers["content-type"])
        self.assertIn("Rajesh (Father - Trader)", csv_res.text)

    def test_demo_account_and_plan_lifecycle(self) -> None:
        # Unauthenticated plans check -> 401
        self.assertEqual(self.client.get("/api/plans").status_code, 401)

        # Login as seeded demo CA
        login_res = self.client.post(
            "/api/auth/login",
            json={"email": "demo@bharattaxplanner.in", "password": "Demo@1234"},
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertEqual(login_res.json()["user"]["role"], "ca")

        # List seeded plans
        plans_res = self.client.get("/api/plans")
        self.assertEqual(plans_res.status_code, 200)
        plans = plans_res.json()["plans"]
        self.assertGreaterEqual(len(plans), 2)

        # Create a new plan
        create_res = self.client.post(
            "/api/plans",
            json={
                "title": "Kapoor Family Plan",
                "clientCode": "CL-KAP-99",
                "fy": "2026-27",
                "template": "blank",
                "notes": "Initial test plan",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        plan = create_res.json()["plan"]
        plan_id = plan["id"]
        self.assertEqual(len(plan["assessees"]), 4)

        # Update assessee salary and persist
        updated_assessees = plan["assessees"]
        updated_assessees[0]["salary"]["gross"] = 1800000
        updated_assessees[0]["selectedRegime"] = "old"
        upd_res = self.client.put(
            f"/api/plans/{plan_id}",
            json={"fy": "2026-27", "assessees": updated_assessees},
        )
        self.assertEqual(upd_res.status_code, 200)
        self.assertGreater(upd_res.json()["plan"]["summary"]["totalFamilyTaxOptimal"], 0)

        # Save snapshot
        snap_res = self.client.post(
            f"/api/plans/{plan_id}/snapshots",
            json={"label": "Baseline 18L"},
        )
        self.assertEqual(snap_res.status_code, 201)
        snap_id = snap_res.json()["snapshot"]["id"]

        # Modify salary further, then optimize & restore snapshot
        updated_assessees[0]["salary"]["gross"] = 2500000
        self.client.put(f"/api/plans/{plan_id}", json={"assessees": updated_assessees})
        opt_res = self.client.post(f"/api/plans/{plan_id}/optimize")
        self.assertEqual(opt_res.status_code, 200)
        self.assertEqual(opt_res.json()["plan"]["assessees"][0]["selectedRegime"], "auto")

        restore_res = self.client.post(f"/api/plans/{plan_id}/snapshots/{snap_id}/restore")
        self.assertEqual(restore_res.status_code, 200)
        self.assertEqual(restore_res.json()["plan"]["assessees"][0]["salary"]["gross"], 1800000)

        # Export CSV & JSON, then import JSON
        csv_dl = self.client.get(f"/api/plans/{plan_id}/export/csv")
        self.assertEqual(csv_dl.status_code, 200)
        self.assertIn("Kapoor Family Plan", csv_dl.text)

        json_dl = self.client.get(f"/api/plans/{plan_id}/export/json")
        self.assertEqual(json_dl.status_code, 200)
        exported_payload = json_dl.json()
        exported_payload["title"] = "Imported Kapoor Copy"
        imp_res = self.client.post("/api/plans/import", json=exported_payload)
        self.assertEqual(imp_res.status_code, 201)
        imported_id = imp_res.json()["plan"]["id"]

        # Delete plans
        self.assertEqual(self.client.delete(f"/api/plans/{plan_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/plans/{imported_id}").status_code, 200)

    def test_register_and_logout(self) -> None:
        reg = self.client.post(
            "/api/auth/register",
            json={
                "email": "ca.test@example.com",
                "fullName": "CA Test User",
                "password": "StrongPassword123",
                "role": "ca",
            },
        )
        self.assertEqual(reg.status_code, 201)
        self.assertEqual(reg.json()["user"]["email"], "ca.test@example.com")

        # Duplicate email rejected
        dup = self.client.post(
            "/api/auth/register",
            json={
                "email": "ca.test@example.com",
                "fullName": "Dup User",
                "password": "StrongPassword123",
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Logout clears session
        self.client.post("/api/auth/logout")
        me_after = self.client.get("/api/auth/me")
        self.assertIsNone(me_after.json()["user"])


if __name__ == "__main__":
    unittest.main()
