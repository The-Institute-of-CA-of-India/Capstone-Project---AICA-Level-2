import unittest

from pydantic import ValidationError

from caoffice.auth import (Auth, AuthError, Throttle, hash_password, verify_password)
from caoffice.config import Settings
from caoffice.db import Database
from caoffice.models import Client, Invoice, Task
from tests.helpers import TEST_PASSWORD, TEST_USER, TempDir


class Models(unittest.TestCase):
    def test_client_is_cleaned(self):
        client = Client.model_validate(
            {"name": "  Asha  ", "pan": "abcde1234f", "fee": "", "unknown": 1, "email": None})
        self.assertEqual((client.name, client.pan, client.fee, client.email),
                         ("Asha", "ABCDE1234F", 0, ""))

    def test_rejects_bad_values(self):
        cases = [(Client, {"name": " "}), (Client, {"name": "a", "type": "Robot"}),
                 (Client, {"name": "a", "services": ["Magic"]}),
                 (Client, {"name": "a", "staff": "<b>"}),
                 (Task, {"title": "x"}), (Task, {"title": "x", "due": "2026-02-30"}),
                 (Task, {"title": "x", "due": "20260101"}),
                 (Invoice, {"no": "1", "date": "2026-01-01", "desc": "d", "fee": -1}),
                 (Invoice, {"no": "1", "date": "2026-01-01", "desc": "d", "fee": float("inf")}),
                 (Invoice, {"no": "1", "date": "2026-01-01", "desc": "d", "gst": "5"})]
        for model, data in cases:
            with self.subTest(data=data), self.assertRaises(ValidationError):
                model.model_validate(data)

    def test_numeric_gst_from_old_backups(self):
        invoice = Invoice.model_validate(
            {"no": "1", "date": "2026-01-01", "desc": "d", "fee": "100", "gst": 18})
        self.assertEqual((invoice.gst, invoice.fee), ("18", 100))


class Passwords(unittest.TestCase):
    def test_hash_is_salted_and_verifies(self):
        first, second = hash_password(TEST_PASSWORD), hash_password(TEST_PASSWORD)
        self.assertNotEqual(first, second)
        self.assertNotIn(TEST_PASSWORD, first)
        self.assertTrue(verify_password(TEST_PASSWORD, first))
        self.assertFalse(verify_password("wrong-password", first))
        self.assertFalse(verify_password(TEST_PASSWORD, "garbage"))


class Sessions(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.addCleanup(self.tmp.cleanup)
        self.database = Database(self.tmp.path / "a.db")
        self.database.init()
        self.auth = Auth(self.database)
        self.auth.create_user(TEST_USER, TEST_PASSWORD)

    def test_login_logout(self):
        token = self.auth.login(TEST_USER.upper(), TEST_PASSWORD)
        self.assertEqual(self.auth.user_for(token), TEST_USER)
        self.auth.logout(token)
        self.assertIsNone(self.auth.user_for(token))
        self.assertIsNone(self.auth.login(TEST_USER, "wrong-password"))
        self.assertIsNone(self.auth.login("nobody", TEST_PASSWORD))

    def test_expired_session_is_rejected(self):
        expired = Auth(self.database, session_hours=0)
        self.assertIsNone(expired.user_for(expired.login(TEST_USER, TEST_PASSWORD)))

    def test_password_reset_ends_sessions(self):
        token = self.auth.login(TEST_USER, TEST_PASSWORD)
        self.auth.set_password(TEST_USER, TEST_PASSWORD + "-2")
        self.assertIsNone(self.auth.user_for(token))

    def test_user_rules(self):
        for args in ((TEST_USER, TEST_PASSWORD), ("ab", TEST_PASSWORD), ("newuser", "short")):
            with self.subTest(args=args[0]), self.assertRaises(AuthError):
                self.auth.create_user(*args)
        with self.assertRaises(AuthError):
            self.auth.create_user("second", TEST_PASSWORD, only_if_first=True)

    def test_throttle_window(self):
        now = [0.0]
        throttle = Throttle(limit=3, window=10, clock=lambda: now[0])
        for _ in range(3):
            self.assertFalse(throttle.blocked("k"))
            throttle.fail("k")
        self.assertTrue(throttle.blocked("k"))
        now[0] = 11
        self.assertFalse(throttle.blocked("k"))


class Configuration(unittest.TestCase):
    def test_defaults_are_local_only(self):
        settings = Settings.from_env({})
        self.assertEqual(settings.host, "127.0.0.1")
        self.assertEqual(settings.allowed_hosts, ("127.0.0.1", "localhost"))
        self.assertFalse(settings.cookie_secure)

    def test_environment_overrides(self):
        settings = Settings.from_env({"CAOFFICE_HOST": "192.168.1.5", "CAOFFICE_PORT": "9000",
                                      "CAOFFICE_SSL_CERT": "c.pem"})
        self.assertIn("192.168.1.5", settings.allowed_hosts)
        self.assertEqual(settings.port, 9000)
        self.assertTrue(settings.cookie_secure)


if __name__ == "__main__":
    unittest.main()
