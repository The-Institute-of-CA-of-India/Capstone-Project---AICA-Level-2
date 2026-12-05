import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from desk import mailer, notify
from desk.models import Client, SendLog, Summary, Update

@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class Phase4Tests(TestCase):
    def setUp(self):
        call_command("seed_sample", verbosity=0)
        Update.objects.update(is_sample=False)
        Client.objects.update(is_sample=False)
        self.admin = User.objects.create_user("partner", "partner@example.com", "x", is_staff=True)
        self.client.force_login(self.admin)
        self.dir = Path(tempfile.mkdtemp())
        self.settings_ = override_settings(DATA_DIR=self.dir)
        self.settings_.enable()
        self.addCleanup(self.settings_.disable)
        self.sent = []
        @contextmanager
        def fake():
            if not mailer.config():
                raise mailer.MailError("Gmail is not set up.")
            yield lambda to, subject, body, attachments=(): self.sent.append((to, subject, body, list(attachments)))
        p = mock.patch.object(mailer, "connection", fake)
        p.start()
        self.addCleanup(p.stop)

    def share(self, u, people, channel="email", **extra):
        return self.client.post("/share/", {"kind": "client", "id": u.pk, "channel": channel, "subject": "S",
                                            "body": "Dear {client_name}\n\n{comments}", "do": "send",
                                            "client": [c.pk for c in people], **extra})

    def test_password_is_not_stored_in_plain_text(self):
        mailer.save("firm@example.com", "abcdefghijklmnop")
        self.assertNotIn("abcdefgh", (self.dir / "mail.json").read_text())
        self.assertEqual(mailer.config(), ("firm@example.com", "abcdefghijklmnop"))

    def test_email_only_to_consenting_and_only_if_approved(self):
        mailer.save("firm@example.com", "abcdefghijklmnop")
        u = Update.objects.filter(summary__approved=True).first()
        everyone = list(Client.objects.all())
        self.share(u, everyone, attach="1")
        allowed = {c.email for c in everyone if c.can_receive("email")}
        self.assertEqual({s[0] for s in self.sent}, allowed)
        self.assertTrue(all("STOP" in s[2] and "{client_name}" not in s[2] and s[3] for s in self.sent))
        self.assertEqual(SendLog.objects.filter(result="Sent").count(), len(allowed))
        self.sent.clear()
        Summary.objects.filter(update=u).update(approved=False)
        self.assertEqual(self.share(u, everyone).status_code, 403)
        self.assertEqual(self.sent, [])

    def test_without_gmail_nothing_is_recorded_as_sent(self):
        u = Update.objects.filter(summary__approved=True).first()
        r = self.share(u, Client.objects.all())
        self.assertContains(r, "Gmail is not set up")
        self.assertFalse(SendLog.objects.exists())

    def test_whatsapp_is_prepared_then_confirmed(self):
        u = Update.objects.filter(summary__approved=True).first()
        c = next(c for c in Client.objects.all() if c.can_receive("whatsapp"))
        self.share(u, [c], "whatsapp")
        log = SendLog.objects.get()
        self.assertIn("not yet sent", log.result)
        self.assertContains(self.client.get("/log/"), "https://wa.me/")
        Summary.objects.filter(update=u).update(approved=False)
        self.assertNotContains(self.client.get("/log/"), "https://wa.me/")
        self.client.post(f"/log/{log.pk}/sent/")
        log.refresh_from_db()
        self.assertTrue(log.result.startswith("Sent by WhatsApp"))
        for url in ["/alerts/", "/team/", f"/share/?kind=staff&id={u.pk}"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.post("/team/", {"person": self.admin.pk, "email": "new@example.com"})
        self.assertEqual(User.objects.get(pk=self.admin.pk).email, "new@example.com")
        self.assertEqual(self.sent, [])

    def test_digests_and_alerts_go_to_team_only(self):
        mailer.save("firm@example.com", "abcdefghijklmnop")
        start = timezone.make_aware(datetime(2026, 12, 5, 10, 0))  # a Saturday
        Update.objects.update(captured=start - timedelta(days=1), issue_date=start.date())
        notify.run(start)
        self.assertEqual(self.sent, [])
        u = Update.objects.exclude(summary__impact="High").first()
        Update.objects.filter(pk=u.pk).update(captured=start + timedelta(hours=1))
        Summary.objects.filter(update=u).update(impact="High")
        notify.run(start + timedelta(hours=2))
        notify.run(start + timedelta(hours=3))
        self.assertEqual(len(self.sent), 1)
        notify.run(start.replace(hour=18, minute=31))
        notify.run(start.replace(hour=18, minute=32))
        self.assertEqual([s[1].split(":")[1].split()[0] for s in self.sent[1:]], ["Daily", "Weekly"])
        self.assertEqual({s[0] for s in self.sent}, {"partner@example.com"})

    def test_mail_failure_is_shown(self):
        mailer.save("firm@example.com", "abcdefghijklmnop")
        start = timezone.now()
        notify.run(start)
        Update.objects.update(captured=start + timedelta(hours=1))
        with mock.patch.object(mailer, "connection", side_effect=mailer.MailError("Gmail refused the sign-in.")):
            notify.run(start + timedelta(days=1, hours=1))
        self.assertContains(self.client.get("/"), "Gmail refused the sign-in")
