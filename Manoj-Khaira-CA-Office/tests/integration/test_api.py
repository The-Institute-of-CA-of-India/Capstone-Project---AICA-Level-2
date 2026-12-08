"""HTTP API, authentication and database working together."""

import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor

from caoffice.__main__ import main
from caoffice.db import Database
from tests.helpers import (HEADERS, TEST_PASSWORD, TEST_USER, TempDir, client_for, make_app)

CLIENT = {"name": "Asha Traders", "type": "Partnership firm", "services": ["GST", "TDS"],
          "pan": "aaaaa0000a"}
INVOICE = {"no": "INV/2026-27/001", "date": "2026-12-01", "desc": "GST filing",
           "fee": 5000, "gst": "18", "client": "c1"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.app = make_app(self.tmp.path)
        self.api = client_for(self.app)

    def put(self, collection, record_id, data):
        return self.api.put(f"/api/records/{collection}/{record_id}", json=data)

    def state(self):
        return self.api.get("/api/state").json()


class Records(Base):
    def test_create_update_delete(self):
        response = self.put("clients", "c1", CLIENT)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["pan"], "AAAAA0000A")
        self.put("clients", "c1", {**CLIENT, "name": "Asha & Sons"})
        self.assertEqual([c["name"] for c in self.state()["clients"]], ["Asha & Sons"])
        self.assertEqual(self.api.get("/api/records/clients/c1").json()["services"], ["GST", "TDS"])
        self.assertEqual(self.api.delete("/api/records/clients/c1").status_code, 200)
        self.assertEqual(self.api.delete("/api/records/clients/c1").status_code, 404)
        self.assertEqual(self.state()["clients"], [])

    def test_every_collection_round_trips(self):
        records = {"clients": CLIENT, "invoices": INVOICE,
                   "tasks": {"title": "ITR", "due": "2026-12-31", "doneOn": ""},
                   "staff": {"name": "Neha", "role": "Manager"}}
        for collection, data in records.items():
            with self.subTest(collection=collection):
                self.assertEqual(self.put(collection, "x1", data).status_code, 200)
                self.assertEqual(len(self.state()[collection]), 1)

    def test_validation_and_unknown_things(self):
        self.assertEqual(self.put("clients", "c1", {"name": ""}).status_code, 422)
        self.assertEqual(self.put("clients", "bad id!", CLIENT).status_code, 422)
        self.assertEqual(self.put("users", "c1", CLIENT).status_code, 404)
        self.assertEqual(self.put("clients", "c1", [1]).status_code, 400)
        self.assertEqual(self.state()["clients"], [])

    def test_invoice_numbers_are_unique(self):
        self.assertEqual(self.put("invoices", "i1", INVOICE).status_code, 200)
        duplicate = self.put("invoices", "i2", INVOICE)
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["error"], "That invoice number is already used")
        self.assertEqual(self.put("invoices", "i1", {**INVOICE, "received": 100}).status_code, 200)

    def test_hostile_text_is_stored_not_executed(self):
        name = "x'); DROP TABLE clients;--"
        self.put("clients", "c1", {**CLIENT, "name": name})
        self.assertEqual(self.state()["clients"][0]["name"], name)

    def test_revision_and_audit_trail(self):
        before = self.api.get("/api/revision").json()["revision"]
        self.put("clients", "c1", CLIENT)
        self.assertEqual(self.api.get("/api/revision").json()["revision"], before + 1)
        con = sqlite3.connect(self.app.state.database.path)
        try:
            row = con.execute("SELECT user, action, collection, record FROM audit").fetchone()
        finally:
            con.close()
        self.assertEqual(row, (TEST_USER, "save", "clients", "c1"))

    def test_parallel_writes(self):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda n: self.app.state.store.save(
                "staff", f"s{n}", {"name": f"N{n}"}, "t"), range(40)))
        self.assertEqual(len(self.state()["staff"]), 40)

    def test_data_survives_restart(self):
        self.put("clients", "c1", CLIENT)
        reopened = client_for(make_app(self.tmp.path))
        self.assertEqual(reopened.get("/api/state").json()["clients"][0]["id"], "c1")


