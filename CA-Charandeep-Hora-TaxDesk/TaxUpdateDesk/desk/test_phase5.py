import tempfile, time
from pathlib import Path
from unittest import mock
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from desk import backup, https, totp
from desk.models import TwoStep

@override_settings(TWO_STEP=True)
class TwoStepTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("partner", password="x", is_staff=True)
        self.client.force_login(self.user)

    def test_rfc_6238_value(self):
        self.assertEqual(totp.code("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59 // 30), "287082")

    def test_password_alone_opens_nothing(self):
        for url in ["/", "/clients/", "/log/", "/team/"]:
            self.assertEqual(self.client.get(url)["Location"], "/verify/")
        page = self.client.get("/verify/")
        self.assertNotContains(page, "No unread high-impact")
        row = TwoStep.objects.get()
        now = int(time.time() // 30)
        done = self.client.post("/verify/", {"code": totp.code(row.secret, now)})
        self.assertContains(done, "backup codes")
        backup_code = done.context["codes"][0]
        self.assertEqual(self.client.get("/").status_code, 200)
        self.client.logout()
        self.client.force_login(self.user)
        self.assertEqual(self.client.post("/verify/", {"code": totp.code(row.secret, now)}).status_code, 200)  # reuse
        self.assertEqual(self.client.post("/verify/", {"code": backup_code}).status_code, 302)
        self.client.logout()
        self.client.force_login(self.user)
        self.assertEqual(self.client.post("/verify/", {"code": backup_code}).status_code, 200)

    def test_wrong_codes_lock(self):
        for _ in range(5):
            self.client.post("/verify/", {"code": "x"})
        self.assertEqual(self.client.post("/verify/", {"code": "x"}).status_code, 429)

class BackupTests(TestCase):
    def test_round_trip_and_wrong_password(self):
        import json, sqlite3
        from cryptography.fernet import Fernet
        root = Path(tempfile.mkdtemp())
        data, out = root / "data", root / "out"
        (data / "files" / "pdf").mkdir(parents=True)
        (data / "secrets.json").write_text(json.dumps({"field_key": Fernet.generate_key().decode()}))
        (data / "files" / "pdf" / "a.pdf").write_bytes(b"%PDF-test")
        db = sqlite3.connect(data / "taxdesk.sqlite3")
        db.execute("create table t(x)"); db.execute("insert into t values('client-name')"); db.commit(); db.close()
        self.assertIn("not set up", backup.warning(data))
        backup.setup(data, out, "long backup password")
        file = backup.make(data)
        self.assertIsNone(backup.warning(data))
        self.assertNotIn(b"client-name", file.read_bytes())
        with self.assertRaises(backup.BackupError):
            backup.restore(file, "wrong password!", data)
        (data / "files" / "pdf" / "a.pdf").unlink()
        old = backup.restore(file, "long backup password", data)
        self.assertEqual((data / "files" / "pdf" / "a.pdf").read_bytes(), b"%PDF-test")
        self.assertTrue(old.is_dir())
        out.rename(root / "gone")
        backup.setup(data, out, "long backup password"); out.rmdir()
        with self.assertRaises(backup.BackupError):
            backup.make(data)
        self.assertIn("failed", backup.warning(data))

class CertificateTests(TestCase):
    def test_https_with_verification(self):
        import ssl, threading, urllib.request
        from cheroot.ssl.builtin import BuiltinSSLAdapter
        from cheroot.wsgi import Server
        folder = Path(tempfile.mkdtemp())
        cert, key, install, new = https.ensure(folder, ["127.0.0.1", "localhost"])
        self.assertTrue(new)
        self.assertFalse(https.ensure(folder, ["localhost"])[3])
        def app(env, start):
            start("200 OK", [("Content-Type", "text/plain")])
            return [env["wsgi.url_scheme"].encode()]
        server = Server(("127.0.0.1", 0), app)
        server.ssl_adapter = BuiltinSSLAdapter(str(cert), str(key))
        server.prepare()
        threading.Thread(target=server.serve, daemon=True).start()
        try:
            context = ssl.create_default_context(cafile=str(install))
            context.verify_flags |= ssl.VERIFY_X509_STRICT
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context))
            self.assertEqual(opener.open(f"https://127.0.0.1:{server.bind_addr[1]}/", timeout=10).read(), b"https")
        finally:
            server.stop()
