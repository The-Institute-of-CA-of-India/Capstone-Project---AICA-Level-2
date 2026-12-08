"""Start the real server process and walk through the essential paths over HTTP."""

import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

import requests

from tests.helpers import HEADERS, TEST_PASSWORD, TEST_USER, TempDir

ROOT = Path(__file__).resolve().parents[2]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Smoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TempDir()
        port = free_port()
        cls.base = f"http://127.0.0.1:{port}"
        env = {k: v for k, v in os.environ.items() if not k.startswith("CAOFFICE_")}
        env.update(CAOFFICE_DATA_DIR=str(cls.tmp.path), CAOFFICE_PORT=str(port))
        cls.output = open(cls.tmp.path / "server-output.txt", "w+", encoding="utf-8")
        cls.server = subprocess.Popen([sys.executable, "-m", "caoffice", "serve"], cwd=ROOT,
                                      env=env, stdout=cls.output, stderr=subprocess.STDOUT)
        cls.http = requests.Session()
        cls.http.trust_env = False
        cls.http.headers.update(HEADERS)
        deadline = time.time() + 30
        while True:
            try:
                if cls.http.get(cls.base + "/healthz", timeout=2).ok:
                    return
            except requests.ConnectionError:
                pass
            if cls.server.poll() is not None or time.time() > deadline:
                cls.output.seek(0)
                message = cls.output.read()
                cls.tearDownClass()
                raise RuntimeError("server did not start:\n" + message)
            time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.output.close()
        cls.tmp.cleanup()

    def get(self, path):
        return self.http.get(self.base + path, timeout=10)

    def test_1_server_is_healthy_and_serves_assets(self):
        self.assertEqual(self.get("/healthz").json()["status"], "ok")
        for path, marker in (("/login", "Sign in"), ("/static/app.js", "function vDash"),
                             ("/static/login.js", "/api/auth/status")):
            response = self.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn(marker, response.text)
        self.assertIn("javascript", self.get("/static/app.js").headers["content-type"])

    def test_2_main_journey(self):
        account = {"username": TEST_USER, "password": TEST_PASSWORD}
        response = self.http.post(self.base + "/api/auth/setup", json=account, timeout=10)
        self.assertEqual(response.status_code, 200, response.text)
        page = self.get("/")
        for section in ("#dashboard", "#work", "#calendar", "#clients", "#billing", "#team"):
            self.assertIn(f'href="{section}"', page.text)
        self.assertEqual(self.http.post(self.base + "/api/sample", json={}, timeout=10).status_code, 200)
        planned = self.http.post(self.base + "/api/plan", json={"month": "2026-12"}, timeout=10)
        self.assertGreater(planned.json()["created"], 0)
        state = self.get("/api/state").json()
        self.assertEqual(len(state["clients"]), 6)
        invoice = state["invoices"][0]["id"]
        for path in (f"/api/invoices/{invoice}/download", "/api/export/tasks.csv", "/api/backup"):
            self.assertEqual(self.get(path).status_code, 200, path)
        self.http.post(self.base + "/api/auth/logout", timeout=10)
        self.assertEqual(self.get("/api/state").status_code, 401)


if __name__ == "__main__":
    unittest.main()
