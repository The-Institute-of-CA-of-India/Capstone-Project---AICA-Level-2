import tempfile
from contextlib import nullcontext
from unittest import mock
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from desk import mailer, sharing
from desk.models import Client, SendLog, Tag, Template, Update

PW = "Test-only-pass-482"

@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class DeskTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_sample", verbosity=0)
        cls.admin = User.objects.create_user("partner", password=PW, is_staff=True)
        cls.junior = User.objects.create_user("junior", password=PW)

    def setUp(self):
        cache.clear()

    def pending(self):
        return Update.objects.get(number="SAMPLE-01")

    def approved(self):
        return Update.objects.get(number="SAMPLE-02")

    def test_login_required(self):
        for url in ["/", "/clients/", f"/update/{self.pending().pk}/pdf/"]:
            self.assertIn("/login/", self.client.get(url)["Location"])

    def test_junior_cannot_do_admin_work(self):
        self.client.force_login(self.junior)
        pk = self.approved().pk
        for url in ["/clients/", "/templates/", "/log/", "/team/", "/upload/",
                    f"/update/{pk}/edit/", f"/share/?id={pk}"]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertEqual(self.client.post(f"/update/{pk}/approve/").status_code, 403)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get(f"/update/{pk}/download/").status_code, 200)

    def test_read_and_saved(self):
        self.client.force_login(self.junior)
        pk = self.approved().pk
        self.client.post(f"/update/{pk}/mark/important/")
        self.assertEqual([u.pk for u in self.client.get("/?tab=important").context["items"]], [pk])
        self.client.post(f"/update/{pk}/mark/read/")
        self.assertEqual([u.pk for u in self.client.get("/?status=read").context["items"]], [pk])

    def test_filters(self):
        self.client.force_login(self.admin)
        def got(q):
            return self.client.get("/?" + q).context["items"]
        self.assertIsNone(self.client.get("/?tab=gst").context)  # GST is in development: redirected
        self.assertEqual({u.number for u in got("industry=Others")}, {"SAMPLE-04"})
        self.assertIsNone(self.client.get("/?authority=CBIC").context)
        self.assertTrue(all(u.summary.impact == "High" for u in got("impact=High")))
        self.assertTrue(all(not u.summary.approved for u in got("status=pending")))
        self.assertEqual({u.number for u in got("q=charitable")}, {"SAMPLE-04"})
        self.assertEqual(len(got("q=appear+beside")), 10)  # text inside the PDF
        self.assertEqual(len(got("from=45-13-2026")), 10)  # bad date is ignored
        due = [u.summary.due_date for u in got("tab=due")]
        self.assertEqual(due, sorted(due))

    def test_indian_date_format(self):
        self.client.force_login(self.admin)
        today = self.approved().issue_date.strftime("%d-%m-%Y")
        items = self.client.get(f"/?from={today}&to={today}").context["items"]
        self.assertEqual({u.number for u in items}, {"SAMPLE-01", "SAMPLE-02"})
        c = Client.objects.get(name="Sample Client A")
        page = self.client.get(f"/clients/{c.pk}/").content.decode()
        self.assertIn(c.consent_email.strftime("%d-%m-%Y"), page)

    def test_unapproved_cannot_reach_clients(self):
        self.client.force_login(self.admin)
        a, p = self.approved().pk, self.pending().pk
        self.assertEqual(self.client.get(f"/share/?kind=client&id={p}").status_code, 403)
        for do in ["send", "pdf"]:
            r = self.client.post("/share/", {"kind": "client", "id": [a, p], "do": do, "body": "x",
                                             "client": [Client.objects.first().pk]})
            self.assertEqual(r.status_code, 403)
        self.assertFalse(SendLog.objects.exists())

    def live(self):
        """Treats the sample rows as real and replaces Gmail with a stand-in."""
        Update.objects.update(is_sample=False)
        Client.objects.update(is_sample=False)
        gmail = mock.patch.object(mailer, "connection", lambda: nullcontext(lambda *a, **k: None))
        gmail.start()
        self.addCleanup(gmail.stop)

    def test_consent_enforced(self):
        self.live()
        self.client.force_login(self.admin)
        everyone = [c.pk for c in Client.objects.all()]
        self.client.post("/share/", {"kind": "client", "id": self.approved().pk, "do": "send",
                                     "channel": "email", "subject": "s", "body": "Dear {client_name}",
                                     "client": everyone})
        self.assertEqual({r.recipient for r in SendLog.objects.all()}, {f"Sample Client {x}" for x in "ABEFGHIJ"})
        self.assertTrue(all(r.recipient in r.body for r in SendLog.objects.all()))

    def test_edit_removes_approval_and_approve(self):
        self.client.force_login(self.admin)
        u = self.approved()
        form = self.client.get(f"/update/{u.pk}/edit/").context["form"]
        data = {k: (form[k].value() if form[k].value() is not None else "") for k in form.fields}
        data["due_date"] = u.summary.due_date.strftime("%d-%m-%Y")
        data["action"] = "Changed"
        self.assertEqual(self.client.post(f"/update/{u.pk}/edit/", data).status_code, 302)
        u.summary.refresh_from_db()
        self.assertFalse(u.summary.approved)
        self.client.post(f"/update/{u.pk}/approve/")
        u.summary.refresh_from_db()
        self.assertTrue(u.summary.approved)

    def test_unreadable_needs_confirmation(self):
        self.client.force_login(self.admin)
        u = Update.objects.get(number="SAMPLE-10")
        self.client.post(f"/update/{u.pk}/approve/")
        u.summary.refresh_from_db()
        self.assertFalse(u.summary.approved)

    def test_template_edit_changes_preview(self):
        self.client.force_login(self.admin)
        t = Template.objects.get(kind="client")
        self.client.post("/templates/client/", {"subject": t.subject, "opening": "Namaste {client_name},",
                                                "item": t.item, "signature": t.signature, "disclaimer": t.disclaimer})
        body = self.client.get(f"/share/?kind=client&id={self.approved().pk}").context["body"]
        self.assertIn("Namaste {client_name}", body)
        self.assertIn("SAMPLE DATA", body)

    def test_client_data_encrypted(self):
        with connection.cursor() as c:
            c.execute("select email, mobile from desk_client limit 1")
            email, mobile = c.fetchone()
        self.assertNotIn("example.com", email)
        self.assertNotIn("9100000", mobile)

    def test_upload(self):
        self.client.force_login(self.admin)
        data = {"head": "IT", "authority": "CBDT", "type": "Circular", "number": "U-1", "subject": "Manual",
                "act": "Income-tax Act, 2025", "issue_date": "01-12-2026"}
        bad = SimpleUploadedFile("a.pdf", b"<html>")
        self.assertEqual(self.client.post("/upload/", {**data, "pdf": bad}).status_code, 200)
        blank = SimpleUploadedFile("b.pdf", sharing.make_pdf("t", ""))
        self.assertEqual(self.client.post("/upload/", {**data, "pdf": blank}).status_code, 302)
        u = Update.objects.get(number="U-1")
        self.assertFalse(u.summary.approved)
        # the same item again is refused as a duplicate
        self.assertEqual(self.client.post("/upload/", {**data, "official_link": "https://example.gov.in/"}).status_code, 200)

    def test_all_admin_pages_render(self):
        self.client.force_login(self.admin)
        pk = self.approved().pk
        for url in ["/", f"/update/{pk}/", "/clients/", "/clients/new/", "/templates/", "/templates/staff/",
                    "/log/", "/team/", "/upload/", f"/share/?kind=staff&id={pk}", f"/update/{pk}/pdf/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_flag_and_name_are_private_to_each_user(self):
        pk = self.approved().pk
        self.client.force_login(self.junior)
        self.client.post(f"/update/{pk}/flag/", {"nickname": "Date extension"})
        self.assertEqual([u.pk for u in self.client.get("/?tab=important").context["items"]], [pk])
        self.assertEqual([u.pk for u in self.client.get("/?q=date+extension").context["items"]][:1], [pk])
        self.assertContains(self.client.get("/?tab=important"), "Date extension")
        self.client.force_login(self.admin)
        self.assertEqual(list(self.client.get("/?tab=important").context["items"]), [])
        self.assertNotContains(self.client.get(f"/update/{pk}/"), "Date extension")

    def test_industries(self):
        self.assertEqual([t.name for t in Tag.objects.all()].__len__(), 9)
        self.client.force_login(self.admin)
        r = self.client.get(f"/share/?kind=client&id={self.approved().pk}")
        self.assertEqual({c.name for c in r.context["clients"] if c.ticked}, {"Sample Client A", "Sample Client B"})

    def test_comments_and_rejected_client(self):
        self.live()
        self.client.force_login(self.admin)
        u = self.approved()
        body = self.client.get(f"/share/?kind=client&id={u.pk}").context["body"]
        self.assertIn("{comments}", body)
        a = Client.objects.get(name="Sample Client A")
        mining = Tag.objects.get(name="Mining")
        self.client.post("/share/", {"kind": "client", "id": u.pk, "do": "send", "channel": "email", "subject": "s",
                                     "body": body, "comments": "Please call us.", "client": [a.pk], "industry": [mining.pk]})
        log = SendLog.objects.get()
        self.assertIn("Our comments:\nPlease call us.", log.body)
        self.assertNotIn("{comments}", log.body)
        self.assertEqual(log.recipient, "Sample Client A")
        self.assertEqual(list(u.industries.all()), [mining])
        self.assertNotIn("{comments}", sharing.add_comments(body, ""))

    def test_six_character_password(self):
        self.client.force_login(self.admin)
        self.client.post("/team/", {"username": "short", "password1": "Qz7#m", "password2": "Qz7#m"})
        self.assertFalse(User.objects.filter(username="short").exists())
        self.client.post("/team/", {"username": "six", "password1": "Qz7#mK", "password2": "Qz7#mK"})
        self.assertTrue(User.objects.filter(username="six").exists())

    def test_lockout(self):
        for _ in range(5):
            self.client.post("/login/", {"username": "partner", "password": "wrong"})
        self.assertEqual(self.client.post("/login/", {"username": "partner", "password": PW}).status_code, 429)
