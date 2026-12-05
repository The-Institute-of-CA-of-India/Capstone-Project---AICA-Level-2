import json, tempfile
from datetime import date, timedelta
from pathlib import Path
from unittest import mock
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from desk import ai, collector, sharing
from desk.models import NS, Source, Summary, Update

DOC = ("Notification No. 7 of 2026 dated 1st April, 2026. Under section 147 of the Income-tax Act, 2025 "
       "the form must be filed by 31-07-2026. The limit is Rs. 50,000.")

def feed(*rows):
    items = "".join(f"<item><title>{t}</title><link>{collector.BASE}/w/{n}?redirect=x</link><pubDate>{d}</pubDate></item>"
                    for n, t, d in rows)
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>'.encode()

NOTE = feed(("n7", "Notification No. 7/2026 [F. No. 1] : Mock under the Income Tax Act, 2025", "Fri, 04 Dec 2026 01:28:00 GMT"),
            ("old", "Notification No. 1/2026 [F. No. 1]", "Sun, 01 Mar 2026 01:00:00 GMT"))
PAGE = b'<a class="btn etds-card-actions" href="/documents/1/n7.pdf?t=1&amp;x=2" target="_blank">\n   Download PDF</a>'

def site(refuse=()):
    def get(url):
        if any(r in url for r in refuse):
            raise collector.Refused("The website refused the request (status 403).")
        if "-rss-feed" in url:
            if "notification" in url:
                return NOTE
            raise collector.CollectError("The feed held no items.")
        if "/documents/" in url:
            assert url.endswith("n7.pdf?t=1&x=2")
            return sharing.make_pdf("n", DOC)
        return PAGE
    return get

@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class FeedTests(TestCase):
    def run_with(self, refuse=()):
        with override_settings(DATA_DIR=self.data), mock.patch.object(collector, "PAUSE", 0), \
             mock.patch.object(collector, "fetch", side_effect=site(refuse)) as get:
            return collector.run_once(), get

    def setUp(self):
        self.data = Path(tempfile.mkdtemp())

    def test_reads_feed_fetches_pdf_once(self):
        (added, errors, note), _ = self.run_with()
        self.assertEqual([(u.number, bool(u.pdf), u.issue_date) for u in added], [("7/2026", True, date(2026, 12, 4))])
        self.assertEqual(added[0].act, "Income-tax Act, 2025")
        self.assertEqual(len(errors), 2)  # the two empty feeds are reported
        (added, _, _), _ = self.run_with()
        self.assertEqual(added, [])

    def test_refused_documents_gives_link_only_and_stops_asking(self):
        (added, _, note), _ = self.run_with(refuse=("/w/",))
        self.assertFalse(added[0].pdf)
        self.assertIn("refuses PDF", note)
        Update.objects.all().delete()
        _, get = self.run_with(refuse=("/w/",))
        self.assertFalse([c for c in get.call_args_list if "/w/" in c.args[0]])

    def test_refused_feed_is_not_asked_again(self):
        self.run_with(refuse=("-rss-feed",))
        (_, errors, _), get = self.run_with(refuse=("-rss-feed",))
        self.assertEqual(get.call_count, 0)
        self.assertEqual(len(errors), 3)
        self.assertTrue(Source.objects.get(name="Income Tax").alert)

    def test_only_official_links(self):
        self.assertFalse(collector.official("https://incometaxindia.gov.in.example.com/x"))
        self.assertTrue(collector.official(collector.feed_url("circular")))

@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class Phase3Tests(TestCase):
    def setUp(self):
        call_command("seed_sample", verbosity=0)
        call_command("go_live", verbosity=0)
        self.admin = User.objects.create_user("partner", password="Test-only-pass-482", is_staff=True)
        self.item = dict(type="Notification", number="7/2026", subject="Mock", title="Mock Income Tax Act, 2025",
                         issue_date=date(2026, 4, 1), url="https://www.incometaxindia.gov.in/documents/d/guest/x",
                         data=sharing.make_pdf("n", DOC))

    def test_go_live_removes_samples_and_setup_does_not_restore_them(self):
        call_command("seed_sample", verbosity=0)
        self.assertEqual(Update.objects.count(), 0)
        self.assertEqual(Source.objects.filter(automated=True).count(), 1)
        self.assertIsNone(Source.objects.get(automated=True).last_checked)

    def test_store_is_pending_and_not_duplicated(self):
        u = collector.store(self.item)
        self.assertFalse(u.summary.approved)
        self.assertEqual(u.act, "Income-tax Act, 2025")
        self.assertIsNone(collector.store(self.item))

    def test_failure_is_visible(self):
        with mock.patch.object(collector, "gather", return_value=([], ["Notifications: site down"])):
            collector.run_once()
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/"), "ATTENTION: Income Tax")

    def test_stale_success_alerts(self):
        Source.objects.filter(automated=True).update(last_checked=timezone.now() - timedelta(hours=49))
        self.assertTrue(Source.objects.get(name="Income Tax").alert)

    def test_ai_flags_invented_figures(self):
        u = collector.store(self.item)
        ai.apply(u, json.dumps({"new_position": "Under section 147 the limit is Rs. 75,000.",
                                "due_date": "15-08-2026", "effective_date": "01-04-2026", "impact": "high"}))
        s = Summary.objects.get(update=u)
        self.assertIsNone(s.due_date)
        self.assertIn("75000", s.warnings)
        self.assertNotIn("147", s.warnings)
        self.assertNotIn("effective date", s.warnings)
        self.assertEqual((s.impact, s.approved, s.rules), ("High", False, NS))
        self.client.force_login(self.admin)
        self.client.post(f"/update/{u.pk}/approve/")
        s.refresh_from_db(); self.assertFalse(s.approved)
        self.client.post(f"/update/{u.pk}/approve/", {"checked": "1"})
        s.refresh_from_db(); self.assertTrue(s.approved)

    def test_good_draft_and_manual_page(self):
        u = collector.store(self.item)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(f"/update/{u.pk}/ai/manual/"), "Rs. 50,000")
        self.client.post(f"/update/{u.pk}/ai/manual/", {"reply": '```json\n{"new_position":"Limit Rs. 50,000","due_date":"31-07-2026"}\n```'})
        s = Summary.objects.get(update=u)
        self.assertEqual((s.due_date, s.warnings), (date(2026, 7, 31), ""))

    def test_no_key_sends_nothing(self):
        u = collector.store(self.item)
        with mock.patch.object(ai, "config", return_value={"key": "", "model": "x"}), \
             mock.patch("urllib.request.urlopen") as net:
            with self.assertRaises(ai.AIError):
                ai.draft(u)
            net.assert_not_called()