class Features(Base):
    def test_firm_details(self):
        response = self.api.put("/api/firm", json={"name": "My Firm", "gstin": "27a"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.state()["firm"]["gstin"], "27A")

    def test_plan_month_once(self):
        self.put("clients", "c1", CLIENT)
        first = self.api.post("/api/plan", json={"month": "2026-12"}).json()["created"]
        self.assertGreater(first, 0)
        self.assertEqual(self.api.post("/api/plan", json={"month": "2026-12"}).json()["created"], 0)
        self.assertEqual(len(self.state()["tasks"]), first)
        for bad in ("2026-13", "x", None, "0000-01"):
            self.assertEqual(self.api.post("/api/plan", json={"month": bad}).status_code, 422)

    def test_sample_data_add_and_remove(self):
        self.put("clients", "mine", CLIENT)
        self.assertEqual(self.api.post("/api/sample", json={}).json()["added"], 22)
        self.assertEqual(self.api.post("/api/sample", json={}).status_code, 409)
        self.assertEqual(self.api.delete("/api/sample").json()["removed"], 22)
        self.assertEqual([c["id"] for c in self.state()["clients"]], ["mine"])

    def test_backup_restores_into_empty_database(self):
        self.api.post("/api/sample", json={})
        self.api.put("/api/firm", json={"name": "My Firm"})
        backup = self.api.get("/api/backup")
        self.assertIn("attachment", backup.headers["content-disposition"])
        other = TempDir()
        self.addCleanup(other.cleanup)
        target = client_for(make_app(other.path))
        result = target.post("/api/restore", json=backup.json()).json()
        self.assertEqual(result, {"restored": 22, "skipped": []})
        restored, original = target.get("/api/state").json(), self.state()
        for key in ("clients", "tasks", "invoices", "staff"):
            strip = lambda rows: [{k: v for k, v in r.items() if k != "updated"} for r in rows]
            self.assertEqual(strip(restored[key]), strip(original[key]))
        self.assertEqual(restored["firm"]["name"], "My Firm")

    def test_restore_old_html_backup_and_report_bad_records(self):
        old = {"app": "ca-office", "v": 1,
               "clients": [{"id": "lx1abc", "name": "Old", "type": "Individual", "services": [],
                            "updated": 1}, {"id": "broken", "name": ""}],
               "invoices": [{**INVOICE, "id": "a"}, {**INVOICE, "id": "b"}],
               "firm": {"name": "Old firm"}}
        result = self.api.post("/api/restore", json=old).json()
        self.assertEqual(result["restored"], 2)
        self.assertEqual(len(result["skipped"]), 2)
        self.assertEqual(self.api.post("/api/restore", json={"nope": 1}).status_code, 422)

    def test_csv_and_invoice_downloads(self):
        self.put("clients", "c1", CLIENT)
        self.put("invoices", "i1", INVOICE)
        csv = self.api.get("/api/export/invoices.csv")
        self.assertEqual(csv.status_code, 200)
        self.assertIn("Asha Traders", csv.text)
        page = self.api.get("/api/invoices/i1/download")
        self.assertIn("Rupees Five Thousand Nine Hundred only", page.text)
        self.assertIn("Invoice INV-2026-27-001.html", page.headers["content-disposition"])
        self.assertEqual(self.api.get("/api/export/users.csv").status_code, 404)
        self.assertEqual(self.api.get("/api/invoices/none/download").status_code, 404)


class Security(Base):
    def test_everything_needs_a_session(self):
        anonymous = client_for(self.app, signed_in=False)
        for method, url in (("GET", "/api/state"), ("GET", "/api/revision"), ("GET", "/api/backup"),
                            ("GET", "/api/export/clients.csv"), ("GET", "/api/invoices/i/download"),
                            ("GET", "/api/records/clients/c1"), ("PUT", "/api/records/clients/c1"),
                            ("DELETE", "/api/records/clients/c1"), ("PUT", "/api/firm"),
                            ("POST", "/api/plan"), ("POST", "/api/sample"), ("DELETE", "/api/sample"),
                            ("POST", "/api/restore")):
            with self.subTest(url=url, method=method):
                self.assertEqual(anonymous.request(method, url).status_code, 401)
        self.assertEqual(anonymous.get("/", follow_redirects=False).headers["location"], "/login")

    def test_csrf_protection(self):
        no_header = self.api.put("/api/records/clients/c1", json=CLIENT, headers={"X-CAOffice": "0"})
        self.assertEqual(no_header.status_code, 403)
        foreign = self.api.put("/api/records/clients/c1", json=CLIENT,
                               headers={"Origin": "https://evil.example"})
        self.assertEqual(foreign.status_code, 403)
        form = self.api.post("/api/restore", content="{}", headers={"Content-Type": "text/plain"})
        self.assertEqual(form.status_code, 415)

    def test_headers_cookie_and_host_check(self):
        response = self.api.post("/api/auth/login",
                                 json={"username": TEST_USER, "password": TEST_PASSWORD})
        cookie = response.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=strict", cookie)
        page = self.api.get("/")
        self.assertIn("script-src 'self'", page.headers["content-security-policy"])
        self.assertEqual(page.headers["cache-control"], "no-store")
        self.assertEqual(self.api.get("/healthz", headers={"host": "evil.example"}).status_code, 400)

    def test_request_size_and_bad_json(self):
        json_type = {"Content-Type": "application/json"}
        self.assertEqual(self.api.post("/api/restore", content="{", headers=json_type).status_code, 400)
        small = client_for(make_app(self.tmp.path, max_body_bytes=200))
        big = small.post("/api/restore", content=json.dumps({"clients": ["x" * 500]}),
                         headers=json_type)
        self.assertEqual(big.status_code, 413)

    def test_login_is_throttled(self):
        anonymous = client_for(self.app, signed_in=False)
        bad = {"username": TEST_USER, "password": "wrong-password"}
        codes = [anonymous.post("/api/auth/login", json=bad).status_code for _ in range(6)]
        self.assertEqual(codes, [401] * 5 + [429])

    def test_logout_ends_session(self):
        self.assertEqual(self.api.post("/api/auth/logout").status_code, 200)
        self.assertEqual(self.api.get("/api/state").status_code, 401)


class FirstRun(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.app = make_app(self.tmp.path)
        self.api = client_for(self.app, signed_in=False)
        self.account = {"username": TEST_USER, "password": TEST_PASSWORD}

    def test_setup_once(self):
        self.assertTrue(self.api.get("/api/auth/status").json()["setupRequired"])
        self.assertEqual(self.api.post("/api/auth/setup", json=self.account).status_code, 200)
        self.assertEqual(self.api.get("/api/state").status_code, 200)
        again = {"username": "intruder", "password": TEST_PASSWORD}
        self.assertEqual(self.api.post("/api/auth/setup", json=again).status_code, 400)

    def test_setup_refused_from_another_computer(self):
        self.app.state.setup_hosts.discard("testclient")
        response = self.api.post("/api/auth/setup", json=self.account, headers=HEADERS)
        self.assertEqual(response.status_code, 403)


class CommandLine(unittest.TestCase):
    def test_database_backup(self):
        import os
        from unittest import mock

        tmp = TempDir()
        self.addCleanup(tmp.cleanup)
        app = make_app(tmp.path)
        app.state.store.save("staff", "s1", {"name": "Neha"}, "t")
        target = tmp.path / "copy.db"
        with mock.patch.dict(os.environ, {"CAOFFICE_DATA_DIR": str(tmp.path)}):
            with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
                self.assertEqual(main(["backup", str(target)]), 0)
                self.assertEqual(main(["backup", str(target)]), 1)  # never overwrite
        with Database(target).read() as con:
            self.assertEqual(con.execute("SELECT name FROM staff").fetchone()[0], "Neha")


if __name__ == "__main__":
    unittest.main()
